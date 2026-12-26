"""Retry grouping, target validation/reconstruction, and retry batch planning.

Separates retry grouping keys (which default ``asset_content_profile`` to the
active settings) from the 11-field persisted failure identity owned by
``src/failed_task_store.py``. Pipeline execution, worker dispatch, and queue
persistence remain in ``Dataminer``.
"""
from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from .asset_bundle import AssetBundle
from .bundle_content_index import BundleContentProfile
from .config import RuntimeSettings
from .files import CdbFile, MovieFile, SoundFile
from .local_convert_planner import (
    conversion_enabled_for_kind,
    discover_local_conversion_files,
    local_asset_kind_for_path,
)
from .progress_telemetry import (
    canonical_telemetry_target_id,
    item_canonical_telemetry_id,
)

RetryScope = tuple[str, bool, str]
RetryTaskKey = tuple[str, str, str, str, bool, str, str, str, str]
RetryTarget = AssetBundle | CdbFile | SoundFile | MovieFile
ConvertibleRetryTarget = AssetBundle | SoundFile | MovieFile
ConversionRetryJob = tuple[str, str, str, RuntimeSettings, str, bool, str]


@dataclass
class RetryGroups:
    """Failed records partitioned by source, stage, and retry scope."""

    local_groups: dict[RetryScope, list[Path]] = field(default_factory=dict)
    cdn_download_groups: dict[RetryScope, list[dict[str, Any]]] = field(
        default_factory=dict
    )
    cdn_conversion_groups: dict[RetryScope, list[dict[str, Any]]] = field(
        default_factory=dict
    )
    download_task_keys: set[RetryTaskKey] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)


@dataclass
class CdnDownloadRetryBatch:
    """Validated CDN download retry targets for a single scope."""

    bundles: list[AssetBundle] = field(default_factory=list)
    cdb_files: list[CdbFile] = field(default_factory=list)
    sounds: list[SoundFile] = field(default_factory=list)
    movies: list[MovieFile] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def has_targets(self) -> bool:
        return bool(self.bundles or self.cdb_files or self.sounds or self.movies)


@dataclass
class CdnConversionRetryGroupPlan:
    """Classified CDN conversion retry targets for a single scope."""

    ready_targets: list[
        tuple[str, ConvertibleRetryTarget, dict[str, Any]]
    ] = field(default_factory=list)
    missing_bundles: list[AssetBundle] = field(default_factory=list)
    missing_sounds: list[SoundFile] = field(default_factory=list)
    missing_movies: list[MovieFile] = field(default_factory=list)
    missing_record_count: int = 0
    logs: list[tuple[str, str]] = field(default_factory=list)
    paired_missing_telemetry: list[dict[str, Any]] = field(default_factory=list)

    @property
    def has_missing_targets(self) -> bool:
        return bool(self.missing_bundles or self.missing_sounds or self.missing_movies)


def retry_scope(
    record: Mapping[str, Any],
    default_content_profile: str,
) -> RetryScope:
    """Return the grouping scope for a failed-task record during retry."""
    return (
        str(record.get("file_filter", "") or ""),
        bool(record.get("literal", False)),
        str(record.get("asset_content_profile", default_content_profile)),
    )


def retry_task_key(
    record: Mapping[str, Any],
    default_content_profile: str,
) -> RetryTaskKey:
    """Return the 9-field retry pairing key (distinct from persisted 11-field identity)."""
    raw_path = str(record.get("raw_path") or record.get("local_path") or "")
    return (
        str(record.get("kind", "") or "").casefold(),
        raw_path.replace("\\", "/").casefold(),
        str(record.get("hash", "") or "").casefold(),
        str(record.get("file_filter", "") or ""),
        bool(record.get("literal", False)),
        str(record.get("asset_content_profile", default_content_profile)),
        str(record.get("content_md5") or "").casefold(),
        str(record.get("manifest_name") or "").casefold(),
        str(record.get("truth_version") or ""),
    )


