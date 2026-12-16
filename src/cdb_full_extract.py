#!/usr/bin/env python3
"""Read-only, schema-agnostic Japanese text extraction for Coneshell V3 0003.cdb.

Extracts all Japanese-bearing runtime SQLite ``TEXT`` cells from ordinary tables
in any decoded ``masterdata_master_0003.cdb`` SQLite database without relying on
``master.db`` or manual Tier 1 anchors. Supports both:

- ``tier1_plus_residual``: complementary to Tier 1 anchored export, subtracting
  exact ``(physical_table, physical_column)`` pairs exported by selected Tier 1
  categories across all verified twins so unmapped tables and residual JP columns
  on already-mapped Tier 1 tables are captured with zero overlap and zero gaps.
- ``full_jp``: 100% anchor-free standalone extraction of every Japanese-bearing
  runtime ``TEXT`` cell in the database.

Security and engineering contracts:
- Strictly read-only: opens SQLite via ``file:<uri>?mode=ro&immutable=1`` with
  ``PRAGMA query_only = ON`` and separate bounded ``set_progress_handler`` tick
  budgets per stage.
- Zero copyrighted game dialogue in source code or diagnostic reports:
  ``cdb_jp_coverage.json`` stores structural/volume metadata only and passes
  through a recursive zero-JP sanitizer.
- Zero silent drops: ``singleton``, ``divergent_bucket_peer``,
  ``ambiguous_bucket_peer``, and ``unexpected_name`` JP-bearing tables are always
  exported in full.
- Zero GUI/Tkinter/UnityPy imports.
"""
from __future__ import annotations

import csv
import hashlib
import heapq
import itertools
import json
import math
import os
import sqlite3
import stat
import struct
import tempfile
import time
from collections.abc import Mapping, Sequence, Set as AbstractSet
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
    _hash_staged_file,
    _is_reparse_or_symlink,
    _reject_link_components,
    _sqlite_uri,
)
from .translation_export import (
    JAPANESE_TEXT_GLOB,
    contains_japanese_text,
    spreadsheet_safe_cell,
)

EXPORT_SCOPES: tuple[str, ...] = ("tier1", "tier1_plus_residual", "full_jp")
COVERAGE_FILENAME = "cdb_jp_coverage.json"
RESIDUAL_EXPORT_STEM = "unmapped_jp"
FULL_EXPORT_STEM = "all_jp"

CDB_FULL_EXPORT_FIELDS: tuple[str, ...] = (
    "entry_id",
    "scope",
    "source_table",
    "obfuscated_table",
    "twin_status",
    "twin_count",
    "record_key",
    "field",
    "declared_type",
    "text_sha256",
    "source_text",
    "translation",
)

MAX_CELL_CACHE_BYTES = 8 * 1024 * 1024
MAX_CACHED_CELL_BYTES = 4096
MAX_TOTAL_COLUMN_PERMUTATIONS = 24
MAX_IN_MEMORY_SORT_ROWS = 20_000
MAX_IN_MEMORY_SORT_BYTES = 16 * 1024 * 1024
MAX_TRACKED_UNIQUE_STRINGS = 500_000

_MASK256 = (1 << 256) - 1
_COLUMN_SCAN_CHUNK_SIZE = 100
_BATCH_SIZE = 2000
_ROWID_ALIASES: tuple[str, ...] = ("_rowid_", "rowid", "oid")


def normalize_export_scope(scope: str | None) -> str:
    """Validate and normalize an M-04B export scope string."""
    if scope is None:
        return "tier1"
    cleaned = str(scope).strip().lower()
    if not cleaned:
        return "tier1"
    if cleaned not in EXPORT_SCOPES:
        raise CdbError(
            "export_config",
            f"Unknown export scope '{scope}'. Allowed: {', '.join(EXPORT_SCOPES)}.",
        )
    return cleaned


def export_stem_for_scope(export_scope: str) -> str | None:
    """Return the M-04B output filename stem for ``export_scope``, or None for ``tier1``."""
    scope = normalize_export_scope(export_scope)
    if scope == "tier1_plus_residual":
        return RESIDUAL_EXPORT_STEM
    if scope == "full_jp":
        return FULL_EXPORT_STEM
    return None


