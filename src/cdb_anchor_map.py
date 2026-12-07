#!/usr/bin/env python3
"""Read-only structural + cryptographic anchor mapper and non-Story text exporter for 0003.cdb.

Locates and maps the 20 verified non-Story text tables (6 Phase C2 + 14 Phase C3,
plus ``unit_data`` for optional unit-name enrichment) inside any obfuscated
``v1_<hash>`` SQLite database decoded from Coneshell V3 ``0003.cdb``, without
Robo Ninon and resilient to future ``v1_<hash>`` salt rotations.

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
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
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
    "caravan": ("caravan_dish",),
    "profile_ui": (
        "unit_profile",
        "emblem_data",
        "tips",
        "quest_data",
        "quest_area_data",
        "daily_mission_data",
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
DEFAULT_ANCHOR_SPECS: tuple[TableAnchorSpec, ...] = (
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
        schemas.append(
            _TableSchema(
                table_name=table_name,
                col_count=len(pragma_rows),
                int_cols=int_cols,
                text_cols=text_cols,
                pk_cols=pk_cols,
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
    else:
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

    # Every logical column must resolve to a distinct physical column.
    if len(set(col_map.values())) != len(col_map):
        return None, "ambiguous", (
            f"Duplicate physical column mapping in {schema.table_name} for {spec.logical_name}"
        )

    return col_map, None, None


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
    active_specs = tuple(DEFAULT_ANCHOR_SPECS if anchor_specs is None else anchor_specs)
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

    connection, _ticks = _open_readonly_sqlite(path, limits)
    try:
        cursor = connection.cursor()
        schemas = _load_v1_schemas(cursor)

        resolved_tables: dict[str, dict[str, Any]] = {}
        unresolved_tables: dict[str, dict[str, Any]] = {}
        table_statuses: dict[str, str] = {}
        warnings: list[str] = []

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
            matched_entries: list[tuple[str, int, dict[str, str], tuple[str, ...]]] = []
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
                matched_entries.append((schema.table_name, row_count, col_map, schema.pk_cols))

            # Ambiguous twin/column matches ALWAYS fail closed, even on optional tables.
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
            canonical_name, canonical_rows, canonical_cols, canonical_pk_cols = matched_entries[0]
            twin_tables = [item[0] for item in matched_entries]
            row_counts_by_table = {item[0]: item[1] for item in matched_entries}
            columns_by_table = {item[0]: item[2] for item in matched_entries}
            pk_cols_by_table = {item[0]: list(item[3]) for item in matched_entries}
            row_counts_consistent = len(set(row_counts_by_table.values())) == 1

            if len(matched_entries) != 2:
                warnings.append(
                    f"{spec.logical_name}: expected 2 twin copies, matched {len(matched_entries)} "
                    f"({', '.join(twin_tables)})."
                )
            if not row_counts_consistent:
                warnings.append(
                    f"{spec.logical_name}: twin row counts diverge: {row_counts_by_table}."
                )

            table_statuses[spec.logical_name] = "resolved"
            resolved_tables[spec.logical_name] = {
                "category": spec.category,
                "canonical_table": canonical_name,
                "twin_tables": twin_tables,
                "twin_count": len(twin_tables),
                "row_count": canonical_rows,
                "row_counts_by_table": row_counts_by_table,
                "row_counts_consistent": row_counts_consistent,
                "columns": dict(canonical_cols),
                "columns_by_table": columns_by_table,
                "pk_cols": list(canonical_pk_cols),
                "pk_cols_by_table": pk_cols_by_table,
            }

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
    overwrite: bool = False,
) -> Path:
    """Resolve the implicit default CDB export directory.

    When ``overwrite=False`` and the default directory already contains any
    requested category output or a leftover provenance file, returns a clean
    timestamped ``run_YYYYMMDD_HHMMSS`` subfolder (with a suffix counter if
    needed within the same second).
    """
    base = Path(default_base_dir).expanduser()
    _reject_link_components(base)
    if overwrite or not base.exists():
        return base
    if _is_reparse_or_symlink(base) or not base.is_dir():
        return base

    selected_categories = _normalize_categories(categories)
    formats = _formats_for_mode(_normalize_export_format(export_format))
    occupied = (base / PROVENANCE_FILENAME).exists() or any(
        (base / f"{cat}.{fmt}").exists()
        for cat in selected_categories
        for fmt in formats
    )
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
    """Stream non-Story entries from canonical ``v1_<hash>`` tables into staged files."""
    specs_by_name = {spec.logical_name: spec for spec in anchor_specs}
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
            table_names = CATEGORY_LOGICAL_TABLES[category]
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
                        pk_phys_cols = raw_pk_cols or (key_phys,)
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

        # Promote all staged category outputs only after all SQLite reads and staging succeeded.
        output_files: dict[str, dict[str, Any]] = {}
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
                _atomic_promote(
                    temp_path,
                    final_path,
                    overwrite=overwrite,
                    expected_staged_stat=staged_stat,
                )
                output_files[filename] = {
                    "path": str(final_path),
                    "format": fmt,
                    "category": category,
                    "size_bytes": staged_size,
                    "sha256": staged_sha256,
                    "entry_count": entry_count,
                }
        finally:
            for item in staged_promotions:
                item[0].unlink(missing_ok=True)

        counts_summary = {
            "by_category": by_category_counts,
            "by_table": by_table_counts,
            "total_table_rows": total_table_rows,
            "total_exported_entries": total_exported_entries,
        }
        return counts_summary, output_files
    except Exception:
        for item in staged_promotions:
            item[0].unlink(missing_ok=True)
        raise
    finally:
        connection.set_progress_handler(None, 0)
        connection.close()


def export_cdb_nonstory_texts(
    input_path: str | Path,
    export_dir: str | Path,
    *,
    categories: Sequence[str] | None = None,
    export_format: str = "csv",
    certificate_path: str | Path | None = None,
    tally_path: str | Path | None = None,
    skip_signature: bool = False,
    output_sqlite_path: str | Path | None = None,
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

    try:
        selected_categories = _normalize_categories(categories)
        selected_format = _normalize_export_format(export_format)
        formats = _formats_for_mode(selected_format)
        report["requested_categories"] = list(selected_categories)
        report["export_format"] = selected_format

        _reject_link_components(source)
        _validate_export_dir(dest_dir)
        _validate_output_target(provenance_path, overwrite=overwrite, stage="export_write")
        target_paths: dict[str, Path | None] = {
            "input": source,
            "provenance": provenance_path,
            "output_sqlite": Path(output_sqlite_path).expanduser() if output_sqlite_path is not None else None,
            "certificate": Path(certificate_path).expanduser() if certificate_path is not None else None,
            "tally": Path(tally_path).expanduser() if tally_path is not None else None,
        }
        for cat in selected_categories:
            for fmt in formats:
                out_file = dest_dir / f"{cat}.{fmt}"
                _validate_output_target(out_file, overwrite=overwrite, stage="export_write")
                target_paths[f"export:{cat}.{fmt}"] = out_file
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

        specs_by_name = {spec.logical_name: spec for spec in active_specs}
        required_logical_tables = [
            tbl
            for category in selected_categories
            for tbl in CATEGORY_LOGICAL_TABLES[category]
            if not (specs_by_name.get(tbl) and specs_by_name[tbl].optional)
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
            cat_tables = CATEGORY_LOGICAL_TABLES[category]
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
            report["message"] = f"Failed to resolve required obfuscated table(s): {unresolved_names}."
            return report

        counts_summary, output_files = _export_categories_from_sqlite(
            active_sqlite_path,
            dest_dir,
            categories=selected_categories,
            formats=formats,
            anchor_result=anchor_result,
            anchor_specs=active_specs,
            overwrite=overwrite,
            limits=limits,
        )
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
        if temp_dir_ctx is not None:
            temp_dir_ctx.cleanup()
        if can_write_provenance:
            try:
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
    if report.get("export_dir"):
        lines.append(f"Export dir: {report['export_dir']}")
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


__all__ = [
    "ALL_CDB_CATEGORIES",
    "AnchorDigestPair",
    "CATEGORY_LOGICAL_TABLES",
    "CDB_EXPORT_TABLE_FIELDS",
    "CompositeAnchorDigestPair",
    "DEFAULT_ANCHOR_SPECS",
    "EXPORT_CATEGORIES",
    "EXPORT_FORMATS",
    "PROVENANCE_FILENAME",
    "TableAnchorSpec",
    "anchor_digest",
    "anchor_digest_composite",
    "export_cdb_nonstory_texts",
    "format_cdb_export_summary",
    "resolve_cdb_anchor_map",
    "resolve_default_cdb_export_dir",
]
