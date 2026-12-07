"""Tests for Wave 4B derived 0003.cdb SQLite adapter and provider promotion (149-F7, 149-F8)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import src.cdb_master_adapter as cma
import src.config as config_module
from src.alias_catalog import AliasCatalog, load_units_from_sqlite
from src.cdb_anchor_map import (
    AnchorDigestPair,
    CompositeAnchorDigestPair,
    MASTER_ADAPTER_ANCHOR_SPECS,
    TableAnchorSpec,
    anchor_digest,
    anchor_digest_composite,
    anchor_digest_value,
)
from src.config import (
    MASTER_DB_SOURCE_CUSTOM,
    MASTER_DB_SOURCE_OFFICIAL_CDB,
    MASTER_DB_SOURCE_ROBO_NINON,
    RuntimeSettings,
    VALID_MASTER_DB_SOURCES,
    get_master_db_path,
)
from src.cysp2skel import Cysp2Skel
from src.dataminer import Dataminer
from src.db_updater import (
    DatabaseUpdater,
    OFFICIAL_CDB_SOURCE_URL,
    ROBONINON_DATABASE_URL,
)
from src.delta_update import (
    build_master_record_snapshot,
    prepare_delta_plan,
)
from src.files import CdbFile
from src.gui import KyoukaAssetExplorerApp
from src.mdb import MDB
from src.metadata_catalog import MetadataCatalog


from tests.test_coneshell_v3 import (
    REAL_0003_CDB,
    _resolve_cdb_sample_path,
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _make_pairs(rows: list[tuple[int, object]]) -> tuple[AnchorDigestPair, ...]:
    return tuple(AnchorDigestPair(int(k), anchor_digest_value(k, v)) for k, v in rows)


def _build_synthetic_obfuscated_db(
    sqlite_path: Path,
) -> tuple[tuple[TableAnchorSpec, ...], dict[str, int]]:
    """Create a synthetic obfuscated v1_* twin-pair SQLite DB + matching specs."""
    specs: list[TableAnchorSpec] = []
    expected_rows: dict[str, int] = {}

    # Sample Japanese strings constructed via Unicode escapes (zero raw JP literals in file).
    jp_kyouka_name = "\u30ad\u30e7\u30a6\u30ab"
    jp_kyouka_kana = "\u304d\u3087\u3046\u304b"
    jp_peco_name = "\u30da\u30b3\u30ea\u30fc\u30cc"
    jp_peco_kana = "\u307a\u3053\u308a\u30fc\u306c"
    jp_karyl_name = "\u30ad\u30e3\u30eb"
    jp_karyl_kana = "\u304d\u3083\u308b"
    jp_comment_1 = "\u3053\u3093\u306b\u3061\u306f"
    jp_comment_2 = "\u304a\u306f\u3088\u3046"
    jp_comment_3 = "\u304a\u3084\u3059\u307f"

    conn = sqlite3.connect(sqlite_path)
    try:
        # Helper to create twin pairs (v1_01_<hash> and v1_02_<hash>) with obfuscated columns.
        def create_twins(
            logical: str,
            col_defs: list[tuple[str, str, int]],
            rows: list[tuple[object, ...]],
        ) -> dict[str, str]:
            phys_map = {
                name: f"c_{hashlib.sha256(f'{logical}.{name}'.encode()).hexdigest()[:12]}"
                for name, _t, _pk in col_defs
            }
            pks = [phys_map[name] for name, _t, pk in sorted(col_defs, key=lambda x: x[2]) if pk > 0]
            cols_sql = ", ".join(f'"{phys_map[n]}" {t}' for n, t, _pk in col_defs)
            pk_sql = ", ".join(f'"{pk}"' for pk in pks)
            placeholders = ", ".join("?" for _ in col_defs)
            for twin_prefix in ("v1_01_", "v1_02_"):
                tbl = f"{twin_prefix}{hashlib.sha256(logical.encode()).hexdigest()[:12]}"
                conn.execute(f'CREATE TABLE "{tbl}" ({cols_sql}, PRIMARY KEY ({pk_sql}))')
                conn.executemany(f'INSERT INTO "{tbl}" VALUES ({placeholders})', rows)
            expected_rows[logical] = len(rows)
            return phys_map

        # 1. unit_data
        u_rows = [
            (100101, jp_peco_name, jp_peco_kana, jp_comment_1, 100101, 0, 1),
            (100201, jp_karyl_name, jp_karyl_kana, jp_comment_2, 100201, 0, 7),
            (103601, jp_kyouka_name, jp_kyouka_kana, jp_comment_3, 103601, 0, 4),
        ]
        create_twins(
            "unit_data",
            [
                ("unit_id", "INTEGER", 1),
                ("unit_name", "TEXT", 0),
                ("kana", "TEXT", 0),
                ("comment", "TEXT", 0),
                ("prefab_id", "INTEGER", 0),
                ("prefab_id_battle", "INTEGER", 0),
                ("motion_type", "INTEGER", 0),
            ],
            u_rows,
        )
        specs.append(
            TableAnchorSpec(
                logical_name="unit_data",
                category="enrichment",
                min_cols=7,
                min_int_cols=4,
                min_text_cols=3,
                pk_arity=1,
                key_column="unit_id",
                primary_anchor_key="unit_id",
                primary_anchor_text="unit_name",
                export_fields=(),
                column_anchors={("unit_id", "unit_name"): _make_pairs([(r[0], r[1]) for r in u_rows])},
                value_column_anchors={
                    ("unit_id", "kana"): _make_pairs([(r[0], r[2]) for r in u_rows]),
                    ("unit_id", "comment"): _make_pairs([(r[0], r[3]) for r in u_rows]),
                    ("unit_id", "prefab_id"): _make_pairs([(r[0], r[4]) for r in u_rows]),
                    ("unit_id", "prefab_id_battle"): _make_pairs([(r[0], r[5]) for r in u_rows]),
                    ("unit_id", "motion_type"): _make_pairs([(r[0], r[6]) for r in u_rows]),
                },
            )
        )

        # 2. unit_enemy_data
        ue_rows = [
            (200100, "Enemy Alpha", "Enemy Alpha desc", 200100, 0),
            (200101, "Enemy Beta", "Enemy Beta desc", 200100, 1),
            (200200, "Enemy Gamma", "Enemy Gamma desc", 200200, 2),
        ]
        create_twins(
            "unit_enemy_data",
            [
                ("unit_id", "INTEGER", 1),
                ("unit_name", "TEXT", 0),
                ("comment", "TEXT", 0),
                ("prefab_id", "INTEGER", 0),
                ("motion_type", "INTEGER", 0),
            ],
            ue_rows,
        )
        specs.append(
            TableAnchorSpec(
                logical_name="unit_enemy_data",
                category="monster",
                min_cols=5,
                min_int_cols=3,
                min_text_cols=2,
                pk_arity=1,
                key_column="unit_id",
                primary_anchor_key="unit_id",
                primary_anchor_text="unit_name",
                export_fields=("unit_name", "comment"),
                column_anchors={
                    ("unit_id", "unit_name"): _make_pairs([(r[0], r[1]) for r in ue_rows]),
                    ("unit_id", "comment"): _make_pairs([(r[0], r[2]) for r in ue_rows]),
                },
                value_column_anchors={
                    ("unit_id", "prefab_id"): _make_pairs([(r[0], r[3]) for r in ue_rows]),
                    ("unit_id", "motion_type"): _make_pairs([(r[0], r[4]) for r in ue_rows]),
                },
            )
        )

        # 3. unit_comments
        uc_rows = [
            (1001001, 100101, jp_comment_1),
            (1002001, 100201, jp_comment_2),
            (1036001, 103601, jp_comment_3),
        ]
        create_twins(
            "unit_comments",
            [("id", "INTEGER", 1), ("unit_id", "INTEGER", 0), ("description", "TEXT", 0)],
            uc_rows,
        )
        specs.append(
            TableAnchorSpec(
                logical_name="unit_comments",
                category="homescreen",
                min_cols=3,
                min_int_cols=2,
                min_text_cols=1,
                pk_arity=1,
                key_column="id",
                primary_anchor_key="id",
                primary_anchor_text="description",
                export_fields=("description",),
                column_anchors={
                    ("id", "description"): _make_pairs([(r[0], r[2]) for r in uc_rows]),
                    ("unit_id", "description"): _make_pairs([(r[1], r[2]) for r in uc_rows]),
                },
            )
        )

        # 4. room_unit_comments (4-col composite PK!)
        rc_rows = [
            (11, 1, 0, 1, 100101, "Room line A"),
            (22, 2, 1, 1, 100201, "Room line B"),
            (33, 3, 2, 2, 103601, "Room line C"),
        ]
        create_twins(
            "room_unit_comments",
            [
                ("id", "INTEGER", 0),
                ("voice_id", "INTEGER", 1),
                ("time", "INTEGER", 2),
                ("trigger", "INTEGER", 3),
                ("unit_id", "INTEGER", 4),
                ("description", "TEXT", 0),
            ],
            rc_rows,
        )
        specs.append(
            TableAnchorSpec(
                logical_name="room_unit_comments",
                category="guildhouse",
                min_cols=6,
                min_int_cols=5,
                min_text_cols=1,
                pk_arity=4,
                key_column="id",
                primary_anchor_key="unit_id",
                primary_anchor_text="description",
                export_fields=("description",),
                column_anchors={
                    ("unit_id", "description"): _make_pairs([(r[4], r[5]) for r in rc_rows]),
                    ("id", "description"): _make_pairs([(r[0], r[5]) for r in rc_rows]),
                },
                value_column_anchors={
                    ("id", "voice_id"): _make_pairs([(r[0], r[1]) for r in rc_rows]),
                    ("id", "time"): _make_pairs([(r[0], r[2]) for r in rc_rows]),
                    ("id", "trigger"): _make_pairs([(r[0], r[3]) for r in rc_rows]),
                },
            )
        )

        # 5. unit_skill_data
        us_rows = [
            (100101, 1001001, 1001002, 1001003),
            (100201, 1002001, 1002002, 1002003),
            (103601, 1036001, 1036002, 1036003),
        ]
        create_twins(
            "unit_skill_data",
            [
                ("unit_id", "INTEGER", 1),
                ("union_burst", "INTEGER", 0),
                ("main_skill_1", "INTEGER", 0),
                ("ex_skill_1", "INTEGER", 0),
            ],
            us_rows,
        )
        specs.append(
            TableAnchorSpec(
                logical_name="unit_skill_data",
                category="skill",
                min_cols=4,
                min_int_cols=4,
                min_text_cols=0,
                pk_arity=1,
                key_column="unit_id",
                primary_anchor_key="unit_id",
                primary_anchor_text="union_burst",
                export_fields=(),
                column_anchors={},
                value_column_anchors={
                    ("unit_id", "union_burst"): _make_pairs([(r[0], r[1]) for r in us_rows]),
                    ("unit_id", "main_skill_1"): _make_pairs([(r[0], r[2]) for r in us_rows]),
                    ("unit_id", "ex_skill_1"): _make_pairs([(r[0], r[3]) for r in us_rows]),
                },
            )
        )

        # 6. skill_data
        sd_rows = [
            (1001001, "Skill A", "Skill A desc", 100100101),
            (1002001, "Skill B", "Skill B desc", 100200101),
            (1036001, "Skill C", "Skill C desc", 103600101),
        ]
        create_twins(
            "skill_data",
            [
                ("skill_id", "INTEGER", 1),
                ("name", "TEXT", 0),
                ("description", "TEXT", 0),
                ("action_1", "INTEGER", 0),
            ],
            sd_rows,
        )
        specs.append(
            TableAnchorSpec(
                logical_name="skill_data",
                category="skill",
                min_cols=4,
                min_int_cols=2,
                min_text_cols=2,
                pk_arity=1,
                key_column="skill_id",
                primary_anchor_key="skill_id",
                primary_anchor_text="name",
                export_fields=("name", "description"),
                column_anchors={
                    ("skill_id", "name"): _make_pairs([(r[0], r[1]) for r in sd_rows]),
                    ("skill_id", "description"): _make_pairs([(r[0], r[2]) for r in sd_rows]),
                },
                value_column_anchors={
                    ("skill_id", "action_1"): _make_pairs([(r[0], r[3]) for r in sd_rows]),
                },
            )
        )

        # 7. skill_action
        sa_rows = [
            (100100101, 1, "Lv+10", "Deal {0} dmg", 1, 10.0, 2.0, 1.5),
            (100200101, 10, "Lv+20", "Buff {0} ATK", 1, 1.0, 5.0, 3.0),
            (103600101, 1, "Lv+30", "Magic {0} dmg", 2, 20.0, 4.0, 2.5),
        ]
        create_twins(
            "skill_action",
            [
                ("action_id", "INTEGER", 1),
                ("action_type", "INTEGER", 0),
                ("level_up_disp", "TEXT", 0),
                ("description", "TEXT", 0),
                ("class_id", "INTEGER", 0),
                ("action_value_1", "REAL", 0),
                ("action_value_2", "REAL", 0),
                ("action_value_3", "REAL", 0),
            ],
            sa_rows,
        )
        specs.append(
            TableAnchorSpec(
                logical_name="skill_action",
                category="skill",
                min_cols=8,
                min_int_cols=3,
                min_text_cols=2,
                pk_arity=1,
                key_column="action_id",
                primary_anchor_key="action_id",
                primary_anchor_text="level_up_disp",
                export_fields=("level_up_disp", "description"),
                column_anchors={
                    ("action_id", "level_up_disp"): _make_pairs([(r[0], r[2]) for r in sa_rows]),
                    ("action_id", "description"): _make_pairs([(r[0], r[3]) for r in sa_rows]),
                },
                value_column_anchors={
                    ("action_id", "action_type"): _make_pairs([(r[0], r[1]) for r in sa_rows]),
                    ("action_id", "class_id"): _make_pairs([(r[0], r[4]) for r in sa_rows]),
                    ("action_id", "action_value_1"): _make_pairs([(r[0], r[5]) for r in sa_rows]),
                    ("action_id", "action_value_2"): _make_pairs([(r[0], r[6]) for r in sa_rows]),
                    ("action_id", "action_value_3"): _make_pairs([(r[0], r[7]) for r in sa_rows]),
                },
            )
        )

        # 8-12. Story tables required by validate_metadata_connection
        for idx, tbl_name in enumerate(
            (
                "story_detail",
                "event_story_detail",
                "seven_story_data",
                "dear_story_detail",
                "tower_story_detail",
            ),
            start=1,
        ):
            base = idx * 1000000
            st_rows = [
                (base + 1, f"{tbl_name} Title 1", "Ep 1", 103601 if tbl_name == "story_detail" else 0),
                (base + 2, f"{tbl_name} Title 2", "Ep 2", 100101 if tbl_name == "story_detail" else 0),
                (base + 3, f"{tbl_name} Title 3", "Ep 3", 100201 if tbl_name == "story_detail" else 0),
            ]
            create_twins(
                tbl_name,
                [
                    ("story_id", "INTEGER", 1),
                    ("title", "TEXT", 0),
                    ("sub_title", "TEXT", 0),
                    ("requirement_id", "INTEGER", 0),
                ],
                st_rows,
            )
            val_anchors = (
                {("story_id", "requirement_id"): _make_pairs([(r[0], r[3]) for r in st_rows])}
                if tbl_name == "story_detail"
                else {}
            )
            specs.append(
                TableAnchorSpec(
                    logical_name=tbl_name,
                    category="story",
                    min_cols=4,
                    min_int_cols=2,
                    min_text_cols=2,
                    pk_arity=1,
                    key_column="story_id",
                    primary_anchor_key="story_id",
                    primary_anchor_text="title",
                    export_fields=(),
                    column_anchors={
                        ("story_id", "title"): _make_pairs([(r[0], r[1]) for r in st_rows]),
                        ("story_id", "sub_title"): _make_pairs([(r[0], r[2]) for r in st_rows]),
                    },
                    value_column_anchors=val_anchors,
                )
            )

        # 13-15. Navi comment tables required by validate_metadata_connection
        for idx, tbl_name in enumerate(
            ("caravan_navi_comment", "event_navi_comment", "seven_navi_comment"),
            start=1,
        ):
            base = idx * 1000
            nv_rows = [
                (base + 1, f"{tbl_name} Line 1"),
                (base + 2, f"{tbl_name} Line 2"),
                (base + 3, f"{tbl_name} Line 3"),
            ]
            create_twins(
                tbl_name,
                [("comment_id", "INTEGER", 1), ("description", "TEXT", 0)],
                nv_rows,
            )
            specs.append(
                TableAnchorSpec(
                    logical_name=tbl_name,
                    category="story",
                    min_cols=2,
                    min_int_cols=1,
                    min_text_cols=1,
                    pk_arity=1,
                    key_column="comment_id",
                    primary_anchor_key="comment_id",
                    primary_anchor_text="description",
                    export_fields=(),
                    column_anchors={
                        ("comment_id", "description"): _make_pairs([(r[0], r[1]) for r in nv_rows]),
                    },
                )
            )

        # 16. room_item_detail (2-col composite PK)
        rid_rows = [
            (1, 1, "Furniture Lv1"),
            (1, 2, "Furniture Lv2"),
            (3, 1, "Poster Lv1"),
        ]
        create_twins(
            "room_item_detail",
            [("room_item_id", "INTEGER", 1), ("level", "INTEGER", 2), ("item_detail", "TEXT", 0)],
            rid_rows,
        )
        specs.append(
            TableAnchorSpec(
                logical_name="room_item_detail",
                category="furniture",
                min_cols=3,
                min_int_cols=2,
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
                        CompositeAnchorDigestPair(
                            (r[0], r[1]),
                            anchor_digest_composite((r[0], r[1]), r[2]),
                        )
                        for r in rid_rows
                    )
                },
            )
        )

        # 17. Optional missing table to confirm graceful skipping
        specs.append(
            TableAnchorSpec(
                logical_name="caravan_dish",
                category="caravan",
                min_cols=3,
                min_int_cols=1,
                min_text_cols=2,
                pk_arity=1,
                key_column="dish_id",
                primary_anchor_key="dish_id",
                primary_anchor_text="name",
                optional=True,
                export_fields=("name",),
                column_anchors={
                    ("dish_id", "name"): _make_pairs([(52001, "x1"), (52002, "x2"), (52003, "x3")])
                },
            )
        )

        conn.commit()
    finally:
        conn.close()

    return tuple(specs), expected_rows


class CdbMasterAdapterTests(unittest.TestCase):
    def test_sources_and_adapter_contain_zero_japanese_dialogue(self) -> None:
        japanese_re = re.compile(
            r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9d]"
        )
        for path in (
            Path(cma.__file__),
            Path(__file__),
        ):
            self.assertIsNone(
                japanese_re.search(path.read_text(encoding="utf-8")),
                msg=f"Unexpected raw JP characters in {path.name}",
            )

    def test_derived_real_tables_declared_pks_immutability_and_reuse(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_0003.sqlite"
            derived_db = root / "master_cdb_derived.db"
            specs, expected_rows = _build_synthetic_obfuscated_db(src_sqlite)
            before_sha = _sha256_file(src_sqlite)

            result = cma.build_derived_master_db(
                src_sqlite,
                derived_db,
                truth_version="10071800",
                anchor_specs=specs,
            )

            self.assertFalse(result.reused)
            self.assertTrue(derived_db.is_file())
            self.assertTrue(result.provenance_path.is_file())
            self.assertEqual(_sha256_file(src_sqlite), before_sha)

            validation = DatabaseUpdater.validate_database_file(derived_db)
            self.assertTrue(validation.valid, validation.message)

            conn = sqlite3.connect(derived_db)
            try:
                views = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='view'"
                ).fetchall()
                self.assertEqual(views, [], "Derived DB must contain real tables only, zero VIEWs.")

                tables = {
                    row[0]
                    for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                    ).fetchall()
                }
                for tbl_name, expected_cnt in expected_rows.items():
                    self.assertIn(tbl_name, tables)
                    actual_cnt = conn.execute(f'SELECT COUNT(*) FROM "{tbl_name}"').fetchone()[0]
                    self.assertEqual(actual_cnt, expected_cnt, msg=f"Twin dedup failed for {tbl_name}")

                # Verify composite PKs (4-col room_unit_comments & 2-col room_item_detail)
                room_pk = [
                    row[1]
                    for row in sorted(
                        (r for r in conn.execute('PRAGMA table_info("room_unit_comments")') if r[5] > 0),
                        key=lambda r: r[5],
                    )
                ]
                self.assertEqual(room_pk, ["voice_id", "time", "trigger", "unit_id"])

                furn_pk = [
                    row[1]
                    for row in sorted(
                        (r for r in conn.execute('PRAGMA table_info("room_item_detail")') if r[5] > 0),
                        key=lambda r: r[5],
                    )
                ]
                self.assertEqual(furn_pk, ["room_item_id", "level"])
            finally:
                conn.close()

            prov = json.loads(result.provenance_path.read_text(encoding="utf-8"))
            self.assertEqual(prov["provider"], "official_cdb")
            self.assertEqual(prov["truth_version"], "10071800")
            self.assertEqual(prov["decoded_sqlite_sha256"], before_sha)
            self.assertEqual(prov["derived_db_sha256"], _sha256_file(derived_db))
            self.assertIn("caravan_dish", prov["optional_missing_tables"])

            # Re-running against identical input reuses cleanly without rebuild.
            reused = cma.build_derived_master_db(
                src_sqlite,
                derived_db,
                truth_version="10071800",
                anchor_specs=specs,
            )
            self.assertTrue(reused.reused)
            self.assertEqual(reused.derived_db_sha256, result.derived_db_sha256)

    def test_delta_snapshot_stability_and_failure_degradation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_0003.sqlite"
            derived_db = root / "master_cdb_derived.db"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)
            result = cma.build_derived_master_db(
                src_sqlite,
                derived_db,
                truth_version="10071800",
                anchor_specs=specs,
            )
            healthy_sha = _sha256_file(derived_db)

            snap1 = build_master_record_snapshot(derived_db)
            snap2 = build_master_record_snapshot(derived_db)
            self.assertEqual(snap1, snap2)
            self.assertIn("unit_comments", snap1)
            self.assertIn("room_unit_comments", snap1)
            for table_name, rows in snap1.items():
                if table_name == "__snapshot_meta__":
                    continue
                for row_key in rows:
                    self.assertFalse(
                        row_key.startswith("row:"),
                        msg=f"Unexpected unstable fallback key {row_key} in {table_name}",
                    )
            self.assertIn("[1,0,1,100101]", snap1["room_unit_comments"])

            # Unresolved obfuscated DB must fail without overwriting healthy derived DB.
            bad_sqlite = root / "unresolved.sqlite"
            bconn = sqlite3.connect(bad_sqlite)
            bconn.execute("CREATE TABLE v1_deadbeef (a INTEGER PRIMARY KEY, b TEXT)")
            bconn.execute("INSERT INTO v1_deadbeef VALUES (1, 'bad')")
            bconn.commit()
            bconn.close()

            with self.assertRaises(cma.CdbMasterAdapterError):
                cma.build_derived_master_db(bad_sqlite, derived_db, anchor_specs=specs)

            self.assertEqual(_sha256_file(derived_db), healthy_sha)
            prov_after = json.loads(result.provenance_path.read_text(encoding="utf-8"))
            self.assertEqual(prov_after["derived_db_sha256"], healthy_sha)

            # Delta Update treats unresolved/invalid derived DB as unavailable with warning
            # and never produces a corrupt/empty baseline.
            delta_out = root / "delta_out"
            plan_good = prepare_delta_plan(
                output_dir=delta_out,
                current_truth_version=10071800,
                current_targets=[],
                master_db_path=derived_db,
            )
            self.assertTrue(plan_good.master_snapshot_available)
            self.assertEqual(plan_good.warnings, [])

            # Tamper with a copy of derived_db so provenance/validation fails
            corrupt_derived = root / "corrupt" / "master_cdb_derived.db"
            corrupt_derived.parent.mkdir(parents=True)
            corrupt_derived.write_bytes(b"not a sqlite file")
            self.assertEqual(build_master_record_snapshot(bad_sqlite), {})
            self.assertEqual(build_master_record_snapshot(corrupt_derived), {})

            plan_bad = prepare_delta_plan(
                output_dir=delta_out,
                current_truth_version=10071801,
                current_targets=[],
                master_db_path=corrupt_derived,
            )
            self.assertFalse(plan_bad.master_snapshot_available)
            self.assertTrue(plan_bad.warnings)
            state = json.loads((delta_out / ".kyouka_delta_state.json").read_text(encoding="utf-8"))
            self.assertIn("unit_comments", state["master_records"])

    def test_metadata_catalog_alias_catalog_and_cysp2skel_parity(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_0003.sqlite"
            derived_db = root / "master_cdb_derived.db"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)
            cma.build_derived_master_db(src_sqlite, derived_db, anchor_specs=specs)

            mdb = MDB(derived_db)
            try:
                catalog = MetadataCatalog(mdb)
                audit = catalog.audit()
                self.assertTrue(audit.is_complete, msg=audit.missing_required)

                units = catalog.list_units()
                self.assertEqual([u["unit_id"] for u in units], [103601, 100201, 100101])

                # Romaji / alias resolution over derived unit_data.kana & unit_name
                loaded_units = load_units_from_sqlite(derived_db)
                self.assertEqual(len(loaded_units), 3)
                alias_catalog = AliasCatalog.from_mdb(mdb)
                res = alias_catalog.resolve("kyouka")
                self.assertIn(103601, res.resolved_unit_ids)

                # Category search + unmapped optional tables (e.g. navi_comment, voice_group) skip gracefully
                comments_hits = catalog.search("Room line", category="Guildhouse chibi chirps")
                self.assertEqual(len(comments_hits), 3)
                nav_hits = catalog.search("Line 1", category="Caravan / event navigation comments")
                self.assertEqual(len(nav_hits), 3)
                skill_hits = catalog.search("kyouka", category="Unit skills")
                self.assertGreaterEqual(len(skill_hits), 1)
                unit_hits = catalog.search("", category="Specific Unit (ID)", unit_id=103601)
                self.assertGreaterEqual(len(unit_hits), 3)
                jp_entries = list(catalog.iter_japanese_text_entries())
                self.assertGreaterEqual(len(jp_entries), 6)

                # Cysp2Skel reads unit_data & unit_enemy_data cleanly
                Cysp2Skel._unit_class_data = None
                cysp = Cysp2Skel(root, mdb)
                self.assertEqual(cysp.unit_data["103601"]["prefab_id"], "103601")
                self.assertEqual(cysp.unit_data["103601"]["motion_type"], "4")
                self.assertEqual(cysp.unit_data["200101"]["prefab_id"], "200100")
            finally:
                Cysp2Skel._unit_class_data = None
                mdb.close()

    def test_provider_allowlist_non_destructive_migration_and_cache_reset(self) -> None:
        self.assertEqual(RuntimeSettings().master_db_source, MASTER_DB_SOURCE_OFFICIAL_CDB)
        self.assertEqual(
            VALID_MASTER_DB_SOURCES,
            frozenset({MASTER_DB_SOURCE_OFFICIAL_CDB, MASTER_DB_SOURCE_ROBO_NINON, MASTER_DB_SOURCE_CUSTOM}),
        )

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Round-trip all valid providers without resetting them
            for provider in (
                MASTER_DB_SOURCE_OFFICIAL_CDB,
                MASTER_DB_SOURCE_ROBO_NINON,
                MASTER_DB_SOURCE_CUSTOM,
            ):
                cfg = root / f"{provider}.json"
                RuntimeSettings(
                    master_db_source=provider,
                    master_db_custom_url="https://example.invalid/master.db" if provider == "custom" else "",
                ).save(path=cfg)
                loaded = RuntimeSettings.load(path=cfg)
                self.assertEqual(loaded.master_db_source, provider)

            # Corrupt provider falls back to official_cdb
            bad_cfg = root / "bad.json"
            bad_cfg.write_text(json.dumps({"master_db_source": "unknown_mirror"}), encoding="utf-8")
            self.assertEqual(RuntimeSettings.load(path=bad_cfg).master_db_source, MASTER_DB_SOURCE_OFFICIAL_CDB)

            # Existing legacy robo_ninon config is preserved untouched
            legacy_cfg = root / "legacy.json"
            legacy_cfg.write_text(json.dumps({"master_db_source": "robo_ninon", "max_workers": 6}), encoding="utf-8")
            legacy_loaded = RuntimeSettings.load(path=legacy_cfg)
            self.assertEqual(legacy_loaded.master_db_source, "robo_ninon")
            self.assertEqual(legacy_loaded.max_workers, 6)

            # Path isolation prevents clobbering Robo Ninon master.db
            self.assertEqual(
                get_master_db_path(RuntimeSettings(master_db_source=MASTER_DB_SOURCE_OFFICIAL_CDB), app_root=root),
                root / "master_cdb_derived.db",
            )
            self.assertEqual(
                get_master_db_path(RuntimeSettings(master_db_source=MASTER_DB_SOURCE_ROBO_NINON), app_root=root),
                root / "master.db",
            )

            # _save_settings_from_tab invokes Dataminer.reset_database_cache() & clears stale handles
            src_sqlite = root / "decoded.sqlite"
            derived_db = root / "master_cdb_derived.db"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)
            cma.build_derived_master_db(src_sqlite, derived_db, anchor_specs=specs)

            Dataminer._mdb = MDB(derived_db)
            Dataminer._cysp2skel = object()
            Cysp2Skel._unit_class_data = {"103601": {"prefab_id": "103601"}}
            MetadataCatalog(Dataminer._mdb).japanese_text_field_inventory()
            self.assertTrue(MetadataCatalog._japanese_fields_cache_by_database)

            app = object.__new__(KyoukaAssetExplorerApp)
            app.settings = RuntimeSettings(master_db_source=MASTER_DB_SOURCE_OFFICIAL_CDB)
            app.set_output_dir = SimpleNamespace(get=lambda: str(root))
            app.set_vgm_path = SimpleNamespace(get=lambda: "")
            app.set_usm_path = SimpleNamespace(get=lambda: "")
            app.set_workers = SimpleNamespace(get=lambda: 4)
            app.set_convert_workers = SimpleNamespace(get=lambda: 2)
            app.set_conn_timeout = SimpleNamespace(get=lambda: 15)
            app.set_read_timeout = SimpleNamespace(get=lambda: 45)
            app.set_retries = SimpleNamespace(get=lambda: 4)
            app.set_conv_timeout = SimpleNamespace(get=lambda: 180)
            app.set_version = SimpleNamespace(get=lambda: "auto")
            app.version_var = Mock()
            app.set_master_db_source = SimpleNamespace(get=lambda: "Robo Ninon")
            app.set_master_db_custom_url = SimpleNamespace(get=lambda: "")
            app.set_mode = SimpleNamespace(get=lambda: "skip")
            app.set_img_fmt = SimpleNamespace(get=lambda: ".png")
            app.set_enable_conv = SimpleNamespace(get=lambda: False)
            app.set_conv_img = SimpleNamespace(get=lambda: True)
            app.set_conv_story = SimpleNamespace(get=lambda: True)
            app.set_conv_text = SimpleNamespace(get=lambda: True)
            app.set_conv_spine = SimpleNamespace(get=lambda: False)
            app.set_conv_audio = SimpleNamespace(get=lambda: False)
            app.set_conv_video = SimpleNamespace(get=lambda: False)
            app._dm_lock = __import__("threading").Lock()
            app._dm = object()
            app._metadata_units_cache_signature = ("stale",)
            app._metadata_units = [{"unit_id": 1}]
            app._metadata_units_by_label = {"x": 1}
            app._sync_settings_to_widgets = Mock()
            app._refresh_tool_badges = Mock()
            app._refresh_master_db_status = Mock()
            app._append_log = Mock()

            cfg_out = root / "kyouka_config.json"
            with (
                patch.object(config_module, "SETTINGS_PATH", cfg_out),
                patch("src.gui.SETTINGS_PATH", cfg_out),
                patch("src.gui.messagebox.showinfo"),
                patch("src.gui.messagebox.showerror") as showerror,
            ):
                KyoukaAssetExplorerApp._save_settings_from_tab(app)
                showerror.assert_not_called()

            self.assertEqual(app.settings.master_db_source, MASTER_DB_SOURCE_ROBO_NINON)
            self.assertIsNone(Dataminer._mdb)
            self.assertIsNone(Dataminer._cysp2skel)
            self.assertIsNone(Cysp2Skel._unit_class_data)
            self.assertEqual(MetadataCatalog._japanese_fields_cache_by_database, {})
            self.assertIsNone(app._metadata_units_cache_signature)
            self.assertEqual(app._metadata_units, [])

            # Honest badge formatting for official_cdb vs Robo Ninon
            short_partial, note_partial = KyoukaAssetExplorerApp._format_master_db_badge_status(
                MASTER_DB_SOURCE_OFFICIAL_CDB,
                {"rsa_signature_status": "skipped_by_config", "aes_gcm_status": "authenticated"},
            )
            self.assertEqual(short_partial, "OK (0003.cdb, partial/GCM)")
            self.assertIn("skipped_by_config", note_partial)
            short_robo, _ = KyoukaAssetExplorerApp._format_master_db_badge_status(
                MASTER_DB_SOURCE_ROBO_NINON, {}
            )
            self.assertEqual(short_robo, "OK (Robo Ninon)")

    def test_database_updater_official_cdb_reuses_verified_local_cdb_and_inspects_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            derived_target = root / "master_cdb_derived.db"
            cdb_cache = root / "cdb_cache" / "a"
            cdb_cache.mkdir(parents=True)
            local_cdb = cdb_cache / "masterdata_master_0003.cdb"
            payload = b"dummy"
            local_cdb.write_bytes(payload)
            md5_hex = hashlib.md5(payload).hexdigest()

            fake_cdb_entry = CdbFile(
                "a/masterdata_master_0003.cdb",
                "deadbeef" * 4,
                len(payload),
                base_dir=root / "cdb_cache",
                content_md5=md5_hex,
                manifest_name="masterdata_assetmanifest",
                truth_version=10071800,
            )
            fake_master_manifest = SimpleNamespace(
                name="masterdata_assetmanifest",
                bind_downloader=Mock(),
                files=[fake_cdb_entry],
            )
            fake_asset_manifest = SimpleNamespace(files=[fake_master_manifest])

            updater = DatabaseUpdater.for_settings(
                RuntimeSettings(master_db_source=MASTER_DB_SOURCE_OFFICIAL_CDB),
                derived_target,
            )
            self.assertEqual(updater.remote_url, OFFICIAL_CDB_SOURCE_URL)

            # Prepare a valid derived DB to be produced by mocked build_derived_master_db
            src_sqlite = root / "decoded.sqlite"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)
            real_build = cma.build_derived_master_db

            def fake_build_derived(source_cdb, dest_db, **_kwargs):
                self.assertEqual(Path(source_cdb).resolve(), local_cdb.resolve())
                return real_build(
                    src_sqlite,
                    dest_db,
                    truth_version="10071800",
                    anchor_specs=specs,
                )

            with (
                patch("src.version_finder.get_latest_version", return_value=10071800),
                patch("src.manifests.AssetManifest", return_value=fake_asset_manifest),
                patch("src.cdb_master_adapter.build_derived_master_db", side_effect=fake_build_derived),
            ):
                remote = updater.check_for_update()
                self.assertEqual(remote.version, "10071800")
                self.assertEqual(remote.content_md5, md5_hex)
                installed = updater.ensure_latest()

            self.assertEqual(installed, derived_target.resolve())
            self.assertTrue(DatabaseUpdater.validate_database_file(installed).valid)
            meta = updater.get_local_metadata()
            self.assertEqual(meta["provider"], "official_cdb")
            self.assertEqual(meta["version"], "10071800")

    def test_real_0003_cdb_full_parity(self) -> None:
        sample_cdb = _resolve_cdb_sample_path(REAL_0003_CDB["local_name"])
        if sample_cdb is None:
            self.skipTest("Local sample masterdata_master_0003.cdb not present.")
        before_sha = _sha256_file(sample_cdb)
        self.assertEqual(before_sha, REAL_0003_CDB["sha256"])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            derived_db = root / "master_cdb_derived.db"
            result = cma.build_derived_master_db(
                sample_cdb,
                derived_db,
                truth_version="10071800",
                skip_signature=True,
                expected_size=REAL_0003_CDB["size"],
                expected_md5=REAL_0003_CDB["md5"],
                expected_sha256=REAL_0003_CDB["sha256"],
            )

            self.assertFalse(result.reused)
            self.assertEqual(result.rsa_signature_status, "skipped_by_config")
            self.assertEqual(result.aes_gcm_status, "authenticated")
            self.assertEqual(result.source_cdb_sha256, REAL_0003_CDB["sha256"])
            self.assertEqual(_sha256_file(sample_cdb), before_sha)

            validation = DatabaseUpdater.validate_database_file(derived_db)
            self.assertTrue(validation.valid, validation.message)
            self.assertEqual(validation.table_count, len(MASTER_ADAPTER_ANCHOR_SPECS))

            conn = sqlite3.connect(derived_db)
            try:
                views = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='view'"
                ).fetchall()
                self.assertEqual(views, [])
                room_pk = [
                    r[1]
                    for r in sorted(
                        (row for row in conn.execute('PRAGMA table_info("room_unit_comments")') if row[5] > 0),
                        key=lambda row: row[5],
                    )
                ]
                self.assertEqual(room_pk, ["unit_id", "trigger", "voice_id", "time"])
            finally:
                conn.close()

            mdb = MDB(derived_db)
            try:
                catalog = MetadataCatalog(mdb)
                audit = catalog.audit()
                self.assertTrue(audit.is_complete, msg=audit.missing_required)
                self.assertGreaterEqual(len(catalog.list_units()), 400)

                for cat in (
                    "Homescreen dialogue",
                    "Guildhouse chibi chirps",
                    "Monster descriptions",
                    "Story metadata",
                    "Caravan / event navigation comments",
                ):
                    hits = catalog.search("", category=cat, browse=True, limit=10)
                    self.assertGreater(len(hits), 0, msg=cat)

                skill_hits = catalog.search("100101", category="Unit skills", limit=10)
                self.assertGreater(len(skill_hits), 0)
                unit_hits = catalog.search("", category="Specific Unit (ID)", unit_id=103601, limit=25)
                self.assertGreater(len(unit_hits), 0)

                alias_cat = AliasCatalog.from_mdb(mdb)
                alias_res = alias_cat.resolve("kyouka")
                self.assertIn(103601, alias_res.resolved_unit_ids)

                Cysp2Skel._unit_class_data = None
                cysp = Cysp2Skel(root, mdb)
                self.assertIn("103601", cysp.unit_data)
                self.assertTrue(cysp.unit_data["103601"]["prefab_id"].isdecimal())
            finally:
                Cysp2Skel._unit_class_data = None
                mdb.close()

            snap1 = build_master_record_snapshot(derived_db)
            snap2 = build_master_record_snapshot(derived_db)
            self.assertEqual(snap1, snap2)
            self.assertIn("unit_data", snap1)
            self.assertIn("story_detail", snap1)
            for tbl, rows in snap1.items():
                if tbl == "__snapshot_meta__":
                    continue
                for row_key in rows:
                    self.assertFalse(row_key.startswith("row:"), msg=f"{tbl}: {row_key}")

            prov = json.loads(result.provenance_path.read_text(encoding="utf-8"))
            self.assertEqual(prov["rsa_signature_status"], "skipped_by_config")
            self.assertEqual(prov["aes_gcm_status"], "authenticated")
            self.assertEqual(prov["optional_missing_tables"], [])


if __name__ == "__main__":
    unittest.main()
