"""Tests for Wave 4B derived 0003.cdb SQLite adapter and provider promotion (149-F7, 149-F8)."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import unittest
from argparse import Namespace
from contextlib import closing, redirect_stdout
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric import rsa

import src.cdb_anchor_map as cam
import src.cdb_master_adapter as cma
import src.cli as cli_module
import src.config as config_module
from src.alias_catalog import AliasCatalog, load_units_from_sqlite
from src.cdb_anchor_map import (
    MASTER_ADAPTER_ANCHOR_SPECS,
    AnchorDigestPair,
    CompositeAnchorDigestPair,
    TableAnchorSpec,
    anchor_digest,
    anchor_digest_composite,
    anchor_digest_value,
)
from src.config import (
    MASTER_DB_SOURCE_CUSTOM,
    MASTER_DB_SOURCE_OFFICIAL_CDB,
    MASTER_DB_SOURCE_ROBO_NINON,
    VALID_MASTER_DB_SOURCES,
    RuntimeSettings,
    get_master_db_path,
)
from src.cysp2skel import Cysp2Skel
from src.dataminer import Dataminer
from src.db_updater import (
    OFFICIAL_CDB_SOURCE_URL,
    ROBONINON_DATABASE_URL,
    DatabaseUpdateError,
    DatabaseUpdater,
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
    make_sqlite_bytes,
    make_v3_cdb,
)

SKILL_EXTENSIONS = {
    "skill_data": {
        *(f"action_{n}" for n in range(6, 21)),
        *(f"depend_action_{n}" for n in range(3, 21)),
    },
    "skill_action": {f"action_value_{n}" for n in range(4, 8)},
    "unit_skill_data": {
        *(f"main_skill_{n}" for n in range(5, 11)),
        "main_skill_evolution_2", "sp_skill_3", "sp_skill_revolution_1",
    },
}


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
    def test_literal_v1_prefix_and_untyped_projection_preserve_integer(self) -> None:
        with closing(sqlite3.connect(":memory:")) as src, closing(sqlite3.connect(":memory:")) as dst:
            src.execute("CREATE TABLE v1_fixture(id INTEGER PRIMARY KEY, val)")
            src.execute("INSERT INTO v1_fixture VALUES(1, 42)")
            src.execute("CREATE TABLE v1X_decoy(id INTEGER)")
            schema, = cam._load_v1_schemas(src.cursor())
            self.assertEqual(schema.col_types["val"], "BLOB")
            spec = TableAnchorSpec(
                logical_name="sample", category="test", min_cols=2, min_int_cols=1,
                min_text_cols=0, pk_arity=1, key_column="id", primary_anchor_key="id",
                primary_anchor_text="val", export_fields=(), column_anchors={},
            )
            cma._copy_projection(src, dst, spec, {
                "canonical_table": schema.table_name, "columns": {"id": "id", "val": "val"},
                "column_types": schema.col_types, "pk_cols": schema.pk_cols, "row_count": 1,
            })
            self.assertEqual(dst.execute("SELECT val, typeof(val) FROM sample").fetchone(), (42, "integer"))

    def test_rejects_replaced_then_restored_cdb_without_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source, target = root / "input.cdb", root / "derived.db"
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            original = make_v3_cdb(make_sqlite_bytes(root), key)
            source.write_bytes(original)
            inspect = cma.inspect_cdb_v3

            def swapped(*args, **kwargs):
                alternate = bytearray(original)
                alternate[60] ^= 1  # Signature is skipped, decoded SQLite stays identical.
                source.write_bytes(alternate)
                try:
                    return inspect(*args, **kwargs)
                finally:
                    source.write_bytes(original)

            with patch.object(cma, "inspect_cdb_v3", swapped), self.assertRaises(cma.CdbMasterAdapterError) as caught:
                cma.build_derived_master_db(source, target, skip_signature=True)
            self.assertEqual(caught.exception.stage, "input_immutability")
            self.assertFalse(target.exists())

    def test_sources_and_adapter_contain_zero_japanese_dialogue(self) -> None:
        japanese_re = re.compile(
            r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f\uff66-\uff9d]"
        )
        repo_root = Path(__file__).resolve().parents[1]
        wave4b_paths = (
            repo_root / "src" / "cdb_master_adapter.py",
            repo_root / "src" / "cdb_anchor_map.py",
            repo_root / "src" / "cdb_anchor_specs.py",
            repo_root / "src" / "cdb_base_anchors.py",
            repo_root / "src" / "cdb_skill_anchors.py",
            repo_root / "src" / "cdb_export_anchors.py",
            repo_root / "src" / "cdb_adapter_anchors.py",
            repo_root / "src" / "cdb_wave1_data.py",
            repo_root / "src" / "cdb_wave2_data.py",
            repo_root / "src" / "cdb_full_extract.py",
            repo_root / "src" / "db_updater.py",
            repo_root / "src" / "delta_update.py",
            repo_root / "src" / "preset_store.py",
            repo_root / "src" / "translation_export.py",
            repo_root / "src" / "ui" / "__init__.py",
            repo_root / "src" / "ui" / "completion_dialog.py",
            repo_root / "src" / "ui" / "download_right_panel.py",
            repo_root / "src" / "config.py",
            repo_root / "src" / "dataminer.py",
            repo_root / "src" / "mdb.py",
            repo_root / "src" / "cli.py",
            repo_root / "src" / "gui.py",
            repo_root / "src" / "unity_text_export.py",
            repo_root / "src" / "typetree_provider.py",
            repo_root / "tests" / "test_cdb_full_extract.py",
            repo_root / "tests" / "test_unity_text_export.py",
            repo_root / "tests" / "test_typetree_provider.py",
            repo_root / "tests" / "test_ui_text_extractors.py",
            Path(__file__),
        )
        forbidden_binary_exts = frozenset({
            ".cdb",
            ".sig",
            ".unity3d",
            ".db",
            ".sqlite",
            ".sqlite3",
            ".acb",
            ".awb",
            ".usm",
            ".dll",
            ".dat",
        })
        for path in wave4b_paths:
            self.assertNotIn(path.suffix.casefold(), forbidden_binary_exts)
            raw = path.read_bytes()
            self.assertNotIn(b"\x00", raw, msg=f"Unexpected binary NUL byte in {path.name}")
            self.assertIsNone(
                japanese_re.search(raw.decode("utf-8")),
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

    def test_skill_extension_contract(self) -> None:
        specs = {s.logical_name: s for s in MASTER_ADAPTER_ANCHOR_SPECS}
        for name, extra in SKILL_EXTENSIONS.items():
            spec = specs[name]
            self.assertTrue(spec.require_twins)
            self.assertFalse(spec.optional)
            self.assertTrue(extra <= {col for _, col in spec.value_column_anchors})
            optional = set() if name == "unit_skill_data" else extra
            self.assertEqual(set(spec.optional_value_columns), optional)
        self.assertEqual(specs["unit_skill_data"].expected_unmapped_zero_columns, 13)

    def test_baseline_content_and_secondary_drift(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            source, target = Path(td) / "decoded.sqlite", Path(td) / "derived.db"
            specs, _ = _build_synthetic_obfuscated_db(source)
            name = "seven_navi_comment"
            policy = {s.logical_name: s for s in MASTER_ADAPTER_ANCHOR_SPECS}
            anchors = _make_pairs([(3001, 190803), (3002, 190803), (3003, 190803)])
            specs = tuple(
                replace(
                    s, value_column_anchors={("comment_id", "character_id"): anchors},
                    optional_value_columns=("character_id",),
                    reject_ambiguous_values=policy[name].reject_ambiguous_values,
                    require_twins=policy[name].require_twins,
                ) if s.logical_name == name else s for s in specs
            )
            self.assertIn("character_id", policy[name].optional_value_columns)
            specs += (policy["tips"],)
            report = cam.resolve_cdb_anchor_map(source, anchor_specs=specs)
            twins = report["resolved_tables"][name]["twin_tables"]
            with closing(sqlite3.connect(source)) as db, db:
                for table in twins:
                    db.execute(f'ALTER TABLE "{table}" ADD COLUMN x INTEGER DEFAULT 190801')
            built = cma.build_derived_master_db(source, target, anchor_specs=specs)
            self.assertIn("tips", built.provenance["optional_missing_tables"])
            info = built.provenance["resolved_tables"][name]
            self.assertEqual(info["unavailable_columns"], ["character_id"])
            self.assertIn("description", info["columns"])
            self.assertTrue(any("character_id" in w for w in built.warnings))

            with closing(sqlite3.connect(source)) as db, db:
                db.execute(f'UPDATE "{twins[0]}" SET x=190803')
            with self.assertRaisesRegex(cma.CdbMasterAdapterError, "diverge"):
                cma.build_derived_master_db(source, target, anchor_specs=specs)
            with closing(sqlite3.connect(source)) as db, db:
                db.execute(f'ALTER TABLE "{twins[0]}" ADD COLUMN y INTEGER DEFAULT 190803')
            with self.assertRaisesRegex(cma.CdbMasterAdapterError, "Ambiguous value"):
                cma.build_derived_master_db(source, target, anchor_specs=specs)

    def test_skill_cache_upgrade_sparse_drift_and_required_failure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            source, target = Path(td) / "decoded.sqlite", Path(td) / "derived.db"
            specs, _ = _build_synthetic_obfuscated_db(source)
            skill = next(s for s in specs if s.logical_name == "skill_data")
            report = cam.resolve_cdb_anchor_map(source, anchor_specs=(skill,))
            twins = report["resolved_tables"]["skill_data"]["columns_by_table"]
            with closing(sqlite3.connect(source)) as db, db:
                for table, columns in twins.items():
                    for slot in range(2, 8):
                        db.execute(f'ALTER TABLE "{table}" ADD COLUMN x{slot} INTEGER')
                        db.execute(f'UPDATE "{table}" SET x{slot} = "{columns["skill_id"]}" + {slot}')

            def build(extended: bool = True) -> cma.DerivedMasterDbResult:
                anchors = dict(skill.value_column_anchors)
                for slot in range(2, 8 if extended else 6):
                    anchors["skill_id", f"action_{slot}"] = _make_pairs(
                        [(key, key + slot) for key in (1001001, 1002001)]
                    )
                updated = replace(
                    skill, value_column_anchors=anchors, require_twins=extended,
                    optional_value_columns=("action_6", "action_7") if extended else (),
                )
                return cma.build_derived_master_db(
                    source, target, truth_version="10071800",
                    anchor_specs=tuple(updated if s is skill else s for s in specs),
                )

            old = build(extended=False)
            fresh = build()
            self.assertFalse(fresh.reused)
            self.assertNotEqual(
                old.provenance["adapter_contract_sha256"], fresh.provenance["adapter_contract_sha256"]
            )
            self.assertTrue(build().reused)
            with closing(sqlite3.connect(target)) as db:
                self.assertEqual(
                    db.execute(
                        "SELECT action_6, action_7 FROM skill_data WHERE skill_id=1036001"
                    ).fetchone(),
                    (1036007, 1036008),
                )

            def drift(table: str, slot: int) -> None:
                key = twins[table]["skill_id"]
                with closing(sqlite3.connect(source)) as db, db:
                    db.execute(f'UPDATE "{table}" SET x{slot}=0 WHERE "{key}"=1001001')

            left, right = twins
            drift(left, 6)
            with self.assertRaisesRegex(cma.CdbMasterAdapterError, "diverge"):
                build()
            drift(right, 6)
            degraded = build()
            info = degraded.provenance["resolved_tables"]["skill_data"]
            self.assertEqual(info["unavailable_columns"], ["action_6"])
            self.assertNotIn("action_6", info["columns"])
            self.assertIn("action_7", info["columns"])
            self.assertTrue(any("action_6" in w for w in degraded.warnings))
            cached = build()
            self.assertTrue(cached.reused)
            self.assertEqual(cached.warnings, degraded.warnings)
            self.assertTrue(DatabaseUpdater.validate_database_file(target).valid)

            # Two physical winners must never be resolved by column order.
            with closing(sqlite3.connect(source)) as db, db:
                for table in twins:
                    db.execute(f'ALTER TABLE "{table}" ADD COLUMN duplicate INTEGER')
                    db.execute(f'UPDATE "{table}" SET duplicate=x7')
            ambiguous = build()
            self.assertEqual(
                ambiguous.provenance["resolved_tables"]["skill_data"]["unavailable_columns"],
                ["action_6", "action_7"],
            )
            before = target.read_bytes(), ambiguous.provenance_path.read_bytes()
            drift(left, 5)
            with self.assertRaisesRegex(cma.CdbMasterAdapterError, "skill_data"):
                build()
            self.assertEqual((target.read_bytes(), ambiguous.provenance_path.read_bytes()), before)

    def test_unit_skill_unmapped_zero_census_requires_review_on_drift(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            source, target = Path(td) / "decoded.sqlite", Path(td) / "derived.db"
            specs, _ = _build_synthetic_obfuscated_db(source)
            unit = next(s for s in specs if s.logical_name == "unit_skill_data")
            report = cam.resolve_cdb_anchor_map(source, anchor_specs=(unit,))
            twins = report["resolved_tables"]["unit_skill_data"]["columns_by_table"]
            with closing(sqlite3.connect(source)) as db, db:
                for table in twins:
                    for slot in range(13):
                        db.execute(f'ALTER TABLE "{table}" ADD COLUMN z{slot} INTEGER DEFAULT 0')
            guarded = replace(unit, require_twins=True, expected_unmapped_zero_columns=13)
            specs = tuple(guarded if s is unit else s for s in specs)
            healthy = cma.build_derived_master_db(source, target, anchor_specs=specs)
            info = healthy.provenance["resolved_tables"]["unit_skill_data"]
            self.assertEqual(set(info["unmapped_column_census"]), set(twins))
            for census in info["unmapped_column_census"].values():
                self.assertEqual(len(census["all_zero"]), 13)
                self.assertEqual(census["other"], [])
            table, columns = next(iter(twins.items()))
            with closing(sqlite3.connect(source)) as db, db:
                db.execute(f'UPDATE "{table}" SET z12=42 WHERE "{columns["unit_id"]}"=103601')
            report = cam.resolve_cdb_anchor_map(source, anchor_specs=(guarded,))
            failure = report["unresolved_tables"]["unit_skill_data"]
            self.assertEqual(failure["reason"], "mapping_review_required")
            self.assertEqual(failure["unmapped_column_census"][table]["other"], ["z12"])
            with self.assertRaisesRegex(cma.CdbMasterAdapterError, "mapping review required"):
                cma.build_derived_master_db(source, target, anchor_specs=specs)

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

            with patch.object(cma, "MASTER_ADAPTER_ANCHOR_SPECS", specs):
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
            app.set_master_db_source = SimpleNamespace(get=lambda: "Third-Party Mirror")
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

            # Honest badge formatting for official_cdb vs Third-Party Mirror
            short_partial, note_partial = KyoukaAssetExplorerApp._format_master_db_badge_status(
                MASTER_DB_SOURCE_OFFICIAL_CDB,
                {"rsa_signature_status": "skipped_by_config", "aes_gcm_status": "authenticated"},
            )
            self.assertEqual(short_partial, "OK (0003.cdb, partial/GCM)")
            self.assertIn("skipped_by_config", note_partial)
            short_robo, _ = KyoukaAssetExplorerApp._format_master_db_badge_status(
                MASTER_DB_SOURCE_ROBO_NINON, {}
            )
            self.assertEqual(short_robo, "OK (Third-Party Mirror)")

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
        wave1 = {
            "sha256": "cbdde085fc62128fa3e12192463e33b26be936ce9125a7c93d7149131d3ef019",
            "size": 30_387_860,
            "md5": "dd4239cfec24ce433780232159ff96aa",
        }
        live = {
            "sha256": "7e8392f979c008729b2d87f85e10e76f9ba3290bb70fcde7fe1031e472102fd8",
            "size": 30_503_904,
            "md5": "357cf53338bf716d5d940a53b2745177",
        }
        version, sample = {
            wave1["sha256"]: ("10071810", wave1),
            live["sha256"]: ("10071910", live),
        }.get(before_sha, ("10071800", REAL_0003_CDB))
        self.assertEqual(before_sha, sample["sha256"])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            derived_db = root / "master_cdb_derived.db"
            with patch.object(
                cma, "_copy_resolved_tables_to_derived", wraps=cma._copy_resolved_tables_to_derived
            ) as copy_tables:
                result = cma.build_derived_master_db(
                    sample_cdb,
                    derived_db,
                    truth_version=version,
                    skip_signature=True,
                    expected_size=sample["size"],
                    expected_md5=sample["md5"],
                    expected_sha256=sample["sha256"],
                )
            resolved = copy_tables.call_args.kwargs["anchor_report"]["resolved_tables"]
            for name, expected in SKILL_EXTENSIONS.items():
                twins = resolved[name]["columns_by_table"]
                self.assertEqual(len(twins), 2, name)
                for table, columns in twins.items():
                    self.assertFalse(expected - columns.keys(), table)
                    self.assertEqual(len(columns), len(set(columns.values())), table)

            self.assertFalse(result.reused)
            self.assertEqual(result.rsa_signature_status, "skipped_by_config")
            self.assertEqual(result.aes_gcm_status, "authenticated")
            self.assertEqual(result.source_cdb_sha256, sample["sha256"])
            self.assertEqual(_sha256_file(sample_cdb), before_sha)

            validation = DatabaseUpdater.validate_database_file(derived_db)
            self.assertTrue(validation.valid, validation.message)
            skipped = set(result.provenance["optional_table_issues"])
            self.assertTrue(skipped <= {s.logical_name for s in MASTER_ADAPTER_ANCHOR_SPECS[51:]})
            self.assertEqual(set(resolved), {s.logical_name for s in MASTER_ADAPTER_ANCHOR_SPECS} - skipped)
            self.assertEqual(validation.table_count, len(resolved))
            self.assertEqual(validation.table_count, 380)
            self.assertFalse(skipped)

            conn = sqlite3.connect(derived_db)
            try:
                self.assertEqual(
                    conn.execute("SELECT character_id FROM seven_navi_comment WHERE comment_id=1000001").fetchone(),
                    (190801,) if sample is live else (190803,),
                )
                # Independent rows from the named 10071800 snapshot.
                for query, expected_row in (
                    ("SELECT action_6, action_15, depend_action_10 FROM skill_data WHERE skill_id=1400002", (140000206, 140000215, 140000204)),
                    ("SELECT action_value_4, action_value_7 FROM skill_action WHERE action_id=100201202", (12.0, 1.0)),
                    ("SELECT main_skill_5, main_skill_10 FROM unit_skill_data WHERE unit_id=211304", (2113045, 2113050)),
                ):
                    self.assertEqual(conn.execute(query).fetchone(), expected_row)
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
            self.assertEqual(prov["optional_missing_tables"], sorted(skipped))
            self.assertEqual(prov["adapter_schema_version"], cma.ADAPTER_SCHEMA_VERSION)
            self.assertEqual(prov["adapter_contract_sha256"], cma.current_master_adapter_contract_sha256())

    def test_stale_or_corrupt_cdb_provenance_does_not_invalidate_non_cdb_master_db(self) -> None:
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

            # Create a separate healthy non-CDB master.db and .bak baselines in the same folder.
            non_cdb_master = root / "master.db"
            shutil.copy2(derived_db, non_cdb_master)
            conn = sqlite3.connect(non_cdb_master)
            try:
                cur = conn.execute(
                    "UPDATE unit_comments SET description = 'Updated Robo Ninon line' WHERE id = 1001001"
                )
                self.assertEqual(cur.rowcount, 1)
                conn.commit()
            finally:
                conn.close()
            non_cdb_bak = root / "master.db.bak"
            shutil.copy2(non_cdb_master, non_cdb_bak)
            derived_bak = root / "master_cdb_derived.db.bak"
            shutil.copy2(non_cdb_master, derived_bak)

            # Stale cdb_master_provenance.json must NOT misclassify master.db or .bak baselines.
            snap_master = build_master_record_snapshot(non_cdb_master)
            self.assertIn("unit_comments", snap_master)
            self.assertIn("unit_comments", build_master_record_snapshot(non_cdb_bak))
            self.assertIn("unit_comments", build_master_record_snapshot(derived_bak))

            delta_out = root / "delta_non_cdb"
            plan = prepare_delta_plan(
                output_dir=delta_out,
                current_truth_version=10071800,
                current_targets=[],
                master_db_path=non_cdb_master,
                previous_master_db_path=non_cdb_bak,
            )
            self.assertTrue(plan.master_snapshot_available)
            self.assertEqual(plan.warnings, [])

            # Corrupted cdb_master_provenance.json must STILL allow non-CDB master.db,
            # while failing closed on master_cdb_derived.db.
            result.provenance_path.write_text("{broken json", encoding="utf-8")
            self.assertIn("unit_comments", build_master_record_snapshot(non_cdb_master))
            self.assertEqual(build_master_record_snapshot(derived_db), {})

            # Missing cdb_master_provenance.json must fail closed on master_cdb_derived.db,
            # and still allow non-CDB master.db.
            result.provenance_path.unlink()
            self.assertIn("unit_comments", build_master_record_snapshot(non_cdb_master))
            self.assertEqual(build_master_record_snapshot(derived_db), {})

            plan_missing_prov = prepare_delta_plan(
                output_dir=root / "delta_derived_missing_prov",
                current_truth_version=10071801,
                current_targets=[],
                master_db_path=derived_db,
            )
            self.assertFalse(plan_missing_prov.master_snapshot_available)
            self.assertTrue(plan_missing_prov.warnings)

            # Custom-named derived DB bound via derived_db_filename fails closed when tampered.
            custom_dir = root / "custom_derived_dir"
            custom_dir.mkdir()
            custom_derived = custom_dir / "custom_derived.db"
            cma.build_derived_master_db(
                src_sqlite,
                custom_derived,
                truth_version="10071800",
                anchor_specs=specs,
            )
            with patch.object(cma, "MASTER_ADAPTER_ANCHOR_SPECS", specs):
                self.assertIn("unit_comments", build_master_record_snapshot(custom_derived))
                with custom_derived.open("ab") as fh:
                    fh.write(b"\x00" * 16)
                self.assertEqual(build_master_record_snapshot(custom_derived), {})

    def test_symlink_rejection_runs_before_resolve_on_target_and_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_0003.sqlite"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)

            # Direct unit check that _reject_link_components is invoked with the pre-resolve paths.
            seen_paths: list[Path] = []
            real_reject = cma._reject_link_components

            def _record_reject(path: Path) -> None:
                seen_paths.append(Path(path))
                real_reject(path)

            target_db = root / "master_cdb_derived.db"
            prov_path = root / "custom_prov.json"
            with patch.object(cma, "_reject_link_components", side_effect=_record_reject):
                cma.build_derived_master_db(
                    src_sqlite,
                    target_db,
                    provenance_path=prov_path,
                    anchor_specs=specs,
                )
            self.assertGreaterEqual(len(seen_paths), 3)
            self.assertEqual(seen_paths[0].name, src_sqlite.name)
            self.assertEqual(seen_paths[1].name, target_db.name)
            self.assertEqual(seen_paths[2].name, prov_path.name)

            # Real filesystem symlink rejection for target_db and provenance_path (when OS permits).
            real_dir = root / "real_target_dir"
            real_dir.mkdir()
            link_dir = root / "link_dir"
            try:
                os.symlink(real_dir, link_dir, target_is_directory=True)
            except (OSError, NotImplementedError):
                return

            with self.assertRaises(cma.CdbMasterAdapterError) as ctx_db:
                cma.build_derived_master_db(
                    src_sqlite,
                    link_dir / "master_cdb_derived.db",
                    anchor_specs=specs,
                )
            self.assertEqual(ctx_db.exception.stage, "path_safety")
            self.assertFalse((real_dir / "master_cdb_derived.db").exists())

            with self.assertRaises(cma.CdbMasterAdapterError) as ctx_prov:
                cma.build_derived_master_db(
                    src_sqlite,
                    root / "safe_out.db",
                    provenance_path=link_dir / "cdb_master_provenance.json",
                    anchor_specs=specs,
                )
            self.assertEqual(ctx_prov.exception.stage, "path_safety")
            self.assertFalse((real_dir / "cdb_master_provenance.json").exists())

    def test_input_output_and_provenance_path_aliasing_rejected_without_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_0003.sqlite"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)
            before_sha = _sha256_file(src_sqlite)

            # 1) source == target_db
            with self.assertRaises(cma.CdbMasterAdapterError) as ctx1:
                cma.build_derived_master_db(src_sqlite, src_sqlite, anchor_specs=specs)
            self.assertEqual(ctx1.exception.code, "path_alias")

            # 2) source == provenance_path
            with self.assertRaises(cma.CdbMasterAdapterError) as ctx2:
                cma.build_derived_master_db(
                    src_sqlite,
                    root / "derived.db",
                    provenance_path=src_sqlite,
                    anchor_specs=specs,
                )
            self.assertEqual(ctx2.exception.code, "path_alias")

            # 3) target_db == provenance_path
            shared_out = root / "shared_target.db"
            with self.assertRaises(cma.CdbMasterAdapterError) as ctx3:
                cma.build_derived_master_db(
                    src_sqlite,
                    shared_out,
                    provenance_path=shared_out,
                    anchor_specs=specs,
                )
            self.assertEqual(ctx3.exception.code, "path_alias")

            # Case-variant alias on Windows/case-insensitive filesystems.
            if os.name == "nt":
                with self.assertRaises(cma.CdbMasterAdapterError) as ctx_case:
                    cma.build_derived_master_db(
                        src_sqlite,
                        root / "DECODED_0003.SQLITE",
                        anchor_specs=specs,
                    )
                self.assertEqual(ctx_case.exception.code, "path_alias")

            self.assertEqual(_sha256_file(src_sqlite), before_sha)
            self.assertFalse(shared_out.exists())

    def test_create_table_ddl_sanitizes_column_types_to_canonical_sqlite_affinities(self) -> None:
        cases = {
            "INTEGER PRIMARY KEY": "INTEGER",
            "INT NOT NULL": "INTEGER",
            "BIGINT": "INTEGER",
            "UNSIGNED BIG INT": "INTEGER",
            "VARCHAR(255)": "TEXT",
            "NVARCHAR(64) COLLATE NOCASE": "TEXT",
            "CLOB": "TEXT",
            "TEXT, injected INT": "TEXT",
            "TEXT CHECK(1=0)": "TEXT",
            "DOUBLE PRECISION": "REAL",
            "FLOAT": "REAL",
            "BLOB": "BLOB",
            "DECIMAL(10, 2)": "NUMERIC",
            "NUMERIC": "NUMERIC",
            "": "BLOB",
            None: "BLOB",
            "$$$": "TEXT",
            "PRIMARY KEY": "TEXT",
        }
        canonical_set = {"INTEGER", "TEXT", "BLOB", "REAL", "NUMERIC"}
        for raw, expected in cases.items():
            actual = cma._normalize_sqlite_type_affinity(raw)
            self.assertIn(actual, canonical_set)
            self.assertEqual(actual, expected, msg=f"raw={raw!r}")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_exotic.sqlite"
            derived_db = root / "master_cdb_derived.db"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)
            before_sha = _sha256_file(src_sqlite)

            real_resolve = cma.resolve_cdb_anchor_map

            def _inject_hostile_column_types(*args, **kwargs):
                report = real_resolve(*args, **kwargs)
                ud_types = report["resolved_tables"]["unit_data"]["column_types"]
                ud_types["unit_id"] = "INTEGER PRIMARY KEY"
                ud_types["unit_name"] = "TEXT, injected INT CHECK(1=0)"
                ud_types["kana"] = "VARCHAR(255) NOT NULL COLLATE NOCASE"
                ud_types["comment"] = "DOUBLE PRECISION"
                return report

            with patch.object(cma, "resolve_cdb_anchor_map", side_effect=_inject_hostile_column_types):
                result = cma.build_derived_master_db(
                    src_sqlite,
                    derived_db,
                    truth_version="10071800",
                    anchor_specs=specs,
                )

            self.assertEqual(_sha256_file(src_sqlite), before_sha)
            self.assertTrue(DatabaseUpdater.validate_database_file(derived_db).valid)
            conn = sqlite3.connect(derived_db)
            try:
                views = conn.execute("SELECT name FROM sqlite_master WHERE type='view'").fetchall()
                self.assertEqual(views, [])
                table_names = [
                    row[0]
                    for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                    ).fetchall()
                ]
                for tbl in table_names:
                    pragma = conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()
                    self.assertTrue(any(int(r[5]) > 0 for r in pragma), msg=f"Missing PK on {tbl}")
                    for col_row in pragma:
                        self.assertIn(col_row[2], canonical_set, msg=f"{tbl}.{col_row[1]}={col_row[2]!r}")
                ud_cols = {
                    r[1]: r[2] for r in conn.execute('PRAGMA table_info("unit_data")').fetchall()
                }
                self.assertNotIn("injected", ud_cols)
                self.assertEqual(ud_cols["unit_id"], "INTEGER")
                self.assertEqual(ud_cols["unit_name"], "TEXT")
                self.assertEqual(ud_cols["kana"], "TEXT")
                self.assertEqual(ud_cols["comment"], "REAL")
            finally:
                conn.close()
            self.assertEqual(result.provenance["derived_db_filename"], derived_db.name)

    def test_divergent_twin_tables_fail_closed_for_row_count_and_content_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_0003.sqlite"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)

            # Baseline: identical twins resolve cleanly.
            clean_report = cam.resolve_cdb_anchor_map(src_sqlite, anchor_specs=specs)
            self.assertEqual(clean_report["status"], "passed")
            uc_info = clean_report["resolved_tables"]["unit_comments"]
            self.assertEqual(uc_info["twin_count"], 2)
            self.assertTrue(uc_info["row_counts_consistent"])
            self.assertTrue(uc_info["content_consistent"])
            twin_a, twin_b = uc_info["twin_tables"]
            twin_a_cols = uc_info["columns_by_table"][twin_a]
            twin_b_cols = uc_info["columns_by_table"][twin_b]

            # Case 1: same row count (4 == 4), different mapped content on a non-anchor row -> fails closed.
            content_diff_db = root / "content_diff.sqlite"
            shutil.copy2(src_sqlite, content_diff_db)
            conn = sqlite3.connect(content_diff_db)
            try:
                conn.execute(
                    f'INSERT INTO "{twin_a}" ("{twin_a_cols["id"]}", "{twin_a_cols["unit_id"]}", "{twin_a_cols["description"]}") '
                    "VALUES (9999001, 100101, 'Twin A extra line')"
                )
                conn.execute(
                    f'INSERT INTO "{twin_b}" ("{twin_b_cols["id"]}", "{twin_b_cols["unit_id"]}", "{twin_b_cols["description"]}") '
                    "VALUES (9999001, 100101, 'Twin B tampered line')"
                )
                conn.commit()
            finally:
                conn.close()

            diff_report = cam.resolve_cdb_anchor_map(content_diff_db, anchor_specs=specs)
            self.assertEqual(diff_report["status"], "failed")
            self.assertIn("unit_comments", diff_report["unresolved_tables"])
            self.assertEqual(
                diff_report["unresolved_tables"]["unit_comments"]["reason"],
                "divergent_twins",
            )
            self.assertTrue(diff_report["unresolved_tables"]["unit_comments"]["row_counts_consistent"])
            self.assertFalse(diff_report["unresolved_tables"]["unit_comments"]["content_consistent"])
            self.assertNotIn("unit_comments", diff_report["resolved_tables"])
            with self.assertRaises(cma.CdbMasterAdapterError) as ctx_content:
                cma.build_derived_master_db(
                    content_diff_db,
                    root / "out_content_diff.db",
                    anchor_specs=specs,
                )
            self.assertEqual(ctx_content.exception.stage, "anchor_resolution")

            # Case 2: row-count divergence (4 vs 3) -> fails closed.
            row_diff_db = root / "row_diff.sqlite"
            shutil.copy2(src_sqlite, row_diff_db)
            conn = sqlite3.connect(row_diff_db)
            try:
                conn.execute(
                    f'INSERT INTO "{twin_a}" ("{twin_a_cols["id"]}", "{twin_a_cols["unit_id"]}", "{twin_a_cols["description"]}") '
                    "VALUES (9999002, 100101, 'Extra row only in twin A')"
                )
                conn.commit()
            finally:
                conn.close()

            row_report = cam.resolve_cdb_anchor_map(row_diff_db, anchor_specs=specs)
            self.assertEqual(row_report["status"], "failed")
            self.assertEqual(
                row_report["unresolved_tables"]["unit_comments"]["reason"],
                "divergent_twins",
            )
            self.assertFalse(row_report["unresolved_tables"]["unit_comments"]["row_counts_consistent"])

    def test_badge_status_fallback_never_fabricates_authenticated_or_rsa(self) -> None:
        short_empty, note_empty = KyoukaAssetExplorerApp._format_master_db_badge_status(
            MASTER_DB_SOURCE_OFFICIAL_CDB, {}
        )
        self.assertEqual(short_empty, "Unverified (0003.cdb)")
        self.assertNotIn("OK", short_empty)
        self.assertNotIn("authenticated", note_empty)
        self.assertIn("RSA signature: unknown", note_empty)
        self.assertIn("AES-GCM: unknown", note_empty)

        short_rsa_only, note_rsa_only = KyoukaAssetExplorerApp._format_master_db_badge_status(
            MASTER_DB_SOURCE_OFFICIAL_CDB, {"rsa_signature_status": "verified"}
        )
        self.assertEqual(short_rsa_only, "Unverified (0003.cdb)")
        self.assertIn("AES-GCM: unknown", note_rsa_only)

        short_local, note_local = KyoukaAssetExplorerApp._format_master_db_badge_status(
            MASTER_DB_SOURCE_OFFICIAL_CDB,
            {"rsa_signature_status": "not_applicable", "aes_gcm_status": "not_applicable"},
        )
        self.assertEqual(short_local, "OK (0003.cdb, local SQLite)")
        self.assertIn("not applicable", note_local)

        short_rsa, note_rsa = KyoukaAssetExplorerApp._format_master_db_badge_status(
            MASTER_DB_SOURCE_OFFICIAL_CDB,
            {"rsa_signature_status": "verified", "aes_gcm_status": "authenticated"},
        )
        self.assertEqual(short_rsa, "OK (0003.cdb, RSA/GCM)")
        self.assertIn("RSA-2048", note_rsa)

        # _refresh_master_db_status falls back to cdb_master_provenance.json when .meta.json is absent,
        # and shows Unverified when both sidecars are absent.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            derived_db = root / "master_cdb_derived.db"
            derived_db.write_bytes(b"SQLite format 3\x00" + b"\x00" * 128)
            prov_path = root / cma.MASTER_CDB_PROVENANCE_FILENAME

            captured: list[tuple[str, str]] = []
            app = object.__new__(KyoukaAssetExplorerApp)
            app.settings = RuntimeSettings(master_db_source=MASTER_DB_SOURCE_OFFICIAL_CDB)
            app._active_master_db_path = lambda: derived_db
            app._set_master_db_status = lambda short, detail: captured.append((short, detail))
            app._set_metadata_availability = Mock()

            KyoukaAssetExplorerApp._refresh_master_db_status(app)
            self.assertEqual(captured[-1][0], "Unverified (0003.cdb)")
            self.assertIn("AES-GCM: unknown", captured[-1][1])

            prov_path.write_text(
                json.dumps({
                    "provider": "official_cdb",
                    "derived_db_filename": derived_db.name,
                    "truth_version": "10071800",
                    "rsa_signature_status": "skipped_by_config",
                    "aes_gcm_status": "authenticated",
                }),
                encoding="utf-8",
            )
            KyoukaAssetExplorerApp._refresh_master_db_status(app)
            self.assertEqual(captured[-1][0], "OK (0003.cdb, partial/GCM)")
            self.assertIn("10071800", captured[-1][1])
            self.assertIn("skipped_by_config", captured[-1][1])

    def test_adapter_reuse_checks_expected_size_md5_truth_version_and_provenance_completeness(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_0003.sqlite"
            derived_db = root / "master_cdb_derived.db"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)
            actual_size = src_sqlite.stat().st_size
            actual_md5 = hashlib.md5(src_sqlite.read_bytes()).hexdigest()

            first = cma.build_derived_master_db(
                src_sqlite,
                derived_db,
                truth_version="",
                anchor_specs=specs,
            )
            self.assertFalse(first.reused)
            self.assertEqual(first.provenance["derived_db_filename"], derived_db.name)

            # Mismatched expected_size or expected_md5 must reject BEFORE cache reuse.
            with self.assertRaises(cma.CdbMasterAdapterError) as ctx_size:
                cma.build_derived_master_db(
                    src_sqlite,
                    derived_db,
                    expected_size=actual_size + 1,
                    anchor_specs=specs,
                )
            self.assertEqual(ctx_size.exception.stage, "manifest_integrity")

            with self.assertRaises(cma.CdbMasterAdapterError) as ctx_md5:
                cma.build_derived_master_db(
                    src_sqlite,
                    derived_db,
                    expected_size=actual_size,
                    expected_md5="0" * 32,
                    anchor_specs=specs,
                )
            self.assertEqual(ctx_md5.exception.stage, "manifest_integrity")

            # Empty recorded truth_version -> requested non-empty truth_version must rebuild.
            rebuilt_tv = cma.build_derived_master_db(
                src_sqlite,
                derived_db,
                truth_version="10071800",
                expected_size=actual_size,
                expected_md5=actual_md5,
                anchor_specs=specs,
            )
            self.assertFalse(rebuilt_tv.reused)
            self.assertEqual(rebuilt_tv.provenance["truth_version"], "10071800")

            # Tampering provenance source_kind or derived_db_filename forces rebuild.
            prov_data = json.loads(rebuilt_tv.provenance_path.read_text(encoding="utf-8"))
            prov_data["derived_db_filename"] = "other.db"
            rebuilt_tv.provenance_path.write_text(json.dumps(prov_data), encoding="utf-8")
            rebuilt_fn = cma.build_derived_master_db(
                src_sqlite,
                derived_db,
                truth_version="10071800",
                anchor_specs=specs,
            )
            self.assertFalse(rebuilt_fn.reused)

            # _can_reuse_existing rejects cdb_v3 provenance without authenticated AES-GCM.
            prov_data = json.loads(rebuilt_fn.provenance_path.read_text(encoding="utf-8"))
            prov_data["source_kind"] = "cdb_v3"
            prov_data["source_cdb_sha256"] = "a" * 64
            prov_data["aes_gcm_status"] = "unknown"
            prov_data["rsa_signature_status"] = "skipped_by_config"
            rebuilt_fn.provenance_path.write_text(json.dumps(prov_data), encoding="utf-8")
            self.assertIsNone(
                cma._can_reuse_existing(
                    target_db=derived_db,
                    provenance_path=rebuilt_fn.provenance_path,
                    source_kind="cdb_v3",
                    input_sha256="a" * 64,
                    truth_version="10071800",
                    skip_signature=True,
                    force=False,
                )
            )

    def test_database_updater_official_cdb_rebuilds_on_missing_provenance_and_rolls_back_on_meta_failure(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            derived_target = root / "master_cdb_derived.db"
            cdb_cache = root / "cdb_cache" / "a"
            cdb_cache.mkdir(parents=True)
            local_cdb = cdb_cache / "masterdata_master_0003.cdb"
            payload = b"dummy-v1"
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
            src_sqlite = root / "decoded.sqlite"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)
            real_build = cma.build_derived_master_db

            def fake_build_derived(_source_cdb, dest_db, **kwargs):
                return real_build(
                    src_sqlite,
                    dest_db,
                    truth_version=kwargs.get("truth_version", "10071800"),
                    force=kwargs.get("force", False),
                    anchor_specs=specs,
                )

            with (
                patch("src.version_finder.get_latest_version", return_value=10071800),
                patch("src.manifests.AssetManifest", return_value=fake_asset_manifest),
                patch("src.cdb_master_adapter.build_derived_master_db", side_effect=fake_build_derived),
                patch.object(cma, "MASTER_ADAPTER_ANCHOR_SPECS", specs),
            ):
                remote = updater.check_for_update()
                updater.ensure_latest()

                local_val = DatabaseUpdater.validate_database_file(derived_target)
                self.assertTrue(local_val.valid)
                self.assertFalse(updater._needs_update(remote, local_val))

                previous = derived_target.read_bytes()
                victim = derived_target.with_name("victim")
                victim.write_bytes(b"keep")
                for link in ("hardlink_to", "symlink_to"):
                    with self.subTest(link=link):
                        updater.backup_path.unlink(missing_ok=True)
                        try:
                            getattr(updater.backup_path, link)(victim)
                        except OSError as exc:
                            if link == "symlink_to":
                                self.skipTest(str(exc))
                            raise
                        updater._download_and_install_official_cdb_locked(remote, force=True)
                        self.assertEqual(victim.read_bytes(), b"keep")
                        self.assertEqual(updater.backup_path.read_bytes(), previous)

                # Missing cdb_master_provenance.json must force update.
                prov_path = derived_target.with_name(cma.MASTER_CDB_PROVENANCE_FILENAME)
                orig_prov_bytes = prov_path.read_bytes()
                prov_path.unlink()
                self.assertTrue(updater._needs_update(remote, local_val))

                # Corrupt cdb_master_provenance.json must force update.
                prov_path.write_text("{bad", encoding="utf-8")
                self.assertTrue(updater._needs_update(remote, local_val))
                prov_path.write_bytes(orig_prov_bytes)
                self.assertFalse(updater._needs_update(remote, local_val))

                # Legacy provenance missing adapter_contract_sha256 must force rebuild on same TruthVersion.
                legacy_prov = json.loads(orig_prov_bytes.decode("utf-8"))
                legacy_prov.pop("adapter_contract_sha256", None)
                prov_path.write_text(json.dumps(legacy_prov), encoding="utf-8")
                self.assertTrue(updater._needs_update(remote, local_val))
                prov_path.write_bytes(orig_prov_bytes)
                self.assertFalse(updater._needs_update(remote, local_val))

                # Spec/contract drift on same TruthVersion triggers rebuild from local verified CDB without CDN download.
                drifted_specs = tuple(
                    TableAnchorSpec(
                        logical_name=s.logical_name,
                        category=s.category,
                        min_cols=s.min_cols + (1 if s.logical_name == "unit_comments" else 0),
                        min_int_cols=s.min_int_cols,
                        min_text_cols=s.min_text_cols,
                        pk_arity=s.pk_arity,
                        key_column=s.key_column,
                        primary_anchor_key=s.primary_anchor_key,
                        primary_anchor_text=s.primary_anchor_text,
                        export_fields=s.export_fields,
                        column_anchors=s.column_anchors,
                        unit_id_column=s.unit_id_column,
                        min_anchor_hits=s.min_anchor_hits,
                        optional=s.optional,
                        pk_columns=s.pk_columns,
                        composite_column_anchors=s.composite_column_anchors,
                        value_column_anchors=s.value_column_anchors,
                    )
                    for s in specs
                )
                with patch.object(cma, "MASTER_ADAPTER_ANCHOR_SPECS", drifted_specs):
                    self.assertTrue(updater._needs_update(remote, local_val))
                prov_path.write_bytes(orig_prov_bytes)

                # Configuring certificate_path when local metadata is not RSA-verified must force update.
                cert_updater = DatabaseUpdater.for_settings(
                    RuntimeSettings(master_db_source=MASTER_DB_SOURCE_OFFICIAL_CDB),
                    derived_target,
                    certificate_path=root / "cert.pem",
                )
                self.assertTrue(cert_updater._needs_update(remote, local_val))

            # Metadata replace failure must roll back BOTH derived DB and provenance sidecar.
            orig_db_bytes = derived_target.read_bytes()
            orig_meta_bytes = updater.meta_path.read_bytes()

            real_replace = os.replace

            def _fail_meta_replace(src_p, dst_p):
                if Path(dst_p) == updater.meta_path:
                    raise OSError("Simulated metadata promotion failure")
                return real_replace(src_p, dst_p)

            with (
                patch("src.cdb_master_adapter.build_derived_master_db", side_effect=fake_build_derived),
                patch("src.db_updater.os.replace", side_effect=_fail_meta_replace),
            ):
                with self.assertRaises(DatabaseUpdateError):
                    updater._download_and_install_official_cdb_locked(
                        remote,
                        force=True,
                    )

            self.assertEqual(derived_target.read_bytes(), orig_db_bytes)
            self.assertEqual(prov_path.read_bytes(), orig_prov_bytes)
            self.assertEqual(updater.meta_path.read_bytes(), orig_meta_bytes)

    def test_reset_settings_and_dataminer_provider_switch_invalidate_cached_mdb(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded.sqlite"
            derived_db = root / "master_cdb_derived.db"
            robo_db = root / "master.db"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)
            cma.build_derived_master_db(src_sqlite, derived_db, anchor_specs=specs)
            shutil.copy2(derived_db, robo_db)

            Dataminer.reset_database_cache()
            try:
                # 1) _reset_settings_to_default clears Dataminer._mdb & GUI unit caches.
                Dataminer._mdb = MDB(robo_db)
                Dataminer._cysp2skel = object()
                Cysp2Skel._unit_class_data = {"103601": {"prefab_id": "103601"}}
                MetadataCatalog(Dataminer._mdb).japanese_text_field_inventory()
                self.assertTrue(MetadataCatalog._japanese_fields_cache_by_database)

                app = object.__new__(KyoukaAssetExplorerApp)
                app.settings = RuntimeSettings(
                    master_db_source=MASTER_DB_SOURCE_ROBO_NINON, version=10071800,
                )
                app._dm_lock = __import__("threading").Lock()
                app._dm = object()
                app._last_queue_preview_sig = ("stale",)
                app._metadata_units_cache_signature = ("stale",)
                app._metadata_units = [{"unit_id": 103601}]
                app._metadata_units_by_label = {"kyouka": 103601}
                app._sync_settings_to_widgets = Mock()
                app._refresh_tool_badges = Mock()
                app._refresh_master_db_status = Mock()
                app._append_log = Mock()

                cfg_out = root / "kyouka_config.json"
                with (
                    patch.object(config_module, "SETTINGS_PATH", cfg_out),
                    patch("src.gui.SETTINGS_PATH", cfg_out),
                ):
                    KyoukaAssetExplorerApp._reset_settings_to_default(app)

                self.assertFalse(hasattr(app, "version_var"))
                self.assertIsNone(app.settings.version)
                self.assertIsNone(app._last_queue_preview_sig)
                self.assertIsNone(app._dm)
                self.assertEqual(app.settings.master_db_source, MASTER_DB_SOURCE_OFFICIAL_CDB)
                self.assertIsNone(Dataminer._mdb)
                self.assertIsNone(Dataminer._cysp2skel)
                self.assertIsNone(Cysp2Skel._unit_class_data)
                self.assertEqual(MetadataCatalog._japanese_fields_cache_by_database, {})
                self.assertIsNone(app._metadata_units_cache_signature)
                self.assertEqual(app._metadata_units, [])
                self.assertEqual(app._metadata_units_by_label, {})

                # 2) Dataminer.settings setter & distinct Dataminer instances never return stale provider DB.
                def _fake_for_settings(settings, *_args, **_kwargs):
                    target = get_master_db_path(settings, app_root=root)
                    return SimpleNamespace(ensure_latest=lambda **_kw: target)

                with (
                    patch("src.dataminer.get_master_db_path", side_effect=lambda s=None: get_master_db_path(s, app_root=root)),
                    patch.object(DatabaseUpdater, "for_settings", side_effect=_fake_for_settings),
                ):
                    dm_official = Dataminer(
                        version=10071800,
                        settings=RuntimeSettings(master_db_source=MASTER_DB_SOURCE_OFFICIAL_CDB),
                    )
                    self.assertEqual(dm_official.mdb.path, derived_db.resolve())

                    # Mutating settings on existing instance invalidates cached MDB.
                    dm_official.settings = RuntimeSettings(master_db_source=MASTER_DB_SOURCE_ROBO_NINON)
                    self.assertIsNone(Dataminer._mdb)
                    self.assertEqual(dm_official.mdb.path, robo_db.resolve())

                    # Second Dataminer configured for official_cdb auto-switches cached MDB.
                    dm_second = Dataminer(
                        version=10071800,
                        settings=RuntimeSettings(master_db_source=MASTER_DB_SOURCE_OFFICIAL_CDB),
                    )
                    self.assertEqual(dm_second.mdb.path, derived_db.resolve())
            finally:
                Dataminer.reset_database_cache()

    def test_cli_resolve_alias_uses_active_provider_master_db(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded.sqlite"
            derived_db = root / "master_cdb_derived.db"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)
            cma.build_derived_master_db(src_sqlite, derived_db, anchor_specs=specs)
            self.assertFalse((root / "master.db").exists())

            buf = io.StringIO()
            args = Namespace(
                validate_sample=None,
                inspect_cdb=None,
                export_cdb_text=None,
                resolve_alias="kyouka",
                alias_db=None,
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
            with (
                patch.object(config_module, "APP_ROOT", root),
                redirect_stdout(buf),
            ):
                rc = cli_module._run_noninteractive(
                    args, RuntimeSettings(master_db_source=MASTER_DB_SOURCE_OFFICIAL_CDB)
                )
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertIn(103601, payload["resolved_unit_ids"])

    def test_adapter_contract_fingerprint_invalidates_cache_on_spec_change_and_legacy_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_0003.sqlite"
            derived_db = root / "master_cdb_derived.db"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)

            first = cma.build_derived_master_db(
                src_sqlite,
                derived_db,
                truth_version="10071800",
                anchor_specs=specs,
            )
            self.assertFalse(first.reused)
            self.assertEqual(first.provenance["adapter_schema_version"], cma.ADAPTER_SCHEMA_VERSION)
            self.assertEqual(
                first.provenance["adapter_contract_sha256"],
                cma.compute_adapter_contract_sha256(specs),
            )

            self.assertEqual(cma.ADAPTER_SCHEMA_VERSION, 3)
            baseline = cma.compute_adapter_contract_sha256(MASTER_ADAPTER_ANCHOR_SPECS[:51])
            self.assertFalse(cma.is_matching_adapter_contract({
                "adapter_schema_version": 3, "adapter_contract_sha256": baseline,
            }))

            # Exact same contract reuses cache.
            reused = cma.build_derived_master_db(
                src_sqlite,
                derived_db,
                truth_version="10071800",
                anchor_specs=specs,
            )
            self.assertTrue(reused.reused)

            # Adding an optional spec or changing a spec invalidates reuse on the same TruthVersion.
            extra_opt = TableAnchorSpec(
                logical_name="optional_extra_table",
                category="caravan",
                min_cols=2,
                min_int_cols=1,
                min_text_cols=1,
                pk_arity=1,
                key_column="id",
                primary_anchor_key="id",
                primary_anchor_text="text",
                optional=True,
                export_fields=(),
                column_anchors={("id", "text"): (AnchorDigestPair(1, "0" * 64), AnchorDigestPair(2, "1" * 64))},
            )
            changed = cma.build_derived_master_db(
                src_sqlite,
                derived_db,
                truth_version="10071800",
                anchor_specs=(*specs, extra_opt),
            )
            self.assertFalse(changed.reused)
            self.assertNotEqual(
                changed.provenance["adapter_contract_sha256"],
                first.provenance["adapter_contract_sha256"],
            )

            # Stripping legacy adapter_contract_sha256 forces rebuild.
            prov = json.loads(changed.provenance_path.read_text(encoding="utf-8"))
            prov.pop("adapter_contract_sha256", None)
            changed.provenance_path.write_text(json.dumps(prov), encoding="utf-8")
            rebuilt_legacy = cma.build_derived_master_db(
                src_sqlite,
                derived_db,
                truth_version="10071800",
                anchor_specs=(*specs, extra_opt),
            )
            self.assertFalse(rebuilt_legacy.reused)

    def test_adapter_canonicalizes_composite_pk_ddl_and_rejects_duplicate_specs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_swapped.sqlite"
            derived_db = root / "master_cdb_derived.db"
            base_specs, _ = _build_synthetic_obfuscated_db(src_sqlite)

            # Add a composite-PK table with physical PK (mastery_id, slot_level)
            # vs logical spec.pk_columns = ("slot_level", "mastery_id").
            rows = [
                (2, 10101, "Slot 2 Mastery 10101"),
                (1, 10102, "Slot 1 Mastery 10102"),
                (1, 10101, "Slot 1 Mastery 10101"),
            ]
            conn = sqlite3.connect(src_sqlite)
            try:
                for twin_prefix in ("v1_01_", "v1_02_"):
                    tbl = f"{twin_prefix}comp_swap"
                    conn.execute(
                        f'CREATE TABLE "{tbl}" ('
                        '"c_mast" INTEGER NOT NULL, "c_slot" INTEGER NOT NULL, '
                        '"c_name" TEXT NOT NULL, "c_pad" INTEGER NOT NULL, '
                        'PRIMARY KEY ("c_mast", "c_slot"))'
                    )
                    conn.executemany(
                        f'INSERT INTO "{tbl}" ("c_slot", "c_mast", "c_name", "c_pad") VALUES (?, ?, ?, 0)',
                        rows,
                    )
                conn.commit()
            finally:
                conn.close()

            comp_spec = TableAnchorSpec(
                logical_name="unit_role_mastery_slot_data",
                category="talent_knight",
                min_cols=4,
                min_int_cols=3,
                min_text_cols=1,
                pk_arity=2,
                key_column="slot_level",
                primary_anchor_key="slot_level",
                primary_anchor_text="name",
                pk_columns=("slot_level", "mastery_id"),
                export_fields=("name",),
                column_anchors={},
                composite_column_anchors={
                    (("slot_level", "mastery_id"), "name"): tuple(
                        CompositeAnchorDigestPair(
                            (r[0], r[1]), anchor_digest_composite((r[0], r[1]), r[2])
                        )
                        for r in rows
                    ),
                },
            )
            full_specs = (*base_specs, comp_spec)

            # Duplicate logical_name specs fail closed before modifying target DB.
            with self.assertRaises(cma.CdbMasterAdapterError) as dup_ctx:
                cma.build_derived_master_db(
                    src_sqlite,
                    derived_db,
                    truth_version="10071800",
                    anchor_specs=(*full_specs, comp_spec),
                )
            self.assertEqual(dup_ctx.exception.stage, "anchor_resolution")

            res = cma.build_derived_master_db(
                src_sqlite,
                derived_db,
                truth_version="10071800",
                anchor_specs=full_specs,
            )
            self.assertEqual(
                res.provenance["resolved_tables"]["unit_role_mastery_slot_data"]["pk_columns"],
                ["slot_level", "mastery_id"],
            )
            dconn = sqlite3.connect(derived_db)
            try:
                pk_cols = [
                    r[1]
                    for r in sorted(
                        (row for row in dconn.execute('PRAGMA table_info("unit_role_mastery_slot_data")') if row[5] > 0),
                        key=lambda row: row[5],
                    )
                ]
                self.assertEqual(pk_cols, ["slot_level", "mastery_id"])
            finally:
                dconn.close()

    def test_adapter_dynamic_default_specs_schema_version_reuse_and_optional_error_wording(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_dyn.sqlite"
            derived_db = root / "master_cdb_derived.db"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)

            # compute_adapter_contract_sha256() and build_derived_master_db() resolve patched module binding.
            with patch.object(cma, "MASTER_ADAPTER_ANCHOR_SPECS", specs):
                self.assertEqual(
                    cma.compute_adapter_contract_sha256(),
                    cma.compute_adapter_contract_sha256(specs),
                )
                built = cma.build_derived_master_db(
                    src_sqlite,
                    derived_db,
                    truth_version="10071800",
                )
                self.assertFalse(built.reused)
                self.assertEqual(
                    built.provenance["adapter_contract_sha256"],
                    cma.compute_adapter_contract_sha256(specs),
                )

                # Explicit expected_contract_sha256 is normalized (uppercase + whitespace).
                reused_norm = cma._can_reuse_existing(
                    target_db=derived_db,
                    provenance_path=built.provenance_path,
                    source_kind="decoded_sqlite",
                    input_sha256=built.decoded_sqlite_sha256,
                    truth_version="10071800",
                    skip_signature=True,
                    force=False,
                    expected_contract_sha256=f"  {built.provenance['adapter_contract_sha256'].upper()}  ",
                )
                self.assertIsNotNone(reused_norm)

                # Mismatched / legacy / boolean adapter_schema_version rejects reuse even with matching hash.
                orig_prov = json.loads(built.provenance_path.read_text(encoding="utf-8"))
                for bad_ver in (1, 2, None, True, "3"):
                    tampered = dict(orig_prov)
                    if bad_ver is None:
                        tampered.pop("adapter_schema_version", None)
                    else:
                        tampered["adapter_schema_version"] = bad_ver
                    built.provenance_path.write_text(json.dumps(tampered), encoding="utf-8")
                    self.assertIsNone(
                        cma._can_reuse_existing(
                            target_db=derived_db,
                            provenance_path=built.provenance_path,
                            source_kind="decoded_sqlite",
                            input_sha256=built.decoded_sqlite_sha256,
                            truth_version="10071800",
                            skip_signature=True,
                            force=False,
                        ),
                        msg=f"adapter_schema_version={bad_ver!r} should not be reused",
                    )

            # Optional table failing closed (ambiguous) must not mislabel it as "required table(s)".
            ambig_opt = TableAnchorSpec(
                logical_name="optional_ambig_table",
                category="caravan",
                min_cols=2,
                min_int_cols=1,
                min_text_cols=1,
                pk_arity=1,
                key_column="id",
                primary_anchor_key="id",
                primary_anchor_text="text",
                optional=True,
                export_fields=("text",),
                column_anchors={
                    ("id", "text"): (
                        AnchorDigestPair(1, anchor_digest(1, "Dup Text 1")),
                        AnchorDigestPair(2, anchor_digest(2, "Dup Text 2")),
                    ),
                },
            )
            conn = sqlite3.connect(src_sqlite)
            try:
                for idx in range(3):
                    conn.execute(
                        f'CREATE TABLE "v1_opt_ambig_{idx}" ("c_id" INTEGER PRIMARY KEY, "c_t" TEXT NOT NULL)'
                    )
                    conn.executemany(
                        f'INSERT INTO "v1_opt_ambig_{idx}" VALUES (?, ?)',
                        [(1, "Dup Text 1"), (2, "Dup Text 2")],
                    )
                conn.commit()
            finally:
                conn.close()

            with self.assertRaises(cma.CdbMasterAdapterError) as err_ctx:
                cma.build_derived_master_db(
                    src_sqlite,
                    root / "out_ambig.db",
                    truth_version="10071800",
                    anchor_specs=(*specs, ambig_opt),
                )
            self.assertIn("optional_ambig_table", str(err_ctx.exception))
            self.assertNotIn("required table(s)", str(err_ctx.exception).casefold())

            isolated = replace(ambig_opt, isolate_optional=True, exact_shape=True, pk_columns=("id",))
            self.assertNotEqual(
                cma.compute_adapter_contract_sha256((isolated,)),
                cma.compute_adapter_contract_sha256((replace(isolated, isolate_optional=False),)),
            )
            self.assertEqual(cam.resolve_cdb_anchor_map(src_sqlite, anchor_specs=(isolated,))["status"], "failed")
            expanded = (*specs, isolated)
            with patch.object(cam, "_load_v1_schemas", wraps=cam._load_v1_schemas) as load:
                partial = cma.build_derived_master_db(src_sqlite, derived_db, anchor_specs=expanded)
                load.assert_called_once()
            name = isolated.logical_name
            issues = partial.provenance["optional_table_issues"]
            self.assertEqual(issues[name]["reason"], "ambiguous_mapping")

            # Two matching copies, but a non-anchor BLOB fails after CREATE and the first batch.
            with closing(sqlite3.connect(src_sqlite)) as conn:
                conn.execute("DROP TABLE v1_opt_ambig_2")
                for idx in range(2):
                    conn.execute(f"INSERT INTO v1_opt_ambig_{idx} VALUES (3, X'FF')")
                conn.commit()
            with patch.object(cma, "_BATCH_SIZE", 2):
                partial = cma.build_derived_master_db(src_sqlite, derived_db, anchor_specs=expanded)
            self.assertEqual(partial.provenance["optional_table_issues"][name]["reason"], "projection_mismatch")
            self.assertIn(name, partial.provenance["optional_missing_tables"])
            self.assertNotIn(name, partial.provenance["resolved_tables"])
            with closing(sqlite3.connect(derived_db)) as conn:
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertNotIn(name, tables)
            self.assertIn("unit_data", tables)

    def test_wave2_string_pk_and_value_anchored_exact_projections(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_w2.sqlite"
            derived_db = root / "derived_w2.db"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)

            str_spec = cam.TableAnchorSpec(
                logical_name="synthetic_srt_action",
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
                        cam.StrKeyAnchorDigestPair("ACT_1", cam.anchor_digest_str_key("ACT_1", "Talk 1")),
                        cam.StrKeyAnchorDigestPair("ACT_2", cam.anchor_digest_str_key("ACT_2", "Talk 2")),
                    ),
                },
                optional=True,
                require_twins=True,
                isolate_optional=True,
            )
            val_spec = cam.TableAnchorSpec(
                logical_name="synthetic_srt_reward",
                category="adapter",
                min_cols=3,
                min_int_cols=2,
                min_text_cols=1,
                exact_shape=True,
                pk_columns=("id",),
                pk_arity=1,
                key_column="id",
                primary_anchor_key="id",
                primary_anchor_text="reward_id_1",
                min_anchor_hits=1,
                export_fields=(),
                column_anchors={
                    ("id", "mission_detail"): (
                        cam.AnchorDigestPair(15, cam.anchor_digest(15, "Shared Text")),
                    ),
                },
                value_column_anchors={
                    ("id", "reward_id_1"): (
                        cam.AnchorDigestPair(15, cam.anchor_digest_value(15, 11001039)),
                    ),
                },
                optional=True,
                require_twins=True,
                isolate_optional=True,
            )

            self.assertNotEqual(
                cma.compute_adapter_contract_sha256((str_spec,)),
                cma.compute_adapter_contract_sha256((replace(
                    str_spec,
                    str_column_anchors={
                        ("action_name", "talk_text"): (
                            cam.StrKeyAnchorDigestPair("ACT_1", cam.anchor_digest_str_key("ACT_1", "Talk X")),
                            cam.StrKeyAnchorDigestPair("ACT_2", cam.anchor_digest_str_key("ACT_2", "Talk 2")),
                        ),
                    },
                ),)),
            )

            with closing(sqlite3.connect(src_sqlite)) as conn:
                for suffix in ("a", "b"):
                    conn.execute(
                        f'CREATE TABLE "v1_w2_str_{suffix}" '
                        '("k" TEXT PRIMARY KEY, "flag" INTEGER, "txt" TEXT)'
                    )
                    conn.executemany(
                        f'INSERT INTO "v1_w2_str_{suffix}" VALUES (?, ?, ?)',
                        [("ACT_1", 1, "Talk 1"), ("ACT_2", 2, "Talk 2")],
                    )
                    conn.execute(
                        f'CREATE TABLE "v1_w2_val_{suffix}" '
                        '("k" INTEGER PRIMARY KEY, "rid" INTEGER, "txt" TEXT)'
                    )
                    conn.execute(
                        f'INSERT INTO "v1_w2_val_{suffix}" VALUES (15, 11001039, "Shared Text")'
                    )
                    # Decoy with identical text but different reward_id_1.
                    conn.execute(
                        f'CREATE TABLE "v1_w2_decoy_{suffix}" '
                        '("k" INTEGER PRIMARY KEY, "rid" INTEGER, "txt" TEXT)'
                    )
                    conn.execute(
                        f'INSERT INTO "v1_w2_decoy_{suffix}" VALUES (15, 91002, "Shared Text")'
                    )
                conn.commit()

            built = cma.build_derived_master_db(
                src_sqlite, derived_db, anchor_specs=(*specs, str_spec, val_spec)
            )
            self.assertEqual(built.provenance["optional_table_issues"], {})
            with closing(sqlite3.connect(derived_db)) as conn:
                str_rows = conn.execute(
                    'SELECT "action_name", "talk_text" FROM "synthetic_srt_action" ORDER BY "action_name"'
                ).fetchall()
                val_rows = conn.execute(
                    'SELECT "id", "mission_detail", "reward_id_1" FROM "synthetic_srt_reward" ORDER BY "id"'
                ).fetchall()
            self.assertEqual(str_rows, [("ACT_1", "Talk 1"), ("ACT_2", "Talk 2")])
            self.assertEqual(val_rows, [(15, "Shared Text", 11001039)])

    def test_updater_contract_drift_local_rebuild_and_offline_contract_enforcement(self) -> None:
        from src.db_updater import DatabaseUpdateCancelledError

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            derived_target = root / "master_cdb_derived.db"
            cdb_cache = root / "cdb_cache" / "a"
            cdb_cache.mkdir(parents=True)
            local_cdb = cdb_cache / "masterdata_master_0003.cdb"
            payload = b"verified-local-cdb-payload"
            local_cdb.write_bytes(payload)
            md5_hex = hashlib.md5(payload).hexdigest()

            fake_cdb_entry = CdbFile(
                "a/masterdata_master_0003.cdb",
                "cafebabe" * 4,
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
            src_sqlite = root / "decoded.sqlite"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)
            real_build = cma.build_derived_master_db

            def fake_build_derived(_source_cdb, dest_db, **kwargs):
                return real_build(
                    src_sqlite,
                    dest_db,
                    truth_version=kwargs.get("truth_version", "10071800"),
                    force=kwargs.get("force", False),
                )

            drifted_specs = tuple(
                TableAnchorSpec(
                    logical_name=s.logical_name,
                    category=s.category,
                    min_cols=s.min_cols,
                    min_int_cols=s.min_int_cols,
                    min_text_cols=s.min_text_cols,
                    pk_arity=s.pk_arity,
                    key_column=s.key_column,
                    primary_anchor_key=s.primary_anchor_key,
                    primary_anchor_text=s.primary_anchor_text,
                    export_fields=s.export_fields,
                    column_anchors=s.column_anchors,
                    unit_id_column=s.unit_id_column,
                    min_anchor_hits=3 if s.logical_name == "unit_comments" else s.min_anchor_hits,
                    optional=s.optional,
                    pk_columns=s.pk_columns,
                    composite_column_anchors=s.composite_column_anchors,
                    value_column_anchors=s.value_column_anchors,
                )
                for s in specs
            )

            with (
                patch("src.version_finder.get_latest_version", return_value=10071800),
                patch("src.manifests.AssetManifest", return_value=fake_asset_manifest),
                patch("src.cdb_master_adapter.build_derived_master_db", side_effect=fake_build_derived),
                patch(
                    "src.downloader.RobustDownloader.download",
                    side_effect=AssertionError("CDN download must not run when verified local CDB exists"),
                ),
            ):
                # 1. Initial install under base specs.
                with patch.object(cma, "MASTER_ADAPTER_ANCHOR_SPECS", specs):
                    updater.ensure_latest()
                    remote = updater.check_for_update()
                    local_val = DatabaseUpdater.validate_database_file(derived_target)
                    self.assertFalse(updater._needs_update(remote, local_val))

                    # Tampering .meta.json adapter_schema_version or adapter_contract_sha256 forces update.
                    orig_meta = json.loads(updater.meta_path.read_text(encoding="utf-8"))
                    for field_name, bad_val in (
                        ("adapter_schema_version", 1),
                        ("adapter_contract_sha256", "0" * 64),
                    ):
                        bad_meta = dict(orig_meta)
                        bad_meta[field_name] = bad_val
                        updater.meta_path.write_text(json.dumps(bad_meta), encoding="utf-8")
                        self.assertTrue(
                            updater._needs_update(remote, local_val),
                            msg=f".meta.json {field_name}={bad_val!r} must trigger update",
                        )
                    updater.meta_path.write_text(json.dumps(orig_meta), encoding="utf-8")
                    self.assertFalse(updater._needs_update(remote, local_val))

                    # Tampering provenance adapter_schema_version also forces update.
                    prov_path = derived_target.with_name(cma.MASTER_CDB_PROVENANCE_FILENAME)
                    orig_prov = json.loads(prov_path.read_text(encoding="utf-8"))
                    bad_prov = dict(orig_prov)
                    bad_prov["adapter_schema_version"] = 1
                    prov_path.write_text(json.dumps(bad_prov), encoding="utf-8")
                    self.assertTrue(updater._needs_update(remote, local_val))
                    prov_path.write_text(json.dumps(orig_prov), encoding="utf-8")

                # 2. End-to-end ensure_latest() contract-drift rebuild on same TruthVersion with ZERO CDN download.
                with patch.object(cma, "MASTER_ADAPTER_ANCHOR_SPECS", drifted_specs):
                    rebuilt_path = updater.ensure_latest()
                    self.assertEqual(rebuilt_path, derived_target.resolve())
                    expected_drifted_hash = cma.compute_adapter_contract_sha256(drifted_specs)
                    prov_after = json.loads(
                        derived_target.with_name(cma.MASTER_CDB_PROVENANCE_FILENAME).read_text(encoding="utf-8")
                    )
                    meta_after = json.loads(updater.meta_path.read_text(encoding="utf-8"))
                    self.assertEqual(prov_after["adapter_contract_sha256"], expected_drifted_hash)
                    self.assertEqual(meta_after["adapter_contract_sha256"], expected_drifted_hash)
                    self.assertEqual(meta_after["adapter_schema_version"], cma.ADAPTER_SCHEMA_VERSION)

            # 3. Offline fallback behavior when CDN is unreachable.
            with (
                patch.object(
                    updater,
                    "inspect_remote",
                    side_effect=DatabaseUpdateError("Simulated offline CDN"),
                ),
                patch("src.cdb_master_adapter.build_derived_master_db", side_effect=fake_build_derived),
                patch(
                    "src.downloader.RobustDownloader.download",
                    side_effect=AssertionError("Offline path must never download"),
                ),
            ):
                # 3a. Contract-current local derived DB returns cleanly offline.
                with patch.object(cma, "MASTER_ADAPTER_ANCHOR_SPECS", drifted_specs):
                    self.assertEqual(updater.ensure_latest(), derived_target.resolve())

                # 3b. Contract-stale local derived DB + verified local raw CDB rebuilds locally offline.
                with patch.object(cma, "MASTER_ADAPTER_ANCHOR_SPECS", specs):
                    rebuilt_offline = updater.ensure_latest()
                    self.assertEqual(rebuilt_offline, derived_target.resolve())
                    expected_base_hash = cma.compute_adapter_contract_sha256(specs)
                    prov_off = json.loads(
                        derived_target.with_name(cma.MASTER_CDB_PROVENANCE_FILENAME).read_text(encoding="utf-8")
                    )
                    meta_off = json.loads(updater.meta_path.read_text(encoding="utf-8"))
                    self.assertEqual(prov_off["adapter_contract_sha256"], expected_base_hash)
                    self.assertEqual(meta_off["adapter_contract_sha256"], expected_base_hash)

                # 3c. Contract-stale offline + cancelled event preserves cancellation.
                cancel_ev = threading.Event()
                cancel_ev.set()
                with patch.object(cma, "MASTER_ADAPTER_ANCHOR_SPECS", drifted_specs):
                    with self.assertRaises(DatabaseUpdateCancelledError):
                        updater.ensure_latest(cancel_event=cancel_ev)

                # 3d. Contract-stale offline + missing/tampered local raw CDB fails closed.
                local_cdb.write_bytes(b"tampered-cdb-bytes")
                with patch.object(cma, "MASTER_ADAPTER_ANCHOR_SPECS", drifted_specs):
                    with self.assertRaises(DatabaseUpdateError):
                        updater.ensure_latest()

    def test_delta_rejects_stale_adapter_schema_and_contract_without_affecting_non_cdb(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_sqlite = root / "decoded_delta_contract.sqlite"
            derived_db = root / "master_cdb_derived.db"
            specs, _ = _build_synthetic_obfuscated_db(src_sqlite)
            result = cma.build_derived_master_db(
                src_sqlite,
                derived_db,
                truth_version="10071800",
                anchor_specs=specs,
            )
            non_cdb_master = root / "master.db"
            derived_bak = root / "master_cdb_derived.db.bak"
            shutil.copy2(derived_db, non_cdb_master)
            shutil.copy2(derived_db, derived_bak)

            with patch.object(cma, "MASTER_ADAPTER_ANCHOR_SPECS", specs):
                self.assertIn("unit_comments", build_master_record_snapshot(derived_db))

                # Stale/legacy adapter_schema_version must reject active derived DB, not non-CDB or .bak.
                orig_prov = json.loads(result.provenance_path.read_text(encoding="utf-8"))
                legacy_ver = dict(orig_prov, adapter_schema_version=1)
                result.provenance_path.write_text(json.dumps(legacy_ver), encoding="utf-8")
                self.assertEqual(build_master_record_snapshot(derived_db), {})
                self.assertIn("unit_comments", build_master_record_snapshot(non_cdb_master))
                self.assertIn("unit_comments", build_master_record_snapshot(derived_bak))

                # Mismatched adapter_contract_sha256 must reject active derived DB, not non-CDB or .bak.
                mismatched_hash = dict(orig_prov, adapter_contract_sha256="f" * 64)
                result.provenance_path.write_text(json.dumps(mismatched_hash), encoding="utf-8")
                self.assertEqual(build_master_record_snapshot(derived_db), {})
                self.assertIn("unit_comments", build_master_record_snapshot(non_cdb_master))
                self.assertIn("unit_comments", build_master_record_snapshot(derived_bak))


if __name__ == "__main__":
    unittest.main()
