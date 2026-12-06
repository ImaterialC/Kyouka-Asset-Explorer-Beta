from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric import rsa

import src.cdb_anchor_map as cam
from src.cli import main as cli_main
from tests.test_coneshell_v3 import (
    REAL_0003_CDB,
    _resolve_cdb_sample_path,
    _sha256_file,
    make_certificate,
    make_v3_cdb,
)


def _obfuscate_name(salt: str, logical_name: str) -> str:
    return hashlib.sha256(f"{salt}:{logical_name}".encode("utf-8")).hexdigest()


def _build_synthetic_obfuscated_sqlite(
    db_path: Path,
    *,
    include_skill_action: bool = True,
    diverge_unit_comments_twin: bool = False,
    ambiguous_skill_text: bool = False,
) -> tuple[Path, tuple[cam.TableAnchorSpec, ...], dict[str, list[str]]]:
    """Build a synthetic obfuscated v1_<hash> SQLite with twin pairs, permuted columns, and extra columns."""
    unit_comments_rows = [
        (1001001, 100101, "synthetic homescreen greeting alpha"),
        (1002001, 100201, "=HYPERLINK(\"https://example.invalid\",\"homescreen beta\")"),
        (1003001, 100301, "+SUM(1,2) homescreen gamma"),
        (1004001, 100401, "@formula homescreen delta"),
    ]
    room_unit_comments_rows = [
        # (id, unit_id, trigger, voice_id, time, description)
        (51, 100201, 1, 2, 3, "synthetic guildhouse line one"),
        (101, 100301, 1, 3, 4, "-2+3 guildhouse line two"),
        (151, 100401, 2, 4, 5, "\tguildhouse line three"),
    ]
    skill_data_rows = [
        (1001001, "Skill Name One", "Skill Description One"),
        (1001002, "Skill Name Two", "Skill Description Two"),
        (1001003, "Skill Name Three", "Skill Description Three"),
        (1001004, "", ""),
    ]
    if ambiguous_skill_text:
        skill_data_rows = [
            (1001001, "Same Text One", "Same Text One"),
            (1001002, "Same Text Two", "Same Text Two"),
            (1001003, "Same Text Three", "Same Text Three"),
        ]
    skill_action_rows = [
        (100100101, "LevelUp Disp One", "Action Desc One"),
        (100100103, "LevelUp Disp Two", "Action Desc Two"),
        (100100201, "LevelUp Disp Three", ""),
        (100100202, "", ""),
    ]
    unit_enemy_data_rows = [
        (200100, "Enemy Alpha", "Enemy Comment Alpha"),
        (200101, "Enemy Beta", "Enemy Comment Beta"),
        (200200, "Enemy Gamma", ""),
    ]
    enemy_override_rows = [
        (105790401, "Override Alpha"),
        (105790601, "Override Beta"),
        (105800101, "Override Gamma"),
    ]
    unit_data_rows = [
        (100101, "Unit Alpha", "kana-alpha", "profile-alpha", "motion-a", "extra-a"),
        (100201, "Unit Beta", "kana-beta", "profile-beta", "motion-b", "extra-b"),
        (100301, "Unit Gamma", "kana-gamma", "profile-gamma", "motion-c", "extra-c"),
    ]

    specs = (
        cam.TableAnchorSpec(
            logical_name="unit_comments",
            category="homescreen",
            min_cols=16,
            min_int_cols=12,
            min_text_cols=1,
            pk_arity=1,
            key_column="id",
            primary_anchor_key="id",
            primary_anchor_text="description",
            unit_id_column="unit_id",
            export_fields=("description",),
            column_anchors={
                ("id", "description"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[2]))
                    for r in unit_comments_rows[:3]
                ),
                ("unit_id", "description"): tuple(
                    cam.AnchorDigestPair(r[1], cam.anchor_digest(r[1], r[2]))
                    for r in unit_comments_rows[:3]
                ),
            },
        ),
        cam.TableAnchorSpec(
            logical_name="room_unit_comments",
            category="guildhouse",
            min_cols=9,
            min_int_cols=8,
            min_text_cols=1,
            pk_arity=4,
            key_column="id",
            primary_anchor_key="unit_id",
            primary_anchor_text="description",
            unit_id_column="unit_id",
            export_fields=("description",),
            column_anchors={
                ("unit_id", "description"): tuple(
                    cam.AnchorDigestPair(r[1], cam.anchor_digest(r[1], r[5]))
                    for r in room_unit_comments_rows[:3]
                ),
                ("id", "description"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[5]))
                    for r in room_unit_comments_rows[:3]
                ),
            },
        ),
        cam.TableAnchorSpec(
            logical_name="skill_data",
            category="skill",
            min_cols=48,
            min_int_cols=44,
            min_text_cols=2,
            pk_arity=1,
            key_column="skill_id",
            primary_anchor_key="skill_id",
            primary_anchor_text="name",
            unit_id_column=None,
            export_fields=("name", "description"),
            column_anchors={
                ("skill_id", "name"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1]))
                    for r in skill_data_rows[:3]
                ),
                ("skill_id", "description"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[2]))
                    for r in skill_data_rows[:3]
                ),
            },
        ),
        cam.TableAnchorSpec(
            logical_name="skill_action",
            category="skill",
            min_cols=21,
            min_int_cols=12,
            min_text_cols=2,
            pk_arity=1,
            key_column="action_id",
            primary_anchor_key="action_id",
            primary_anchor_text="level_up_disp",
            unit_id_column=None,
            export_fields=("level_up_disp", "description"),
            column_anchors={
                ("action_id", "level_up_disp"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1]))
                    for r in skill_action_rows[:3]
                ),
                ("action_id", "description"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[2]))
                    for r in skill_action_rows[:3]
                ),
            },
        ),
        cam.TableAnchorSpec(
            logical_name="unit_enemy_data",
            category="monster",
            min_cols=13,
            min_int_cols=10,
            min_text_cols=2,
            pk_arity=1,
            key_column="unit_id",
            primary_anchor_key="unit_id",
            primary_anchor_text="unit_name",
            unit_id_column="unit_id",
            export_fields=("unit_name", "comment"),
            column_anchors={
                ("unit_id", "unit_name"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1]))
                    for r in unit_enemy_data_rows[:3]
                ),
                ("unit_id", "comment"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[2]))
                    for r in unit_enemy_data_rows[:3]
                ),
            },
        ),
        cam.TableAnchorSpec(
            logical_name="enemy_comment_override",
            category="monster",
            min_cols=2,
            min_int_cols=1,
            min_text_cols=1,
            pk_arity=1,
            key_column="enemy_id",
            primary_anchor_key="enemy_id",
            primary_anchor_text="comment",
            unit_id_column=None,
            export_fields=("comment",),
            column_anchors={
                ("enemy_id", "comment"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1]))
                    for r in enemy_override_rows[:3]
                ),
            },
        ),
        cam.TableAnchorSpec(
            logical_name="unit_data",
            category="enrichment",
            min_cols=25,
            min_int_cols=19,
            min_text_cols=5,
            pk_arity=1,
            key_column="unit_id",
            primary_anchor_key="unit_id",
            primary_anchor_text="unit_name",
            unit_id_column="unit_id",
            export_fields=(),
            optional=True,
            column_anchors={
                ("unit_id", "unit_name"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1]))
                    for r in unit_data_rows[:3]
                ),
            },
        ),
    )

    twins_by_logical: dict[str, list[str]] = {}
    conn = sqlite3.connect(db_path)
    try:
        def create_pair(
            logical: str,
            cols_copy1: list[tuple[str, str]],
            cols_copy2: list[tuple[str, str]],
            pk_names: list[str],
            rows_builder,
        ) -> None:
            t1 = "v1_" + _obfuscate_name("copy1", logical)
            t2 = "v1_" + _obfuscate_name("copy2", logical)
            twins_by_logical[logical] = sorted([t1, t2])
            for salt, tname, col_defs in (("copy1", t1, cols_copy1), ("copy2", t2, cols_copy2)):
                mapped = [(_obfuscate_name(salt, name), ctype, name) for name, ctype in col_defs]
                col_sql = ", ".join(f'"{h}" {ct} NOT NULL' for h, ct, _ in mapped)
                pk_sql = ", ".join(f'"{_obfuscate_name(salt, p)}"' for p in pk_names)
                conn.execute(f'CREATE TABLE "{tname}" ({col_sql}, PRIMARY KEY({pk_sql}))')
                rows = rows_builder(salt)
                logical_order = [orig for _h, _ct, orig in mapped]
                placeholders = ", ".join("?" for _ in logical_order)
                cols_insert = ", ".join(f'"{_obfuscate_name(salt, orig)}"' for orig in logical_order)
                conn.executemany(
                    f'INSERT INTO "{tname}" ({cols_insert}) VALUES ({placeholders})',
                    [[row[name] for name in logical_order] for row in rows],
                )

        # 1. unit_comments: 17 cols (> 16 min_cols to test schema-drift tolerance)
        uc_c1 = (
            [("id", "INTEGER"), ("unit_id", "INTEGER"), ("description", "TEXT"), ("future_extra_col", "TEXT")]
            + [(f"pad_{i}", "INTEGER") for i in range(13)]
        )
        uc_c2 = list(reversed(uc_c1))
        def uc_rows(salt: str):
            base = unit_comments_rows[:-1] if (diverge_unit_comments_twin and salt == "copy2") else unit_comments_rows
            out = []
            for r in base:
                d = {f"pad_{i}": i for i in range(13)}
                d.update({"id": r[0], "unit_id": r[1], "description": r[2], "future_extra_col": "future"})
                out.append(d)
            return out
        create_pair("unit_comments", uc_c1, uc_c2, ["id"], uc_rows)

        # 2. room_unit_comments: 10 cols (> 9 min_cols), composite 4-col PK
        rc_c1 = (
            [("id", "INTEGER"), ("unit_id", "INTEGER"), ("trigger", "INTEGER"), ("voice_id", "INTEGER"),
             ("time", "INTEGER"), ("description", "TEXT"), ("future_extra_col", "INTEGER")]
            + [(f"pad_{i}", "INTEGER") for i in range(3)]
        )
        rc_c2 = list(reversed(rc_c1))
        def rc_rows(_salt: str):
            out = []
            for r in room_unit_comments_rows:
                d = {f"pad_{i}": 0 for i in range(3)}
                d.update({"id": r[0], "unit_id": r[1], "trigger": r[2], "voice_id": r[3], "time": r[4],
                          "description": r[5], "future_extra_col": 99})
                out.append(d)
            return out
        create_pair("room_unit_comments", rc_c1, rc_c2, ["unit_id", "trigger", "voice_id", "time"], rc_rows)

        # 3. skill_data: 49 cols (> 48 min_cols)
        sd_c1 = (
            [("skill_id", "INTEGER"), ("name", "TEXT"), ("description", "TEXT"), ("future_real", "REAL")]
            + [(f"pad_{i}", "INTEGER") for i in range(45)]
        )
        sd_c2 = list(reversed(sd_c1))
        def sd_rows(_salt: str):
            out = []
            for r in skill_data_rows:
                d = {f"pad_{i}": 0 for i in range(45)}
                d.update({"skill_id": r[0], "name": r[1], "description": r[2], "future_real": 1.5})
                out.append(d)
            return out
        create_pair("skill_data", sd_c1, sd_c2, ["skill_id"], sd_rows)

        # 4. skill_action: 22 cols (> 21 min_cols)
        if include_skill_action:
            sa_c1 = (
                [("action_id", "INTEGER"), ("level_up_disp", "TEXT"), ("description", "TEXT"), ("future_int", "INTEGER")]
                + [(f"pad_{i}", "INTEGER") for i in range(18)]
            )
            sa_c2 = list(reversed(sa_c1))
            def sa_rows(_salt: str):
                out = []
                for r in skill_action_rows:
                    d = {f"pad_{i}": 0 for i in range(18)}
                    d.update({"action_id": r[0], "level_up_disp": r[1], "description": r[2], "future_int": 7})
                    out.append(d)
                return out
            create_pair("skill_action", sa_c1, sa_c2, ["action_id"], sa_rows)

        # 5. unit_enemy_data: 14 cols (> 13 min_cols)
        ue_c1 = (
            [("unit_id", "INTEGER"), ("unit_name", "TEXT"), ("comment", "TEXT"), ("future_extra", "INTEGER")]
            + [(f"pad_{i}", "INTEGER") for i in range(10)]
        )
        ue_c2 = list(reversed(ue_c1))
        def ue_rows(_salt: str):
            out = []
            for r in unit_enemy_data_rows:
                d = {f"pad_{i}": 0 for i in range(10)}
                d.update({"unit_id": r[0], "unit_name": r[1], "comment": r[2], "future_extra": 1})
                out.append(d)
            return out
        create_pair("unit_enemy_data", ue_c1, ue_c2, ["unit_id"], ue_rows)

        # 6. enemy_comment_override: 3 cols (> 2 min_cols)
        ec_c1 = [("enemy_id", "INTEGER"), ("comment", "TEXT"), ("future_col", "INTEGER")]
        ec_c2 = list(reversed(ec_c1))
        def ec_rows(_salt: str):
            return [{"enemy_id": r[0], "comment": r[1], "future_col": 0} for r in enemy_override_rows]
        create_pair("enemy_comment_override", ec_c1, ec_c2, ["enemy_id"], ec_rows)

        # 7. unit_data: 26 cols (> 25 min_cols)
        ud_c1 = (
            [("unit_id", "INTEGER"), ("unit_name", "TEXT"), ("kana", "TEXT"),
             ("comment", "TEXT"), ("motion", "TEXT"), ("extra_text", "TEXT")]
            + [(f"pad_{i}", "INTEGER") for i in range(20)]
        )
        ud_c2 = list(reversed(ud_c1))
        def ud_rows(_salt: str):
            out = []
            for r in unit_data_rows:
                d = {f"pad_{i}": 0 for i in range(20)}
                d.update({
                    "unit_id": r[0], "unit_name": r[1], "kana": r[2],
                    "comment": r[3], "motion": r[4], "extra_text": r[5],
                })
                out.append(d)
            return out
        create_pair("unit_data", ud_c1, ud_c2, ["unit_id"], ud_rows)

        conn.commit()
    finally:
        conn.close()

    return db_path, specs, twins_by_logical


