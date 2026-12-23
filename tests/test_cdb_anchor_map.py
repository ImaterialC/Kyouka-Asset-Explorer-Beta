from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric import rsa

import src.cdb_adapter_anchors as adapter_anchors
import src.cdb_anchor_map as cam
import src.cdb_anchor_specs as anchor_specs
import src.cdb_base_anchors as base_anchors
import src.cdb_export_anchors as export_anchors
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
    def test_anchor_declaration_compatibility_and_validation(self) -> None:
        self.assertIs(cam.AnchorDigestPair, anchor_specs.AnchorDigestPair)
        self.assertIs(cam.CompositeAnchorDigestPair, anchor_specs.CompositeAnchorDigestPair)
        self.assertIs(cam.StrKeyAnchorDigestPair, anchor_specs.StrKeyAnchorDigestPair)
        self.assertIs(cam.TableAnchorSpec, anchor_specs.TableAnchorSpec)
        self.assertIs(cam._validate_unique_anchor_specs, anchor_specs._validate_unique_anchor_specs)
        self.assertIs(cam._PHASE_C2_C3_ANCHOR_SPECS, base_anchors._PHASE_C2_C3_ANCHOR_SPECS)
        self.assertIs(cam.OPTION_A_ANCHOR_SPECS, export_anchors.OPTION_A_ANCHOR_SPECS)
        self.assertIs(cam.DEFAULT_ANCHOR_SPECS, export_anchors.DEFAULT_ANCHOR_SPECS)
        self.assertIs(cam.EXPORT_CATEGORIES, export_anchors.EXPORT_CATEGORIES)
        self.assertEqual(
            cam.DEFAULT_ANCHOR_SPECS,
            base_anchors._PHASE_C2_C3_ANCHOR_SPECS + export_anchors.OPTION_A_ANCHOR_SPECS,
        )
        spec = cam.DEFAULT_ANCHOR_SPECS[0]
        invalid = replace(spec, optional_value_columns=("missing_column",))
        invalid_str_arity = replace(
            spec,
            pk_arity=2,
            str_column_anchors={("k", "t"): (cam.StrKeyAnchorDigestPair("a", "0" * 64),)},
        )
        invalid_str_type = replace(
            spec,
            pk_arity=1,
            str_column_anchors={("k", "t"): (cam.StrKeyAnchorDigestPair(123, "0" * 64),)},  # type: ignore[arg-type]
        )
        for specs in ((spec, spec), (invalid,), (invalid_str_arity,), (invalid_str_type,)):
            with self.subTest(specs=specs):
                with self.assertRaises(cam.CdbError) as ctx:
                    cam._validate_unique_anchor_specs(specs, stage="custom_stage")
                self.assertEqual(ctx.exception.stage, "custom_stage")
                self.assertEqual(ctx.exception.code, "failed")

    def test_adapter_registry_ownership_and_overlap(self) -> None:
        import src.cdb_master_adapter as adapter

        registry = adapter_anchors.MASTER_ADAPTER_ANCHOR_SPECS
        self.assertIs(cam.MASTER_ADAPTER_ANCHOR_SPECS, registry)
        self.assertIs(adapter.MASTER_ADAPTER_ANCHOR_SPECS, registry)
        self.assertIs(cam._build_master_adapter_anchor_specs, adapter_anchors._build_master_adapter_anchor_specs)
        self.assertEqual(len(registry), 380)
        self.assertFalse(any(s.isolate_optional for s in registry[:51]))
        self.assertTrue(all(
            s.optional and s.isolate_optional and s.exact_shape and s.require_twins
            for s in registry[51:]
        ))
        exports = {spec.logical_name: spec for spec in cam.DEFAULT_ANCHOR_SPECS}
        self.assertEqual(len(exports), 39)
        shared = [spec for spec in registry if spec.logical_name in exports]
        self.assertEqual(len(shared), 39)
        self.assertEqual(
            [spec.logical_name for spec in registry[34:51]],
            [s.logical_name for s in cam.OPTION_A_ANCHOR_SPECS if s.logical_name != "caravan_navi_comment"],
        )
        content = {
            "enemy_comment_override", "item_data", "equipment_data", "unique_equipment_data",
            "room_item", "room_item_detail", "emblem_data", "tips", "quest_data",
            "quest_area_data", "daily_mission_data",
        }
        for spec in registry[:34]:
            if spec.logical_name in content:
                self.assertTrue(spec.optional and spec.require_twins)
                self.assertFalse(exports[spec.logical_name].optional)
        self.assertEqual(
            {s.logical_name for s in registry[:34] if not s.optional},
            {"unit_data", "unit_enemy_data", "unit_profile", "unit_comments", "room_unit_comments",
             "skill_data", "skill_action", "unit_skill_data", "story_detail", "event_story_detail",
             "seven_story_data", "dear_story_detail", "tower_story_detail", "caravan_navi_comment",
             "event_navi_comment", "seven_navi_comment"},
        )
        self.assertEqual(
            {spec.logical_name for spec in shared if spec is not exports[spec.logical_name]},
            content | {"unit_comments", "room_unit_comments", "skill_data", "skill_action",
             "unit_enemy_data", "unit_data", "caravan_navi_comment"},
        )

    def test_shape_index_exact_and_legacy_candidates(self) -> None:
        spec = cam.MASTER_ADAPTER_ANCHOR_SPECS[51]
        integers = ("id",) * spec.min_int_cols
        texts = ("text",) * spec.min_text_cols
        exact = cam._TableSchema("v1_a", spec.min_cols, integers, texts, ("id",))
        wider = cam._TableSchema("v1_b", spec.min_cols + 1, integers, texts, ("id",))
        index = cam._SchemaIndex([exact, wider])
        self.assertEqual(index.candidates(spec), [exact])
        self.assertIs(index.candidates(spec), index.candidates(spec))
        self.assertEqual(index.candidates(replace(spec, exact_shape=False)), [exact, wider])

    def test_default_anchor_specs_contain_zero_japanese_dialogue(self) -> None:
        japanese_re = re.compile(
            r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9d]"
        )
        anchor_map = Path(cam.__file__)
        for path in (
            anchor_map,
            anchor_map.with_name("cdb_anchor_specs.py"),
            anchor_map.with_name("cdb_base_anchors.py"),
            anchor_map.with_name("cdb_skill_anchors.py"),
            anchor_map.with_name("cdb_export_anchors.py"),
            anchor_map.with_name("cdb_adapter_anchors.py"),
            anchor_map.with_name("cdb_wave1_data.py"),
            anchor_map.with_name("cdb_wave2_data.py"),
        ):
            with self.subTest(source=path.name):
                self.assertIsNone(japanese_re.search(path.read_text(encoding="utf-8")))
        self.assertEqual(
            cam.EXPORT_CATEGORIES,
            (
                "homescreen",
                "guildhouse",
                "skill",
                "monster",
                "item",
                "equipment",
                "ex_equipment",
                "furniture",
                "caravan",
                "profile_ui",
                "talent_knight",
                "abyss_deep",
            ),
        )
        self.assertEqual(tuple(cam.CATEGORY_LOGICAL_TABLES.keys()), cam.EXPORT_CATEGORIES)
        self.assertEqual(len(cam.DEFAULT_ANCHOR_SPECS), 39)
        self.assertEqual(len(cam.OPTION_A_ANCHOR_SPECS), 18)
        self.assertEqual(len({s.logical_name for s in cam.DEFAULT_ANCHOR_SPECS}), 39)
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
                "item_data",
                "equipment_data",
                "unique_equipment_data",
                "ex_equipment_data",
                "ex_equipment_category",
                "room_item",
                "room_item_detail",
                "caravan_dish",
                "unit_profile",
                "emblem_data",
                "tips",
                "quest_data",
                "quest_area_data",
                "daily_mission_data",
                "talent",
                "talent_quest_data",
                "talent_quest_battle_effect",
                "talent_quest_enemy_parameter",
                "knight_mission_data",
                "unit_role_type",
                "unit_role_mastery_slot_data",
                "abyss_schedule",
                "abyss_quest_data",
                "abyss_battle_effect",
                "abyss_enemy_parameter",
                "tdf_battle_effect",
                "caravan_buddy",
                "caravan_buff_disp",
                "caravan_treasure",
                "caravan_navi_comment",
                "caravan_event_effect",
                "caravan_rival_bonus",
            ],
        )
        # Confirmed exclusions from M-04 Option A remain absent
        default_names = {s.logical_name for s in cam.DEFAULT_ANCHOR_SPECS}
        self.assertNotIn("talent_quest_area_data", default_names)
        self.assertNotIn("talent_skill_title", default_names)
        # Option A single-PK specs keep pk_columns=(), composite spec pins canonical PK order
        for opt_spec in cam.OPTION_A_ANCHOR_SPECS:
            self.assertTrue(opt_spec.optional, msg=opt_spec.logical_name)
            if opt_spec.logical_name == "unit_role_mastery_slot_data":
                self.assertEqual(opt_spec.pk_columns, ("slot_level", "mastery_id"))
            else:
                self.assertEqual(opt_spec.pk_columns, (), msg=opt_spec.logical_name)
        # The expanded registry keeps its own caravan_navi_comment.
        self.assertEqual(len({s.logical_name for s in cam.MASTER_ADAPTER_ANCHOR_SPECS}), 380)
        adapter_by_name = {s.logical_name: s for s in cam.MASTER_ADAPTER_ANCHOR_SPECS}
        default_by_name = {s.logical_name: s for s in cam.DEFAULT_ANCHOR_SPECS}
        self.assertFalse(adapter_by_name["caravan_navi_comment"].optional)
        self.assertIn(("comment_id", "character_id"), adapter_by_name["caravan_navi_comment"].value_column_anchors)
        self.assertIn(("comment_id", "voice_id"), adapter_by_name["caravan_navi_comment"].value_column_anchors)
        self.assertTrue(default_by_name["caravan_navi_comment"].optional)
        self.assertEqual(default_by_name["caravan_navi_comment"].export_fields, ("character_name", "description"))
        for spec in cam.DEFAULT_ANCHOR_SPECS:
            self.assertTrue(
                bool(spec.column_anchors) or bool(spec.composite_column_anchors),
                msg=spec.logical_name,
            )
            for pairs in spec.column_anchors.values():
                self.assertEqual(len(pairs), 3, msg=spec.logical_name)
                for pair in pairs:
                    self.assertRegex(pair.sha256, r"^[0-9a-f]{64}$")
            for pairs in spec.composite_column_anchors.values():
                self.assertEqual(len(pairs), 3, msg=spec.logical_name)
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
                categories=cam.EXPORT_CATEGORIES[:4],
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

    def test_diverging_twin_row_counts_fails_closed_without_guessing(self) -> None:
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
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["exit_code"], 1)
            self.assertEqual(report["first_failed_stage"], "anchor_resolution")
            unresolved = report["anchor_resolution"]["unresolved_tables"]["unit_comments"]
            self.assertEqual(unresolved["reason"], "divergent_twins")
            self.assertFalse(unresolved["row_counts_consistent"])
            self.assertIn("diverge", unresolved["message"])
            self.assertEqual(
                report["anchor_resolution"]["table_statuses"]["unit_comments"],
                "failed",
            )
            self.assertNotIn("unit_comments", report["anchor_resolution"]["resolved_tables"])
            self.assertFalse((export_dir / "homescreen.csv").exists())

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
                categories=cam.EXPORT_CATEGORIES[:4],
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
                        "--export-categories", ",".join(cam.EXPORT_CATEGORIES[:4]),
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
                        "--export-categories", "homescreen,guildhouse,skill,monster",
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
                        "--export-categories", "homescreen,guildhouse,skill,monster",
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
            self.assertEqual(report["anchor_resolution"]["unresolved_tables"], {})
            self.assertEqual(report["warnings"], [])

            resolved = report["anchor_resolution"]["resolved_tables"]
            expected_all_tables = tuple(s.logical_name for s in cam.DEFAULT_ANCHOR_SPECS)
            for logical in expected_all_tables:
                self.assertIn(logical, resolved, msg=logical)
                self.assertEqual(resolved[logical]["twin_count"], 2, msg=logical)
                self.assertTrue(resolved[logical]["row_counts_consistent"], msg=logical)

            by_table = report["exported_row_counts"]["by_table"]
            expected_row_counts = {
                "unit_comments": 4659,
                "room_unit_comments": 9373,
                "skill_data": 8192,
                "skill_action": 24925,
                "unit_enemy_data": 2482,
                "enemy_comment_override": 261,
                "item_data": 1817,
                "equipment_data": 1485,
                "unique_equipment_data": 372,
                "ex_equipment_data": 300,
                "ex_equipment_category": 19,
                "room_item": 464,
                "room_item_detail": 620,
                "caravan_dish": 47,
                "unit_profile": 362,
                "emblem_data": 1657,
                "tips": 191,
                "quest_data": 1385,
                "quest_area_data": 187,
                "daily_mission_data": 164,
                "talent": 5,
                "talent_quest_data": 500,
                "talent_quest_battle_effect": 3487,
                "talent_quest_enemy_parameter": 2568,
                "knight_mission_data": 267,
                "unit_role_type": 8,
                "unit_role_mastery_slot_data": 320,
                "abyss_schedule": 30,
                "abyss_quest_data": 90,
                "abyss_battle_effect": 3063,
                "abyss_enemy_parameter": 1462,
                "tdf_battle_effect": 614,
                "caravan_buddy": 96,
                "caravan_buff_disp": 156,
                "caravan_treasure": 24,
                "caravan_navi_comment": 57,
                "caravan_event_effect": 11,
                "caravan_rival_bonus": 36,
            }
            self.assertEqual(len(expected_row_counts), 38)
            for tbl, expected_rows in expected_row_counts.items():
                self.assertEqual(by_table[tbl]["table_rows"], expected_rows, msg=tbl)
                self.assertGreater(by_table[tbl]["exported_entries"], 0, msg=tbl)

            expected_option_a_and_caravan_entries = {
                "talent": 5,
                "talent_quest_data": 500,
                "talent_quest_battle_effect": 6974,
                "talent_quest_enemy_parameter": 2568,
                "knight_mission_data": 267,
                "unit_role_type": 8,
                "unit_role_mastery_slot_data": 320,
                "abyss_schedule": 30,
                "abyss_quest_data": 90,
                "abyss_battle_effect": 6126,
                "abyss_enemy_parameter": 1462,
                "tdf_battle_effect": 1228,
                "caravan_dish": 235,
                "caravan_buddy": 257,
                "caravan_buff_disp": 156,
                "caravan_treasure": 72,
                "caravan_navi_comment": 114,
                "caravan_event_effect": 11,
                "caravan_rival_bonus": 12,
            }
            for tbl, expected_entries in expected_option_a_and_caravan_entries.items():
                self.assertEqual(by_table[tbl]["exported_entries"], expected_entries, msg=tbl)

            for cat in cam.EXPORT_CATEGORIES:
                self.assertEqual(report["category_statuses"][cat], "resolved", msg=cat)
                self.assertGreater(
                    report["exported_row_counts"]["by_category"][cat]["exported_entries"],
                    0,
                    msg=cat,
                )

            # Verify composite-PK canonical ordering (slot_level, mastery_id) on unit_role_mastery_slot_data
            with (export_dir / "talent_knight.csv").open("r", encoding="utf-8-sig", newline="") as fh:
                tk_rows = list(csv.DictReader(fh))
            mastery_rows = [r for r in tk_rows if r["source_table"] == "unit_role_mastery_slot_data"]
            self.assertEqual(len(mastery_rows), 320)
            self.assertEqual(len({r["entry_id"] for r in mastery_rows}), 320)
            self.assertEqual(len({r["record_key"] for r in mastery_rows}), 320)
            self.assertTrue(mastery_rows[0]["record_key"].startswith("slot_level="))
            self.assertIn(",mastery_id=", mastery_rows[0]["record_key"])

            # Verify caravan_buddy unit_name enrichment (257/257 non-empty)
            with (export_dir / "caravan.csv").open("r", encoding="utf-8-sig", newline="") as fh:
                caravan_rows = list(csv.DictReader(fh))
            buddy_rows = [r for r in caravan_rows if r["source_table"] == "caravan_buddy"]
            self.assertEqual(len(buddy_rows), 257)
            self.assertTrue(all(bool(r["unit_name"]) for r in buddy_rows))

            # Verify composite-PK uniqueness on room_item_detail in furniture.csv
            with (export_dir / "furniture.csv").open("r", encoding="utf-8-sig", newline="") as fh:
                furn_rows = list(csv.DictReader(fh))
            rid_rows = [r for r in furn_rows if r["source_table"] == "room_item_detail"]
            self.assertEqual(len(rid_rows), 620)
            self.assertEqual(len({r["entry_id"] for r in rid_rows}), 620)
            self.assertEqual(len({r["record_key"] for r in rid_rows}), 620)
            self.assertTrue(rid_rows[0]["record_key"].startswith("room_item_id="))
            self.assertIn(",level=", rid_rows[0]["record_key"])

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

            # Unrelated files in default_dir do NOT trigger a run_YYYYMMDD_HHMMSS subfolder
            default_dir.mkdir(parents=True)
            (default_dir / "notes.txt").write_text("unrelated", encoding="utf-8")
            (default_dir / "item.csv").write_text("unrelated", encoding="utf-8")
            self.assertEqual(
                cam.resolve_default_cdb_export_dir(
                    default_dir, categories=["homescreen"], export_format="csv", overwrite=False
                ),
                default_dir,
            )

            # Leftover provenance JSON triggers clean run_YYYYMMDD_HHMMSS subfolder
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

    @staticmethod
    def _build_synthetic_all_10_categories_db(
        db_path: Path,
        *,
        include_optional_tables: bool = True,
        empty_optional_tables: bool = False,
        ambiguous_optional_caravan: bool = False,
        stale_optional_caravan_secondary: bool = False,
        omit_ex_equipment_category: bool = False,
        omit_unrelated_tips: bool = False,
    ) -> tuple[Path, tuple[cam.TableAnchorSpec, ...]]:
        """Build a synthetic obfuscated v1_<hash> SQLite covering all 10 categories (20 text + unit_data)."""
        base_db, base_specs, _ = _build_synthetic_obfuscated_sqlite(db_path)

        # Synthetic Phase C3 table fixtures (pure English/ASCII)
        item_rows = [
            (20000, "Item Name A", "Item Desc A", "2020/01/01", "2099/01/01"),
            (20001, "Item Name B", "Item Desc B", "2020/01/01", "2099/01/01"),
            (20002, "Item Name C", "Item Desc C", "2020/01/01", "2099/01/01"),
        ]
        equip_rows = [
            (101011, "Equip Name A", "Equip Desc A"),
            (101071, "Equip Name B", "Equip Desc B"),
            (101101, "Equip Name C", "Equip Desc C"),
        ]
        uequip_rows = [
            (130011, "UEquip Name A", "UEquip Desc A", "2020/01/01"),
            (130021, "UEquip Name B", "UEquip Desc B", "2020/01/01"),
            (130031, "UEquip Name C", "UEquip Desc C", "2020/01/01"),
        ]
        ex_equip_rows = [
            (4101101, "EX Name A", "EX Desc A"),
            (4101201, "EX Name B", "EX Desc B"),
            (4101202, "EX Name C", "EX Desc C"),
        ]
        ex_cat_rows = [
            (101, "EX Cat A", "EX Base A", "EX Outline A"),
            (102, "EX Cat B", "EX Base B", "EX Outline B"),
            (103, "EX Cat C", "EX Base C", "EX Outline C"),
        ]
        room_item_rows = [
            (1, "Furniture A", "2020/01/01", "2099/01/01", ""),
            (3, "Furniture B", "2020/01/01", "2099/01/01", ""),
            (4, "Furniture C", "2020/01/01", "2099/01/01", ""),
        ]
        # Note duplicate room_item_id=1 across levels 1 and 2 + swapped PK order (room_item_id, level)
        room_item_detail_rows = [
            (1, 1, "Room Detail 1-L1"),
            (1, 2, "Room Detail 1-L2"),
            (3, 1, "Room Detail 3-L1"),
            (101, 1, "Room Detail 101-L1"),
        ]
        if ambiguous_optional_caravan:
            caravan_rows = [
                (52001, "Dup", "Dup", "Desc1", "Eff1", "Sub1"),
                (52002, "Dup2", "Dup2", "Desc2", "Eff2", "Sub2"),
                (52003, "Dup3", "Dup3", "Desc3", "Eff3", "Sub3"),
            ]
        else:
            caravan_rows = [
                (52001, "Dish A", "Line A", "Dish Desc A", "Effect A", "Sub Effect A"),
                (52002, "Dish B", "Line B", "Dish Desc B", "Effect B", "Sub Effect B"),
                (52003, "Dish C", "Line C", "Dish Desc C", "Effect C", "Sub Effect C"),
            ]
        unit_profile_rows = [
            (100101, "Unit Alpha", "Catch A", "Self A", "Guild A", "Fav A", "Voice A", "Race A", "14", "150", "40", "A", "M1", "D11", "G01"),
            (100201, "Unit Beta", "Catch B", "Self B", "Guild B", "Fav B", "Voice B", "Race B", "15", "155", "42", "B", "M2", "D22", "G02"),
            (100301, "Unit Gamma", "Catch C", "Self C", "Guild C", "Fav C", "Voice C", "Race C", "16", "160", "44", "O", "M3", "D30", "G03"),
        ]
        emblem_rows = [
            (10000001, "Emblem A", "2020/01/01", "2099/01/01"),
            (10101001, "Emblem B", "2020/01/01", "2099/01/01"),
            (10101002, "Emblem C", "2020/01/01", "2099/01/01"),
        ]
        tips_rows = [
            (4100101, "Tip A"),
            (4100201, "Tip B"),
            (4100301, "Tip C"),
        ]
        quest_rows = [
            (11001001, "Quest A"),
            (11001002, "Quest B"),
            (11001003, "Quest C"),
        ]
        quest_area_rows = [
            (11018, "Area A", "Display Area A", "que_1", "sheet_1", "2020/01/01", "2099/01/01"),
            (11019, "Area B", "Display Area B", "que_2", "sheet_2", "2020/01/01", "2099/01/01"),
            (11020, "Area C", "Display Area C", "que_3", "sheet_3", "2020/01/01", "2099/01/01"),
        ]
        daily_rows = [
            (11001001, "Daily A", "2020/01/01", "2099/01/01"),
            (11001002, "Daily B", "2020/01/01", "2099/01/01"),
            (11001003, "Daily C", "2020/01/01", "2099/01/01"),
        ]

        c3_specs = (
            cam.TableAnchorSpec(
                logical_name="item_data",
                category="item",
                min_cols=12,
                min_int_cols=8,
                min_text_cols=4,
                pk_arity=1,
                key_column="item_id",
                primary_anchor_key="item_id",
                primary_anchor_text="item_name",
                export_fields=("item_name", "description"),
                column_anchors={
                    ("item_id", "item_name"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1])) for r in item_rows),
                    ("item_id", "description"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[2])) for r in item_rows),
                },
            ),
            cam.TableAnchorSpec(
                logical_name="equipment_data",
                category="equipment",
                min_cols=31,
                min_int_cols=12,
                min_text_cols=2,
                pk_arity=1,
                key_column="equipment_id",
                primary_anchor_key="equipment_id",
                primary_anchor_text="equipment_name",
                export_fields=("equipment_name", "description"),
                column_anchors={
                    ("equipment_id", "equipment_name"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1])) for r in equip_rows),
                    ("equipment_id", "description"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[2])) for r in equip_rows),
                },
            ),
            cam.TableAnchorSpec(
                logical_name="unique_equipment_data",
                category="equipment",
                min_cols=27,
                min_int_cols=7,
                min_text_cols=3,
                pk_arity=1,
                key_column="equipment_id",
                primary_anchor_key="equipment_id",
                primary_anchor_text="equipment_name",
                export_fields=("equipment_name", "description"),
                column_anchors={
                    ("equipment_id", "equipment_name"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1])) for r in uequip_rows),
                    ("equipment_id", "description"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[2])) for r in uequip_rows),
                },
            ),
            cam.TableAnchorSpec(
                logical_name="ex_equipment_data",
                category="ex_equipment",
                min_cols=48,
                min_int_cols=46,
                min_text_cols=2,
                pk_arity=1,
                key_column="ex_equipment_id",
                primary_anchor_key="ex_equipment_id",
                primary_anchor_text="name",
                optional=True,
                export_fields=("name", "description"),
                column_anchors={
                    ("ex_equipment_id", "name"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1])) for r in ex_equip_rows),
                    ("ex_equipment_id", "description"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[2])) for r in ex_equip_rows),
                },
            ),
            cam.TableAnchorSpec(
                logical_name="ex_equipment_category",
                category="ex_equipment",
                min_cols=5,
                min_int_cols=2,
                min_text_cols=3,
                pk_arity=1,
                key_column="category",
                primary_anchor_key="category",
                primary_anchor_text="category_name",
                optional=True,
                export_fields=("category_name", "category_base", "outline"),
                column_anchors={
                    ("category", "category_name"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1])) for r in ex_cat_rows),
                    ("category", "category_base"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[2])) for r in ex_cat_rows),
                    ("category", "outline"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[3])) for r in ex_cat_rows),
                },
            ),
            cam.TableAnchorSpec(
                logical_name="room_item",
                category="furniture",
                min_cols=19,
                min_int_cols=15,
                min_text_cols=4,
                pk_arity=1,
                key_column="id",
                primary_anchor_key="id",
                primary_anchor_text="name",
                export_fields=("name",),
                column_anchors={
                    ("id", "name"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1])) for r in room_item_rows),
                },
            ),
            cam.TableAnchorSpec(
                logical_name="room_item_detail",
                category="furniture",
                min_cols=13,
                min_int_cols=12,
                min_text_cols=1,
                pk_arity=2,
                key_column="room_item_id",
                primary_anchor_key="room_item_id",
                primary_anchor_text="item_detail",
                pk_columns=("room_item_id", "level"),
                export_fields=("item_detail",),
                column_anchors={},
                composite_column_anchors={
                    (("room_item_id", "level"), "item_detail"): tuple(
                        cam.CompositeAnchorDigestPair((r[0], r[1]), cam.anchor_digest_composite((r[0], r[1]), r[2]))
                        for r in room_item_detail_rows[1:]
                    ),
                },
            ),
            cam.TableAnchorSpec(
                logical_name="caravan_dish",
                category="caravan",
                min_cols=17,
                min_int_cols=12,
                min_text_cols=5,
                pk_arity=1,
                key_column="dish_id",
                primary_anchor_key="dish_id",
                primary_anchor_text="name",
                optional=True,
                export_fields=("name", "new_line_name", "description", "effect_description", "sub_effect_description"),
                column_anchors={
                    ("dish_id", "name"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1])) for r in caravan_rows),
                    ("dish_id", "new_line_name"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[2])) for r in caravan_rows),
                    ("dish_id", "description"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[3])) for r in caravan_rows),
                    ("dish_id", "effect_description"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[4])) for r in caravan_rows),
                    ("dish_id", "sub_effect_description"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[5])) for r in caravan_rows),
                },
            ),
            cam.TableAnchorSpec(
                logical_name="unit_profile",
                category="profile_ui",
                min_cols=16,
                min_int_cols=2,
                min_text_cols=14,
                pk_arity=1,
                key_column="unit_id",
                primary_anchor_key="unit_id",
                primary_anchor_text="unit_name",
                unit_id_column="unit_id",
                export_fields=(
                    "unit_name", "catch_copy", "self_text", "guild", "favorite", "voice",
                    "race", "age", "height", "weight", "blood_type", "birth_month", "birth_day",
                ),
                column_anchors={
                    ("unit_id", fname): tuple(
                        cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[idx]))
                        for r in unit_profile_rows
                    )
                    for idx, fname in enumerate(
                        (
                            "unit_name", "catch_copy", "self_text", "guild", "favorite", "voice",
                            "race", "age", "height", "weight", "blood_type", "birth_month", "birth_day",
                        ),
                        start=1,
                    )
                },
            ),
            cam.TableAnchorSpec(
                logical_name="emblem_data",
                category="profile_ui",
                min_cols=8,
                min_int_cols=5,
                min_text_cols=3,
                pk_arity=1,
                key_column="emblem_id",
                primary_anchor_key="emblem_id",
                primary_anchor_text="emblem_name",
                export_fields=("emblem_name",),
                column_anchors={
                    ("emblem_id", "emblem_name"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1])) for r in emblem_rows),
                },
            ),
            cam.TableAnchorSpec(
                logical_name="tips",
                category="profile_ui",
                min_cols=4,
                min_int_cols=3,
                min_text_cols=1,
                pk_arity=1,
                key_column="id",
                primary_anchor_key="id",
                primary_anchor_text="title",
                export_fields=("title",),
                column_anchors={
                    ("id", "title"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1])) for r in tips_rows),
                },
            ),
            cam.TableAnchorSpec(
                logical_name="quest_data",
                category="profile_ui",
                min_cols=53,
                min_int_cols=41,
                min_text_cols=9,
                pk_arity=1,
                key_column="quest_id",
                primary_anchor_key="quest_id",
                primary_anchor_text="quest_name",
                export_fields=("quest_name",),
                column_anchors={
                    ("quest_id", "quest_name"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1])) for r in quest_rows),
                },
            ),
            cam.TableAnchorSpec(
                logical_name="quest_area_data",
                category="profile_ui",
                min_cols=8,
                min_int_cols=2,
                min_text_cols=6,
                pk_arity=1,
                key_column="area_id",
                primary_anchor_key="area_id",
                primary_anchor_text="area_name",
                export_fields=("area_name", "area_display_name"),
                column_anchors={
                    ("area_id", "area_name"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1])) for r in quest_area_rows),
                    ("area_id", "area_display_name"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[2])) for r in quest_area_rows),
                },
            ),
            cam.TableAnchorSpec(
                logical_name="daily_mission_data",
                category="profile_ui",
                min_cols=17,
                min_int_cols=14,
                min_text_cols=3,
                pk_arity=1,
                key_column="daily_mission_id",
                primary_anchor_key="daily_mission_id",
                primary_anchor_text="description",
                export_fields=("description",),
                column_anchors={
                    ("daily_mission_id", "description"): tuple(cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[1])) for r in daily_rows),
                },
            ),
        )

        conn = sqlite3.connect(base_db)
        try:
            def add_pair(logical: str, col_defs: list[tuple[str, str]], pk_names: list[str], data_rows: list[dict[str, object]]) -> None:
                t1 = "v1_" + _obfuscate_name("c3a", logical)
                t2 = "v1_" + _obfuscate_name("c3b", logical)
                for salt, tname, defs in (("c3a", t1, col_defs), ("c3b", t2, list(reversed(col_defs)))):
                    mapped = [(_obfuscate_name(salt, name), ctype, name) for name, ctype in defs]
                    col_sql = ", ".join(f'"{h}" {ct} NOT NULL' for h, ct, _ in mapped)
                    pk_sql = ", ".join(f'"{_obfuscate_name(salt, p)}"' for p in pk_names)
                    conn.execute(f'CREATE TABLE "{tname}" ({col_sql}, PRIMARY KEY({pk_sql}))')
                    order = [orig for _h, _ct, orig in mapped]
                    ph = ", ".join("?" for _ in order)
                    cols_ins = ", ".join(f'"{_obfuscate_name(salt, orig)}"' for orig in order)
                    conn.executemany(
                        f'INSERT INTO "{tname}" ({cols_ins}) VALUES ({ph})',
                        [[row[name] for name in order] for row in data_rows],
                    )

            add_pair(
                "item_data",
                [("item_id", "INTEGER"), ("item_name", "TEXT"), ("description", "TEXT"), ("start_time", "TEXT"), ("end_time", "TEXT")]
                + [(f"p{i}", "INTEGER") for i in range(7)],
                ["item_id"],
                [{**{f"p{i}": 0 for i in range(7)}, "item_id": r[0], "item_name": r[1], "description": r[2], "start_time": r[3], "end_time": r[4]} for r in item_rows],
            )
            add_pair(
                "equipment_data",
                [("equipment_id", "INTEGER"), ("equipment_name", "TEXT"), ("description", "TEXT")]
                + [(f"p{i}", "INTEGER") for i in range(11)] + [(f"r{i}", "REAL") for i in range(17)],
                ["equipment_id"],
                [{**{f"p{i}": 0 for i in range(11)}, **{f"r{i}": 0.0 for i in range(17)}, "equipment_id": r[0], "equipment_name": r[1], "description": r[2]} for r in equip_rows],
            )
            add_pair(
                "unique_equipment_data",
                [("equipment_id", "INTEGER"), ("equipment_name", "TEXT"), ("description", "TEXT"), ("release_time", "TEXT")]
                + [(f"p{i}", "INTEGER") for i in range(6)] + [(f"r{i}", "REAL") for i in range(17)],
                ["equipment_id"],
                [{**{f"p{i}": 0 for i in range(6)}, **{f"r{i}": 0.0 for i in range(17)}, "equipment_id": r[0], "equipment_name": r[1], "description": r[2], "release_time": r[3]} for r in uequip_rows],
            )
            if include_optional_tables:
                add_pair(
                    "ex_equipment_data",
                    [("ex_equipment_id", "INTEGER"), ("name", "TEXT"), ("description", "TEXT")]
                    + [(f"p{i}", "INTEGER") for i in range(45)],
                    ["ex_equipment_id"],
                    [] if empty_optional_tables else [{**{f"p{i}": 0 for i in range(45)}, "ex_equipment_id": r[0], "name": r[1], "description": r[2]} for r in ex_equip_rows],
                )
                if not omit_ex_equipment_category:
                    add_pair(
                        "ex_equipment_category",
                        [("category", "INTEGER"), ("category_name", "TEXT"), ("category_base", "TEXT"), ("outline", "TEXT"), ("p0", "INTEGER")],
                        ["category"],
                        [] if empty_optional_tables else [{"p0": 0, "category": r[0], "category_name": r[1], "category_base": r[2], "outline": r[3]} for r in ex_cat_rows],
                    )
                caravan_db_rows = (
                    []
                    if empty_optional_tables
                    else [
                        {
                            **{f"p{i}": 0 for i in range(11)},
                            "dish_id": r[0],
                            "name": r[1],
                            "new_line_name": r[2],
                            "description": (
                                f"Revised {r[3]}" if stale_optional_caravan_secondary else r[3]
                            ),
                            "effect_description": r[4],
                            "sub_effect_description": r[5],
                        }
                        for r in caravan_rows
                    ]
                )
                add_pair(
                    "caravan_dish",
                    [("dish_id", "INTEGER"), ("name", "TEXT"), ("new_line_name", "TEXT"), ("description", "TEXT"), ("effect_description", "TEXT"), ("sub_effect_description", "TEXT")]
                    + [(f"p{i}", "INTEGER") for i in range(11)],
                    ["dish_id"],
                    caravan_db_rows,
                )
            add_pair(
                "room_item",
                [("id", "INTEGER"), ("name", "TEXT"), ("shop_start", "TEXT"), ("shop_end", "TEXT"), ("shop_new_disp_end", "TEXT")]
                + [(f"p{i}", "INTEGER") for i in range(14)],
                ["id"],
                [{**{f"p{i}": 0 for i in range(14)}, "id": r[0], "name": r[1], "shop_start": r[2], "shop_end": r[3], "shop_new_disp_end": r[4]} for r in room_item_rows],
            )
            add_pair(
                "room_item_detail",
                [("room_item_id", "INTEGER"), ("level", "INTEGER"), ("item_detail", "TEXT")]
                + [(f"p{i}", "INTEGER") for i in range(10)],
                ["room_item_id", "level"],
                [{**{f"p{i}": 0 for i in range(10)}, "room_item_id": r[0], "level": r[1], "item_detail": r[2]} for r in room_item_detail_rows],
            )
            add_pair(
                "unit_profile",
                [
                    ("unit_id", "INTEGER"), ("voice_id", "INTEGER"),
                    ("unit_name", "TEXT"), ("catch_copy", "TEXT"), ("self_text", "TEXT"),
                    ("guild", "TEXT"), ("favorite", "TEXT"), ("voice", "TEXT"),
                    ("race", "TEXT"), ("age", "TEXT"), ("height", "TEXT"),
                    ("weight", "TEXT"), ("blood_type", "TEXT"), ("birth_month", "TEXT"),
                    ("birth_day", "TEXT"), ("guild_id", "TEXT"),
                ],
                ["unit_id"],
                [{
                    "unit_id": r[0], "voice_id": 1, "unit_name": r[1], "catch_copy": r[2],
                    "self_text": r[3], "guild": r[4], "favorite": r[5], "voice": r[6],
                    "race": r[7], "age": r[8], "height": r[9], "weight": r[10],
                    "blood_type": r[11], "birth_month": r[12], "birth_day": r[13], "guild_id": r[14],
                } for r in unit_profile_rows],
            )
            add_pair(
                "emblem_data",
                [("emblem_id", "INTEGER"), ("emblem_name", "TEXT"), ("start_time", "TEXT"), ("end_time", "TEXT")]
                + [(f"p{i}", "INTEGER") for i in range(4)],
                ["emblem_id"],
                [{**{f"p{i}": 0 for i in range(4)}, "emblem_id": r[0], "emblem_name": r[1], "start_time": r[2], "end_time": r[3]} for r in emblem_rows],
            )
            if not omit_unrelated_tips:
                add_pair(
                    "tips",
                    [("id", "INTEGER"), ("title", "TEXT"), ("p0", "INTEGER"), ("p1", "INTEGER")],
                    ["id"],
                    [{"p0": 0, "p1": 0, "id": r[0], "title": r[1]} for r in tips_rows],
                )
            add_pair(
                "quest_data",
                [("quest_id", "INTEGER"), ("quest_name", "TEXT")]
                + [(f"t{i}", "TEXT") for i in range(8)]
                + [(f"p{i}", "INTEGER") for i in range(40)]
                + [(f"r{i}", "REAL") for i in range(3)],
                ["quest_id"],
                [{**{f"t{i}": "t" for i in range(8)}, **{f"p{i}": 0 for i in range(40)}, **{f"r{i}": 0.0 for i in range(3)}, "quest_id": r[0], "quest_name": r[1]} for r in quest_rows],
            )
            add_pair(
                "quest_area_data",
                [("area_id", "INTEGER"), ("area_name", "TEXT"), ("area_display_name", "TEXT"), ("que_id", "TEXT"), ("sheet_id", "TEXT"), ("start_time", "TEXT"), ("end_time", "TEXT"), ("p0", "INTEGER")],
                ["area_id"],
                [{"p0": 0, "area_id": r[0], "area_name": r[1], "area_display_name": r[2], "que_id": r[3], "sheet_id": r[4], "start_time": r[5], "end_time": r[6]} for r in quest_area_rows],
            )
            add_pair(
                "daily_mission_data",
                [("daily_mission_id", "INTEGER"), ("description", "TEXT"), ("start_time", "TEXT"), ("end_time", "TEXT")]
                + [(f"p{i}", "INTEGER") for i in range(13)],
                ["daily_mission_id"],
                [{**{f"p{i}": 0 for i in range(13)}, "daily_mission_id": r[0], "description": r[1], "start_time": r[2], "end_time": r[3]} for r in daily_rows],
            )
            conn.commit()
        finally:
            conn.close()

        return base_db, tuple((*base_specs, *c3_specs))

    def test_synthetic_all_10_categories_20_tables_and_room_item_detail_composite_pk(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs = self._build_synthetic_all_10_categories_db(tmp_path / "all10.sqlite")
            export_dir = tmp_path / "export_all10"

            fixture_categories = cam.EXPORT_CATEGORIES[:10]
            report = cam.export_cdb_nonstory_texts(
                sqlite_path,
                export_dir,
                categories=fixture_categories,
                export_format="all",
                anchor_specs=specs,
            )
            self.assertEqual(report["outcome"], "complete")
            self.assertEqual(report["exit_code"], 0)
            self.assertEqual(report["anchor_resolution"]["status"], "passed")
            self.assertEqual(len(report["exported_row_counts"]["by_table"]), 20)
            for cat in fixture_categories:
                self.assertEqual(report["category_statuses"][cat], "resolved")
                self.assertTrue((export_dir / f"{cat}.csv").is_file())
                self.assertTrue((export_dir / f"{cat}.tsv").is_file())
                self.assertTrue((export_dir / f"{cat}.json").is_file())
            for unconfigured_cat in cam.EXPORT_CATEGORIES[10:]:
                self.assertNotIn(unconfigured_cat, report["category_statuses"])
                self.assertFalse((export_dir / f"{unconfigured_cat}.csv").exists())

            # room_item_detail composite-PK uniqueness (room_item_id=1 repeated for level=1,2)
            furn_json = json.loads((export_dir / "furniture.json").read_text(encoding="utf-8"))
            detail_entries = [row for row in furn_json if row["source_table"] == "room_item_detail"]
            self.assertEqual(len(detail_entries), 4)
            self.assertEqual(
                [row["entry_id"] for row in detail_entries],
                [
                    "room_item_detail:1|1:item_detail",
                    "room_item_detail:1|2:item_detail",
                    "room_item_detail:3|1:item_detail",
                    "room_item_detail:101|1:item_detail",
                ],
            )
            self.assertEqual(
                [row["record_key"] for row in detail_entries],
                [
                    "room_item_id=1,level=1",
                    "room_item_id=1,level=2",
                    "room_item_id=3,level=1",
                    "room_item_id=101,level=1",
                ],
            )

            # unit_profile enriched with unit_name from unit_data
            prof_json = json.loads((export_dir / "profile_ui.json").read_text(encoding="utf-8"))
            up_entries = [row for row in prof_json if row["source_table"] == "unit_profile"]
            self.assertEqual(len(up_entries), 3 * 13)
            self.assertEqual(up_entries[0]["unit_id"], 100101)
            self.assertEqual(up_entries[0]["unit_name"], "Unit Alpha")

    def test_optional_missing_and_zero_row_tables_do_not_fail_export_and_record_status(self) -> None:
        for mode_name, empty_opt in (("absent", False), ("zero_rows", True)):
            with self.subTest(mode=mode_name):
                with tempfile.TemporaryDirectory() as td:
                    tmp_path = Path(td)
                    sqlite_path, specs = self._build_synthetic_all_10_categories_db(
                        tmp_path / f"{mode_name}.sqlite",
                        include_optional_tables=empty_opt,
                        empty_optional_tables=empty_opt,
                    )
                    export_dir = tmp_path / "out_opt"
                    report = cam.export_cdb_nonstory_texts(
                        sqlite_path,
                        export_dir,
                        categories=cam.EXPORT_CATEGORIES[:10],
                        export_format="csv",
                        anchor_specs=specs,
                    )
                    self.assertEqual(report["outcome"], "complete")
                    self.assertEqual(report["exit_code"], 0)
                    self.assertEqual(report["category_statuses"]["ex_equipment"], "optional_missing")
                    self.assertEqual(report["category_statuses"]["caravan"], "optional_missing")
                    self.assertEqual(report["table_statuses"]["ex_equipment_data"], "optional_missing")
                    self.assertEqual(report["table_statuses"]["ex_equipment_category"], "optional_missing")
                    self.assertEqual(report["table_statuses"]["caravan_dish"], "optional_missing")
                    self.assertFalse((export_dir / "ex_equipment.csv").exists())
                    self.assertFalse((export_dir / "caravan.csv").exists())
                    self.assertTrue((export_dir / "item.csv").is_file())
                    self.assertTrue(any("optional_missing" in line or "caravan_dish" in line for line in report["warnings"]))
                    summary_txt = cam.format_cdb_export_summary(report)
                    self.assertIn("[optional_missing]", summary_txt)
                    prov = json.loads((export_dir / cam.PROVENANCE_FILENAME).read_text(encoding="utf-8"))
                    self.assertEqual(prov["category_statuses"]["caravan"], "optional_missing")

    def test_ambiguous_optional_table_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs = self._build_synthetic_all_10_categories_db(
                tmp_path / "ambig_opt.sqlite",
                ambiguous_optional_caravan=True,
            )
            export_dir = tmp_path / "out_ambig_opt"
            report = cam.export_cdb_nonstory_texts(
                sqlite_path,
                export_dir,
                categories=["caravan"],
                anchor_specs=specs,
            )
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["exit_code"], 1)
            self.assertEqual(report["first_failed_stage"], "anchor_resolution")
            self.assertIn("caravan_dish", report["anchor_resolution"]["unresolved_tables"])
            self.assertEqual(report["category_statuses"]["caravan"], "failed")
            self.assertFalse((export_dir / "caravan.csv").exists())

    def test_category_scoped_resolution_ignores_missing_unrelated_tables(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs = self._build_synthetic_all_10_categories_db(
                tmp_path / "missing_tips.sqlite",
                omit_unrelated_tips=True,
            )
            export_dir = tmp_path / "out_item_only"
            report = cam.export_cdb_nonstory_texts(
                sqlite_path,
                export_dir,
                categories=["item"],
                anchor_specs=specs,
            )
            self.assertEqual(report["outcome"], "complete")
            self.assertEqual(report["exit_code"], 0)
            self.assertEqual(list(report["anchor_resolution"]["resolved_tables"].keys()), ["item_data"])
            self.assertTrue((export_dir / "item.csv").is_file())

    def test_cli_export_categories_all_and_c3_subset(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs = self._build_synthetic_all_10_categories_db(tmp_path / "cli_c3.sqlite")
            out_all = tmp_path / "cli_all"
            out_sub = tmp_path / "cli_sub"

            with (
                patch.object(cam, "DEFAULT_ANCHOR_SPECS", specs),
                redirect_stdout(io.StringIO()),
            ):
                with self.assertRaises(SystemExit) as ex_all:
                    cli_main([
                        "--export-cdb-text", str(sqlite_path),
                        "--export-dir", str(out_all),
                        "--export-categories", ",".join(cam.EXPORT_CATEGORIES[:10]),
                    ])
                self.assertEqual(ex_all.exception.code, 0)
                for cat in cam.EXPORT_CATEGORIES[:10]:
                    self.assertTrue((out_all / f"{cat}.csv").is_file(), msg=cat)
                for unconfigured_cat in cam.EXPORT_CATEGORIES[10:]:
                    self.assertFalse((out_all / f"{unconfigured_cat}.csv").exists(), msg=unconfigured_cat)

                with self.assertRaises(SystemExit) as ex_sub:
                    cli_main([
                        "--export-cdb-text", str(sqlite_path),
                        "--export-dir", str(out_sub),
                        "--export-categories", "item,furniture",
                    ])
                self.assertEqual(ex_sub.exception.code, 0)
                self.assertTrue((out_sub / "item.csv").is_file())
                self.assertTrue((out_sub / "furniture.csv").is_file())
                self.assertFalse((out_sub / "homescreen.csv").exists())

    def test_resolve_cdb_anchor_map_honors_explicit_required_tables_for_optional_spec(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs = self._build_synthetic_all_10_categories_db(
                tmp_path / "req_override.sqlite",
                include_optional_tables=False,
            )
            res = cam.resolve_cdb_anchor_map(
                sqlite_path,
                required_tables=["caravan_dish"],
                anchor_specs=specs,
            )
            self.assertEqual(res["status"], "failed")
            self.assertEqual(res["table_statuses"]["caravan_dish"], "failed")
            self.assertIn("caravan_dish", res["unresolved_tables"])
            self.assertEqual(res["unresolved_tables"]["caravan_dish"]["reason"], "no_matching_table")

    def test_optional_table_secondary_anchor_miss_downgrades_with_warning_while_required_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs = self._build_synthetic_all_10_categories_db(
                tmp_path / "stale_caravan.sqlite",
                stale_optional_caravan_secondary=True,
            )
            export_dir = tmp_path / "out_stale_caravan"
            report = cam.export_cdb_nonstory_texts(
                sqlite_path,
                export_dir,
                categories=["item", "caravan"],
                export_format="csv",
                anchor_specs=specs,
            )
            self.assertEqual(report["outcome"], "complete")
            self.assertEqual(report["exit_code"], 0)
            self.assertEqual(report["category_statuses"]["caravan"], "optional_missing")
            self.assertEqual(report["table_statuses"]["caravan_dish"], "optional_missing")
            self.assertEqual(report["category_statuses"]["item"], "resolved")
            self.assertTrue((export_dir / "item.csv").is_file())
            self.assertFalse((export_dir / "caravan.csv").exists())
            self.assertTrue(
                any(
                    "caravan_dish" in w and "secondary anchor verification" in w
                    for w in report["warnings"]
                ),
                msg=report["warnings"],
            )

            # Required tables with a secondary anchor miss must still fail closed.
            req_fail = cam.resolve_cdb_anchor_map(
                sqlite_path,
                categories=["caravan"],
                required_tables=["caravan_dish"],
                anchor_specs=specs,
            )
            self.assertEqual(req_fail["status"], "failed")
            self.assertEqual(req_fail["table_statuses"]["caravan_dish"], "failed")
            self.assertIn("caravan_dish", req_fail["unresolved_tables"])
            self.assertEqual(req_fail["unresolved_tables"]["caravan_dish"]["reason"], "secondary_anchor_miss")

    def test_mixed_optional_category_coverage_reports_partial_status(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs = self._build_synthetic_all_10_categories_db(
                tmp_path / "mixed_ex.sqlite",
                omit_ex_equipment_category=True,
            )
            export_dir = tmp_path / "out_mixed_ex"
            report = cam.export_cdb_nonstory_texts(
                sqlite_path,
                export_dir,
                categories=["ex_equipment"],
                export_format="csv",
                anchor_specs=specs,
            )
            self.assertEqual(report["outcome"], "complete")
            self.assertEqual(report["exit_code"], 0)
            self.assertEqual(report["table_statuses"]["ex_equipment_data"], "resolved")
            self.assertEqual(report["table_statuses"]["ex_equipment_category"], "optional_missing")
            self.assertEqual(report["category_statuses"]["ex_equipment"], "partial")
            self.assertEqual(
                report["exported_row_counts"]["by_category"]["ex_equipment"]["status"],
                "partial",
            )
            self.assertTrue((export_dir / "ex_equipment.csv").is_file())
            with (export_dir / "ex_equipment.csv").open("r", encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 6)
            self.assertTrue(all(r["source_table"] == "ex_equipment_data" for r in rows))
            self.assertIn("ex_equipment [partial]", cam.format_cdb_export_summary(report))

            # Custom anchor_specs omitting ex_equipment_category groups active_specs dynamically -> resolved cleanly.
            specs_without_cat = tuple(s for s in specs if s.logical_name != "ex_equipment_category")
            out_custom = tmp_path / "out_custom_omitted"
            rep_custom = cam.export_cdb_nonstory_texts(
                sqlite_path,
                out_custom,
                categories=["ex_equipment"],
                export_format="csv",
                anchor_specs=specs_without_cat,
            )
            self.assertEqual(rep_custom["outcome"], "complete")
            self.assertEqual(rep_custom["category_statuses"]["ex_equipment"], "resolved")
            self.assertNotIn("ex_equipment_category", rep_custom["exported_row_counts"]["by_table"])
            self.assertEqual(
                rep_custom["exported_row_counts"]["by_category"]["ex_equipment"]["status"],
                "resolved",
            )

            # Making ex_equipment_category required while absent fails consistently across statuses and counts.
            from dataclasses import replace

            specs_required_cat = tuple(
                replace(s, optional=False) if s.logical_name == "ex_equipment_category" else s
                for s in specs
            )
            out_req_fail = tmp_path / "out_required_missing"
            rep_req_fail = cam.export_cdb_nonstory_texts(
                sqlite_path,
                out_req_fail,
                categories=["ex_equipment"],
                export_format="csv",
                anchor_specs=specs_required_cat,
            )
            self.assertEqual(rep_req_fail["outcome"], "failed")
            self.assertEqual(rep_req_fail["category_statuses"]["ex_equipment"], "failed")
            self.assertEqual(rep_req_fail["table_statuses"]["ex_equipment_category"], "failed")

    def test_secondary_composite_column_anchors_resolve_and_export_deterministically(self) -> None:
        rows = [
            (100201, 1, "Title Alpha", "Desc Alpha"),
            (100201, 2, "Title Beta", "Desc Beta"),
            (100301, 1, "Title Gamma", "Desc Gamma"),
        ]
        spec = cam.TableAnchorSpec(
            logical_name="room_unit_comments",
            category="guildhouse",
            min_cols=6,
            min_int_cols=4,
            min_text_cols=2,
            pk_arity=2,
            key_column="unit_id",
            primary_anchor_key="unit_id",
            primary_anchor_text="title",
            pk_columns=("unit_id", "trigger"),
            export_fields=("title", "description"),
            column_anchors={},
            composite_column_anchors={
                (("unit_id", "trigger"), "title"): tuple(
                    cam.CompositeAnchorDigestPair(
                        (r[0], r[1]), cam.anchor_digest_composite((r[0], r[1]), r[2])
                    )
                    for r in rows
                ),
                (("unit_id", "trigger"), "description"): tuple(
                    cam.CompositeAnchorDigestPair(
                        (r[0], r[1]), cam.anchor_digest_composite((r[0], r[1]), r[3])
                    )
                    for r in rows
                ),
            },
        )
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            db_path = tmp_path / "comp2text.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                for salt in ("c1", "c2"):
                    tname = "v1_" + _obfuscate_name(salt, "room_unit_comments")
                    cols = [
                        ("unit_id", "INTEGER"),
                        ("trigger", "INTEGER"),
                        ("title", "TEXT"),
                        ("description", "TEXT"),
                        ("p0", "INTEGER"),
                        ("p1", "INTEGER"),
                    ]
                    if salt == "c2":
                        cols = list(reversed(cols))
                    mapped = [(_obfuscate_name(salt, c), t, c) for c, t in cols]
                    col_sql = ", ".join(f'"{h}" {t} NOT NULL' for h, t, _ in mapped)
                    pk_sql = ", ".join(
                        f'"{_obfuscate_name(salt, p)}"' for p in ("unit_id", "trigger")
                    )
                    conn.execute(f'CREATE TABLE "{tname}" ({col_sql}, PRIMARY KEY({pk_sql}))')
                    ins_cols = ", ".join(f'"{_obfuscate_name(salt, c)}"' for _, _, c in mapped)
                    ph = ", ".join("?" for _ in mapped)
                    for r in rows:
                        d = {"unit_id": r[0], "trigger": r[1], "title": r[2], "description": r[3], "p0": 0, "p1": 0}
                        conn.execute(
                            f'INSERT INTO "{tname}" ({ins_cols}) VALUES ({ph})',
                            [d[c] for _, _, c in mapped],
                        )
                conn.commit()
            finally:
                conn.close()

            out1 = tmp_path / "out1"
            out2 = tmp_path / "out2"
            rep1 = cam.export_cdb_nonstory_texts(
                db_path, out1, categories=["guildhouse"], export_format="json", anchor_specs=(spec,)
            )
            rep2 = cam.export_cdb_nonstory_texts(
                db_path, out2, categories=["guildhouse"], export_format="json", anchor_specs=(spec,)
            )
            self.assertEqual(rep1["outcome"], "complete")
            self.assertEqual(rep2["outcome"], "complete")
            resolved_cols = rep1["anchor_resolution"]["resolved_tables"]["room_unit_comments"]["columns"]
            self.assertEqual(set(resolved_cols.keys()), {"unit_id", "trigger", "title", "description"})
            j1 = json.loads((out1 / "guildhouse.json").read_text(encoding="utf-8"))
            j2 = json.loads((out2 / "guildhouse.json").read_text(encoding="utf-8"))
            self.assertEqual(j1, j2)
            self.assertEqual(len(j1), 6)
            self.assertEqual(
                [(item["field"], item["source_text"]) for item in j1],
                [
                    ("title", "Title Alpha"),
                    ("description", "Desc Alpha"),
                    ("title", "Title Beta"),
                    ("description", "Desc Beta"),
                    ("title", "Title Gamma"),
                    ("description", "Desc Gamma"),
                ],
            )

    def test_duplicate_logical_name_specs_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs, _ = _build_synthetic_obfuscated_sqlite(tmp_path / "dup_spec.sqlite")
            dup_specs = (*specs, specs[0])
            with self.assertRaises(cam.CdbError) as ctx:
                cam.resolve_cdb_anchor_map(sqlite_path, anchor_specs=dup_specs)
            self.assertEqual(ctx.exception.stage, "anchor_resolution")

            rep = cam.export_cdb_nonstory_texts(
                sqlite_path,
                tmp_path / "out_dup",
                categories=["homescreen"],
                anchor_specs=dup_specs,
            )
            self.assertEqual(rep["outcome"], "failed")
            self.assertEqual(rep["exit_code"], 1)
            self.assertEqual(rep["first_failed_stage"], "export_config")
            self.assertIn("Duplicate TableAnchorSpec", rep["message"])

    def test_cross_spec_physical_table_collision_fails_closed(self) -> None:
        rows = [
            (1, "Alpha"),
            (2, "Beta"),
            (3, "Gamma"),
        ]
        spec_a = cam.TableAnchorSpec(
            logical_name="collision_alpha",
            category="talent_knight",
            min_cols=2,
            min_int_cols=1,
            min_text_cols=1,
            pk_arity=1,
            key_column="id",
            primary_anchor_key="id",
            primary_anchor_text="name",
            optional=True,
            export_fields=("name",),
            column_anchors={
                ("id", "name"): tuple(cam.AnchorDigestPair(k, cam.anchor_digest(k, v)) for k, v in rows),
            },
        )
        spec_b = cam.TableAnchorSpec(
            logical_name="collision_beta",
            category="abyss_deep",
            min_cols=2,
            min_int_cols=1,
            min_text_cols=1,
            pk_arity=1,
            key_column="id",
            primary_anchor_key="id",
            primary_anchor_text="name",
            optional=True,
            export_fields=("name",),
            column_anchors={
                ("id", "name"): tuple(cam.AnchorDigestPair(k, cam.anchor_digest(k, v)) for k, v in rows),
            },
        )
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            db_path = tmp_path / "collide.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                for salt in ("x1", "x2"):
                    tname = "v1_" + _obfuscate_name(salt, "shared_phys")
                    c_id = _obfuscate_name(salt, "id")
                    c_name = _obfuscate_name(salt, "name")
                    conn.execute(
                        f'CREATE TABLE "{tname}" ("{c_id}" INTEGER NOT NULL, "{c_name}" TEXT NOT NULL, PRIMARY KEY("{c_id}"))'
                    )
                    conn.executemany(
                        f'INSERT INTO "{tname}" ("{c_id}", "{c_name}") VALUES (?, ?)',
                        rows,
                    )
                conn.commit()
            finally:
                conn.close()

            res = cam.resolve_cdb_anchor_map(db_path, anchor_specs=(spec_a, spec_b))
            self.assertEqual(res["status"], "failed")
            self.assertEqual(res["resolved_tables"], {})
            self.assertEqual(res["table_statuses"]["collision_alpha"], "failed")
            self.assertEqual(res["table_statuses"]["collision_beta"], "failed")
            self.assertEqual(
                res["unresolved_tables"]["collision_alpha"]["reason"],
                "physical_table_collision",
            )
            self.assertEqual(
                res["unresolved_tables"]["collision_beta"]["reason"],
                "physical_table_collision",
            )

    def test_composite_pk_canonical_ordering_ignores_swapped_physical_pk_order(self) -> None:
        # Mirror unit_role_mastery_slot_data: logical PK (slot_level, mastery_id)
        # vs decoded 0003.cdb physical PK (mastery_id, slot_level).
        rows = [
            (2, 10101, "Slot 2 Mastery 10101"),
            (1, 10102, "Slot 1 Mastery 10102"),
            (1, 10101, "Slot 1 Mastery 10101"),
        ]
        spec = cam.TableAnchorSpec(
            logical_name="unit_role_mastery_slot_data",
            category="talent_knight",
            min_cols=4,
            min_int_cols=3,
            min_text_cols=1,
            pk_arity=2,
            key_column="slot_level",
            primary_anchor_key="slot_level",
            primary_anchor_text="name",
            optional=True,
            pk_columns=("slot_level", "mastery_id"),
            export_fields=("name",),
            column_anchors={},
            composite_column_anchors={
                (("slot_level", "mastery_id"), "name"): tuple(
                    cam.CompositeAnchorDigestPair(
                        (r[0], r[1]), cam.anchor_digest_composite((r[0], r[1]), r[2])
                    )
                    for r in rows
                ),
            },
        )
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            db_path = tmp_path / "swapped_pk.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                for salt in ("p1", "p2"):
                    tname = "v1_" + _obfuscate_name(salt, "unit_role_mastery_slot_data")
                    c_slot = _obfuscate_name(salt, "slot_level")
                    c_mast = _obfuscate_name(salt, "mastery_id")
                    c_name = _obfuscate_name(salt, "name")
                    c_pad = _obfuscate_name(salt, "pad")
                    conn.execute(
                        f'CREATE TABLE "{tname}" ("{c_mast}" INTEGER NOT NULL, "{c_slot}" INTEGER NOT NULL, '
                        f'"{c_name}" TEXT NOT NULL, "{c_pad}" INTEGER NOT NULL, '
                        f'PRIMARY KEY("{c_mast}", "{c_slot}"))'
                    )
                    conn.executemany(
                        f'INSERT INTO "{tname}" ("{c_slot}", "{c_mast}", "{c_name}", "{c_pad}") VALUES (?, ?, ?, 0)',
                        rows,
                    )
                conn.commit()
            finally:
                conn.close()

            out_dir = tmp_path / "out_swapped"
            rep = cam.export_cdb_nonstory_texts(
                db_path,
                out_dir,
                categories=["talent_knight"],
                export_format="json",
                anchor_specs=(spec,),
            )
            self.assertEqual(rep["outcome"], "complete")
            entries = json.loads((out_dir / "talent_knight.json").read_text(encoding="utf-8"))
            self.assertEqual(
                [e["record_key"] for e in entries],
                [
                    "slot_level=1,mastery_id=10101",
                    "slot_level=1,mastery_id=10102",
                    "slot_level=2,mastery_id=10101",
                ],
            )
            self.assertEqual(
                [e["entry_id"] for e in entries],
                [
                    "unit_role_mastery_slot_data:1|10101:name",
                    "unit_role_mastery_slot_data:1|10102:name",
                    "unit_role_mastery_slot_data:2|10101:name",
                ],
            )

    def test_export_groups_active_specs_dynamically_for_custom_category_specs(self) -> None:
        custom_rows = [
            (1, "Custom Caravan A"),
            (2, "Custom Caravan B"),
            (3, "Custom Caravan C"),
        ]
        custom_spec = cam.TableAnchorSpec(
            logical_name="custom_caravan_extra",
            category="caravan",
            min_cols=2,
            min_int_cols=1,
            min_text_cols=1,
            pk_arity=1,
            key_column="id",
            primary_anchor_key="id",
            primary_anchor_text="text",
            export_fields=("text",),
            column_anchors={
                ("id", "text"): tuple(cam.AnchorDigestPair(k, cam.anchor_digest(k, v)) for k, v in custom_rows),
            },
        )
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            db_path = tmp_path / "custom_group.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                for salt in ("g1", "g2"):
                    tname = "v1_" + _obfuscate_name(salt, "custom_caravan_extra")
                    c_id = _obfuscate_name(salt, "id")
                    c_txt = _obfuscate_name(salt, "text")
                    conn.execute(
                        f'CREATE TABLE "{tname}" ("{c_id}" INTEGER NOT NULL, "{c_txt}" TEXT NOT NULL, PRIMARY KEY("{c_id}"))'
                    )
                    conn.executemany(
                        f'INSERT INTO "{tname}" ("{c_id}", "{c_txt}") VALUES (?, ?)',
                        custom_rows,
                    )
                conn.commit()
            finally:
                conn.close()

            out_dir = tmp_path / "out_custom_group"
            rep = cam.export_cdb_nonstory_texts(
                db_path,
                out_dir,
                categories=["caravan"],
                export_format="json",
                anchor_specs=(custom_spec,),
            )
            self.assertEqual(rep["outcome"], "complete")
            self.assertEqual(rep["category_statuses"]["caravan"], "resolved")
            self.assertEqual(rep["exported_row_counts"]["by_table"]["custom_caravan_extra"]["exported_entries"], 3)
            exported = json.loads((out_dir / "caravan.json").read_text(encoding="utf-8"))
            self.assertEqual(len(exported), 3)
            self.assertEqual(exported[0]["source_table"], "custom_caravan_extra")

    def test_explicit_required_table_absent_from_scoped_specs_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs, _ = _build_synthetic_obfuscated_sqlite(tmp_path / "req_absent.sqlite")

            # Completely unknown required_tables entry must fail closed.
            res_unknown = cam.resolve_cdb_anchor_map(
                sqlite_path,
                required_tables=["nonexistent_logical_table"],
                anchor_specs=specs,
            )
            self.assertEqual(res_unknown["status"], "failed")
            self.assertEqual(res_unknown["table_statuses"]["nonexistent_logical_table"], "failed")
            self.assertIn("nonexistent_logical_table", res_unknown["unresolved_tables"])
            self.assertEqual(
                res_unknown["unresolved_tables"]["nonexistent_logical_table"]["reason"],
                "unconfigured_required_table",
            )

            # A table excluded by category scoping must also fail closed when explicitly required.
            res_out_of_scope = cam.resolve_cdb_anchor_map(
                sqlite_path,
                categories=["homescreen"],
                required_tables=["skill_data"],
                anchor_specs=specs,
            )
            self.assertEqual(res_out_of_scope["status"], "failed")
            self.assertEqual(res_out_of_scope["table_statuses"]["skill_data"], "failed")
            self.assertEqual(
                res_out_of_scope["unresolved_tables"]["skill_data"]["reason"],
                "unconfigured_required_table",
            )

    def test_unconfigured_requested_category_fails_closed_in_export_and_sqlite_helper(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs = self._build_synthetic_all_10_categories_db(tmp_path / "unconf_cat.sqlite")
            out_dir = tmp_path / "out_unconf"

            # Requesting a category with zero specs in active_specs must fail closed.
            rep = cam.export_cdb_nonstory_texts(
                sqlite_path,
                out_dir,
                categories=["talent_knight"],
                anchor_specs=specs,
            )
            self.assertEqual(rep["outcome"], "failed")
            self.assertEqual(rep["exit_code"], 1)
            self.assertEqual(rep["first_failed_stage"], "export_config")
            self.assertEqual(rep["category_statuses"]["talent_knight"], "failed")
            self.assertFalse((out_dir / "talent_knight.csv").exists())

            # Requesting all 12 categories with only 10-category specs must fail closed.
            rep_all = cam.export_cdb_nonstory_texts(
                sqlite_path,
                tmp_path / "out_unconf_all",
                categories=None,
                anchor_specs=specs,
            )
            self.assertEqual(rep_all["outcome"], "failed")
            self.assertEqual(rep_all["exit_code"], 1)
            self.assertEqual(rep_all["first_failed_stage"], "export_config")
            for missing_cat in cam.EXPORT_CATEGORIES[10:]:
                self.assertEqual(rep_all["category_statuses"][missing_cat], "failed")

            # Direct _export_categories_from_sqlite call must also fail closed rather than optional_missing.
            anchor_res = cam.resolve_cdb_anchor_map(
                sqlite_path,
                categories=cam.EXPORT_CATEGORIES[:10],
                anchor_specs=specs,
            )
            self.assertEqual(anchor_res["status"], "passed")
            direct_dir = tmp_path / "out_direct"
            direct_dir.mkdir()
            with self.assertRaises(cam.CdbError) as ctx:
                cam._export_categories_from_sqlite(
                    sqlite_path,
                    direct_dir,
                    categories=("abyss_deep",),
                    formats=("csv",),
                    anchor_result=anchor_res,
                    anchor_specs=specs,
                    overwrite=False,
                    limits=cam.ReadLimits(),
                )
            self.assertEqual(ctx.exception.stage, "export_config")

    def test_canonical_pk_columns_rejects_duplicates_and_arity_mismatch(self) -> None:
        base_spec = cam.TableAnchorSpec(
            logical_name="dup_pk_test",
            category="furniture",
            min_cols=3,
            min_int_cols=2,
            min_text_cols=1,
            pk_arity=2,
            key_column="room_item_id",
            primary_anchor_key="room_item_id",
            primary_anchor_text="item_detail",
            pk_columns=("room_item_id", "room_item_id"),
            export_fields=("item_detail",),
            column_anchors={},
        )
        col_map = {"room_item_id": "p_id", "level": "p_lvl", "item_detail": "p_txt"}

        # Duplicate names in spec.pk_columns must be rejected (fallback to mapped physical PKs).
        dup_logical, dup_phys = cam._canonical_pk_columns(base_spec, col_map, ("p_id",))
        self.assertEqual(dup_logical, ("room_item_id",))
        self.assertEqual(dup_phys, ("p_id",))

        # Arity mismatch against raw_phys_pk_cols (extra duplicate) must be rejected.
        arity_spec = cam.TableAnchorSpec(
            logical_name="arity_pk_test",
            category="furniture",
            min_cols=3,
            min_int_cols=2,
            min_text_cols=1,
            pk_arity=2,
            key_column="room_item_id",
            primary_anchor_key="room_item_id",
            primary_anchor_text="item_detail",
            pk_columns=("room_item_id", "level", "room_item_id"),
            export_fields=("item_detail",),
            column_anchors={},
        )
        ar_logical, ar_phys = cam._canonical_pk_columns(arity_spec, col_map, ("p_lvl", "p_id"))
        self.assertEqual(ar_logical, ("level", "room_item_id"))
        self.assertEqual(ar_phys, ("p_lvl", "p_id"))

        # Empty raw_phys_pk_cols with duplicate spec.pk_columns must also be rejected.
        empty_logical, empty_phys = cam._canonical_pk_columns(base_spec, col_map, ())
        self.assertEqual(empty_logical, ())
        self.assertEqual(empty_phys, ())

    def test_optional_table_failure_message_does_not_hardcode_required(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            sqlite_path, specs = self._build_synthetic_all_10_categories_db(
                tmp_path / "ambig_opt_msg.sqlite",
                ambiguous_optional_caravan=True,
            )
            report = cam.export_cdb_nonstory_texts(
                sqlite_path,
                tmp_path / "out_ambig_opt_msg",
                categories=["caravan"],
                anchor_specs=specs,
            )
            self.assertEqual(report["outcome"], "failed")
            self.assertNotIn("required", report["message"].casefold())
            self.assertIn("caravan_dish", report["message"])

    def test_value_column_anchors_and_master_adapter_spec_digests_are_valid(self) -> None:
        # Both DEFAULT_ANCHOR_SPECS and MASTER_ADAPTER_ANCHOR_SPECS have unique logical names and valid SHA-256 digests.
        for registry_name, registry in (
            ("DEFAULT_ANCHOR_SPECS", cam.DEFAULT_ANCHOR_SPECS),
            ("MASTER_ADAPTER_ANCHOR_SPECS", cam.MASTER_ADAPTER_ANCHOR_SPECS),
        ):
            validated = cam._validate_unique_anchor_specs(registry, stage="anchor_resolution")
            self.assertEqual(len(validated), len(registry), msg=registry_name)
            for spec in validated:
                for pairs in spec.column_anchors.values():
                    for pair in pairs:
                        self.assertEqual(len(pair.sha256), 64, msg=f"{registry_name}:{spec.logical_name}")
                        self.assertTrue(all(c in "0123456789abcdef" for c in pair.sha256))
                for pairs in spec.composite_column_anchors.values():
                    for pair in pairs:
                        self.assertEqual(len(pair.sha256), 64, msg=f"{registry_name}:{spec.logical_name}")
                        self.assertTrue(all(c in "0123456789abcdef" for c in pair.sha256))
                for pairs in spec.value_column_anchors.values():
                    for pair in pairs:
                        self.assertEqual(len(pair.sha256), 64, msg=f"{registry_name}:{spec.logical_name}")
                        self.assertTrue(all(c in "0123456789abcdef" for c in pair.sha256))

        # Verify value_column_anchors resolves non-text integer/float columns accurately.
        val_rows = [
            (100101, 100101, 1, "Alpha"),
            (100201, 100201, 2, "Beta"),
            (100301, 100301, 3, "Gamma"),
        ]
        val_spec = cam.TableAnchorSpec(
            logical_name="unit_data",
            category="enrichment",
            min_cols=4,
            min_int_cols=3,
            min_text_cols=1,
            pk_arity=1,
            key_column="unit_id",
            primary_anchor_key="unit_id",
            primary_anchor_text="unit_name",
            export_fields=(),
            column_anchors={
                ("unit_id", "unit_name"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest(r[0], r[3])) for r in val_rows
                ),
            },
            value_column_anchors={
                ("unit_id", "prefab_id"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest_value(r[0], r[1])) for r in val_rows
                ),
                ("unit_id", "motion_type"): tuple(
                    cam.AnchorDigestPair(r[0], cam.anchor_digest_value(r[0], r[2])) for r in val_rows
                ),
            },
        )
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "val_anchor.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                for salt in ("va1", "va2"):
                    tname = "v1_" + _obfuscate_name(salt, "unit_data")
                    c_uid = _obfuscate_name(salt, "unit_id")
                    c_pref = _obfuscate_name(salt, "prefab_id")
                    c_mot = _obfuscate_name(salt, "motion_type")
                    c_name = _obfuscate_name(salt, "unit_name")
                    conn.execute(
                        f'CREATE TABLE "{tname}" ("{c_uid}" INTEGER PRIMARY KEY, '
                        f'"{c_pref}" INTEGER NOT NULL, "{c_mot}" INTEGER NOT NULL, "{c_name}" TEXT NOT NULL)'
                    )
                    conn.executemany(
                        f'INSERT INTO "{tname}" ("{c_uid}", "{c_pref}", "{c_mot}", "{c_name}") VALUES (?, ?, ?, ?)',
                        val_rows,
                    )
                conn.commit()
            finally:
                conn.close()

            res = cam.resolve_cdb_anchor_map(db_path, anchor_specs=(val_spec,))
            self.assertEqual(res["status"], "passed")
            cols = res["resolved_tables"]["unit_data"]["columns"]
            self.assertIn("prefab_id", cols)
            self.assertIn("motion_type", cols)

    def test_cli_export_categories_talent_knight_and_abyss_deep(self) -> None:
        tk_rows = [(1, "Fire Talent"), (2, "Water Talent"), (3, "Wind Talent")]
        ad_rows = [(10, "Deep Abyss I"), (11, "Deep Abyss II"), (12, "Deep Abyss III")]
        tk_spec = cam.TableAnchorSpec(
            logical_name="talent",
            category="talent_knight",
            min_cols=2,
            min_int_cols=1,
            min_text_cols=1,
            pk_arity=1,
            key_column="talent_id",
            primary_anchor_key="talent_id",
            primary_anchor_text="talent_name",
            export_fields=("talent_name",),
            column_anchors={
                ("talent_id", "talent_name"): tuple(
                    cam.AnchorDigestPair(k, cam.anchor_digest(k, v)) for k, v in tk_rows
                ),
            },
        )
        ad_spec = cam.TableAnchorSpec(
            logical_name="abyss_schedule",
            category="abyss_deep",
            min_cols=2,
            min_int_cols=1,
            min_text_cols=1,
            pk_arity=1,
            key_column="abyss_id",
            primary_anchor_key="abyss_id",
            primary_anchor_text="title",
            export_fields=("title",),
            column_anchors={
                ("abyss_id", "title"): tuple(
                    cam.AnchorDigestPair(k, cam.anchor_digest(k, v)) for k, v in ad_rows
                ),
            },
        )
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            db_path = tmp_path / "option_a_cli.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                for salt in ("oa1", "oa2"):
                    t_tk = "v1_" + _obfuscate_name(salt, "talent")
                    conn.execute(
                        f'CREATE TABLE "{t_tk}" ("k" INTEGER PRIMARY KEY, "v" TEXT NOT NULL)'
                    )
                    conn.executemany(f'INSERT INTO "{t_tk}" ("k", "v") VALUES (?, ?)', tk_rows)

                    t_ad = "v1_" + _obfuscate_name(salt, "abyss_schedule")
                    conn.execute(
                        f'CREATE TABLE "{t_ad}" ("k" INTEGER PRIMARY KEY, "v" TEXT NOT NULL)'
                    )
                    conn.executemany(f'INSERT INTO "{t_ad}" ("k", "v") VALUES (?, ?)', ad_rows)
                conn.commit()
            finally:
                conn.close()

            out_dir = tmp_path / "cli_option_a"
            with (
                patch.object(cam, "DEFAULT_ANCHOR_SPECS", (tk_spec, ad_spec)),
                redirect_stdout(io.StringIO()),
            ):
                with self.assertRaises(SystemExit) as ex:
                    cli_main([
                        "--export-cdb-text", str(db_path),
                        "--export-dir", str(out_dir),
                        "--export-categories", "talent_knight,abyss_deep",
                    ])
                self.assertEqual(ex.exception.code, 0)
            self.assertTrue((out_dir / "talent_knight.csv").is_file())
            self.assertTrue((out_dir / "abyss_deep.csv").is_file())
            self.assertFalse((out_dir / "homescreen.csv").exists())

    def test_cli_export_scope_validation_report_distinctness_and_default_dir_collisions(self) -> None:
        # --export-scope without --export-cdb-text fails cleanly without altering legacy error wording.
        err_buf = io.StringIO()
        with redirect_stderr(err_buf), self.assertRaises(SystemExit) as ex_scope:
            cli_main(["--export-scope", "full_jp"])
        self.assertEqual(ex_scope.exception.code, 2)
        self.assertIn("--export-scope requires --export-cdb-text", err_buf.getvalue())

        # --export-categories combined with --export-scope full_jp is rejected.
        err_buf2 = io.StringIO()
        with redirect_stderr(err_buf2), self.assertRaises(SystemExit) as ex_combo:
            cli_main([
                "--export-cdb-text", "dummy.sqlite",
                "--export-dir", "out",
                "--export-scope", "full_jp",
                "--export-categories", "homescreen",
            ])
        self.assertEqual(ex_combo.exception.code, 2)
        self.assertIn("cannot be combined", err_buf2.getvalue())

        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            base_dir = tmp_path / "cdb_nonstory_export"
            base_dir.mkdir()
            # Only homescreen.csv exists -> full_jp does NOT collide with Tier 1 category files.
            (base_dir / "homescreen.csv").write_text("dummy", encoding="utf-8")
            self.assertEqual(
                cam.resolve_default_cdb_export_dir(base_dir, export_scope="full_jp"),
                base_dir,
            )
            # Adding cdb_jp_coverage.json triggers run_* subfolder for full_jp.
            (base_dir / cam.COVERAGE_FILENAME).write_text("{}", encoding="utf-8")
            resolved_full = cam.resolve_default_cdb_export_dir(base_dir, export_scope="full_jp")
            self.assertNotEqual(resolved_full, base_dir)
            self.assertTrue(resolved_full.name.startswith("run_"))

            # --report-json colliding with cdb_jp_coverage.json fails cleanly at path distinctness.
            db_path = tmp_path / "empty.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                conn.execute('CREATE TABLE "v1_x" ("k" INTEGER PRIMARY KEY, "v" TEXT)')
                conn.commit()
            finally:
                conn.close()
            out_dir = tmp_path / "out_distinct"
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ex_dist:
                    cli_main([
                        "--export-cdb-text", str(db_path),
                        "--export-dir", str(out_dir),
                        "--export-scope", "full_jp",
                        "--report-json", str(out_dir / cam.COVERAGE_FILENAME),
                    ])
            self.assertEqual(ex_dist.exception.code, 1)


    def test_string_key_anchor_digest_collision_safety_and_resolution(self) -> None:
        self.assertNotEqual(
            cam.anchor_digest_str_key("a|b", "c"),
            cam.anchor_digest_str_key("a", "b|c"),
        )
        self.assertNotEqual(
            cam.anchor_digest_str_key("1", "hello"),
            cam.anchor_digest(1, "hello"),
        )
        with self.assertRaises(TypeError):
            cam.anchor_digest_str_key(1, "hello")  # type: ignore[arg-type]

        spec = cam.TableAnchorSpec(
            logical_name="synthetic_str_pk",
            category="adapter",
            min_cols=3,
            min_int_cols=1,
            min_text_cols=2,
            exact_shape=True,
            pk_columns=("action_name",),
            pk_arity=1,
            key_column="action_name",
            primary_anchor_key="action_name",
            primary_anchor_text="talk_text",
            min_anchor_hits=2,
            export_fields=(),
            column_anchors={},
            str_column_anchors={
                ("action_name", "talk_text"): (
                    cam.StrKeyAnchorDigestPair("ACT_1", cam.anchor_digest_str_key("ACT_1", "Line A")),
                    cam.StrKeyAnchorDigestPair("ACT_2", cam.anchor_digest_str_key("ACT_2", "Line B")),
                ),
            },
            optional=True,
            require_twins=True,
            isolate_optional=True,
        )
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "str_pk.sqlite"
            conn = sqlite3.connect(db_path)
            try:
                for suffix in ("a", "b"):
                    conn.execute(
                        f'CREATE TABLE "v1_str_{suffix}" '
                        '("c_pk" TEXT PRIMARY KEY, "c_flag" INTEGER, "c_txt" TEXT)'
                    )
                    conn.executemany(
                        f'INSERT INTO "v1_str_{suffix}" VALUES (?, ?, ?)',
                        [("ACT_1", 1, "Line A"), ("ACT_2", 2, "Line B"), ("ACT_3", 3, "Line C")],
                    )
                # Integer-PK decoy with same total/int/text counts must not match.
                conn.execute(
                    'CREATE TABLE "v1_int_decoy" ("c_pk" INTEGER PRIMARY KEY, "c_t1" TEXT, "c_t2" TEXT)'
                )
                conn.execute('INSERT INTO "v1_int_decoy" VALUES (1, "ACT_1", "Line A")')
                conn.commit()
            finally:
                conn.close()

            report = cam.resolve_cdb_anchor_map(db_path, anchor_specs=(spec,))
            self.assertEqual(report["status"], "passed")
            info = report["resolved_tables"]["synthetic_str_pk"]
            self.assertEqual(info["twin_tables"], ["v1_str_a", "v1_str_b"])
            self.assertEqual(info["columns"], {"action_name": "c_pk", "talk_text": "c_txt"})
            self.assertEqual(info["row_count"], 3)


if __name__ == "__main__":
    unittest.main()