def _quote_ident(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def _normalize_sqlite_affinity(declared_type: str | None) -> str:
    """Determine SQLite column affinity using the 5 rules of SQLite section 3.1."""
    upper = (declared_type or "").upper()
    if "INT" in upper:
        return "INTEGER"
    if "CHAR" in upper or "CLOB" in upper or "TEXT" in upper:
        return "TEXT"
    if not upper or "BLOB" in upper:
        return "BLOB"
    if "REAL" in upper or "FLOA" in upper or "DOUB" in upper:
        return "REAL"
    return "NUMERIC"


def _canonical_cell(value: Any) -> tuple[str, Any]:
    """Return a type-exact, hashable canonical cell key.

    Distinguishes None, int, IEEE-754 float bits (0.0 vs -0.0 vs 0 vs 1.0 vs 1,
    and bit-identical NaNs), str, and bytes.
    """
    if value is None:
        return ("N", b"")
    if isinstance(value, bool):
        return ("I", int(value))
    if isinstance(value, int):
        return ("I", value)
    if isinstance(value, float):
        return ("F", struct.pack("!d", value))
    if isinstance(value, str):
        return ("T", value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return ("B", bytes(value))
    return ("T", str(value))


def _encode_canonical_cell(value: Any) -> bytes:
    """Serialize one SQLite runtime scalar value losslessly with explicit type tag."""
    if value is None:
        return b"N"
    if isinstance(value, bool):
        value = int(value)
    if isinstance(value, int):
        if -(1 << 63) <= value < (1 << 63):
            return b"I" + struct.pack("!q", value)
        raw = str(value).encode("ascii")
        return b"J" + struct.pack("!I", len(raw)) + raw
    if isinstance(value, float):
        return b"F" + struct.pack("!d", value)
    if isinstance(value, str):
        raw = value.encode("utf-8")
        return b"T" + struct.pack("!I", len(raw)) + raw
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        return b"B" + struct.pack("!I", len(raw)) + raw
    raw = str(value).encode("utf-8")
    return b"T" + struct.pack("!I", len(raw)) + raw


def _encode_canonical_row(values: Sequence[Any]) -> bytes:
    return b"".join(_encode_canonical_cell(v) for v in values)


def _decode_canonical_row(encoded: bytes) -> tuple[Any, ...]:
    """Decode a canonical row serialized by ``_encode_canonical_row``."""
    values: list[Any] = []
    offset = 0
    total = len(encoded)
    while offset < total:
        tag = encoded[offset : offset + 1]
        offset += 1
        if tag == b"N":
            values.append(None)
        elif tag == b"I":
            values.append(struct.unpack_from("!q", encoded, offset)[0])
            offset += 8
        elif tag == b"J":
            size = struct.unpack_from("!I", encoded, offset)[0]
            offset += 4
            values.append(int(encoded[offset : offset + size].decode("ascii")))
            offset += size
        elif tag == b"F":
            values.append(struct.unpack_from("!d", encoded, offset)[0])
            offset += 8
        elif tag == b"T":
            size = struct.unpack_from("!I", encoded, offset)[0]
            offset += 4
            values.append(encoded[offset : offset + size].decode("utf-8"))
            offset += size
        elif tag == b"B":
            size = struct.unpack_from("!I", encoded, offset)[0]
            offset += 4
            values.append(encoded[offset : offset + size])
            offset += size
        else:
            raise ValueError(f"Unknown canonical cell tag: {tag!r}")
    return tuple(values)


def _escape_entry_id_part(part: str) -> str:
    """Percent-escape '%' and ':' so composite 'table:pk:col' entry IDs are injective."""
    return part.replace("%", "%25").replace(":", "%3A")


def _canonical_pk_scalar_json(value: Any) -> Any:
    """Convert any SQLite PK scalar to a collision-free JSON-serializable value."""
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return {"__float_bits__": struct.pack("!d", value).hex()}
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"__bytes__": bytes(value).hex()}
    if isinstance(value, str):
        return value
    return str(value)


def _format_pk_tokens(pk_cols: Sequence[str], pk_vals: Sequence[Any]) -> tuple[str, str]:
    """Return deterministic, collision-free ``(pk_token, record_key)`` for a PK tuple."""
    if pk_vals and all(not isinstance(v, bool) and isinstance(v, int) for v in pk_vals):
        if len(pk_vals) == 1:
            return str(pk_vals[0]), f"{pk_cols[0]}={pk_vals[0]}"
        pk_token = "|".join(str(v) for v in pk_vals)
        record_key = ",".join(f"{col}={v}" for col, v in zip(pk_cols, pk_vals))
        return pk_token, record_key

    encoded_vals = [_canonical_pk_scalar_json(v) for v in pk_vals]
    pk_token = json.dumps(
        encoded_vals, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    )
    record_key = ",".join(
        f"{col}={json.dumps(ev, ensure_ascii=False, separators=(',', ':'), sort_keys=True)}"
        for col, ev in zip(pk_cols, encoded_vals)
    )
    return pk_token, record_key


def _resolve_rowid_alias(all_cols: Sequence[str]) -> str | None:
    """Return the first unshadowed SQLite rowid alias, or None if all 3 are shadowed."""
    lowered = {col.casefold() for col in all_cols}
    for alias in _ROWID_ALIASES:
        if alias not in lowered:
            return alias
    return None


def _sanitize_no_jp(obj: Any) -> Any:
    """Recursively sanitize dynamic strings so diagnostics never emit raw JP text."""
    if isinstance(obj, str):
        if contains_japanese_text(obj):
            digest = hashlib.sha256(obj.encode("utf-8")).hexdigest()[:12]
            return f"redacted_jp_{digest}"
        return obj
    if isinstance(obj, dict):
        return {
            (_sanitize_no_jp(k) if isinstance(k, str) else k): _sanitize_no_jp(v)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_sanitize_no_jp(item) for item in obj]
    if isinstance(obj, tuple):
        return [_sanitize_no_jp(item) for item in obj]
    return obj


def _open_readonly_sqlite(
    sqlite_path: Path,
    limits: ReadLimits,
    *,
    stage: str = "full_jp_extract",
) -> tuple[sqlite3.Connection, dict[str, int]]:
    _reject_link_components(sqlite_path)
    st = sqlite_path.lstat()
    if _is_reparse_or_symlink(sqlite_path) or not stat.S_ISREG(st.st_mode):
        raise CdbError(stage, "Decoded SQLite input must be a regular non-symlink file.")
    with sqlite_path.open("rb") as stream:
        if stream.read(len(SQLITE_MAGIC)) != SQLITE_MAGIC:
            raise CdbError(stage, "Input file is not a valid SQLite 3 database.")

    connection = sqlite3.connect(_sqlite_uri(sqlite_path), uri=True)
    ticks = {"count": 0}

    def _bounded_progress() -> int:
        ticks["count"] += 1
        return 1 if ticks["count"] > limits.max_sqlite_progress_ticks else 0

    try:
        connection.set_progress_handler(_bounded_progress, 1_000)
        connection.execute("PRAGMA query_only = ON")
    except sqlite3.OperationalError as exc:
        for item in staged_promotions:
            item[0].unlink(missing_ok=True)
        for temp_path, _final_path, _filename, _fmt in temp_items:
            temp_path.unlink(missing_ok=True)
        if coverage_temp_path is not None:
            coverage_temp_path.unlink(missing_ok=True)
        if export_ticks["count"] > limits.max_sqlite_progress_ticks:
            raise CdbError(
                "full_jp_export",
                f"SQLite export aborted after exceeding max_sqlite_progress_ticks ({limits.max_sqlite_progress_ticks}).",
            ) from exc
        raise
    except Exception:
        connection.set_progress_handler(None, 0)
        connection.close()
        raise
    return connection, ticks


@dataclass(frozen=True)
class DiscoveredTable:
    """Schema and confirmed Japanese-bearing column metadata for one physical table."""

    table_name: str
    is_v1: bool
    row_count: int
    all_cols: tuple[str, ...]
    col_types: Mapping[str, str]
    col_affinities: tuple[str, ...]
    pk_cols: tuple[str, ...]
    pk_affinities: tuple[str, ...]
    confirmed_jp_cols: tuple[str, ...]
    remaining_jp_cols: tuple[str, ...]
    excluded_tier1_cols: tuple[str, ...]
    tier1_logical_table: str | None = None

    @property
    def col_count(self) -> int:
        return len(self.all_cols)

    @property
    def pk_arity(self) -> int:
        return len(self.pk_cols)

    @property
    def structural_bucket_key(self) -> tuple[Any, ...]:
        return (
            self.row_count,
            self.col_count,
            self.pk_arity,
            tuple(sorted(self.col_affinities)),
            tuple(sorted(self.pk_affinities)),
        )


@dataclass
class DiscoveryResult:
    """Complete Stage 1 physical inventory and candidate JP-bearing tables."""

    ordinary_table_count: int = 0
    sqlite_internal_tables: list[str] = field(default_factory=list)
    skipped_views: list[str] = field(default_factory=list)
    skipped_virtual_tables: list[str] = field(default_factory=list)
    skipped_shadow_tables: list[str] = field(default_factory=list)
    v1_table_count: int = 0
    unexpected_name_tables: list[str] = field(default_factory=list)
    empty_table_count: int = 0
    non_empty_table_count: int = 0
    jp_bearing_physical_tables: int = 0
    jp_bearing_v1_tables: int = 0
    jp_bearing_unexpected_name_tables: int = 0
    non_text_affinity_jp_columns: int = 0
    tier1_exported_jp_physical_columns: int = 0
    tier1_residual_jp_physical_columns: int = 0
    candidate_tables: list[DiscoveredTable] = field(default_factory=list)
    discovery_ticks: int = 0


@dataclass(frozen=True)
class CanonicalTableGroup:
    """One verified canonical table group ready for streaming export."""

    canonical_table: DiscoveredTable
    twin_tables: tuple[str, ...]
    twin_status: str
    origin: str


@dataclass
class DedupResult:
    """Complete Stage 2+3 deduplication groups and diagnostics."""

    groups: list[CanonicalTableGroup] = field(default_factory=list)
    candidate_physical_tables: int = 0
    exact_duplicate_groups: int = 0
    largest_group_size: int = 0
    structural_buckets_ge2: int = 0
    by_classification: dict[str, int] = field(
        default_factory=lambda: {
            "verified_pair": 0,
            "multi_identical": 0,
            "singleton": 0,
            "divergent_bucket_peer": 0,
            "ambiguous_bucket_peer": 0,
            "unexpected_name": 0,
        }
    )
    multi_identical_groups: list[dict[str, Any]] = field(default_factory=list)
    singleton_tables: list[dict[str, Any]] = field(default_factory=list)
    divergent_buckets: list[dict[str, Any]] = field(default_factory=list)
    ambiguous_buckets: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dedup_ticks: int = 0


def _confirm_column_has_jp(
    cursor: sqlite3.Cursor,
    table_name: str,
    col_name: str,
) -> bool:
    """Verify at least one candidate runtime TEXT cell matches contains_japanese_text()."""
    q_tbl = _quote_ident(table_name)
    q_col = _quote_ident(col_name)
    rows_cur = cursor.connection.cursor()
    try:
        rows_cur.execute(
            f"SELECT {q_col} FROM {q_tbl} "
            f"WHERE typeof({q_col}) = 'text' AND ({q_col} GLOB ?1 OR instr({q_col}, char(0)) > 0)",
            (JAPANESE_TEXT_GLOB,),
        )
        while True:
            batch = rows_cur.fetchmany(256)
            if not batch:
                break
            for (val,) in batch:
                if isinstance(val, str) and contains_japanese_text(val):
                    return True
    finally:
        rows_cur.close()
    return False


def discover_jp_tables(
    sqlite_path: Path,
    limits: ReadLimits,
    *,
    excluded_table_columns: Mapping[str, AbstractSet[str]] | None = None,
    tier1_logical_by_phys: Mapping[str, str] | None = None,
) -> DiscoveryResult:
    """Stage 1: single-pass ``table_xinfo`` inventory and NUL-safe JP column discovery."""
    excluded_map = excluded_table_columns or {}
    logical_map = tier1_logical_by_phys or {}
    result = DiscoveryResult()

    connection, ticks = _open_readonly_sqlite(sqlite_path, limits, stage="full_jp_discovery")
    cursor = connection.cursor()
    try:
        ordinary_tables: list[str] = []
        try:
            table_list_rows = cursor.execute("PRAGMA table_list").fetchall()
        except sqlite3.OperationalError:
            if ticks["count"] > limits.max_sqlite_progress_ticks:
                raise
            master_rows = cursor.execute(
                "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
            ).fetchall()
            for obj_type, name, sql_text in master_rows:
                obj_type_s = str(obj_type or "").lower()
                name_s = str(name or "")
                if obj_type_s == "view":
                    result.skipped_views.append(name_s)
                    continue
                if obj_type_s != "table":
                    continue
                if name_s.startswith("sqlite_"):
                    result.sqlite_internal_tables.append(name_s)
                    continue
                if sql_text and str(sql_text).lstrip().upper().startswith("CREATE VIRTUAL TABLE"):
                    result.skipped_virtual_tables.append(name_s)
                    continue
                ordinary_tables.append(name_s)
        else:
            main_rows = sorted(
                (r for r in table_list_rows if str(r[0] or "").lower() == "main"),
                key=lambda r: (str(r[2] or "").lower(), str(r[1] or "")),
            )
            for _schema, name, obj_type, *_rest in main_rows:
                obj_type_s = str(obj_type or "").lower()
                name_s = str(name or "")
                if name_s.startswith("sqlite_"):
                    result.sqlite_internal_tables.append(name_s)
                    continue
                if obj_type_s == "view":
                    result.skipped_views.append(name_s)
                    continue
                if obj_type_s == "virtual":
                    result.skipped_virtual_tables.append(name_s)
                    continue
                if obj_type_s == "shadow":
                    result.skipped_shadow_tables.append(name_s)
                    continue
                if obj_type_s != "table":
                    continue
                ordinary_tables.append(name_s)
            ordinary_tables.sort()

        result.ordinary_table_count = len(ordinary_tables)

        for table_name in ordinary_tables:
            is_v1 = table_name.startswith("v1_")
            if is_v1:
                result.v1_table_count += 1
            else:
                result.unexpected_name_tables.append(table_name)

            xinfo_rows = cursor.execute(
                f"PRAGMA table_xinfo({_quote_ident(table_name)})"
            ).fetchall()
            # hidden: 0=ordinary, 2=virtual generated, 3=stored generated (all selectable)
            selectable = [r for r in xinfo_rows if int(r[6] or 0) in (0, 2, 3)]
            all_cols = tuple(str(r[1]) for r in selectable)
            col_types = {str(r[1]): str(r[2] or "") for r in selectable}
            col_affinities = tuple(
                _normalize_sqlite_affinity(str(r[2] or "")) for r in selectable
            )
            pk_rows = sorted(
                (r for r in selectable if int(r[5] or 0) > 0),
                key=lambda r: int(r[5]),
            )
            pk_cols = tuple(str(r[1]) for r in pk_rows)
            pk_affinities = tuple(
                _normalize_sqlite_affinity(str(r[2] or "")) for r in pk_rows
            )

            q_tbl = _quote_ident(table_name)
            if not all_cols:
                row_count = int(cursor.execute(f"SELECT COUNT(*) FROM {q_tbl}").fetchone()[0] or 0)
                if row_count == 0:
                    result.empty_table_count += 1
                else:
                    result.non_empty_table_count += 1
                continue

            # Single-pass C-level prefilter (chunked at 100 columns for ultra-wide tables).
            row_count = 0
            candidate_cols: list[str] = []
            for chunk_start in range(0, len(all_cols), _COLUMN_SCAN_CHUNK_SIZE):
                chunk = all_cols[chunk_start : chunk_start + _COLUMN_SCAN_CHUNK_SIZE]
                sum_exprs = [
                    (
                        f"SUM(CASE WHEN typeof({_quote_ident(col)}) = 'text' "
                        f"AND ({_quote_ident(col)} GLOB ?1 OR instr({_quote_ident(col)}, char(0)) > 0) "
                        f"THEN 1 ELSE 0 END)"
                    )
                    for col in chunk
                ]
                if chunk_start == 0:
                    sql = f"SELECT COUNT(*), {', '.join(sum_exprs)} FROM {q_tbl}"
                    row = cursor.execute(sql, (JAPANESE_TEXT_GLOB,)).fetchone()
                    row_count = int((row[0] if row else 0) or 0)
                    if row_count == 0:
                        break
                    counts = row[1:] if row else ()
                else:
                    sql = f"SELECT {', '.join(sum_exprs)} FROM {q_tbl}"
                    counts = cursor.execute(sql, (JAPANESE_TEXT_GLOB,)).fetchone() or ()

                for col, raw_cnt in zip(chunk, counts):
                    if int(raw_cnt or 0) > 0:
                        candidate_cols.append(col)

            if row_count == 0:
                result.empty_table_count += 1
                continue
            result.non_empty_table_count += 1

            if not candidate_cols:
                continue

            # Authoritative Python confirmation via contains_japanese_text().
            confirmed_jp_cols = tuple(
                col
                for col in candidate_cols
                if _confirm_column_has_jp(cursor, table_name, col)
            )
            if not confirmed_jp_cols:
                continue

            result.jp_bearing_physical_tables += 1
            if is_v1:
                result.jp_bearing_v1_tables += 1
            else:
                result.jp_bearing_unexpected_name_tables += 1

            affinity_by_col = dict(zip(all_cols, col_affinities))
            for col in confirmed_jp_cols:
                if affinity_by_col.get(col) != "TEXT":
                    result.non_text_affinity_jp_columns += 1

            excluded_set = excluded_map.get(table_name, frozenset())
            excluded_in_jp = tuple(col for col in confirmed_jp_cols if col in excluded_set)
            remaining_jp_cols = tuple(col for col in confirmed_jp_cols if col not in excluded_set)
            tier1_logical = logical_map.get(table_name)

            result.tier1_exported_jp_physical_columns += len(excluded_in_jp)
            if tier1_logical is not None or excluded_set:
                result.tier1_residual_jp_physical_columns += len(remaining_jp_cols)

            if not remaining_jp_cols:
                continue

            result.candidate_tables.append(
                DiscoveredTable(
                    table_name=table_name,
                    is_v1=is_v1,
                    row_count=row_count,
                    all_cols=all_cols,
                    col_types=col_types,
                    col_affinities=col_affinities,
                    pk_cols=pk_cols,
                    pk_affinities=pk_affinities,
                    confirmed_jp_cols=confirmed_jp_cols,
                    remaining_jp_cols=remaining_jp_cols,
                    excluded_tier1_cols=excluded_in_jp,
                    tier1_logical_table=tier1_logical,
                )
            )

        result.discovery_ticks = ticks["count"]
        return result
    except sqlite3.OperationalError as exc:
        if ticks["count"] > limits.max_sqlite_progress_ticks:
            raise CdbError(
                "full_jp_discovery",
                f"SQLite discovery aborted after exceeding max_sqlite_progress_ticks ({limits.max_sqlite_progress_ticks}).",
            ) from exc
        raise
    finally:
        cursor.close()
        connection.set_progress_handler(None, 0)
        connection.close()


@dataclass
class _TableStage2Profile:
    """Column-multiset signatures and PK runtime diagnostics from one table scan."""

    table: DiscoveredTable
    col_sigs: tuple[tuple[str, bool, int], ...]
    sorted_table_sig: tuple[tuple[str, bool, int], ...]
    pk_has_null: bool
    pk_all_int: bool


def _compute_stage2_profile(
    cursor: sqlite3.Cursor,
    table: DiscoveredTable,
) -> _TableStage2Profile:
    """Compute 256-bit additive multiset column signatures with a byte-bounded cell cache."""
    col_count = table.col_count
    pk_set = set(table.pk_cols)
    pk_indices = tuple(idx for idx, col in enumerate(table.all_cols) if col in pk_set)
    col_sums = [0] * col_count
    pk_has_null = False
    pk_all_int = True

    cell_cache: dict[tuple[str, Any], int] = {}
    cache_bytes = 0

    select_sql = ", ".join(_quote_ident(c) for c in table.all_cols)
    rows_cur = cursor.connection.cursor()
    try:
        rows_cur.execute(f"SELECT {select_sql} FROM {_quote_ident(table.table_name)}")
        while True:
            batch = rows_cur.fetchmany(_BATCH_SIZE)
            if not batch:
                break
            for row in batch:
                for pk_idx in pk_indices:
                    pk_val = row[pk_idx]
                    if pk_val is None:
                        pk_has_null = True
                        pk_all_int = False
                    elif isinstance(pk_val, bool) or not isinstance(pk_val, int):
                        pk_all_int = False

                for idx, val in enumerate(row):
                    key = _canonical_cell(val)
                    hashed = cell_cache.get(key)
                    if hashed is None:
                        encoded = _encode_canonical_cell(val)
                        hashed = int.from_bytes(
                            hashlib.blake2b(encoded, digest_size=32).digest(), "big"
                        )
                        est_bytes = len(encoded) + 96
                        if len(encoded) <= MAX_CACHED_CELL_BYTES:
                            if cache_bytes + est_bytes > MAX_CELL_CACHE_BYTES:
                                cell_cache.clear()
                                cache_bytes = 0
                            cell_cache[key] = hashed
                            cache_bytes += est_bytes
                    col_sums[idx] = (col_sums[idx] + hashed) & _MASK256
    finally:
        rows_cur.close()

    col_sigs = tuple(
        (table.col_affinities[idx], table.all_cols[idx] in pk_set, col_sums[idx])
        for idx in range(col_count)
    )
    return _TableStage2Profile(
        table=table,
        col_sigs=col_sigs,
        sorted_table_sig=tuple(sorted(col_sigs)),
        pk_has_null=pk_has_null,
        pk_all_int=pk_all_int,
    )


def _pk_ordered_col_order(
    cursor: sqlite3.Cursor,
    profile: _TableStage2Profile,
    canonical_pk_indices: tuple[int, ...],
) -> tuple[str, ...]:
    """Build deterministic canonical column order using PK-aligned digests for tied non-PK cols."""
    sig_groups: dict[tuple[str, bool, int], list[int]] = {}
    for idx, sig in enumerate(profile.col_sigs):
        sig_groups.setdefault(sig, []).append(idx)

    ordered_cols: list[str] = []
    pk_col_names = tuple(profile.table.all_cols[idx] for idx in canonical_pk_indices)
    order_sql = ", ".join(f"{_quote_ident(c)} ASC" for c in pk_col_names)

    for sig in sorted(sig_groups.keys()):
        indices = sig_groups[sig]
        if len(indices) == 1:
            ordered_cols.append(profile.table.all_cols[indices[0]])
            continue
        # Disambiguate tied columns in O(m log m) by hashing each column in canonical PK order.
        tied_names = tuple(profile.table.all_cols[idx] for idx in indices)
        digests = [hashlib.sha256() for _ in tied_names]
        select_sql = ", ".join(_quote_ident(c) for c in tied_names)
        rows_cur = cursor.connection.cursor()
        try:
            rows_cur.execute(
                f"SELECT {select_sql} FROM {_quote_ident(profile.table.table_name)} "
                f"ORDER BY {order_sql}"
            )
            while True:
                batch = rows_cur.fetchmany(_BATCH_SIZE)
                if not batch:
                    break
                for row in batch:
                    for col_i, val in enumerate(row):
                        digests[col_i].update(_encode_canonical_cell(val))
        finally:
            rows_cur.close()
        ranked = sorted(
            zip((d.digest() for d in digests), tied_names),
            key=lambda item: item[0],
        )
        ordered_cols.extend(col_name for _dig, col_name in ranked)
    return tuple(ordered_cols)


def _streaming_pk_tables_equal(
    connection: sqlite3.Connection,
    table_a: str,
    cols_a: Sequence[str],
    pks_a: Sequence[str],
    table_b: str,
    cols_b: Sequence[str],
    pks_b: Sequence[str],
) -> bool | None:
    """Compare two tables side-by-side in canonical PK order.

    Returns ``True``/``False`` for exact equality, or ``None`` if a PK tie or
    non-strict ordering is detected so the caller falls back to sorted row comparison.
    """
    sel_a = ", ".join(_quote_ident(c) for c in (*pks_a, *cols_a))
    ord_a = ", ".join(f"{_quote_ident(c)} ASC" for c in pks_a)
    sel_b = ", ".join(_quote_ident(c) for c in (*pks_b, *cols_b))
    ord_b = ", ".join(f"{_quote_ident(c)} ASC" for c in pks_b)
    pk_n = len(pks_a)

    cur_a = connection.execute(f"SELECT {sel_a} FROM {_quote_ident(table_a)} ORDER BY {ord_a}")
    cur_b = connection.execute(f"SELECT {sel_b} FROM {_quote_ident(table_b)} ORDER BY {ord_b}")
    prev_pk_a: tuple[int, ...] | None = None
    prev_pk_b: tuple[int, ...] | None = None
    try:
        while True:
            batch_a = cur_a.fetchmany(_BATCH_SIZE)
            batch_b = cur_b.fetchmany(_BATCH_SIZE)
            if len(batch_a) != len(batch_b):
                return False
            if not batch_a:
                return True
            for row_a, row_b in zip(batch_a, batch_b):
                pk_a = row_a[:pk_n]
                pk_b = row_b[:pk_n]
                if prev_pk_a is not None and not (prev_pk_a < pk_a):
                    return None
                if prev_pk_b is not None and not (prev_pk_b < pk_b):
                    return None
                prev_pk_a = pk_a
                prev_pk_b = pk_b
                if pk_a != pk_b:
                    return False
                for val_a, val_b in zip(row_a[pk_n:], row_b[pk_n:]):
                    if _canonical_cell(val_a) != _canonical_cell(val_b):
                        return False
    finally:
        cur_a.close()
        cur_b.close()


def _iter_sorted_canonical_rows(
    connection: sqlite3.Connection,
    table_name: str,
    ordered_cols: Sequence[str],
    row_count: int,
    temp_dir: Path,
):
    """Yield canonical encoded rows in sorted byte order (in-memory or external merge-sort)."""
    del row_count  # Row and byte bounds are enforced dynamically during streaming.
    select_sql = ", ".join(_quote_ident(c) for c in ordered_cols)
    cur = connection.execute(f"SELECT {select_sql} FROM {_quote_ident(table_name)}")

    run_paths: list[Path] = []
    chunk_rows: list[bytes] = []
    chunk_bytes = 0
    run_idx = 0

    def _spill_chunk() -> None:
        nonlocal chunk_bytes, run_idx
        chunk_rows.sort()
        run_path = temp_dir / f"run_{id(ordered_cols)}_{run_idx}.bin"
        with run_path.open("wb") as fh:
            for item in chunk_rows:
                fh.write(struct.pack("!I", len(item)))
                fh.write(item)
        run_paths.append(run_path)
        chunk_rows.clear()
        chunk_bytes = 0
        run_idx += 1

    try:
        while True:
            batch = cur.fetchmany(_BATCH_SIZE)
            if not batch:
                break
            for row in batch:
                encoded = _encode_canonical_row(row)
                chunk_rows.append(encoded)
                chunk_bytes += len(encoded)
                if (
                    len(chunk_rows) >= MAX_IN_MEMORY_SORT_ROWS
                    or chunk_bytes >= MAX_IN_MEMORY_SORT_BYTES
                ):
                    _spill_chunk()
        if not run_paths:
            chunk_rows.sort()
            yield from chunk_rows
            return
        if chunk_rows:
            _spill_chunk()
    finally:
        cur.close()

    def _read_run(path: Path):
        with path.open("rb") as fh:
            while True:
                hdr = fh.read(4)
                if not hdr:
                    break
                size = struct.unpack("!I", hdr)[0]
                yield fh.read(size)

    try:
        yield from heapq.merge(*(_read_run(p) for p in run_paths))
    finally:
        for p in run_paths:
            p.unlink(missing_ok=True)


def _sorted_tables_equal(
    connection: sqlite3.Connection,
    table_a: str,
    cols_a: Sequence[str],
    table_b: str,
    cols_b: Sequence[str],
    row_count: int,
) -> bool:
    """Exact byte-for-byte comparison of two tables' sorted canonical typed-row multisets."""
    with tempfile.TemporaryDirectory(prefix="kyouka-cdb-sort-") as tmp_name:
        tmp_dir = Path(tmp_name)
        iter_a = _iter_sorted_canonical_rows(connection, table_a, cols_a, row_count, tmp_dir)
        iter_b = _iter_sorted_canonical_rows(connection, table_b, cols_b, row_count, tmp_dir)
        sentinel = object()
        for row_a, row_b in itertools.zip_longest(iter_a, iter_b, fillvalue=sentinel):
            if row_a is sentinel or row_b is sentinel or row_a != row_b:
                return False
        return True


def _class_is_uniform_per_row(
    cursor: sqlite3.Cursor,
    table_name: str,
    col_names: Sequence[str],
) -> bool:
    """Return True if every row has identical canonical values across ``col_names``."""
    if len(col_names) <= 1:
        return True
    select_sql = ", ".join(_quote_ident(c) for c in col_names)
    cur = cursor.connection.cursor()
    try:
        cur.execute(f"SELECT {select_sql} FROM {_quote_ident(table_name)}")
        while True:
            batch = cur.fetchmany(_BATCH_SIZE)
            if not batch:
                break
            for row in batch:
                first = _canonical_cell(row[0])
                for val in row[1:]:
                    if _canonical_cell(val) != first:
                        return False
    finally:
        cur.close()
    return True


def _build_non_pk_column_permutations(
    cursor: sqlite3.Cursor,
    profile: _TableStage2Profile,
) -> list[tuple[str, ...]] | None:
    """Build all candidate column orderings for a non-fast-PK table, capped globally.

    Returns ``None`` if the global permutation product exceeds
    ``MAX_TOTAL_COLUMN_PERMUTATIONS``.
    """
    sig_groups: dict[tuple[str, bool, int], list[str]] = {}
    for idx, sig in enumerate(profile.col_sigs):
        sig_groups.setdefault(sig, []).append(profile.table.all_cols[idx])

    block_choices: list[list[tuple[str, ...]]] = []
    total_product = 1
    for sig in sorted(sig_groups.keys()):
        cols = sig_groups[sig]
        if len(cols) == 1 or _class_is_uniform_per_row(cursor, profile.table.table_name, cols):
            block_choices.append([tuple(cols)])
            continue
        fact = math.factorial(len(cols))
        total_product *= fact
        if total_product > MAX_TOTAL_COLUMN_PERMUTATIONS:
            return None
        block_choices.append(list(itertools.permutations(cols)))

    orderings: list[tuple[str, ...]] = []
    for combo in itertools.product(*block_choices):
        flat: list[str] = []
        for part in combo:
            flat.extend(part)
        orderings.append(tuple(flat))
    return orderings


def deduplicate_jp_tables(
    sqlite_path: Path,
    discovery: DiscoveryResult,
    limits: ReadLimits,
) -> DedupResult:
    """Stages 2 & 3: anchor-free structural bucketing and exact row-multiset dedup."""
    result = DedupResult(candidate_physical_tables=len(discovery.candidate_tables))

    v1_candidates: list[DiscoveredTable] = []
    for table in discovery.candidate_tables:
        if not table.is_v1:
            result.groups.append(
                CanonicalTableGroup(
                    canonical_table=table,
                    twin_tables=(table.table_name,),
                    twin_status="unexpected_name",
                    origin="unexpected_table",
                )
            )
            result.by_classification["unexpected_name"] += 1
            result.warnings.append(
                f"Unexpected non-v1 JP-bearing table '{_sanitize_no_jp(table.table_name)}' "
                "excluded from twin dedup and exported in full."
            )
        else:
            v1_candidates.append(table)

    structural_buckets: dict[tuple[Any, ...], list[DiscoveredTable]] = {}
    for table in v1_candidates:
        structural_buckets.setdefault(table.structural_bucket_key, []).append(table)

    connection, ticks = _open_readonly_sqlite(sqlite_path, limits, stage="full_jp_dedup")
    try:
        cursor = connection.cursor()

        for struct_key in sorted(structural_buckets.keys()):
            bucket = sorted(structural_buckets[struct_key], key=lambda t: t.table_name)
            if len(bucket) == 1:
                only = bucket[0]
                origin = (
                    "tier1_residual_column"
                    if (only.tier1_logical_table is not None or only.excluded_tier1_cols)
                    else "residual_unmapped"
                )
                result.groups.append(
                    CanonicalTableGroup(
                        canonical_table=only,
                        twin_tables=(only.table_name,),
                        twin_status="singleton",
                        origin=origin,
                    )
                )
                result.by_classification["singleton"] += 1
                result.singleton_tables.append(
                    {
                        "table": only.table_name,
                        "row_count": only.row_count,
                        "col_count": only.col_count,
                        "pk_arity": only.pk_arity,
                    }
                )
                result.warnings.append(
                    f"Singleton JP-bearing v1 table {only.table_name} has no twin; exported in full."
                )
                continue

            result.structural_buckets_ge2 += 1

            # Stage 2: compute column-multiset signatures for all tables in structural bucket.
            profiles = [_compute_stage2_profile(cursor, tbl) for tbl in bucket]
            sub_buckets: dict[tuple[tuple[str, bool, int], ...], list[_TableStage2Profile]] = {}
            for prof in profiles:
                sub_buckets.setdefault(prof.sorted_table_sig, []).append(prof)

            for sub_key in sorted(sub_buckets.keys()):
                sub_profiles = sorted(
                    sub_buckets[sub_key], key=lambda p: p.table.table_name
                )
                if len(sub_profiles) == 1:
                    lone = sub_profiles[0].table
                    origin = (
                        "tier1_residual_column"
                        if (lone.tier1_logical_table is not None or lone.excluded_tier1_cols)
                        else "residual_unmapped"
                    )
                    result.groups.append(
                        CanonicalTableGroup(
                            canonical_table=lone,
                            twin_tables=(lone.table_name,),
                            twin_status="divergent_bucket_peer",
                            origin=origin,
                        )
                    )
                    result.by_classification["divergent_bucket_peer"] += 1
                    result.divergent_buckets.append(
                        {
                            "reason": "stage2_column_signature_mismatch",
                            "tables": [lone.table_name],
                            "structural_peer_count": len(bucket),
                            "row_count": lone.row_count,
                            "col_count": lone.col_count,
                            "pk_arity": lone.pk_arity,
                        }
                    )
                    result.warnings.append(
                        f"Divergent structural peer {lone.table_name} (bucket size {len(bucket)}) "
                        "exported in full."
                    )
                    continue

                # Stage 3: exact row-multiset verification inside identical column-sig sub-bucket.
                sample_prof = sub_profiles[0]
                pk_sigs = [sig for sig in sample_prof.col_sigs if sig[1]]
                pks_unique_sig = len(pk_sigs) == len(set(pk_sigs)) and len(pk_sigs) > 0
                fast_pk_eligible = (
                    pks_unique_sig
                    and all((not p.pk_has_null) and p.pk_all_int for p in sub_profiles)
                )

                cliques: list[list[_TableStage2Profile]] = []
                ambiguous = False

                if fast_pk_eligible:
                    # Canonical PK order by col_sig (independent of physical PRAGMA ordinal).
                    pk_order_by_table: dict[str, tuple[str, ...]] = {}
                    col_order_by_table: dict[str, tuple[str, ...]] = {}
                    for prof in sub_profiles:
                        pk_indexed = sorted(
                            (
                                (prof.col_sigs[idx], idx)
                                for idx in range(prof.table.col_count)
                                if prof.col_sigs[idx][1]
                            ),
                            key=lambda item: item[0],
                        )
                        canon_pk_indices = tuple(idx for _sig, idx in pk_indexed)
                        pk_order_by_table[prof.table.table_name] = tuple(
                            prof.table.all_cols[idx] for idx in canon_pk_indices
                        )
                        col_order_by_table[prof.table.table_name] = _pk_ordered_col_order(
                            cursor, prof, canon_pk_indices
                        )

                    for prof in sub_profiles:
                        placed = False
                        for clique in cliques:
                            rep = clique[0]
                            eq = _streaming_pk_tables_equal(
                                connection,
                                rep.table.table_name,
                                col_order_by_table[rep.table.table_name],
                                pk_order_by_table[rep.table.table_name],
                                prof.table.table_name,
                                col_order_by_table[prof.table.table_name],
                                pk_order_by_table[prof.table.table_name],
                            )
                            if eq is None:
                                eq = _sorted_tables_equal(
                                    connection,
                                    rep.table.table_name,
                                    col_order_by_table[rep.table.table_name],
                                    prof.table.table_name,
                                    col_order_by_table[prof.table.table_name],
                                    rep.table.row_count,
                                )
                            if eq:
                                clique.append(prof)
                                placed = True
                                break
                        if not placed:
                            cliques.append([prof])
                else:
                    # Non-fast-PK path: check global permutation product cap first.
                    perms_by_table: dict[str, list[tuple[str, ...]]] = {}
                    for prof in sub_profiles:
                        orderings = _build_non_pk_column_permutations(cursor, prof)
                        if orderings is None:
                            ambiguous = True
                            break
                        perms_by_table[prof.table.table_name] = orderings

                    if ambiguous:
                        amb_names = [p.table.table_name for p in sub_profiles]
                        for prof in sub_profiles:
                            tbl = prof.table
                            origin = (
                                "tier1_residual_column"
                                if (tbl.tier1_logical_table is not None or tbl.excluded_tier1_cols)
                                else "residual_unmapped"
                            )
                            result.groups.append(
                                CanonicalTableGroup(
                                    canonical_table=tbl,
                                    twin_tables=(tbl.table_name,),
                                    twin_status="ambiguous_bucket_peer",
                                    origin=origin,
                                )
                            )
                            result.by_classification["ambiguous_bucket_peer"] += 1
                        result.ambiguous_buckets.append(
                            {
                                "tables": amb_names,
                                "row_count": sample_prof.table.row_count,
                                "col_count": sample_prof.table.col_count,
                                "pk_arity": sample_prof.table.pk_arity,
                                "reason": f"column_permutation_product_exceeds_{MAX_TOTAL_COLUMN_PERMUTATIONS}",
                            }
                        )
                        result.warnings.append(
                            f"Ambiguous column-equivalence bucket ({len(amb_names)} tables) "
                            "exceeded permutation cap; exported all tables without merging."
                        )
                        continue

                    for prof in sub_profiles:
                        placed = False
                        for clique in cliques:
                            rep = clique[0]
                            rep_cols = perms_by_table[rep.table.table_name][0]
                            matched = any(
                                _sorted_tables_equal(
                                    connection,
                                    rep.table.table_name,
                                    rep_cols,
                                    prof.table.table_name,
                                    cand_cols,
                                    rep.table.row_count,
                                )
                                for cand_cols in perms_by_table[prof.table.table_name]
                            )
                            if matched:
                                clique.append(prof)
                                placed = True
                                break
                        if not placed:
                            cliques.append([prof])

                if len(cliques) >= 2:
                    result.divergent_buckets.append(
                        {
                            "reason": "stage3_row_multiset_split",
                            "cliques": [[p.table.table_name for p in clq] for clq in cliques],
                            "row_count": sample_prof.table.row_count,
                            "col_count": sample_prof.table.col_count,
                            "pk_arity": sample_prof.table.pk_arity,
                        }
                    )
                    result.warnings.append(
                        f"Identical-column-signature sub-bucket split into {len(cliques)} distinct "
                        "row-multiset cliques; exported each clique independently."
                    )

                # Per-clique classification (healthy pairs inside shared structural buckets stay verified_pair).
                for clique in cliques:
                    clique_sorted = sorted(clique, key=lambda p: p.table.table_name)
                    canon = clique_sorted[0].table
                    member_names = tuple(p.table.table_name for p in clique_sorted)
                    origin = (
                        "tier1_residual_column"
                        if (canon.tier1_logical_table is not None or canon.excluded_tier1_cols)
                        else "residual_unmapped"
                    )
                    if len(member_names) == 2:
                        twin_status = "verified_pair"
                        result.by_classification["verified_pair"] += 2
                        result.exact_duplicate_groups += 1
                    elif len(member_names) >= 3:
                        twin_status = "multi_identical"
                        result.by_classification["multi_identical"] += len(member_names)
                        result.exact_duplicate_groups += 1
                        result.multi_identical_groups.append(
                            {
                                "canonical_table": canon.table_name,
                                "group_size": len(member_names),
                                "physical_tables": list(member_names),
                                "row_count": canon.row_count,
                                "col_count": canon.col_count,
                                "pk_arity": canon.pk_arity,
                            }
                        )
                    else:
                        twin_status = "divergent_bucket_peer"
                        result.by_classification["divergent_bucket_peer"] += 1
                        if len(cliques) < 2:
                            result.divergent_buckets.append(
                                {
                                    "reason": "stage3_singleton_peer",
                                    "tables": list(member_names),
                                    "row_count": canon.row_count,
                                    "col_count": canon.col_count,
                                    "pk_arity": canon.pk_arity,
                                }
                            )
                        result.warnings.append(
                            f"Divergent bucket peer {canon.table_name} exported in full."
                        )

                    result.largest_group_size = max(result.largest_group_size, len(member_names))
                    result.groups.append(
                        CanonicalTableGroup(
                            canonical_table=canon,
                            twin_tables=member_names,
                            twin_status=twin_status,
                            origin=origin,
                        )
                    )

        result.groups.sort(key=lambda g: g.canonical_table.table_name)
        result.dedup_ticks = ticks["count"]
        return result
    except sqlite3.OperationalError as exc:
        if ticks["count"] > limits.max_sqlite_progress_ticks:
            raise CdbError(
                "full_jp_dedup",
                f"SQLite deduplication aborted after exceeding max_sqlite_progress_ticks ({limits.max_sqlite_progress_ticks}).",
            ) from exc
        raise
    finally:
        connection.set_progress_handler(None, 0)
        connection.close()


def _iter_table_export_rows(
    connection: sqlite3.Connection,
    table: DiscoveredTable,
    jp_cols_sorted: tuple[str, ...],
):
    """Yield ``(pk_token, record_key, jp_values_tuple)`` in deterministic order."""
    q_tbl = _quote_ident(table.table_name)
    if table.pk_cols:
        select_cols = list(table.pk_cols)
        for col in jp_cols_sorted:
            if col not in select_cols:
                select_cols.append(col)
        col_idx = {name: i for i, name in enumerate(select_cols)}
        sel_sql = ", ".join(_quote_ident(c) for c in select_cols)
        ord_sql = ", ".join(f"{_quote_ident(c)} ASC" for c in table.pk_cols)
        cur = connection.execute(f"SELECT {sel_sql} FROM {q_tbl} ORDER BY {ord_sql}")
        pending_pk_token: str | None = None
        pending_group: list[tuple[str, tuple[Any, ...]]] = []

        def _flush_pk_group():
            if not pending_group or pending_pk_token is None:
                return
            if len(pending_group) == 1:
                rec_key, jp_vals = pending_group[0]
                yield pending_pk_token, rec_key, jp_vals
            else:
                sorted_group = sorted(
                    pending_group,
                    key=lambda item: _encode_canonical_row(item[1]),
                )
                for occ_idx, (rec_key, jp_vals) in enumerate(sorted_group, start=1):
                    yield f"{pending_pk_token}#occ{occ_idx}", rec_key, jp_vals
            pending_group.clear()

        try:
            while True:
                batch = cur.fetchmany(_BATCH_SIZE)
                if not batch:
                    break
                for row in batch:
                    pk_vals = [row[col_idx[c]] for c in table.pk_cols]
                    pk_token, record_key = _format_pk_tokens(table.pk_cols, pk_vals)
                    jp_vals = tuple(row[col_idx[c]] for c in jp_cols_sorted)
                    if pending_pk_token is not None and pk_token != pending_pk_token:
                        yield from _flush_pk_group()
                    pending_pk_token = pk_token
                    pending_group.append((record_key, jp_vals))
            yield from _flush_pk_group()
        finally:
            cur.close()
        return

    rowid_alias = _resolve_rowid_alias(table.all_cols)
    if rowid_alias is not None:
        sel_sql = ", ".join([rowid_alias, *(_quote_ident(c) for c in jp_cols_sorted)])
        cur = connection.execute(f"SELECT {sel_sql} FROM {q_tbl} ORDER BY {rowid_alias} ASC")
        try:
            while True:
                batch = cur.fetchmany(_BATCH_SIZE)
                if not batch:
                    break
                for row in batch:
                    rid = row[0]
                    token = f"rowid={rid}"
                    yield token, token, tuple(row[1:])
        finally:
            cur.close()
        return

    # All three rowid aliases are shadowed by user columns: bounded external merge-sort.
    jp_idx = tuple(table.all_cols.index(c) for c in jp_cols_sorted)
    with tempfile.TemporaryDirectory(prefix="kyouka-cdb-export-sort-") as tmp_name:
        for row_num, encoded_row in enumerate(
            _iter_sorted_canonical_rows(
                connection,
                table.table_name,
                table.all_cols,
                table.row_count,
                Path(tmp_name),
            ),
            start=1,
        ):
            decoded = _decode_canonical_row(encoded_row)
            token = f"row#{row_num}"
            yield token, token, tuple(decoded[i] for i in jp_idx)


def stage_cdb_jp_texts(
    sqlite_path: Path,
    export_dir: Path,
    *,
    export_scope: str,
    formats: tuple[str, ...],
    limits: ReadLimits,
    input_meta: Mapping[str, Any] | None = None,
    sqlite_meta: Mapping[str, Any] | None = None,
    excluded_table_columns: Mapping[str, AbstractSet[str]] | None = None,
    tier1_logical_by_phys: Mapping[str, str] | None = None,
    tier1_subtraction_summary: Mapping[str, Any] | None = None,
) -> tuple[
    list[tuple[Path, Path, os.stat_result, str, str, str, int, str, int]],
    dict[str, Any],
    dict[str, Any],
    list[str],
]:
    """Run Stages 1–4 and stage ``unmapped_jp``/``all_jp`` + ``cdb_jp_coverage.json``.

    Does NOT promote files to final paths; returns staged promotion tuples so
    callers can promote Tier 1, Tier 2, and coverage outputs atomically together.
    """
    scope = normalize_export_scope(export_scope)
    export_stem = export_stem_for_scope(scope)
    if export_stem is None:
        raise CdbError("export_config", "stage_cdb_jp_texts requires scope 'tier1_plus_residual' or 'full_jp'.")

    started = time.monotonic()

    # Stage 1: Discovery (dedicated read-only connection)
    discovery = discover_jp_tables(
        sqlite_path,
        limits,
        excluded_table_columns=excluded_table_columns,
        tier1_logical_by_phys=tier1_logical_by_phys,
    )

    # Stages 2 & 3: Twin deduplication (dedicated read-only connection)
    dedup = deduplicate_jp_tables(sqlite_path, discovery, limits)

    # Stage 4: Streaming export (dedicated read-only connection)
    staged_promotions: list[tuple[Path, Path, os.stat_result, str, str, str, int, str, int]] = []
    temp_items: list[tuple[Path, Path, str, str]] = []
    coverage_temp_path: Path | None = None

    connection, export_ticks = _open_readonly_sqlite(sqlite_path, limits, stage="full_jp_export")
    try:
        total_cells = 0
        total_utf8_bytes = 0
        total_jp_columns = 0
        exported_tables_count = 0
        pk_arity_breakdown = {"pk_less": 0, "single_pk": 0, "composite_pk": 0}
        unique_digests: set[bytes] = set()
        unique_strings_capped = False
        coverage_tables: list[dict[str, Any]] = []

        with ExitStack() as stack:
            csv_writers: list[csv.DictWriter[str]] = []
            json_streams: list[tuple[Any, list[bool]]] = []
            open_streams: list[Any] = []

            for fmt in formats:
                filename = f"{export_stem}.{fmt}"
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
                        fieldnames=CDB_FULL_EXPORT_FIELDS,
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
                for group in dedup.groups:
                    table = group.canonical_table
                    jp_cols_sorted = tuple(sorted(table.remaining_jp_cols))
                    if not jp_cols_sorted:
                        continue

                    if scope == "full_jp":
                        row_scope = "unexpected_table" if not table.is_v1 else "full_jp"
                        source_table_label = table.table_name
                    else:
                        row_scope = group.origin
                        source_table_label = (
                            table.tier1_logical_table
                            if row_scope == "tier1_residual_column" and table.tier1_logical_table
                            else table.table_name
                        )

                    col_cells = {c: 0 for c in jp_cols_sorted}
                    col_bytes = {c: 0 for c in jp_cols_sorted}
                    col_unique: dict[str, set[bytes]] = {c: set() for c in jp_cols_sorted}
                    col_unique_capped = {c: False for c in jp_cols_sorted}
                    table_unique_tracked = 0
                    table_exported_cells = 0

                    for pk_token, record_key, jp_vals in _iter_table_export_rows(
                        connection, table, jp_cols_sorted
                    ):
                        for col_name, raw_val in zip(jp_cols_sorted, jp_vals):
                            if not isinstance(raw_val, str) or not contains_japanese_text(raw_val):
                                continue
                            raw_utf8 = raw_val.encode("utf-8")
                            digest_bytes = hashlib.sha256(raw_utf8).digest()
                            short_digest = digest_bytes[:16]
                            text_sha256 = digest_bytes.hex()

                            entry_id = (
                                f"{_escape_entry_id_part(table.table_name)}:"
                                f"{_escape_entry_id_part(pk_token)}:"
                                f"{_escape_entry_id_part(col_name)}"
                            )
                            entry = {
                                "entry_id": entry_id,
                                "scope": row_scope,
                                "source_table": source_table_label,
                                "obfuscated_table": table.table_name,
                                "twin_status": group.twin_status,
                                "twin_count": len(group.twin_tables),
                                "record_key": record_key,
                                "field": col_name,
                                "declared_type": table.col_types.get(col_name, ""),
                                "text_sha256": text_sha256,
                                "source_text": raw_val,
                                "translation": "",
                            }
                            if csv_writers:
                                safe_row = {
                                    field_name: (
                                        ""
                                        if entry.get(field_name) is None
                                        else spreadsheet_safe_cell(entry.get(field_name, ""))
                                    )
                                    for field_name in CDB_FULL_EXPORT_FIELDS
                                }
                                for writer in csv_writers:
                                    writer.writerow(safe_row)
                            for jstream, first_flag in json_streams:
                                if not first_flag[0]:
                                    jstream.write(",\n")
                                json.dump(entry, jstream, ensure_ascii=False)
                                first_flag[0] = False

                            col_cells[col_name] += 1
                            col_bytes[col_name] += len(raw_utf8)
                            if short_digest not in col_unique[col_name]:
                                if table_unique_tracked < MAX_TRACKED_UNIQUE_STRINGS:
                                    col_unique[col_name].add(short_digest)
                                    table_unique_tracked += 1
                                else:
                                    col_unique_capped[col_name] = True

                            if short_digest not in unique_digests:
                                if len(unique_digests) < MAX_TRACKED_UNIQUE_STRINGS:
                                    unique_digests.add(short_digest)
                                else:
                                    unique_strings_capped = True

                            table_exported_cells += 1
                            total_cells += 1
                            total_utf8_bytes += len(raw_utf8)

                    active_jp_col_entries = [
                        {
                            "column_name": col_name,
                            "declared_type": table.col_types.get(col_name, ""),
                            "declared_affinity": _normalize_sqlite_affinity(
                                table.col_types.get(col_name, "")
                            ),
                            "jp_cells": col_cells[col_name],
                            "unique_strings": len(col_unique[col_name]),
                            "unique_strings_capped": col_unique_capped[col_name],
                            "utf8_bytes": col_bytes[col_name],
                        }
                        for col_name in jp_cols_sorted
                        if col_cells[col_name] > 0
                    ]
                    if not active_jp_col_entries:
                        continue

                    exported_tables_count += 1
                    total_jp_columns += len(active_jp_col_entries)
                    if table.pk_arity == 0:
                        pk_arity_breakdown["pk_less"] += 1
                    elif table.pk_arity == 1:
                        pk_arity_breakdown["single_pk"] += 1
                    else:
                        pk_arity_breakdown["composite_pk"] += 1

                    coverage_tables.append(
                        {
                            "canonical_table": table.table_name,
                            "twin_tables": list(group.twin_tables),
                            "twin_status": group.twin_status,
                            "origin": row_scope,
                            "tier1_logical_table": (
                                table.tier1_logical_table if scope == "tier1_plus_residual" else None
                            ),
                            "row_count": table.row_count,
                            "col_count": table.col_count,
                            "pk_arity": table.pk_arity,
                            "pk_columns": list(table.pk_cols),
                            "jp_columns": active_jp_col_entries,
                            "excluded_tier1_columns": list(table.excluded_tier1_cols),
                        }
                    )

                for jstream, first_flag in json_streams:
                    if first_flag[0]:
                        jstream.seek(0)
                        jstream.truncate()
                        jstream.write("[]\n")
                    else:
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
                            export_stem,
                            staged_size,
                            staged_sha256,
                            total_cells,
                        )
                    )
            except Exception:
                stack.close()
                for temp_path, _final_path, _filename, _fmt in temp_items:
                    temp_path.unlink(missing_ok=True)
                raise

        elapsed_seconds = round(max(0.0, time.monotonic() - started), 3)
        sub_summary = dict(tier1_subtraction_summary or {})
        sub_summary.setdefault("enabled", scope == "tier1_plus_residual")
        sub_summary["tier1_exported_jp_physical_columns"] = (
            discovery.tier1_exported_jp_physical_columns
        )
        sub_summary["tier1_residual_jp_physical_columns"] = (
            discovery.tier1_residual_jp_physical_columns
        )

        raw_coverage_report: dict[str, Any] = {
            "format": "Kyouka CDB Full JP Coverage Report",
            "schema_version": 1,
            "application_version": __version__,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "export_scope": scope,
            "completeness_scope": (
                "Runtime SQLite TEXT cells in ordinary tables without BLOB decoding; "
                "sqlite_% internal tables, views, and virtual tables are excluded and listed in inventory."
            ),
            "input": {
                "type": (input_meta or {}).get("type"),
                "path": (input_meta or {}).get("path"),
                "sha256": (input_meta or {}).get("sha256"),
                "sqlite_sha256": (sqlite_meta or {}).get("sha256"),
            },
            "inventory": {
                "ordinary_table_count": discovery.ordinary_table_count,
                "sqlite_internal_tables": list(discovery.sqlite_internal_tables),
                "skipped_views": list(discovery.skipped_views),
                "skipped_virtual_tables": list(discovery.skipped_virtual_tables),
                "skipped_shadow_tables": list(discovery.skipped_shadow_tables),
                "v1_table_count": discovery.v1_table_count,
                "unexpected_name_tables": list(discovery.unexpected_name_tables),
                "empty_table_count": discovery.empty_table_count,
                "non_empty_table_count": discovery.non_empty_table_count,
                "jp_bearing_physical_tables": discovery.jp_bearing_physical_tables,
                "jp_bearing_v1_tables": discovery.jp_bearing_v1_tables,
                "jp_bearing_unexpected_name_tables": discovery.jp_bearing_unexpected_name_tables,
                "non_text_affinity_jp_columns": discovery.non_text_affinity_jp_columns,
            },
            "tier1_subtraction": sub_summary,
            "deduplication": {
                "candidate_physical_tables": dedup.candidate_physical_tables,
                "canonical_exported_tables": exported_tables_count,
                "exact_duplicate_groups": dedup.exact_duplicate_groups,
                "largest_group_size": dedup.largest_group_size,
                "structural_buckets_ge2": dedup.structural_buckets_ge2,
                "by_classification": dict(dedup.by_classification),
                "multi_identical_groups": list(dedup.multi_identical_groups),
                "singleton_tables": list(dedup.singleton_tables),
                "divergent_buckets": list(dedup.divergent_buckets),
                "ambiguous_buckets": list(dedup.ambiguous_buckets),
            },
            "exported_volume": {
                "canonical_tables_exported": exported_tables_count,
                "jp_columns_exported": total_jp_columns,
                "jp_cells_exported": total_cells,
                "unique_jp_strings_by_sha256": len(unique_digests),
                "unique_jp_strings_at_least": len(unique_digests),
                "unique_strings_capped": unique_strings_capped,
                "utf8_bytes_total": total_utf8_bytes,
                "pk_arity_breakdown": pk_arity_breakdown,
            },
            "tables": coverage_tables,
            "performance": {
                "elapsed_seconds": elapsed_seconds,
                "discovery_ticks": discovery.discovery_ticks,
                "dedup_ticks": dedup.dedup_ticks,
                "export_ticks": export_ticks["count"],
                "max_sqlite_progress_ticks": limits.max_sqlite_progress_ticks,
            },
            "warnings": list(dedup.warnings),
        }

        # Enforce recursive zero-JP sanitization across all dynamic strings/keys.
        coverage_report: dict[str, Any] = _sanitize_no_jp(raw_coverage_report)
        sanitized_warnings: list[str] = list(coverage_report.get("warnings") or [])

        # Stage cdb_jp_coverage.json alongside data outputs.
        cov_final_path = export_dir / COVERAGE_FILENAME
        cov_fd, cov_temp_name = tempfile.mkstemp(
            prefix=f".{COVERAGE_FILENAME}.",
            suffix=".stage",
            dir=export_dir,
        )
        coverage_temp_path = Path(cov_temp_name)
        with os.fdopen(cov_fd, "w", encoding="utf-8") as cov_stream:
            json.dump(coverage_report, cov_stream, indent=2, ensure_ascii=False)
            cov_stream.write("\n")
            cov_stream.flush()
            os.fsync(cov_stream.fileno())

        cov_size, cov_sha256 = _hash_staged_file(coverage_temp_path, limits)
        cov_stat = coverage_temp_path.lstat()
        staged_promotions.append(
            (
                coverage_temp_path,
                cov_final_path,
                cov_stat,
                COVERAGE_FILENAME,
                "json",
                "coverage",
                cov_size,
                cov_sha256,
                exported_tables_count,
            )
        )

        compact_summary = {
            "export_scope": scope,
            "export_stem": export_stem,
            "coverage_filename": COVERAGE_FILENAME,
            "canonical_tables_exported": exported_tables_count,
            "jp_columns_exported": total_jp_columns,
            "jp_cells_exported": total_cells,
            "unique_jp_strings_by_sha256": len(unique_digests),
            "unique_jp_strings_at_least": len(unique_digests),
            "unique_strings_capped": unique_strings_capped,
            "utf8_bytes_total": total_utf8_bytes,
            "by_classification": dict(coverage_report["deduplication"]["by_classification"]),
            "exact_duplicate_groups": dedup.exact_duplicate_groups,
            "largest_group_size": dedup.largest_group_size,
            "singleton_count": len(coverage_report["deduplication"]["singleton_tables"]),
            "divergent_count": len(coverage_report["deduplication"]["divergent_buckets"]),
            "ambiguous_count": len(coverage_report["deduplication"]["ambiguous_buckets"]),
            "unexpected_jp_table_count": discovery.jp_bearing_unexpected_name_tables,
            "elapsed_seconds": elapsed_seconds,
        }
        return staged_promotions, compact_summary, coverage_report, sanitized_warnings
    except sqlite3.OperationalError as exc:
        for item in staged_promotions:
            item[0].unlink(missing_ok=True)
        for temp_path, _final_path, _filename, _fmt in temp_items:
            temp_path.unlink(missing_ok=True)
        if coverage_temp_path is not None:
            coverage_temp_path.unlink(missing_ok=True)
        if export_ticks["count"] > limits.max_sqlite_progress_ticks:
            raise CdbError(
                "full_jp_export",
                f"SQLite export aborted after exceeding max_sqlite_progress_ticks ({limits.max_sqlite_progress_ticks}).",
            ) from exc
        raise
    except Exception:
        for item in staged_promotions:
            item[0].unlink(missing_ok=True)
        for temp_path, _final_path, _filename, _fmt in temp_items:
            temp_path.unlink(missing_ok=True)
        if coverage_temp_path is not None:
            coverage_temp_path.unlink(missing_ok=True)
        raise
    finally:
        connection.set_progress_handler(None, 0)
        connection.close()


__all__ = [
    "CDB_FULL_EXPORT_FIELDS",
    "COVERAGE_FILENAME",
    "EXPORT_SCOPES",
    "FULL_EXPORT_STEM",
    "MAX_CELL_CACHE_BYTES",
    "MAX_IN_MEMORY_SORT_BYTES",
    "MAX_IN_MEMORY_SORT_ROWS",
    "MAX_TOTAL_COLUMN_PERMUTATIONS",
    "MAX_TRACKED_UNIQUE_STRINGS",
    "RESIDUAL_EXPORT_STEM",
    "CanonicalTableGroup",
    "DedupResult",
    "DiscoveredTable",
    "DiscoveryResult",
    "deduplicate_jp_tables",
    "discover_jp_tables",
    "export_stem_for_scope",
    "normalize_export_scope",
    "stage_cdb_jp_texts",
]
