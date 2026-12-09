from __future__ import annotations

import hashlib
import io
import json
import multiprocessing
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import contextmanager, redirect_stdout
from pathlib import Path

from src.alias_catalog import (
    MAX_USER_ALIAS_FILE_BYTES,
    SCHEMA_VERSION,
    AliasCatalog,
    AliasStoreError,
    UnitAliasRecord,
    _user_alias_transaction_lock,
    delete_user_alias_character,
    kana_to_romaji,
    load_units_from_mdb,
    load_units_from_sqlite,
    normalize_romaji,
    save_user_alias_character,
)
from src.cli import _run_noninteractive
from src.config import RuntimeSettings
from src.mdb import MDB

REPO_ROOT = Path(__file__).resolve().parents[1]
LOCAL_MASTER_DB = REPO_ROOT / "master.db"


@contextmanager
def _sqlite_connection(path: Path):
    conn = sqlite3.connect(path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _hold_alias_lock_until_stopped(path: str, acquired, release_event) -> None:
    with _user_alias_transaction_lock(Path(path), timeout=5.0):
        acquired.set()
        release_event.wait(timeout=10)


class RomajiNormalizerTests(unittest.TestCase):
    def test_kana_to_romaji_digraphs_geminate_long_vowels_and_n(self) -> None:
        self.assertEqual(kana_to_romaji("きょうか"), "kyouka")
        self.assertEqual(kana_to_romaji("コッコロ"), "kokkoro")
        self.assertEqual(kana_to_romaji("ペコリーヌ"), "pekoriinu")
        self.assertEqual(kana_to_romaji("シェフィ"), "shefi")
        self.assertEqual(kana_to_romaji("チェル"), "cheru")
        self.assertEqual(kana_to_romaji("アンナ"), "anna")
        self.assertEqual(kana_to_romaji("ジータ"), "jiita")

    def test_normalize_romaji_variants_and_full_half_width(self) -> None:
        self.assertEqual(normalize_romaji("キョウカ"), normalize_romaji("kyoka"))
        self.assertEqual(normalize_romaji("ｷｮｳｶ"), normalize_romaji("kyouka"))
        self.assertEqual(normalize_romaji("しおり"), normalize_romaji("siori"))
        self.assertEqual(normalize_romaji("はつね"), normalize_romaji("hatune"))
        self.assertEqual(normalize_romaji("ふぶき"), normalize_romaji("hubuki"))
        self.assertEqual(normalize_romaji("ちえる"), normalize_romaji("tieru"))
        self.assertEqual(normalize_romaji("ジータ"), normalize_romaji("ziita"))
        self.assertEqual(normalize_romaji("クウカ"), normalize_romaji("kuka"))
        self.assertEqual(normalize_romaji("Ｋｙｏｕｋａ"), "kyoka")

    def test_tempering_macron_kunrei_tsu_n_and_uduki_folding(self) -> None:
        # Macron folding before stripping non-ASCII chars
        self.assertEqual(normalize_romaji("kyōka"), "kyoka")
        self.assertEqual(normalize_romaji("kyāru"), "kyaru")
        self.assertEqual(normalize_romaji("kōkōrō"), "kokoro")

        # ッ vs ツ distinction
        self.assertEqual(kana_to_romaji("ハツネ"), "hatsune")
        self.assertEqual(kana_to_romaji("コッコロ"), "kokkoro")

        # Syllabic ン before b/p/m and apostrophe n'
        self.assertEqual(normalize_romaji("シンブン"), normalize_romaji("shimbun"))
        self.assertEqual(normalize_romaji("サンポ"), normalize_romaji("sampo"))
        self.assertEqual(normalize_romaji("サンマ"), normalize_romaji("samma"))
        self.assertEqual(normalize_romaji("ジュンイチ"), normalize_romaji("jun'ichi"))

        # ウヅキ (uzuki / uduki) and Kunrei digraphs
        self.assertEqual(normalize_romaji("ウヅキ"), "uzuki")
        self.assertEqual(normalize_romaji("uduki"), "uzuki")
        self.assertEqual(normalize_romaji("zya"), "ja")
        self.assertEqual(normalize_romaji("jya"), "ja")
        self.assertEqual(normalize_romaji("sya"), "sha")
        self.assertEqual(normalize_romaji("tya"), "cha")
        self.assertEqual(normalize_romaji("di"), "ji")
        self.assertEqual(normalize_romaji("ei"), "e")


class AliasCatalogResolutionTests(unittest.TestCase):
    def _sample_units(self) -> list[UnitAliasRecord]:
        return [
            UnitAliasRecord(103601, "Kyouka", "キョウカ", "きょうか"),
            UnitAliasRecord(122701, "Kyouka (Summer)", "キョウカ（サマー）", "きょうか"),
            UnitAliasRecord(120601, "キョウカ（リトルリリカル）", "キョウカ（リトルリリカル）", "きょうか"),
            UnitAliasRecord(105801, "Pecorine", "ペコリーヌ", "ぺこりーぬ"),
            UnitAliasRecord(111801, "Pecorine (New Year)", "ペコリーヌ（ニューイヤー）", "ぺこりーぬ"),
            UnitAliasRecord(105901, "Kokkoro", "コッコロ", "こっころ"),
            UnitAliasRecord(180501, "Kokkoro (Princess)", "コッコロ（プリンセス）", "こっころ"),
            UnitAliasRecord(106001, "Kyaru", "キャル", "きゃる"),
            UnitAliasRecord(107801, "Kyaru (Summer)", "キャル（サマー）", "きゃる"),
            UnitAliasRecord(100801, "Yuki", "ユキ", "ゆき"),
            UnitAliasRecord(100000, "Yuuki", "ユウキ", "ゆうき"),
        ]

    def test_composite_variant_queries_resolve_exact_unit_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            catalog = AliasCatalog(
                user_path=Path(tmp) / "user_aliases.json",
                units=self._sample_units(),
            )
            cases = (
                ("s.kyouka", 122701, "キョウカ（サマー）"),
                ("ny peco", 111801, "ペコリーヌ（ニューイヤー）"),
                ("new year pecorine", 111801, "ペコリーヌ（ニューイヤー）"),
                ("summer karyl", 107801, "キャル（サマー）"),
                ("p.kokkoro", 180501, "コッコロ（プリンセス）"),
                ("little lyrical kyouka", 120601, "キョウカ（リトルリリカル）"),
                ("kyouka (summer)", 122701, "キョウカ（サマー）"),
            )
            for query, expected_uid, expected_jp in cases:
                with self.subTest(query=query):
                    res = catalog.resolve(query)
                    self.assertTrue(res.has_expansion)
                    self.assertEqual(res.resolved_unit_ids, (expected_uid,))
                    self.assertIn(expected_jp, res.expanded_terms)
                    self.assertFalse(res.ambiguous)
                    self.assertIn(str(expected_uid), res.summary_note)

    def test_rarity_hint_6star_attaches_to_base_unit_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            catalog = AliasCatalog(
                user_path=Path(tmp) / "user_aliases.json",
                units=self._sample_units(),
            )
            res = catalog.resolve("6* kokkoro")
            self.assertTrue(res.has_expansion)
            self.assertEqual(res.rarity_hint, 6)
            self.assertIn(105901, res.resolved_unit_ids)

            standalone = catalog.resolve("6*")
            self.assertFalse(standalone.has_expansion)
            self.assertEqual(standalone.blocked_reason, "standalone_variant_requires_base_unit")

    def test_short_token_and_standalone_variant_guards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            catalog = AliasCatalog(
                user_path=Path(tmp) / "user_aliases.json",
                units=self._sample_units(),
            )
            for blocked in ("s", "s.", "ny", "p.", "v.", "o.", "w.", "summer", "ky", "s.ky", "6*"):
                with self.subTest(query=blocked):
                    res = catalog.resolve(blocked)
                    self.assertFalse(res.has_expansion)
                    self.assertEqual(res.resolved_unit_ids, ())
                    self.assertEqual(res.expanded_terms, ())
                    self.assertTrue(res.blocked_reason)

    def test_romaji_collision_preserves_all_surviving_unit_ids_and_marks_ambiguous(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            catalog = AliasCatalog(
                user_path=Path(tmp) / "user_aliases.json",
                units=self._sample_units(),
            )
            res = catalog.resolve("yuki")
            self.assertTrue(res.has_expansion)
            self.assertTrue(res.ambiguous)
            self.assertEqual(res.resolved_unit_ids, (100801, 100000))
            self.assertIn("ユキ", res.expanded_terms)
            self.assertIn("ユウキ", res.expanded_terms)

    def test_feature_synonyms_bridge_glossary_tables_and_cdn_prefixes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            catalog = AliasCatalog(user_path=Path(tmp) / "user_aliases.json", units=[])
            expectations = (
                ("homescreen", "unit_comments", "vo_cmn_"),
                ("lobby", "unit_comments", "vo_cmn_"),
                ("mypage", "unit_comments", "vo_cmn_"),
                ("guildhouse", "room_unit_comments", "vo_room_"),
                ("dorm", "room_unit_comments", "vo_room_"),
                ("monster", "unit_enemy_data", ""),
                ("boss", "unit_enemy_data", ""),
                ("skill", "skill_data", "icon_skill_"),
                ("ub", "skill_data", "m/cutin_"),
                ("union burst", "skill_data", "m/cutin_"),
                ("event", "event_story_detail", "hatsune"),
                ("side story", "event_story_detail", "shiori"),
                ("subtitle", "story_detail", "storydata_movie_"),
            )
            for query, table, prefix in expectations:
                with self.subTest(query=query):
                    res = catalog.resolve(query)
                    self.assertTrue(res.has_expansion)
                    self.assertIn(table, res.suggested_tables)
                    if prefix:
                        self.assertTrue(any(prefix in p for p in res.cdn_prefixes))

    def test_numeric_japanese_and_overlong_queries_do_not_mis_expand(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            catalog = AliasCatalog(
                user_path=Path(tmp) / "user_aliases.json",
                units=self._sample_units(),
            )
            for query in ("122701", "キョウカ", "'; DROP TABLE unit_data;--", "%_!\\"):
                res = catalog.resolve(query)
                self.assertFalse(res.has_expansion)

            long_res = catalog.resolve("karyl " * 60)
            self.assertFalse(long_res.has_expansion)
            self.assertEqual(long_res.blocked_reason, "query_too_long")

    def test_unicode_digits_do_not_raise_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            catalog = AliasCatalog(
                user_path=Path(tmp) / "user_aliases.json",
                units=self._sample_units(),
            )
            for query in ("²", "①", "٢", "௨"):
                with self.subTest(query=query):
                    res = catalog.resolve(query)
                    self.assertFalse(res.has_expansion)

    def test_cdn_paths_and_infix_words_do_not_trigger_variant_splitting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            catalog = AliasCatalog(
                user_path=Path(tmp) / "user_aliases.json",
                units=self._sample_units(),
            )
            for query in ("s/se_test", "v/vo_cmn_103601", "nyaru"):
                with self.subTest(query=query):
                    res = catalog.resolve(query)
                    self.assertFalse(res.has_expansion)
                    self.assertEqual(res.variant_terms, ())
                    self.assertEqual(res.resolved_unit_ids, ())

            xmas = catalog.resolve("christmas")
            self.assertFalse(xmas.has_expansion)
            self.assertEqual(xmas.blocked_reason, "standalone_variant_requires_base_unit")
            self.assertEqual(xmas.variant_terms, ())

    def test_nonexistent_variant_on_loaded_db_never_synthesizes_jp_string(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            catalog = AliasCatalog(
                user_path=Path(tmp) / "user_aliases.json",
                units=self._sample_units(),
            )
            res = catalog.resolve("hw.kyouka")
            self.assertFalse(res.has_expansion)
            self.assertEqual(res.blocked_reason, "no_matching_variant_in_db")
            self.assertEqual(res.expanded_terms, ())
            self.assertEqual(res.resolved_unit_ids, ())

            # Synthetic fallback remains preserved only when no unit DB is loaded at all
            no_db_catalog = AliasCatalog(
                user_path=Path(tmp) / "user_aliases.json",
                units=[],
            )
            fallback_res = no_db_catalog.resolve("hw.kyouka")
            self.assertTrue(fallback_res.has_expansion)
            self.assertIn("キョウカ（ハロウィン）", fallback_res.expanded_terms)

    def test_macron_ameth_uduki_and_exact_two_char_an_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            units = [
                *self._sample_units(),
                UnitAliasRecord(109201, "Anne", "アン", "あん"),
                UnitAliasRecord(101801, "Io", "いお", "いお"),
                UnitAliasRecord(100301, "Rei", "レイ", "れい"),
                UnitAliasRecord(170101, "Uzuki", "ウヅキ", "うづき"),
                UnitAliasRecord(190801, "Ameth", "アメス", "あめす"),
            ]
            catalog = AliasCatalog(
                user_path=Path(tmp) / "user_aliases.json",
                units=units,
            )

            self.assertIn("キョウカ", catalog.resolve("kyōka").expanded_terms)
            self.assertIn("キャル", catalog.resolve("kyāru").expanded_terms)
            self.assertIn("ウヅキ", catalog.resolve("uduki").expanded_terms)
            self.assertIn("アメス", catalog.resolve("ameth").expanded_terms)

            an_res = catalog.resolve("an")
            self.assertTrue(an_res.has_expansion)
            self.assertIn("アン", an_res.expanded_terms)
            self.assertIn(109201, an_res.resolved_unit_ids)

            # Layer 2 exact 2-char lookup also works without a unit DB
            no_db_catalog = AliasCatalog(
                user_path=Path(tmp) / "user_aliases.json",
                units=[],
            )
            self.assertIn("アン", no_db_catalog.resolve("an").expanded_terms)

            # Noise guards stay intact for standalone variants, arbitrary 2-char tokens, and folded 3->2 tokens
            for blocked in ("ny", "s", "ky", "s.ky", "re", "a.n"):
                with self.subTest(blocked=blocked):
                    res = catalog.resolve(blocked)
                    self.assertFalse(res.has_expansion)
                    self.assertTrue(res.blocked_reason)


class UserAliasPersistenceTests(unittest.TestCase):
    def test_user_override_precedence_and_atomic_save_delete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            user_path = Path(tmp) / "user_aliases.json"
            save_user_alias_character("クリス", ["chris", "customchris"], path=user_path)
            save_user_alias_character("キャル", ["catgirl"], path=user_path)

            catalog = AliasCatalog(user_path=user_path, units=[])
            res_chris = catalog.resolve("chris")
            self.assertEqual(res_chris.expanded_terms, ("クリス",))
            res_cat = catalog.resolve("catgirl")
            self.assertEqual(res_cat.expanded_terms, ("キャル",))

            self.assertTrue(delete_user_alias_character("クリス", path=user_path))
            self.assertFalse(delete_user_alias_character("クリス", path=user_path))
            reloaded = AliasCatalog(user_path=user_path, units=[])
            self.assertEqual(reloaded.resolve("chris").expanded_terms, ("クリスティーナ",))

    def test_malformed_user_aliases_degrade_safely_and_refuse_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            user_path = Path(tmp) / "user_aliases.json"
            corrupt_bytes = b"{not valid json!!!"
            user_path.write_bytes(corrupt_bytes)

            catalog = AliasCatalog(user_path=user_path, units=[])
            self.assertTrue(catalog.warnings)
            self.assertEqual(catalog.resolve("karyl").expanded_terms, ("キャル",))

    def test_user_alias_transaction_lock_raises_timeout_on_contention(self) -> None:
        context = multiprocessing.get_context("spawn")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "user_aliases.json"
            acquired = context.Event()
            release_event = context.Event()
            holder = context.Process(
                target=_hold_alias_lock_until_stopped,
                args=(str(path), acquired, release_event),
            )
            holder.start()
            try:
                self.assertTrue(
                    acquired.wait(timeout=5),
                    "Lock holder process did not acquire alias lock in time.",
                )
                with self.assertRaises(TimeoutError):
                    with _user_alias_transaction_lock(path, timeout=0.15):
                        pass
            finally:
                release_event.set()
                holder.join(timeout=5)
                self.assertFalse(holder.is_alive())
                self.assertEqual(holder.exitcode, 0)

            with self.assertRaises(AliasStoreError):
                save_user_alias_character("キャル", ["kitty"], path=user_path)
            self.assertEqual(user_path.read_bytes(), corrupt_bytes)

            with self.assertRaises(AliasStoreError):
                delete_user_alias_character("キャル", path=user_path)
            self.assertEqual(user_path.read_bytes(), corrupt_bytes)

            backups = list(Path(tmp).glob("user_aliases.json.corrupt.*.bak"))
            self.assertTrue(backups)

    def test_unsupported_schema_version_warns_and_degrades_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            user_path = Path(tmp) / "user_aliases.json"
            user_path.write_text(
                json.dumps({"schema_version": 999, "characters": {"x": ["abc"]}}),
                encoding="utf-8",
            )
            catalog = AliasCatalog(user_path=user_path, units=[])
            self.assertTrue(catalog.warnings)
            self.assertEqual(catalog.resolve("karyl").expanded_terms, ("キャル",))

    def test_user_alias_transaction_lock_raises_timeout_on_contention(self) -> None:
        context = multiprocessing.get_context("spawn")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "user_aliases.json"
            acquired = context.Event()
            release_event = context.Event()
            holder = context.Process(
                target=_hold_alias_lock_until_stopped,
                args=(str(path), acquired, release_event),
            )
            holder.start()
            try:
                self.assertTrue(
                    acquired.wait(timeout=5),
                    "Lock holder process did not acquire alias lock in time.",
                )
                with self.assertRaises(TimeoutError):
                    with _user_alias_transaction_lock(path, timeout=0.15):
                        pass
            finally:
                release_event.set()
                holder.join(timeout=5)
                self.assertFalse(holder.is_alive())
                self.assertEqual(holder.exitcode, 0)

    def test_oversized_user_aliases_over_256kib_is_ignored_with_warning(self) -> None:
        self.assertEqual(MAX_USER_ALIAS_FILE_BYTES, 256 * 1024)
        with tempfile.TemporaryDirectory() as tmp:
            user_path = Path(tmp) / "user_aliases.json"
            payload = {
                "schema_version": SCHEMA_VERSION,
                "characters": {"キャル": ["customcat"]},
                "variants": {},
                "features": {},
            }
            raw = json.dumps(payload)
            padding = " " * (MAX_USER_ALIAS_FILE_BYTES - len(raw.encode("utf-8")) + 64)
            user_path.write_text(raw + padding, encoding="utf-8")

            catalog = AliasCatalog(user_path=user_path, units=[])
            self.assertTrue(any("oversized" in w.lower() for w in catalog.warnings))
            self.assertFalse(catalog.resolve("customcat").has_expansion)
            self.assertEqual(catalog.resolve("karyl").expanded_terms, ("キャル",))

    def test_user_alias_transaction_lock_raises_timeout_on_contention(self) -> None:
        context = multiprocessing.get_context("spawn")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "user_aliases.json"
            acquired = context.Event()
            release_event = context.Event()
            holder = context.Process(
                target=_hold_alias_lock_until_stopped,
                args=(str(path), acquired, release_event),
            )
            holder.start()
            try:
                self.assertTrue(
                    acquired.wait(timeout=5),
                    "Lock holder process did not acquire alias lock in time.",
                )
                with self.assertRaises(TimeoutError):
                    with _user_alias_transaction_lock(path, timeout=0.15):
                        pass
            finally:
                release_event.set()
                holder.join(timeout=5)
                self.assertFalse(holder.is_alive())
                self.assertEqual(holder.exitcode, 0)


class ReadOnlyDatabaseLoaderTests(unittest.TestCase):
    def test_load_units_from_mdb_and_sqlite_plain_and_obfuscated_cdb(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plain_db = Path(tmp) / "master.db"
            with _sqlite_connection(plain_db) as conn:
                conn.execute(
                    "CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, unit_name TEXT, unit_name_jp TEXT, kana TEXT)"
                )
                conn.execute(
                    "INSERT INTO unit_data VALUES (103601, 'Kyouka', 'キョウカ', 'きょうか')"
                )
                conn.execute(
                    "INSERT INTO unit_data VALUES (122701, 'Kyouka (Summer)', 'キョウカ（サマー）', 'きょうか')"
                )

            mdb = MDB(plain_db)
            try:
                mdb_units = load_units_from_mdb(mdb)
            finally:
                mdb.close()
            self.assertEqual([u.unit_id for u in mdb_units], [103601, 122701])
            self.assertEqual([u.unit_id for u in load_units_from_sqlite(plain_db)], [103601, 122701])

            # Obfuscated v1_<hash> unit_data matching cdb_anchor_map anchors + kana SHA-256 anchors
            cdb_sqlite = Path(tmp) / "decoded_0003.sqlite"
            with _sqlite_connection(cdb_sqlite) as conn:
                col_defs = ["c_uid INTEGER PRIMARY KEY", "c_name TEXT", "c_kana TEXT"]
                col_defs.extend(f"c_int_{i} INTEGER" for i in range(19))
                col_defs.extend(f"c_txt_{i} TEXT" for i in range(3))
                conn.execute(f"CREATE TABLE v1_deadbeef ({', '.join(col_defs)})")
                seed_rows = [
                    (100101, "ヒヨリ", "ひより"),
                    (100201, "ユイ", "ゆい"),
                    (100301, "レイ", "れい"),
                    (122701, "キョウカ（サマー）", "きょうか"),
                ]
                for uid, uname, ukana in seed_rows:
                    conn.execute(
                        "INSERT INTO v1_deadbeef (c_uid, c_name, c_kana) VALUES (?, ?, ?)",
                        (uid, uname, ukana),
                    )

            cdb_units = load_units_from_sqlite(cdb_sqlite)
            self.assertEqual([u.unit_id for u in cdb_units], [100101, 100201, 100301, 122701])
            self.assertEqual(cdb_units[-1].kana, "きょうか")

            catalog = AliasCatalog.from_sqlite(cdb_sqlite, user_path=Path(tmp) / "missing.json")
            res = catalog.resolve("s.kyouka")
            self.assertEqual(res.resolved_unit_ids, (122701,))
            self.assertEqual(res.expanded_terms, ("キョウカ（サマー）",))


class CliResolveAliasTests(unittest.TestCase):
    def test_cli_resolve_alias_prints_json_without_unitypy_or_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "master.db"
            with _sqlite_connection(db_path) as conn:
                conn.execute(
                    "CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, unit_name TEXT, unit_name_jp TEXT, kana TEXT)"
                )
                conn.execute(
                    "INSERT INTO unit_data VALUES (122701, 'Kyouka (Summer)', 'キョウカ（サマー）', 'きょうか')"
                )

            buf = io.StringIO()
            args = Namespace(
                validate_sample=None,
                inspect_cdb=None,
                export_cdb_text=None,
                resolve_alias="s.kyouka",
                alias_db=str(db_path),
                explain=None,
                mode=None,
                convert=False,
                no_convert=False,
                workers=None,
                convert_workers=None,
                version=None,
                output=None,
                content_profile=None,
                skip_unindexed_content_bundles=False,
                retry_failed=False,
                manifest=None,
            )
            with redirect_stdout(buf):
                code = _run_noninteractive(args, RuntimeSettings())
            self.assertEqual(code, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["resolved_unit_ids"], [122701])
            self.assertIn("キョウカ（サマー）", payload["expanded_terms"])

            missing_args = Namespace(**{**vars(args), "alias_db": str(Path(tmp) / "absent.db")})
            code_err = _run_noninteractive(missing_args, RuntimeSettings())
            self.assertEqual(code_err, 2)

    def test_cli_subprocess_resolve_alias_never_imports_unitypy(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import sys; "
                    "from src import cli; "
                    "import io; from contextlib import redirect_stdout; "
                    "from argparse import Namespace; from src.config import RuntimeSettings; "
                    "buf = io.StringIO(); "
                    "ns = Namespace(validate_sample=None, inspect_cdb=None, export_cdb_text=None, "
                    "resolve_alias='guildhouse', alias_db=None, explain=None, mode=None, convert=False, "
                    "no_convert=False, workers=None, convert_workers=None, version=None, output=None, "
                    "content_profile=None, skip_unindexed_content_bundles=False, retry_failed=False, manifest=None); "
                    "redirect_stdout(buf).__enter__(); "
                    "rc = cli._run_noninteractive(ns, RuntimeSettings()); "
                    "assert rc == 0; "
                    "assert 'UnityPy' not in sys.modules"
                ),
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)

    def test_user_events_preserved_on_character_save_delete_and_slug_validation(self) -> None:
        from src.alias_catalog import AliasStoreError, _validate_events_mapping, load_user_aliases

        with tempfile.TemporaryDirectory() as tmp:
            user_path = Path(tmp) / "user_aliases.json"
            user_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "characters": {},
                        "variants": {},
                        "features": {},
                        "events": {
                            "my_event": {
                                "aliases": ["myev"],
                                "event_ids": [10001],
                                "story_group_ids": [5001],
                                "cdn_slugs": ["abd", "shiori_teaser"],
                                "notes": "custom event",
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            save_user_alias_character("TestChar", ["testc"], path=user_path)
            payload, warn = load_user_aliases(user_path)
            self.assertIsNone(warn)
            self.assertIn("my_event", payload.get("events", {}))
            self.assertEqual(payload["events"]["my_event"]["cdn_slugs"], ["abd", "shiori_teaser"])

            self.assertTrue(delete_user_alias_character("TestChar", path=user_path))
            payload2, warn2 = load_user_aliases(user_path)
            self.assertIsNone(warn2)
            self.assertIn("my_event", payload2.get("events", {}))

        # Trailing '_' or '-' in cdn_slugs must be rejected (Tempering Lock 5).
        for bad_slug in ("abd_", "acn-", "_lead", "-lead", "bad/slug"):
            with self.subTest(bad_slug=bad_slug):
                with self.assertRaises(AliasStoreError):
                    _validate_events_mapping({"ev": {"cdn_slugs": [bad_slug]}})


@unittest.skipUnless(LOCAL_MASTER_DB.is_file(), "Optional local master.db not present")
class ExternalMasterDbAcceptanceTests(unittest.TestCase):
    def test_real_master_db_alias_resolution_examples(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            catalog = AliasCatalog.from_sqlite(
                LOCAL_MASTER_DB,
                user_path=Path(tmp) / "user_aliases.json",
            )
            karyl = catalog.resolve("karyl")
            self.assertTrue(karyl.has_expansion)
            self.assertIn("キャル", karyl.expanded_terms)
            self.assertIn(106001, karyl.resolved_unit_ids)

            s_kyouka = catalog.resolve("s.kyouka")
            self.assertEqual(s_kyouka.resolved_unit_ids, (122701,))
            self.assertIn("キョウカ（サマー）", s_kyouka.expanded_terms)

            ny_peco = catalog.resolve("ny peco")
            self.assertEqual(ny_peco.resolved_unit_ids, (111801,))
            self.assertIn("ペコリーヌ（ニューイヤー）", ny_peco.expanded_terms)

            kokkoro = catalog.resolve("kokkoro")
            self.assertIn(105901, kokkoro.resolved_unit_ids)

            guildhouse = catalog.resolve("guildhouse")
            self.assertIn("room_unit_comments", guildhouse.suggested_tables)


if __name__ == "__main__":
    unittest.main()
