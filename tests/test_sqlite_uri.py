from __future__ import annotations

import ast
import os
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path, PureWindowsPath
from unittest.mock import patch

from src import (
    alias_catalog,
    cdb_master_adapter,
    coneshell_v3,
    delta_update,
    intent_resolver,
)
from src.db_updater import DatabaseUpdater
from src.mdb import MDB
from src.path_safety import _strip_windows_extended_prefix, build_sqlite_file_uri

_JP_CHAR_RE = re.compile(
    r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f\uff66-\uff9d]"
)
_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC_ROOT = _REPO_ROOT / "src"


def _create_valid_master_db(path: Path) -> None:
    """Create a compact, valid Master DB fixture and close the handle cleanly."""
    conn = sqlite3.connect(path)
    try:
        with conn:
            conn.execute(
                "CREATE TABLE unit_data "
                "(unit_id INTEGER, unit_name TEXT, prefab_id TEXT, "
                "prefab_id_battle TEXT, motion_type TEXT)"
            )
            conn.execute(
                "CREATE TABLE unit_enemy_data "
                "(unit_id INTEGER, unit_name TEXT, prefab_id TEXT, "
                "motion_type TEXT, comment TEXT)"
            )
            conn.execute(
                "CREATE TABLE unit_comments (id INTEGER, unit_id INTEGER, description TEXT)"
            )
            conn.execute(
                "CREATE TABLE unit_skill_data "
                "(unit_id INTEGER, union_burst INTEGER, main_skill_1 INTEGER)"
            )
            conn.execute(
                "CREATE TABLE skill_data "
                "(skill_id INTEGER, name TEXT, description TEXT, action_1 INTEGER)"
            )
            conn.execute(
                "CREATE TABLE skill_action "
                "(action_id INTEGER, action_type INTEGER, description TEXT, level_up_disp TEXT)"
            )
            conn.execute(
                "CREATE TABLE room_unit_comments "
                "(voice_id INTEGER, time INTEGER, trigger INTEGER, unit_id INTEGER, "
                "description TEXT, PRIMARY KEY (voice_id, time, trigger, unit_id))"
            )
            for table_name in (
                "story_detail",
                "event_story_detail",
                "seven_story_data",
                "dear_story_detail",
                "tower_story_detail",
            ):
                conn.execute(
                    f'CREATE TABLE "{table_name}" (story_id INTEGER, title TEXT, sub_title TEXT)'
                )
            conn.execute(
                "CREATE TABLE caravan_navi_comment (comment_id INTEGER, description TEXT)"
            )
            conn.execute(
                "CREATE TABLE event_navi_comment (comment_id INTEGER, description TEXT)"
            )
            conn.execute(
                "CREATE TABLE seven_navi_comment (comment_id INTEGER, description TEXT)"
            )
            for index in range(48):
                conn.execute(f"CREATE TABLE sample_table_{index:02d} (id INTEGER)")
            conn.execute(
                "INSERT INTO unit_data VALUES (100101, 'Hiyori', '100101', '100101', '0')"
            )
            conn.execute(
                "INSERT INTO unit_comments VALUES (1, 100101, 'Sample comment')"
            )
            conn.execute(
                "INSERT INTO unit_enemy_data VALUES "
                "(200100, 'Sample monster', '200100', '0', 'Sample monster description')"
            )
            conn.execute(
                "INSERT INTO story_detail VALUES (1058001, 'Story title', 'Episode 1')"
            )
            conn.execute(
                "INSERT INTO seven_story_data VALUES (5203052, 'Event title', 'Opening')"
            )
    finally:
        conn.close()


def _to_windows_extended_path(path: Path) -> Path:
    raw = os.fspath(path.resolve())
    if raw.startswith("\\\\?\\"):
        return Path(raw)
    if raw.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + raw[2:])
    return Path("\\\\?\\" + raw)


