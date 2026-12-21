"""Standalone read-only streaming JP text corpus exporter for local Unity AssetBundles.

Strict safety and boundary guarantees:
- Read-only on all input .unity3d / .asset files (never modifies source bytes).
- G-07 pre-UnityPy boundary: allowlists only .unity3d/.asset in directory walks,
  explicitly rejects/skips .cdb, .cdb.sig, .sig, .db, .sqlite, .sqlite3, .db3,
  and sniffs SQLite/Coneshell V3/V4 magic headers before calling UnityPy.load().
- Processes one bundle at a time (del env + gc.collect()) and streams rows to
  staged CSV/TSV/JSON files under explicit aggregate run limits.
- Reuses proven path-safety, atomic-promotion, hashing, and zero-JP sanitization
  helpers from coneshell_v3 and cdb_full_extract.
"""
from __future__ import annotations

import csv
import gc
import hashlib
import json
import os
import stat
import struct
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TextIO

from . import __version__
from .asset_bundle import (
    MAX_BUNDLE_JAPANESE_TEXT_BYTES,
    BundleInspectionLimitError,
    _get_unitypy,
)
from .bundle_content_index import (
    BundleContentProfile,
    TextAssetPayloadKind,
    classify_text_asset_name,
    sniff_text_asset_payload,
)
from .cdb_full_extract import _sanitize_no_jp
from .coneshell_v3 import (
    CdbError,
    ReadLimits,
    SQLITE_MAGIC,
    V3_MAGIC,
    _atomic_promote,
    _canonical,
    _ensure_distinct_paths,
    _hash_staged_file,
    _is_reparse_or_symlink,
    _reject_link_components,
    _validate_output_target,
)
from .monobehaviour_extractors import (
    UnityHierarchyResolver,
    classify_ui_text_component,
    extract_consttext_records,
    extract_lipsyncothers_records,
    extract_subtitle_records,
    extract_ui_component_texts,
)
from .story_deserializer import CommandId, extract_story_command_texts
from .translation_export import (
    TRANSLATION_TABLE_FIELDS,
    contains_japanese_text,
    spreadsheet_safe_cell,
)
from .typetree_provider import (
    DISABLED_TYPETREE_PROVIDER,
    TypeTreeProvider,
    load_typetree_provider,
)
from .unity_text import (
    CORPUS_EXTRACTION_BOUNDS,
    decode_text_asset_payload,
    extract_japanese_text_fields_detailed,
    extract_text_asset_fields_detailed,
    has_game_specific_typetree,
    read_monobehaviour_header_safe,
    read_monobehaviour_typetree_checked,
    read_monoscript_metadata,
)

UNITY_EXPORT_SCHEMA_VERSION = 1
ALLOWED_UNITY_EXTENSIONS = frozenset({".unity3d", ".asset"})
FORBIDDEN_NON_UNITY_EXTENSIONS = frozenset(
    {".cdb", ".sig", ".db", ".sqlite", ".sqlite3", ".db3"}
)
VALID_EXPORT_FORMATS = frozenset({"csv", "tsv", "json", "all"})
V2_MAGIC = 0x02007ADA  # Little-endian wire bytes: DA 7A 00 02
V4_MAGIC = 0x04007ADA  # Little-endian wire bytes: DA 7A 00 04
CDB_0004_MAGIC = 0xB86F4E76  # Little-endian wire bytes: 76 4E 6F B8
_MAX_UNPARSED_CLASS_KEYS = 100