def build_retry_target(
    record: Mapping[str, Any],
    *,
    base_dir: Path,
    fallback_version: int,
    allow_local_path_fallback: bool = False,
) -> tuple[str, RetryTarget]:
    """Build and validate one retry target identically across planning and execution."""
    kind = str(record.get("kind", "") or "")
    raw_path = str(
        (record.get("raw_path") or record.get("local_path") or "")
        if allow_local_path_fallback
        else (record.get("raw_path", "") or "")
    )
    if not raw_path:
        raise ValueError("Record has no raw path.")
    hash_ = str(record.get("hash", "") or "")
    raw_size = record.get("size", 0)
    if kind == "cdb" and isinstance(raw_size, bool):
        raise ValueError("CDB manifest entries must declare a positive exact size.")
    try:
        size = max(0, int(raw_size or 0))
    except (TypeError, ValueError, OverflowError) as exc:
        if kind == "cdb":
            raise ValueError(
                "CDB manifest entries must declare a positive exact size."
            ) from exc
        size = 0

    if kind == "asset_bundle":
        item: RetryTarget = AssetBundle(
            raw_path,
            hash_,
            size,
            base_dir=base_dir,
            manifest_name=str(record.get("manifest_name", "") or ""),
            truth_version=record.get("truth_version"),
            content_md5=str(record.get("content_md5", "") or ""),
        )
        _ = item.path
        return kind, item
    if kind == "cdb":
        if size <= 0:
            raise ValueError("CDB manifest entries must declare a positive exact size.")
        raw_truth_version = record.get("truth_version")
        if isinstance(raw_truth_version, bool):
            raise ValueError("CDB truth_version must be an integer.")
        return kind, CdbFile(
            raw_path,
            hash_,
            size,
            base_dir=base_dir,
            content_md5=str(record.get("content_md5", "") or ""),
            manifest_name=str(record.get("manifest_name", "") or ""),
            truth_version=int(raw_truth_version or fallback_version),
        )
    if kind == "sound":
        item = SoundFile(raw_path, hash_, size, base_dir=base_dir)
        _ = item.path
        return kind, item
    if kind == "movie":
        item = MovieFile(raw_path, hash_, size, base_dir=base_dir)
        _ = item.path
        return kind, item
    raise ValueError(f"Unsupported retry kind '{kind}'.")


def plan_retry_groups(
    records: Sequence[dict[str, Any]],
    *,
    active_settings: RuntimeSettings,
) -> RetryGroups:
    """Partition persisted failure records into local, CDN download, and CDN conversion groups."""
    groups = RetryGroups()
    default_profile = active_settings.asset_content_profile
    for record in records:
        source = str(record.get("source", "cdn") or "cdn").casefold()
        stage = str(record.get("failure_stage", "download") or "download").casefold()
        scope = retry_scope(record, default_profile)

        if source == "local":
            if stage != "conversion":
                groups.warnings.append(
                    f"[RETRY] Unsupported local failure stage '{stage}' remains queued."
                )
                continue
            raw_path = str(record.get("local_path") or record.get("raw_path") or "")
            if raw_path:
                groups.local_groups.setdefault(scope, []).append(Path(raw_path))
            continue

        if source != "cdn":
            groups.warnings.append(
                f"[RETRY] Unknown failure source '{source}' remains queued."
            )
            continue

        if stage == "download":
            groups.cdn_download_groups.setdefault(scope, []).append(record)
            groups.download_task_keys.add(retry_task_key(record, default_profile))
        elif stage == "conversion":
            groups.cdn_conversion_groups.setdefault(scope, []).append(record)
        else:
            groups.warnings.append(
                f"[RETRY] Unknown CDN failure stage '{stage}' remains queued."
            )
    return groups


def _raw_is_current(item: RetryTarget) -> bool:
    """Require every available manifest integrity check before local conversion."""
    try:
        path = item.path
        actual = path.stat().st_size if path.is_file() else 0
        if actual <= 0 or (item.size > 0 and actual != item.size):
            return False
        expected = str(getattr(item, "content_md5", "") or "").strip().casefold()
        if not expected:
            return True
        digest = hashlib.md5(usedforsecurity=False)
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
        return digest.hexdigest() == expected
    except OSError:
        return False


