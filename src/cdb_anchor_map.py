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
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .cdb_adapter_anchors import (
    MASTER_ADAPTER_ANCHOR_SPECS,
    _build_master_adapter_anchor_specs,
    _pairs,
)
from .cdb_anchor_specs import (
    AnchorDigestPair,
    CompositeAnchorDigestPair,
    StrKeyAnchorDigestPair,
    TableAnchorSpec,
    _validate_unique_anchor_specs,
)
from .cdb_base_anchors import _PHASE_C2_C3_ANCHOR_SPECS
from .cdb_export_anchors import (
    ALL_CDB_CATEGORIES,
    DEFAULT_ANCHOR_SPECS,
    EXPORT_CATEGORIES,
    OPTION_A_ANCHOR_SPECS,
)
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


def anchor_digest_str_key(key_value: str, text_value: str) -> str:
    """Compute the canonical typed length-delimited SHA-256 digest for a string PK."""
    if not isinstance(key_value, str):
        raise TypeError("anchor_digest_str_key requires a str key_value.")
    key_bytes = key_value.encode("utf-8")
    text_bytes = text_value.encode("utf-8")
    payload = (
        b"strkey:v1:"
        + str(len(key_bytes)).encode("ascii")
        + b":"
        + key_bytes
        + b"|"
        + text_bytes
    )
    return hashlib.sha256(payload).hexdigest()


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
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'v1!_%' ESCAPE '!' ORDER BY name"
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
        col_types = {str(r[1]): str(r[2] or "").strip().upper() or "BLOB" for r in pragma_rows}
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