@dataclass(frozen=True)
class UnityExportLimits:
    """Aggregate run limits for standalone streaming Unity text export."""

    max_files: int = 10_000
    max_total_input_bytes: int = 4 * 1024 * 1024 * 1024
    max_total_rows: int = 2_000_000
    max_total_text_bytes: int = 512 * 1024 * 1024
    max_unique_digests: int = 500_000
    max_objects_per_bundle: int = 100_000
    max_staged_output_bytes: int = 1024 * 1024 * 1024
    max_raw_text_bytes_per_bundle: int = MAX_BUNDLE_JAPANESE_TEXT_BYTES

    def __post_init__(self) -> None:
        for name in (
            "max_files",
            "max_total_input_bytes",
            "max_total_rows",
            "max_total_text_bytes",
            "max_unique_digests",
            "max_objects_per_bundle",
            "max_staged_output_bytes",
            "max_raw_text_bytes_per_bundle",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer.")


class _InputBudgetExceeded(Exception):
    """Raised when reading/sizing a bundle would exceed remaining max_total_input_bytes."""


class _ExportWriterError(Exception):
    """Raised when staging/writing/serializing an output row fails."""


class _PromotionRollbackError(Exception):
    """Raised when atomic promotion fails and rollback also encounters errors."""

    def __init__(self, cause: Exception, rollback_errors: list[str]) -> None:
        super().__init__(str(cause))
        self.cause = cause
        self.rollback_errors = rollback_errors


@dataclass(frozen=True)
class _BundleDiscoveryResult:
    bundles: list[tuple[Path, str]]
    skipped_count: int
    skipped_reasons: dict[str, int]
    run_warnings: list[str]
    fatal_error: str | None
    source_canonicals: set[str]
    source_dev_inos: set[tuple[int, int]]


def _value(data: Any, key: str, default: Any = None) -> Any:
    if isinstance(data, Mapping):
        return data.get(key, default)
    return getattr(data, key, default)


def _canonical_entry_id(
    bundle_rel_path: str,
    serialized_file_key: str,
    path_id: int,
    full_field_path: str,
    occurrence_index: int,
) -> str:
    """Compute a collision-free injective entry_id from the full 5-tuple."""
    canonical = json.dumps(
        [
            str(bundle_rel_path),
            str(serialized_file_key),
            int(path_id),
            str(full_field_path),
            int(occurrence_index),
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8", errors="surrogateescape")
    return "unity_" + hashlib.sha256(canonical).hexdigest()[:32]


def _check_non_unity_extension(path: Path) -> str | None:
    """Return a non-empty skip/rejection reason if path is not an allowed Unity bundle."""
    name_cf = path.name.casefold()
    if name_cf.endswith(".cdb.sig"):
        return "forbidden_extension:.cdb.sig"
    suffix = path.suffix.casefold()
    if suffix in FORBIDDEN_NON_UNITY_EXTENSIONS:
        return f"forbidden_extension:{suffix}"
    if suffix not in ALLOWED_UNITY_EXTENSIONS:
        return f"unsupported_extension:{suffix or '(none)'}"
    return None


def _sniff_forbidden_magic(path: Path) -> str | None:
    """Inspect leading file magic bytes before calling UnityPy.load()."""
    try:
        with path.open("rb") as stream:
            header = stream.read(16)
    except OSError as exc:
        return f"header_read_error:{type(exc).__name__}"
    if header.startswith(SQLITE_MAGIC):
        return "forbidden_magic:sqlite3"
    if len(header) >= 4:
        magic_le = int(struct.unpack("<I", header[:4])[0])
        if magic_le == V2_MAGIC:
            return "forbidden_magic:coneshell_v2"
        if magic_le == V3_MAGIC:
            return "forbidden_magic:coneshell_v3"
        if magic_le == V4_MAGIC:
            return "forbidden_magic:coneshell_v4"
        if magic_le == CDB_0004_MAGIC:
            return "forbidden_magic:cdb_0004"
    return None


def _hash_bundle_file(
    path: Path,
    *,
    max_bytes: int | None = None,
) -> tuple[int, str, str]:
    md5 = hashlib.md5(usedforsecurity=False)
    sha256 = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        if max_bytes is not None:
            st = os.fstat(stream.fileno())
            if st.st_size > max_bytes:
                raise _InputBudgetExceeded()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            if max_bytes is not None and size > max_bytes:
                raise _InputBudgetExceeded()
            md5.update(chunk)
            sha256.update(chunk)
    return size, md5.hexdigest(), sha256.hexdigest()


def _create_stage_file(target_path: Path) -> Path:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{target_path.name}.",
        suffix=".stage",
        dir=target_path.parent,
    )
    os.close(fd)
    return Path(temp_name)


def _promote_staged_outputs(
    staged_pairs: list[tuple[str, Path, Path]],
    *,
    overwrite: bool,
    read_limits: ReadLimits,
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Verify staged hashes and promote all outputs in one rollback-capable transaction."""
    verified: list[tuple[str, Path, Path, int, str, os.stat_result]] = []
    for label, staged_path, dest_path in staged_pairs:
        _validate_output_target(dest_path, overwrite=overwrite, stage="atomic_output_write")
        byte_size, sha256_hex = _hash_staged_file(staged_path, read_limits)
        staged_stat = staged_path.lstat()
        verified.append((label, staged_path, dest_path, byte_size, sha256_hex, staged_stat))

    newly_promoted: list[Path] = []
    backups: list[tuple[Path, Path]] = []
    cleanup_warnings: list[str] = []
    output_manifest: dict[str, dict[str, Any]] = {}

    try:
        for label, staged_path, dest_path, byte_size, sha256_hex, staged_stat in verified:
            had_existing = False
            if overwrite and os.path.lexists(dest_path):
                dest_st = dest_path.lstat()
                if (
                    _is_reparse_or_symlink(dest_path)
                    or dest_path.is_dir()
                    or not stat.S_ISREG(dest_st.st_mode)
                    or dest_st.st_nlink > 1
                ):
                    raise CdbError(
                        "atomic_output_write",
                        f"Refusing to overwrite symlink, reparse point, directory, or hardlinked file: {dest_path}.",
                    )
                fd, bak_name = tempfile.mkstemp(
                    prefix=f".{dest_path.name}.",
                    suffix=".bak",
                    dir=dest_path.parent,
                )
                os.close(fd)
                backup_path = Path(bak_name)
                try:
                    os.replace(dest_path, backup_path)
                except Exception:
                    backup_path.unlink(missing_ok=True)
                    raise
                backups.append((backup_path, dest_path))
                had_existing = True

            warnings = _atomic_promote(
                staged_path,
                dest_path,
                overwrite=overwrite,
                expected_staged_stat=staged_stat,
            )
            cleanup_warnings.extend(warnings)
            if not had_existing:
                newly_promoted.append(dest_path)
            output_manifest[label] = {
                "path": str(dest_path.resolve()),
                "bytes": byte_size,
                "sha256": sha256_hex,
            }

        for backup_path, _orig_path in backups:
            try:
                backup_path.unlink(missing_ok=True)
            except OSError as exc:
                cleanup_warnings.append(
                    f"Promoted cleanly, but backup cleanup failed for {backup_path.name}: {exc}"
                )
        return output_manifest, cleanup_warnings
    except Exception as exc:
        # Roll back all previously promoted destinations in reverse order.
        rollback_errors: list[str] = []
        for promoted_path in reversed(newly_promoted):
            try:
                promoted_path.unlink(missing_ok=True)
            except OSError as rb_exc:
                rollback_errors.append(f"unlink {promoted_path.name}: {rb_exc}")
        for backup_path, orig_path in reversed(backups):
            try:
                if os.path.lexists(backup_path):
                    os.replace(backup_path, orig_path)
            except OSError as rb_exc:
                rollback_errors.append(f"restore {orig_path.name}: {rb_exc}")
        if rollback_errors:
            raise _PromotionRollbackError(exc, rollback_errors) from exc
        raise
    finally:
        for _label, staged_path, _dest_path, _sz, _h, _st in verified:
            staged_path.unlink(missing_ok=True)


class _StreamingExportWriters:
    """Streams rows directly to staged CSV, TSV, and/or JSON files."""

    def __init__(self, targets: dict[str, Path]) -> None:
        self._targets = dict(targets)
        self._staged: dict[str, Path] = {}
        self._handles: dict[str, TextIO] = {}
        self._csv_writers: dict[str, csv.DictWriter] = {}
        self._json_handle: TextIO | None = None
        self._json_first = True
        self._closed = False

    def open(self) -> None:
        try:
            for fmt, dest in self._targets.items():
                stage = _create_stage_file(dest)
                self._staged[fmt] = stage
                if fmt in {"csv", "tsv"}:
                    handle = stage.open("w", encoding="utf-8", newline="")
                    self._handles[fmt] = handle
                    delimiter = "," if fmt == "csv" else "\t"
                    writer = csv.DictWriter(
                        handle,
                        fieldnames=TRANSLATION_TABLE_FIELDS,
                        delimiter=delimiter,
                        lineterminator="\n",
                        extrasaction="ignore",
                    )
                    writer.writeheader()
                    self._csv_writers[fmt] = writer
                elif fmt == "json":
                    handle = stage.open("w", encoding="utf-8", newline="\n")
                    self._handles[fmt] = handle
                    handle.write("[\n")
                    self._json_handle = handle
        except Exception:
            self.abort()
            raise

    def write_entry(self, entry: Mapping[str, Any]) -> None:
        try:
            context = entry.get("context") or {}
            context_json = json.dumps(
                context,
                ensure_ascii=False,
                separators=(",", ":"),
                default=str,
            )
            json_payload = (
                json.dumps(dict(entry), ensure_ascii=False, default=str)
                if self._json_handle is not None
                else None
            )
            for fmt, writer in self._csv_writers.items():
                row = {
                    field: spreadsheet_safe_cell(entry.get(field, ""))
                    for field in TRANSLATION_TABLE_FIELDS
                    if field != "context_json"
                }
                row["context_json"] = context_json
                writer.writerow(row)

            if self._json_handle is not None and json_payload is not None:
                chunk = json_payload if self._json_first else (",\n" + json_payload)
                self._json_handle.write(chunk)
                self._json_first = False
        except Exception as exc:
            raise _ExportWriterError(f"{type(exc).__name__}: {exc}") from exc

    def finalize_staged(self) -> list[tuple[str, Path, Path]]:
        if self._closed:
            return []
        self._closed = True
        if self._json_handle is not None:
            self._json_handle.write("\n]\n" if not self._json_first else "]\n")
        for handle in self._handles.values():
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
        self._handles.clear()
        return [
            (fmt, self._staged[fmt], self._targets[fmt])
            for fmt in self._targets
        ]

    def abort(self) -> None:
        self._closed = True
        for handle in list(self._handles.values()):
            try:
                handle.close()
            except OSError:
                pass
        self._handles.clear()
        for stage in list(self._staged.values()):
            stage.unlink(missing_ok=True)
        self._staged.clear()


def _discover_unity_bundles(
    input_path: Path,
    limits: UnityExportLimits,
) -> _BundleDiscoveryResult:
    """Walk input_path safely under G-07 allowlist + magic rules."""
    _reject_link_components(input_path)
    if not input_path.exists():
        return _BundleDiscoveryResult(
            bundles=[],
            skipped_count=0,
            skipped_reasons={},
            run_warnings=[],
            fatal_error=f"Input path does not exist: {input_path}",
            source_canonicals=set(),
            source_dev_inos=set(),
        )

    skipped_count = 0
    skipped_reasons: dict[str, int] = {}
    run_warnings: list[str] = []
    source_canonicals: set[str] = set()
    source_dev_inos: set[tuple[int, int]] = set()

    def _note_skip(reason: str) -> None:
        nonlocal skipped_count
        skipped_count += 1
        skipped_reasons[reason] = skipped_reasons.get(reason, 0) + 1

    if input_path.is_file():
        st = input_path.lstat()
        if _is_reparse_or_symlink(input_path) or not stat.S_ISREG(st.st_mode):
            return _BundleDiscoveryResult(
                bundles=[],
                skipped_count=0,
                skipped_reasons={},
                run_warnings=[],
                fatal_error=f"Input must be a regular non-symlink file: {input_path}",
                source_canonicals=source_canonicals,
                source_dev_inos=source_dev_inos,
            )
        source_canonicals.add(_canonical(input_path))
        if st.st_ino:
            source_dev_inos.add((st.st_dev, st.st_ino))
        ext_reason = _check_non_unity_extension(input_path)
        if ext_reason is not None:
            return _BundleDiscoveryResult(
                bundles=[],
                skipped_count=1,
                skipped_reasons={ext_reason: 1},
                run_warnings=[],
                fatal_error=f"Unsupported direct input file ({ext_reason}): {input_path.name}",
                source_canonicals=source_canonicals,
                source_dev_inos=source_dev_inos,
            )
        magic_reason = _sniff_forbidden_magic(input_path)
        if magic_reason is not None:
            return _BundleDiscoveryResult(
                bundles=[],
                skipped_count=1,
                skipped_reasons={magic_reason: 1},
                run_warnings=[],
                fatal_error=f"Rejected non-Unity file header ({magic_reason}): {input_path.name}",
                source_canonicals=source_canonicals,
                source_dev_inos=source_dev_inos,
            )
        return _BundleDiscoveryResult(
            bundles=[(input_path.resolve(), input_path.name)],
            skipped_count=0,
            skipped_reasons={},
            run_warnings=[],
            fatal_error=None,
            source_canonicals=source_canonicals,
            source_dev_inos=source_dev_inos,
        )

    if not input_path.is_dir():
        return _BundleDiscoveryResult(
            bundles=[],
            skipped_count=0,
            skipped_reasons={},
            run_warnings=[],
            fatal_error=f"Input path is neither a regular file nor a directory: {input_path}",
            source_canonicals=source_canonicals,
            source_dev_inos=source_dev_inos,
        )

    resolved_root = input_path.resolve()
    bundles: list[tuple[Path, str]] = []
    # Deterministic sorted walk without following symlinks.
    for dirpath, dirnames, filenames in os.walk(resolved_root, followlinks=False):
        current_dir = Path(dirpath)
        kept_dirs: list[str] = []
        for dirname in sorted(dirnames):
            candidate_dir = current_dir / dirname
            if _is_reparse_or_symlink(candidate_dir):
                _note_skip("symlink_directory")
                continue
            kept_dirs.append(dirname)
        dirnames[:] = kept_dirs

        for filename in sorted(filenames):
            candidate = current_dir / filename
            if _is_reparse_or_symlink(candidate):
                _note_skip("symlink_file")
                continue
            try:
                st = candidate.lstat()
            except OSError:
                _note_skip("stat_error")
                continue
            if not stat.S_ISREG(st.st_mode):
                _note_skip("non_regular_file")
                continue
            source_canonicals.add(_canonical(candidate))
            if st.st_ino:
                source_dev_inos.add((st.st_dev, st.st_ino))
            ext_reason = _check_non_unity_extension(candidate)
            if ext_reason is not None:
                _note_skip(ext_reason)
                continue
            magic_reason = _sniff_forbidden_magic(candidate)
            if magic_reason is not None:
                _note_skip(magic_reason)
                continue

            if len(bundles) >= limits.max_files:
                run_warnings.append(
                    f"Reached max_files limit ({limits.max_files}); remaining bundles were not scanned."
                )
                return _BundleDiscoveryResult(
                    bundles=bundles,
                    skipped_count=skipped_count,
                    skipped_reasons=skipped_reasons,
                    run_warnings=run_warnings,
                    fatal_error=None,
                    source_canonicals=source_canonicals,
                    source_dev_inos=source_dev_inos,
                )

            resolved_file = candidate.resolve()
            try:
                rel_path = resolved_file.relative_to(resolved_root).as_posix()
            except ValueError:
                _note_skip("outside_input_root")
                continue
            bundles.append((resolved_file, rel_path))

    return _BundleDiscoveryResult(
        bundles=bundles,
        skipped_count=skipped_count,
        skipped_reasons=skipped_reasons,
        run_warnings=run_warnings,
        fatal_error=None,
        source_canonicals=source_canonicals,
        source_dev_inos=source_dev_inos,
    )


def _requested_formats(export_format: str) -> tuple[str, ...]:
    fmt = str(export_format or "csv").strip().casefold()
    if fmt not in VALID_EXPORT_FORMATS:
        raise ValueError(
            f"Unsupported export_format {export_format!r}; expected one of {sorted(VALID_EXPORT_FORMATS)}."
        )
    if fmt == "all":
        return ("csv", "tsv", "json")
    return (fmt,)


def export_unity_bundle_texts(
    input_path: Path | str,
    export_dir: Path | str,
    *,
    export_format: str = "csv",
    include_non_japanese: bool = False,
    overwrite: bool = False,
    max_objects: int = 100_000,
    report_json_path: Path | str | None = None,
    limits: UnityExportLimits | None = None,
    typetree_path: Path | str | None = None,
) -> dict[str, Any]:
    """Extract JP text corpus from one local Unity bundle or directory tree.

    Streams rows into staged ``unity_jp_text.{csv,tsv,json}`` files alongside a
    recursively zero-JP-sanitized ``unity_jp_coverage.json`` (and optional
    ``report_json_path``) and promotes all outputs in one rollback-capable
    atomic transaction.
    """
    if limits is not None:
        active_limits = limits
    else:
        if isinstance(max_objects, bool) or not isinstance(max_objects, int) or max_objects <= 0:
            raise ValueError("max_objects must be a positive integer.")
        active_limits = UnityExportLimits(max_objects_per_bundle=max_objects)
    requested_fmts = _requested_formats(export_format)
    src_path = Path(input_path).expanduser()
    out_dir = Path(export_dir).expanduser()
    report_target = (
        Path(report_json_path).expanduser()
        if report_json_path is not None and str(report_json_path).strip()
        else None
    )

    inspected_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    provider = DISABLED_TYPETREE_PROVIDER

    def _base_failed_report(
        message: str,
        *,
        skipped: int = 0,
        reasons: dict[str, int] | None = None,
        discovered: int = 0,
        failed: int = 0,
        warnings: list[str] | None = None,
        bundle_list: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        return _sanitize_no_jp(
            {
                "schema_version": UNITY_EXPORT_SCHEMA_VERSION,
                "inspected_at_utc": inspected_at,
                "application_version": __version__,
                "outcome": "failed",
                "exit_code": 1,
                "message": message,
                "input_path": str(src_path),
                "export_dir": str(out_dir),
                "export_format": str(export_format),
                "include_non_japanese": bool(include_non_japanese),
                "overwrite": bool(overwrite),
                "typetree_provider_mode": provider.mode,
                "typetree_provider_status": provider.status,
                "typetree_fingerprint": provider.typetree_fingerprint,
                "discovered_unity_files": discovered,
                "processed_bundles": 0,
                "partial_bundles": 0,
                "failed_bundles": failed,
                "skipped_non_unity_files": skipped,
                "skipped_non_unity_reasons": dict(sorted((reasons or {}).items())),
                "total_rows": 0,
                "total_text_bytes": 0,
                "unique_jp_strings": 0,
                "unique_jp_strings_at_least": False,
                "category_counts": {
                    "story": 0,
                    "consttext": 0,
                    "subtitle": 0,
                    "lipsyncothers": 0,
                    "uitext": 0,
                    "text_asset": 0,
                    "monobehaviour": 0,
                },
                "payload_kind_counts": {},
                "truncated_objects": 0,
                "truncation_reasons": [],
                "text_decode_failures": 0,
                "story_parse_failures": 0,
                "story_decode_warnings": 0,
                "unparsed_monobehaviour_count": 0,
                "unparsed_monobehaviour_classes": {},
                "run_limit_warnings": list(warnings or []),
                "outputs": {},
                "bundles": list(bundle_list or []),
            }
        )

    try:
        discovery = _discover_unity_bundles(src_path, active_limits)
    except (CdbError, OSError, ValueError) as exc:
        return _base_failed_report(str(exc))

    bundles = discovery.bundles
    skipped_count = discovery.skipped_count
    skipped_reasons = discovery.skipped_reasons
    run_warnings = discovery.run_warnings
    fatal_err = discovery.fatal_error
    discovery_limit_hit = bool(run_warnings)

    if fatal_err is not None:
        return _base_failed_report(fatal_err, skipped=skipped_count, reasons=skipped_reasons)

    # Validate output directory and pairwise-distinct output paths + O(N) source collision check.
    try:
        _reject_link_components(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        if _is_reparse_or_symlink(out_dir) or not out_dir.is_dir():
            raise CdbError("path_safety", f"Export directory must be a non-symlink directory: {out_dir}")
        data_targets: dict[str, Path] = {
            fmt: out_dir / f"unity_jp_text.{fmt}" for fmt in requested_fmts
        }
        coverage_target = out_dir / "unity_jp_coverage.json"

        output_map: dict[str, Path | None] = {
            "coverage_json": coverage_target,
            "report_json": report_target,
        }
        for fmt, target in data_targets.items():
            output_map[f"data_{fmt}"] = target
        _ensure_distinct_paths(output_map)

        resolved_src_root = src_path.resolve() if discovery_limit_hit and src_path.is_dir() else None
        for out_label, out_path in output_map.items():
            if out_path is None:
                continue
            if _canonical(out_path) in discovery.source_canonicals:
                raise CdbError(
                    "path_safety",
                    f"Path collision: {out_label} aliases an input source file ({out_path}).",
                )
            if os.path.lexists(out_path) and not _is_reparse_or_symlink(out_path):
                out_st = out_path.lstat()
                if out_st.st_ino and (out_st.st_dev, out_st.st_ino) in discovery.source_dev_inos:
                    raise CdbError(
                        "path_safety",
                        f"Path collision: {out_label} aliases an input source file ({out_path}).",
                    )
                if resolved_src_root is not None:
                    resolved_out = out_path.resolve(strict=False)
                    if resolved_out.is_relative_to(resolved_src_root):
                        raise CdbError(
                            "path_safety",
                            f"Path collision: {out_label} resides inside a partially-walked input directory ({out_path}).",
                        )

        for target in (*data_targets.values(), coverage_target):
            _validate_output_target(target, overwrite=overwrite, stage="atomic_output_write")
        if report_target is not None:
            _reject_link_components(report_target.parent)
            report_target.parent.mkdir(parents=True, exist_ok=True)
            _validate_output_target(report_target, overwrite=overwrite, stage="report_write")
    except (CdbError, OSError, ValueError) as exc:
        return _base_failed_report(str(exc), skipped=skipped_count, reasons=skipped_reasons)

    unitypy = _get_unitypy()
    if unitypy is None:
        return _base_failed_report(
            "UnityPy is not installed. Install project dependencies before running --export-unity-text.",
            skipped=skipped_count,
            reasons=skipped_reasons,
        )

    try:
        provider = load_typetree_provider(typetree_path, strict=False)
    except Exception as exc:
        err_msg = f"TypeTree provider error: {type(exc).__name__}: {exc}"[:300]
        provider = TypeTreeProvider(
            mode="error",
            status="error",
            active=False,
            typetree_path=str(typetree_path or ""),
            warnings=(err_msg,),
            error=err_msg,
        )
    if provider.warnings:
        for warn in provider.warnings:
            if warn not in run_warnings:
                run_warnings.append(warn)
    provider_degraded = provider.mode != "none" and provider.status in {
        "unavailable_dependency",
        "error",
    }

    writers = _StreamingExportWriters(data_targets)
    try:
        writers.open()
    except OSError as exc:
        return _base_failed_report(
            f"Unable to open staged output files: {exc}",
            skipped=skipped_count,
            reasons=skipped_reasons,
        )

    total_input_bytes = 0
    total_rows = 0
    total_text_bytes = 0
    unique_digests: set[bytes] = set()
    unique_digests_capped = False
    category_counts = {
        "story": 0,
        "consttext": 0,
        "subtitle": 0,
        "lipsyncothers": 0,
        "uitext": 0,
        "text_asset": 0,
        "monobehaviour": 0,
    }
    payload_kind_counts: dict[str, int] = {}
    truncated_objects = 0
    truncation_reasons_set: set[str] = set()
    text_decode_failures = 0
    story_parse_failures = 0
    story_decode_warnings = 0
    unparsed_monobehaviour_count = 0
    unparsed_monobehaviour_classes: dict[str, int] = {}
    bundle_reports: list[dict[str, Any]] = []
    processed_bundles = 0
    partial_bundles = 0
    failed_bundles = 0
    run_limit_hit = False

    def _emit_row(
        *,
        bundle_rel_path: str,
        serialized_file_key: str,
        path_id: int,
        source_table: str,
        category_key: str,
        record_key: str,
        record_title: str,
        full_field_path: str,
        occurrence_index: int,
        source_text: str,
        context: dict[str, Any],
    ) -> bool:
        nonlocal total_rows, total_text_bytes, unique_digests_capped, run_limit_hit
        text_bytes = len(source_text.encode("utf-8", errors="replace"))
        if total_rows >= active_limits.max_total_rows:
            if not run_limit_hit:
                run_warnings.append(
                    f"Reached max_total_rows limit ({active_limits.max_total_rows}); remaining rows were not exported."
                )
            run_limit_hit = True
            return False
        if total_text_bytes + text_bytes > active_limits.max_total_text_bytes:
            if not run_limit_hit:
                run_warnings.append(
                    f"Reached max_total_text_bytes limit ({active_limits.max_total_text_bytes}); remaining rows were not exported."
                )
            run_limit_hit = True
            return False

        entry_id = _canonical_entry_id(
            bundle_rel_path,
            serialized_file_key,
            path_id,
            full_field_path,
            occurrence_index,
        )
        source_sha256 = hashlib.sha256(
            source_text.encode("utf-8", errors="replace")
        ).hexdigest()
        full_context = dict(context)
        full_context["source_text_sha256"] = source_sha256
        entry = {
            "entry_id": entry_id,
            "source_language": "ja",
            "target_language": "en",
            "source_table": source_table,
            "record_key": record_key,
            "record_title": record_title,
            "field_path": full_field_path,
            "source_text": source_text,
            "translation": "",
            "context": full_context,
        }
        writers.write_entry(entry)
        total_rows += 1
        total_text_bytes += text_bytes
        category_counts[category_key] = category_counts.get(category_key, 0) + 1
        if contains_japanese_text(source_text):
            digest16 = hashlib.sha256(
                source_text.encode("utf-8", errors="replace")
            ).digest()[:16]
            if digest16 not in unique_digests:
                if len(unique_digests) < active_limits.max_unique_digests:
                    unique_digests.add(digest16)
                else:
                    unique_digests_capped = True
        return True

    try:
        for bundle_path, bundle_rel_path in bundles:
            if run_limit_hit:
                break
            remaining_input_bytes = active_limits.max_total_input_bytes - total_input_bytes
            try:
                bundle_size, bundle_md5, bundle_sha256 = _hash_bundle_file(
                    bundle_path,
                    max_bytes=remaining_input_bytes,
                )
            except _InputBudgetExceeded:
                run_limit_hit = True
                run_warnings.append(
                    f"Reached max_total_input_bytes limit ({active_limits.max_total_input_bytes}); remaining bundles were not scanned."
                )
                break
            except OSError as exc:
                failed_bundles += 1
                bundle_reports.append(
                    {
                        "relative_path": bundle_rel_path,
                        "size": 0,
                        "md5": "",
                        "sha256": "",
                        "object_count": 0,
                        "extracted_entries": 0,
                        "status": "failed",
                        "error": f"{type(exc).__name__}: {exc}"[:300],
                    }
                )
                continue

            total_input_bytes += bundle_size

            env: Any = None
            bundle_status = "complete"
            bundle_error = ""
            bundle_objects = 0
            bundle_entries = 0
            bundle_raw_text_asset_bytes = 0
            occurrence_tracker: dict[tuple[str, int, str], int] = {}

            def _next_occurrence(sf_key: str, pid: int, fpath: str) -> int:
                key = (sf_key, pid, fpath)
                occ = occurrence_tracker.get(key, 0)
                occurrence_tracker[key] = occ + 1
                return occ

            hierarchy_resolver: UnityHierarchyResolver | None = None
            bundle_object_list: list[Any] = []
            raw_obj: Any = None
            obj: Any = None
            data: Any = None
            raw_payload: Any = None
            tree: Any = None

            try:
                env = unitypy.load(str(bundle_path))
                attach_warnings: list[str] = []
                attached_gen = provider.attach_to_environment(
                    env,
                    warnings_out=attach_warnings,
                )
                for warn in attach_warnings:
                    if warn not in run_warnings:
                        run_warnings.append(warn)
                if provider.active and attached_gen is None:
                    provider_degraded = True
                hierarchy_resolver = UnityHierarchyResolver()
                for raw_obj in env.objects:
                    if run_limit_hit:
                        bundle_status = "partial"
                        break
                    bundle_objects += 1
                    if bundle_objects > active_limits.max_objects_per_bundle:
                        truncated_objects += 1
                        truncation_reasons_set.add("max_objects_per_bundle")
                        raise BundleInspectionLimitError(
                            f"Bundle {bundle_rel_path} exceeded max_objects ({active_limits.max_objects_per_bundle})."
                        )
                    obj_type_name = str(
                        _value(_value(raw_obj, "type"), "name", "") or "Unknown"
                    )
                    if obj_type_name in {"GameObject", "Transform", "RectTransform"}:
                        hierarchy_resolver.register_object(raw_obj)
                    elif obj_type_name in {"TextAsset", "MonoBehaviour", "ScriptableObject"}:
                        bundle_object_list.append(raw_obj)

                for obj in bundle_object_list:
                    if run_limit_hit:
                        bundle_status = "partial"
                        break
                    object_type = str(
                        _value(_value(obj, "type"), "name", "") or "Unknown"
                    )
                    try:
                        path_id = int(_value(obj, "path_id", 0) or 0)
                    except (TypeError, ValueError, OverflowError):
                        path_id = 0
                    assets_file = getattr(obj, "assets_file", None)
                    sf_key = str(getattr(assets_file, "name", "") or "")
                    container = str(getattr(obj, "container", "") or "")

                    try:
                        if object_type == "MonoBehaviour":
                            data = read_monobehaviour_header_safe(obj)
                        elif object_type == "ScriptableObject":
                            data = obj.read(check_read=False)
                        else:
                            data = obj.read()
                    except Exception as exc:
                        bundle_status = "partial"
                        if not bundle_error:
                            bundle_error = f"path_id={path_id} {type(exc).__name__}: {exc}"[:300]
                        continue

                    object_name = str(_value(data, "m_Name", "") or "")

                    if object_type == "TextAsset":
                        raw_payload = _value(data, "m_Script", None)
                        if isinstance(raw_payload, str):
                            if len(raw_payload) > active_limits.max_raw_text_bytes_per_bundle:
                                payload_bytes = active_limits.max_raw_text_bytes_per_bundle + 1
                            else:
                                payload_bytes = len(
                                    raw_payload.encode("utf-8", errors="surrogateescape")
                                )
                        elif isinstance(raw_payload, memoryview):
                            payload_bytes = raw_payload.nbytes
                        elif isinstance(raw_payload, (bytes, bytearray)):
                            payload_bytes = len(raw_payload)
                        else:
                            payload_bytes = 0
                        bundle_raw_text_asset_bytes += payload_bytes
                        if bundle_raw_text_asset_bytes > active_limits.max_raw_text_bytes_per_bundle:
                            truncated_objects += 1
                            truncation_reasons_set.add("max_raw_text_bytes_per_bundle")
                            raise BundleInspectionLimitError(
                                f"Bundle {bundle_rel_path} exceeded raw TextAsset byte cap "
                                f"({active_limits.max_raw_text_bytes_per_bundle})."
                            )

                        sniffed = sniff_text_asset_payload(raw_payload)
                        payload_kind_counts[sniffed.value] = (
                            payload_kind_counts.get(sniffed.value, 0) + 1
                        )
                        category = classify_text_asset_name(
                            object_name,
                            bundle_path.name,
                            payload=raw_payload,
                        )
                        if category == BundleContentProfile.STORY_ONLY.value:
                            try:
                                if isinstance(raw_payload, str):
                                    story_bytes = raw_payload.encode(
                                        "utf-8", errors="surrogateescape"
                                    )
                                elif isinstance(raw_payload, memoryview):
                                    story_bytes = raw_payload.tobytes()
                                elif isinstance(raw_payload, (bytes, bytearray)):
                                    story_bytes = bytes(raw_payload)
                                else:
                                    raise TypeError("Unsupported Story payload type.")

                                story_res = extract_story_command_texts(
                                    story_bytes,
                                    include_non_japanese=include_non_japanese,
                                    max_commands=CORPUS_EXTRACTION_BOUNDS.max_nodes,
                                    max_fields=CORPUS_EXTRACTION_BOUNDS.max_fields,
                                    max_text_length=CORPUS_EXTRACTION_BOUNDS.max_text_length,
                                    collect_commands=True,
                                )
                                story_decode_warnings += story_res.decode_warning_count
                                if story_res.truncated:
                                    truncated_objects += 1
                                    truncation_reasons_set.update(story_res.truncation_reasons)
                                    bundle_status = "partial"
                                if story_res.decode_warning_count > 0:
                                    bundle_status = "partial"
                                if story_res.total_commands == 0 and not story_res.truncated:
                                    story_parse_failures += 1
                                    bundle_status = "partial"

                                cmd_by_idx = {
                                    rec.command_index: rec for rec in story_res.commands
                                }
                                for field in story_res.text_fields:
                                    # Parse command index from story[{idx}].arguments[{arg_idx}]
                                    cmd_idx = -1
                                    try:
                                        cmd_idx = int(
                                            field.field_path.split("[", 1)[1].split("]", 1)[0]
                                        )
                                    except (IndexError, ValueError):
                                        cmd_idx = -1
                                    cmd_rec = cmd_by_idx.get(cmd_idx)
                                    speaker_hint = ""
                                    if (
                                        cmd_rec is not None
                                        and cmd_rec.command_id == CommandId.PRINT.value
                                        and len(cmd_rec.arguments) >= 2
                                    ):
                                        speaker_hint = cmd_rec.arguments[0]
                                    occ = _next_occurrence(sf_key, path_id, field.field_path)
                                    emitted = _emit_row(
                                        bundle_rel_path=bundle_rel_path,
                                        serialized_file_key=sf_key,
                                        path_id=path_id,
                                        source_table="unity_story",
                                        category_key="story",
                                        record_key=f"{bundle_rel_path}::{object_name or path_id}",
                                        record_title=object_name or bundle_path.name,
                                        full_field_path=field.field_path,
                                        occurrence_index=occ,
                                        source_text=field.source_text,
                                        context={
                                            "bundle_rel_path": bundle_rel_path,
                                            "serialized_file": sf_key,
                                            "path_id": path_id,
                                            "object_name": object_name,
                                            "container": container,
                                            "payload_kind": sniffed.value,
                                            "command_id": cmd_rec.command_id if cmd_rec else -1,
                                            "command_name": cmd_rec.command_name if cmd_rec else "",
                                            "is_unknown_command": cmd_rec.is_unknown if cmd_rec else False,
                                            "speaker_hint": speaker_hint,
                                        },
                                    )
                                    if not emitted:
                                        bundle_status = "partial"
                                        break
                                    bundle_entries += 1
                            except _ExportWriterError:
                                raise
                            except Exception as exc:
                                story_parse_failures += 1
                                bundle_status = "partial"
                                if not bundle_error:
                                    bundle_error = f"Story path_id={path_id} {type(exc).__name__}: {exc}"[:300]
                        elif category == BundleContentProfile.SPINE_ONLY.value:
                            continue
                        elif sniffed == TextAssetPayloadKind.UTF16_UNSUPPORTED:
                            text_decode_failures += 1
                            bundle_status = "partial"
                        elif sniffed == TextAssetPayloadKind.BINARY_OPAQUE:
                            if isinstance(raw_payload, (str, bytes, bytearray, memoryview)) and len(raw_payload) > 0:
                                text_decode_failures += 1
                                bundle_status = "partial"
                        elif sniffed == TextAssetPayloadKind.EMPTY:
                            pass
                        else:
                            decoded_text = decode_text_asset_payload(raw_payload)
                            if decoded_text is None:
                                if raw_payload is not None and (
                                    not isinstance(raw_payload, (str, bytes, bytearray, memoryview))
                                    or len(raw_payload) > 0
                                ):
                                    text_decode_failures += 1
                                    bundle_status = "partial"
                                continue
                            if sniffed == TextAssetPayloadKind.JSON and decoded_text:
                                try:
                                    json.loads(decoded_text)
                                except (json.JSONDecodeError, UnicodeError, ValueError):
                                    bundle_status = "partial"
                            ta_res = extract_text_asset_fields_detailed(
                                decoded_text,
                                bounds=CORPUS_EXTRACTION_BOUNDS,
                                include_non_japanese=include_non_japanese,
                            )
                            if ta_res.truncated:
                                truncated_objects += 1
                                truncation_reasons_set.update(ta_res.truncation_reasons)
                                bundle_status = "partial"
                            for field in ta_res.fields:
                                occ = _next_occurrence(sf_key, path_id, field.field_path)
                                emitted = _emit_row(
                                    bundle_rel_path=bundle_rel_path,
                                    serialized_file_key=sf_key,
                                    path_id=path_id,
                                    source_table="unity_text_asset",
                                    category_key="text_asset",
                                    record_key=f"{bundle_rel_path}::{object_name or path_id}",
                                    record_title=object_name or bundle_path.name,
                                    full_field_path=field.field_path,
                                    occurrence_index=occ,
                                    source_text=field.source_text,
                                    context={
                                        "bundle_rel_path": bundle_rel_path,
                                        "serialized_file": sf_key,
                                        "path_id": path_id,
                                        "object_name": object_name,
                                        "container": container,
                                        "payload_kind": sniffed.value,
                                    },
                                )
                                if not emitted:
                                    bundle_status = "partial"
                                    break
                                bundle_entries += 1
                        continue

                    # MonoBehaviour / ScriptableObject
                    script_name = ""
                    script_namespace = ""
                    script_assembly = ""
                    if object_type == "MonoBehaviour":
                        script_name, script_namespace, script_assembly = read_monoscript_metadata(data)

                    if not has_game_specific_typetree(
                        obj,
                        env,
                        script_name=script_name,
                        script_namespace=script_namespace,
                        script_assembly=script_assembly,
                    ):
                        unparsed_monobehaviour_count += 1
                        bundle_status = "partial"
                        full_class = (
                            f"{script_namespace}.{script_name}"
                            if script_namespace and script_name
                            else (script_name or "(unknown)")
                        )
                        cls_key = (
                            f"{script_assembly}::{full_class}"
                            if script_assembly
                            else full_class
                        )[:200]
                        if cls_key in unparsed_monobehaviour_classes:
                            unparsed_monobehaviour_classes[cls_key] += 1
                        elif len(unparsed_monobehaviour_classes) < _MAX_UNPARSED_CLASS_KEYS:
                            unparsed_monobehaviour_classes[cls_key] = 1
                        continue

                    try:
                        tree = read_monobehaviour_typetree_checked(
                            obj,
                            env,
                            base_data=data,
                            script_name=script_name,
                            script_namespace=script_namespace,
                            script_assembly=script_assembly,
                        )
                    except Exception as exc:
                        bundle_status = "partial"
                        if not bundle_error:
                            bundle_error = f"TypeTree path_id={path_id} {type(exc).__name__}: {exc}"[:300]
                        continue

                    if not object_name and isinstance(tree, Mapping):
                        object_name = str(tree.get("m_Name", "") or "")

                    # Structured Elements.ConstTextScriptableObject
                    if (
                        script_namespace == "Elements"
                        and script_name == "ConstTextScriptableObject"
                        and isinstance(tree, Mapping)
                    ):
                        ct_res = extract_consttext_records(
                            tree,
                            max_text_length=CORPUS_EXTRACTION_BOUNDS.max_text_length,
                        )
                        if ct_res.valid_shape:
                            if ct_res.truncated or ct_res.invalid_row_count > 0:
                                bundle_status = "partial"
                                if ct_res.truncated:
                                    truncated_objects += 1
                                    truncation_reasons_set.update(ct_res.truncation_reasons)
                            seen_ct_ids: dict[int, int] = {}
                            for rec in ct_res.records:
                                text_val = str(rec["text"])
                                if not include_non_japanese and not contains_japanese_text(text_val):
                                    continue
                                if include_non_japanese and not text_val:
                                    continue
                                tid = int(rec["text_id"])
                                tid_occ = seen_ct_ids.get(tid, 0) + 1
                                seen_ct_ids[tid] = tid_occ
                                rec_key = (
                                    f"text_id={tid}"
                                    if tid_occ == 1
                                    else f"text_id={tid}#occ{tid_occ}"
                                )
                                fpath = f"dataArray[{rec['index']}].TextString"
                                occ = _next_occurrence(sf_key, path_id, fpath)
                                emitted = _emit_row(
                                    bundle_rel_path=bundle_rel_path,
                                    serialized_file_key=sf_key,
                                    path_id=path_id,
                                    source_table="unity_consttext",
                                    category_key="consttext",
                                    record_key=rec_key,
                                    record_title=object_name or "ConstText",
                                    full_field_path=fpath,
                                    occurrence_index=occ,
                                    source_text=text_val,
                                    context={
                                        "bundle_rel_path": bundle_rel_path,
                                        "serialized_file": sf_key,
                                        "path_id": path_id,
                                        "object_name": object_name,
                                        "text_id": tid,
                                        "array_index": rec["index"],
                                    },
                                )
                                if not emitted:
                                    bundle_status = "partial"
                                    break
                                bundle_entries += 1
                            continue

                    # Structured Elements.SubtitleData
                    if (
                        script_name == "SubtitleData"
                        and isinstance(tree, Mapping)
                        and (script_namespace == "Elements" or "recordList" in tree)
                    ):
                        sub_res = extract_subtitle_records(
                            tree,
                            max_text_length=CORPUS_EXTRACTION_BOUNDS.max_text_length,
                        )
                        if sub_res.skipped_bounds:
                            truncated_objects += 1
                            truncation_reasons_set.add("max_subtitle_records")
                            bundle_status = "partial"
                            continue
                        if sub_res.status != "invalid":
                            if sub_res.truncated or sub_res.invalid_row_count > 0:
                                bundle_status = "partial"
                                if sub_res.truncated:
                                    truncated_objects += 1
                                    truncation_reasons_set.add("max_subtitle_text_length")
                            for rec in sub_res.records:
                                text_val = str(rec["text"])
                                if not include_non_japanese and not contains_japanese_text(text_val):
                                    continue
                                if include_non_japanese and not text_val:
                                    continue
                                fpath = f"recordList[{rec['index']}].text"
                                occ = _next_occurrence(sf_key, path_id, fpath)
                                emitted = _emit_row(
                                    bundle_rel_path=bundle_rel_path,
                                    serialized_file_key=sf_key,
                                    path_id=path_id,
                                    source_table="unity_subtitle",
                                    category_key="subtitle",
                                    record_key=f"{bundle_rel_path}::{object_name or path_id}[{rec['index']}]",
                                    record_title=object_name or bundle_path.name,
                                    full_field_path=fpath,
                                    occurrence_index=occ,
                                    source_text=text_val,
                                    context={
                                        "bundle_rel_path": bundle_rel_path,
                                        "serialized_file": sf_key,
                                        "path_id": path_id,
                                        "object_name": object_name,
                                        "record_index": rec["index"],
                                        "startTime": rec["startTime"],
                                        "endTime": rec["endTime"],
                                    },
                                )
                                if not emitted:
                                    bundle_status = "partial"
                                    break
                                bundle_entries += 1
                            continue

                    # Structured Elements.LipSyncOthersData
                    if (
                        script_namespace == "Elements"
                        and script_name == "LipSyncOthersData"
                        and isinstance(tree, Mapping)
                    ):
                        ls_res = extract_lipsyncothers_records(
                            tree,
                            max_text_length=CORPUS_EXTRACTION_BOUNDS.max_text_length,
                        )
                        if ls_res.valid_shape:
                            if ls_res.truncated or ls_res.invalid_row_count > 0:
                                bundle_status = "partial"
                                if ls_res.truncated:
                                    truncated_objects += 1
                                    truncation_reasons_set.update(ls_res.truncation_reasons)
                            for rec in ls_res.records:
                                lines_val = str(rec["lines"])
                                if not include_non_japanese and not contains_japanese_text(lines_val):
                                    continue
                                if include_non_japanese and not lines_val:
                                    continue
                                fpath = f"recordList[{rec['index']}].lines"
                                occ = _next_occurrence(sf_key, path_id, fpath)
                                emitted = _emit_row(
                                    bundle_rel_path=bundle_rel_path,
                                    serialized_file_key=sf_key,
                                    path_id=path_id,
                                    source_table="unity_lipsyncothers",
                                    category_key="lipsyncothers",
                                    record_key=f"{bundle_rel_path}::{object_name or path_id}[{rec['index']}]",
                                    record_title=object_name or bundle_path.name,
                                    full_field_path=fpath,
                                    occurrence_index=occ,
                                    source_text=lines_val,
                                    context={
                                        "bundle_rel_path": bundle_rel_path,
                                        "serialized_file": sf_key,
                                        "path_id": path_id,
                                        "object_name": object_name,
                                        "record_index": rec["index"],
                                        "voice_id": rec["voice_id"],
                                        "time": rec["time"],
                                        "is_enable": rec["is_enable"],
                                        "face": rec["face"],
                                    },
                                )
                                if not emitted:
                                    bundle_status = "partial"
                                    break
                                bundle_entries += 1
                            continue

                    # Structured supported UI text components (UILabel, CustomUILabel, TMP, UnityEngine.UI.*)
                    uitext_component_type = (
                        classify_ui_text_component(script_name, script_namespace)
                        if object_type == "MonoBehaviour" and isinstance(tree, Mapping)
                        else None
                    )
                    if uitext_component_type is not None:
                        ui_res = extract_ui_component_texts(
                            uitext_component_type,
                            tree,
                            max_text_length=CORPUS_EXTRACTION_BOUNDS.max_text_length,
                        )
                        hierarchy = hierarchy_resolver.resolve_component_hierarchy(
                            sf_key, data
                        )
                        if ui_res.truncated or hierarchy.cycle_detected or hierarchy.depth_truncated:
                            bundle_status = "partial"
                            if ui_res.truncated:
                                truncated_objects += 1
                                if ui_res.truncation_reasons:
                                    truncation_reasons_set.update(ui_res.truncation_reasons)
                                else:
                                    truncation_reasons_set.add("max_uitext_length")
                            if hierarchy.cycle_detected or hierarchy.depth_truncated:
                                truncation_reasons_set.add("uitext_hierarchy_bounded")
                        for fpath, text_val in ui_res.fields:
                            if not include_non_japanese and not contains_japanese_text(text_val):
                                continue
                            if include_non_japanese and not text_val:
                                continue
                            full_field_path = (
                                f"{hierarchy.path}::{fpath}"
                                if hierarchy.path
                                else fpath
                            )
                            occ = _next_occurrence(sf_key, path_id, full_field_path)
                            emitted = _emit_row(
                                bundle_rel_path=bundle_rel_path,
                                serialized_file_key=sf_key,
                                path_id=path_id,
                                source_table="unity_uitext",
                                category_key="uitext",
                                record_key=f"{bundle_rel_path}::{hierarchy.path or object_name or path_id}",
                                record_title=hierarchy.path or object_name or uitext_component_type,
                                full_field_path=full_field_path,
                                occurrence_index=occ,
                                source_text=text_val,
                                context={
                                    "bundle_rel_path": bundle_rel_path,
                                    "serialized_file": sf_key,
                                    "path_id": path_id,
                                    "object_name": object_name,
                                    "hierarchy_path": hierarchy.path,
                                    "hierarchy_truncated": hierarchy.depth_truncated,
                                    "hierarchy_cycle": hierarchy.cycle_detected,
                                    "component_type": uitext_component_type,
                                    "script_name": script_name,
                                    "script_namespace": script_namespace,
                                    "script_assembly": script_assembly,
                                    "field_path": fpath,
                                },
                            )
                            if not emitted:
                                bundle_status = "partial"
                                break
                            bundle_entries += 1
                        continue

                    # Generic readable MonoBehaviour / ScriptableObject
                    mb_res = extract_japanese_text_fields_detailed(
                        tree,
                        bounds=CORPUS_EXTRACTION_BOUNDS,
                        include_non_japanese=include_non_japanese,
                    )
                    if mb_res.truncated:
                        truncated_objects += 1
                        truncation_reasons_set.update(mb_res.truncation_reasons)
                        bundle_status = "partial"
                    for field in mb_res.fields:
                        occ = _next_occurrence(sf_key, path_id, field.field_path)
                        emitted = _emit_row(
                            bundle_rel_path=bundle_rel_path,
                            serialized_file_key=sf_key,
                            path_id=path_id,
                            source_table="unity_monobehaviour",
                            category_key="monobehaviour",
                            record_key=f"{bundle_rel_path}::{object_name or path_id}",
                            record_title=object_name or script_name or bundle_path.name,
                            full_field_path=field.field_path,
                            occurrence_index=occ,
                            source_text=field.source_text,
                            context={
                                "bundle_rel_path": bundle_rel_path,
                                "serialized_file": sf_key,
                                "path_id": path_id,
                                "object_name": object_name,
                                "script_name": script_name,
                                "script_namespace": script_namespace,
                                "script_assembly": script_assembly,
                            },
                        )
                        if not emitted:
                            bundle_status = "partial"
                            break
                        bundle_entries += 1

            except _ExportWriterError:
                raise
            except BundleInspectionLimitError as exc:
                bundle_status = "partial"
                bundle_error = str(exc)[:300]
            except Exception as exc:
                bundle_status = "failed"
                bundle_error = f"{type(exc).__name__}: {exc}"[:300]
            finally:
                bundle_object_list.clear()
                if hierarchy_resolver is not None:
                    hierarchy_resolver.clear()
                    hierarchy_resolver = None
                raw_obj = None
                obj = None
                data = None
                raw_payload = None
                tree = None
                if env is not None:
                    del env
                gc.collect()

            if bundle_status == "failed":
                failed_bundles += 1
            else:
                processed_bundles += 1
                if bundle_status == "partial":
                    partial_bundles += 1

            bundle_reports.append(
                {
                    "relative_path": bundle_rel_path,
                    "size": bundle_size,
                    "md5": bundle_md5,
                    "sha256": bundle_sha256,
                    "object_count": bundle_objects,
                    "extracted_entries": bundle_entries,
                    "status": bundle_status,
                    **({"error": bundle_error} if bundle_error else {}),
                }
            )

        if processed_bundles == 0 and failed_bundles > 0:
            writers.abort()
            return _base_failed_report(
                "All discovered Unity bundle(s) failed to load or inspect.",
                skipped=skipped_count,
                reasons=skipped_reasons,
                discovered=len(bundles),
                failed=failed_bundles,
                warnings=run_warnings,
                bundle_list=bundle_reports,
            )

        staged_data_pairs = writers.finalize_staged()
    except Exception as exc:
        writers.abort()
        return _base_failed_report(
            f"Unexpected error during Unity text export: {type(exc).__name__}: {exc}",
            skipped=skipped_count,
            reasons=skipped_reasons,
            discovered=len(bundles),
            failed=failed_bundles,
            warnings=run_warnings,
            bundle_list=bundle_reports,
        )

    # Determine honest overall outcome and exit code.
    if (
        failed_bundles > 0
        or partial_bundles > 0
        or truncated_objects > 0
        or text_decode_failures > 0
        or story_parse_failures > 0
        or story_decode_warnings > 0
        or unparsed_monobehaviour_count > 0
        or provider_degraded
        or run_limit_hit
        or discovery_limit_hit
    ):
        outcome = "partial"
        exit_code = 2
    else:
        outcome = "complete"
        exit_code = 0

    read_limits = ReadLimits(max_output_bytes=active_limits.max_staged_output_bytes)

    # Build coverage report, populate data output hashes, and sanitize BEFORE writing JSON.
    coverage_report: dict[str, Any] = {
        "schema_version": UNITY_EXPORT_SCHEMA_VERSION,
        "inspected_at_utc": inspected_at,
        "application_version": __version__,
        "outcome": outcome,
        "exit_code": exit_code,
        "input_path": str(src_path.resolve()),
        "export_dir": str(out_dir.resolve()),
        "export_format": str(export_format),
        "include_non_japanese": bool(include_non_japanese),
        "overwrite": bool(overwrite),
        "typetree_provider_mode": provider.mode,
        "typetree_provider_status": provider.status,
        "typetree_fingerprint": provider.typetree_fingerprint,
        "discovered_unity_files": len(bundles),
        "processed_bundles": processed_bundles,
        "partial_bundles": partial_bundles,
        "failed_bundles": failed_bundles,
        "skipped_non_unity_files": skipped_count,
        "skipped_non_unity_reasons": dict(sorted(skipped_reasons.items())),
        "total_rows": total_rows,
        "total_text_bytes": total_text_bytes,
        "unique_jp_strings": len(unique_digests),
        "unique_jp_strings_at_least": unique_digests_capped,
        "category_counts": category_counts,
        "payload_kind_counts": dict(sorted(payload_kind_counts.items())),
        "truncated_objects": truncated_objects,
        "truncation_reasons": sorted(truncation_reasons_set),
        "text_decode_failures": text_decode_failures,
        "story_parse_failures": story_parse_failures,
        "story_decode_warnings": story_decode_warnings,
        "unparsed_monobehaviour_count": unparsed_monobehaviour_count,
        "unparsed_monobehaviour_classes": dict(
            sorted(unparsed_monobehaviour_classes.items())
        ),
        "run_limit_warnings": list(run_warnings),
        "outputs": {},
        "bundles": bundle_reports,
    }

    staged_all: list[tuple[str, Path, Path]] = list(staged_data_pairs)
    try:
        for label, staged_path, dest_path in staged_data_pairs:
            sz, sha = _hash_staged_file(staged_path, read_limits)
            coverage_report["outputs"][label] = {
                "path": str(dest_path.resolve()),
                "bytes": sz,
                "sha256": sha,
            }

        sanitized_coverage = _sanitize_no_jp(coverage_report)
        coverage_bytes = (
            json.dumps(sanitized_coverage, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ).encode("utf-8")
        coverage_stage = _create_stage_file(coverage_target)
        with coverage_stage.open("wb") as handle:
            handle.write(coverage_bytes)
            handle.flush()
            os.fsync(handle.fileno())
        staged_all.append(("coverage_json", coverage_stage, coverage_target))

        if report_target is not None:
            report_stage = _create_stage_file(report_target)
            with report_stage.open("wb") as handle:
                handle.write(coverage_bytes)
                handle.flush()
                os.fsync(handle.fileno())
            staged_all.append(("report_json", report_stage, report_target))

        promoted_outputs, cleanup_warnings = _promote_staged_outputs(
            staged_all,
            overwrite=overwrite,
            read_limits=read_limits,
        )
        sanitized_coverage["outputs"] = _sanitize_no_jp(promoted_outputs)
        if cleanup_warnings:
            sanitized_coverage["cleanup_warnings"] = _sanitize_no_jp(cleanup_warnings)
    except _PromotionRollbackError as exc:
        for _label, staged_path, _dest_path in staged_all:
            staged_path.unlink(missing_ok=True)
        rb_detail = "; ".join(exc.rollback_errors)
        return _base_failed_report(
            f"Atomic output promotion failed (rollback incomplete: {rb_detail}): {exc.cause}",
            skipped=skipped_count,
            reasons=skipped_reasons,
            discovered=len(bundles),
            failed=failed_bundles,
            warnings=run_warnings,
            bundle_list=bundle_reports,
        )
    except Exception as exc:
        for _label, staged_path, _dest_path in staged_all:
            staged_path.unlink(missing_ok=True)
        return _base_failed_report(
            f"Atomic output promotion failed (rolled back): {exc}",
            skipped=skipped_count,
            reasons=skipped_reasons,
            discovered=len(bundles),
            failed=failed_bundles,
            warnings=run_warnings,
            bundle_list=bundle_reports,
        )

    return sanitized_coverage


def format_unity_export_summary(report: Mapping[str, Any]) -> str:
    """Format a concise human-readable summary of a Unity text export run."""
    lines = [
        f"Unity Text Export: {report.get('outcome', 'unknown')} (exit_code={report.get('exit_code', 1)})",
        f"  Input: {report.get('input_path', '')}",
        f"  Output Dir: {report.get('export_dir', '')}",
        (
            f"  Bundles: {report.get('processed_bundles', 0)} processed "
            f"(partial={report.get('partial_bundles', 0)}, failed={report.get('failed_bundles', 0)}, "
            f"skipped_non_unity={report.get('skipped_non_unity_files', 0)})"
        ),
        (
            f"  Rows: {report.get('total_rows', 0)} "
            f"(unique_jp={report.get('unique_jp_strings', 0)}"
            f"{'+' if report.get('unique_jp_strings_at_least') else ''})"
        ),
    ]
    if (
        report.get("typetree_provider_mode") not in (None, "", "none")
        or report.get("typetree_provider_status") not in (None, "", "disabled")
    ):
        lines.append(
            f"  TypeTree Provider: {report.get('typetree_provider_mode', 'none')} "
            f"({report.get('typetree_provider_status', 'disabled')})"
        )
    if report.get("message"):
        lines.append(f"  Message: {report['message']}")
    if report.get("unparsed_monobehaviour_count"):
        lines.append(
            f"  Unparsed MonoBehaviours: {report['unparsed_monobehaviour_count']}"
        )
    if report.get("truncated_objects"):
        lines.append(
            f"  Truncated Objects: {report['truncated_objects']} ({', '.join(report.get('truncation_reasons', []))})"
        )
    warnings_list = report.get("run_limit_warnings") or ()
    if warnings_list:
        lines.append("  Warnings:")
        for warn in list(warnings_list)[:5]:
            lines.append(f"    - {warn}")
    return "\n".join(lines)


__all__ = [
    "ALLOWED_UNITY_EXTENSIONS",
    "FORBIDDEN_NON_UNITY_EXTENSIONS",
    "UNITY_EXPORT_SCHEMA_VERSION",
    "UnityExportLimits",
    "export_unity_bundle_texts",
    "format_unity_export_summary",
]
