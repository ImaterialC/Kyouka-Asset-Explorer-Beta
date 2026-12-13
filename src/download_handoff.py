"""Exact CDN queue and Download workspace transitions, independent of widgets."""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from .cdn_explorer_tree import format_bytes
from .files.file_container import parse_exclude_terms
from .metadata_asset_links import MetadataAssetMatch
from .path_safety import resolve_output_path
from .preset_capabilities import PresetCapabilityKind

if TYPE_CHECKING:
    from .dataminer import DatamineSummary

QueueOrigin = Literal["explorer", "metadata"]
KINDS = {
    "asset_bundle": ("AssetBundle (.unity3d)", PresetCapabilityKind.ASSET_BUNDLE),
    "sound": ("Audio (.acb/.awb)", PresetCapabilityKind.SOUND),
    "movie": ("Video (.usm)", PresetCapabilityKind.MOVIE),
}


def is_cdb_or_sig_path(raw_path: str, asset_name: str = "", path: str = "") -> bool:
    return any(str(value or "").strip().casefold().endswith((".cdb", ".sig"))
               for value in (raw_path, asset_name, path))


def is_cdb_or_sig_match(match: MetadataAssetMatch) -> bool:
    return (str(match.kind).strip().casefold() == "cdb"
            or is_cdb_or_sig_path(getattr(match, "raw_path", ""), match.asset_name, match.path))


def validate_queue_match(match: MetadataAssetMatch) -> None:
    if is_cdb_or_sig_match(match):
        raise ValueError("Use the Master Data (CDB) panel for CDB and signature files.")
    if match.kind not in KINDS:
        raise ValueError(f"Unsupported CDN target kind: {match.kind!r}")


def _path_key(value: str) -> str:
    return value.replace("\\", "/").casefold()


def queue_item_identity(match: MetadataAssetMatch) -> tuple[str, ...]:
    """Keep distinct pool tokens, digests and raw paths even for one display name."""
    return (
        match.manifest_name.casefold(), _path_key(match.path),
        _path_key(getattr(match, "raw_path", "") or ""),
        (getattr(match, "content_md5", "") or "").casefold(),
        (match.hash or "").casefold(), match.asset_name.casefold(), match.kind.casefold(),
    )


def queue_target_key(match: MetadataAssetMatch) -> tuple[str, str, str]:
    """Match the pipeline's satisfied/excluded key, distinct from queue identity."""
    path = getattr(match, "raw_path", "") or match.path or match.asset_name
    return match.kind.casefold(), match.manifest_name.casefold(), _path_key(path)


@dataclass(frozen=True)
class QueuedDownloadItem:
    match: MetadataAssetMatch
    origins: frozenset[QueueOrigin]
    source_truth_version: int | None = None


def merge_queued_items(
    existing: Sequence[QueuedDownloadItem], incoming: Sequence[MetadataAssetMatch],
    *, origin: QueueOrigin, source_truth_version: int | None,
) -> tuple[list[QueuedDownloadItem], int]:
    items = {queue_item_identity(item.match): item for item in existing}
    before = len(items)
    for match in incoming:
        validate_queue_match(match)
        key = queue_item_identity(match)
        old = items.get(key)
        if old is None:
            items[key] = QueuedDownloadItem(match, frozenset({origin}), source_truth_version)
        else:
            items[key] = replace(
                old, origins=old.origins.union({origin}),
                source_truth_version=(source_truth_version if source_truth_version is not None
                                      else old.source_truth_version),
            )
    return list(items.values()), len(items) - before


@dataclass(frozen=True)
class DownloadQueueSummary:
    count: int
    total_bytes: int
    explorer_count: int
    metadata_count: int
    manifest_count: int
    by_kind: dict[str, int]
    sample_names: tuple[str, ...]
    source_origin: str
    source_badge: str
    capability_kind: PresetCapabilityKind
    source_truth_versions: tuple[int, ...]
    truth_version_mismatch: bool
    truth_version_notice: str


