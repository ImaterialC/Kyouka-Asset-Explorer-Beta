#!/usr/bin/env python3
"""Read-only structural + cryptographic anchor mapper and non-Story text exporter for 0003.cdb.

Locates and maps the 38 verified non-Story text tables (6 Phase C2 + 14 Phase C3
+ 18 M-04A Option A, plus ``unit_data`` for optional unit-name enrichment)
inside any obfuscated ``v1_<hash>`` SQLite database decoded from Coneshell V3
``0003.cdb``, without Robo Ninon and resilient to future ``v1_<hash>`` salt
rotations.

Security and product boundaries:
- Strictly read-only: decoded SQLite databases are opened exclusively via
  ``file:<uri>?mode=ro&immutable=1`` with ``PRAGMA query_only = ON``.
- Zero copyrighted game dialogue strings in source code: anchor fingerprints
  store only deterministic SHA-256 digests of ``f"{key_int}|{text_val}"``.
- Twin-pair deduplication: both ``v1_<hash>`` twin copies are detected and
  verified, and ``sorted(matched)[0]`` is selected deterministically so rows are
  never duplicated.
- Read-only datamining export only: never modifies input ``.cdb`` or
  ``.sqlite`` files, never runs CAT/re-inject, and never touches ``UnityPy``.
"""
from __future__ import annotations

import csv
import hashlib
import itertools
import json
import os
import sqlite3
import stat
import tempfile
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .cdb_full_extract import (
    COVERAGE_FILENAME,
    EXPORT_SCOPES,
    FULL_EXPORT_STEM,
    RESIDUAL_EXPORT_STEM,
    _sanitize_no_jp,
    export_stem_for_scope,
    normalize_export_scope,
    stage_cdb_jp_texts,
)
from .cdb_skill_anchors import (
    SKILL_ACTION_ANCHORS,
    SKILL_DATA_ANCHORS,
    UNIT_SKILL_DATA_ANCHORS,
)
from .coneshell_v3 import (
    SQLITE_MAGIC,
    CdbError,
    ReadLimits,
    _atomic_promote,
    _ensure_distinct_paths,
    _hash_expected,
    _hash_staged_file,
    _is_reparse_or_symlink,
    _reject_link_components,
    _sqlite_uri,
    _validate_output_target,
    _write_json_atomic,
    inspect_cdb_v3,
    validate_obfuscated_sqlite,
)
from .translation_export import spreadsheet_safe_cell

EXPORT_CATEGORIES: tuple[str, ...] = (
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
)
ALL_CDB_CATEGORIES: tuple[str, ...] = EXPORT_CATEGORIES
EXPORT_FORMATS: tuple[str, ...] = ("csv", "tsv", "json", "all")
PROVENANCE_FILENAME = "cdb_text_export_provenance.json"

CDB_EXPORT_TABLE_FIELDS: tuple[str, ...] = (
    "entry_id",
    "category",
    "source_table",
    "obfuscated_table",
    "record_key",
    "unit_id",
    "unit_name",
    "field",
    "source_text",
    "translation",
)

CATEGORY_LOGICAL_TABLES: dict[str, tuple[str, ...]] = {
    "homescreen": ("unit_comments",),
    "guildhouse": ("room_unit_comments",),
    "skill": ("skill_data", "skill_action"),
    "monster": ("unit_enemy_data", "enemy_comment_override"),
    "item": ("item_data",),
    "equipment": ("equipment_data", "unique_equipment_data"),
    "ex_equipment": ("ex_equipment_data", "ex_equipment_category"),
    "furniture": ("room_item", "room_item_detail"),
    "caravan": (
        "caravan_dish",
        "caravan_buddy",
        "caravan_buff_disp",
        "caravan_treasure",
        "caravan_navi_comment",
        "caravan_event_effect",
        "caravan_rival_bonus",
    ),
    "profile_ui": (
        "unit_profile",
        "emblem_data",
        "tips",
        "quest_data",
        "quest_area_data",
        "daily_mission_data",
    ),
    "talent_knight": (
        "talent",
        "talent_quest_data",
        "talent_quest_battle_effect",
        "talent_quest_enemy_parameter",
        "knight_mission_data",
        "unit_role_type",
        "unit_role_mastery_slot_data",
    ),
    "abyss_deep": (
        "abyss_schedule",
        "abyss_quest_data",
        "abyss_battle_effect",
        "abyss_enemy_parameter",
        "tdf_battle_effect",
    ),
}


@dataclass(frozen=True)
class AnchorDigestPair:
    """One deterministic key -> SHA-256(f"{key}|{text}") anchor fingerprint."""

    key_value: int
    sha256: str


@dataclass(frozen=True)
class CompositeAnchorDigestPair:
    """One deterministic composite-key -> SHA-256(f"{k1}|{k2}|...|{text}") anchor fingerprint."""

    key_values: tuple[int, ...]
    sha256: str


@dataclass(frozen=True)
class TableAnchorSpec:
    """Structural constraints and cryptographic anchor fingerprints for one logical table."""

    logical_name: str
    category: str
    min_cols: int
    min_int_cols: int
    min_text_cols: int
    pk_arity: int
    key_column: str
    primary_anchor_key: str
    primary_anchor_text: str
    export_fields: tuple[str, ...]
    column_anchors: Mapping[tuple[str, str], tuple[AnchorDigestPair, ...]]
    unit_id_column: str | None = None
    min_anchor_hits: int = 2
    optional: bool = False
    pk_columns: tuple[str, ...] = ()
    composite_column_anchors: Mapping[
        tuple[tuple[str, ...], str], tuple[CompositeAnchorDigestPair, ...]
    ] = field(default_factory=dict)
    value_column_anchors: Mapping[tuple[str, str], tuple[AnchorDigestPair, ...]] = field(
        default_factory=dict
    )
    optional_value_columns: tuple[str, ...] = ()
    require_twins: bool = False
    expected_unmapped_zero_columns: int | None = None


def _normalize_anchor_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else format(value, ".12g")
    return str(value)


def anchor_digest_value(key_value: int, value: Any) -> str:
    """Compute a canonical SHA-256 anchor digest for any scalar (int/float/text) value."""
    payload = f"{int(key_value)}|{_normalize_anchor_scalar(value)}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def anchor_digest(key_value: int, text_value: str) -> str:
    """Compute the canonical SHA-256 anchor digest for a (key, text) pair."""
    payload = f"{int(key_value)}|{text_value}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def anchor_digest_composite(key_values: Sequence[int], text_value: str) -> str:
    """Compute the canonical SHA-256 anchor digest for a composite (k1, k2, ..., text) tuple."""
    joined_keys = "|".join(str(int(k)) for k in key_values)
    payload = f"{joined_keys}|{text_value}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