class BuildSqliteFileUriUnitTests(unittest.TestCase):
    def test_strips_windows_extended_drive_and_unc_prefixes(self) -> None:
        cases = (
            (
                r"\\?\C:\Users\runneradmin\AppData\Local\Temp\t\master.db",
                "file:///C:/Users/runneradmin/AppData/Local/Temp/t/master.db?mode=ro",
            ),
            (
                "//?/C:/Users/runneradmin/master.db",
                "file:///C:/Users/runneradmin/master.db?mode=ro",
            ),
            (
                r"\\?\d:\data\master.db",
                "file:///d:/data/master.db?mode=ro",
            ),
            (
                r"\\?\UNC\fileserver\share\dir\master.db",
                "file://fileserver/share/dir/master.db?mode=ro",
            ),
            (
                r"\\?\unc\fileserver\share\dir\master.db",
                "file://fileserver/share/dir/master.db?mode=ro",
            ),
            (
                "//?/UNC/fileserver/share/dir/master.db",
                "file://fileserver/share/dir/master.db?mode=ro",
            ),
            (
                r"\\fileserver\share\dir\master.db",
                "file://fileserver/share/dir/master.db?mode=ro",
            ),
            (
                r"C:\work\master.db",
                "file:///C:/work/master.db?mode=ro",
            ),
            (
                "/tmp/work/master.db",
                "file:///tmp/work/master.db?mode=ro",
            ),
        )
        for raw, expected in cases:
            with self.subTest(raw=raw):
                uri = build_sqlite_file_uri(raw, mode="ro", resolve=False)
                self.assertEqual(uri, expected)
                self.assertNotIn("//%3F/", uri)

    def test_encodes_spaces_metacharacters_percent_and_unicode(self) -> None:
        unicode_seg = "\u7a7a\u767d"
        raw = rf"\\?\C:\Temp\dir #1 ? 100% %20 {unicode_seg}\master.db"
        uri = build_sqlite_file_uri(raw, mode="ro", immutable=True, resolve=False)
        self.assertEqual(
            uri,
            "file:///C:/Temp/dir%20%231%20%3F%20100%25%20%2520%20%E7%A9%BA%E7%99%BD/master.db"
            "?mode=ro&immutable=1",
        )
        self.assertNotIn("//%3F/", uri)

    def test_supports_allowed_modes_and_rejects_invalid_inputs(self) -> None:
        for mode in ("ro", "rw", "rwc", "memory"):
            with self.subTest(mode=mode):
                uri = build_sqlite_file_uri("/tmp/a.db", mode=mode, resolve=False)
                self.assertTrue(uri.endswith(f"?mode={mode}"))

        with self.assertRaises(ValueError):
            build_sqlite_file_uri("/tmp/a.db", mode="ro&evil=1", resolve=False)

        invalid_paths = (
            "",
            "/tmp/bad\x00.db",
            "relative/master.db",
            "C:relative.db",
            r"\\.\PhysicalDrive0",
            "//./pipe/sqlite",
            "//.",
            r"\\?\Volume{12345678-1234-1234-1234-1234567890ab}\master.db",
            r"\\?\UNC\\",
            r"\\?\UNC\server",
            "\\\\?\\UNC\\server\\",
            r"\\?\UNC\server\\",
            "//?/UNC/server/",
            "//?/UNC/server//",
            r"\\?\C:",
            "//?/",
            "//?",
            "//?badhost/share/a.db",
        )
        for bad in invalid_paths:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    _strip_windows_extended_prefix(bad)
                with self.assertRaises(ValueError):
                    build_sqlite_file_uri(bad, resolve=False)