def summarize_download_queue(
    items: Sequence[QueuedDownloadItem], *, active_truth_version: int | None = None,
) -> DownloadQueueSummary:
    counts: Counter[str] = Counter()
    origins: Counter[str] = Counter()
    manifests = set()
    versions = set()
    total = 0
    for item in items:
        match = item.match
        validate_queue_match(match)
        total += max(0, int(match.size))
        manifests.add(match.manifest_name.casefold())
        counts[match.kind] += 1
        origins.update(item.origins)
        if item.source_truth_version is not None:
            versions.add(item.source_truth_version)
    source = "mixed" if len(origins) > 1 else next(iter(origins), "empty")
    badges = {"mixed": "From Explorer & Metadata", "explorer": "From Explorer",
              "metadata": "From Metadata", "empty": ""}
    kind = KINDS[next(iter(counts))][1] if len(counts) == 1 else PresetCapabilityKind.CUSTOM
    mismatch = len(versions) > 1 or bool(
        versions and active_truth_version is not None and active_truth_version not in versions
    )
    ordered = tuple(sorted(versions))
    notice = ""
    if mismatch:
        listed = ", ".join(map(str, ordered[:3])) + (" …" if len(ordered) > 3 else "")
        notice = (f"Queued for TruthVersion {listed}. Active TruthVersion "
                  f"{active_truth_version or 'unknown'}. Clear the queue or reselect targets "
                  "in Explorer or Metadata before downloading.")
    return DownloadQueueSummary(
        len(items), total, origins["explorer"], origins["metadata"], len(manifests),
        {key: counts[key] for key in KINDS},
        tuple(item.match.asset_name.replace("\\", "/").split("/")[-1] for item in items[:3]),
        source, badges[source], kind, ordered, mismatch, notice,
    )


def build_queue_preview_rows(
    items: Sequence[QueuedDownloadItem], output_dir: Path | str,
) -> list[tuple[str, str, str, str]]:
    rows = []
    for item in items:
        match = item.match
        validate_queue_match(match)
        try:
            path = str(resolve_output_path(output_dir, match.path))
        except ValueError as exc:
            path = f"[path unavailable: {exc}]"
        rows.append((KINDS[match.kind][0], match.asset_name, path, format_bytes(match.size)))
    return rows


@dataclass(frozen=True)
class QueueReconciliationResult:
    remaining_items: list[QueuedDownloadItem]
    resolved_count: int
    retained_count: int
    had_unresolved: bool


def reconcile_queue_after_run(
    current_queue: Sequence[QueuedDownloadItem], run_batch: Sequence[QueuedDownloadItem],
    summary: DatamineSummary,
) -> QueueReconciliationResult:
    exact = set(getattr(summary, "satisfied_queue_identities", ()) or ())
    blocked = set(getattr(summary, "excluded_queue_identities", ()) or ())
    excluded = set(getattr(summary, "excluded_target_keys", ()) or ())
    clean = not excluded and not blocked and not any(getattr(summary, field, 0) for field in (
        "cancelled", "failed_downloads", "failed_converts", "content_scan_failures",
        "asset_inventory_failures", "content_filtered_bundles", "unknown_content_skipped",
        "excluded_targets",
    ))
    if exact or blocked:
        done = exact.intersection(queue_item_identity(item.match) for item in run_batch) - blocked
    elif clean:
        done = {queue_item_identity(item.match) for item in run_batch}
    else:
        # Legacy Delta keys prove completion only when unique within this run.
        satisfied = set(getattr(summary, "satisfied_target_keys", ()) or ()) - excluded
        counts = Counter(queue_target_key(item.match) for item in run_batch)
        done = {
            queue_item_identity(item.match) for item in run_batch
            if (key := queue_target_key(item.match)) in satisfied and counts[key] == 1
        }
    remaining = [item for item in current_queue if queue_item_identity(item.match) not in done]
    retained = len(run_batch) - len(done)
    return QueueReconciliationResult(remaining, len(done), retained, retained > 0)