class CdbAnchorMapTests(unittest.TestCase):
    def test_default_anchor_specs_contain_zero_japanese_dialogue(self) -> None:
        japanese_re = re.compile(
            r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9d]"
        )
        source_text = Path(cam.__file__).read_text(encoding="utf-8")
        self.assertIsNone(japanese_re.search(source_text))
        self.assertEqual(
            [s.logical_name for s in cam.DEFAULT_ANCHOR_SPECS],
            [
                "unit_comments",
                "room_unit_comments",
                "skill_data",
                "skill_action",
                "unit_enemy_data",
                "enemy_comment_override",
                "unit_data",
            ],
        )
        for spec in cam.DEFAULT_ANCHOR_SPECS:
            for pairs in spec.column_anchors.values():
                self.assertEqual(len(pairs), 3)
                for pair in pairs:
                    self.assertRegex(pair.sha256, r"^[0-9a-f]{64}$")

    def test_synthetic_twin_dedup_multi_text_mapping_and_formula_hardening(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs, twins = _build_synthetic_obfuscated_sqlite(tmp_path / "synth.sqlite")
            export_dir = tmp_path / "export_all"

            report = cam.export_cdb_nonstory_texts(
                sqlite_path,
                export_dir,
                export_format="all",
                anchor_specs=specs,
            )

            self.assertEqual(report["outcome"], "complete")
            self.assertEqual(report["exit_code"], 0)
            self.assertEqual(report["anchor_resolution"]["status"], "passed")
            resolved = report["anchor_resolution"]["resolved_tables"]
            for logical_name, expected_twins in twins.items():
                self.assertEqual(resolved[logical_name]["twin_tables"], expected_twins)
                self.assertEqual(resolved[logical_name]["canonical_table"], expected_twins[0])
                self.assertEqual(resolved[logical_name]["twin_count"], 2)
                self.assertTrue(resolved[logical_name]["row_counts_consistent"])

            # Multi-text column mappings resolved unambiguously
            self.assertNotEqual(resolved["skill_data"]["columns"]["name"], resolved["skill_data"]["columns"]["description"])
            self.assertNotEqual(resolved["skill_action"]["columns"]["level_up_disp"], resolved["skill_action"]["columns"]["description"])
            self.assertNotEqual(resolved["unit_enemy_data"]["columns"]["unit_name"], resolved["unit_enemy_data"]["columns"]["comment"])

            # Exact counts (no twin duplication, blank skill/enemy cells skipped)
            by_table = report["exported_row_counts"]["by_table"]
            self.assertEqual(by_table["unit_comments"]["table_rows"], 4)
            self.assertEqual(by_table["unit_comments"]["exported_entries"], 4)
            self.assertEqual(by_table["room_unit_comments"]["table_rows"], 3)
            self.assertEqual(by_table["room_unit_comments"]["exported_entries"], 3)
            self.assertEqual(by_table["skill_data"]["table_rows"], 4)
            self.assertEqual(by_table["skill_data"]["exported_entries"], 6)
            self.assertEqual(by_table["skill_action"]["table_rows"], 4)
            self.assertEqual(by_table["skill_action"]["exported_entries"], 5)
            self.assertEqual(by_table["unit_enemy_data"]["table_rows"], 3)
            self.assertEqual(by_table["unit_enemy_data"]["exported_entries"], 5)
            self.assertEqual(by_table["enemy_comment_override"]["table_rows"], 3)
            self.assertEqual(by_table["enemy_comment_override"]["exported_entries"], 3)

            # Verify CSV/TSV formula neutralization while JSON retains raw strings
            homescreen_json = json.loads((export_dir / "homescreen.json").read_text(encoding="utf-8"))
            self.assertEqual(len(homescreen_json), 4)
            self.assertEqual(homescreen_json[0]["entry_id"], "unit_comments:1001001:description")
            self.assertEqual(homescreen_json[0]["unit_name"], "Unit Alpha")
            self.assertEqual(homescreen_json[1]["source_text"], '=HYPERLINK("https://example.invalid","homescreen beta")')
            self.assertEqual(homescreen_json[3]["unit_id"], 100401)
            self.assertEqual(homescreen_json[3]["unit_name"], "")

            with (export_dir / "homescreen.csv").open("r", encoding="utf-8-sig", newline="") as fh:
                csv_rows = list(csv.DictReader(fh))
            self.assertEqual(tuple(csv_rows[0].keys()), cam.CDB_EXPORT_TABLE_FIELDS)
            self.assertEqual(csv_rows[0]["source_text"], "synthetic homescreen greeting alpha")
            self.assertEqual(csv_rows[1]["source_text"], '\'=HYPERLINK("https://example.invalid","homescreen beta")')
            self.assertEqual(csv_rows[2]["source_text"], "'+SUM(1,2) homescreen gamma")
            self.assertEqual(csv_rows[3]["source_text"], "'@formula homescreen delta")
            self.assertEqual(csv_rows[0]["translation"], "")

            with (export_dir / "guildhouse.tsv").open("r", encoding="utf-8-sig", newline="") as fh:
                tsv_rows = list(csv.DictReader(fh, delimiter="\t"))
            self.assertEqual(tsv_rows[1]["source_text"], "'-2+3 guildhouse line two")
            self.assertEqual(tsv_rows[2]["source_text"], "'\tguildhouse line three")

            # Provenance JSON recorded with output SHA-256s
            prov = json.loads((export_dir / cam.PROVENANCE_FILENAME).read_text(encoding="utf-8"))
            self.assertEqual(prov["input"]["type"], "sqlite")
            self.assertEqual(prov["sqlite"]["sha256"], _sha256_file(sqlite_path))
            for filename, meta in prov["output_files"].items():
                self.assertEqual(_sha256_file(export_dir / filename), meta["sha256"])

    def test_diverging_twin_row_counts_emits_warning_without_duplicating(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs, _ = _build_synthetic_obfuscated_sqlite(
                tmp_path / "diverge.sqlite",
                diverge_unit_comments_twin=True,
            )
            export_dir = tmp_path / "export_diverge"
            report = cam.export_cdb_nonstory_texts(
                sqlite_path,
                export_dir,
                categories=["homescreen"],
                anchor_specs=specs,
            )
            self.assertEqual(report["outcome"], "complete")
            info = report["anchor_resolution"]["resolved_tables"]["unit_comments"]
            self.assertFalse(info["row_counts_consistent"])
            self.assertTrue(any("diverge" in w for w in report["warnings"]))

    def test_unresolved_or_ambiguous_table_fails_cleanly_without_guessing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            missing_db, specs, _ = _build_synthetic_obfuscated_sqlite(
                tmp_path / "missing.sqlite",
                include_skill_action=False,
            )
            export_missing = tmp_path / "out_missing"
            rep_missing = cam.export_cdb_nonstory_texts(
                missing_db,
                export_missing,
                anchor_specs=specs,
            )
            self.assertEqual(rep_missing["outcome"], "failed")
            self.assertEqual(rep_missing["exit_code"], 1)
            self.assertEqual(rep_missing["first_failed_stage"], "anchor_resolution")
            self.assertIn("skill_action", rep_missing["anchor_resolution"]["unresolved_tables"])
            self.assertFalse((export_missing / "skill.csv").exists())
            self.assertTrue((export_missing / cam.PROVENANCE_FILENAME).is_file())

            ambig_db, ambig_specs, _ = _build_synthetic_obfuscated_sqlite(
                tmp_path / "ambig.sqlite",
                ambiguous_skill_text=True,
            )
            export_ambig = tmp_path / "out_ambig"
            rep_ambig = cam.export_cdb_nonstory_texts(
                ambig_db,
                export_ambig,
                categories=["skill"],
                anchor_specs=ambig_specs,
            )
            self.assertEqual(rep_ambig["outcome"], "failed")
            self.assertEqual(rep_ambig["exit_code"], 1)
            self.assertIn("skill_data", rep_ambig["anchor_resolution"]["unresolved_tables"])
            self.assertEqual(
                rep_ambig["anchor_resolution"]["unresolved_tables"]["skill_data"]["reason"],
                "ambiguous_mapping",
            )
            self.assertFalse((export_ambig / "skill.csv").exists())

    def test_cli_export_cdb_text_end_to_end_exit_codes_and_isolation(self) -> None:
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        certificate = make_certificate(private_key.public_key())

        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs, _ = _build_synthetic_obfuscated_sqlite(tmp_path / "synth_src.sqlite")
            sqlite_bytes = sqlite_path.read_bytes()
            cdb_bytes = make_v3_cdb(sqlite_bytes, private_key, compressed=True)
            cdb_path = tmp_path / "masterdata_master_0003.cdb"
            cert_path = tmp_path / "vfs.cert"
            cdb_path.write_bytes(cdb_bytes)
            cert_path.write_bytes(certificate)

            cdb_md5 = hashlib.md5(cdb_bytes).hexdigest()
            cdb_sha = hashlib.sha256(cdb_bytes).hexdigest()
            sqlite_sha = hashlib.sha256(sqlite_bytes).hexdigest()

            out_complete = tmp_path / "cli_complete"
            out_partial = tmp_path / "cli_partial"
            out_failed = tmp_path / "cli_failed"
            out_unsupported = tmp_path / "cli_unsupported"
            retained_sqlite = tmp_path / "retained.sqlite"

            with (
                patch.object(cam, "DEFAULT_ANCHOR_SPECS", specs),
                patch(
                    "src.cli.RuntimeSettings.load",
                    side_effect=AssertionError("CDB text export must not load application settings"),
                ) as load_settings,
                patch(
                    "src.parser_lab._get_unitypy",
                    side_effect=AssertionError("CDB text export must never load UnityPy"),
                ) as get_unitypy,
                redirect_stdout(io.StringIO()),
            ):
                # 1. Exit 0 (complete with cert + full identity + retained sqlite)
                with self.assertRaises(SystemExit) as ex0:
                    cli_main([
                        "--export-cdb-text", str(cdb_path),
                        "--export-dir", str(out_complete),
                        "--export-format", "json",
                        "--export-categories", "homescreen,skill",
                        "--cdb-cert", str(cert_path),
                        "--cdb-output", str(retained_sqlite),
                        "--expected-size", str(len(cdb_bytes)),
                        "--expected-md5", cdb_md5,
                        "--expected-sha256", cdb_sha,
                        "--expected-output-sha256", sqlite_sha,
                    ])
                self.assertEqual(ex0.exception.code, 0)
                self.assertEqual(retained_sqlite.read_bytes(), sqlite_bytes)
                self.assertTrue((out_complete / "homescreen.json").is_file())
                self.assertTrue((out_complete / "skill.json").is_file())
                self.assertFalse((out_complete / "guildhouse.json").exists())
                prov0 = json.loads((out_complete / cam.PROVENANCE_FILENAME).read_text(encoding="utf-8"))
                self.assertEqual(prov0["outcome"], "complete")
                self.assertEqual(prov0["cdb_decryption"]["rsa_signature"]["status"], "verified")
                self.assertEqual(prov0["cdb_decryption"]["aes_gcm"]["status"], "authenticated")
                self.assertTrue(prov0["cdb_decryption"]["output_sqlite_retained"])

                # 2. Exit 2 (partial with --cdb-skip-signature and temp sqlite cleanup)
                with self.assertRaises(SystemExit) as ex2:
                    cli_main([
                        "--export-cdb-text", str(cdb_path),
                        "--export-dir", str(out_partial),
                        "--export-format", "csv",
                        "--cdb-skip-signature",
                    ])
                self.assertEqual(ex2.exception.code, 2)
                prov2 = json.loads((out_partial / cam.PROVENANCE_FILENAME).read_text(encoding="utf-8"))
                self.assertEqual(prov2["outcome"], "partial")
                self.assertEqual(prov2["cdb_decryption"]["rsa_signature"]["status"], "skipped_by_config")
                self.assertFalse(prov2["cdb_decryption"]["output_sqlite_retained"])

                # 3. Exit 1 (failed without cert or skip-signature)
                with self.assertRaises(SystemExit) as ex1:
                    cli_main([
                        "--export-cdb-text", str(cdb_path),
                        "--export-dir", str(out_failed),
                    ])
                self.assertEqual(ex1.exception.code, 1)
                self.assertFalse((out_failed / "homescreen.csv").exists())

                # 4. Exit 3 (unsupported 0004.cdb)
                cdb_0004 = tmp_path / "masterdata_master_0004.cdb"
                cdb_0004.write_bytes(b"\x76\x4e\x6f\xb8" + bytes(400))
                with self.assertRaises(SystemExit) as ex3:
                    cli_main([
                        "--export-cdb-text", str(cdb_0004),
                        "--export-dir", str(out_unsupported),
                    ])
                self.assertEqual(ex3.exception.code, 3)
                self.assertFalse((out_unsupported / "homescreen.csv").exists())

            load_settings.assert_not_called()
            get_unitypy.assert_not_called()
            self.assertEqual(cdb_path.read_bytes(), cdb_bytes)

    def test_overwrite_protection_and_sqlite_identity_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs, _ = _build_synthetic_obfuscated_sqlite(tmp_path / "synth.sqlite")
            export_dir = tmp_path / "out"

            first = cam.export_cdb_nonstory_texts(
                sqlite_path,
                export_dir,
                categories=["homescreen"],
                anchor_specs=specs,
            )
            self.assertEqual(first["outcome"], "complete")
            before_csv = (export_dir / "homescreen.csv").read_bytes()

            # Without overwrite=True, re-exporting to the same export_dir must fail without clobbering
            second = cam.export_cdb_nonstory_texts(
                sqlite_path,
                export_dir,
                categories=["homescreen"],
                anchor_specs=specs,
                overwrite=False,
            )
            self.assertEqual(second["outcome"], "failed")
            self.assertEqual(second["exit_code"], 1)
            self.assertEqual(second["first_failed_stage"], "export_write")
            self.assertEqual((export_dir / "homescreen.csv").read_bytes(), before_csv)

            # Wrong expected SHA-256 on SQLite input must fail cleanly before export
            mismatch_dir = tmp_path / "mismatch"
            third = cam.export_cdb_nonstory_texts(
                sqlite_path,
                mismatch_dir,
                categories=["homescreen"],
                expected_sha256="0" * 64,
                anchor_specs=specs,
            )
            self.assertEqual(third["outcome"], "failed")
            self.assertEqual(third["first_failed_stage"], "manifest_integrity")
            self.assertFalse((mismatch_dir / "homescreen.csv").exists())

    def test_cli_export_argument_validation(self) -> None:
        with self.assertRaises(SystemExit) as ex_no_dir:
            cli_main(["--export-cdb-text", "dummy.cdb"])
        self.assertEqual(ex_no_dir.exception.code, 2)

        with self.assertRaises(SystemExit) as ex_orphan_dir:
            cli_main(["--export-dir", "out_dir"])
        self.assertEqual(ex_orphan_dir.exception.code, 2)

        with self.assertRaises(SystemExit) as ex_bad_cat:
            cli_main([
                "--export-cdb-text", "dummy.cdb",
                "--export-dir", "out_dir",
                "--export-categories", "homescreen,story",
            ])
        self.assertEqual(ex_bad_cat.exception.code, 2)

    def test_real_0003_cdb_nonstory_extraction_and_hash_preservation(self) -> None:
        sample_path = _resolve_cdb_sample_path(REAL_0003_CDB["local_name"])
        if sample_path is None:
            self.skipTest(
                f"External CDB sample not present locally: {REAL_0003_CDB['local_name']}. "
                "Set KYOUKA_CDB_SAMPLE_DIR or place sibling Kyouka-Reference/sample."
            )
        before_sha256 = _sha256_file(sample_path)
        self.assertEqual(before_sha256, REAL_0003_CDB["sha256"])

        with tempfile.TemporaryDirectory() as td:
            export_dir = Path(td) / "real_0003_export"
            report = cam.export_cdb_nonstory_texts(
                sample_path,
                export_dir,
                export_format="csv",
                skip_signature=True,
                expected_size=REAL_0003_CDB["size"],
                expected_md5=REAL_0003_CDB["md5"],
                expected_sha256=REAL_0003_CDB["sha256"],
            )

            self.assertEqual(report["outcome"], "partial")
            self.assertEqual(report["exit_code"], 2)
            self.assertEqual(report["cdb_decryption"]["aes_gcm"]["status"], "authenticated")
            self.assertEqual(report["cdb_decryption"]["rsa_signature"]["status"], "skipped_by_config")
            self.assertEqual(report["sqlite"]["sha256"], REAL_0003_CDB["expected_output_sha256"])
            self.assertEqual(report["anchor_resolution"]["status"], "passed")

            resolved = report["anchor_resolution"]["resolved_tables"]
            for logical in (
                "unit_comments",
                "room_unit_comments",
                "skill_data",
                "skill_action",
                "unit_enemy_data",
                "enemy_comment_override",
                "unit_data",
            ):
                self.assertEqual(resolved[logical]["twin_count"], 2, msg=logical)
                self.assertTrue(resolved[logical]["row_counts_consistent"], msg=logical)

            by_table = report["exported_row_counts"]["by_table"]
            self.assertEqual(by_table["unit_comments"]["table_rows"], 4659)
            self.assertEqual(by_table["unit_comments"]["exported_entries"], 4659)
            self.assertEqual(by_table["room_unit_comments"]["table_rows"], 9373)
            self.assertEqual(by_table["room_unit_comments"]["exported_entries"], 9373)
            self.assertEqual(by_table["skill_data"]["table_rows"], 8192)
            self.assertGreater(by_table["skill_data"]["exported_entries"], 0)
            self.assertEqual(by_table["skill_action"]["table_rows"], 24925)
            self.assertGreater(by_table["skill_action"]["exported_entries"], 0)
            self.assertEqual(by_table["unit_enemy_data"]["table_rows"], 2482)
            self.assertGreater(by_table["unit_enemy_data"]["exported_entries"], 0)
            self.assertEqual(by_table["enemy_comment_override"]["table_rows"], 261)
            self.assertEqual(by_table["enemy_comment_override"]["exported_entries"], 261)

            prov_path = export_dir / cam.PROVENANCE_FILENAME
            self.assertTrue(prov_path.is_file())
            prov = json.loads(prov_path.read_text(encoding="utf-8"))
            self.assertEqual(prov["sqlite"]["sha256"], REAL_0003_CDB["expected_output_sha256"])
            for cat in cam.EXPORT_CATEGORIES:
                csv_file = export_dir / f"{cat}.csv"
                self.assertTrue(csv_file.is_file())
                self.assertEqual(_sha256_file(csv_file), prov["output_files"][f"{cat}.csv"]["sha256"])

        self.assertEqual(_sha256_file(sample_path), before_sha256)

    def test_composite_pk_entry_id_record_key_uniqueness_and_deterministic_ordering(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            db_path = tmp_path / "composite.sqlite"

            # Build room_unit_comments with 4-col composite PK where multiple rows share the same `id` (51)!
            rows = [
                # (id, unit_id, trigger, voice_id, time, description)
                (51, 100401, 2, 4, 5, "guildhouse delta"),
                (51, 100201, 1, 2, 3, "guildhouse alpha"),
                (51, 100201, 1, 2, 9, "guildhouse beta"),
                (101, 100301, 1, 3, 4, "guildhouse gamma"),
            ]
            spec = cam.TableAnchorSpec(
                logical_name="room_unit_comments",
                category="guildhouse",
                min_cols=9,
                min_int_cols=8,
                min_text_cols=1,
                pk_arity=4,
                key_column="id",
                primary_anchor_key="unit_id",
                primary_anchor_text="description",
                unit_id_column="unit_id",
                export_fields=("description",),
                column_anchors={
                    ("unit_id", "description"): (
                        cam.AnchorDigestPair(100201, cam.anchor_digest(100201, "guildhouse alpha")),
                        cam.AnchorDigestPair(100301, cam.anchor_digest(100301, "guildhouse gamma")),
                        cam.AnchorDigestPair(100401, cam.anchor_digest(100401, "guildhouse delta")),
                    ),
                    ("id", "description"): (
                        cam.AnchorDigestPair(51, cam.anchor_digest(51, "guildhouse alpha")),
                        cam.AnchorDigestPair(101, cam.anchor_digest(101, "guildhouse gamma")),
                    ),
                },
            )
            conn = sqlite3.connect(db_path)
            try:
                for salt in ("s1", "s2"):
                    tname = "v1_" + _obfuscate_name(salt, "room_unit_comments")
                    col_names = [
                        ("id", "INTEGER"), ("unit_id", "INTEGER"), ("trigger", "INTEGER"),
                        ("voice_id", "INTEGER"), ("time", "INTEGER"), ("description", "TEXT"),
                        ("p1", "INTEGER"), ("p2", "INTEGER"), ("p3", "INTEGER"),
                    ]
                    if salt == "s2":
                        col_names = list(reversed(col_names))
                    mapped = [(_obfuscate_name(salt, c), t, c) for c, t in col_names]
                    col_sql = ", ".join(f'"{h}" {t} NOT NULL' for h, t, _ in mapped)
                    pk_sql = ", ".join(
                        f'"{_obfuscate_name(salt, p)}"'
                        for p in ("unit_id", "trigger", "voice_id", "time")
                    )
                    conn.execute(f'CREATE TABLE "{tname}" ({col_sql}, PRIMARY KEY({pk_sql}))')
                    for r in rows:
                        d = {"id": r[0], "unit_id": r[1], "trigger": r[2], "voice_id": r[3], "time": r[4], "description": r[5], "p1": 0, "p2": 0, "p3": 0}
                        cols_ins = ", ".join(f'"{_obfuscate_name(salt, c)}"' for _, _, c in mapped)
                        ph = ", ".join("?" for _ in mapped)
                        conn.execute(
                            f'INSERT INTO "{tname}" ({cols_ins}) VALUES ({ph})',
                            [d[c] for _, _, c in mapped],
                        )
                conn.commit()
            finally:
                conn.close()

            out1 = tmp_path / "run1"
            out2 = tmp_path / "run2"
            rep1 = cam.export_cdb_nonstory_texts(
                db_path, out1, categories=["guildhouse"], export_format="json", anchor_specs=(spec,)
            )
            rep2 = cam.export_cdb_nonstory_texts(
                db_path, out2, categories=["guildhouse"], export_format="json", anchor_specs=(spec,)
            )
            self.assertEqual(rep1["outcome"], "complete")
            self.assertEqual(rep2["outcome"], "complete")

            j1 = json.loads((out1 / "guildhouse.json").read_text(encoding="utf-8"))
            j2 = json.loads((out2 / "guildhouse.json").read_text(encoding="utf-8"))
            self.assertEqual(len(j1), 4)
            self.assertEqual(j1, j2)
            entry_ids = [item["entry_id"] for item in j1]
            record_keys = [item["record_key"] for item in j1]
            self.assertEqual(len(set(entry_ids)), 4)
            self.assertEqual(len(set(record_keys)), 4)
            # Ordered strictly by (unit_id, trigger, voice_id, time) ASC
            self.assertEqual(
                [item["source_text"] for item in j1],
                ["guildhouse alpha", "guildhouse beta", "guildhouse gamma", "guildhouse delta"],
            )
            self.assertEqual(entry_ids[0], "room_unit_comments:100201|1|2|3:description")
            self.assertEqual(entry_ids[1], "room_unit_comments:100201|1|2|9:description")

    def test_resolve_default_cdb_export_dir_uses_timestamped_run_subfolder_when_occupied(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            default_dir = Path(td) / "cdb_nonstory_export"
            # Empty / non-existent -> returns default_dir itself
            self.assertEqual(
                cam.resolve_default_cdb_export_dir(default_dir, categories=["homescreen"], export_format="csv", overwrite=False),
                default_dir,
            )

            # Leftover provenance JSON triggers clean run_YYYYMMDD_HHMMSS subfolder
            default_dir.mkdir(parents=True)
            (default_dir / cam.PROVENANCE_FILENAME).write_text("{}", encoding="utf-8")
            sub1 = cam.resolve_default_cdb_export_dir(
                default_dir, categories=["homescreen"], export_format="csv", overwrite=False
            )
            self.assertEqual(sub1.parent, default_dir)
            self.assertTrue(sub1.name.startswith("run_"))

            # Same-second collision creates suffix counter subfolder
            sub1.mkdir(parents=True)
            sub2 = cam.resolve_default_cdb_export_dir(
                default_dir, categories=["homescreen"], export_format="csv", overwrite=False
            )
            self.assertEqual(sub2.parent, default_dir)
            self.assertNotEqual(sub1, sub2)
            self.assertTrue(sub2.name.startswith("run_"))

            # overwrite=True keeps default_dir directly
            self.assertEqual(
                cam.resolve_default_cdb_export_dir(default_dir, categories=["homescreen"], export_format="csv", overwrite=True),
                default_dir,
            )


if __name__ == "__main__":
    unittest.main()