class MockedExtendedPathCallerTests(unittest.TestCase):
    def test_uri_wrappers_never_emit_percent3f_when_resolve_returns_extended_path(self) -> None:
        extended = PureWindowsPath(r"\\?\C:\Users\runneradmin\AppData\Local\Temp\t\master.db")
        with patch.object(Path, "resolve", return_value=extended):
            self.assertEqual(
                build_sqlite_file_uri(Path("/tmp/master.db"), mode="ro"),
                "file:///C:/Users/runneradmin/AppData/Local/Temp/t/master.db?mode=ro",
            )
            for helper in (
                coneshell_v3._sqlite_uri,
                alias_catalog._sqlite_ro_uri,
                intent_resolver._sqlite_ro_uri,
            ):
                with self.subTest(helper=helper.__module__):
                    uri = helper(Path("/tmp/master.db"))
                    self.assertEqual(
                        uri,
                        "file:///C:/Users/runneradmin/AppData/Local/Temp/t/master.db"
                        "?mode=ro&immutable=1",
                    )
                    self.assertNotIn("//%3F/", uri)

    def test_callers_pass_normalized_uri_to_sqlite3_connect_under_extended_resolve(self) -> None:
        extended = PureWindowsPath(r"\\?\C:\Users\runneradmin\AppData\Local\Temp\t\master.db")
        with tempfile.TemporaryDirectory() as temp:
            db_path = Path(temp) / "master.db"
            _create_valid_master_db(db_path)
            real_connect = sqlite3.connect
            captured_uris: list[str] = []

            def _recording_connect(database: str, *args: object, **kwargs: object) -> sqlite3.Connection:
                captured_uris.append(str(database))
                # Connect to the actual temp file on disk while validating the emitted URI.
                return real_connect(build_sqlite_file_uri(db_path, mode="ro", resolve=False), uri=True)

            with (
                patch.object(Path, "resolve", return_value=extended),
                patch("sqlite3.connect", side_effect=_recording_connect),
            ):
                validation = DatabaseUpdater.validate_database_file(db_path)
                self.assertTrue(validation.valid, validation.message)

                mdb = MDB(db_path)
                try:
                    self.assertEqual(mdb.path, extended)
                finally:
                    mdb.close()

                conn = delta_update._readonly_connection(db_path)
                conn.close()

                ok, msg, _ = cdb_master_adapter._validate_derived_database(db_path)
                self.assertTrue(ok, msg)

            self.assertGreaterEqual(len(captured_uris), 4)
            for uri in captured_uris:
                self.assertEqual(
                    uri,
                    "file:///C:/Users/runneradmin/AppData/Local/Temp/t/master.db?mode=ro",
                )
                self.assertNotIn("//%3F/", uri)

    def test_validate_derived_database_handles_invalid_device_path_value_error(self) -> None:
        with patch.object(
            cdb_master_adapter,
            "build_sqlite_file_uri",
            side_effect=ValueError("Unsupported Windows device path"),
        ):
            ok, msg, count = cdb_master_adapter._validate_derived_database(Path("dummy.db"))
        self.assertFalse(ok)
        self.assertEqual(count, 0)
        self.assertIn("Derived SQLite read check failed", msg)