@dataclass(frozen=True)
class DownloadTabState:
    mode: Literal["queue", "filter"] = "filter"
    advanced_expanded: bool = False
    highlighted_preset_index: int | None = None
    highlighted_preset_kind: str = "none"
    highlighted_preset_label: str = ""
    highlighted_preset_desc: str = ""
    applied_origin: str = "default"
    applied_label: str = "Story Dialogue Scripts (storydata -> .json)"
    applied_detail: str = "Story filters are active. Apply a preset or expand Advanced Filters."
    applied_preset_index: int | None = None
    applied_manual_modified: bool = False
    applied_kind: PresetCapabilityKind | None = None


@dataclass(frozen=True)
class DownloadTabEvent:
    kind: str
    preset_index: int | None = None
    preset_kind: str = "none"
    label: str = ""
    detail: str = ""
    capability: PresetCapabilityKind | None = None


def reduce_download_tab_state(
    state: DownloadTabState, event: DownloadTabEvent, *, queue_count: int,
) -> DownloadTabState:
    kind = event.kind
    if kind == "drawer_toggled":
        return (state if state.mode == "queue" else
                replace(state, advanced_expanded=not state.advanced_expanded))
    if kind == "validation_error_on_action":
        return replace(state, advanced_expanded=True)
    if kind == "queue_cleared" or (kind == "queue_run_finished" and not queue_count):
        return replace(state, mode="filter")
    if kind in ("preset_highlighted", "preset_applied"):
        special = event.preset_kind in ("delta", "cdb")
        selected = replace(
            state, highlighted_preset_index=event.preset_index,
            highlighted_preset_kind=event.preset_kind, highlighted_preset_label=event.label,
            highlighted_preset_desc=event.detail, mode="filter" if special else state.mode,
        )
        if special or kind == "preset_highlighted":
            return selected
        return replace(
            selected, mode="filter", applied_origin=event.preset_kind,
            applied_label=event.label, applied_detail=event.detail,
            applied_preset_index=event.preset_index, applied_kind=event.capability,
            applied_manual_modified=False,
        )
    cleared = replace(state, highlighted_preset_index=None, highlighted_preset_kind="none",
                      highlighted_preset_label="", highlighted_preset_desc="")
    if kind == "selection_cleared":
        return cleared
    if kind in ("queue_added", "queue_resumed", "queue_run_finished"):
        return replace(cleared, mode="queue", advanced_expanded=False) if queue_count else state
    origins = {"manual_filter_edit": "manual", "exact_target_applied": "exact_target",
               "manifest_sent": "manifest", "preset_all_cdn_cleared": "all_cdn"}
    origin = origins[kind]
    manual = origin == "manual"
    return replace(
        cleared, mode="filter", advanced_expanded=state.advanced_expanded if manual else True,
        applied_origin=origin, applied_label=event.label or "Manual Filters",
        applied_detail=event.detail, applied_manual_modified=manual,
        applied_preset_index=None, applied_kind=None,
    )


@dataclass(frozen=True)
class AdvancedFilterBadgeState:
    tone: str
    is_active: bool
    badge_text: str


def compute_advanced_filter_badge(
    mf: str, bf: str, ff: str, literal: bool, cdn_path: str, except_filter: str,
    *, filters_valid: bool, applied_origin: str, applied_manual_modified: bool,
) -> AdvancedFilterBadgeState:
    if not filters_valid:
        return AdvancedFilterBadgeState("danger", True, "Invalid filter — click to inspect")
    count = sum(bool(value) for value in (mf, bf, ff))
    excluded = len(parse_exclude_terms(except_filter))
    names = {"saved": "Saved recipe", "builtin": "Preset", "exact_target": "Exact target",
             "manifest": "Manifest"}
    label = None if applied_manual_modified else names.get(applied_origin)
    if not label and not count and not excluded and not literal and cdn_path == "*":
        return AdvancedFilterBadgeState("muted", False, "All CDN (*)")
    parts = [label or "Custom", cdn_path, f"{count} filter{'s' if count != 1 else ''}"]
    if excluded:
        parts.append(f"{excluded} excl.")
    if literal:
        parts.append("Literal")
    return AdvancedFilterBadgeState("info" if label else "accent", True, " · ".join(parts))
