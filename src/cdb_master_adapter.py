#!/usr/bin/env python3
"""Derived read-only SQLite adapter for Coneshell V3 ``0003.cdb`` Master DBs.

Produces a local derived SQLite database containing **real tables** with
declared ``PRIMARY KEY`` constraints (never SQLite ``VIEW``s) for the anchored
logical tables required by ``DatabaseUpdater.validate_database_file()``,
``MetadataCatalog``, ``AliasCatalog``, ``Delta Update``, and ``Cysp2Skel``.

Security & integrity invariants (Locks 149-F7 & 149-F8):
- Strictly read-only access to raw ``.cdb`` and decoded ``.sqlite`` inputs
  (``?mode=ro&immutable=1`` + ``PRAGMA query_only = ON`` + bounded VM ticks).
- Input ``.cdb`` / ``.sqlite`` SHA-256 is verified unchanged after every run.
- Zero GUI / Tkinter / UnityPy imports.
- Zero CDB writer/repacker/signer code; ``0004.cdb`` and ``.sig`` are rejected.
- Honest provenance: ``skip_signature=True`` is always recorded as
  ``rsa_signature_status="skipped_by_config"`` (never claimed RSA-verified).
- Fail-closed promotion: unresolved required tables or validation failures
  never overwrite an existing healthy derived DB.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .cdb_anchor_map import (
    MASTER_ADAPTER_ANCHOR_SPECS,
    TableAnchorSpec,
    _canonical_pk_columns,
    _validate_unique_anchor_specs,
    resolve_cdb_anchor_map,
)
from .coneshell_v3 import (
    SQLITE_MAGIC,
    V3_MAGIC,
    CdbError,
    ReadLimits,
    _is_reparse_or_symlink,
    _paths_alias,
    _reject_link_components,
    _sqlite_uri,
    inspect_cdb_v3,
    validate_obfuscated_sqlite,
)
from .path_safety import build_sqlite_file_uri

MASTER_CDB_PROVENANCE_FILENAME = "cdb_master_provenance.json"
ADAPTER_SCHEMA_VERSION = 3
_BATCH_SIZE = 2000
_CANONICAL_SQLITE_AFFINITIES = frozenset({"INTEGER", "TEXT", "BLOB", "REAL", "NUMERIC"})
_DDL_CONSTRAINT_KEYWORDS = frozenset({
    "PRIMARY",
    "NOT",
    "NULL",
    "UNIQUE",
    "CHECK",
    "DEFAULT",
    "COLLATE",
    "REFERENCES",
    "GENERATED",
    "CONSTRAINT",
    "AS",
})


class CdbMasterAdapterError(RuntimeError):
    """Raised when deriving a read-only Master DB from 0003.cdb fails safely."""

    def __init__(self, message: str, *, stage: str = "adapter", code: str = "failed") -> None:
        super().__init__(message)
        self.stage = stage
        self.code = code


@dataclass(frozen=True)
class DerivedMasterDbResult:
    """Result metadata returned by ``build_derived_master_db``."""

    derived_db_path: Path
    provenance_path: Path
    provenance: dict[str, Any]
    reused: bool
    table_count: int
    rsa_signature_status: str
    aes_gcm_status: str
    source_cdb_sha256: str | None
    decoded_sqlite_sha256: str
    derived_db_sha256: str
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "derived_db_path": str(self.derived_db_path),
            "provenance_path": str(self.provenance_path),
            "reused": self.reused,
            "table_count": self.table_count,
            "rsa_signature_status": self.rsa_signature_status,
            "aes_gcm_status": self.aes_gcm_status,
            "source_cdb_sha256": self.source_cdb_sha256,
            "decoded_sqlite_sha256": self.decoded_sqlite_sha256,
            "derived_db_sha256": self.derived_db_sha256,
            "warnings": list(self.warnings),
            "provenance": dict(self.provenance),
        }


def _quote_ident(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def _normalize_sqlite_type_affinity(declared_type: str | None) -> str:
    """Map an untrusted SQLite column declaration to a canonical affinity literal.

    Never interpolates raw declaration text into DDL; always returns one of the
    five hardcoded SQLite affinity keywords (INTEGER, TEXT, BLOB, REAL, NUMERIC).
    """
    raw = str(declared_type or "").strip().upper()
    if not raw:
        return "BLOB"
    leading_segment = re.split(r"[^A-Z0-9_\s]+", raw, maxsplit=1)[0].strip()
    if not leading_segment:
        return "TEXT"
    type_tokens: list[str] = []
    for token in leading_segment.split():
        if token in _DDL_CONSTRAINT_KEYWORDS:
            break
        type_tokens.append(token)
    if not type_tokens:
        return "TEXT"
    head = " ".join(type_tokens)
    if "INT" in head:
        return "INTEGER"
    if "CHAR" in head or "CLOB" in head or "TEXT" in head:
        return "TEXT"
    if "BLOB" in head:
        return "BLOB"
    if "REAL" in head or "FLOA" in head or "DOUB" in head:
        return "REAL"
    return "NUMERIC"


def _is_valid_hex_digest(value: str, expected_length: int) -> bool:
    return len(value) == expected_length and all(c in "0123456789abcdef" for c in value)


def compute_adapter_contract_sha256(
    anchor_specs: Sequence[TableAnchorSpec] | None = None,
) -> str:
    """Compute a deterministic SHA-256 fingerprint of ``ADAPTER_SCHEMA_VERSION`` and ``anchor_specs``."""
    resolved_specs = MASTER_ADAPTER_ANCHOR_SPECS if anchor_specs is None else anchor_specs
    payload = {
        "adapter_schema_version": ADAPTER_SCHEMA_VERSION,
        "specs": [
            {
                "logical_name": spec.logical_name,
                "category": spec.category,
                "min_cols": spec.min_cols,
                "min_int_cols": spec.min_int_cols,
                "min_text_cols": spec.min_text_cols,
                "pk_arity": spec.pk_arity,
                "key_column": spec.key_column,
                "primary_anchor_key": spec.primary_anchor_key,
                "primary_anchor_text": spec.primary_anchor_text,
                "export_fields": list(spec.export_fields),
                "unit_id_column": spec.unit_id_column,
                "min_anchor_hits": spec.min_anchor_hits,
                "optional": spec.optional,
                "exact_shape": spec.exact_shape,
                "isolate_optional": spec.optional and spec.isolate_optional,
                "optional_value_columns": sorted(spec.optional_value_columns),
                "reject_ambiguous_values": spec.reject_ambiguous_values,
                "require_twins": spec.require_twins,
                "expected_unmapped_zero_columns": spec.expected_unmapped_zero_columns,
                "pk_columns": list(spec.pk_columns),
                "column_anchors": [
                    [k1, k2, [[p.key_value, p.sha256] for p in pairs]]
                    for (k1, k2), pairs in sorted(spec.column_anchors.items())
                ],
                "composite_column_anchors": [
                    [list(pks), txt, [[list(p.key_values), p.sha256] for p in pairs]]
                    for (pks, txt), pairs in sorted(spec.composite_column_anchors.items())
                ],
                "value_column_anchors": [
                    [k1, k2, [[p.key_value, p.sha256] for p in pairs]]
                    for (k1, k2), pairs in sorted(spec.value_column_anchors.items())
                ],
                **(
                    {
                        "str_column_anchors": [
                            [k1, k2, [[p.key_value, p.sha256] for p in pairs]]
                            for (k1, k2), pairs in sorted(spec.str_column_anchors.items())
                        ],
                    }
                    if spec.str_column_anchors
                    else {}
                ),
            }
            for spec in resolved_specs
        ],
    }
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def current_master_adapter_contract_sha256() -> str:
    """Return the active contract SHA-256 for ``MASTER_ADAPTER_ANCHOR_SPECS``."""
    return compute_adapter_contract_sha256(MASTER_ADAPTER_ANCHOR_SPECS)


def is_matching_adapter_contract(
    metadata: Mapping[str, Any] | None,
    *,
    expected_contract_sha256: str | None = None,
) -> bool:
    """Return True iff ``metadata`` matches ``ADAPTER_SCHEMA_VERSION`` and contract SHA-256."""
    if not isinstance(metadata, Mapping):
        return False
    raw_schema_ver = metadata.get("adapter_schema_version")
    if isinstance(raw_schema_ver, bool) or raw_schema_ver != ADAPTER_SCHEMA_VERSION:
        return False
    expected_contract = (
        str(expected_contract_sha256).strip().casefold()
        if expected_contract_sha256 is not None
        else current_master_adapter_contract_sha256()
    )
    if not _is_valid_hex_digest(expected_contract, 64):
        return False
    recorded_contract = str(metadata.get("adapter_contract_sha256") or "").strip().casefold()
    return _is_valid_hex_digest(recorded_contract, 64) and recorded_contract == expected_contract


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _md5_file(path: Path) -> str:
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _detect_input_kind(path: Path) -> str:
    try:
        _reject_link_components(path)
    except CdbError as exc:
        raise CdbMasterAdapterError(str(exc), stage=exc.stage, code=exc.code) from exc
    if not path.exists():
        raise CdbMasterAdapterError(
            f"Input file does not exist: {path}",
            stage="input_read",
        )
    st = path.lstat()
    if _is_reparse_or_symlink(path) or not stat.S_ISREG(st.st_mode):
        raise CdbMasterAdapterError(
            f"Input must be a regular non-symlink file: {path}",
            stage="input_read",
        )
    with path.open("rb") as stream:
        head = stream.read(len(SQLITE_MAGIC))
    if head == SQLITE_MAGIC:
        return "decoded_sqlite"
    if len(head) >= 4:
        magic = int.from_bytes(head[:4], "little")
        if magic == V3_MAGIC:
            return "cdb_v3"
        raise CdbMasterAdapterError(
            f"Unsupported container magic 0x{magic:08x}; only Coneshell V3 0003.cdb or decoded SQLite is supported.",
            stage="cdb_header_dispatch",
            code="unsupported",
        )
    raise CdbMasterAdapterError(
        "Input file is too small to be a valid Coneshell V3 CDB or SQLite database.",
        stage="input_read",
    )


def _create_unique_temp(destination: Path, *, suffix: str) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=suffix,
        dir=destination.parent,
    )
    try:
        os.close(fd)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise
    return Path(temp_name)


def _open_readonly_source(sqlite_path: Path, limits: ReadLimits) -> sqlite3.Connection:
    _reject_link_components(sqlite_path)
    st = sqlite_path.lstat()
    if _is_reparse_or_symlink(sqlite_path) or not stat.S_ISREG(st.st_mode):
        raise CdbMasterAdapterError(
            "Decoded SQLite input must be a regular non-symlink file.",
            stage="input_read",
        )
    conn = sqlite3.connect(_sqlite_uri(sqlite_path), uri=True)
    ticks = {"count": 0}

    def _progress() -> int:
        ticks["count"] += 1
        return 1 if ticks["count"] > limits.max_sqlite_progress_ticks else 0

    try:
        conn.set_progress_handler(_progress, 1_000)
        conn.execute("PRAGMA query_only = ON")
    except Exception:
        conn.set_progress_handler(None, 0)
        conn.close()
        raise
    return conn


def _read_existing_provenance(provenance_path: Path) -> dict[str, Any] | None:
    if not provenance_path.is_file():
        return None
    try:
        raw = json.loads(provenance_path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _validate_derived_database(path: Path) -> tuple[bool, str, int]:
    """Validate staged derived SQLite using quick_check + DatabaseUpdater."""
    from .db_updater import DatabaseUpdater

    try:
        uri = build_sqlite_file_uri(path, mode="ro")
        conn = sqlite3.connect(uri, uri=True)
        try:
            qc = conn.execute("PRAGMA quick_check").fetchone()
            if not qc or str(qc[0]).casefold() != "ok":
                return False, f"SQLite quick_check failed: {qc!r}", 0
            views = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='view'"
            ).fetchall()
            if views:
                return False, "Derived Master DB must contain real tables only, not SQLite VIEWs.", 0
        finally:
            conn.close()
    except (OSError, sqlite3.Error, ValueError) as exc:
        return False, f"Derived SQLite read check failed: {exc}", 0

    validation = DatabaseUpdater.validate_database_file(path)
    return validation.valid, validation.message, validation.table_count


def _can_reuse_existing(
    *,
    target_db: Path,
    provenance_path: Path,
    source_kind: str,
    input_sha256: str,
    truth_version: int | str | None,
    skip_signature: bool,
    force: bool,
    expected_contract_sha256: str | None = None,
) -> dict[str, Any] | None:
    if force or not target_db.is_file():
        return None
    prov = _read_existing_provenance(provenance_path)
    if prov is None or prov.get("provider") != "official_cdb":
        return None
    if str(prov.get("source_kind") or "").strip() != source_kind:
        return None
    recorded_filename = str(prov.get("derived_db_filename") or "").strip()
    if recorded_filename and recorded_filename != target_db.name:
        return None
    if not is_matching_adapter_contract(
        prov,
        expected_contract_sha256=expected_contract_sha256,
    ):
        return None

    decoded_sha = str(prov.get("decoded_sqlite_sha256") or "").strip().casefold()
    if not _is_valid_hex_digest(decoded_sha, 64):
        return None

    if source_kind == "cdb_v3":
        if str(prov.get("source_cdb_sha256") or "").strip().casefold() != input_sha256:
            return None
        if str(prov.get("aes_gcm_status") or "").strip() != "authenticated":
            return None
        rsa_status = str(prov.get("rsa_signature_status") or "").strip()
        if skip_signature:
            if rsa_status not in {"verified", "skipped_by_config"}:
                return None
        elif rsa_status != "verified":
            return None
    else:
        if decoded_sha != input_sha256:
            return None

    requested_tv = str(truth_version).strip() if truth_version is not None else ""
    if requested_tv:
        recorded_tv = str(prov.get("truth_version") or "").strip()
        if recorded_tv != requested_tv:
            return None

    expected_derived_sha = str(prov.get("derived_db_sha256") or "").strip().casefold()
    if not _is_valid_hex_digest(expected_derived_sha, 64):
        return None
    try:
        actual_derived_sha = _sha256_file(target_db)
    except OSError:
        return None
    if actual_derived_sha != expected_derived_sha:
        return None

    ok, _msg, _cnt = _validate_derived_database(target_db)
    if not ok:
        return None
    return prov


_LOCAL_MAPPING_FAILURES = frozenset({
    "ambiguous_mapping", "secondary_anchor_miss", "no_matching_table",
    "missing_twin", "divergent_twins", "physical_table_collision",
})


def _skip_projection(report: dict[str, Any], name: str, stage: str, reason: str) -> None:
    report["resolved_tables"].pop(name, None)
    report["table_statuses"][name] = "optional_missing"
    report["optional_table_issues"][name] = {"stage": stage, "reason": reason}
    report["warnings"].append(f"Optional projection {name} skipped: {reason}.")


def _apply_adapter_policy(report: dict[str, Any], specs: Sequence[TableAnchorSpec]) -> None:
    """Consume only known local failures. Never override a shared or strict failure."""
    report["optional_table_issues"] = {}
    unresolved = report["unresolved_tables"]
    expected_status = "failed" if unresolved else "passed"
    if report["status"] != expected_status:
        raise CdbMasterAdapterError("Unexpected resolution status.", stage="anchor_resolution")
    for spec in specs:
        if not (spec.optional and spec.isolate_optional):
            continue
        name = spec.logical_name
        if name in unresolved:
            reason = unresolved[name]["reason"]
            if reason not in _LOCAL_MAPPING_FAILURES:
                continue
            del unresolved[name]
            _skip_projection(report, name, "anchor_resolution", reason)
        elif report["table_statuses"].get(name) == "optional_missing":
            # The resolver already provided a warning for a missing optional table.
            report["optional_table_issues"][name] = {
                "stage": "anchor_resolution", "reason": "no_matching_table",
            }
    if unresolved:
        details = "; ".join(
            f"{name}: {info.get('message', 'unresolved')}"
            for name, info in sorted(unresolved.items())
        )
        raise CdbMasterAdapterError(
            f"Anchor resolution failed on table(s) ({', '.join(sorted(unresolved))}): {details}",
            stage="anchor_resolution",
        )
    report["status"] = "passed"


class _ProjectionMismatch(CdbMasterAdapterError):
    """A local, expected mapping failure, distinct from SQLite or I/O errors."""


def _copy_projection(
    source_conn: sqlite3.Connection,
    dest_conn: sqlite3.Connection,
    spec: TableAnchorSpec,
    info: Mapping[str, Any],
) -> None:
    canonical_phys = str(info["canonical_table"])
    col_map: dict[str, str] = dict(info["columns"])
    col_types: dict[str, str] = dict(info.get("column_types") or {})
    phys_pk_cols: list[str] = list(info["pk_cols"])

    logical_pk_tuple, canonical_phys_pk_tuple = _canonical_pk_columns(
        spec, col_map, phys_pk_cols
    )
    logical_pk_cols = list(logical_pk_tuple)
    ordered_phys_pk_cols = list(canonical_phys_pk_tuple)
    if len(logical_pk_cols) != len(phys_pk_cols) or not logical_pk_cols:
        raise _ProjectionMismatch(
            f"Resolved table '{spec.logical_name}' is missing declared PRIMARY KEY column mappings.",
            stage="schema_build",
        )

    value_fields: set[str] = set()
    if spec.exact_shape:
        text_fields = {field for _, field in spec.column_anchors}
        text_fields.update(field for _, field in spec.composite_column_anchors)
        text_fields.update(field for _, field in spec.str_column_anchors)
        value_fields = {field for _, field in spec.value_column_anchors}
        fields = text_fields | value_fields
        if logical_pk_tuple != spec.pk_columns or set(col_map) != fields.union(spec.pk_columns):
            raise _ProjectionMismatch("Unexpected projection columns.", stage="schema_build")

    ordered_logical_cols = [
        *logical_pk_cols,
        *[c for c in sorted(col_map) if c not in logical_pk_cols],
    ]
    ordered_phys_cols = [col_map[c] for c in ordered_logical_cols]

    col_defs = ", ".join(
        f"{_quote_ident(col)} {_normalize_sqlite_type_affinity(col_types.get(col))}"
        for col in ordered_logical_cols
    )
    pk_def = ", ".join(_quote_ident(pk) for pk in logical_pk_cols)
    create_sql = (
        f"CREATE TABLE {_quote_ident(spec.logical_name)} "
        f"({col_defs}, PRIMARY KEY ({pk_def}))"
    )
    dest_conn.execute(create_sql)

    select_cols_sql = ", ".join(_quote_ident(c) for c in ordered_phys_cols)
    order_cols_sql = ", ".join(f"{_quote_ident(c)} ASC" for c in ordered_phys_pk_cols)
    select_sql = (
        f"SELECT {select_cols_sql} FROM {_quote_ident(canonical_phys)} "
        f"ORDER BY {order_cols_sql}"
    )
    placeholders = ", ".join("?" for _ in ordered_logical_cols)
    insert_cols_sql = ", ".join(_quote_ident(c) for c in ordered_logical_cols)
    insert_sql = (
        f"INSERT INTO {_quote_ident(spec.logical_name)} "
        f"({insert_cols_sql}) VALUES ({placeholders})"
    )

    expected_pk_type = str if spec.str_column_anchors else int
    non_pk_value_indices = tuple(
        idx
        for idx, col in enumerate(ordered_logical_cols[spec.pk_arity:], start=spec.pk_arity)
        if col in value_fields
    )
    non_pk_text_indices = tuple(
        idx
        for idx, col in enumerate(ordered_logical_cols[spec.pk_arity:], start=spec.pk_arity)
        if col not in value_fields
    )

    copied = 0
    cursor = source_conn.execute(select_sql)
    try:
        while True:
            batch = cursor.fetchmany(_BATCH_SIZE)
            if not batch:
                break
            if spec.exact_shape and any(
                any(type(key) is not expected_pk_type for key in row[:spec.pk_arity])
                or any(
                    row[idx] is not None and not isinstance(row[idx], str)
                    for idx in non_pk_text_indices
                )
                or any(
                    row[idx] is not None and type(row[idx]) not in (int, float, str)
                    for idx in non_pk_value_indices
                )
                for row in batch
            ):
                raise _ProjectionMismatch("Unexpected projection value type.", stage="schema_build")
            dest_conn.executemany(insert_sql, batch)
            copied += len(batch)
    finally:
        cursor.close()
    if copied != info["row_count"]:
        raise _ProjectionMismatch("Projection row count mismatch.", stage="schema_build")


def _copy_resolved_tables_to_derived(
    source_sqlite: Path,
    staged_dest: Path,
    *,
    anchor_report: dict[str, Any],
    specs: Sequence[TableAnchorSpec],
    limits: ReadLimits,
) -> None:
    try:
        validated_specs = _validate_unique_anchor_specs(specs, stage="schema_build")
    except CdbError as exc:
        raise CdbMasterAdapterError(str(exc), stage=exc.stage, code=exc.code) from exc

    resolved_tables: dict[str, dict[str, Any]] = anchor_report["resolved_tables"]
    source_conn = _open_readonly_source(source_sqlite, limits)
    dest_conn = sqlite3.connect(staged_dest)
    try:
        dest_conn.execute("PRAGMA journal_mode = DELETE")
        dest_conn.execute("PRAGMA synchronous = NORMAL")
        dest_conn.execute("BEGIN")

        for spec in validated_specs:
            info = resolved_tables.get(spec.logical_name)
            if info is None:
                if not spec.optional or anchor_report["table_statuses"].get(spec.logical_name) != "optional_missing":
                    raise CdbMasterAdapterError("Incomplete resolution report.", stage="schema_build")
                continue

            if not (spec.optional and spec.isolate_optional):
                _copy_projection(source_conn, dest_conn, spec, info)
                continue

            dest_conn.execute("SAVEPOINT optional_projection")
            try:
                _copy_projection(source_conn, dest_conn, spec, info)
            except _ProjectionMismatch:
                dest_conn.execute("ROLLBACK TO optional_projection")
                _skip_projection(anchor_report, spec.logical_name, "schema_build", "projection_mismatch")
            dest_conn.execute("RELEASE optional_projection")

        dest_conn.commit()
    finally:
        try:
            dest_conn.close()
        except sqlite3.Error:
            pass
        try:
            source_conn.set_progress_handler(None, 0)
        except sqlite3.Error:
            pass
        try:
            source_conn.close()
        except sqlite3.Error:
            pass


def build_derived_master_db(
    source_path: str | Path,
    target_db_path: str | Path,
    *,
    provenance_path: str | Path | None = None,
    truth_version: int | str | None = None,
    certificate_path: str | Path | None = None,
    tally_path: str | Path | None = None,
    skip_signature: bool = True,
    expected_size: int | None = None,
    expected_md5: str | None = None,
    expected_sha256: str | None = None,
    force: bool = False,
    anchor_specs: Sequence[TableAnchorSpec] | None = None,
    limits: ReadLimits = ReadLimits(),
) -> DerivedMasterDbResult:
    """Derive a read-only real-table Master DB cache from Coneshell V3 0003.cdb or SQLite.

    Existing healthy ``target_db_path`` and ``provenance_path`` files are never
    modified or overwritten if anchor resolution or SQLite validation fails.
    """
    raw_source = Path(os.path.abspath(os.fspath(Path(source_path).expanduser())))
    raw_target_db = Path(os.path.abspath(os.fspath(Path(target_db_path).expanduser())))
    raw_prov_path = (
        Path(os.path.abspath(os.fspath(Path(provenance_path).expanduser())))
        if provenance_path is not None
        else raw_target_db.with_name(MASTER_CDB_PROVENANCE_FILENAME)
    )
    try:
        _reject_link_components(raw_source)
        _reject_link_components(raw_target_db)
        _reject_link_components(raw_prov_path)
    except CdbError as exc:
        raise CdbMasterAdapterError(str(exc), stage=exc.stage, code=exc.code) from exc

    if _paths_alias(raw_source, raw_target_db):
        raise CdbMasterAdapterError(
            "Target derived DB path must not alias the read-only source input path.",
            stage="path_safety",
            code="path_alias",
        )
    if _paths_alias(raw_source, raw_prov_path):
        raise CdbMasterAdapterError(
            "Provenance output path must not alias the read-only source input path.",
            stage="path_safety",
            code="path_alias",
        )
    if _paths_alias(raw_target_db, raw_prov_path):
        raise CdbMasterAdapterError(
            "Provenance output path must not alias the target derived DB path.",
            stage="path_safety",
            code="path_alias",
        )

    source = raw_source
    target_db = raw_target_db.resolve()
    prov_path = raw_prov_path.resolve()

    resolved_specs = MASTER_ADAPTER_ANCHOR_SPECS if anchor_specs is None else anchor_specs
    try:
        validated_specs = _validate_unique_anchor_specs(resolved_specs, stage="anchor_resolution")
    except CdbError as exc:
        raise CdbMasterAdapterError(str(exc), stage=exc.stage, code=exc.code) from exc
    expected_contract_sha256 = compute_adapter_contract_sha256(validated_specs)

    source_kind = _detect_input_kind(source)
    input_sha256_before = _sha256_file(source)

    if expected_size is not None:
        if isinstance(expected_size, bool) or int(expected_size) <= 0:
            raise CdbMasterAdapterError(
                "expected_size must be a positive integer.",
                stage="manifest_integrity",
            )
        actual_size = source.stat().st_size
        if actual_size != int(expected_size):
            raise CdbMasterAdapterError(
                f"Input size {actual_size:,} bytes does not match expected manifest size {int(expected_size):,} bytes.",
                stage="manifest_integrity",
            )

    if expected_md5 is not None:
        normalized_md5 = str(expected_md5).strip().casefold()
        if normalized_md5:
            actual_md5 = _md5_file(source)
            if actual_md5 != normalized_md5:
                raise CdbMasterAdapterError(
                    "Input MD5 does not match expected manifest digest.",
                    stage="manifest_integrity",
                )

    if expected_sha256 is not None:
        normalized_expected = str(expected_sha256).strip().casefold()
        if normalized_expected and input_sha256_before != normalized_expected:
            raise CdbMasterAdapterError(
                "Input SHA-256 does not match expected manifest/container digest.",
                stage="manifest_integrity",
            )

    reused_prov = _can_reuse_existing(
        target_db=target_db,
        provenance_path=prov_path,
        source_kind=source_kind,
        input_sha256=input_sha256_before,
        truth_version=truth_version,
        skip_signature=skip_signature,
        force=force,
        expected_contract_sha256=expected_contract_sha256,
    )
    if reused_prov is not None:
        return DerivedMasterDbResult(
            derived_db_path=target_db,
            provenance_path=prov_path,
            provenance=reused_prov,
            reused=True,
            table_count=int(reused_prov.get("table_count") or 0),
            rsa_signature_status=str(reused_prov.get("rsa_signature_status") or ""),
            aes_gcm_status=str(reused_prov.get("aes_gcm_status") or ""),
            source_cdb_sha256=reused_prov.get("source_cdb_sha256"),
            decoded_sqlite_sha256=str(reused_prov.get("decoded_sqlite_sha256") or ""),
            derived_db_sha256=str(reused_prov.get("derived_db_sha256") or ""),
            warnings=tuple(str(w) for w in reused_prov.get("warnings") or ()),
        )

    staged_db: Path | None = None
    staged_prov: Path | None = None
    backup_db: Path | None = None
    temp_decode_dir: tempfile.TemporaryDirectory[str] | None = None

    try:
        warnings: list[str] = []
        source_cdb_sha256: str | None = None
        decoded_sqlite_sha256 = ""
        rsa_signature_status = "not_applicable"
        aes_gcm_status = "not_applicable"
        decryption_outcome = "decoded_sqlite_input"

        if source_kind == "cdb_v3":
            temp_decode_dir = tempfile.TemporaryDirectory(prefix="kyouka_cdb_decode_")
            decoded_sqlite_path = Path(temp_decode_dir.name) / "decoded_0003.sqlite"
            cdb_report = inspect_cdb_v3(
                source,
                decoded_sqlite_path,
                certificate_path=certificate_path,
                tally_path=tally_path,
                skip_signature=skip_signature,
                overwrite=True,
                expected_size=expected_size,
                expected_md5=expected_md5,
                expected_sha256=expected_sha256,
                provenance={
                    "truth_version": str(truth_version) if truth_version is not None else "",
                },
                limits=limits,
            )
            decryption_outcome = str(cdb_report.get("outcome") or "failed")
            rsa_signature_status = str(
                (cdb_report.get("rsa_signature") or {}).get("status") or "not_reached"
            )
            aes_gcm_status = str(
                (cdb_report.get("aes_gcm") or {}).get("status") or "not_reached"
            )
            if decryption_outcome not in {"complete", "partial"}:
                raise CdbMasterAdapterError(
                    str(cdb_report.get("message") or "Coneshell V3 decode failed."),
                    stage=str(cdb_report.get("first_failed_stage") or "cdb_decode"),
                    code=decryption_outcome,
                )
            source_cdb_sha256 = str(
                (cdb_report.get("input") or {}).get("sha256") or ""
            ).strip().casefold()
            if source_cdb_sha256 != input_sha256_before:
                raise CdbMasterAdapterError(
                    "CDB source file changed between initial hash and V3 reader open.",
                    stage="input_immutability",
                )
            decoded_sqlite_sha256 = str((cdb_report.get("output") or {}).get("sha256") or "")
            warnings.extend(str(w) for w in cdb_report.get("warnings") or ())
            active_sqlite_path = decoded_sqlite_path
        else:
            try:
                validate_obfuscated_sqlite(source, limits)
            except CdbError as exc:
                raise CdbMasterAdapterError(str(exc), stage=exc.stage, code=exc.code) from exc
            decoded_sqlite_sha256 = input_sha256_before
            active_sqlite_path = source

        try:
            anchor_report = resolve_cdb_anchor_map(
                active_sqlite_path,
                anchor_specs=validated_specs,
                limits=limits,
            )
        except CdbError as exc:
            raise CdbMasterAdapterError(str(exc), stage=exc.stage, code=exc.code) from exc

        _apply_adapter_policy(anchor_report, validated_specs)

        staged_db = _create_unique_temp(target_db, suffix=".tmp")
        _copy_resolved_tables_to_derived(
            active_sqlite_path,
            staged_db,
            anchor_report=anchor_report,
            specs=validated_specs,
            limits=limits,
        )

        warnings.extend(anchor_report["warnings"])
        warnings = [w if w.isascii() else "Non-ASCII diagnostic omitted." for w in warnings]
        ok, val_msg, table_count = _validate_derived_database(staged_db)
        if not ok:
            raise CdbMasterAdapterError(
                f"Derived SQLite failed validation: {val_msg}",
                stage="derived_validation",
            )

        if table_count != len(anchor_report["resolved_tables"]):
            raise CdbMasterAdapterError("Derived table count mismatch.", stage="derived_validation")
        derived_db_sha256 = _sha256_file(staged_db)

        # Invariant 149-F8: input .cdb / .sqlite must remain byte-identical.
        input_sha256_after = _sha256_file(source)
        if input_sha256_after != input_sha256_before:
            raise CdbMasterAdapterError(
                "Input file SHA-256 changed unexpectedly during read-only derivation.",
                stage="input_immutability",
            )

        specs_by_name = {spec.logical_name: spec for spec in validated_specs}
        resolved_summary = {
            name: {
                "canonical_table": info["canonical_table"],
                "twin_tables": list(info["twin_tables"]),
                "row_count": int(info["row_count"]),
                "columns": sorted(info["columns"].keys()),
                **{
                    key: info[key]
                    for key in ("unavailable_columns", "unmapped_column_census")
                    if key in info
                },
                "pk_columns": list(
                    _canonical_pk_columns(
                        specs_by_name[name], info["columns"], info["pk_cols"]
                    )[0]
                ),
            }
            for name, info in sorted(anchor_report["resolved_tables"].items())
        }
        optional_missing = sorted(
            name
            for name, st in (anchor_report.get("table_statuses") or {}).items()
            if st == "optional_missing"
        )
        provenance = {
            "schema_version": 1,
            "adapter_schema_version": ADAPTER_SCHEMA_VERSION,
            "adapter_contract_sha256": expected_contract_sha256,
            "application_version": __version__,
            "provider": "official_cdb",
            "derived_db_filename": target_db.name,
            "truth_version": str(truth_version) if truth_version is not None else "",
            "source_kind": source_kind,
            "source_cdb_sha256": source_cdb_sha256,
            "decoded_sqlite_sha256": decoded_sqlite_sha256,
            "derived_db_sha256": derived_db_sha256,
            "rsa_signature_status": rsa_signature_status,
            "aes_gcm_status": aes_gcm_status,
            "decryption_outcome": decryption_outcome,
            "resolved_tables": resolved_summary,
            "optional_missing_tables": optional_missing,
            "optional_table_issues": anchor_report["optional_table_issues"],
            "table_count": table_count,
            "warnings": warnings,
            "built_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

        staged_prov = _create_unique_temp(prov_path, suffix=".tmp")
        staged_prov.write_text(
            json.dumps(provenance, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )

        previous_existed = target_db.is_file()
        if previous_existed:
            backup_db = _create_unique_temp(target_db, suffix=".bak")
            shutil.copy2(target_db, backup_db)

        os.replace(staged_db, target_db)
        staged_db = None
        try:
            os.replace(staged_prov, prov_path)
            staged_prov = None
        except Exception as prov_exc:
            if previous_existed and backup_db is not None and backup_db.is_file():
                # Restore directly, retaining the backup if the filesystem rejects rollback.
                restore_path, backup_db = backup_db, None
                os.replace(restore_path, target_db)
            else:
                target_db.unlink(missing_ok=True)
            raise CdbMasterAdapterError(
                f"Failed to promote provenance sidecar; derived DB rolled back: {prov_exc}",
                stage="provenance_write",
            ) from prov_exc

        return DerivedMasterDbResult(
            derived_db_path=target_db,
            provenance_path=prov_path,
            provenance=provenance,
            reused=False,
            table_count=table_count,
            rsa_signature_status=rsa_signature_status,
            aes_gcm_status=aes_gcm_status,
            source_cdb_sha256=source_cdb_sha256,
            decoded_sqlite_sha256=decoded_sqlite_sha256,
            derived_db_sha256=derived_db_sha256,
            warnings=tuple(warnings),
        )
    finally:
        if temp_decode_dir is not None:
            temp_decode_dir.cleanup()
        if staged_db is not None:
            staged_db.unlink(missing_ok=True)
        if staged_prov is not None:
            staged_prov.unlink(missing_ok=True)
        if backup_db is not None:
            backup_db.unlink(missing_ok=True)


__all__ = [
    "ADAPTER_SCHEMA_VERSION",
    "CdbMasterAdapterError",
    "DerivedMasterDbResult",
    "MASTER_CDB_PROVENANCE_FILENAME",
    "build_derived_master_db",
    "compute_adapter_contract_sha256",
    "current_master_adapter_contract_sha256",
    "is_matching_adapter_contract",
]