class RealSqliteExtendedPathIntegrationTests(unittest.TestCase):
    def _exercise_all_readonly_callers(self, target_path: Path) -> None:
        validation = DatabaseUpdater.validate_database_file(target_path)
        self.assertTrue(validation.valid, validation.message)

        mdb = MDB(target_path)
        try:
            rows = mdb.fetchall("SELECT unit_id FROM unit_data")
            self.assertEqual(rows, [(100101,)])
        finally:
            mdb.close()

        conn = delta_update._readonly_connection(target_path)
        try:
            row = conn.execute("SELECT unit_id FROM unit_data").fetchone()
            self.assertEqual(row, (100101,))
        finally:
            conn.close()

        ok, msg, table_count = cdb_master_adapter._validate_derived_database(target_path)
        self.assertTrue(ok, msg)
        self.assertGreaterEqual(table_count, 50)

        units = alias_catalog.load_units_from_sqlite(target_path)
        self.assertTrue(any(u.unit_id == 100101 for u in units))

        cache = intent_resolver._LazyMasterDbCache(sqlite_path=target_path)
        cache.ensure_loaded()
        self.assertTrue(cache.db_available, cache.table_notices)

        report = coneshell_v3.validate_obfuscated_sqlite(
            target_path, coneshell_v3.ReadLimits()
        )
        self.assertTrue(report["is_sqlite"])
        self.assertEqual(report["quick_check"], "ok")

    def test_real_sqlite_special_characters_and_percent_cross_platform(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            special_dir = Path(temp) / "dir #1 100% %20 \u7a7a\u767d"
            special_dir.mkdir(parents=True, exist_ok=True)
            db_path = special_dir / "master.db"
            _create_valid_master_db(db_path)
            self._exercise_all_readonly_callers(db_path)

    @unittest.skipUnless(os.name == "nt", "Real Windows extended-length path test")
    def test_real_windows_extended_length_path_opens_across_all_callers(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            special_dir = Path(temp) / "dir #1 100% \u7a7a\u767d"
            special_dir.mkdir(parents=True, exist_ok=True)
            db_path = special_dir / "master.db"
            _create_valid_master_db(db_path)
            extended_path = _to_windows_extended_path(db_path)
            self.assertTrue(str(extended_path).startswith("\\\\?\\"))
            self._exercise_all_readonly_callers(extended_path)


class SqliteUriSourceHygieneTests(unittest.TestCase):
    def test_no_unnormalized_sqlite_uri_builders_remain_in_src(self) -> None:
        raw_as_uri_mode_re = re.compile(r"\.as_uri\(\)\s*\+\s*['\"]\?mode=")
        raw_posix_quote_uri_re = re.compile(r"quote\([^)]*as_posix\(\)")
        allowed_uri_builders = {"build_sqlite_file_uri", "_sqlite_uri", "_sqlite_ro_uri"}

        for py_file in sorted(_SRC_ROOT.rglob("*.py")):
            text = py_file.read_text(encoding="utf-8")
            rel = py_file.relative_to(_REPO_ROOT).as_posix()

            self.assertIsNone(
                raw_as_uri_mode_re.search(text),
                f"Raw .as_uri() + '?mode=' pattern found in {rel}",
            )
            self.assertIsNone(
                raw_posix_quote_uri_re.search(text),
                f"Raw quote(...as_posix()) pattern found in {rel}",
            )

            tree = ast.parse(text, filename=rel)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                is_sqlite_connect = (
                    isinstance(func, ast.Attribute)
                    and func.attr == "connect"
                    and isinstance(func.value, ast.Name)
                    and func.value.id == "sqlite3"
                )
                if not is_sqlite_connect:
                    continue
                has_uri_true = any(
                    kw.arg == "uri"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is True
                    for kw in node.keywords
                )
                if not has_uri_true:
                    continue
                self.assertTrue(
                    node.args,
                    f"sqlite3.connect(..., uri=True) missing target arg in {rel}:{node.lineno}",
                )
                first_arg = node.args[0]
                if isinstance(first_arg, ast.Call) and isinstance(first_arg.func, ast.Name):
                    self.assertIn(
                        first_arg.func.id,
                        allowed_uri_builders,
                        f"Direct sqlite3.connect(..., uri=True) must use shared URI builder in {rel}:{node.lineno}",
                    )
                elif isinstance(first_arg, ast.Name):
                    # Allow a local variable assigned directly from an allowed builder (e.g. uri = build_sqlite_file_uri(...)).
                    self.assertIn(
                        "build_sqlite_file_uri(",
                        text,
                        f"Indirect sqlite3.connect(..., uri=True) without build_sqlite_file_uri in {rel}:{node.lineno}",
                    )
                else:
                    self.fail(
                        f"Unnormalized sqlite3.connect(..., uri=True) argument in {rel}:{node.lineno}"
                    )

    def test_zero_raw_japanese_characters_in_touched_zero_jp_files(self) -> None:
        checked = (
            _SRC_ROOT / "path_safety.py",
            _SRC_ROOT / "mdb.py",
            _SRC_ROOT / "db_updater.py",
            _SRC_ROOT / "delta_update.py",
            _SRC_ROOT / "coneshell_v3.py",
            _SRC_ROOT / "cdb_master_adapter.py",
            _SRC_ROOT / "intent_resolver.py",
            Path(__file__).resolve(),
        )
        for path in checked:
            text = path.read_text(encoding="utf-8")
            match = _JP_CHAR_RE.search(text)
            if match is not None:
                self.fail(
                    f"Unexpected raw Japanese character {match.group(0)!r} in {path}"
                )


if __name__ == "__main__":
    unittest.main()