class _SchemaIndex:
    """Index one snapshot. Exact projections need only one bucket per lookup."""

    def __init__(self, schemas: Sequence[_TableSchema]) -> None:
        self.by_name: dict[str, _TableSchema] = {}
        self.buckets: dict[tuple[int, ...], list[_TableSchema]] = {}
        self.minimums: dict[tuple[int, ...], list[_TableSchema]] = {}
        for schema in schemas:
            self.by_name[schema.table_name] = schema
            shape = (schema.col_count, len(schema.int_cols), len(schema.text_cols), len(schema.pk_cols))
            self.buckets.setdefault(shape, []).append(schema)

    def candidates(self, spec: TableAnchorSpec) -> list[_TableSchema]:
        shape = (spec.min_cols, spec.min_int_cols, spec.min_text_cols, spec.pk_arity)
        if spec.exact_shape:
            return self.buckets.get(shape, [])
        # Legacy specs permit wider tables. Retain deterministic physical name order.
        if shape not in self.minimums:
            matches = [
                schema
                for (total, ints, texts, arity), group in self.buckets.items()
                if arity == spec.pk_arity and total >= spec.min_cols
                and ints >= spec.min_int_cols and texts >= spec.min_text_cols
                for schema in group
            ]
            self.minimums[shape] = sorted(matches, key=lambda schema: schema.table_name)
        return self.minimums[shape]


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
    elif primary_pair in spec.str_column_anchors:
        primary_anchors = {
            pair.key_value: pair.sha256 for pair in spec.str_column_anchors[primary_pair]
        }
        primary_keys = tuple(primary_anchors.keys())
        placeholders = ", ".join("?" for _ in primary_keys)
        key_candidates = (schema.pk_cols[0],) if spec.pk_arity == 1 else ()

        for key_col in key_candidates:
            if key_col not in schema.text_cols:
                continue
            search_text_cols = tuple(tc for tc in schema.text_cols if tc != key_col)
            if not search_text_cols:
                continue
            select_cols = ", ".join(_quote_ident(c) for c in (key_col, *search_text_cols))
            rows = cursor.execute(
                f"SELECT {select_cols} FROM {_quote_ident(schema.table_name)} "
                f"WHERE {_quote_ident(key_col)} IN ({placeholders})",
                primary_keys,
            ).fetchall()
            if not rows:
                continue
            matched_keys_by_text: dict[str, set[str]] = {tc: set() for tc in search_text_cols}
            for row in rows:
                key_val = row[0]
                if not isinstance(key_val, str):
                    continue
                expected_digest = primary_anchors.get(key_val)
                if expected_digest is None:
                    continue
                for idx, text_col in enumerate(search_text_cols, start=1):
                    text_val = row[idx]
                    if (
                        isinstance(text_val, str)
                        and anchor_digest_str_key(key_val, text_val) == expected_digest
                    ):
                        matched_keys_by_text[text_col].add(key_val)
            winners = [
                tc for tc, hits in matched_keys_by_text.items() if len(hits) >= spec.min_anchor_hits
            ]
            if len(winners) > 1:
                return None, "ambiguous", (
                    f"Ambiguous primary string-key text match in {schema.table_name} for "
                    f"{spec.logical_name}.{spec.primary_anchor_text}: {len(winners)} columns matched"
                )
            if len(winners) == 1:
                if col_map is not None:
                    return None, "ambiguous", (
                        f"Ambiguous primary string key column match in {schema.table_name} for "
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

    # Resolve any additional (logical_str_key, logical_text_col) pairs.
    for (logical_key, logical_text), pairs in spec.str_column_anchors.items():
        if (logical_key, logical_text) == primary_pair:
            continue
        if logical_key not in col_map or logical_text in col_map:
            continue
        physical_key = col_map[logical_key]
        if physical_key not in schema.text_cols:
            return None, "secondary_miss", (
                f"Missing required string key column match in {schema.table_name} for "
                f"{spec.logical_name}.{logical_text}"
            )
        search_text_cols = tuple(tc for tc in schema.text_cols if tc != physical_key)
        anchor_map = {pair.key_value: pair.sha256 for pair in pairs}
        anchor_keys = tuple(anchor_map.keys())
        anchor_placeholders = ", ".join("?" for _ in anchor_keys)
        select_cols = ", ".join(_quote_ident(c) for c in (physical_key, *search_text_cols))
        rows = cursor.execute(
            f"SELECT {select_cols} FROM {_quote_ident(schema.table_name)} "
            f"WHERE {_quote_ident(physical_key)} IN ({anchor_placeholders})",
            anchor_keys,
        ).fetchall()
        matched_keys_by_text = {tc: set() for tc in search_text_cols}
        for row in rows:
            key_val = row[0]
            if not isinstance(key_val, str):
                continue
            expected_digest = anchor_map.get(key_val)
            if expected_digest is None:
                continue
            for idx, text_col in enumerate(search_text_cols, start=1):
                text_val = row[idx]
                if (
                    isinstance(text_val, str)
                    and anchor_digest_str_key(key_val, text_val) == expected_digest
                ):
                    matched_keys_by_text[text_col].add(key_val)
        winners = [
            tc for tc, hits in matched_keys_by_text.items() if len(hits) >= spec.min_anchor_hits
        ]
        if len(winners) > 1:
            return None, "ambiguous", (
                f"Ambiguous string-key text column match in {schema.table_name} for "
                f"{spec.logical_name}.{logical_text}: {len(winners)} columns matched"
            )
        if len(winners) != 1:
            return None, "secondary_miss", (
                f"Missing required string-key text column match in {schema.table_name} for "
                f"{spec.logical_name}.{logical_text}"
            )
        col_map[logical_text] = winners[0]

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
        if len(winners) > 1 and (not optional or spec.reject_ambiguous_values):
            return None, "ambiguous", (
                f"Ambiguous value column match in {schema.table_name} for "
                f"{spec.logical_name}.{logical_target}: {len(winners)} columns matched"
            )
        if optional:
            if len(winners) == 1:
                optional_claims.setdefault(winners[0], []).append(logical_target)
            continue
        if len(winners) != 1:
            return None, "secondary_miss", (
                f"Missing required value column match in {schema.table_name} for "
                f"{spec.logical_name}.{logical_target}"
            )
        col_map[logical_target] = winners[0]

    for physical, targets in optional_claims.items():
        if len(targets) == 1 and physical not in col_map.values():
            col_map[targets[0]] = physical
        elif spec.reject_ambiguous_values:
            return None, "ambiguous", (
                f"Conflicting value column claims in {schema.table_name} for {spec.logical_name}"
            )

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
        index = _SchemaIndex(schemas)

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
            candidates = index.candidates(spec)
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

            if secondary_miss_errors and (is_required or spec.exact_shape):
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
                    table: _unmapped_column_census(cursor, index.by_name[table], columns)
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
    "StrKeyAnchorDigestPair",
    "TableAnchorSpec",
    "anchor_digest",
    "anchor_digest_composite",
    "anchor_digest_str_key",
    "anchor_digest_value",
    "export_cdb_nonstory_texts",
    "format_cdb_export_summary",
    "resolve_cdb_anchor_map",
    "resolve_default_cdb_export_dir",
]