def build_retry_telemetry_plan(
    groups: RetryGroups,
    *,
    active_settings: RuntimeSettings,
    base_dir: Path,
    fallback_version: int,
) -> tuple[list[tuple[str, int]], list[str]]:
    """Pre-compute telemetry denominators ``(dl_targets, proc_ids)`` for a retry run."""
    plan_dl_targets: list[tuple[str, int]] = []
    plan_proc_ids: list[str] = []
    default_profile = active_settings.asset_content_profile

    for (_ff, _lit, cp), paths in groups.local_groups.items():
        grp_settings = replace(
            active_settings, enable_convert=True, asset_content_profile=cp
        )
        for child in discover_local_conversion_files(paths):
            lkind = local_asset_kind_for_path(child)
            if conversion_enabled_for_kind(lkind, grp_settings):
                plan_proc_ids.append(
                    canonical_telemetry_target_id(
                        lkind, str(child.resolve()), "", "local"
                    )
                )

    for (_ff, _lit, cp), group in groups.cdn_download_groups.items():
        grp_stage2 = cp != BundleContentProfile.ALL.value
        for record in group:
            try:
                rkind, probe_item = build_retry_target(
                    record,
                    base_dir=base_dir,
                    fallback_version=fallback_version,
                    allow_local_path_fallback=False,
                )
            except (ValueError, KeyError, TypeError, OverflowError):
                continue
            rtid = item_canonical_telemetry_id(rkind, probe_item)
            rsize = max(0, int(getattr(probe_item, "size", 0) or 0))
            plan_dl_targets.append((rtid, rsize))
            if rkind != "cdb" and (
                (rkind == "asset_bundle" and grp_stage2)
                or conversion_enabled_for_kind(rkind, active_settings)
            ):
                plan_proc_ids.append(rtid)

    for (_ff, _lit, cp), group in groups.cdn_conversion_groups.items():
        conv_cfg = replace(
            active_settings, enable_convert=True, asset_content_profile=cp
        )
        for record in group:
            rkind = str(record.get("kind", "") or "")
            if rkind not in {"asset_bundle", "sound", "movie"}:
                continue
            if not conversion_enabled_for_kind(rkind, conv_cfg):
                continue
            paired = retry_task_key(record, default_profile) in groups.download_task_keys
            if paired and active_settings.enable_convert:
                continue
            try:
                _, probe_item = build_retry_target(
                    record,
                    base_dir=base_dir,
                    fallback_version=fallback_version,
                    allow_local_path_fallback=True,
                )
            except (ValueError, KeyError, TypeError, OverflowError):
                continue
            rtid = item_canonical_telemetry_id(rkind, probe_item)
            rsize = max(0, int(getattr(probe_item, "size", 0) or 0))
            if paired:
                plan_proc_ids.append(rtid)
                continue
            if not _raw_is_current(probe_item):
                plan_dl_targets.append((rtid, rsize))
            plan_proc_ids.append(rtid)

    return plan_dl_targets, plan_proc_ids


def build_cdn_download_retry_batch(
    group: Sequence[dict[str, Any]],
    *,
    base_dir: Path,
    fallback_version: int,
) -> CdnDownloadRetryBatch:
    """Validate and reconstruct typed targets for one CDN download retry scope."""
    batch = CdnDownloadRetryBatch()
    for record in group:
        kind = str(record.get("kind", "") or "")
        raw_path = str(record.get("raw_path", "") or "")
        if not raw_path:
            batch.warnings.append("[RETRY] A CDN download record has no raw path.")
            continue
        if kind not in {"asset_bundle", "cdb", "sound", "movie"}:
            batch.warnings.append(
                f"[RETRY] Unsupported CDN download kind '{kind}' remains queued."
            )
            continue
        try:
            built_kind, built_item = build_retry_target(
                record,
                base_dir=base_dir,
                fallback_version=fallback_version,
                allow_local_path_fallback=False,
            )
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            label = "CDB" if kind == "cdb" else kind
            batch.warnings.append(
                f"[RETRY] Skipping unretryable {label} record "
                f"{record.get('name') or raw_path}: {exc}"
            )
            continue
        if built_kind == "asset_bundle" and isinstance(built_item, AssetBundle):
            batch.bundles.append(built_item)
        elif built_kind == "cdb" and isinstance(built_item, CdbFile):
            batch.cdb_files.append(built_item)
        elif built_kind == "sound" and isinstance(built_item, SoundFile):
            batch.sounds.append(built_item)
        elif built_kind == "movie" and isinstance(built_item, MovieFile):
            batch.movies.append(built_item)
    return batch


