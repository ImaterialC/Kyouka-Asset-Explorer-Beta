#!/usr/bin/env python3
"""Read-only structural + cryptographic anchor mapper and non-Story text exporter for 0003.cdb.

Locates and maps the 6 non-Story text tables (plus ``unit_data`` for optional
unit-name enrichment) inside any obfuscated ``v1_<hash>`` SQLite database
decoded from Coneshell V3 ``0003.cdb``, without Robo Ninon and resilient to
future ``v1_<hash>`` salt rotations.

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
import json
import os
import sqlite3
import stat
import tempfile
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from dataclasses import dataclass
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

EXPORT_CATEGORIES: tuple[str, ...] = ("homescreen", "guildhouse", "skill", "monster")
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
}


@dataclass(frozen=True)
class AnchorDigestPair:
    """One deterministic key -> SHA-256(f"{key}|{text}") anchor fingerprint."""

    key_value: int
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


def anchor_digest(key_value: int, text_value: str) -> str:
    """Compute the canonical SHA-256 anchor digest for a (key, text) pair."""
    payload = f"{int(key_value)}|{text_value}".encode("utf-8")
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


def _match_table_candidate(
    cursor: sqlite3.Cursor,
    schema: _TableSchema,
    spec: TableAnchorSpec,
) -> tuple[dict[str, str] | None, str | None]:
    """Attempt to resolve one candidate table against a TableAnchorSpec.

    Returns ``(column_map, ambiguity_reason)``.
    """
    primary_pair = (spec.primary_anchor_key, spec.primary_anchor_text)
    primary_anchors = {pair.key_value: pair.sha256 for pair in spec.column_anchors[primary_pair]}
    primary_keys = tuple(primary_anchors.keys())
    placeholders = ", ".join("?" for _ in primary_keys)
    key_candidates = (schema.pk_cols[0],) if spec.pk_arity == 1 else schema.pk_cols

    col_map: dict[str, str] | None = None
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
            return None, (
                f"Ambiguous primary text match in {schema.table_name} for "
                f"{spec.logical_name}.{spec.primary_anchor_text}: {len(winners)} columns matched"
            )
        if len(winners) == 1:
            if col_map is not None:
                return None, (
                    f"Ambiguous primary key column match in {schema.table_name} for "
                    f"{spec.logical_name}.{spec.primary_anchor_key}"
                )
            col_map = {
                spec.primary_anchor_key: key_col,
                spec.primary_anchor_text: winners[0],
            }

    if col_map is None:
        return None, None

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
                return None, (
                    f"Ambiguous text column match in {schema.table_name} for "
                    f"{spec.logical_name}.{logical_text}: {len(winners)} columns matched"
                )
            if len(winners) != 1:
                return None, (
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
                return None, (
                    f"Ambiguous key column match in {schema.table_name} for "
                    f"{spec.logical_name}.{logical_key}: {len(matched_int_cols)} columns matched"
                )
            if len(matched_int_cols) != 1:
                return None, (
                    f"Missing required key column match in {schema.table_name} for "
                    f"{spec.logical_name}.{logical_key}"
                )
            col_map[logical_key] = matched_int_cols[0]

    # Every logical column must resolve to a distinct physical column.
    if len(set(col_map.values())) != len(col_map):
        return None, f"Duplicate physical column mapping in {schema.table_name} for {spec.logical_name}"

    return col_map, None


def resolve_cdb_anchor_map(
    sqlite_path: str | Path,
    *,
    required_tables: Sequence[str] | None = None,
    anchor_specs: Sequence[TableAnchorSpec] | None = None,
    limits: ReadLimits = ReadLimits(),
) -> dict[str, Any]:
    """Resolve obfuscated ``v1_<hash>`` tables and columns via structural + SHA-256 anchors.

    Returns a dictionary containing ``status`` (``"passed"`` or ``"failed"``),
    ``resolved_tables``, ``unresolved_tables``, and ``warnings``.
    """
    active_specs = tuple(DEFAULT_ANCHOR_SPECS if anchor_specs is None else anchor_specs)
    path = Path(sqlite_path).expanduser()
    required_set = (
        set(required_tables)
        if required_tables is not None
        else {spec.logical_name for spec in active_specs if not spec.optional}
    )

    connection, _ticks = _open_readonly_sqlite(path, limits)
    try:
        cursor = connection.cursor()
        schemas = _load_v1_schemas(cursor)

        resolved_tables: dict[str, dict[str, Any]] = {}
        unresolved_tables: dict[str, dict[str, Any]] = {}
        warnings: list[str] = []

        for spec in active_specs:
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

            for schema in candidates:
                col_map, err = _match_table_candidate(cursor, schema, spec)
                if err is not None:
                    ambiguity_errors.append(err)
                    continue
                if col_map is None:
                    continue
                row_count = int(
                    cursor.execute(f"SELECT COUNT(*) FROM {_quote_ident(schema.table_name)}").fetchone()[0]
                )
                matched_entries.append((schema.table_name, row_count, col_map, schema.pk_cols))

            if ambiguity_errors and not matched_entries:
                reason = "; ".join(ambiguity_errors)
                if is_required:
                    unresolved_tables[spec.logical_name] = {
                        "reason": "ambiguous_mapping",
                        "message": reason,
                        "candidate_count": len(candidates),
                    }
                else:
                    warnings.append(f"Optional table {spec.logical_name} skipped: {reason}")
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
                continue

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
            if ambiguity_errors:
                warnings.extend(ambiguity_errors)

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
            "warnings": warnings,
        }
    finally:
        connection.set_progress_handler(None, 0)
        connection.close()


def _normalize_categories(categories: Sequence[str] | None) -> tuple[str, ...]:
    if categories is None:
        return EXPORT_CATEGORIES
    cleaned: list[str] = []
    for raw in categories:
        cat = str(raw).strip().lower()
        if not cat:
            continue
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

    by_category_counts: dict[str, dict[str, int]] = {}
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
                    for logical_table in table_names:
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
                                        spec.pk_columns[i]
                                        if i < len(spec.pk_columns)
                                        else inv_col_map.get(c, f"pk{i + 1}")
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

            by_category_counts[category] = {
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
        "anchor_resolution": {"status": "not_reached", "resolved_tables": {}, "unresolved_tables": {}},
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

        required_logical_tables = [
            tbl
            for category in selected_categories
            for tbl in CATEGORY_LOGICAL_TABLES[category]
        ]
        anchor_result = resolve_cdb_anchor_map(
            active_sqlite_path,
            required_tables=required_logical_tables,
            anchor_specs=active_specs,
            limits=limits,
        )
        report["anchor_resolution"] = {
            "status": anchor_result["status"],
            "v1_table_count": anchor_result["v1_table_count"],
            "resolved_tables": anchor_result["resolved_tables"],
            "unresolved_tables": anchor_result["unresolved_tables"],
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
    if by_cat:
        lines.append("Exported categories:")
        for cat, cat_counts in by_cat.items():
            lines.append(
                f"  - {cat}: {cat_counts.get('table_rows', 0):,} table rows -> "
                f"{cat_counts.get('exported_entries', 0):,} exported entries"
            )
    if report.get("export_dir"):
        lines.append(f"Export dir: {report['export_dir']}")
    if cdb_dec.get("output_sqlite_path"):
        reused_note = " (reused identical SHA-256)" if cdb_dec.get("output_sqlite_reused_identical") else ""
        lines.append(f"SQLite output: {cdb_dec['output_sqlite_path']}{reused_note}")
    if report.get("provenance_path"):
        lines.append(f"Provenance JSON: {report['provenance_path']}")
    if report.get("message"):
        lines.append(f"Message: {report['message']}")
    return "\n".join(lines)


__all__ = [
    "AnchorDigestPair",
    "CATEGORY_LOGICAL_TABLES",
    "CDB_EXPORT_TABLE_FIELDS",
    "DEFAULT_ANCHOR_SPECS",
    "EXPORT_CATEGORIES",
    "EXPORT_FORMATS",
    "PROVENANCE_FILENAME",
    "TableAnchorSpec",
    "anchor_digest",
    "export_cdb_nonstory_texts",
    "format_cdb_export_summary",
    "resolve_cdb_anchor_map",
    "resolve_default_cdb_export_dir",
]
