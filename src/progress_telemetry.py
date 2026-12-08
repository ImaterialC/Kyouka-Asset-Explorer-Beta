"""Pure headless progress telemetry state machine (zero Tkinter imports).

This module tracks monotonic, fixed-denominator pipeline progress across
single-batch and multi-batch jobs (Datamine, Delta Update, Retry Failed,
Local Converter) as well as single-bar discovery/update tasks.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import threading
from typing import Any, Callable, Iterable, Mapping, Sequence

from .downloader import InFlightTransfer, TransferSnapshot


def canonical_telemetry_target_id(
    kind: str,
    rel_path: str,
    pool_token: str = "",
    manifest_name: str = "",
) -> str:
    """Return a deterministic canonical identifier shared across plan and pipeline."""
    norm_kind = str(kind or "").strip().casefold()
    norm_manifest = str(manifest_name or "").strip().casefold()
    if not norm_manifest:
        if norm_kind == "sound":
            norm_manifest = "soundmanifest"
        elif norm_kind == "movie":
            norm_manifest = "movie2manifest"
    raw_norm = str(rel_path or "").replace("\\", "/").strip()
    norm_path = PurePosixPath(raw_norm).as_posix().casefold() if raw_norm else ""
    norm_token = str(pool_token or "").strip().casefold()
    return f"{norm_kind}|{norm_manifest}|{norm_path}|{norm_token}"


def item_canonical_telemetry_id(kind: str, item: Any) -> str:
    """Build the canonical telemetry ID from a manifest item or local Path."""
    if isinstance(item, Path):
        return canonical_telemetry_target_id(
            kind,
            str(item.resolve()),
            "",
            "local",
        )
    manifest_name = str(getattr(item, "manifest_name", "") or "")
    raw_path = getattr(item, "raw_path", None)
    if raw_path is None or not str(raw_path).strip():
        raw_path = getattr(item, "_path", "")
    raw_text = str(raw_path or "").strip()
    rel_path = raw_text if raw_text else str(getattr(item, "name", "") or "")
    pool_token = str(getattr(item, "hash", "") or "")
    return canonical_telemetry_target_id(kind, rel_path, pool_token, manifest_name)


def conversion_enabled_for_kind(kind: str, settings: Any) -> bool:
    """Mirror Dataminer._conversion_enabled_for_kind without importing Dataminer."""
    if kind == "asset_bundle":
        return bool(getattr(settings, "should_extract_unity", False))
    if kind == "sound":
        return bool(getattr(settings, "should_convert_audio", False))
    if kind == "movie":
        return bool(getattr(settings, "should_convert_video", False))
    return False


def compute_proc_eligible(
    targets: Iterable[tuple[str, Any]],
    *,
    settings: Any,
    needs_stage2: bool = False,
    target_id_fn: Callable[[str, Any], str] | None = None,
) -> list[str]:
    """Return canonical IDs of non-CDB targets eligible for Stage 2 or Stage 3."""
    resolve_id = target_id_fn or item_canonical_telemetry_id
    eligible: list[str] = []
    seen: set[str] = set()
    for kind, item in targets:
        norm_kind = str(kind or "").strip().casefold()
        if norm_kind == "cdb":
            continue
        is_eligible = (
            (norm_kind == "asset_bundle" and bool(needs_stage2))
            or conversion_enabled_for_kind(norm_kind, settings)
        )
        if not is_eligible:
            continue
        tid = resolve_id(norm_kind, item)
        if tid not in seen:
            seen.add(tid)
            eligible.append(tid)
    return eligible


@dataclass(frozen=True, slots=True)
class TelemetrySnapshot:
    """Immutable telemetry view consumed by GUI footer widgets or tests."""

    run_token: int
    mode: str  # "idle" | "indeterminate" | "pipeline" | "single"
    total_fraction: float
    dl_fraction: float
    proc_fraction: float
    n_dl: int
    dl_done: int
    n_proc: int
    proc_resolved: int
    dl_bytes_done: int
    dl_bytes_total: int
    active_http_count: int
    inflight_count: int
    inflight_label: str
    proc_disabled: bool
    cancelled: bool
    completed: bool
    single_value: float
    single_maximum: float
    stage_hint: str
    failed: bool = False


class PipelineTelemetryState:
    """Thread-safe, lossless fixed-denominator telemetry state for one GUI/headless run."""

    def __init__(self, *, run_token: int = 1) -> None:
        self._lock = threading.Lock()
        self._run_token = int(run_token)
        self._mode: str = "idle"
        self._dl_targets: dict[str, int] = {}
        self._dl_settled: dict[str, str] = {}
        self._proc_eligible: set[str] = set()
        self._proc_resolved: dict[str, str] = {}
        self._max_dl_fraction: float = 0.0
        self._max_total_fraction: float = 0.0
        self._cancelled: bool = False
        self._failed: bool = False
        self._completed: bool = False
        self._single_value: float = 0.0
        self._single_maximum: float = 100.0
        self._stage_hint: str = ""

    @property
    def run_token(self) -> int:
        with self._lock:
            return self._run_token

    def _token_matches_locked(self, run_token: int | None) -> bool:
        return run_token is None or int(run_token) == self._run_token

    def declare_plan(
        self,
        *,
        dl_targets: Sequence[tuple[str, int]],
        proc_ids: Sequence[str],
        run_token: int | None = None,
    ) -> None:
        with self._lock:
            if not self._token_matches_locked(run_token):
                return
            self._register_targets_locked(dl_targets, proc_ids)
            if self._dl_targets or self._proc_eligible:
                self._mode = "pipeline"

    def _register_targets_locked(
        self,
        dl_targets: Sequence[tuple[str, int]],
        proc_ids: Sequence[str],
    ) -> None:
        for tid, raw_size in dl_targets:
            size = max(0, int(raw_size or 0))
            if tid not in self._dl_targets:
                self._dl_targets[tid] = size
        for tid in proc_ids:
            self._proc_eligible.add(tid)

    def _resolve_proc_locked(self, target_id: str, outcome: str) -> None:
        if target_id in self._proc_eligible and target_id not in self._proc_resolved:
            self._proc_resolved[target_id] = str(outcome)

    def handle_event(
        self,
        event: Mapping[str, Any],
        *,
        run_token: int | None = None,
    ) -> None:
        kind = str(event.get("kind", "") or "")
        with self._lock:
            if not self._token_matches_locked(run_token):
                return
            if kind == "plan":
                self._register_targets_locked(
                    event.get("dl_targets", ()) or (),
                    event.get("proc_ids", ()) or (),
                )
                if self._dl_targets or self._proc_eligible:
                    self._mode = "pipeline"
            elif kind == "batch_start":
                self._register_targets_locked(
                    event.get("dl_targets", ()) or (),
                    event.get("proc_ids", ()) or (),
                )
                self._mode = "pipeline"
                hint = str(event.get("stage_hint", "") or "")
                if hint:
                    self._stage_hint = hint
            elif kind == "prefilter_settled":
                tid = str(event.get("target_id", "") or "")
                if tid in self._dl_targets and tid not in self._dl_settled:
                    self._dl_settled[tid] = "skipped"
                self._resolve_proc_locked(tid, "content_filtered")
            elif kind == "dl_settled":
                tid = str(event.get("target_id", "") or "")
                status = str(event.get("status", "") or "").casefold()
                raw_size = max(0, int(event.get("expected_size", 0) or 0))
                if tid and tid not in self._dl_targets and self._mode == "pipeline":
                    self._dl_targets[tid] = raw_size
                if status == "cancelled":
                    self._cancelled = True
                    return
                if tid in self._dl_targets and tid not in self._dl_settled:
                    self._dl_settled[tid] = status or "downloaded"
                if status == "failed":
                    self._resolve_proc_locked(tid, "failed_download")
            elif kind == "proc_settled":
                tid = str(event.get("target_id", "") or "")
                outcome = str(event.get("outcome", "") or "converted")
                if outcome == "cancelled":
                    self._cancelled = True
                    return
                self._resolve_proc_locked(tid, outcome)
            elif kind == "run_finished":
                if bool(event.get("cancelled", False)):
                    self._cancelled = True
                elif bool(event.get("failed", False)):
                    self._failed = True
                else:
                    self._completed = True

    def set_single_bar(
        self,
        *,
        mode: str,
        value: float = 0.0,
        maximum: float = 100.0,
        run_token: int | None = None,
    ) -> None:
        with self._lock:
            if not self._token_matches_locked(run_token):
                return
            if self._mode == "pipeline":
                return
            norm_mode = str(mode or "determinate").strip().casefold()
            if norm_mode == "indeterminate":
                self._mode = "indeterminate"
                return
            self._mode = "single"
            self._single_maximum = max(1.0, float(maximum or 100.0))
            self._single_value = max(0.0, min(self._single_maximum, float(value or 0.0)))

    def mark_cancelled(self, *, run_token: int | None = None) -> None:
        with self._lock:
            if not self._token_matches_locked(run_token):
                return
            self._cancelled = True

    def mark_failed(self, *, run_token: int | None = None) -> None:
        with self._lock:
            if not self._token_matches_locked(run_token):
                return
            self._failed = True

    def snapshot(
        self,
        transfer_snapshot: TransferSnapshot | None = None,
    ) -> TelemetrySnapshot:
        with self._lock:
            active_http = (
                int(transfer_snapshot.active_http_count)
                if transfer_snapshot is not None
                else 0
            )
            inflight = (
                transfer_snapshot.inflight
                if transfer_snapshot is not None
                else ()
            )

            if self._mode in {"idle", "indeterminate", "single"} and not (
                self._dl_targets or self._proc_eligible
            ):
                inflight_count = len(inflight)
                inflight_label = inflight[0].name if inflight else ""
                effective_mode = self._mode
                if effective_mode == "indeterminate" and (
                    self._cancelled or self._failed
                ):
                    effective_mode = "single"
                    frac = 0.0
                elif effective_mode == "single":
                    frac = max(
                        0.0,
                        min(1.0, self._single_value / max(1.0, self._single_maximum)),
                    )
                else:
                    frac = 0.0
                return TelemetrySnapshot(
                    run_token=self._run_token,
                    mode=effective_mode,
                    total_fraction=frac,
                    dl_fraction=0.0,
                    proc_fraction=0.0,
                    n_dl=0,
                    dl_done=0,
                    n_proc=0,
                    proc_resolved=0,
                    dl_bytes_done=0,
                    dl_bytes_total=0,
                    active_http_count=active_http,
                    inflight_count=inflight_count,
                    inflight_label=inflight_label,
                    proc_disabled=True,
                    cancelled=self._cancelled,
                    completed=self._completed,
                    single_value=self._single_value,
                    single_maximum=self._single_maximum,
                    stage_hint=self._stage_hint,
                    failed=self._failed,
                )

            n_dl = len(self._dl_targets)
            dl_done = len(self._dl_settled)
            n_proc = len(self._proc_eligible)
            proc_resolved = len(self._proc_resolved)

            matched_inflight: dict[str, InFlightTransfer] = {}
            if not self._cancelled and not self._failed and not self._completed:
                for transfer in inflight:
                    tid = str(getattr(transfer, "target_id", "") or "")
                    if not tid or tid not in self._dl_targets or tid in self._dl_settled:
                        continue
                    existing = matched_inflight.get(tid)
                    if existing is None or int(transfer.bytes_written) >= int(existing.bytes_written):
                        matched_inflight[tid] = transfer

            inflight_count = len(matched_inflight)
            inflight_label = (
                next(iter(matched_inflight.values())).name if matched_inflight else ""
            )

            known_total = 0
            known_count = 0
            unknown_count = 0
            settled_known_bytes = 0
            settled_unknown_count = 0
            inflight_known_bytes = 0
            inflight_unknown_units = 0.0
            dl_work_units = 0.0

            for tid, expected_size in self._dl_targets.items():
                settled = tid in self._dl_settled
                active_transfer = None if settled else matched_inflight.get(tid)
                if expected_size > 0:
                    known_total += expected_size
                    known_count += 1
                    if settled:
                        settled_known_bytes += expected_size
                        dl_work_units += 1.0
                    elif active_transfer is not None:
                        written = max(0, int(active_transfer.bytes_written))
                        cap = max(0, int(expected_size * 0.99))
                        inflight_known_bytes += min(written, cap)
                        dl_work_units += min(0.99, written / float(expected_size))
                else:
                    unknown_count += 1
                    if settled:
                        settled_unknown_count += 1
                        dl_work_units += 1.0
                    elif active_transfer is not None:
                        written = max(0, int(active_transfer.bytes_written))
                        exp = max(0, int(active_transfer.expected_bytes))
                        if written > 0:
                            if exp > 0 and written <= exp:
                                unit_frac = min(0.95, written / float(exp))
                            else:
                                denom = max(written + 64 * 1024, exp)
                                unit_frac = min(0.95, written / float(denom))
                            inflight_unknown_units += unit_frac
                            dl_work_units += unit_frac

            capped_inflight_bytes = min(
                max(0, known_total - settled_known_bytes),
                inflight_known_bytes,
            )
            dl_bytes_done = (
                min(known_total, settled_known_bytes + capped_inflight_bytes)
                if known_total > 0
                else 0
            )

            if n_dl <= 0:
                raw_dl_fraction = 0.0
            elif known_total > 0 and unknown_count == 0:
                raw_dl_fraction = dl_bytes_done / float(known_total)
            elif known_total == 0:
                rem_unknown = max(0, n_dl - settled_unknown_count)
                active_u = min(float(rem_unknown), inflight_unknown_units)
                raw_dl_fraction = (settled_unknown_count + active_u) / float(n_dl)
            else:
                known_ratio = (
                    dl_bytes_done / float(known_total) if known_total > 0 else 1.0
                )
                rem_unknown = max(0, unknown_count - settled_unknown_count)
                active_u = min(float(rem_unknown), inflight_unknown_units)
                unknown_ratio = (
                    (settled_unknown_count + active_u) / float(unknown_count)
                    if unknown_count > 0
                    else 1.0
                )
                raw_dl_fraction = (
                    (known_count / float(n_dl)) * known_ratio
                    + (unknown_count / float(n_dl)) * unknown_ratio
                )

            raw_dl_fraction = max(0.0, min(1.0, raw_dl_fraction))
            if self._cancelled or self._failed:
                dl_fraction = raw_dl_fraction
            else:
                self._max_dl_fraction = max(self._max_dl_fraction, raw_dl_fraction)
                dl_fraction = self._max_dl_fraction

            proc_disabled = n_proc <= 0
            proc_fraction = (
                max(0.0, min(1.0, proc_resolved / float(n_proc)))
                if n_proc > 0
                else 0.0
            )

            total_denom = n_dl + n_proc
            if total_denom > 0:
                raw_total = (dl_work_units + proc_resolved) / float(total_denom)
                raw_total = max(0.0, min(1.0, raw_total))
                if self._cancelled or self._failed:
                    total_fraction = raw_total
                else:
                    self._max_total_fraction = max(self._max_total_fraction, raw_total)
                    total_fraction = self._max_total_fraction
            else:
                if self._completed and not self._cancelled and not self._failed:
                    total_fraction = 1.0
                elif self._cancelled or self._failed:
                    total_fraction = 0.0
                else:
                    total_fraction = self._max_total_fraction

            return TelemetrySnapshot(
                run_token=self._run_token,
                mode="pipeline",
                total_fraction=total_fraction,
                dl_fraction=dl_fraction,
                proc_fraction=proc_fraction,
                n_dl=n_dl,
                dl_done=dl_done,
                n_proc=n_proc,
                proc_resolved=proc_resolved,
                dl_bytes_done=dl_bytes_done,
                dl_bytes_total=known_total,
                active_http_count=active_http,
                inflight_count=inflight_count,
                inflight_label=inflight_label,
                proc_disabled=proc_disabled,
                cancelled=self._cancelled,
                completed=self._completed,
                single_value=self._single_value,
                single_maximum=self._single_maximum,
                stage_hint=self._stage_hint,
                failed=self._failed,
            )