# All digests below are deterministic SHA-256 hashes of immutable early-game
# (integer_key, text_value) pairs. No raw game dialogue text is stored here.
_PHASE_C2_C3_ANCHOR_SPECS: tuple[TableAnchorSpec, ...] = (
    TableAnchorSpec(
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
            ("id", "description"): (
                AnchorDigestPair(1001001, "fc0f91fd753a32e8eb56b326de1c2ec3945993bfbf41f0e14365c792b1a63e6f"),
                AnchorDigestPair(1002001, "0e286462df5ffdbea354a11b34637e718012e2552c3d1599932b5e71c20c0873"),
                AnchorDigestPair(1003001, "221fc8229ae09938eb5025571e106ae3743c33fd7561fe80f557dc685f64d077"),
            ),
            ("unit_id", "description"): (
                AnchorDigestPair(100101, "5429c597abe09676e66317297bf36991e70fe6d1aa065c953213cfe8ff212884"),
                AnchorDigestPair(100201, "f7f34e0ebeac8020581c203fd5b3c5da117e5d712d56956a9148f6931c9d1793"),
                AnchorDigestPair(100301, "5c8b4468c4b4899bc61d1691a8c322b762ae6f701bd578b87cb77871cd6cbdb0"),
            ),
        },
    ),
    TableAnchorSpec(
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
                AnchorDigestPair(100201, "0112e5c2c40ed56597bc15a0a53d6af764240b258de7d5b113f4d0c27411b26a"),
                AnchorDigestPair(100301, "9f69be32e264374d08172b855952d05de2d0a660c1c8133987f71c61ff602849"),
                AnchorDigestPair(100401, "f11bf385208f3c43803d0e56656454857b4cb1d0d2c58a6e0a1d04ad3c714ab7"),
            ),
            ("id", "description"): (
                AnchorDigestPair(51, "db3e7a3cbd5515b8ce2d0cb1877c17f5a34e3098f5c3b3ad5feae6d869daa4a3"),
                AnchorDigestPair(101, "247250dc70fb4e1a2fd92d1ba29c974f96b9f316af755548b25e8a4125dfabbf"),
                AnchorDigestPair(151, "00383b905d6b416595f3d67d2d21896ff2f37ad20850c01ad7f0d507f3875086"),
            ),
        },
    ),
    TableAnchorSpec(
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
            ("skill_id", "name"): (
                AnchorDigestPair(1001001, "14eabea23d6da98147684d9dfa48679e4cc58c6e3a2e971a09f192342696a38c"),
                AnchorDigestPair(1001002, "36161b420ecb4bdf57b9b2763f1ba9d285a681ef53eb996e7113d2b7846dcd7b"),
                AnchorDigestPair(1001003, "2b61119dc235a08b9c1fd492e0be87e3c8081bc72a6279c3abef5c94d4e70c8c"),
            ),
            ("skill_id", "description"): (
                AnchorDigestPair(1001001, "6f5ce51fd25dcbd79124861af0a2560c95de8126b1bd9797ea20d2feebb5f1f7"),
                AnchorDigestPair(1001002, "44e3ba2b0d9293d1fd29b49564e07909a27e7b4622f2cd1defa97f7b7a0c30cf"),
                AnchorDigestPair(1001003, "a9f75d6adb3694077a8c2c4354c2d0f133c97e558aea52409ee36ed4e9dd1289"),
            ),
        },
    ),
    TableAnchorSpec(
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
            ("action_id", "level_up_disp"): (
                AnchorDigestPair(100100101, "5083501c26b3fffc62ab4406f569a953d4d0bce3e578ba6a180993c19707eb54"),
                AnchorDigestPair(100100103, "79452d36b741ee685120d034bd7b20d1ab8881cecd6ee9e3bd2706c3f6bed2c2"),
                AnchorDigestPair(100100201, "e976bf2f3126c3fd20e5449009ff0e1388f8fd4f0add0c8b5875e67f5a98c951"),
            ),
            ("action_id", "description"): (
                AnchorDigestPair(100100101, "f0f2d8773673d9953329439278f4c9db1eb2774b79c72dee6de1c9d5b7a3f25e"),
                AnchorDigestPair(100100103, "3c7ed14ba736208e8b208fe5c97ca53faf1c15b400df0afbc6a2a1e1ae0b8c17"),
                AnchorDigestPair(100100201, "fadba6926b65269647018d7a7e952d204cbad116d5effeb27732c754028c3f82"),
            ),
        },
    ),
    TableAnchorSpec(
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
            ("unit_id", "unit_name"): (
                AnchorDigestPair(200100, "33a00b7c20e80f76341b6e5a2610b16218771eef8a9230aabcd80a441a8c319f"),
                AnchorDigestPair(200101, "b9d9700d5bbf98cc75b990571288799ec577e253f8fa45f3cdca1b935526cd0a"),
                AnchorDigestPair(200200, "97a3adf78ecc55d9d00cef5d65d3ede83d0ad37d400053f221088c3295173c0d"),
            ),
            ("unit_id", "comment"): (
                AnchorDigestPair(200100, "dde7354c53a11c3ae4cc24551093343d17a5b7fbf6acc61f4505e4e536c254a8"),
                AnchorDigestPair(200101, "7ded3efbe5873a3a36ecf7d9a9acf316cbb67431fc3bcdadd53986d412d0e968"),
                AnchorDigestPair(200200, "b54684795dece930f85ca5298aa5e409d1ef2bb01f991913c658869b41966b64"),
            ),
        },
    ),
    TableAnchorSpec(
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
            ("enemy_id", "comment"): (
                AnchorDigestPair(105790401, "a0baf046bf10e7afc90a608374b8fee4d1fd8522d8b494e0792f3034f37a5e83"),
                AnchorDigestPair(105790601, "5dfa8b18b06f02eb3ff3e775694dcdb3893e533b1d755fcccf6512eaf4acc7f6"),
                AnchorDigestPair(105800101, "2245cf1bf56e827f5f321d4b093d93adc3249ed3cd3196936d035e65243fc09f"),
            ),
        },
    ),
    TableAnchorSpec(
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
            ("unit_id", "unit_name"): (
                AnchorDigestPair(100101, "98a54acbb41f658fd0a58805d014020a53a9eac1ab0e1b535f1e897edceae969"),
                AnchorDigestPair(100201, "40114e51ac0127ed0645feca52ffe8e9dfc16ab5e7d9bc3181b9f3b29f8a9c89"),
                AnchorDigestPair(100301, "24d36f0b42f06e7762597974ebaa1b41f222abf890cd834b2025fad5900901da"),
            ),
        },
    ),
    # ------------------------------------------------------------------
    # Phase C3: 14 Probe-1-verified text tables across 6 categories
    # ------------------------------------------------------------------
    TableAnchorSpec(
        logical_name="item_data",
        category="item",
        min_cols=12,
        min_int_cols=8,
        min_text_cols=4,
        pk_arity=1,
        key_column="item_id",
        primary_anchor_key="item_id",
        primary_anchor_text="item_name",
        unit_id_column=None,
        export_fields=("item_name", "description"),
        column_anchors={
            ("item_id", "item_name"): (
                AnchorDigestPair(20000, "e7641b212569c6e2378738456ea61519cd8347654f376bca407d693b193f2839"),
                AnchorDigestPair(20001, "4e75018a92f239890201fd5f19cb93d26087f6f60b40b9ef941cd267fa353c71"),
                AnchorDigestPair(20002, "d4be9ddfd5a09b04929306b45501ee8b4d2e7f10c8477d2af792b6fd56c93205"),
            ),
            ("item_id", "description"): (
                AnchorDigestPair(20000, "64d30a467f1df7fe9254de0630f13de41793ff9cee4fd654c85d400eca061c1d"),
                AnchorDigestPair(20001, "d1e9f62c710098ea488b895e126be2d82a277c95e088bcc3c1ffd4cc54328195"),
                AnchorDigestPair(20002, "6f520cfe68becc9160edec62a29d4c391d435a5d3fbc0aa6ceb4e3d6e0c506e6"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="equipment_data",
        category="equipment",
        min_cols=31,
        min_int_cols=12,
        min_text_cols=2,
        pk_arity=1,
        key_column="equipment_id",
        primary_anchor_key="equipment_id",
        primary_anchor_text="equipment_name",
        unit_id_column=None,
        export_fields=("equipment_name", "description"),
        column_anchors={
            ("equipment_id", "equipment_name"): (
                AnchorDigestPair(101011, "d71ac02ddd93a52136eb8e0795f59050618b246a6d53321cdd0daa2c8b776de0"),
                AnchorDigestPair(101071, "4f3345e311b203d3f28e689fdbb9c914a7254e5db78b104d817b1920713c14ac"),
                AnchorDigestPair(101101, "66545d41b1d5f2ec361134b144438e782929ab60c6960e24c793617da3b8fbf8"),
            ),
            ("equipment_id", "description"): (
                AnchorDigestPair(101011, "07bad8a504d11c5630f928577ce1c324ce290bfc0c6ac1228baf4da24915202a"),
                AnchorDigestPair(101071, "0e9f8911c81d1c06d10023fd9b76793507763ef7fc79e28f3af3c12dd8c4a433"),
                AnchorDigestPair(101101, "d8cc38f620c6e0f424254164298c549473defbaa5b06f4f251c5727e570dac0a"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="unique_equipment_data",
        category="equipment",
        min_cols=27,
        min_int_cols=7,
        min_text_cols=3,
        pk_arity=1,
        key_column="equipment_id",
        primary_anchor_key="equipment_id",
        primary_anchor_text="equipment_name",
        unit_id_column=None,
        export_fields=("equipment_name", "description"),
        column_anchors={
            ("equipment_id", "equipment_name"): (
                AnchorDigestPair(130011, "b2f486215fe661f2f17cf42ff2cebba7630d6151746351d2f5001f587b106adc"),
                AnchorDigestPair(130021, "4f6cd24a8e7d6d524cde1cd0616d2dd05da6d591103baa81b6aac801b29fca0f"),
                AnchorDigestPair(130031, "bbc3fd03bfea4d5f66afac620d110718a490a99299d0388167e9867892513c28"),
            ),
            ("equipment_id", "description"): (
                AnchorDigestPair(130011, "e0fb5d7630776fb1bc0f228abbdef2ea5cda0b7e02e5e3c7e85a5eae3537559d"),
                AnchorDigestPair(130021, "2edec99ec54486a69779d5215932a2b313913c4c2a642b88d04a8beb0bcb1710"),
                AnchorDigestPair(130031, "24468001d2bbb63ed0a2c1bf11584dd4341fc6f6ae53d96581b5b79fd0c1ce51"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="ex_equipment_data",
        category="ex_equipment",
        min_cols=48,
        min_int_cols=46,
        min_text_cols=2,
        pk_arity=1,
        key_column="ex_equipment_id",
        primary_anchor_key="ex_equipment_id",
        primary_anchor_text="name",
        unit_id_column=None,
        optional=True,
        export_fields=("name", "description"),
        column_anchors={
            ("ex_equipment_id", "name"): (
                AnchorDigestPair(4101101, "7398c07a655b82f9e4674ac2c55a11f9b9cfee293d9b4ded3efc2be0d4a2223b"),
                AnchorDigestPair(4101201, "bb2eb947f1ceff9c105adaeb5eb64a5ca37253ceabcb0f7c535668dae22afb8c"),
                AnchorDigestPair(4101202, "01e1f710ac81a5eab4c1991476f3861a896483bcc19861b23728c7e8360dffe7"),
            ),
            ("ex_equipment_id", "description"): (
                AnchorDigestPair(4101101, "2f498ad5960a1d690ed86f19579e33f2b615c4ad8b1fda33e4f976a473e9cf25"),
                AnchorDigestPair(4101201, "5605124ee6f32d6cc5241e1955f4926c7010ed60bb1a8e8ce2e310ba5a5ce87a"),
                AnchorDigestPair(4101202, "771d13205855d1722404e72fe7dae3174f6e5be49668afc7ae678c374ad5a3f8"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="ex_equipment_category",
        category="ex_equipment",
        min_cols=5,
        min_int_cols=2,
        min_text_cols=3,
        pk_arity=1,
        key_column="category",
        primary_anchor_key="category",
        primary_anchor_text="category_name",
        unit_id_column=None,
        optional=True,
        export_fields=("category_name", "category_base", "outline"),
        column_anchors={
            ("category", "category_name"): (
                AnchorDigestPair(101, "2af8d76c33965be483caf5552ab67d125d5b8e083d04bac5d0e635fcc33682b7"),
                AnchorDigestPair(102, "fd7a8bc72632e590e88302a6bf08878acd1a129a963dddfd5bab926bacf2d631"),
                AnchorDigestPair(103, "16898e9a1d066d0b3d5fe1e03ef3b62dd22aad87e596e8b97c168bfb4cb0e965"),
            ),
            ("category", "category_base"): (
                AnchorDigestPair(101, "17f66de7625cd3ef95edfc64777f5c438b9232a6d438dffcb52124479b7fed59"),
                AnchorDigestPair(102, "a215a6dbbb3b036021646756786fc87fbdea7c734a56fc57ceda8dcf2ea1e479"),
                AnchorDigestPair(103, "3e4b28e22b6b476b399836b059d158daef3d0fef0cb16abdd38e79a5ce5f2ed1"),
            ),
            ("category", "outline"): (
                AnchorDigestPair(101, "8911d3abf20c9ae70e5dacef00783aeb3947c4ccb71446b411c83dc4e11588ab"),
                AnchorDigestPair(102, "837b25ece836986c70fa2527f49d9a3e51849c83d39030d7d89f3e6cc37f1afe"),
                AnchorDigestPair(103, "8dd009b7d8fda2277e57343ddc20dbc2022a33d50b32590a76bd6cf830718b81"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="room_item",
        category="furniture",
        min_cols=19,
        min_int_cols=15,
        min_text_cols=4,
        pk_arity=1,
        key_column="id",
        primary_anchor_key="id",
        primary_anchor_text="name",
        unit_id_column=None,
        export_fields=("name",),
        column_anchors={
            ("id", "name"): (
                AnchorDigestPair(1, "59a43ae6f1c154dbd4c614a91ccf194df8e6d68985f2c9bfbc0cb16da75929c5"),
                AnchorDigestPair(3, "aad092f8c99932140b5d621e798eaf2f74b8d811cd15f1674ee3482706fc904d"),
                AnchorDigestPair(4, "235d56c9779b9cbea52bb4b9d3446b70ced4eeb17b1d11b108835640d6f0f66b"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="room_item_detail",
        category="furniture",
        min_cols=13,
        min_int_cols=12,
        min_text_cols=1,
        pk_arity=2,
        key_column="room_item_id",
        primary_anchor_key="room_item_id",
        primary_anchor_text="item_detail",
        unit_id_column=None,
        pk_columns=("room_item_id", "level"),
        export_fields=("item_detail",),
        column_anchors={},
        composite_column_anchors={
            (("room_item_id", "level"), "item_detail"): (
                CompositeAnchorDigestPair((1, 2), "0fd55c505ff0e6660f5b53010154510c01b6cb06a3663789b22470422bd8b565"),
                CompositeAnchorDigestPair((3, 1), "5014a7e2cd288f879220f664bfd8e627c6388da63f1097e7f0117a2a3cf13d10"),
                CompositeAnchorDigestPair((101, 1), "5ae2ef2bea0ce4d54ebdc1e9437c75d15187d77bc7c5ffe94dce3cea30808a0e"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="caravan_dish",
        category="caravan",
        min_cols=17,
        min_int_cols=12,
        min_text_cols=5,
        pk_arity=1,
        key_column="dish_id",
        primary_anchor_key="dish_id",
        primary_anchor_text="name",
        unit_id_column=None,
        optional=True,
        export_fields=(
            "name",
            "new_line_name",
            "description",
            "effect_description",
            "sub_effect_description",
        ),
        column_anchors={
            ("dish_id", "name"): (
                AnchorDigestPair(52001, "9b98fd35517b83a52c187d138beffd48f336520fab1de1f56128d31e2d99509c"),
                AnchorDigestPair(52002, "88024bdefb0eec27e5bd1a878cf34c3a596ed6a016ec244884cb1a5f9abb9e83"),
                AnchorDigestPair(52003, "fc9c653d8974405279d4838442c3663c42c6b2d2c2536d5231a009c1fb8d92fe"),
            ),
            ("dish_id", "new_line_name"): (
                AnchorDigestPair(52001, "ae4e301b2e7c9c9e3560d8de2d35bdeefff8df7b73be876eaeda44ac11f2f908"),
                AnchorDigestPair(52002, "41e192870d465ca8e31dbcf7c05c8abb73a002323cf6c45bd742f436d881136e"),
                AnchorDigestPair(52003, "a0da9c34dce24714902dab8c597c3bfd4a952c04d8d8a99b169e37d7b29fa264"),
            ),
            ("dish_id", "description"): (
                AnchorDigestPair(52001, "b9485fe104fc4221d29114a5ed950256df051a6833e17457b25adbc09f2c9d91"),
                AnchorDigestPair(52002, "dd7a1acf04eb5caf00f4c4dfe8182a9ea9bf61bb85bc380b9dbbc3f832a6e030"),
                AnchorDigestPair(52003, "7e2b25a9196147df90e6d9f1832707bd73df18b735cff4573649f08835925f3c"),
            ),
            ("dish_id", "effect_description"): (
                AnchorDigestPair(52001, "a94152e710f021247d4fb438605faaadf9d1bfc0aaa4a369879d628c6c72574b"),
                AnchorDigestPair(52002, "1ca91a91099da4f610e582c85ac562e7b3489155ff3df317378fe7f754c343ad"),
                AnchorDigestPair(52003, "98fcbc5d1387e86e9880e5ab22bcb59dcc9fbbc65361e0d45a422122108918a4"),
            ),
            ("dish_id", "sub_effect_description"): (
                AnchorDigestPair(52001, "81b65726b492ca5de87613c34b13c60edd0181ef67d44457f501fe7a9cbfd244"),
                AnchorDigestPair(52002, "7fa30b07ac3ebfc16b0d014ff4a71d57e005ad305715df8cbe170032fd3ce690"),
                AnchorDigestPair(52003, "1d57be51f3f7ce1aef80c72e51da9484f26e9d786184efa29e5d7f2a51ca0641"),
            ),
        },
    ),
    TableAnchorSpec(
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
            "unit_name",
            "catch_copy",
            "self_text",
            "guild",
            "favorite",
            "voice",
            "race",
            "age",
            "height",
            "weight",
            "blood_type",
            "birth_month",
            "birth_day",
        ),
        column_anchors={
            ("unit_id", "unit_name"): (
                AnchorDigestPair(100101, "98a54acbb41f658fd0a58805d014020a53a9eac1ab0e1b535f1e897edceae969"),
                AnchorDigestPair(100201, "40114e51ac0127ed0645feca52ffe8e9dfc16ab5e7d9bc3181b9f3b29f8a9c89"),
                AnchorDigestPair(100301, "24d36f0b42f06e7762597974ebaa1b41f222abf890cd834b2025fad5900901da"),
            ),
            ("unit_id", "catch_copy"): (
                AnchorDigestPair(100101, "ba8eae3c8451eeedda3b925470346feedc5827a665b3c2e490a0d05dbc485d41"),
                AnchorDigestPair(100201, "bbc22ddd638b69bb75e0fc7c82b2c772eab20c618fd2c54e3750ecbc341dce30"),
                AnchorDigestPair(100301, "402d59c6bf36290ac5d6f4259110572dcf2e678e43eb53efea87661463fa8803"),
            ),
            ("unit_id", "self_text"): (
                AnchorDigestPair(100101, "3c4a08fb59b40578f286648a02142f68e8ff787d305e0511c3db564103e5802c"),
                AnchorDigestPair(100201, "6bd29c53de1e2cedda6c87eeec65fb94bee15f6a06b42343ecd05876d480c826"),
                AnchorDigestPair(100301, "27a5317679d36b875866ac91501ffc4d62ca63a4f82b83e7343b4f7e1a92b81e"),
            ),
            ("unit_id", "guild"): (
                AnchorDigestPair(100101, "152d95921d7bfe1acf9e5e1c363e29371edbce992ca291fef9cf9ca111888467"),
                AnchorDigestPair(100201, "a09ea5a69d10d63257b1f63515de7478adddaf2264fd6578b6775e12bbe5172d"),
                AnchorDigestPair(100301, "efb24788643197b9f2949125e9d382dfb0c69462928978a491bc112341f17c74"),
            ),
            ("unit_id", "favorite"): (
                AnchorDigestPair(100101, "52895e22de2234b1a83a9dbf46f7782710d57dd70da18413a3564360b5ad7426"),
                AnchorDigestPair(100201, "7b851a7aee57a46b749db592612a9cdf431d8c46f641dee54fd36a0ed9a0a920"),
                AnchorDigestPair(100301, "e574af9c1e6f179fe525ae3f6d9d022ccdf20d28d33e467dd8e85f1439fe3ebf"),
            ),
            ("unit_id", "voice"): (
                AnchorDigestPair(100101, "f2e24de548480db8c0da09d1a52aafae4ccfe42b5fd23d4f919e5ab439d11e87"),
                AnchorDigestPair(100201, "f76a516f5fae2704cad6e3ca26bdc5baea5d41f4752741696a29bed010dade2b"),
                AnchorDigestPair(100301, "859668c8255f399f153ed88c37f11ce2599dbd41dd67b0448e483cc0b0ad30e4"),
            ),
            ("unit_id", "race"): (
                AnchorDigestPair(100101, "295197be5494f90f0deee89702a1be276fbb7567785abc771e162ad5d8f815a2"),
                AnchorDigestPair(100201, "5966d8b447bbc2f1bf53686415358658d85278da1ad70b4c9d45e46763e13c79"),
                AnchorDigestPair(100301, "33211c31c89cab73423b62d962f1cdd2561b5fab71f1726a76a901be4d1d6751"),
            ),
            ("unit_id", "age"): (
                AnchorDigestPair(100101, "c24963a006d8f1fb77511fae3d4d64db9d369d21017921cf439e4abef25db7c0"),
                AnchorDigestPair(100201, "fa9c191b883df68cbcaf2f0bfeafac030d97865b382748fffef6fb4e92e8fc85"),
                AnchorDigestPair(100301, "97066069d33dee6deb312065998647b26bbf4cc8a9ff01c7d9edc91167b6f563"),
            ),
            ("unit_id", "height"): (
                AnchorDigestPair(100101, "1f9685c900867971d958259e1d7bd9c43bc47e0875e1e29a5821ec877d3214d1"),
                AnchorDigestPair(100201, "f323a17a0e54c6f483243142b27056e595945f432cf869b3a793bd396391f238"),
                AnchorDigestPair(100301, "a0758f0e654d6006c840f5dd7414a9bdd098c6cfb0c2204edad1476085456c6b"),
            ),
            ("unit_id", "weight"): (
                AnchorDigestPair(100101, "348408725d4aa4512ddc0ad4846ac74eb3af695b69c25e9188af5261127bb1c0"),
                AnchorDigestPair(100201, "3dbe9af44a1f837440af2dd578c2512ff0b8480315481a8be4a9dfdc5d965126"),
                AnchorDigestPair(100301, "a80cf7e2de736eea5d535cccfd0c50b7fe9c2b82c0991a7fd8638d2fed78fd2d"),
            ),
            ("unit_id", "blood_type"): (
                AnchorDigestPair(100101, "0eb66ab777d9d0e004d5c3bd6f534007a75834bc5349704ede237a86b712612e"),
                AnchorDigestPair(100201, "99e7657575ef5b387f351b28233bb7bb348ceb4974bade1d84b11daacfa21cfe"),
                AnchorDigestPair(100301, "7cae88a6f85e74b6a2aaacb17e544fc10621622449a2ffd7c80c24d47758c18a"),
            ),
            ("unit_id", "birth_month"): (
                AnchorDigestPair(100101, "b27f70bed66c814a5bf2a3d9d673be7f0b3f87f16bfc8a294370e381c03dd20f"),
                AnchorDigestPair(100201, "3e01734254154449fa688ae1e28fc1c3009eda4c5d54909d3e148554a1201eef"),
                AnchorDigestPair(100301, "2d7d5b5bba8e6a4c742e71f1d49a610274d34eaf080fbf31f54b141ee4c91706"),
            ),
            ("unit_id", "birth_day"): (
                AnchorDigestPair(100101, "79f3d853da3badb9d3e422322fbb768f731a5b24c23c8919c0ea199dbb794b10"),
                AnchorDigestPair(100201, "10a5666fe15706df065b70970c174ade2f5bdb68c3379d5d4e60c15332b0d740"),
                AnchorDigestPair(100301, "4b891142a6680025441a451e29166b31e8573171bc92c93365c4e06f5b210adf"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="emblem_data",
        category="profile_ui",
        min_cols=8,
        min_int_cols=5,
        min_text_cols=3,
        pk_arity=1,
        key_column="emblem_id",
        primary_anchor_key="emblem_id",
        primary_anchor_text="emblem_name",
        unit_id_column=None,
        export_fields=("emblem_name",),
        column_anchors={
            ("emblem_id", "emblem_name"): (
                AnchorDigestPair(10000001, "b35418ad21ff213b724f9e232b701eca7c59527b2da4422d8f122ac726bc41cf"),
                AnchorDigestPair(10101001, "9ab32b059fa8900a3a14c8f6a8ceddb5ff45ccf8370dc437258363303bbfd045"),
                AnchorDigestPair(10101002, "d98a557f184c64edeec847138e7d74766b9b2f52b1d857307fbe87fa6024dcc5"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="tips",
        category="profile_ui",
        min_cols=4,
        min_int_cols=3,
        min_text_cols=1,
        pk_arity=1,
        key_column="id",
        primary_anchor_key="id",
        primary_anchor_text="title",
        unit_id_column=None,
        export_fields=("title",),
        column_anchors={
            ("id", "title"): (
                AnchorDigestPair(4100101, "a4c8e25d89e0b4823198b8cca4a726e4e200d4372c1a740a2c1d4478a07e7330"),
                AnchorDigestPair(4100201, "321fa5a540659d210371ab9a1f6012ed172712a51fee56138c4cef611b5b86d1"),
                AnchorDigestPair(4100301, "02e280a37c20411ad8e49750eb42d91c87940af94a9c5d2abbe8685d88141383"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="quest_data",
        category="profile_ui",
        min_cols=53,
        min_int_cols=41,
        min_text_cols=9,
        pk_arity=1,
        key_column="quest_id",
        primary_anchor_key="quest_id",
        primary_anchor_text="quest_name",
        unit_id_column=None,
        export_fields=("quest_name",),
        column_anchors={
            ("quest_id", "quest_name"): (
                AnchorDigestPair(11001001, "ba92b79c320d2f58007a21272ccaafcc3f2eba1cfd28078dc2c6552cfe8cfabe"),
                AnchorDigestPair(11001002, "f21575bb57849ebc19a47fe41f81a91bd6e03b14017b7abeb6516d5673d3eb0f"),
                AnchorDigestPair(11001003, "ed9442ac94007d416493583d5da9ccb6a4d0e1ecdb0b7479afea2aa8587dd217"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="quest_area_data",
        category="profile_ui",
        min_cols=8,
        min_int_cols=2,
        min_text_cols=6,
        pk_arity=1,
        key_column="area_id",
        primary_anchor_key="area_id",
        primary_anchor_text="area_name",
        unit_id_column=None,
        export_fields=("area_name", "area_display_name"),
        column_anchors={
            ("area_id", "area_name"): (
                AnchorDigestPair(11018, "b3b71031fa7b7781a0cfb00d0bfcfd749dd4d043b69f794ba012eb84669e5152"),
                AnchorDigestPair(11019, "a8ed7859d7ecffb5ce37c62f2e5f6a5ffa4e0d1e0a450ffafbf1699e3920e9d8"),
                AnchorDigestPair(11020, "027cad0c811355128f04d3ed9800fe8d218d550758a2be1596c0bc5b57593fa5"),
            ),
            ("area_id", "area_display_name"): (
                AnchorDigestPair(11018, "5f260e8881c2f16ccbdc56216751fb1536263aebf8faee93fc4ca3380f24d812"),
                AnchorDigestPair(11019, "8a5afb20c863c35a2277c66ce352c6f3e01aefa8d9d7f97614016b9ff37e9227"),
                AnchorDigestPair(11020, "1e32a07a081346f739e85a29e16fe0659a2912a06d565673b652bd14ac57561e"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="daily_mission_data",
        category="profile_ui",
        min_cols=17,
        min_int_cols=14,
        min_text_cols=3,
        pk_arity=1,
        key_column="daily_mission_id",
        primary_anchor_key="daily_mission_id",
        primary_anchor_text="description",
        unit_id_column=None,
        export_fields=("description",),
        column_anchors={
            ("daily_mission_id", "description"): (
                AnchorDigestPair(11001001, "e90c7c8bb5445482b50218950938a71099e3d06310efa6c1609bc14b20de6585"),
                AnchorDigestPair(11001002, "aa5bda9d89b6d615d99c5cf89e58317e0803b16d12c67b25d5a380537ae72d1a"),
                AnchorDigestPair(11001003, "1587a7177fa8cd7d84b269c038e60126bfe3c31bc8462ee62da02251ed28c9e6"),
            ),
        },
    ),
)

OPTION_A_ANCHOR_SPECS: tuple[TableAnchorSpec, ...] = (
    TableAnchorSpec(
        logical_name="talent",
        category="talent_knight",
        min_cols=3,
        min_int_cols=1,
        min_text_cols=2,
        pk_arity=1,
        key_column="talent_id",
        primary_anchor_key="talent_id",
        primary_anchor_text="talent_name",
        unit_id_column=None,
        optional=True,
        export_fields=("talent_name",),
        column_anchors={
            ("talent_id", "talent_name"): (
                AnchorDigestPair(1, "da707ccb1e51cd70a3339e275312c4ac4f669dcda7004849ed1c9eef2736942a"),
                AnchorDigestPair(2, "caff172e62b9f323dadce668b919f835b1898341787cd6afe69a610a1aec7ebc"),
                AnchorDigestPair(3, "687e6533e74478a71ed6193668f6a41e8425bbd3f9ab76c5a7fa8a673e0934ce"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="talent_quest_data",
        category="talent_knight",
        min_cols=26,
        min_int_cols=23,
        min_text_cols=3,
        pk_arity=1,
        key_column="quest_id",
        primary_anchor_key="quest_id",
        primary_anchor_text="quest_name",
        unit_id_column=None,
        optional=True,
        export_fields=("quest_name",),
        column_anchors={
            ("quest_id", "quest_name"): (
                AnchorDigestPair(81001001, "3764d1867073db4f9f40727dae775b548e73d5c73e0ab76ee1a5727a733ea1ca"),
                AnchorDigestPair(81001002, "2f1aa07b9510b81460aa0f08d712f6641e3d386f849e90a4d07de74c80f5f207"),
                AnchorDigestPair(81001003, "ccf3314bf4848cf88d0c22a341f0a0a26a88bc18a729d8c9c18c071e90dc8c55"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="talent_quest_battle_effect",
        category="talent_knight",
        min_cols=5,
        min_int_cols=2,
        min_text_cols=3,
        pk_arity=1,
        key_column="id",
        primary_anchor_key="id",
        primary_anchor_text="effect_name",
        unit_id_column=None,
        optional=True,
        export_fields=("effect_name", "description"),
        column_anchors={
            ("id", "description"): (
                AnchorDigestPair(100100101, "78b774944dbf0b7f1731f571abbd38e0b70d49cdf1eb139726f03cb072031dc4"),
                AnchorDigestPair(100100102, "8f48debc61b0f4eba659e3e978345a27658cdad0b2994941edc329d1debb3a01"),
                AnchorDigestPair(100100103, "d0aacd2e902ba1023ab0b689c17b33806fdcf69841d95e824b860d5c922373ae"),
            ),
            ("id", "effect_name"): (
                AnchorDigestPair(100100101, "8b9366be80f169f129baa06afa5d18af336642e8eb2afb657b173daf6b89fb09"),
                AnchorDigestPair(100100102, "ab3c34662d3645b9caee4140504b00d63e73418aa9bec26836a678e81443408c"),
                AnchorDigestPair(100100103, "7383a01de02f36a31a654750c0a2c5991861c5313be43ab2c3ff92665aaea686"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="talent_quest_enemy_parameter",
        category="talent_knight",
        min_cols=44,
        min_int_cols=43,
        min_text_cols=1,
        pk_arity=1,
        key_column="enemy_id",
        primary_anchor_key="enemy_id",
        primary_anchor_text="name",
        unit_id_column=None,
        optional=True,
        export_fields=("name",),
        column_anchors={
            ("enemy_id", "name"): (
                AnchorDigestPair(810100100, "d6859c96c3589aadbbb67c3730ac9f52d62d4f4ce5b1f56c3d295200200625d3"),
                AnchorDigestPair(810100101, "9191b50249a24d57d73455456f6287b3e0e9c5fe92cadee464b16ef39a40c7e5"),
                AnchorDigestPair(810100102, "88281ac38a6c986c77ad9fb31860854fcb39c87439af563667dbd9bdbfaad683"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="knight_mission_data",
        category="talent_knight",
        min_cols=9,
        min_int_cols=8,
        min_text_cols=1,
        pk_arity=1,
        key_column="mission_id",
        primary_anchor_key="mission_id",
        primary_anchor_text="description",
        unit_id_column=None,
        optional=True,
        export_fields=("description",),
        column_anchors={
            ("mission_id", "description"): (
                AnchorDigestPair(1001, "63c0a79842216679c0321dac3a1d0508ef5dd288600afcdb8436a306a780dfea"),
                AnchorDigestPair(1002, "9de50fef46d7ce5d0ac76d4a4bcdb72fad58634052bb3926ad652ba642644f55"),
                AnchorDigestPair(1003, "d62eb3ae22d877de33fa1b0201c5ddabc3615efc93be56749691818ba9d193ad"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="unit_role_type",
        category="talent_knight",
        min_cols=2,
        min_int_cols=1,
        min_text_cols=1,
        pk_arity=1,
        key_column="unit_role_id",
        primary_anchor_key="unit_role_id",
        primary_anchor_text="unit_role_name",
        unit_id_column=None,
        optional=True,
        export_fields=("unit_role_name",),
        column_anchors={
            ("unit_role_id", "unit_role_name"): (
                AnchorDigestPair(1, "b3412342cc4ca1f4162211da68840011de4e4b3920b64d1bd530ff0ed74bc57a"),
                AnchorDigestPair(2, "7eb5e7c52aca7cbce2bc3380b2c64fb662ecdcea374108f3988d6352b75a5a0a"),
                AnchorDigestPair(3, "91bcda1107dbd8bd2b52a176b83de232402d0bd69249a6c9a91cbfec80a966c5"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="unit_role_mastery_slot_data",
        category="talent_knight",
        min_cols=4,
        min_int_cols=3,
        min_text_cols=1,
        pk_arity=2,
        key_column="slot_level",
        primary_anchor_key="slot_level",
        primary_anchor_text="name",
        unit_id_column=None,
        optional=True,
        pk_columns=("slot_level", "mastery_id"),
        export_fields=("name",),
        column_anchors={},
        composite_column_anchors={
            (("slot_level", "mastery_id"), "name"): (
                CompositeAnchorDigestPair((1, 10101), "4b6f407cf34512f2f79cdc8239f48929af37696295c913c7af997d9a8aa7e0a0"),
                CompositeAnchorDigestPair((1, 10102), "9cff764e373ce61694e8913c2d72a7f608a6cf4f4ef2f963aa58af6e1604b342"),
                CompositeAnchorDigestPair((1, 10103), "686e8108dcbc2e67926a4035cc2618fd22222d9dd37ee4a634ecbbfaf8a9f979"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="abyss_schedule",
        category="abyss_deep",
        min_cols=6,
        min_int_cols=3,
        min_text_cols=3,
        pk_arity=1,
        key_column="abyss_id",
        primary_anchor_key="abyss_id",
        primary_anchor_text="title",
        unit_id_column=None,
        optional=True,
        export_fields=("title",),
        column_anchors={
            ("abyss_id", "title"): (
                AnchorDigestPair(92407, "a77780de537d9c0be9492e00278c496f0ab9451607b597db1fae3c5f6ab735bc"),
                AnchorDigestPair(92408, "423c28dda30911caac8964bd5c7c26f438ea76e0c5e4ced952d965f4f10deb99"),
                AnchorDigestPair(92409, "0fa73a00841f8496bdd3be56ef3989bebb2b2b5e85e29fc19ae2657ad6ba82a6"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="abyss_quest_data",
        category="abyss_deep",
        min_cols=15,
        min_int_cols=14,
        min_text_cols=1,
        pk_arity=1,
        key_column="quest_id",
        primary_anchor_key="quest_id",
        primary_anchor_text="quest_name",
        unit_id_column=None,
        optional=True,
        export_fields=("quest_name",),
        column_anchors={
            ("quest_id", "quest_name"): (
                AnchorDigestPair(92407010, "1a5801e11dd14c79731b4dd0750320a80386d567e62eeec9f31e2b68a6910781"),
                AnchorDigestPair(92407020, "a8be43054fdee64f4cdd1ddbe3ab0d53c707b313216554b6b55b692bf7e9ddcd"),
                AnchorDigestPair(92407030, "d4e67bcec4dd1d77b5dce456019c3d92f5fbafc9a5221266f744102b55687b3a"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="abyss_battle_effect",
        category="abyss_deep",
        min_cols=5,
        min_int_cols=2,
        min_text_cols=3,
        pk_arity=1,
        key_column="id",
        primary_anchor_key="id",
        primary_anchor_text="effect_name",
        unit_id_column=None,
        optional=True,
        export_fields=("effect_name", "description"),
        column_anchors={
            ("id", "description"): (
                AnchorDigestPair(1, "b26924fe4cd411a27e6df45280ecb28546abb98d7f386552cc35be4b57c03e6f"),
                AnchorDigestPair(2, "ba2237163010af0ba89d14ef8a1f7f5c181ea42fade424784a762bccb929ece8"),
                AnchorDigestPair(3, "60b6344e8f5cb7a4981ce0624caba98a2e446c67b7fbd0b0e86722558383c228"),
            ),
            ("id", "effect_name"): (
                AnchorDigestPair(1, "429836cd025d559cfb5e1b52fc026d53dbb4244132367857cec47faaee2e151e"),
                AnchorDigestPair(2, "3fec2c2a421219b56e79ed8a1c1b82d51c9ae57c684be50fd42f0c8d59acdd61"),
                AnchorDigestPair(3, "667b4c68bb61179a7af46f8a0f3e8692b19c674f7ba866e34a64c33ff3697ca6"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="abyss_enemy_parameter",
        category="abyss_deep",
        min_cols=44,
        min_int_cols=43,
        min_text_cols=1,
        pk_arity=1,
        key_column="enemy_id",
        primary_anchor_key="enemy_id",
        primary_anchor_text="name",
        unit_id_column=None,
        optional=True,
        export_fields=("name",),
        column_anchors={
            ("enemy_id", "name"): (
                AnchorDigestPair(924010101, "5505b98db08f819fb9679ede6f41b82dcb8bae87d1b6e1a218ad6870b4984968"),
                AnchorDigestPair(924010102, "6785fc3b1b9ab3ef62f432cab561eae0b63be9e35153423bdd11bac8a50a9bd3"),
                AnchorDigestPair(924010103, "b5c8d42443d6cfac0e174b60a80571eb8a2692edda1308b79288782e00dbd083"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="tdf_battle_effect",
        category="abyss_deep",
        min_cols=5,
        min_int_cols=2,
        min_text_cols=3,
        pk_arity=1,
        key_column="id",
        primary_anchor_key="id",
        primary_anchor_text="effect_name",
        unit_id_column=None,
        optional=True,
        export_fields=("effect_name", "description"),
        column_anchors={
            ("id", "description"): (
                AnchorDigestPair(1, "4e09d25d7aaf04b86b38c5d24875dbca6c5f8009f278a82d065eac40d9355f7e"),
                AnchorDigestPair(2, "9f7041b329f1d21d4f8d7e38e3dabdd03f66a6faaa115e0103a7f2f4c1b9f114"),
                AnchorDigestPair(3, "407543061730e32f9b94d3b9d7d0088a25acb5adf8bd2f856f2b913fea8f89bb"),
            ),
            ("id", "effect_name"): (
                AnchorDigestPair(1, "6036c1cf7fbdc985aae4178e1fa69576f5debc387f718c3ee226a884da71bebd"),
                AnchorDigestPair(2, "6f231f5e4144bfbd57612dd5983ef7864b48d1b60f16e3bf46a243d30855e944"),
                AnchorDigestPair(3, "c785f2431aa457d330fa31a5035c00819e3194c2587a2d9c834e3b07d4dd5461"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="caravan_buddy",
        category="caravan",
        min_cols=10,
        min_int_cols=6,
        min_text_cols=4,
        pk_arity=1,
        key_column="buddy_id",
        primary_anchor_key="buddy_id",
        primary_anchor_text="name",
        unit_id_column="unit_id",
        optional=True,
        export_fields=("name", "description", "effect_description1", "effect_description2"),
        column_anchors={
            ("buddy_id", "description"): (
                AnchorDigestPair(1001, "2f3efc4c19829707c93140bb15cddc1521bf09ca72c2511bb017d3911841eb74"),
                AnchorDigestPair(1002, "cf2f54b30413c5a38192feae0d4ba6f8a2adb3a39e81b34f5c4575ebfe4e6f4e"),
                AnchorDigestPair(1003, "0d886bc3d79baee80ff7ccc7b9abc9ee5b7e1b3a93e0d914d02a94a4fe0e20ef"),
            ),
            ("buddy_id", "effect_description1"): (
                AnchorDigestPair(1004, "3e75a5937f3aeacff44eadb198a2e31150d203f14c29e9b5470a4ab047d6cb30"),
                AnchorDigestPair(1006, "84a49319f13a57cec69bae792633c885fce169f92e67ab8e6a64db25b4bbfc47"),
                AnchorDigestPair(1016, "7198f3a50a666af7be78cacc9ea634da351e789efb5135392e354bbf0ab707fa"),
            ),
            ("buddy_id", "effect_description2"): (
                AnchorDigestPair(1004, "a5aed93ce8156464cd16af1cd8184a13b3a2cfa830b57b24dbe39dae13c54dbc"),
                AnchorDigestPair(1005, "b49292a3e4721e324b2327069450069f1bc4df092931125b4019c00c49083cd4"),
                AnchorDigestPair(1012, "9db2057fe6ca4d3422a139f67c49121ed782f3fbde93439b5c4132ed388619bc"),
            ),
            ("buddy_id", "name"): (
                AnchorDigestPair(1001, "5af93aaf0f1d268c0d8a54902215ea13b869dbb2c8a6e256fc5038429293d043"),
                AnchorDigestPair(1002, "def24f11e07404b8796c95a82abcd17046dbf0ce742726d309f00493f95046fd"),
                AnchorDigestPair(1003, "d1133a8ec01c5238d1c116d8eb56d6e0730c6bbb15a15d7518c9cf48a4dc1dda"),
            ),
        },
        value_column_anchors={
            ("buddy_id", "unit_id"): (
                AnchorDigestPair(1001, "da7d0a69563c58a39989ef595f54669e1d1e0013ba36e6fbd645a2328e53ffd9"),
                AnchorDigestPair(1002, "5f2e7a53eb533e555b303f71d4b445def9f5eb76dcb50dd32523f89b7cfe6eaf"),
                AnchorDigestPair(1003, "02a83dfb57fad967a86500e705eee48560a9271dcb7c6af901c5ea1c854fbfdb"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="caravan_buff_disp",
        category="caravan",
        min_cols=8,
        min_int_cols=7,
        min_text_cols=1,
        pk_arity=1,
        key_column="id",
        primary_anchor_key="id",
        primary_anchor_text="description",
        unit_id_column=None,
        optional=True,
        export_fields=("description",),
        column_anchors={
            ("id", "description"): (
                AnchorDigestPair(1, "7c3c278d2fff624eef94a62e44bef1ea458dd7b703b29dd5d44b21a2b44f37f9"),
                AnchorDigestPair(2, "b86d75b15231bfac4aa6f7aa9c1bb4ea739146b1e2542f861f59ba71ecf4a5f8"),
                AnchorDigestPair(3, "edb5e70700306ba55bb00bfb792eb55becc3ac26795a8b8f1c09c761ea496197"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="caravan_treasure",
        category="caravan",
        min_cols=8,
        min_int_cols=5,
        min_text_cols=3,
        pk_arity=1,
        key_column="id",
        primary_anchor_key="id",
        primary_anchor_text="name",
        unit_id_column=None,
        optional=True,
        export_fields=("name", "new_line_name", "description"),
        column_anchors={
            ("id", "description"): (
                AnchorDigestPair(53001, "00c04cc5b21d0e8cb0d324c59cb4ca7ef088aa2ce9388bb23638f2ee9d70d40d"),
                AnchorDigestPair(53003, "89c7bd166f473d9abf45179157523bab7f6808ba6886a7e8e73bffcc12860589"),
                AnchorDigestPair(53004, "aabe35b55113f146d3e89c003c282d1d32977bd4d604f2cc4c320a350af522e5"),
            ),
            ("id", "name"): (
                AnchorDigestPair(53001, "94da60804b2050f3a3c3e71239654622cb5967e4bcf42f24bd31f3fb02d88934"),
                AnchorDigestPair(53002, "085ab3538411bf745c63a84c60197fab322c1d323aa8ffc8bc0f2a207f772f9f"),
                AnchorDigestPair(53003, "82b96cd275884271a01b9df48a18b177a5c569298503d3fdf4d44957c161d6d5"),
            ),
            ("id", "new_line_name"): (
                AnchorDigestPair(53001, "e257422292c3e78a0521208e732a513571cbf564b7a693facb43d2135a60db22"),
                AnchorDigestPair(53002, "5170efa7ecee279804a48ef59b5c1e999665297be3c4f4fc7aa752fa8f888e11"),
                AnchorDigestPair(53003, "d46f0142ab514667a33466347f17e6ae03b50f295b41359145f89a202c44ca4c"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="caravan_navi_comment",
        category="caravan",
        min_cols=14,
        min_int_cols=7,
        min_text_cols=4,
        pk_arity=1,
        key_column="comment_id",
        primary_anchor_key="comment_id",
        primary_anchor_text="character_name",
        unit_id_column=None,
        optional=True,
        export_fields=("character_name", "description"),
        column_anchors={
            ("comment_id", "character_name"): (
                AnchorDigestPair(10001, "eb75ca5fa086ad3ed832f35ffcc883a964631064c2ffcbbf6365f6bcf925fb80"),
                AnchorDigestPair(10003, "6673cb2dccca5ae0661bd002c1b82a5aa7126ac31b04d0109e534dc6a72b4866"),
                AnchorDigestPair(10005, "a049709fcf038e424af416e3c9520f410d79b775f334909df22c87d58c4d759e"),
            ),
            ("comment_id", "description"): (
                AnchorDigestPair(10001, "324dc33cdfe32911b19a5c2d9e16d32e085482b47ed05e7a5d30660020c0e6ef"),
                AnchorDigestPair(10002, "543f64abe9c855c34695dd1be573ed39795b78e85752949c948c162cfa2d386d"),
                AnchorDigestPair(10003, "fe6c55cd76922aab0e5a11d3de026c88016ee757504aac89476bbfc2d808fe67"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="caravan_event_effect",
        category="caravan",
        min_cols=7,
        min_int_cols=6,
        min_text_cols=1,
        pk_arity=1,
        key_column="event_id",
        primary_anchor_key="event_id",
        primary_anchor_text="description",
        unit_id_column=None,
        optional=True,
        export_fields=("description",),
        column_anchors={
            ("event_id", "description"): (
                AnchorDigestPair(1, "d5b61fb9f9d9c5b32289911fd66c45d4b22f8b512abf93ad27601ac465e471ca"),
                AnchorDigestPair(2, "9e19ee10d84c3df823f5ae3072b1e79a0bac0bdaca6a8df9cf04a94d4fb65cea"),
                AnchorDigestPair(3, "3afe4f4554abe906876c02637822618f98ce7b24cc801c47e6e6fa58f0454a0a"),
            ),
        },
    ),
    TableAnchorSpec(
        logical_name="caravan_rival_bonus",
        category="caravan",
        min_cols=10,
        min_int_cols=9,
        min_text_cols=1,
        pk_arity=1,
        key_column="id",
        primary_anchor_key="id",
        primary_anchor_text="label_text",
        unit_id_column=None,
        optional=True,
        export_fields=("label_text",),
        column_anchors={
            ("id", "label_text"): (
                AnchorDigestPair(10003, "35db7a16e6c3be4741e0c8212370568313c1b51fbaf433eb37070689457be511"),
                AnchorDigestPair(10006, "fdc1feaf68b8b2f0976e873d23b374f711e4fdbb8d37648b58840248fdb09801"),
                AnchorDigestPair(10009, "405eb9935d73017a479b225d3aa91eb53e7020ba433eb2f8275c47a89f7ad985"),
            ),
        },
    ),
)

def _validate_unique_anchor_specs(
    anchor_specs: Sequence[TableAnchorSpec],
    *,
    stage: str = "anchor_resolution",
) -> tuple[TableAnchorSpec, ...]:
    """Ensure every ``TableAnchorSpec`` has a unique ``logical_name`` (fail closed)."""
    specs = tuple(anchor_specs)
    seen: set[str] = set()
    duplicates: list[str] = []
    for spec in specs:
        optional = set(spec.optional_value_columns)
        if optional:
            secondary = {target for _, target in spec.value_column_anchors}
            required = {
                spec.key_column, spec.primary_anchor_key, spec.primary_anchor_text, *spec.pk_columns
            }
            required.update(key for key, _ in spec.value_column_anchors)
            if not optional <= secondary or optional & required:
                raise CdbError(stage, f"Invalid optional value columns for {spec.logical_name}.")
        if spec.logical_name in seen and spec.logical_name not in duplicates:
            duplicates.append(spec.logical_name)
        seen.add(spec.logical_name)
    if duplicates:
        raise CdbError(
            stage,
            f"Duplicate TableAnchorSpec logical_name(s): {', '.join(sorted(duplicates))}.",
        )
    return specs


DEFAULT_ANCHOR_SPECS: tuple[TableAnchorSpec, ...] = _validate_unique_anchor_specs(
    _PHASE_C2_C3_ANCHOR_SPECS + OPTION_A_ANCHOR_SPECS,
    stage="anchor_resolution",
)


def _group_logical_tables_by_category(
    anchor_specs: Sequence[TableAnchorSpec],
) -> dict[str, tuple[str, ...]]:
    """Group non-enrichment logical table names by category from ``anchor_specs``."""
    grouped: dict[str, list[str]] = {}
    for spec in anchor_specs:
        if spec.category == "enrichment":
            continue
        grouped.setdefault(spec.category, []).append(spec.logical_name)
    return {category: tuple(names) for category, names in grouped.items()}


def _canonical_pk_columns(
    spec: TableAnchorSpec,
    col_map: Mapping[str, str],
    raw_phys_pk_cols: Sequence[str],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return ``(logical_pk_cols, phys_pk_cols)`` ordered by ``spec.pk_columns`` when fully mapped."""
    phys_to_logical = {phys: logical for logical, phys in col_map.items()}
    mapped_raw_logical = tuple(
        phys_to_logical[phys_pk]
        for phys_pk in raw_phys_pk_cols
        if phys_pk in phys_to_logical
    )
    if (
        spec.pk_columns
        and len(set(spec.pk_columns)) == len(spec.pk_columns)
        and (spec.pk_arity <= 0 or len(spec.pk_columns) == spec.pk_arity)
        and all(pk in col_map for pk in spec.pk_columns)
        and (
            not raw_phys_pk_cols
            or (
                len(mapped_raw_logical) == len(raw_phys_pk_cols)
                and len(spec.pk_columns) == len(mapped_raw_logical)
                and set(spec.pk_columns) == set(mapped_raw_logical)
            )
        )
    ):
        logical_pks = tuple(spec.pk_columns)
        return logical_pks, tuple(col_map[pk] for pk in logical_pks)
    return mapped_raw_logical, tuple(raw_phys_pk_cols)


def _quote_ident(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def _is_int_type(col_type: str) -> bool:
    return "INT" in (col_type or "").upper()


def _is_text_type(col_type: str) -> bool:
    upper = (col_type or "").upper()
    return any(token in upper for token in ("TEXT", "CHAR", "CLOB"))


def _open_readonly_sqlite(
    sqlite_path: Path,
    limits: ReadLimits,
) -> tuple[sqlite3.Connection, dict[str, int]]:
    _reject_link_components(sqlite_path)
    st = sqlite_path.lstat()
    if _is_reparse_or_symlink(sqlite_path) or not stat.S_ISREG(st.st_mode):
        raise CdbError("anchor_resolution", "Decoded SQLite input must be a regular non-symlink file.")
    with sqlite_path.open("rb") as stream:
        if stream.read(len(SQLITE_MAGIC)) != SQLITE_MAGIC:
            raise CdbError("anchor_resolution", "Input file is not a valid SQLite 3 database.")

    connection = sqlite3.connect(_sqlite_uri(sqlite_path), uri=True)
    ticks = {"count": 0}

    def _bounded_progress() -> int:
        ticks["count"] += 1
        return 1 if ticks["count"] > limits.max_sqlite_progress_ticks else 0

    try:
        connection.set_progress_handler(_bounded_progress, 1_000)
        connection.execute("PRAGMA query_only = ON")
    except Exception:
        connection.set_progress_handler(None, 0)
        connection.close()
        raise
    return connection, ticks


@dataclass(frozen=True)
class _TableSchema:
    table_name: str
    col_count: int
    int_cols: tuple[str, ...]
    text_cols: tuple[str, ...]
    pk_cols: tuple[str, ...]
    all_cols: tuple[str, ...] = ()
    col_types: Mapping[str, str] = field(default_factory=dict)


def _load_v1_schemas(cursor: sqlite3.Cursor) -> list[_TableSchema]:
    table_names = [
        str(row[0])
        for row in cursor.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'v1_%' ORDER BY name"
        ).fetchall()
    ]
    schemas: list[_TableSchema] = []
    for table_name in table_names:
        pragma_rows = cursor.execute(f"PRAGMA table_info({_quote_ident(table_name)})").fetchall()
        int_cols = tuple(str(r[1]) for r in pragma_rows if _is_int_type(str(r[2])))
        text_cols = tuple(str(r[1]) for r in pragma_rows if _is_text_type(str(r[2])))
        pk_cols = tuple(
            str(r[1])
            for r in sorted((r for r in pragma_rows if int(r[5] or 0) > 0), key=lambda r: int(r[5]))
        )
        all_cols = tuple(str(r[1]) for r in pragma_rows)
        col_types = {str(r[1]): str(r[2] or "TEXT").upper() or "TEXT" for r in pragma_rows}
        schemas.append(
            _TableSchema(
                table_name=table_name,
                col_count=len(pragma_rows),
                int_cols=int_cols,
                text_cols=text_cols,
                pk_cols=pk_cols,
                all_cols=all_cols,
                col_types=col_types,
            )
        )
    return schemas


def _match_composite_text_winners(
    cursor: sqlite3.Cursor,
    schema: _TableSchema,
    phys_pk_cols: tuple[str, ...],
    comp_anchors: Mapping[tuple[int, ...], str],
    min_anchor_hits: int,
) -> list[str]:
    """Return physical text column names matching composite anchor digests."""
    key_tuples = tuple(comp_anchors.keys())
    if not key_tuples or not schema.text_cols:
        return []
    k_arity = len(phys_pk_cols)
    where_clause = " OR ".join(
        "(" + " AND ".join(f"{_quote_ident(col)} = ?" for col in phys_pk_cols) + ")"
        for _ in key_tuples
    )
    params = [val for key_tuple in key_tuples for val in key_tuple]
    select_cols = ", ".join(_quote_ident(c) for c in (*phys_pk_cols, *schema.text_cols))
    rows = cursor.execute(
        f"SELECT {select_cols} FROM {_quote_ident(schema.table_name)} WHERE {where_clause}",
        params,
    ).fetchall()
    if not rows:
        return []
    matched_keys_by_text: dict[str, set[tuple[int, ...]]] = {tc: set() for tc in schema.text_cols}
    for row in rows:
        raw_keys = row[:k_arity]
        if any(isinstance(k, bool) or not isinstance(k, int) for k in raw_keys):
            continue
        key_tuple = tuple(int(k) for k in raw_keys)
        expected_digest = comp_anchors.get(key_tuple)
        if expected_digest is None:
            continue
        for idx, text_col in enumerate(schema.text_cols, start=k_arity):
            text_val = row[idx]
            if (
                isinstance(text_val, str)
                and anchor_digest_composite(key_tuple, text_val) == expected_digest
            ):
                matched_keys_by_text[text_col].add(key_tuple)
    return [tc for tc, hits in matched_keys_by_text.items() if len(hits) >= min_anchor_hits]


def _match_composite_primary(
    cursor: sqlite3.Cursor,
    schema: _TableSchema,
    spec: TableAnchorSpec,
    logical_pk_cols: tuple[str, ...],
    logical_text: str,
    pairs: tuple[CompositeAnchorDigestPair, ...],
) -> tuple[dict[str, str] | None, str | None]:
    """Resolve a composite-PK primary anchor across all PK column permutations."""
    k_arity = len(logical_pk_cols)
    if k_arity < 2 or k_arity > 4 or len(schema.pk_cols) != k_arity:
        return None, None
    if any(pk_col not in schema.int_cols for pk_col in schema.pk_cols):
        return None, None

    comp_anchors = {tuple(int(v) for v in pair.key_values): pair.sha256 for pair in pairs}
    col_map: dict[str, str] | None = None

    for perm in itertools.permutations(schema.pk_cols):
        winners = _match_composite_text_winners(
            cursor, schema, perm, comp_anchors, spec.min_anchor_hits
        )
        if len(winners) > 1:
            return None, (
                f"Ambiguous composite primary text match in {schema.table_name} for "
                f"{spec.logical_name}.{logical_text}: {len(winners)} columns matched"
            )
        if len(winners) == 1:
            if col_map is not None:
                return None, (
                    f"Ambiguous composite primary key order in {schema.table_name} for "
                    f"{spec.logical_name}"
                )
            col_map = {
                logical_k: phys_k for logical_k, phys_k in zip(logical_pk_cols, perm)
            }
            col_map[logical_text] = winners[0]

    return col_map, None


def _match_table_candidate(
    cursor: sqlite3.Cursor,
    schema: _TableSchema,
    spec: TableAnchorSpec,
) -> tuple[dict[str, str] | None, str | None, str | None]:
    """Attempt to resolve one candidate table against a TableAnchorSpec.

    Returns ``(column_map, error_kind, error_message)`` where ``error_kind``
    is ``None``, ``"ambiguous"``, or ``"secondary_miss"``.
    """
    primary_pair = (spec.primary_anchor_key, spec.primary_anchor_text)
    composite_primary_key: tuple[tuple[str, ...], str] | None = None
    if spec.composite_column_anchors:
        if spec.pk_columns and (spec.pk_columns, spec.primary_anchor_text) in spec.composite_column_anchors:
            composite_primary_key = (spec.pk_columns, spec.primary_anchor_text)
        elif primary_pair not in spec.column_anchors:
            composite_primary_key = next(iter(spec.composite_column_anchors))

    col_map: dict[str, str] | None = None
    if composite_primary_key is not None:
        col_map, comp_err = _match_composite_primary(
            cursor,
            schema,
            spec,
            composite_primary_key[0],
            composite_primary_key[1],
            spec.composite_column_anchors[composite_primary_key],
        )
        if comp_err is not None:
            return None, "ambiguous", comp_err
    elif primary_pair in spec.column_anchors:
        primary_anchors = {pair.key_value: pair.sha256 for pair in spec.column_anchors[primary_pair]}
        primary_keys = tuple(primary_anchors.keys())
        placeholders = ", ".join("?" for _ in primary_keys)
        key_candidates = (schema.pk_cols[0],) if spec.pk_arity == 1 else schema.pk_cols

        for key_col in key_candidates:
            if key_col not in schema.int_cols:
                continue
            select_cols = ", ".join(_quote_ident(c) for c in (key_col, *schema.text_cols))
            rows = cursor.execute(
                f"SELECT {select_cols} FROM {_quote_ident(schema.table_name)} "
                f"WHERE {_quote_ident(key_col)} IN ({placeholders})",
                primary_keys,
            ).fetchall()
            if not rows:
                continue
            matched_keys_by_text: dict[str, set[int]] = {tc: set() for tc in schema.text_cols}
            for row in rows:
                key_val = row[0]
                if isinstance(key_val, bool) or not isinstance(key_val, int):
                    continue
                expected_digest = primary_anchors.get(key_val)
                if expected_digest is None:
                    continue
                for idx, text_col in enumerate(schema.text_cols, start=1):
                    text_val = row[idx]
                    if isinstance(text_val, str) and anchor_digest(key_val, text_val) == expected_digest:
                        matched_keys_by_text[text_col].add(key_val)
            winners = [
                tc for tc, hits in matched_keys_by_text.items() if len(hits) >= spec.min_anchor_hits
            ]
            if len(winners) > 1:
                return None, "ambiguous", (
                    f"Ambiguous primary text match in {schema.table_name} for "
                    f"{spec.logical_name}.{spec.primary_anchor_text}: {len(winners)} columns matched"
                )
            if len(winners) == 1:
                if col_map is not None:
                    return None, "ambiguous", (
                        f"Ambiguous primary key column match in {schema.table_name} for "
                        f"{spec.logical_name}.{spec.primary_anchor_key}"
                    )
                col_map = {
                    spec.primary_anchor_key: key_col,
                    spec.primary_anchor_text: winners[0],
                }
    elif primary_pair in spec.value_column_anchors:
        primary_anchors = {
            pair.key_value: pair.sha256 for pair in spec.value_column_anchors[primary_pair]
        }
        primary_keys = tuple(primary_anchors.keys())
        placeholders = ", ".join("?" for _ in primary_keys)
        key_candidates = (schema.pk_cols[0],) if spec.pk_arity == 1 else schema.pk_cols
        candidate_cols_base = schema.all_cols or tuple(dict.fromkeys((*schema.int_cols, *schema.text_cols)))

        for key_col in key_candidates:
            if key_col not in schema.int_cols:
                continue
            search_cols = tuple(c for c in candidate_cols_base if c != key_col)
            if not search_cols:
                continue
            select_cols = ", ".join(_quote_ident(c) for c in (key_col, *search_cols))
            rows = cursor.execute(
                f"SELECT {select_cols} FROM {_quote_ident(schema.table_name)} "
                f"WHERE {_quote_ident(key_col)} IN ({placeholders})",
                primary_keys,
            ).fetchall()
            if not rows:
                continue
            matched_keys_by_col: dict[str, set[int]] = {c: set() for c in search_cols}
            for row in rows:
                key_val = row[0]
                if isinstance(key_val, bool) or not isinstance(key_val, int):
                    continue
                expected_digest = primary_anchors.get(key_val)
                if expected_digest is None:
                    continue
                for idx, cand_col in enumerate(search_cols, start=1):
                    val = row[idx]
                    if val is not None and anchor_digest_value(key_val, val) == expected_digest:
                        matched_keys_by_col[cand_col].add(key_val)
            required_hits = max(spec.min_anchor_hits, len(primary_anchors))
            winners = [
                c for c, hits in matched_keys_by_col.items() if len(hits) >= required_hits
            ]
            if len(winners) > 1:
                return None, "ambiguous", (
                    f"Ambiguous primary value match in {schema.table_name} for "
                    f"{spec.logical_name}.{spec.primary_anchor_text}: {len(winners)} columns matched"
                )
            if len(winners) == 1:
                if col_map is not None:
                    return None, "ambiguous", (
                        f"Ambiguous primary key column match in {schema.table_name} for "
                        f"{spec.logical_name}.{spec.primary_anchor_key}"
                    )
                col_map = {
                    spec.primary_anchor_key: key_col,
                    spec.primary_anchor_text: winners[0],
                }

    if col_map is None:
        return None, None, None

    # Resolve all remaining (logical_int_col, logical_text_col) pairs.
    for (logical_key, logical_text), pairs in spec.column_anchors.items():
        if (logical_key, logical_text) == primary_pair:
            continue
        anchor_map = {pair.key_value: pair.sha256 for pair in pairs}
        anchor_keys = tuple(anchor_map.keys())
        anchor_placeholders = ", ".join("?" for _ in anchor_keys)

        if logical_key in col_map and logical_text not in col_map:
            physical_key = col_map[logical_key]
            select_cols = ", ".join(_quote_ident(c) for c in (physical_key, *schema.text_cols))
            rows = cursor.execute(
                f"SELECT {select_cols} FROM {_quote_ident(schema.table_name)} "
                f"WHERE {_quote_ident(physical_key)} IN ({anchor_placeholders})",
                anchor_keys,
            ).fetchall()
            matched_keys_by_text = {tc: set() for tc in schema.text_cols}
            for row in rows:
                key_val = row[0]
                if isinstance(key_val, bool) or not isinstance(key_val, int):
                    continue
                expected_digest = anchor_map.get(key_val)
                if expected_digest is None:
                    continue
                for idx, text_col in enumerate(schema.text_cols, start=1):
                    text_val = row[idx]
                    if isinstance(text_val, str) and anchor_digest(key_val, text_val) == expected_digest:
                        matched_keys_by_text[text_col].add(key_val)
            winners = [
                tc for tc, hits in matched_keys_by_text.items() if len(hits) >= spec.min_anchor_hits
            ]
            if len(winners) > 1:
                return None, "ambiguous", (
                    f"Ambiguous text column match in {schema.table_name} for "
                    f"{spec.logical_name}.{logical_text}: {len(winners)} columns matched"
                )
            if len(winners) != 1:
                return None, "secondary_miss", (
                    f"Missing required text column match in {schema.table_name} for "
                    f"{spec.logical_name}.{logical_text}"
                )
            col_map[logical_text] = winners[0]

        elif logical_text in col_map and logical_key not in col_map:
            physical_text = col_map[logical_text]
            matched_int_cols: list[str] = []
            for int_col in schema.int_cols:
                rows = cursor.execute(
                    f"SELECT {_quote_ident(int_col)}, {_quote_ident(physical_text)} "
                    f"FROM {_quote_ident(schema.table_name)} "
                    f"WHERE {_quote_ident(int_col)} IN ({anchor_placeholders})",
                    anchor_keys,
                ).fetchall()
                seen_keys: set[int] = set()
                for key_val, text_val in rows:
                    if isinstance(key_val, bool) or not isinstance(key_val, int):
                        continue
                    if key_val in seen_keys or not isinstance(text_val, str):
                        continue
                    expected_digest = anchor_map.get(key_val)
                    if expected_digest is not None and anchor_digest(key_val, text_val) == expected_digest:
                        seen_keys.add(key_val)
                if len(seen_keys) >= spec.min_anchor_hits:
                    matched_int_cols.append(int_col)
            if len(matched_int_cols) > 1:
                return None, "ambiguous", (
                    f"Ambiguous key column match in {schema.table_name} for "
                    f"{spec.logical_name}.{logical_key}: {len(matched_int_cols)} columns matched"
                )
            if len(matched_int_cols) != 1:
                return None, "secondary_miss", (
                    f"Missing required key column match in {schema.table_name} for "
                    f"{spec.logical_name}.{logical_key}"
                )
            col_map[logical_key] = matched_int_cols[0]

    # Resolve any additional (logical_pk_cols, logical_text) composite anchor pairs.
    for (logical_pk_cols, logical_text), pairs in spec.composite_column_anchors.items():
        if (logical_pk_cols, logical_text) == composite_primary_key:
            continue
        if not all(lk in col_map for lk in logical_pk_cols) or logical_text in col_map:
            continue
        phys_pk_cols = tuple(col_map[lk] for lk in logical_pk_cols)
        if any(pk_col not in schema.int_cols for pk_col in phys_pk_cols):
            return None, "secondary_miss", (
                f"Missing required composite key column match in {schema.table_name} for "
                f"{spec.logical_name}.{logical_text}"
            )
        comp_anchors = {tuple(int(v) for v in pair.key_values): pair.sha256 for pair in pairs}
        winners = _match_composite_text_winners(
            cursor, schema, phys_pk_cols, comp_anchors, spec.min_anchor_hits
        )
        if len(winners) > 1:
            return None, "ambiguous", (
                f"Ambiguous composite text column match in {schema.table_name} for "
                f"{spec.logical_name}.{logical_text}: {len(winners)} columns matched"
            )
        if len(winners) != 1:
            return None, "secondary_miss", (
                f"Missing required composite text column match in {schema.table_name} for "
                f"{spec.logical_name}.{logical_text}"
            )
        col_map[logical_text] = winners[0]

    # Resolve any additional typed/scalar (logical_key_col, logical_col) pairs.
    all_schema_cols = schema.all_cols or tuple(dict.fromkeys((*schema.int_cols, *schema.text_cols)))
    optional_claims: dict[str, list[str]] = {}
    for (logical_key, logical_target), pairs in spec.value_column_anchors.items():
        if (logical_key, logical_target) == primary_pair:
            continue
        if logical_key not in col_map or logical_target in col_map:
            continue
        physical_key = col_map[logical_key]
        # Compare sparse anchors independently. Consuming a column on the first
        # hit could turn a later ambiguous match into a false unique winner.
        optional = logical_target in spec.optional_value_columns
        candidate_cols = all_schema_cols
        if not optional:
            already_mapped = set(col_map.values())
            candidate_cols = tuple(c for c in all_schema_cols if c not in already_mapped)
        if not candidate_cols:
            return None, "secondary_miss", (
                f"No unmapped columns left in {schema.table_name} for "
                f"{spec.logical_name}.{logical_target}"
            )
        anchor_map = {pair.key_value: pair.sha256 for pair in pairs}
        anchor_keys = tuple(anchor_map.keys())
        anchor_placeholders = ", ".join("?" for _ in anchor_keys)
        select_cols = ", ".join(_quote_ident(c) for c in (physical_key, *candidate_cols))
        rows = cursor.execute(
            f"SELECT {select_cols} FROM {_quote_ident(schema.table_name)} "
            f"WHERE {_quote_ident(physical_key)} IN ({anchor_placeholders})",
            anchor_keys,
        ).fetchall()
        matched_keys_by_col: dict[str, set[int]] = {c: set() for c in candidate_cols}
        for row in rows:
            key_val = row[0]
            if isinstance(key_val, bool) or not isinstance(key_val, int):
                continue
            expected_digest = anchor_map.get(key_val)
            if expected_digest is None:
                continue
            for idx, cand_col in enumerate(candidate_cols, start=1):
                val = row[idx]
                if val is not None and anchor_digest_value(key_val, val) == expected_digest:
                    matched_keys_by_col[cand_col].add(key_val)
        required_hits = max(spec.min_anchor_hits, len(anchor_map))
        winners = [
            c for c, hits in matched_keys_by_col.items() if len(hits) >= required_hits
        ]
        if optional:
            if len(winners) == 1:
                optional_claims.setdefault(winners[0], []).append(logical_target)
            continue
        if len(winners) > 1:
            return None, "ambiguous", (
                f"Ambiguous value column match in {schema.table_name} for "
                f"{spec.logical_name}.{logical_target}: {len(winners)} columns matched"
            )
        if len(winners) != 1:
            return None, "secondary_miss", (
                f"Missing required value column match in {schema.table_name} for "
                f"{spec.logical_name}.{logical_target}"
            )
        col_map[logical_target] = winners[0]

    for physical, targets in optional_claims.items():
        if len(targets) == 1 and physical not in col_map.values():
            col_map[targets[0]] = physical

    # Every logical column must resolve to a distinct physical column.
    if len(set(col_map.values())) != len(col_map):
        return None, "ambiguous", (
            f"Duplicate physical column mapping in {schema.table_name} for {spec.logical_name}"
        )

    return col_map, None, None


def _unmapped_column_census(
    cursor: sqlite3.Cursor, schema: _TableSchema, columns: Mapping[str, str]
) -> dict[str, list[str]]:
    """Scan the unmapped columns once per twin. NULL and text are not numeric zero."""
    remaining = sorted(set(schema.all_cols) - set(columns.values()))
    zeros: list[str] = []
    if remaining:
        # Unary + removes SQLite column affinity without converting stored values.
        checks = ", ".join(f"MAX(+{_quote_ident(col)} IS NOT 0)" for col in remaining)
        flags = cursor.execute(f"SELECT {checks} FROM {_quote_ident(schema.table_name)}").fetchone()
        zeros = [col for col, flag in zip(remaining, flags) if flag == 0]
    return {"all_zero": zeros, "other": sorted(set(remaining) - set(zeros))}


def _hash_mapped_table_content(
    connection: sqlite3.Connection,
    table_name: str,
    col_map: Mapping[str, str],
    pk_cols: Sequence[str],
) -> str:
    """Compute a deterministic SHA-256 digest over a twin's mapped logical columns."""
    ordered_logical = tuple(sorted(col_map.keys()))
    ordered_phys = tuple(col_map[logical] for logical in ordered_logical)
    phys_to_logical = {phys: logical for logical, phys in col_map.items()}
    logical_pk_pairs = sorted(
        (phys_to_logical[pk], pk) for pk in pk_cols if pk in phys_to_logical
    )
    if logical_pk_pairs:
        order_phys = tuple(phys for _logical, phys in logical_pk_pairs)
    elif pk_cols:
        order_phys = tuple(pk_cols)
    else:
        order_phys = ordered_phys

    select_sql = ", ".join(_quote_ident(col) for col in ordered_phys)
    order_sql = ", ".join(f"{_quote_ident(col)} ASC" for col in order_phys)
    query = (
        f"SELECT {select_sql} FROM {_quote_ident(table_name)} "
        f"ORDER BY {order_sql}"
    )
    digest = hashlib.sha256()
    digest.update(json.dumps(ordered_logical, separators=(",", ":")).encode("utf-8"))
    digest.update(b"\n")
    row_cursor = connection.execute(query)
    try:
        while True:
            batch = row_cursor.fetchmany(2000)
            if not batch:
                break
            for row in batch:
                encoded_cells: list[Any] = []
                for value in row:
                    if isinstance(value, bytes):
                        encoded_cells.append({"__bytes__": value.hex()})
                    else:
                        encoded_cells.append(value)
                digest.update(
                    json.dumps(
                        encoded_cells,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ).encode("utf-8")
                )
                digest.update(b"\n")
    finally:
        row_cursor.close()
    return digest.hexdigest()


def resolve_cdb_anchor_map(
    sqlite_path: str | Path,
    *,
    categories: Sequence[str] | None = None,
    required_tables: Sequence[str] | None = None,
    anchor_specs: Sequence[TableAnchorSpec] | None = None,
    limits: ReadLimits = ReadLimits(),
) -> dict[str, Any]:
    """Resolve obfuscated ``v1_<hash>`` tables and columns via structural + SHA-256 anchors.

    When ``categories`` is supplied, resolution is scoped strictly to specs
    belonging to the requested categories (plus ``unit_data`` enrichment only if
    any requested table uses ``unit_id_column``).

    Returns a dictionary containing ``status`` (``"passed"`` or ``"failed"``),
    ``resolved_tables``, ``unresolved_tables``, ``table_statuses``, and ``warnings``.
    """
    active_specs = _validate_unique_anchor_specs(
        DEFAULT_ANCHOR_SPECS if anchor_specs is None else anchor_specs,
        stage="anchor_resolution",
    )
    if categories is not None:
        selected_categories = _normalize_categories(categories)
        cat_specs = [spec for spec in active_specs if spec.category in selected_categories]
        needs_unit_enrichment = any(spec.unit_id_column is not None for spec in cat_specs)
        scoped_specs = tuple(
            spec
            for spec in active_specs
            if (spec.category in selected_categories)
            or (needs_unit_enrichment and spec.category == "enrichment")
        )
    else:
        scoped_specs = active_specs

    path = Path(sqlite_path).expanduser()
    required_set = (
        set(required_tables)
        if required_tables is not None
        else {spec.logical_name for spec in scoped_specs if not spec.optional}
    )
    scoped_names = {spec.logical_name for spec in scoped_specs}
    missing_required_specs = sorted(required_set - scoped_names)

    connection, _ticks = _open_readonly_sqlite(path, limits)
    try:
        cursor = connection.cursor()
        schemas = _load_v1_schemas(cursor)
        schemas_by_name = {schema.table_name: schema for schema in schemas}

        resolved_tables: dict[str, dict[str, Any]] = {}
        unresolved_tables: dict[str, dict[str, Any]] = {}
        table_statuses: dict[str, str] = {}
        warnings: list[str] = []

        for missing_name in missing_required_specs:
            unresolved_tables[missing_name] = {
                "reason": "unconfigured_required_table",
                "message": (
                    f"Required table '{missing_name}' is not present in the active "
                    f"scoped anchor_specs."
                ),
                "candidate_count": 0,
            }
            table_statuses[missing_name] = "failed"

        for spec in scoped_specs:
            is_required = spec.logical_name in required_set
            candidates = [
                s
                for s in schemas
                if (
                    s.col_count >= spec.min_cols
                    and len(s.int_cols) >= spec.min_int_cols
                    and len(s.text_cols) >= spec.min_text_cols
                    and len(s.pk_cols) == spec.pk_arity
                )
            ]
            matched_entries: list[tuple[str, int, dict[str, str], tuple[str, ...], dict[str, str]]] = []
            ambiguity_errors: list[str] = []
            secondary_miss_errors: list[str] = []

            for schema in candidates:
                col_map, err_kind, err_msg = _match_table_candidate(cursor, schema, spec)
                if err_kind == "ambiguous":
                    ambiguity_errors.append(
                        err_msg or f"Ambiguous mapping in {schema.table_name} for {spec.logical_name}"
                    )
                    continue
                if err_kind == "secondary_miss":
                    secondary_miss_errors.append(
                        err_msg or f"Secondary anchor miss in {schema.table_name} for {spec.logical_name}"
                    )
                    continue
                if col_map is None:
                    continue
                row_count = int(
                    cursor.execute(f"SELECT COUNT(*) FROM {_quote_ident(schema.table_name)}").fetchone()[0]
                )
                logical_types = {
                    logical_col: schema.col_types.get(phys_col, "TEXT")
                    for logical_col, phys_col in col_map.items()
                }
                matched_entries.append(
                    (schema.table_name, row_count, col_map, schema.pk_cols, logical_types)
                )

            # Ambiguous tables or required columns fail closed even on optional
            # tables. Optional value columns with no unique match were omitted.
            if ambiguity_errors or len(matched_entries) > 2:
                reason_parts = list(ambiguity_errors)
                if len(matched_entries) > 2:
                    matched_names = ", ".join(sorted(item[0] for item in matched_entries))
                    reason_parts.append(
                        f"Matched {len(matched_entries)} twin tables for {spec.logical_name} ({matched_names})"
                    )
                reason = "; ".join(reason_parts)
                unresolved_tables[spec.logical_name] = {
                    "reason": "ambiguous_mapping",
                    "message": reason,
                    "candidate_count": len(candidates),
                }
                table_statuses[spec.logical_name] = "failed"
                continue

            if secondary_miss_errors and is_required:
                unresolved_tables[spec.logical_name] = {
                    "reason": "secondary_anchor_miss",
                    "message": "; ".join(secondary_miss_errors),
                    "candidate_count": len(candidates),
                }
                table_statuses[spec.logical_name] = "failed"
                continue

            if not matched_entries:
                if is_required:
                    unresolved_tables[spec.logical_name] = {
                        "reason": "no_matching_table",
                        "message": (
                            f"Could not uniquely locate {spec.logical_name} via structural + "
                            f"SHA-256 anchor matching across {len(candidates)} candidate v1_* table(s)."
                        ),
                        "candidate_count": len(candidates),
                    }
                    table_statuses[spec.logical_name] = "failed"
                else:
                    table_statuses[spec.logical_name] = "optional_missing"
                    if secondary_miss_errors:
                        warnings.append(
                            f"Optional table {spec.logical_name} ({spec.category}) had candidate table(s) "
                            f"that failed secondary anchor verification and was skipped: "
                            + "; ".join(secondary_miss_errors)
                        )
                    else:
                        warnings.append(
                            f"Optional table {spec.logical_name} ({spec.category}) is absent or empty; skipped."
                        )
                continue

            if secondary_miss_errors:
                warnings.append(
                    f"Optional table {spec.logical_name} ({spec.category}) skipped candidate(s) "
                    f"that failed secondary anchor verification: "
                    + "; ".join(secondary_miss_errors)
                )

            matched_entries.sort(key=lambda item: item[0])
            canonical_name, canonical_rows, canonical_cols, canonical_pk_cols, canonical_col_types = matched_entries[0]
            twin_tables = [item[0] for item in matched_entries]
            row_counts_by_table = {item[0]: item[1] for item in matched_entries}
            columns_by_table = {item[0]: item[2] for item in matched_entries}
            pk_cols_by_table = {item[0]: list(item[3]) for item in matched_entries}
            row_counts_consistent = len(set(row_counts_by_table.values())) == 1

            if len(matched_entries) != 2:
                message = (
                    f"{spec.logical_name}: expected 2 twin copies, matched {len(matched_entries)} "
                    f"({', '.join(twin_tables)})."
                )
                if spec.require_twins:
                    unresolved_tables[spec.logical_name] = {"reason": "missing_twin", "message": message}
                    table_statuses[spec.logical_name] = "failed"
                    continue
                warnings.append(message)

            if len(matched_entries) > 1:
                if not row_counts_consistent:
                    unresolved_tables[spec.logical_name] = {
                        "reason": "divergent_twins",
                        "message": (
                            f"{spec.logical_name}: twin row counts diverge ({row_counts_by_table}); "
                            "refusing to pick an arbitrary twin."
                        ),
                        "candidate_count": len(candidates),
                        "twin_tables": twin_tables,
                        "row_counts_by_table": row_counts_by_table,
                        "row_counts_consistent": False,
                    }
                    table_statuses[spec.logical_name] = "failed"
                    continue

                twin_digests = {
                    entry[0]: _hash_mapped_table_content(
                        connection, entry[0], entry[2], entry[3]
                    )
                    for entry in matched_entries
                }
                if len(set(twin_digests.values())) > 1:
                    unresolved_tables[spec.logical_name] = {
                        "reason": "divergent_twins",
                        "message": (
                            f"{spec.logical_name}: twin content digests diverge across mapped columns "
                            f"({', '.join(twin_tables)}); refusing to pick an arbitrary twin."
                        ),
                        "candidate_count": len(candidates),
                        "twin_tables": twin_tables,
                        "row_counts_by_table": row_counts_by_table,
                        "row_counts_consistent": True,
                        "content_consistent": False,
                    }
                    table_statuses[spec.logical_name] = "failed"
                    continue

            # The twin digest includes logical column names. A one-sided anchor
            # miss is divergent data, not a consistent balance change.
            diagnostics: dict[str, Any] = {}
            expected = spec.expected_unmapped_zero_columns
            if spec.optional_value_columns or expected is not None:
                missing = sorted(set(spec.optional_value_columns) - set(canonical_cols))
                if missing:
                    warnings.append(
                        f"{spec.logical_name}: optional columns unavailable (no unique anchor mapping): "
                        + ", ".join(missing)
                    )
                census = {
                    table: _unmapped_column_census(cursor, schemas_by_name[table], columns)
                    for table, columns in columns_by_table.items()
                }
                diagnostics["unavailable_columns"] = missing
                diagnostics["unmapped_column_census"] = census
                if expected is not None and any(
                    len(entry["all_zero"]) != expected or entry["other"] for entry in census.values()
                ):
                    unresolved_tables[spec.logical_name] = {
                        "reason": "mapping_review_required",
                        "message": (
                            f"{spec.logical_name}: mapping review required, expected exactly "
                            f"{expected} unmapped all-zero columns per twin."
                        ),
                        **diagnostics,
                    }
                    table_statuses[spec.logical_name] = "failed"
                    continue

            table_statuses[spec.logical_name] = "resolved"
            resolved_tables[spec.logical_name] = {
                **diagnostics,
                "category": spec.category,
                "canonical_table": canonical_name,
                "twin_tables": twin_tables,
                "twin_count": len(twin_tables),
                "row_count": canonical_rows,
                "row_counts_by_table": row_counts_by_table,
                "row_counts_consistent": row_counts_consistent,
                "content_consistent": True,
                "columns": dict(canonical_cols),
                "column_types": dict(canonical_col_types),
                "columns_by_table": columns_by_table,
                "pk_cols": list(canonical_pk_cols),
                "pk_cols_by_table": pk_cols_by_table,
            }

        # Cross-spec physical table ownership guard: never allow two distinct
        # logical specs to share any matched physical v1_* table.
        phys_owners: dict[str, list[str]] = {}
        for logical_name, info in resolved_tables.items():
            for phys_table in info["twin_tables"]:
                phys_owners.setdefault(phys_table, []).append(logical_name)

        colliding_specs: dict[str, set[str]] = {}
        for phys_table, owners in phys_owners.items():
            if len(owners) > 1:
                for owner in owners:
                    colliding_specs.setdefault(owner, set()).add(phys_table)

        for logical_name in sorted(colliding_specs):
            resolved_tables.pop(logical_name, None)
            shared_phys = sorted(colliding_specs[logical_name])
            other_owners = sorted(
                {
                    owner
                    for phys_table in shared_phys
                    for owner in phys_owners[phys_table]
                    if owner != logical_name
                }
            )
            unresolved_tables[logical_name] = {
                "reason": "physical_table_collision",
                "message": (
                    f"Physical table ownership collision for {logical_name}: "
                    f"{', '.join(shared_phys)} also matched by {', '.join(other_owners)}."
                ),
                "colliding_tables": shared_phys,
                "colliding_specs": other_owners,
            }
            table_statuses[logical_name] = "failed"

        status = "passed" if not unresolved_tables else "failed"
        return {
            "status": status,
            "v1_table_count": len(schemas),
            "resolved_tables": resolved_tables,
            "unresolved_tables": unresolved_tables,
            "table_statuses": table_statuses,
            "warnings": warnings,
        }
    finally:
        connection.set_progress_handler(None, 0)
        connection.close()


def _normalize_categories(categories: Sequence[str] | str | None) -> tuple[str, ...]:
    if categories is None:
        return EXPORT_CATEGORIES
    if isinstance(categories, str):
        raw_items: Sequence[str] = [part for part in categories.split(",")]
    else:
        raw_items = categories
    cleaned: list[str] = []
    for raw in raw_items:
        cat = str(raw).strip().lower()
        if not cat:
            continue
        if cat == "all":
            return EXPORT_CATEGORIES
        if cat not in EXPORT_CATEGORIES:
            raise CdbError(
                "export_config",
                f"Unknown export category '{raw}'. Allowed: {', '.join(EXPORT_CATEGORIES)}.",
            )
        if cat not in cleaned:
            cleaned.append(cat)
    if not cleaned:
        raise CdbError("export_config", "At least one export category must be selected.")
    return tuple(cleaned)


def _normalize_export_format(export_format: str) -> str:
    fmt = str(export_format or "csv").strip().lower()
    if fmt not in EXPORT_FORMATS:
        raise CdbError(
            "export_config",
            f"Unsupported export format '{export_format}'. Allowed: {', '.join(EXPORT_FORMATS)}.",
        )
    return fmt


def _formats_for_mode(export_format: str) -> tuple[str, ...]:
    if export_format == "all":
        return ("csv", "tsv", "json")
    return (export_format,)


def _validate_export_dir(export_dir: Path) -> None:
    _reject_link_components(export_dir)
    if export_dir.exists():
        if _is_reparse_or_symlink(export_dir) or not export_dir.is_dir():
            raise CdbError("export_write", f"Export destination is not a directory: {export_dir}.")
    else:
        export_dir.mkdir(parents=True, exist_ok=True)


def resolve_default_cdb_export_dir(
    default_base_dir: str | Path,
    *,
    categories: Sequence[str] | None = None,
    export_format: str = "csv",
    export_scope: str = "tier1",
    overwrite: bool = False,
) -> Path:
    """Resolve the implicit default CDB export directory.

    When ``overwrite=False`` and the default directory already contains any
    requested category/scope output or a leftover provenance/coverage file,
    returns a clean timestamped ``run_YYYYMMDD_HHMMSS`` subfolder (with a
    suffix counter if needed within the same second).
    """
    base = Path(default_base_dir).expanduser()
    _reject_link_components(base)
    if overwrite or not base.exists():
        return base
    if _is_reparse_or_symlink(base) or not base.is_dir():
        return base

    selected_scope = normalize_export_scope(export_scope)
    formats = _formats_for_mode(_normalize_export_format(export_format))
    target_names: list[str] = [PROVENANCE_FILENAME]
    if selected_scope in {"tier1", "tier1_plus_residual"}:
        selected_categories = _normalize_categories(categories)
        target_names.extend(
            f"{cat}.{fmt}" for cat in selected_categories for fmt in formats
        )
    export_stem = export_stem_for_scope(selected_scope)
    if export_stem is not None:
        target_names.append(COVERAGE_FILENAME)
        target_names.extend(f"{export_stem}.{fmt}" for fmt in formats)

    occupied = any((base / name).exists() for name in target_names)
    if not occupied:
        return base

    stamp = datetime.now().strftime("run_%Y%m%d_%H%M%S")
    candidate = base / stamp
    counter = 1
    while candidate.exists():
        candidate = base / f"{stamp}_{counter:02d}"
        counter += 1
    return candidate


def _load_unit_names(
    cursor: sqlite3.Cursor,
    unit_data_info: Mapping[str, Any] | None,
) -> dict[int, str]:
    if not unit_data_info:
        return {}
    table_name = str(unit_data_info["canonical_table"])
    cols = unit_data_info["columns"]
    uid_col = str(cols["unit_id"])
    uname_col = str(cols["unit_name"])
    unit_names: dict[int, str] = {}
    rows_cursor = cursor.execute(
        f"SELECT {_quote_ident(uid_col)}, {_quote_ident(uname_col)} "
        f"FROM {_quote_ident(table_name)} "
        f"WHERE {_quote_ident(uid_col)} IS NOT NULL"
    )
    while True:
        batch = rows_cursor.fetchmany(500)
        if not batch:
            break
        for unit_id_val, unit_name_val in batch:
            if isinstance(unit_id_val, bool) or not isinstance(unit_id_val, int):
                continue
            if isinstance(unit_name_val, str) and unit_name_val:
                unit_names[unit_id_val] = unit_name_val
    return unit_names


def _promote_staged_outputs(
    staged_promotions: Sequence[
        tuple[Path, Path, os.stat_result, str, str, str, int, str, int]
    ],
    *,
    overwrite: bool,
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Atomically promote staged output files; roll back on mid-loop error."""
    output_files: dict[str, dict[str, Any]] = {}
    newly_promoted: list[Path] = []
    backups: list[tuple[Path, Path]] = []
    cleanup_warnings: list[str] = []
    try:
        for (
            temp_path,
            final_path,
            staged_stat,
            filename,
            fmt,
            category,
            staged_size,
            staged_sha256,
            entry_count,
        ) in staged_promotions:
            had_existing = False
            if overwrite and os.path.lexists(final_path):
                if _is_reparse_or_symlink(final_path) or final_path.is_dir():
                    raise CdbError(
                        "export_write",
                        f"Refusing to overwrite symlink, reparse point, or directory: {final_path}.",
                    )
                fd, bkp_name = tempfile.mkstemp(
                    prefix=f".{final_path.name}.",
                    suffix=".bak",
                    dir=final_path.parent,
                )
                os.close(fd)
                backup_path = Path(bkp_name)
                try:
                    os.replace(final_path, backup_path)
                except Exception:
                    backup_path.unlink(missing_ok=True)
                    raise
                backups.append((backup_path, final_path))
                had_existing = True

            promote_warnings = _atomic_promote(
                temp_path,
                final_path,
                overwrite=overwrite,
                expected_staged_stat=staged_stat,
            )
            cleanup_warnings.extend(promote_warnings)
            if not had_existing:
                newly_promoted.append(final_path)
            output_files[filename] = {
                "path": str(final_path),
                "format": fmt,
                "category": category,
                "size_bytes": staged_size,
                "sha256": staged_sha256,
                "entry_count": entry_count,
            }

        for backup_path, _orig_path in backups:
            try:
                backup_path.unlink(missing_ok=True)
            except OSError as exc:
                cleanup_warnings.append(
                    f"Output promoted, but backup cleanup failed for {backup_path.name}: {exc}"
                )
        return output_files, cleanup_warnings
    except Exception:
        for promoted_path in reversed(newly_promoted):
            try:
                promoted_path.unlink(missing_ok=True)
            except OSError:
                pass
        for backup_path, orig_path in reversed(backups):
            try:
                if os.path.lexists(backup_path):
                    os.replace(backup_path, orig_path)
            except OSError:
                pass
        raise
    finally:
        for item in staged_promotions:
            item[0].unlink(missing_ok=True)


def _stage_categories_from_sqlite(
    sqlite_path: Path,
    export_dir: Path,
    *,
    categories: tuple[str, ...],
    formats: tuple[str, ...],
    anchor_result: Mapping[str, Any],
    anchor_specs: Sequence[TableAnchorSpec],
    limits: ReadLimits,
) -> tuple[
    dict[str, Any],
    list[tuple[Path, Path, os.stat_result, str, str, str, int, str, int]],
]:
    """Stream non-Story entries from canonical ``v1_<hash>`` tables into staged files without promoting."""
    validated_specs = _validate_unique_anchor_specs(anchor_specs, stage="export_config")
    specs_by_name = {spec.logical_name: spec for spec in validated_specs}
    grouped_tables = _group_logical_tables_by_category(validated_specs)
    resolved = anchor_result["resolved_tables"]
    table_statuses = dict(anchor_result.get("table_statuses") or {})

    by_category_counts: dict[str, dict[str, Any]] = {}
    by_table_counts: dict[str, dict[str, Any]] = {}
    total_table_rows = 0
    total_exported_entries = 0

    staged_promotions: list[tuple[Path, Path, os.stat_result, str, str, str, int, str, int]] = []
    # Tuple fields: (staged_path, final_path, staged_stat, filename, fmt, category, size, sha256, entry_count)

    connection, _ticks = _open_readonly_sqlite(sqlite_path, limits)
    try:
        cursor = connection.cursor()
        unit_names = _load_unit_names(cursor, resolved.get("unit_data"))

        for category in categories:
            table_names = grouped_tables.get(category, ())
            if not table_names:
                raise CdbError(
                    "export_config",
                    f"No anchor specs configured for requested category '{category}'.",
                )
            active_tables = [tbl for tbl in table_names if tbl in resolved]
            cat_statuses: list[str] = []
            for missing_tbl in table_names:
                if missing_tbl not in resolved:
                    is_optional = bool(specs_by_name.get(missing_tbl) and specs_by_name[missing_tbl].optional)
                    missing_status = table_statuses.get(
                        missing_tbl,
                        "optional_missing" if is_optional else "failed",
                    )
                    by_table_counts[missing_tbl] = {
                        "category": category,
                        "status": missing_status,
                        "table_rows": 0,
                        "exported_entries": 0,
                        "fields": {},
                    }
                    cat_statuses.append(missing_status)
                else:
                    cat_statuses.append(table_statuses.get(missing_tbl, "resolved"))
            if not active_tables:
                cat_status = "failed" if any(st == "failed" for st in cat_statuses) else "optional_missing"
                by_category_counts[category] = {
                    "status": cat_status,
                    "table_rows": 0,
                    "exported_entries": 0,
                }
                continue

            cat_table_rows = 0
            cat_exported_entries = 0

            with ExitStack() as stack:
                csv_writers: list[csv.DictWriter[str]] = []
                json_streams: list[tuple[Any, list[bool]]] = []
                open_streams: list[Any] = []
                temp_items: list[tuple[Path, Path, str, str]] = []

                for fmt in formats:
                    filename = f"{category}.{fmt}"
                    final_path = export_dir / filename
                    fd, temp_name = tempfile.mkstemp(
                        prefix=f".{filename}.",
                        suffix=".stage",
                        dir=export_dir,
                    )
                    temp_path = Path(temp_name)
                    temp_items.append((temp_path, final_path, filename, fmt))
                    if fmt in {"csv", "tsv"}:
                        stream = stack.enter_context(
                            os.fdopen(fd, "w", encoding="utf-8-sig", newline="")
                        )
                        open_streams.append(stream)
                        writer = csv.DictWriter(
                            stream,
                            fieldnames=CDB_EXPORT_TABLE_FIELDS,
                            delimiter="\t" if fmt == "tsv" else ",",
                            lineterminator="\n",
                            extrasaction="ignore",
                        )
                        writer.writeheader()
                        csv_writers.append(writer)
                    else:
                        stream = stack.enter_context(os.fdopen(fd, "w", encoding="utf-8"))
                        open_streams.append(stream)
                        stream.write("[\n")
                        json_streams.append((stream, [True]))

                try:
                    for logical_table in active_tables:
                        spec = specs_by_name[logical_table]
                        table_info = resolved[logical_table]
                        canonical_table = str(table_info["canonical_table"])
                        col_map = table_info["columns"]
                        row_count = int(table_info["row_count"])
                        cat_table_rows += row_count
                        total_table_rows += row_count

                        key_phys = col_map[spec.key_column]
                        raw_pk_cols = tuple(str(c) for c in (table_info.get("pk_cols") or ()))
                        if not raw_pk_cols:
                            pragma_rows = cursor.execute(
                                f"PRAGMA table_info({_quote_ident(canonical_table)})"
                            ).fetchall()
                            raw_pk_cols = tuple(
                                str(r[1])
                                for r in sorted(
                                    (r for r in pragma_rows if int(r[5] or 0) > 0),
                                    key=lambda r: int(r[5]),
                                )
                            )
                        _canonical_logical_pks, canonical_phys_pks = _canonical_pk_columns(
                            spec, col_map, raw_pk_cols
                        )
                        pk_phys_cols = canonical_phys_pks or (key_phys,)
                        uid_phys = col_map[spec.unit_id_column] if spec.unit_id_column else None
                        field_phys_list = [(field, col_map[field]) for field in spec.export_fields]

                        select_cols: list[str] = []
                        for col_name in (*pk_phys_cols, key_phys):
                            if col_name not in select_cols:
                                select_cols.append(col_name)
                        if uid_phys is not None and uid_phys not in select_cols:
                            select_cols.append(uid_phys)
                        for _field_name, field_phys in field_phys_list:
                            if field_phys not in select_cols:
                                select_cols.append(field_phys)

                        col_index = {name: idx for idx, name in enumerate(select_cols)}
                        order_by_sql = ", ".join(
                            f"{_quote_ident(c)} ASC" for c in pk_phys_cols
                        )
                        query = (
                            f"SELECT {', '.join(_quote_ident(c) for c in select_cols)} "
                            f"FROM {_quote_ident(canonical_table)} "
                            f"ORDER BY {order_by_sql}"
                        )
                        inv_col_map = {phys: logical for logical, phys in col_map.items()}
                        rows_cursor = cursor.execute(query)
                        field_counts = {field: 0 for field in spec.export_fields}
                        table_exported = 0

                        while True:
                            batch = rows_cursor.fetchmany(1000)
                            if not batch:
                                break
                            for row in batch:
                                uid_val: int | None = None
                                if uid_phys is not None:
                                    raw_uid = row[col_index[uid_phys]]
                                    if not isinstance(raw_uid, bool) and isinstance(raw_uid, int):
                                        uid_val = raw_uid
                                resolved_unit_name = unit_names.get(uid_val, "") if uid_val is not None else ""
                                if len(pk_phys_cols) == 1:
                                    pk_val = row[col_index[pk_phys_cols[0]]]
                                    record_key = f"{spec.key_column}={pk_val}"
                                    pk_token = str(pk_val)
                                else:
                                    pk_vals = [row[col_index[c]] for c in pk_phys_cols]
                                    pk_labels = [
                                        inv_col_map.get(c)
                                        or (
                                            spec.pk_columns[i]
                                            if i < len(spec.pk_columns)
                                            else f"pk{i + 1}"
                                        )
                                        for i, c in enumerate(pk_phys_cols)
                                    ]
                                    record_key = ",".join(
                                        f"{lbl}={val}" for lbl, val in zip(pk_labels, pk_vals)
                                    )
                                    pk_token = "|".join(str(val) for val in pk_vals)

                                for field_name, field_phys in field_phys_list:
                                    text_val = row[col_index[field_phys]]
                                    if not isinstance(text_val, str) or text_val == "":
                                        continue
                                    entry = {
                                        "entry_id": f"{logical_table}:{pk_token}:{field_name}",
                                        "category": category,
                                        "source_table": logical_table,
                                        "obfuscated_table": canonical_table,
                                        "record_key": record_key,
                                        "unit_id": uid_val,
                                        "unit_name": resolved_unit_name,
                                        "field": field_name,
                                        "source_text": text_val,
                                        "translation": "",
                                    }
                                    if csv_writers:
                                        safe_row = {
                                            col: (
                                                ""
                                                if entry.get(col) is None
                                                else spreadsheet_safe_cell(entry.get(col, ""))
                                            )
                                            for col in CDB_EXPORT_TABLE_FIELDS
                                        }
                                        for writer in csv_writers:
                                            writer.writerow(safe_row)
                                    for jstream, first_flag in json_streams:
                                        if not first_flag[0]:
                                            jstream.write(",\n")
                                        json.dump(entry, jstream, ensure_ascii=False)
                                        first_flag[0] = False

                                    field_counts[field_name] += 1
                                    table_exported += 1
                                    cat_exported_entries += 1
                                    total_exported_entries += 1

                        by_table_counts[logical_table] = {
                            "category": category,
                            "status": table_statuses.get(logical_table, "resolved"),
                            "table_rows": row_count,
                            "exported_entries": table_exported,
                            "fields": field_counts,
                        }

                    for jstream, _first_flag in json_streams:
                        jstream.write("\n]\n")

                    for stream in open_streams:
                        stream.flush()
                        os.fsync(stream.fileno())
                    stack.close()
                    for temp_path, final_path, filename, fmt in temp_items:
                        staged_size, staged_sha256 = _hash_staged_file(temp_path, limits)
                        staged_stat = temp_path.lstat()
                        staged_promotions.append(
                            (
                                temp_path,
                                final_path,
                                staged_stat,
                                filename,
                                fmt,
                                category,
                                staged_size,
                                staged_sha256,
                                cat_exported_entries,
                            )
                        )
                except Exception:
                    stack.close()
                    for temp_path, _final_path, _filename, _fmt in temp_items:
                        temp_path.unlink(missing_ok=True)
                    raise

            if any(st == "failed" for st in cat_statuses):
                cat_status = "failed"
            elif any(st == "optional_missing" for st in cat_statuses):
                cat_status = "partial"
            else:
                cat_status = "resolved"
            by_category_counts[category] = {
                "status": cat_status,
                "table_rows": cat_table_rows,
                "exported_entries": cat_exported_entries,
            }

        counts_summary = {
            "by_category": by_category_counts,
            "by_table": by_table_counts,
            "total_table_rows": total_table_rows,
            "total_exported_entries": total_exported_entries,
        }
        return counts_summary, staged_promotions
    except Exception:
        for item in staged_promotions:
            item[0].unlink(missing_ok=True)
        raise
    finally:
        connection.set_progress_handler(None, 0)
        connection.close()


def _export_categories_from_sqlite(
    sqlite_path: Path,
    export_dir: Path,
    *,
    categories: tuple[str, ...],
    formats: tuple[str, ...],
    anchor_result: Mapping[str, Any],
    anchor_specs: Sequence[TableAnchorSpec],
    overwrite: bool,
    limits: ReadLimits,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Stage and promote Tier 1 non-Story category exports."""
    counts_summary, staged_promotions = _stage_categories_from_sqlite(
        sqlite_path,
        export_dir,
        categories=categories,
        formats=formats,
        anchor_result=anchor_result,
        anchor_specs=anchor_specs,
        limits=limits,
    )
    output_files, _cleanup_warnings = _promote_staged_outputs(
        staged_promotions, overwrite=overwrite
    )
    return counts_summary, output_files


def export_cdb_nonstory_texts(
    input_path: str | Path,
    export_dir: str | Path,
    *,
    categories: Sequence[str] | None = None,
    export_format: str = "csv",
    export_scope: str = "tier1",
    certificate_path: str | Path | None = None,
    tally_path: str | Path | None = None,
    skip_signature: bool = False,
    output_sqlite_path: str | Path | None = None,
    report_json_path: str | Path | None = None,
    overwrite: bool = False,
    expected_size: int | None = None,
    expected_md5: str | None = None,
    expected_sha256: str | None = None,
    expected_output_sha256: str | None = None,
    anchor_specs: Sequence[TableAnchorSpec] | None = None,
    limits: ReadLimits = ReadLimits(),
) -> dict[str, Any]:
    """Decode (if V3 ``.cdb``) or validate (if ``.sqlite``) and export non-Story texts read-only."""
    active_specs = tuple(DEFAULT_ANCHOR_SPECS if anchor_specs is None else anchor_specs)
    source = Path(input_path).expanduser()
    dest_dir = Path(export_dir).expanduser()
    provenance_path = dest_dir / PROVENANCE_FILENAME

    report: dict[str, Any] = {
        "format": "Kyouka CDB Non-Story Text Export",
        "application_version": __version__,
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "outcome": "failed",
        "exit_code": 1,
        "first_failed_stage": None,
        "message": "",
        "export_dir": str(dest_dir),
        "export_scope": str(export_scope or "tier1"),
        "input": {"path": str(source)},
        "cdb_decryption": {
            "rsa_signature": {"status": "not_reached"},
            "aes_gcm": {"status": "not_reached"},
            "output_sqlite_retained": False,
            "output_sqlite_reused_identical": False,
            "output_sqlite_path": None,
        },
        "sqlite": {},
        "requested_categories": [],
        "export_format": str(export_format or "csv"),
        "category_statuses": {},
        "table_statuses": {},
        "anchor_resolution": {
            "status": "not_reached",
            "resolved_tables": {},
            "unresolved_tables": {},
            "table_statuses": {},
        },
        "exported_row_counts": {
            "by_category": {},
            "by_table": {},
            "total_table_rows": 0,
            "total_exported_entries": 0,
        },
        "output_files": {},
        "warnings": [],
    }

    can_write_provenance = False
    temp_dir_ctx: tempfile.TemporaryDirectory[str] | None = None
    all_staged_promotions: list[
        tuple[Path, Path, os.stat_result, str, str, str, int, str, int]
    ] = []

    try:
        selected_scope = normalize_export_scope(export_scope)
        selected_format = _normalize_export_format(export_format)
        formats = _formats_for_mode(selected_format)
        report["export_scope"] = selected_scope
        report["export_format"] = selected_format

        if selected_scope == "full_jp":
            has_explicit_categories = (
                bool(categories.strip())
                if isinstance(categories, str)
                else (categories is not None and len(categories) > 0)
            )
            if has_explicit_categories:
                raise CdbError(
                    "export_config",
                    "categories cannot be combined with export_scope='full_jp'.",
                )
            selected_categories: tuple[str, ...] = ()
            report["requested_categories"] = []
        else:
            active_specs = _validate_unique_anchor_specs(active_specs, stage="export_config")
            selected_categories = _normalize_categories(categories)
            report["requested_categories"] = list(selected_categories)
            grouped_tables = _group_logical_tables_by_category(active_specs)
            unconfigured_categories = [
                category for category in selected_categories if not grouped_tables.get(category)
            ]
            if unconfigured_categories:
                for category in unconfigured_categories:
                    report["category_statuses"][category] = "failed"
                raise CdbError(
                    "export_config",
                    "No anchor specs configured for requested category(ies): "
                    + ", ".join(unconfigured_categories)
                    + ".",
                )

        _reject_link_components(source)
        _validate_export_dir(dest_dir)
        _validate_output_target(provenance_path, overwrite=overwrite, stage="export_write")
        target_paths: dict[str, Path | None] = {
            "input": source,
            "provenance": provenance_path,
            "output_sqlite": Path(output_sqlite_path).expanduser() if output_sqlite_path is not None else None,
            "report_json": Path(report_json_path).expanduser() if report_json_path is not None else None,
            "certificate": Path(certificate_path).expanduser() if certificate_path is not None else None,
            "tally": Path(tally_path).expanduser() if tally_path is not None else None,
        }
        for cat in selected_categories:
            for fmt in formats:
                out_file = dest_dir / f"{cat}.{fmt}"
                _validate_output_target(out_file, overwrite=overwrite, stage="export_write")
                target_paths[f"export:{cat}.{fmt}"] = out_file

        export_stem = export_stem_for_scope(selected_scope)
        if export_stem is not None:
            coverage_path = dest_dir / COVERAGE_FILENAME
            _validate_output_target(coverage_path, overwrite=overwrite, stage="export_write")
            target_paths["coverage"] = coverage_path
            for fmt in formats:
                full_out = dest_dir / f"{export_stem}.{fmt}"
                _validate_output_target(full_out, overwrite=overwrite, stage="export_write")
                target_paths[f"export:{export_stem}.{fmt}"] = full_out

        _ensure_distinct_paths(target_paths)
        can_write_provenance = True

        src_stat = source.lstat()
        if _is_reparse_or_symlink(source) or not stat.S_ISREG(src_stat.st_mode):
            raise CdbError("input_read", "Input must be a regular non-symlink file.")

        with source.open("rb") as stream:
            prefix = stream.read(len(SQLITE_MAGIC))

        is_sqlite_input = prefix == SQLITE_MAGIC
        report["input"]["type"] = "sqlite" if is_sqlite_input else "cdb"

        if is_sqlite_input:
            if certificate_path is not None or tally_path is not None or skip_signature or output_sqlite_path is not None:
                raise CdbError(
                    "export_config",
                    "Options --cdb-cert, --cdb-tally, --cdb-skip-signature, and --cdb-output apply only to V3 .cdb inputs.",
                )
            exp_md5 = _hash_expected(expected_md5, 32, "Expected manifest MD5")
            exp_sha256 = _hash_expected(expected_sha256, 64, "Expected input SHA-256")
            exp_out_sha256 = _hash_expected(expected_output_sha256, 64, "Expected output SHA-256")
            if expected_size is not None and expected_size < 1:
                raise CdbError("manifest_integrity", "Expected size must be positive.")

            input_size, input_sha256 = _hash_staged_file(source, limits)
            md5_digest = hashlib.md5(usedforsecurity=False)
            with source.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    md5_digest.update(chunk)
            input_md5 = md5_digest.hexdigest()

            report["input"].update({"size_bytes": input_size, "md5": input_md5, "sha256": input_sha256})
            mismatches: list[str] = []
            if expected_size is not None and input_size != expected_size:
                mismatches.append("size")
            if exp_md5 is not None and input_md5 != exp_md5:
                mismatches.append("MD5")
            if exp_sha256 is not None and input_sha256 != exp_sha256:
                mismatches.append("SHA-256")
            if exp_out_sha256 is not None and input_sha256 != exp_out_sha256:
                mismatches.append("output SHA-256")
            if mismatches:
                raise CdbError("manifest_integrity", "Input SQLite identity mismatch: " + ", ".join(mismatches) + ".")

            sqlite_info = validate_obfuscated_sqlite(source, limits)
            report["cdb_decryption"] = {
                "rsa_signature": {"status": "not_applicable"},
                "aes_gcm": {"status": "not_applicable"},
                "output_sqlite_retained": False,
                "output_sqlite_path": None,
            }
            report["sqlite"] = {
                "sha256": input_sha256,
                "size_bytes": input_size,
                "quick_check": sqlite_info["quick_check"],
                "table_count": sqlite_info["table_count"],
                "v1_table_count": sqlite_info["v1_table_count"],
            }
            active_sqlite_path = source
            base_outcome = "complete"
            base_exit_code = 0
            base_message = "SQLite validated and non-Story text export completed."
        else:
            if output_sqlite_path is None:
                temp_dir_ctx = tempfile.TemporaryDirectory(prefix="kyouka-cdb-text-")
                active_sqlite_path = Path(temp_dir_ctx.name) / f"{source.stem}.sqlite"
                cdb_overwrite = False
            else:
                active_sqlite_path = Path(output_sqlite_path).expanduser()
                cdb_overwrite = overwrite

            cdb_report = inspect_cdb_v3(
                source,
                active_sqlite_path,
                certificate_path=certificate_path,
                tally_path=tally_path,
                skip_signature=skip_signature,
                overwrite=cdb_overwrite,
                expected_size=expected_size,
                expected_md5=expected_md5,
                expected_sha256=expected_sha256,
                expected_output_sha256=expected_output_sha256,
                limits=limits,
            )
            if "input" in cdb_report:
                report["input"].update(cdb_report["input"])
            out_info = cdb_report.get("output") or {}
            sqlite_retained = output_sqlite_path is not None and bool(
                out_info.get("promoted") or out_info.get("reused_identical")
            )
            report["cdb_decryption"] = {
                "rsa_signature": cdb_report.get("rsa_signature", {}),
                "aes_gcm": cdb_report.get("aes_gcm", {}),
                "manifest_integrity": (cdb_report.get("stages") or {}).get("manifest_integrity", {}),
                "output_sqlite_sha256": out_info.get("sha256"),
                "output_sqlite_size_bytes": out_info.get("size_bytes"),
                "output_sqlite_retained": sqlite_retained,
                "output_sqlite_reused_identical": bool(out_info.get("reused_identical", False)),
                "output_sqlite_path": str(active_sqlite_path) if sqlite_retained else None,
            }
            if cdb_report.get("warnings"):
                report["warnings"].extend(str(w) for w in cdb_report["warnings"])

            base_outcome = str(cdb_report.get("outcome", "failed"))
            base_exit_code = int(cdb_report.get("exit_code", 1))
            base_message = str(cdb_report.get("message", ""))

            if base_outcome not in {"complete", "partial"}:
                report["outcome"] = base_outcome
                report["exit_code"] = base_exit_code
                report["first_failed_stage"] = cdb_report.get("first_failed_stage")
                report["message"] = base_message
                return report

            sqlite_summary = cdb_report.get("sqlite") or {}
            report["sqlite"] = {
                "sha256": (cdb_report.get("output") or {}).get("sha256"),
                "size_bytes": (cdb_report.get("output") or {}).get("size_bytes"),
                "quick_check": sqlite_summary.get("quick_check"),
                "table_count": sqlite_summary.get("table_count"),
                "v1_table_count": sqlite_summary.get("v1_table_count"),
            }

        counts_summary: dict[str, Any] = {
            "by_category": {},
            "by_table": {},
            "total_table_rows": 0,
            "total_exported_entries": 0,
        }
        excluded_table_columns: dict[str, set[str]] | None = None
        tier1_logical_by_phys: dict[str, str] | None = None
        tier1_subtraction_summary: dict[str, Any] | None = None

        if selected_scope == "full_jp":
            report["anchor_resolution"] = {
                "status": "skipped_by_scope",
                "v1_table_count": report.get("sqlite", {}).get("v1_table_count", 0),
                "resolved_tables": {},
                "unresolved_tables": {},
                "table_statuses": {},
            }
        else:
            specs_by_name = {spec.logical_name: spec for spec in active_specs}
            grouped_tables = _group_logical_tables_by_category(active_specs)
            required_logical_tables = [
                tbl
                for category in selected_categories
                for tbl in grouped_tables.get(category, ())
                if not specs_by_name[tbl].optional
            ]
            required_logical_set = set(required_logical_tables)
            anchor_result = resolve_cdb_anchor_map(
                active_sqlite_path,
                categories=selected_categories,
                required_tables=required_logical_tables,
                anchor_specs=active_specs,
                limits=limits,
            )
            table_statuses = dict(anchor_result.get("table_statuses") or {})
            category_statuses: dict[str, str] = {}
            for category in selected_categories:
                cat_tables = grouped_tables.get(category, ())
                cat_tbl_statuses = [
                    table_statuses.get(
                        tbl,
                        "optional_missing" if tbl not in required_logical_set else "failed",
                    )
                    for tbl in cat_tables
                ]
                if any(st == "failed" for st in cat_tbl_statuses):
                    category_statuses[category] = "failed"
                elif any(st == "resolved" for st in cat_tbl_statuses):
                    if any(st == "optional_missing" for st in cat_tbl_statuses):
                        category_statuses[category] = "partial"
                    else:
                        category_statuses[category] = "resolved"
                else:
                    category_statuses[category] = "optional_missing"

            report["table_statuses"] = table_statuses
            report["category_statuses"] = category_statuses
            report["anchor_resolution"] = {
                "status": anchor_result["status"],
                "v1_table_count": anchor_result["v1_table_count"],
                "resolved_tables": anchor_result["resolved_tables"],
                "unresolved_tables": anchor_result["unresolved_tables"],
                "table_statuses": table_statuses,
            }
            if anchor_result.get("warnings"):
                report["warnings"].extend(anchor_result["warnings"])

            if anchor_result["status"] != "passed":
                unresolved_names = ", ".join(sorted(anchor_result["unresolved_tables"].keys()))
                report["outcome"] = "failed"
                report["exit_code"] = 1
                report["first_failed_stage"] = "anchor_resolution"
                report["message"] = f"Failed to resolve obfuscated table(s): {unresolved_names}."
                return report

            counts_summary, tier1_staged = _stage_categories_from_sqlite(
                active_sqlite_path,
                dest_dir,
                categories=selected_categories,
                formats=formats,
                anchor_result=anchor_result,
                anchor_specs=active_specs,
                limits=limits,
            )
            all_staged_promotions.extend(tier1_staged)

            if selected_scope == "tier1_plus_residual":
                excluded_table_columns = {}
                tier1_logical_by_phys = {}
                exported_pair_count = 0
                resolved_tables = anchor_result.get("resolved_tables") or {}
                for logical_name, tbl_info in resolved_tables.items():
                    spec = specs_by_name.get(logical_name)
                    cols_by_tbl = tbl_info.get("columns_by_table") or {}
                    for phys_tbl in tbl_info.get("twin_tables") or ():
                        tier1_logical_by_phys[str(phys_tbl)] = logical_name
                    if spec is None or not spec.export_fields or spec.category not in selected_categories:
                        continue
                    for phys_tbl, phys_col_map in cols_by_tbl.items():
                        target_set = excluded_table_columns.setdefault(str(phys_tbl), set())
                        for field_name in spec.export_fields:
                            phys_col = phys_col_map.get(field_name)
                            if phys_col:
                                if str(phys_col) not in target_set:
                                    exported_pair_count += 1
                                target_set.add(str(phys_col))
                tier1_subtraction_summary = {
                    "enabled": True,
                    "requested_categories": list(selected_categories),
                    "tier1_resolved_logical_tables": len(resolved_tables),
                    "tier1_exported_physical_table_columns": exported_pair_count,
                }

        full_summary: dict[str, Any] | None = None
        full_warnings: list[str] = []
        if selected_scope in {"tier1_plus_residual", "full_jp"}:
            tier2_staged, full_summary, _coverage_report, full_warnings = stage_cdb_jp_texts(
                active_sqlite_path,
                dest_dir,
                export_scope=selected_scope,
                formats=formats,
                limits=limits,
                input_meta=report.get("input"),
                sqlite_meta=report.get("sqlite"),
                excluded_table_columns=excluded_table_columns,
                tier1_logical_by_phys=tier1_logical_by_phys,
                tier1_subtraction_summary=tier1_subtraction_summary,
            )
            all_staged_promotions.extend(tier2_staged)
            tier1_entries = int(counts_summary.get("total_exported_entries", 0) or 0)
            full_entries = int(full_summary.get("jp_cells_exported", 0) or 0)
            counts_summary["tier1_exported_entries"] = tier1_entries
            counts_summary["full_jp_exported_entries"] = full_entries
            counts_summary["total_exported_entries"] = tier1_entries + full_entries

        output_files, promo_warnings = _promote_staged_outputs(
            all_staged_promotions, overwrite=overwrite
        )
        all_staged_promotions.clear()
        if full_summary is not None:
            report["full_jp_extract"] = _sanitize_no_jp(full_summary)
            report["coverage_report_path"] = str(dest_dir / COVERAGE_FILENAME)
            if full_warnings:
                report["warnings"].extend(_sanitize_no_jp(full_warnings))
        if promo_warnings:
            report["warnings"].extend(_sanitize_no_jp(promo_warnings))
        report["exported_row_counts"] = counts_summary
        report["output_files"] = output_files
        report["outcome"] = base_outcome
        report["exit_code"] = base_exit_code
        report["message"] = base_message
        return report

    except CdbError as exc:
        report["outcome"] = "unsupported" if exc.code == "unsupported" else "failed"
        report["exit_code"] = 3 if exc.code == "unsupported" else 1
        report["first_failed_stage"] = report.get("first_failed_stage") or exc.stage
        report["message"] = str(exc)
        return report
    except Exception as exc:
        report["outcome"] = "failed"
        report["exit_code"] = 1
        report["first_failed_stage"] = report.get("first_failed_stage") or "internal"
        report["message"] = f"{type(exc).__name__}: {exc}"
        return report
    finally:
        for item in all_staged_promotions:
            item[0].unlink(missing_ok=True)
        if temp_dir_ctx is not None:
            temp_dir_ctx.cleanup()
        if can_write_provenance:
            try:
                report["warnings"] = _sanitize_no_jp(report.get("warnings") or [])
                report["provenance_path"] = str(provenance_path)
                _write_json_atomic(provenance_path, report, overwrite=overwrite)
            except Exception as exc:
                report.pop("provenance_path", None)
                err_msg = f"{type(exc).__name__}: {exc}"
                report["provenance_write_error"] = err_msg
                report["warnings"].append(f"Provenance JSON could not be saved: {err_msg}")


def format_cdb_export_summary(report: Mapping[str, Any]) -> str:
    """Format a concise human-readable summary of a CDB non-Story text export run."""
    lines = [
        f"Outcome: {str(report.get('outcome', 'failed')).upper()} (exit {report.get('exit_code', 1)})",
        f"Input ({report.get('input', {}).get('type', 'unknown')}): {report.get('input', {}).get('path', '')}",
    ]
    if report.get("input", {}).get("sha256"):
        lines.append(f"Input SHA-256: {report['input']['sha256']}")
    cdb_dec = report.get("cdb_decryption") or {}
    if cdb_dec.get("rsa_signature", {}).get("status") not in (None, "not_applicable", "not_reached"):
        lines.append(f"CDB RSA: {cdb_dec['rsa_signature'].get('status')}")
    if cdb_dec.get("aes_gcm", {}).get("status") not in (None, "not_applicable", "not_reached"):
        lines.append(f"CDB AES-GCM: {cdb_dec['aes_gcm'].get('status')}")
    sqlite_info = report.get("sqlite") or {}
    if sqlite_info.get("sha256"):
        lines.append(
            f"SQLite SHA-256: {sqlite_info['sha256']} "
            f"(v1 tables: {sqlite_info.get('v1_table_count', 0)})"
        )
    counts = report.get("exported_row_counts") or {}
    by_cat = counts.get("by_category") or {}
    cat_statuses = report.get("category_statuses") or {}
    if by_cat:
        lines.append("Exported categories:")
        for cat, cat_counts in by_cat.items():
            status = cat_statuses.get(cat) or cat_counts.get("status")
            status_note = f" [{status}]" if status and status != "resolved" else ""
            lines.append(
                f"  - {cat}{status_note}: {cat_counts.get('table_rows', 0):,} table rows -> "
                f"{cat_counts.get('exported_entries', 0):,} exported entries"
            )
    if report.get("export_scope") and report.get("export_scope") != "tier1":
        lines.append(f"Export scope: {report['export_scope']}")
    full_jp = report.get("full_jp_extract") or {}
    if full_jp:
        label = "All JP (anchor-free)" if full_jp.get("export_scope") == "full_jp" else "Residual JP (M-04B)"
        lines.append(
            f"{label}: {int(full_jp.get('canonical_tables_exported', 0)):,} tables, "
            f"{int(full_jp.get('jp_columns_exported', 0)):,} cols, "
            f"{int(full_jp.get('jp_cells_exported', 0)):,} entries "
            f"({int(full_jp.get('unique_jp_strings_by_sha256', 0)):,} unique)"
        )
        anomalies = []
        if int(full_jp.get("singleton_count", 0) or 0):
            anomalies.append(f"singletons={int(full_jp['singleton_count'])}")
        if int(full_jp.get("divergent_count", 0) or 0):
            anomalies.append(f"divergent={int(full_jp['divergent_count'])}")
        if int(full_jp.get("ambiguous_count", 0) or 0):
            anomalies.append(f"ambiguous={int(full_jp['ambiguous_count'])}")
        if int(full_jp.get("unexpected_jp_table_count", 0) or 0):
            anomalies.append(f"unexpected={int(full_jp['unexpected_jp_table_count'])}")
        if anomalies:
            lines.append("  Anomalies (exported in full): " + ", ".join(anomalies))
    if report.get("export_dir"):
        lines.append(f"Export dir: {report['export_dir']}")
    if report.get("coverage_report_path"):
        lines.append(f"Coverage JSON: {report['coverage_report_path']}")
    if cdb_dec.get("output_sqlite_path"):
        reused_note = " (reused identical SHA-256)" if cdb_dec.get("output_sqlite_reused_identical") else ""
        lines.append(f"SQLite output: {cdb_dec['output_sqlite_path']}{reused_note}")
    if report.get("provenance_path"):
        lines.append(f"Provenance JSON: {report['provenance_path']}")
    warnings = report.get("warnings") or []
    if warnings:
        lines.append(f"Warnings ({len(warnings)}):")
        for warning in warnings[:10]:
            lines.append(f"  - {warning}")
    if report.get("message"):
        lines.append(f"Message: {report['message']}")
    return "\n".join(lines)


def _pairs(items: Sequence[tuple[int, str]]) -> tuple[AnchorDigestPair, ...]:
    return tuple(AnchorDigestPair(int(k), h) for k, h in items)


def _build_master_adapter_anchor_specs() -> tuple[TableAnchorSpec, ...]:
    """Return extended zero-JP anchor specs required by Master DB consumers.

    Builds upon the 21-table ``_PHASE_C2_C3_ANCHOR_SPECS`` registry (decoupled
    from ``OPTION_A_ANCHOR_SPECS`` so ``master_cdb_derived.db`` stays lean at 34
    tables and avoids duplicating ``caravan_navi_comment``), adding integer/real
    column anchors (``prefab_id``, ``motion_type``, ``action_1``, PK columns of
    ``room_unit_comments``, etc.) plus the remaining required/optional
    ``METADATA_GROUPS`` tables.
    """
    extra_value_anchors: dict[str, dict[tuple[str, str], tuple[AnchorDigestPair, ...]]] = {
        "unit_data": {
            ("unit_id", "kana"): _pairs([
                (100101, "dd907d4bd03716cff8c3bd166fe20eb56dd6b955e833fbda53f984d10d25d031"),
                (100201, "eff27386a5dfaf0260164a49e9649b6b2d60a0838853da36ecb1895157c2d1d4"),
                (100301, "751f413e39d904b8887a1512b74c1c723be71cb2fa5513d457e682e5dae9615a"),
            ]),
            ("unit_id", "comment"): _pairs([
                (100101, "f5b95f39877278452e60c252892c4c8f9a11c47d8aa7d6cb8cad154577a271bb"),
                (100201, "113e45bab5350cf2d2b5d386949c7e1653307008c691fc958acf6d7fe27631c8"),
                (100301, "a15f1fe99cf21de307a538e0d43bb1a558595b757cf072d183c6f0388cbfca8d"),
            ]),
            ("unit_id", "prefab_id"): _pairs([
                (905012, "861f4004ed7a29e609e0ba6e1cdbc975a288352da0c31ab477773d5db0181f44"),
                (100101, "481e7119501d64ab238adc300d2e875448427a3c43ddc40ea8fb5f8a29214e2f"),
                (100201, "918ec36981ac5dcaeba61aa396e5c15c7d97550edfdc3fae12ba3318978d82ab"),
            ]),
            ("unit_id", "prefab_id_battle"): _pairs([
                (115801, "72f23c8f933e619fdd60683dae22552fbbdfa16e3951d3a967c3873faccb1332"),
                (100101, "f7d8dd4c16f63e5ad6b06836c49b706d94c8b2129194c345ed4456d507049d57"),
                (100201, "7dd61ae714ddffdb85ef6376bfc43c7016f4dadb3ceedd44f0cad34731580f9c"),
            ]),
            ("unit_id", "motion_type"): _pairs([
                (100801, "d9e51e077e0824f53e981ea8a4035bcbec86155ef55df83db80b26922b80fc6d"),
                (100101, "ab8d3f25e5cd9549747e5bf5db2c71b73805e70746498499af0bd035cc541207"),
                (100201, "957b85d6024c06897d6e1632590c74c3c806e7285d64476af16dea1599a49c69"),
            ]),
            ("unit_id", "rarity"): _pairs([
                (100201, "db95c651c2c5fc2e52af3e8941970d86dce40aa936a8caa2e519bf44147ca9ad"),
                (100101, "ab8d3f25e5cd9549747e5bf5db2c71b73805e70746498499af0bd035cc541207"),
                (100301, "2d7d5b5bba8e6a4c742e71f1d49a610274d34eaf080fbf31f54b141ee4c91706"),
            ]),
            ("unit_id", "guild_id"): _pairs([
                (100101, "cca935b203361db3e27e7f53ea0b7e0210de048eb451227aeb222d5c90c85408"),
                (100201, "957b85d6024c06897d6e1632590c74c3c806e7285d64476af16dea1599a49c69"),
                (100301, "1be877dc4f3cec00d9a935276877664cedf9e19abe06d3aab01dd0212ab47a0c"),
            ]),
            ("unit_id", "atk_type"): _pairs([
                (100201, "ee30c0e6d9a90723d04550181c89006c415f40b9137bb9ba1b87adf8364b077b"),
                (100101, "ab8d3f25e5cd9549747e5bf5db2c71b73805e70746498499af0bd035cc541207"),
                (100301, "2d7d5b5bba8e6a4c742e71f1d49a610274d34eaf080fbf31f54b141ee4c91706"),
            ]),
            ("unit_id", "search_area_width"): _pairs([
                (100101, "9a28c8970866291196f10d60288542145685fc46a98d9e7cf34a58dbb0bf7cb5"),
                (100201, "da33a7d713926e32a723680c9db44ebc552c4960b11e9c767ac03854e02ef182"),
                (100301, "488c33b833823f41bb2bac2930fa5a5b0dce1461c692e460f41df5ea91b662a3"),
            ]),
            ("unit_id", "move_speed"): _pairs([
                (100101, "29d26a5620ef40d6d9c7d7c336d16502517673cac6639510f0c0329206f37a69"),
                (100201, "d9bde912e469e46c698286df7efc69c2c46736b7a3aa4599d03327a155b0a8a1"),
                (100301, "6def3db40b77ab6e603887d8a89bc4d294989011a06f7cc62595e494f9e00069"),
            ]),
        },
        "unit_enemy_data": {
            ("unit_id", "prefab_id"): _pairs([
                (200101, "d81d819db5ec30de5d25307525ba66ac85f1e9a4bfc2632c32f9493b2b1756e8"),
                (200100, "7b0e1166e31cc9bf0d343853b02d90ad67d9ec3343bc5405f9ce3691bf2253b6"),
                (200200, "7e201f4f4d50e715fdecf92433b574d531e4bde14876966423ba08ce7eba0ade"),
            ]),
            ("unit_id", "motion_type"): _pairs([
                (600802, "acfc4fb714968eeea2937ef998485440445515c4274ba3e6c6f74e31048c8268"),
                (600101, "ed4da7bd4e940709eed127ebf4203333d8066f46e4608534e07b121830f3a9f2"),
                (600201, "62ff4295df1973bcf2cc8e85e95a77ea80e6f45d8233b6e4203d6b5e1440de24"),
            ]),
            ("unit_id", "atk_type"): _pairs([
                (200100, "be12be48ab9dcad372ab5491ae60567b778ebeb05258348ee13c2982eee9d502"),
                (200101, "e884f3a1af6d564e3c35178dd2ac4a97476061c7dc2645173a240a023412d1d2"),
                (200200, "2cbb4139a5b8810664184d5b0c9002c876868f06d65c82ce6c9f9c86487af089"),
            ]),
            ("unit_id", "search_area_width"): _pairs([
                (200100, "3519c0c14d58320379bfdbe4b88ea3d296ab492230eff0a0ec0942217142836e"),
                (200101, "8c769d44f16fdf531adeaa9aceb9d664c54bc6410cc130629dccffdbd07f86f4"),
                (200200, "dd64291896707aa74b02a5eee356f07ab1754d7f5b3c1812c1239da5aed51921"),
            ]),
            ("unit_id", "move_speed"): _pairs([
                (200100, "8142bdc32b74d31bd18c5fad254bb2d4231ddcc4465843ae81f5520fb3c610db"),
                (200101, "a9c91cc2bd3ef9ceda2179dcde1fb13bebf5aa6531e7774cf195b78d6eb20aa7"),
                (200200, "f9dc8560694f8601c36e62110af0ee7734c8f1dd86029845c89e1c18a6f203fd"),
            ]),
        },
        "unit_comments": {
            ("id", "target_unit_id"): _pairs([
                (1807001, "8685c5230fa2b12263bca190c93f2e78cb4b8dc44f8716304c2166e548b61a29"),
                (1807002, "b32e3974b3b4914c22971d73e4a435de33d4a617a7b62911ab4eaaad6a02f767"),
                (1807003, "74fd5b8a17e3b4376f2d7c899de29a2c753b2f281573d67e649870ad104b59fa"),
            ]),
            ("id", "voice_id"): _pairs([
                (1001003, "014ba9f3b5de2935deb1a839bcb7804cdc20ed3af3a176aad3ca33bba9968f06"),
                (1001001, "721fea82270cd6bba838adeba794310d534bb450ade63d9a6a8a014f8ef8696b"),
                (1001002, "9b4d49a1bbeb65f9de88164bd440f56b4bce61ec013a50d5a46a14c849712027"),
            ]),
            ("id", "use_type"): _pairs([
                (1001004, "b7811830b79d00f97b566c747c81a0c11c1f558647e7465f80d00a6bd8e4bbf5"),
                (1001001, "721fea82270cd6bba838adeba794310d534bb450ade63d9a6a8a014f8ef8696b"),
                (1001002, "d87a17c42c05a9f847dfcd5a16bd4e9fea2e792ea2f62827e3eb8c5f693409f9"),
            ]),
        },
        "room_unit_comments": {
            ("id", "voice_id"): _pairs([
                (6, "68ad0cf4d43d7cac0996020fc02b59e8315b8a1b2a13f789fac2f8e7e003c1cc"),
                (1, "3f22d6d875f4e1635c6b9f02ac6ef85c76fa33ca7a7593ea6bed1ef2c9997414"),
                (2, "48e0d1fa9385dc6a9d4bdd8f871c84ee3836c335a763932147ef153cf0c171ab"),
            ]),
            ("id", "time"): _pairs([
                (16, "49cc6a4a4643be47c86b5c43059fbea570674d6eda5f37079e16c43aae83fd6c"),
                (1, "c992a9ba7861b96e418a7db8aaafefd1504fc782b50169879f066cb14622a2c5"),
                (14, "cef08ea8c319b0be707fccdba5a579076f7a1d905afad515b00e40f54f5d0e02"),
            ]),
            ("id", "trigger"): _pairs([
                (8, "a9e264cb4c953f958e10a18334af28d3229562f48c1ec33c0a5f94df26dcb5d9"),
                (1, "3f22d6d875f4e1635c6b9f02ac6ef85c76fa33ca7a7593ea6bed1ef2c9997414"),
                (2, "ab8acbe9b03fadaf050f68d7ca94737fff7eed9c76bc50c5d53f9ee0ff779beb"),
            ]),
            ("id", "face_id"): _pairs([
                (12, "d7867d609163776fa7b9d221703e832c46d97d2d0c2e2b9c9dd59a2322300fde"),
                (1, "3f22d6d875f4e1635c6b9f02ac6ef85c76fa33ca7a7593ea6bed1ef2c9997414"),
                (2, "ab8acbe9b03fadaf050f68d7ca94737fff7eed9c76bc50c5d53f9ee0ff779beb"),
            ]),
        },
        "skill_data": {
            ("skill_id", "action_1"): _pairs([
                (1001001, "94ca6f16fb2c4ef6134b11ae23c533673f4f53810ff4e13372eac34dc0185642"),
                (1001002, "e3e891ed6c4c6cb7b7ff5097f9048fb7abb7fb2dcefae743b3ee04b2fa87a524"),
                (1001003, "1afef988fa2ee3fbda83185a0d93c09ba6a4475514804bed63497f1ec5310be2"),
            ]),
            ("skill_id", "action_2"): _pairs([
                (1001003, "2b0fca4bb44b81b3309c9cd43028e2501835cf865a622b16a36c4da48940ce06"),
                (1001001, "c10d67f2dfc49aea98856d3671e389ceece06f2aeed33c7ebc928dc732003744"),
                (1001011, "2c6f4fd03f8d0000735b3cb1e31c0683a3f3ebe7a8387df1426249992dc59a97"),
            ]),
            ("skill_id", "action_3"): _pairs([
                (1001001, "5eada89d318a7690e0a193bb4100e07ce1cb134d385b0ccab5144ebf710a1dda"),
                (1001003, "5ddc871cd190a01eed2f18bf94a6e914035a9a3897a02f93c8098e81cf6986d5"),
                (1001022, "b82112899034d1581a1644e4eecd7373cd759db543be3c191127fdbf588b7fc6"),
            ]),
            ("skill_id", "action_4"): _pairs([
                (1001003, "28fee811096df620197cc2af5dc44d4f9a1f8bc721fa3bcf5d7bac82d6cbced5"),
                (1001022, "12a0a2ed1b533385d7681f8e8ccea0484fbef381871a507c13065a51ac0d73dd"),
                (1002003, "1da6e67e97d94f3c2c42cdc6acaf7c2a57f7b7ddcae54195b328b8fdb4481e73"),
            ]),
            ("skill_id", "action_5"): _pairs([
                (1001022, "f6f1ba3b7dfc9fc19822494443307b26a45380350dde2c590b605d9ad5d15aea"),
                (1002003, "af07bc7c26d927339a1f11390d7a8476a59682499556456ade33092ab4e6c933"),
                (1002011, "96fb3ba428162137d404f862e44fd97f48814a51394d07372372db579079f313"),
            ]),
            ("skill_id", "depend_action_1"): _pairs([
                (1308002, "e6ef735c9554e87c75dccd19999d953fc681c4cfab8fac3485dd38aa3b909834"),
                (1272003, "1428b8a81ec1dbe4656d0e48411275df56a5b8a3306525c1764449025887b062"),
                (1308003, "e65ba665ad7c609587fd4da2cbbd2381252605ba6e873629dfed8938d1095aac"),
            ]),
            ("skill_id", "depend_action_2"): _pairs([
                (1051022, "4810b258ca2a5d70a38a2f9338c86c3ac0178dbf3d5525072aac234b1ea6b93f"),
                (1001001, "c10d67f2dfc49aea98856d3671e389ceece06f2aeed33c7ebc928dc732003744"),
                (1002012, "9c9bce89a9501f88124a1bcb60beb2a9e6a4b3b6b8e78523e1ac78e7e4521ad5"),
            ]),
            ("skill_id", "skill_type"): _pairs([
                (1002001, "6f9a2ad02363134939a4698418ac752f463e78abadc2c2a8a55c3c7abd1b3aa8"),
                (1002002, "ebf1f50a4fe53038f233af2b7db0368aaf3578f25c460c9e150135d1283ad31e"),
                (1002003, "41a3db503bdd821c173c428b4c8f5028baf39561b6b5dc0ecc4e1063303a118e"),
            ]),
            ("skill_id", "skill_cast_time"): _pairs([
                (1001002, "254d65c4247467ad108e6c6b48764a66adcebb031bc089da822e28001dc4c397"),
                (1001003, "9f216d2951a75a388ff4a3d34ffec5cd67a393c2e6f3c3f7353b35062a4c112f"),
                (1001012, "55663130fa7813103e9dd20caa64aae511cb67dedf80468212453cc01ca56260"),
            ]),
            ("skill_id", "icon_type"): _pairs([
                (1001001, "25726fae762a8770ecea360446fd6bc2dae11b28c959bdb01414a8cb10120d52"),
                (1001002, "2f1a5aae35b67390d7f68e86b5fc98accb3dd20f6516132aa600e5a4f9b336e7"),
                (1001003, "74fb279a272b09b9fe68d903dc12274e113d7cfe5849321067b1902e7060a0d1"),
            ]),
            ("skill_id", "skill_area_width"): _pairs([
                (1009003, "46359e942b0154181426bb68d97a3147935a8ec195c71114f1e554909c6a5ca7"),
                (1052002, "432f1d06a5a91bc47ae7eecd4cfbdeca16ce68dbfa72211fd11913bcdc1ed981"),
                (1052012, "383c9792000bfd10c44d16f7d87f91add3f365438dbb1123b701a5d00531d46f"),
            ]),
            ("skill_id", "boss_ub_cool_time"): _pairs([
                (3127001, "c7e22fd9e0801550e10be560ac52c88074ad6808f5a7023a820b324e1c6fb98a"),
                (3217001, "0182adf0154a57b35ab7b68f04025077807f460336583496e2874f2264892e13"),
                (3217031, "65e4875d96d819ca2a8336edf62c1cf61e67f5cc8584f67f602ab4193c598f7a"),
            ]),
        },
        "skill_action": {
            ("action_id", "action_type"): _pairs([
                (100100303, "fd866dc1ed33bd1a24c9ddbccbb613e30592929a714e2bb1d4fbd6887dd603d3"),
                (100100101, "2270db52c3ff073b37a1c1615d45ab6543a144d9de6a6e53b29570d5fd90a07e"),
                (100100102, "05bd3e8825fb8ddfe34f75895bb1cd93067335bef1e5dc7a1db98bd31df46ad2"),
            ]),
            ("action_id", "class_id"): _pairs([
                (100201105, "5870ee3b446ea86d8ad4c3bdc45982b6c836df42c004b80d461706cd952e10b3"),
                (100100101, "2270db52c3ff073b37a1c1615d45ab6543a144d9de6a6e53b29570d5fd90a07e"),
                (100100102, "558aed3d842a3dc9f009dad7e66f01620d88c6390fdb3119348ac3de6a54061a"),
            ]),
            ("action_id", "action_detail_1"): _pairs([
                (100100303, "1b186b320d79fffde32b13e80c174ab28fffb16b1e5cf3ee5385a2a41a98e836"),
                (100100101, "2270db52c3ff073b37a1c1615d45ab6543a144d9de6a6e53b29570d5fd90a07e"),
                (100100102, "05bd3e8825fb8ddfe34f75895bb1cd93067335bef1e5dc7a1db98bd31df46ad2"),
            ]),
            ("action_id", "action_detail_2"): _pairs([
                (100200304, "39af4eaef5aeaf5f909ad9b4cd71dae5ed29d8a13232eda96e0c5fce7012a429"),
                (100100301, "4cb9ba3927c72286ab9f9e8c0c11dc7391de02c2972f6089836514f4397a6fa4"),
                (100200301, "2f7397904bcc463c53b9c21c3ae75b75c208d1dcdc730fa7a62b1703edb7132e"),
            ]),
            ("action_id", "action_detail_3"): _pairs([
                (100100303, "1bcc25a047e0b494e7d71b4b12270e44417b82c310e721e13de9bba14351735c"),
                (100102203, "654c0a0078d985bdd15cc341ad8667f72137bdda5a4b32487bba8c999f3335e8"),
                (100102206, "772aa9c6873ac08dda0e86a1cb55b122d46fa38759989afa52139e7d6e6e6c6b"),
            ]),
            ("action_id", "action_value_1"): _pairs([
                (100100102, "9859461c7d4e71ad3d58dd3b75a5b53199eaabc0b89a2e21a8f6e9d8ff5daf7d"),
                (100100101, "ccb574c4b70d9ef98129f6b89a2e1f95622b4417731a2eee19e127ce9694c6e3"),
                (100100103, "c0b0ee2f26b3014fa867278e6fac599d58f0d36d9d03f239008c114390eaab7e"),
            ]),
            ("action_id", "action_value_2"): _pairs([
                (100100303, "0ce04ffb3e2d95b8f043130a2578dd88c921e42bf447004be734725fb50b8f5e"),
                (100100101, "ccb574c4b70d9ef98129f6b89a2e1f95622b4417731a2eee19e127ce9694c6e3"),
                (100100103, "c0b0ee2f26b3014fa867278e6fac599d58f0d36d9d03f239008c114390eaab7e"),
            ]),
            ("action_id", "action_value_3"): _pairs([
                (100100101, "45acfc454e412db1f487911ccbe0c5ddf307f8a00081adf5bac2f788a7b926e6"),
                (100100102, "0fdb130838f13807c8457b375a2e8a00fa2c377d7255c73fd3894149bbf423df"),
                (100100103, "b40b6105a23b01f5608f235b0ae69d2966ec87b4a6419afefb065003f755faba"),
            ]),
            ("action_id", "target_assignment"): _pairs([
                (100100301, "dcef8392ef5f25afa0a860448b4395910d4877c9359fd18000400a6c0f53051b"),
                (100100101, "2270db52c3ff073b37a1c1615d45ab6543a144d9de6a6e53b29570d5fd90a07e"),
                (100100102, "558aed3d842a3dc9f009dad7e66f01620d88c6390fdb3119348ac3de6a54061a"),
            ]),
            ("action_id", "target_area"): _pairs([
                (100102205, "d1285534da3892c9f80c03bbdf227d75e4948f5ba08bd579d6b2347905610a9e"),
                (100100101, "2270db52c3ff073b37a1c1615d45ab6543a144d9de6a6e53b29570d5fd90a07e"),
                (100100102, "558aed3d842a3dc9f009dad7e66f01620d88c6390fdb3119348ac3de6a54061a"),
            ]),
            ("action_id", "target_range"): _pairs([
                (100100101, "d1b3fd03b9dd8fd8b5c80dcc3c70d8473a12ed0530fe3347f184a4a24fa733fc"),
                (100100102, "ba6f5c7cad3ea231de0e54b08983db2c241873b4fcc7aa34932ed6201d254aae"),
                (100100103, "23b3893ffb6f3a17815082ad7b16ef42217e67461f506017e95857f22fc7dff4"),
            ]),
            ("action_id", "target_type"): _pairs([
                (100100101, "aa57ef949d15b1fabce271aa7e8da6438245456628979204fe78683fb2c20556"),
                (100100102, "05bd3e8825fb8ddfe34f75895bb1cd93067335bef1e5dc7a1db98bd31df46ad2"),
                (100100103, "e49c6cce87c524e69030bd98191e1dc12d5e84f659782a1524c8733393b0837c"),
            ]),
            ("action_id", "target_number"): _pairs([
                (100500102, "3e909937e87c76e339f21c82e32b2543c33fdf13e0d2c2e8d0fcfc5449d251b0"),
                (100400101, "9d1f3f3e6c1aa5ab7c8e3033eed259d6e8e6a907c5770226f4c9ab44002c0a9e"),
                (100400201, "9f42bad603057e087aa5cc8dba61d2eb05896fc823f3ce3a0c51c8efa4ffb115"),
            ]),
            ("action_id", "target_count"): _pairs([
                (100100102, "b7b77b6855ef94553f2ce702c0ed9e03a295804b125b7031d5fb90e92781cb9d"),
                (100100101, "2270db52c3ff073b37a1c1615d45ab6543a144d9de6a6e53b29570d5fd90a07e"),
                (100100103, "05d1df54b0367e07039d08e3c84dfa4c7378f193c8fb37f40330d08b370b0233"),
            ]),
        },
    }

    sparse_skills = {
        "skill_data": SKILL_DATA_ANCHORS,
        "skill_action": SKILL_ACTION_ANCHORS,
    }
    enriched: list[TableAnchorSpec] = []
    for spec in _PHASE_C2_C3_ANCHOR_SPECS:
        extras = extra_value_anchors.get(spec.logical_name)
        if spec.logical_name in sparse_skills:
            sparse = sparse_skills[spec.logical_name]
            enriched.append(
                replace(
                    spec,
                    value_column_anchors={
                        **extra_value_anchors[spec.logical_name],
                        **{(spec.key_column, name): _pairs(rows) for name, rows in sparse.items()},
                    },
                    optional_value_columns=tuple(sparse),
                    require_twins=True,
                )
            )
        elif spec.logical_name == "unit_data":
            enriched.append(
                replace(spec, optional=False, value_column_anchors=extras or {})
            )
        elif extras is not None:
            enriched.append(replace(spec, value_column_anchors=extras))
        else:
            enriched.append(spec)

    additional: tuple[TableAnchorSpec, ...] = (
        TableAnchorSpec(
            logical_name="unit_skill_data",
            category="skill",
            require_twins=True,
            expected_unmapped_zero_columns=13,
            min_cols=37,
            min_int_cols=37,
            min_text_cols=0,
            pk_arity=1,
            key_column="unit_id",
            primary_anchor_key="unit_id",
            primary_anchor_text="union_burst",
            unit_id_column="unit_id",
            export_fields=(),
            column_anchors={},
            value_column_anchors={
                ("unit_id", "union_burst"): _pairs([
                    (100101, "63452f2c06e21124b789c1842fec98787cada9bed2bb8dd7122ee36175db2781"),
                    (100201, "da8717812bb52e29d73b8267d931a74fe0be6c8e8894ca88bf43664c4eada91d"),
                    (100301, "da42fc535406d6ec982c2ffbdb453de749cca5dd757df16180177294c823bef3"),
                ]),
                ("unit_id", "main_skill_1"): _pairs([
                    (100101, "63531494e7a73d7b3b3d0672fc14e702c2610b72b2c04a10dc4c31b8053363da"),
                    (100201, "1a87f02e77b2357e5c581f04a16dd69c2125235e271dd7800c5780228319914d"),
                    (100301, "109d463e3455d44d435a05580eda5b50ca0656969222d5a80d793bfe86cad833"),
                ]),
                ("unit_id", "main_skill_2"): _pairs([
                    (100101, "18d62e801914daeab280d2f59e45b4224a8c1a432982d1c290d7d37ec69b925b"),
                    (100201, "cfe62d382e1df3f30058bd14dbc8c82bbb87de3580734db5d2fc7934f01bd2e5"),
                    (100301, "e9cef1153a415b91ad3e51207cf2469d35b4b1f42b90a0612c8da5549d1b1542"),
                ]),
                ("unit_id", "main_skill_3"): _pairs([
                    (191501, "a09082b7ae57869782a7b6c78b1c568d84289ab5f68384021b92e84e6d59ca0e"),
                    (191601, "6c61ae352953958e1939d2f2de7103dba61d39a83c54b847c0813533d723b3fb"),
                    (191701, "fa722b6c3062a3653de4d6bea849732e53862962cb039b7d30f7f76f03aef30b"),
                ]),
                ("unit_id", "main_skill_4"): _pairs([
                    (202903, "b8b37d1b9dcb28d3cd36ff1ac6f5df51a7a240f578ad50925cba958d6b4d9d8c"),
                    (208000, "3e9287094cda74aec8049216a56c1d89005fb70ac42b6f55a9202609cae647cb"),
                    (208003, "213f347d0b080761054f2eae2fd26df7385b5dc482cbf973b251e09ff0a8ac78"),
                ]),
                ("unit_id", "ex_skill_1"): _pairs([
                    (100101, "28e0c830a0587cb3921f06ebc1640638c3ad8bee190e3e5efb8528da379dab0f"),
                    (100201, "5d6605df56f6a93fffbcf86272d3d0fb76c4c2ea4d8c3674f8d9ce5213de01e3"),
                    (100301, "c9d140f8fb1b47fe01622c51889a87e5392b5ef7c30400cdeccd76b239f45a29"),
                ]),
                ("unit_id", "union_burst_evolution"): _pairs([
                    (100101, "2fd8e0a999594898e5df3669604bc40076599f9d5cb627b55cb8da57d7580c48"),
                    (100201, "fd4b5900952971ccb9d1107eecd24e7279addede36be5dfc13c8413f2542cdaa"),
                    (100301, "e5c8dc3263c72bb0ccd6d3078e2ee9ece857281eae25f0a7178650eb704ec283"),
                ]),
                ("unit_id", "main_skill_evolution_1"): _pairs([
                    (100101, "bc60933359dc33a895cab8e5aa69f5dc3ea4b5fc58a95ac2bd41c4e1740b8533"),
                    (100201, "6d170bd18e2a4dd609c1caea9c30ee53f0045b87d005de6a5e21e47ad33d6b63"),
                    (100301, "550282904f1d88427499fdb4a5503e39e2e4741518a4caefdec6574516c664a3"),
                ]),
                ("unit_id", "ex_skill_evolution_1"): _pairs([
                    (100101, "deb0a050d258cce6589f5d20d67b869c6a2e8a607efa00f4147611bb33478215"),
                    (100201, "66777ae3ecebd5262617641df622851930bdea3845c87f1b42413d26ca6d50af"),
                    (100301, "6c696caeaebc8ec8b1644900236f606560e6dabbaf0b6161e33a1eda851e5491"),
                ]),
                ("unit_id", "sp_union_burst"): _pairs([
                    (111501, "eaa1de8ccb5b098ac07925f44339021fcf54e5a992a8f41e62398b8886b472c1"),
                    (115801, "c9645f45148426edfde912263b643089127c2ed962a74c65228ddccc21a40cdd"),
                    (122301, "3d99965296219088838c67c0921708a032db6051f11e388f8642adb987191a86"),
                ]),
                ("unit_id", "sp_skill_1"): _pairs([
                    (101601, "025dd17cbcd1a4402a1d3aaa9a3a74953dd82ff849a0c43e67e953ae85bbb976"),
                    (101801, "d582e72d183630ebddd173c5d8f8274c021431f4d54e4d7f4149e8443bd789ee"),
                    (106101, "a56380ac19effba9bbdbe9ed332a6d4e7346dac01021bbea8ffd5a74a233abff"),
                ]),
                ("unit_id", "sp_skill_2"): _pairs([
                    (106101, "2e98c0ebc5f8ab26fb015e1ddfda646871ccf43d79795cd1dd29aa4f8cb9b4db"),
                    (106801, "bcfa78899d04a29a1b2aee413d278244b526596c08ccfb9e9a0873d048a3c5b9"),
                    (111501, "d083c93f47f9d21340f0409fd1cdcfbed51366df2ee332f0723c34d11758bd55"),
                ]),
                ("unit_id", "sp_skill_evolution_1"): _pairs([
                    (101601, "31f3aa8ab9c860a03af3f61586b6915f03dbc591d9b859b03e09e371296d9067"),
                    (106101, "da2dadce5b8b79823ed77166164601392d1c60a7df4aefdf2a6e88a21bc8572a"),
                    (106401, "9dd7cb0d49400b54008434d737d52fb588de77e50cd5cbda61b6cba05646e473"),
                ]),
                ("unit_id", "main_skill_revolution_1"): _pairs([
                    (100101, "c800e4422020422815ecf7389097b3516b0db65c3306a6f5466b3219e77f3306"),
                    (100201, "a241a999970ed3b763609cb1e6fc96f73f7ba801f36dcccd5153f43389016dfa"),
                    (100401, "eae2717e5d591aed4673e3d5e4bec9c266b2d69ec21cc24b0d277811c270cf45"),
                ]),
                **{("unit_id", name): _pairs(rows) for name, rows in UNIT_SKILL_DATA_ANCHORS.items()},
            },
        ),
        TableAnchorSpec(
            logical_name="unit_skill_data_rf",
            category="skill",
            min_cols=5,
            min_int_cols=5,
            min_text_cols=0,
            pk_arity=1,
            key_column="id",
            primary_anchor_key="id",
            primary_anchor_text="rf_skill_id",
            unit_id_column=None,
            optional=True,
            export_fields=(),
            column_anchors={},
            value_column_anchors={
                ("id", "rf_skill_id"): _pairs([
                    (1008003, "17b78a1e98186082feec3f24db6c13d03367e974298246bfdbb552cd7ea25e27"),
                    (1026011, "6d6c42a41e87fe91771b817e20947bc2adf01d2f095afddd9223c011471758e3"),
                    (1038002, "987a1e6970db924f1b1efbe60fe61b1722a3bbea24d44f79d78a009138f89d0a"),
                ]),
                ("id", "skill_id"): _pairs([
                    (1008003, "da7d8a7899ecb36a0709ed0fd1edf9822a4dca14979e1f76aee7e521f21f7c32"),
                    (1026011, "410620a16489f12ae0f6d1053813e5e555299a854a79de91e9c399b05b703f3b"),
                    (1038002, "21f671b856d3d14e66d37da3fab16636210d03dab9e88d70c70bed58fd900db3"),
                ]),
                ("id", "min_lv"): _pairs([
                    (1008003, "729d0f73d3905b29d969acb2ef34466376a5e11b40bd6b264a14fa3b547c36af"),
                    (1026011, "42d63b65f97204bf99a1b95e918cebf215744c30b4f260dee6df5d53207e6f6d"),
                    (1038002, "426fe044bb702e134f1e6532e102ae9c68bb8c0a6edb9056c38b28db06aa4b88"),
                ]),
                ("id", "max_lv"): _pairs([
                    (1008003, "12b9663e16ea3fbd19ce2e02b70d6cb42508f3e5c30a1a8c6c1410c134519fcf"),
                    (1026011, "533f17f1498b01cf56e550029bb9f2da7eeed7f5823cb6bbe75b6bcd1415f4eb"),
                    (1038002, "f3c04e70b5cfbda3f86f34fa2641f493a64859780a386026f07eb4ce2cdda176"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="story_detail",
            category="story",
            min_cols=30,
            min_int_cols=24,
            min_text_cols=6,
            pk_arity=1,
            key_column="story_id",
            primary_anchor_key="story_id",
            primary_anchor_text="title",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("story_id", "title"): _pairs([
                    (1001001, "02b4e5ff8f6be50e32db1e9b24bc7451f728c486459121d182743206cdc058d7"),
                    (1001002, "ff0bbe32c858e59d30e4bfa085c9f696803a4514bd35aa3d598f04b643498b0d"),
                    (1001003, "7b056a68661215debb8b35551017038901b15320e1a8b7c64061c59acee53466"),
                ]),
                ("story_id", "sub_title"): _pairs([
                    (1001001, "365d24f11ee5dc71e713595f62a8d90880ebceea96ff67a7822ed84172d15db8"),
                    (1001002, "5cf1752ef39c01215dcd7dc7fb2633c583ae4c3bdfaffed14103420bfc974569"),
                    (1001003, "52e096b9eaedf65aa2f4c4d176388ca6fd76dbf4eabc2de2fc4def9399b3934f"),
                ]),
            },
            value_column_anchors={
                ("story_id", "story_group_id"): _pairs([
                    (1001001, "25726fae762a8770ecea360446fd6bc2dae11b28c959bdb01414a8cb10120d52"),
                    (1001002, "86b9cb89b7f26d16223256b904f54a9557f90ad84b035b354bb18ffdc3cd6a00"),
                    (1001003, "102a6d2656061a05747f00e150f12e3c6e60bc4c528b3352e6c498bd31a58f5a"),
                ]),
                ("story_id", "love_level"): _pairs([
                    (1001002, "9b4d49a1bbeb65f9de88164bd440f56b4bce61ec013a50d5a46a14c849712027"),
                    (1001003, "014ba9f3b5de2935deb1a839bcb7804cdc20ed3af3a176aad3ca33bba9968f06"),
                    (1001004, "b16e0ad83e574e80dbb2a03dde54c921644923c6aff901d1a0010d8a004e557d"),
                ]),
                ("story_id", "requirement_id"): _pairs([
                    (1001001, "7c6417043f967a4df2a3d17a04f58af0cae6aa967430b437d283894bfba368f0"),
                    (1001002, "f727f6fa42e56393d6b4dd7e588279787b122eef0eedcfbd5b9453c541b84369"),
                    (1001003, "d1174eb6ec827c6ea518d6a8bf047a3ffc6f44ab7aca79ef904de371adbcce0f"),
                ]),
                ("story_id", "pre_story_id"): _pairs([
                    (1001002, "6ecfada373f18d4ec15fca8ae884440adaac6e0f0fcc052fa430a017d43bffb7"),
                    (1001003, "d39b9b0b538565e2d9f80f1e2f7236dc60cdfb5109bd5e45b0cd94018a67521c"),
                    (1001004, "99d34fbd0dd74a8b5ae224ae71efc5404d8499f2b85e680976d829c618844130"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="event_story_detail",
            category="story",
            min_cols=25,
            min_int_cols=21,
            min_text_cols=4,
            pk_arity=1,
            key_column="story_id",
            primary_anchor_key="story_id",
            primary_anchor_text="title",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("story_id", "title"): _pairs([
                    (5001000, "89cf24ce8d58aabc1c6925afa9841d4270c4316100c2b605ffad93a5a600c8a2"),
                    (5001001, "8e6859a75c5badd80d148513751531f912632caabb8c0ac9e499c8fbb1f0be51"),
                    (5001002, "627df42db56e8197a7d251773703b9a4171c7129de90251dfe6d65a4de3dc76e"),
                ]),
                ("story_id", "sub_title"): _pairs([
                    (5001000, "94ee81ed37894699736a599029d60e87cd0ce0a86c4cceeb2d4673e27b93a674"),
                    (5001001, "a9c7270f6fe62f06e7b5f55593ed1ce3a37ec4d1e42b610cbd0e464023c8b8df"),
                    (5001002, "9606b4408624e422603137a5ebe19703c152e442db1d3d63301a1845c096a4a3"),
                ]),
            },
            value_column_anchors={
                ("story_id", "story_group_id"): _pairs([
                    (5001000, "be92936d6a45eef7d0ea242a9c76a17da72106dc977a49f86d8128d31f4b6a79"),
                    (5001001, "574eb462290d5eda507c13304a4954abd021eb504f82bca6fbdd73a9febd116e"),
                    (5001002, "78ec6a40cff83c61a3a6d63089c022b6ad9ec07f8e07d0924a7fb90c18bd1cf9"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="seven_story_data",
            category="story",
            min_cols=20,
            min_int_cols=18,
            min_text_cols=2,
            pk_arity=1,
            key_column="story_id",
            primary_anchor_key="story_id",
            primary_anchor_text="title",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("story_id", "title"): _pairs([
                    (5201000, "200bf1f44e298f9a7e749d6015055877d70cd576bcacff2399841a3705dd6af6"),
                    (5201001, "b631de518abd4dfb0477c1afebf0ac2c7164aa612007c370aab256d57a848c83"),
                    (5201002, "afb50bd0265bccdb692784b83d7900cf1f7002050de9c3ea0b54a71a0de2bd90"),
                ]),
                ("story_id", "sub_title"): _pairs([
                    (5201000, "aa0de6b0f3e1f28f9ea4c625d92bf48cb62e0d680d83eaaff659a592453bc5ec"),
                    (5201001, "7e6f15eabe1273d0e7009726aff24b5aa2b74149de36a5b8fa99df2dfcd57480"),
                    (5201002, "67c62ecbf6f441fd2817d58f2010fc5feba74633ad022666c2892241732cf8bc"),
                ]),
            },
            value_column_anchors={
                ("story_id", "event_id"): _pairs([
                    (5201000, "16d00daa406d479b427ee791431be4ada6dd6891cdee4e9ad445a7922d9dde70"),
                    (5201001, "bb6ecb6117c07ee5a89932b589e773eafa3fa3818bcc36f53552ce720f87be51"),
                    (5201002, "f4d4f6e1dc94418e8587db6bd01a635932815e849e4bc15306adf10cb34eeb30"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="dear_story_detail",
            category="story",
            min_cols=26,
            min_int_cols=22,
            min_text_cols=4,
            pk_arity=1,
            key_column="story_id",
            primary_anchor_key="story_id",
            primary_anchor_text="title",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("story_id", "title"): _pairs([
                    (6017101, "d7edbf56ba2c96a7989b89c988f5b9c209b43509e2650a961ef1f14e51ba026c"),
                    (6017102, "606ce9b1a5e3eb3901c0e077dbc3c8d3cf8d03bfd860cc36f501b56b1442bfc7"),
                    (6017103, "9a938a0288f31e92cadd2488a34d6a99763d9840670057470503941cd4ce3973"),
                ]),
                ("story_id", "sub_title"): _pairs([
                    (6017101, "ba65c3fe088c4f1ed9a1ffd0798f48b91d675112c5866355bbc947647dec9c0c"),
                    (6017102, "786943b097a380cf3219d23144b62309d8257aedf22acf54029ec4b1182c059d"),
                    (6017103, "345e3d9b7824fb98dbd57496a2f74c320918f020eac1649064597324d3be10ee"),
                ]),
            },
            value_column_anchors={
                ("story_id", "story_group_id"): _pairs([
                    (6017101, "2bcb7cd0abb43bc41af117bbbc71c1fb9b18e29dff139568da15a8c907cc0f63"),
                    (6017102, "274c9e1c9554fdd3cc1e34d3c68c1edcb3a5dade25cd5898608bd35908b5dbaa"),
                    (6017103, "ce9807759743d784f502767e72414d98b52f799916c9bf4cf4c582457ae3c044"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="tower_story_detail",
            category="story",
            min_cols=24,
            min_int_cols=20,
            min_text_cols=4,
            pk_arity=1,
            key_column="story_id",
            primary_anchor_key="story_id",
            primary_anchor_text="title",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("story_id", "title"): _pairs([
                    (7001000, "dbb468ea9874ec400c02b5b35c8f54a8af5ec7934fdb3cc36e3faf98e99115df"),
                    (7001001, "5c1897367ac19497ac3b8e76d6007db3f2767746ddb3a191f1d9cff1f404fe72"),
                    (7001002, "7165088ac2d2195373b8792b63db7df965a465ed029ab1f3f321f35022602868"),
                ]),
                ("story_id", "sub_title"): _pairs([
                    (7001000, "b6e687fc5cabf761bb848d140034b04a12801ae09896da5624d2726026d5a5fa"),
                    (7001001, "4f035c0cb5219c03110b34affd413696dedb0f2e10c583fb8af73b68e9fdc1b4"),
                    (7001002, "712d2952678e8801fff7637d71664108fbb23af7433dcd4babd4025cbb07c32e"),
                ]),
            },
            value_column_anchors={
                ("story_id", "story_group_id"): _pairs([
                    (7001000, "cc4a5a810701a234afd45b63f80cd09916a58e5def8a151bc1babd91b321ac7b"),
                    (7001001, "2c41feff7fb87d54b7bd2a458b0fea8c4c26b7d8715cab86cce9160d10b91864"),
                    (7001002, "cb83871c3ada59fbeaa668bb8f2ecadfa667d461f1f7b3070eed05a29cb5a6d4"),
                ]),
                ("story_id", "requirement_id"): _pairs([
                    (7001000, "a0d26a774ac941d0d531df361c5b5e15357cc4233878f6010ebcf6d3b5c291f6"),
                    (7001001, "8081d8a495da3636e51e517d26aeaa991c1bc5f2cb237f4397f992cc662961ad"),
                    (7001002, "e8ec26e12220028f5b3b496fee3aa9661dde6ea43ea1ad12bf4177814e851cf6"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="caravan_navi_comment",
            category="caravan",
            min_cols=14,
            min_int_cols=7,
            min_text_cols=4,
            pk_arity=1,
            key_column="comment_id",
            primary_anchor_key="comment_id",
            primary_anchor_text="description",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("comment_id", "description"): _pairs([
                    (10001, "324dc33cdfe32911b19a5c2d9e16d32e085482b47ed05e7a5d30660020c0e6ef"),
                    (10002, "543f64abe9c855c34695dd1be573ed39795b78e85752949c948c162cfa2d386d"),
                    (10003, "fe6c55cd76922aab0e5a11d3de026c88016ee757504aac89476bbfc2d808fe67"),
                ]),
                ("comment_id", "character_name"): _pairs([
                    (10001, "eb75ca5fa086ad3ed832f35ffcc883a964631064c2ffcbbf6365f6bcf925fb80"),
                    (10002, "be7237b2d5b5e85e157e1559a7b44db18687c6602b5f2207c774cc7a44bb8eb6"),
                    (10003, "6673cb2dccca5ae0661bd002c1b82a5aa7126ac31b04d0109e534dc6a72b4866"),
                ]),
            },
            value_column_anchors={
                ("comment_id", "character_id"): _pairs([
                    (10001, "42d75f610e901e198579cfe9a4547113ef16102215b9c62ab054d176dbed2735"),
                    (10002, "1e1cb496b4d33b6bf3c0c4fcc4b40af570b1705b3a42b5bd2bb377c9a5589c64"),
                    (10003, "379c518512a6628786a4fb617f209b01682d00e1d26606cb2acdee449dd1233d"),
                ]),
                ("comment_id", "voice_id"): _pairs([
                    (10004, "487b7d9550c93d4e616d53a6b0903be0a2a30f5b2a19ad685b452c18af418599"),
                    (10001, "f6cb2f0a5ca74dd5ac9be20dd967749d385aba14a641a86c95605491e8564b18"),
                    (10002, "fc5f17f4cf9097e52825e176db5ed18014ff2bf52caa818205e1567b06665d93"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="event_navi_comment",
            category="story",
            min_cols=14,
            min_int_cols=7,
            min_text_cols=4,
            pk_arity=1,
            key_column="comment_id",
            primary_anchor_key="comment_id",
            primary_anchor_text="description",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("comment_id", "description"): _pairs([
                    (10038001, "1a42292513988e9f1dfbd286f988fbd8ce44d7189883b067f2e30133aadcf0e3"),
                    (10038002, "847e7993f1d6d08cf08a87ad21e1abf7c41f0bb5ff691acf9248dff0bccf6920"),
                    (10038003, "dab543c954a1e53e35ed289a319e4312caee21dc0e6a35edaaf34b63ebadcd3b"),
                ]),
                ("comment_id", "character_name"): _pairs([
                    (10038001, "7a452558c4b30d725461fd614dab6bee543714b1df9e8919ef5acbb44f95e7b8"),
                    (10038002, "e6b9680a7d867f75e9eb80fedaad430ab895cac7a459a68906443bbf6467ffc8"),
                    (10038003, "39cf563f64ed89e942d6aa4dc1c8f9becf051ce9c060a9393d0dffddfbf4e03f"),
                ]),
            },
            value_column_anchors={
                ("comment_id", "character_id"): _pairs([
                    (10038001, "3841e7c3d54858e5e32d129cc5af8ddebdfd4df9f902456f4fbdd027ac87b2aa"),
                    (10038002, "dcf6586ab72899f22fa598e5ccde9511da58e97f09d1cf050f615a25bd2d108b"),
                    (10038003, "b6bac1840a2814996f1096bf3c797c8c89ec6cb51ab11056d112f0e26e035dcd"),
                ]),
                ("comment_id", "event_id"): _pairs([
                    (10038001, "be123f061ed1f076b7db249884a35a0ead081215e7caf02cab0cb026b35f75be"),
                    (10038002, "044caa3ba13640d9547885dffc7b06739d0a0526462550d770c99eee611bd295"),
                    (10038003, "d0d01a072026ea436fcc80b4ae46cae944ade6de30ab5a466cabf9d26f7b0cba"),
                ]),
                ("comment_id", "voice_id"): _pairs([
                    (10038003, "3bde96dd88d51f35e813c378a47daab2e967c1b1dd7086b5dc329d5bf1e034af"),
                    (10038001, "bd094580353d62c55ce0953a0c0fc5f3770708142e412704a26cad66c6f45def"),
                    (10038002, "6c45dc1992624f1ffde9589e54f4bac0c1996b3d403db03f088673f1bb14c789"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="seven_navi_comment",
            category="story",
            min_cols=14,
            min_int_cols=7,
            min_text_cols=4,
            pk_arity=1,
            key_column="comment_id",
            primary_anchor_key="comment_id",
            primary_anchor_text="description",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("comment_id", "description"): _pairs([
                    (1000001, "22d6a31200691d26db2f483e6679972f67521ed0a0d36b976476b10ebb32301c"),
                    (1000002, "c5c25d9e0f16a914ccee3d67ef3a46e30ba283ff621e093b59e6a7ca61036aac"),
                    (1000003, "3f3b1fd9e685b668b77f1f45830cb4481ba9796c3c6e6255ca46420b14d6fd3f"),
                ]),
                ("comment_id", "character_name"): _pairs([
                    (1000001, "d1020a610adae6067e71d65fe11567a7d465cdc7e84c660f5764b57e8a94003a"),
                    (1000002, "9c641e761878c016f770a9108ddf2463110fd6ab0ae776beaefaa85eaf0db83c"),
                    (1000003, "823506b3211df3b0798d11a0be45173a617ee8eeefa62a061b997d90b0507042"),
                ]),
            },
            value_column_anchors={
                ("comment_id", "character_id"): _pairs([
                    (1000001, "08faae8e2c017f0498c5f71b39d1e4a3bb1c28ea677ca1805a08234c1d5ee3d4"),
                    (1000002, "7dc482e19b1a28be0afe20d4ae6fd692304cfcf5d67f04af1e74425848dac7f1"),
                    (1000003, "a591d6a55dec823d8bf9902065719cdbd0daec6f853dc828cb856023d9d7e99f"),
                ]),
                ("comment_id", "event_id"): _pairs([
                    (1000004, "9556981c8606bb5193a9aafa3271dab3f8d45c8bb8cf05702cf09f615a1b95b8"),
                    (1000001, "f7ba2938c8d7dfb8e4d55c55acef7047d6828ec98b4bbee72f9804cc179ae74a"),
                    (1000002, "9ca1927b6a34701869694ae190dc2340e766deec4eb0fe57e83826ee10e285b2"),
                ]),
                ("comment_id", "voice_id"): _pairs([
                    (1000003, "57895ff76ed4c8ce8fe86d25dcf4cf8d204c4078b18344fb2c5c1a21ada6696c"),
                    (1000001, "f7ba2938c8d7dfb8e4d55c55acef7047d6828ec98b4bbee72f9804cc179ae74a"),
                    (1000002, "19422435ffca78d7f36ae34bb60c93ded748ea622b2690bc0589ce943172d336"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="unit_background",
            category="enrichment",
            min_cols=6,
            min_int_cols=3,
            min_text_cols=2,
            pk_arity=1,
            key_column="unit_id",
            primary_anchor_key="unit_id",
            primary_anchor_text="bg_name",
            unit_id_column="unit_id",
            optional=True,
            export_fields=(),
            column_anchors={
                ("unit_id", "bg_name"): _pairs([
                    (100101, "66dad22d94e73ec93989ffc3f05cb849aaeb518e33a70aa04a0d1376934840ca"),
                    (100201, "5b39386d25b2c10d909c83ce20596ccf987515fbc0c068ad1bf57bbcd2d0e602"),
                    (100301, "b98ae0821270528ee22d01fc3d56320045b3af41f1448c365187494599e959e7"),
                ]),
                ("unit_id", "unit_name"): _pairs([
                    (100101, "681b68f3e254c40bce44ad42b1aeede0b8c4bc5923678ad8476df696fc29fdc9"),
                    (100201, "925b7854ad1c68aa51c05cfe6d2d5d35b59d26e6b101349c78e8a05e661de953"),
                    (100301, "b8730615da727a417c4eac42e46abadb8c1d4fb8cde869fb5e7d44632612791d"),
                ]),
            },
            value_column_anchors={
                ("unit_id", "bg_id"): _pairs([
                    (100101, "6da7560a2bb7ff8306396c503c8f7d5d9d89c4f4eba5ca52fd2333c14394e82c"),
                    (100201, "b8d508610ccb185f1a2b57b8e3d3980b5c50d00125b7d6b631ea05726082bd33"),
                    (100301, "c6e111ed73e0e4c6572f6cec8dfd61b0728ca82155a98402ec1b25f2b648703f"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="still",
            category="story",
            min_cols=20,
            min_int_cols=20,
            min_text_cols=0,
            pk_arity=1,
            key_column="still_id",
            primary_anchor_key="still_id",
            primary_anchor_text="story_id",
            unit_id_column=None,
            optional=True,
            export_fields=(),
            column_anchors={},
            value_column_anchors={
                ("still_id", "story_id"): _pairs([
                    (100100201, "325b26278e8af618292f0b8ef92a3d6b1ca7969c44755fe94952385011105674"),
                    (100100801, "9b7e7a0c6de8862e63c5925a30f37565a56e6d5bd1a334545f3458a2756e2d59"),
                    (100101101, "9ef8e1a05c2b4023750662f6917d86eb0a8ff503c036c6df5e801f20b722ccff"),
                ]),
                ("still_id", "my_page_flag"): _pairs([
                    (104700601, "6dc7eab58d59f5632329a52041fbfcbf3f9ce49206e582bbe0cbb938c77e7d0c"),
                    (100100201, "ddf74fdb2f492f6059841b6e4324a512d408dc4a12fbe34c7880e567943360a7"),
                    (100101101, "6078041f8edb8cd3662c2af17f1492e18ca3a4d46a3659085e5d7d22c8af3feb"),
                ]),
                ("still_id", "unit_id_1"): _pairs([
                    (100100201, "b897d10e98d77e536334967dfbe0a20734565eb652f48ac856fdb0546591e2c3"),
                    (100101101, "f830853481241ddeebd034899df8a16dc38fa077725b203f0c2e2fbab2ee8c00"),
                    (100101102, "ed5d56f1f447143a59f4adc6df97655eb8cb5b4835f4b5b5725d4e0cb340b0ab"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="chara_story_status",
            category="story",
            min_cols=32,
            min_int_cols=31,
            min_text_cols=1,
            pk_arity=1,
            key_column="story_id",
            primary_anchor_key="story_id",
            primary_anchor_text="unlock_story_name",
            unit_id_column=None,
            optional=True,
            export_fields=(),
            column_anchors={
                ("story_id", "unlock_story_name"): _pairs([
                    (1001002, "9bbc47333ad7699a1f63b35a9b5a60e3983e7788402b860a4a84ac8796aca08f"),
                    (1001003, "3f2f90aebfd59d4ff29ddf794f6db443d192b5bf8398c07ec053b0ca122efd69"),
                    (1001004, "c0a06bd2b25f9a4ca9573314043567eacba46398081c09cd24754fa895d3d883"),
                ]),
            },
            value_column_anchors={
                ("story_id", "chara_id_1"): _pairs([
                    (1001002, "86b9cb89b7f26d16223256b904f54a9557f90ad84b035b354bb18ffdc3cd6a00"),
                    (1001003, "102a6d2656061a05747f00e150f12e3c6e60bc4c528b3352e6c498bd31a58f5a"),
                    (1001004, "81033770e7eab939037065a95a0eff9d9bbe85c110cef4036261bbec6a13b5fd"),
                ]),
            },
        ),
    )
    return _validate_unique_anchor_specs(tuple(enriched) + additional, stage="anchor_resolution")


MASTER_ADAPTER_ANCHOR_SPECS: tuple[TableAnchorSpec, ...] = _build_master_adapter_anchor_specs()


__all__ = [
    "ALL_CDB_CATEGORIES",
    "AnchorDigestPair",
    "CATEGORY_LOGICAL_TABLES",
    "CDB_EXPORT_TABLE_FIELDS",
    "COVERAGE_FILENAME",
    "CompositeAnchorDigestPair",
    "DEFAULT_ANCHOR_SPECS",
    "EXPORT_CATEGORIES",
    "EXPORT_FORMATS",
    "EXPORT_SCOPES",
    "FULL_EXPORT_STEM",
    "MASTER_ADAPTER_ANCHOR_SPECS",
    "OPTION_A_ANCHOR_SPECS",
    "PROVENANCE_FILENAME",
    "RESIDUAL_EXPORT_STEM",
    "TableAnchorSpec",
    "anchor_digest",
    "anchor_digest_composite",
    "anchor_digest_value",
    "export_cdb_nonstory_texts",
    "format_cdb_export_summary",
    "resolve_cdb_anchor_map",
    "resolve_default_cdb_export_dir",
]