def plan_cdn_conversion_retry_group(
    group: Sequence[dict[str, Any]],
    *,
    active_settings: RuntimeSettings,
    conversion_settings: RuntimeSettings,
    base_dir: Path,
    fallback_version: int,
    download_task_keys: set[RetryTaskKey],
) -> CdnConversionRetryGroupPlan:
    """Classify CDN conversion retry records into ready-local vs. missing-CDN fallback."""
    plan = CdnConversionRetryGroupPlan()
    default_profile = active_settings.asset_content_profile

    for record in group:
        kind = str(record.get("kind", "") or "")
        task_key = retry_task_key(record, default_profile)
        paired_download_retry = task_key in download_task_keys

        if kind not in {"asset_bundle", "sound", "movie"}:
            plan.logs.append(
                (
                    "warn",
                    f"[RETRY] Unsupported CDN conversion kind '{kind}' remains queued.",
                )
            )
            continue

        if not conversion_enabled_for_kind(kind, conversion_settings):
            plan.logs.append(
                (
                    "info",
                    (
                        f"[RETRY] {record.get('name') or record.get('raw_path')}: "
                        "conversion remains pending because its per-type conversion option is disabled."
                    ),
                )
            )
            continue

        # When the master conversion switch and this target's type are both
        # enabled, the paired download retry already runs conversion stage 2.
        if paired_download_retry and active_settings.enable_convert:
            continue

        raw_path = str(record.get("raw_path") or record.get("local_path") or "")
        if not raw_path:
            plan.logs.append(
                (
                    "warn",
                    "[RETRY] A CDN conversion record has no raw path; it remains queued.",
                )
            )
            continue

        try:
            built_kind, built = build_retry_target(
                record,
                base_dir=base_dir,
                fallback_version=fallback_version,
                allow_local_path_fallback=True,
            )
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            plan.logs.append(
                (
                    "warn",
                    (
                        f"[RETRY] Skipping unretryable CDN conversion record "
                        f"{record.get('name') or raw_path}: {exc}"
                    ),
                )
            )
            continue
        if not isinstance(built, (AssetBundle, SoundFile, MovieFile)):
            continue
        item: ConvertibleRetryTarget = built
        if _raw_is_current(item):
            plan.ready_targets.append((kind, item, record))
        elif paired_download_retry:
            # The matching download stage has already attempted recovery.
            # Do not start a second download or consume an unverified old file.
            plan.logs.append(
                (
                    "warn",
                    (
                        f"[RETRY] {item.name}: raw file is still missing or does not match "
                        "the manifest size/MD5 after the download retry; conversion remains queued."
                    ),
                )
            )
            plan.paired_missing_telemetry.append(
                {
                    "kind": "proc_settled",
                    "target_id": item_canonical_telemetry_id(kind, item),
                    "outcome": "failed_download",
                    "name": item.name,
                }
            )
        else:
            plan.missing_record_count += 1
            if built_kind == "asset_bundle" and isinstance(item, AssetBundle):
                plan.missing_bundles.append(item)
            elif built_kind == "sound" and isinstance(item, SoundFile):
                plan.missing_sounds.append(item)
            elif built_kind == "movie" and isinstance(item, MovieFile):
                plan.missing_movies.append(item)

    return plan


def build_cdn_conversion_retry_jobs(
    ready_targets: Sequence[tuple[str, ConvertibleRetryTarget, dict[str, Any]]],
    *,
    base_dir: Path,
    conversion_settings: RuntimeSettings,
    file_filter: str,
    literal: bool,
    content_profile: str,
) -> list[ConversionRetryJob]:
    """Build worker job tuples for ready CDN conversion-only retry targets."""
    return [
        (
            kind,
            str(item.path),
            str(base_dir),
            conversion_settings,
            file_filter,
            literal,
            content_profile,
        )
        for kind, item, _record in ready_targets
    ]
