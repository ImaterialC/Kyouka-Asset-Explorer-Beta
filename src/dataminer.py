from __future__ import annotations

import gc
import inspect
import json
import multiprocessing
import os
import threading
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, ThreadPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping, Sequence

from . import version_finder
from .raw_cleanup import RawCleanup, capture_outputs
from .abc.abstract_manifest_file import AbstractManifestFile
from .asset_bundle import AssetBundle
from .asset_inventory import (
    AssetInventory,
    INVENTORY_FILENAME,
    _local_file_integrity,
)
from .bundle_content_index import BundleContentIndex, BundleContentProfile, BundleContentSummary
from .typetree_provider import load_typetree_provider
from .config import (
    Config,
    DownloadMode,
    HAS_UNITYPY,
    MASTER_DB_SOURCE_OFFICIAL_CDB,
    MAX_CONVERSION_WORKERS,
    MAX_DOWNLOAD_WORKERS,
    available_cpu_count,
    RuntimeSettings,
    get_master_db_path,
    runtime_state_path,
)
from .cysp2skel import Cysp2Skel
from .db_updater import DatabaseUpdater, MASTER_DB_PATH, bundled_database_candidates
from .downloader import DownloadCancelledError, RobustDownloader, TransferTelemetryMailbox
from .download_handoff import is_cdb_or_sig_path, queue_item_identity, validate_queue_match
from .files import CdbFile, MovieFile, SoundFile
from .files.file_container import (
    compile_filter,
    filter_files_by_cdn_path,
    exclude_files_by_terms,
    parse_exclude_terms,
)
from .manifests import AssetManifest, Manifest, MovieManifest, SoundManifest
from .mdb import MDB
from .metadata_catalog import MetadataCatalog
from .metadata_asset_links import (
    MetadataAssetMatch,
    MetadataAssetQuery,
    build_exact_regex,
    iter_manifest_asset_matches,
)
from .metadata_asset_links import build_metadata_search_plan
from .metadata_unity_links import (
    build_metadata_unity_link_rows,
    collect_metadata_japanese_texts,
)
from .process_control import ExternalProcessCancelledError
from .progress_telemetry import (
    canonical_telemetry_target_id,
    compute_proc_eligible,
    item_canonical_telemetry_id,
)


def _metadata_manifest_kind(manifest: object) -> str:
    """Return the supported manifest kind, including compatible test doubles."""
    class_name = type(manifest).__name__
    if isinstance(manifest, SoundManifest) or class_name == "SoundManifest":
        return "sound"
    if isinstance(manifest, MovieManifest) or class_name == "MovieManifest":
        return "movie"
    if isinstance(manifest, Manifest) or class_name == "Manifest":
        return "asset_bundle"
    return ""


@dataclass
class DataminePreview:
    matched_manifests: list[str] = field(default_factory=list)
    bundles: list[AssetBundle] = field(default_factory=list)
    sounds: list[SoundFile] = field(default_factory=list)
    movies: list[MovieFile] = field(default_factory=list)
    excluded_targets: int = 0
    except_terms: tuple[str, ...] = ()
    content_profile: str = BundleContentProfile.ALL.value
    request_key: tuple[Any, ...] = ()
    content_filtered_bundles: int = 0
    unknown_content_bundles: int = 0
    unknown_content_skipped: int = 0
    indexed_local_bundles: int = 0
    content_scan_failures: int = 0
    asset_inventory_indexed_bundles: int = 0
    asset_inventory_indexed_objects: int = 0
    asset_inventory_failures: int = 0
    # Appended to preserve positional compatibility of the pre-existing fields.
    cdb_files: list[CdbFile] = field(default_factory=list)

    @property
    def total_files(self) -> int:
        return len(self.bundles) + len(self.cdb_files) + len(self.sounds) + len(self.movies)

    @property
    def total_bytes(self) -> int:
        return (
            sum(b.size for b in self.bundles)
            + sum(item.size for item in self.cdb_files)
            + sum(s.size for s in self.sounds)
            + sum(m.size for m in self.movies)
        )


@dataclass
class DatamineSummary:
    total_targets: int = 0
    downloaded: int = 0
    skipped: int = 0
    failed_downloads: int = 0
    converted: int = 0
    skipped_convert: int = 0
    failed_converts: int = 0
    cancelled: bool = False
    errors: list[str] = field(default_factory=list)
    excluded_targets: int = 0
    content_filtered_bundles: int = 0
    content_indexed_bundles: int = 0
    content_scan_failures: int = 0
    unknown_content_skipped: int = 0
    asset_inventory_indexed_bundles: int = 0
    asset_inventory_indexed_objects: int = 0
    asset_inventory_failures: int = 0
    cdb_post_summary: dict[str, Any] | None = None
    satisfied_target_keys: list[tuple[str, str, str]] = field(default_factory=list)
    excluded_target_keys: list[tuple[str, str, str]] = field(default_factory=list)
    satisfied_queue_identities: list[tuple[str, ...]] = field(default_factory=list)
    excluded_queue_identities: list[tuple[str, ...]] = field(default_factory=list)
    downloaded_bytes: int = 0
    unmeasured_downloads: int = 0


@dataclass
class _ResolvedTarget:
    """One manifest object may satisfy multiple independently validated selections."""
    delta_key: tuple[str, str, str]
    queue_identities: list[tuple[str, ...]]


def _manifest_raw_path(item: Any) -> str:
    raw = getattr(item, "raw_path", None)
    if raw is None or not str(raw).strip():
        raw = getattr(item, "_path", "")
    return str(raw or "").replace("\\", "/")


def _target_identity_key(kind: str, item: Any, manifest_name: str = "") -> tuple[str, str, str]:
    manifest_name = manifest_name or str(getattr(item, "manifest_name", "") or "")
    if not manifest_name:
        if kind == "sound":
            manifest_name = "soundmanifest"
        elif kind == "movie":
            manifest_name = "movie2manifest"
    raw_path = _manifest_raw_path(item)
    cdn_path = Path(raw_path).as_posix() if raw_path else str(getattr(item, "name", "") or "")
    return (
        str(kind or "").casefold(),
        manifest_name.casefold(),
        cdn_path.replace("\\", "/").casefold(),
    )


@dataclass
class DatamineCallbacks:
    """Optional hooks for GUI / progress UIs without coupling core logic to Tkinter."""

    on_log: Callable[[str, str], None] | None = None  # (level, message)
    on_stage: Callable[[str], None] | None = None
    on_progress: Callable[[str, int, int, str, DatamineSummary], None] | None = None
    transfer_mailbox: TransferTelemetryMailbox | None = None
    on_telemetry: Callable[[dict[str, Any]], None] | None = None


def _preview_request_key(
    manifest_filter: str,
    assetbundle_filter: str,
    file_filter: str,
    except_terms: tuple[str, ...],
    literal: bool,
    settings: RuntimeSettings,
    resolved_version: int,
    cdn_path_filter: str = "*",
) -> tuple[Any, ...]:
    return (
        manifest_filter,
        assetbundle_filter,
        file_filter,
        except_terms,
        literal,
        str(cdn_path_filter or "*").strip().casefold(),
        settings.asset_content_profile,
        settings.skip_unindexed_content_bundles,
        str(getattr(settings, "typetree_path", "") or "").strip(),
        str(settings.resolve_output_dir()),
        settings.version,
        resolved_version,
    )


def _bundle_identity(bundle: AssetBundle) -> str:
    """Stable identity for distinguishing this run's new downloads from existing files."""
    return f"{bundle.hash.casefold()}|{bundle.raw_path.casefold()}"


def _inventory_needs_reindex(inventory_contains: bool, text_scan_current: bool) -> bool:
    """Re-index absent bundles and existing bundles scanned by an older extractor."""
    return not inventory_contains or not text_scan_current



_FAILED_TASKS_LOCK = threading.RLock()
_IN_PROCESS_UNITYPY_LOCK = threading.RLock()

_PROCESS_POOL_CANCEL_EVENT: Any | None = None
_THREAD_POOL_CANCEL_LOCAL = threading.local()


def _initialize_process_pool_cancel_event(cancel_event: Any | None) -> None:
    """Expose a shared cancellation event to spawned conversion workers."""
    global _PROCESS_POOL_CANCEL_EVENT
    _PROCESS_POOL_CANCEL_EVENT = cancel_event


def _get_process_pool_cancel_event() -> Any | None:
    """Return the shared cancellation event installed for the current worker."""
    local_event = getattr(_THREAD_POOL_CANCEL_LOCAL, "event", None)
    if local_event is not None:
        return local_event
    return _PROCESS_POOL_CANCEL_EVENT




@contextmanager
def _failed_tasks_process_lock(path: Path) -> Iterator[None]:
    """Serialize failed-task queue mutations across independent app processes."""
    lock_path = path.with_name(f".{path.name}.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as lock_file:
        if os.name == "nt":
            # msvcrt.locking locks a byte range at the current file position.
            import msvcrt

            # Lock byte zero directly. Windows byte-range locks may extend
            # beyond EOF, so no sentinel write is required. Avoiding a shared
            # first-write removes a race when several processes create/open the
            # sidecar for the first time at the same time.
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            # flock releases automatically when the process/file descriptor exits.
            import fcntl

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _failed_record_identity(
    record: dict[str, Any],
) -> tuple[str, str, str, str, str, str, str, str, str, bool, str]:
    """Stable identity includes source, stage, scope, and AssetBundle provenance."""
    target = str(record.get("local_path") or record.get("raw_path") or "")
    return (
        str(record.get("source", "cdn") or "cdn").casefold(),
        str(record.get("kind", "") or "").casefold(),
        target.replace("\\", "/").casefold(),
        str(record.get("hash", "") or "").casefold(),
        str(record.get("content_md5", "") or "").casefold(),
        str(record.get("manifest_name", "") or "").casefold(),
        str(record.get("truth_version", "") or ""),
        str(record.get("failure_stage", "download") or "download").casefold(),
        str(record.get("file_filter", "") or ""),
        bool(record.get("literal", False)),
        str(record.get("asset_content_profile", BundleContentProfile.ALL.value)),
    )


def _conversion_enabled_for_kind(kind: str, settings: RuntimeSettings) -> bool:
    if kind == "asset_bundle":
        return settings.should_extract_unity
    if kind == "sound":
        return settings.should_convert_audio
    if kind == "movie":
        return settings.should_convert_video
    return False


def _failed_record_for_target(
    kind: str,
    item: AssetBundle | CdbFile | SoundFile | MovieFile,
    *,
    failure_stage: str,
    error: str,
    file_filter: str,
    literal: bool,
    content_profile: str,
    source: str = "cdn",
) -> dict[str, Any]:
    raw_path = str(getattr(item, "raw_path", "") or item._path.as_posix())
    return {
        "source": source,
        "failure_stage": failure_stage,
        "kind": kind,
        "raw_path": raw_path,
        "hash": item.hash,
        "content_md5": str(getattr(item, "content_md5", "") or ""),
        "manifest_name": str(getattr(item, "manifest_name", "") or ""),
        "truth_version": getattr(item, "truth_version", None),
        "size": item.size,
        "name": item.name,
        "file_filter": file_filter,
        "literal": literal,
        "asset_content_profile": content_profile,
        "error": error,
    }



def _inspect_bundle_content_worker(
    payload: tuple[str, str, str, str, int, str, int | None]
    | tuple[str, str, str, str, int, str, int | None, str],
    *,
    cancel_event: Any | None = None,
) -> tuple[BundleContentSummary, list[dict[str, object]]]:
    """Inspect one bundle and return plain metadata safe for the parent process."""
    active_cancel = (
        cancel_event
        if cancel_event is not None
        else _get_process_pool_cancel_event()
    )
    if len(payload) == 7:
        (
            local_path,
            base_dir,
            raw_path,
            content_hash,
            expected_size,
            manifest_name,
            truth_version,
        ) = payload
        typetree_path = ""
    elif len(payload) == 8:
        (
            local_path,
            base_dir,
            raw_path,
            content_hash,
            expected_size,
            manifest_name,
            truth_version,
            typetree_path,
        ) = payload
    else:
        raise ValueError(
            f"Unsupported bundle inspection worker payload length: {len(payload)}"
        )
    bundle = AssetBundle(
        raw_path,
        content_hash,
        expected_size,
        base_dir=Path(base_dir),
        local_path=Path(local_path),
        manifest_name=manifest_name,
        truth_version=truth_version,
    )
    try:
        summary, records = bundle.inspect_bundle_details(
            typetree_path=typetree_path,
            cancel_event=active_cancel,
        )
        return summary, [
            {
                "path_id": record.path_id,
                "object_type": record.object_type,
                "object_name": record.object_name,
                "container": record.container,
                "name_error": record.name_error,
                "script_name": record.script_name,
                "script_namespace": record.script_namespace,
                "script_assembly": record.script_assembly,
                "content_parser": record.content_parser,
                "content_parse_status": record.content_parse_status,
                "content_parse_error": record.content_parse_error,
                "text_truncated": record.text_truncated,
                "text_truncation_reason": record.text_truncation_reason,
                "payload_kind": record.payload_kind,
                "japanese_texts": [
                    {
                        "field_path": item.field_path,
                        "source_text": item.source_text,
                    }
                    for item in record.japanese_texts
                ],
            }
            for record in records
        ]
    finally:
        bundle.release()
        gc.collect()


def _convert_target_worker(
    payload: tuple[Any, ...],
    *,
    cancel_event: Any | None = None,
) -> dict[str, Any]:
    if len(payload) == 8 and payload[-1] is True:
        with capture_outputs() as written:
            result = _convert_file(payload[:-1], cancel_event=cancel_event)
            result["written_outputs"] = written
            return result
    return _convert_file(payload, cancel_event=cancel_event)


def _convert_file(
    payload: tuple[str, str, str, RuntimeSettings, str, bool, str],
    *,
    cancel_event: Any | None,
) -> dict[str, Any]:
    """Convert one file in an isolated worker; only plain data crosses process boundaries."""
    kind, raw_path, base_dir, settings, file_filter, literal, content_profile = payload
    active_cancel_event = (
        cancel_event
        if cancel_event is not None
        else _get_process_pool_cancel_event()
    )
    path = Path(raw_path)
    logs: list[tuple[str, str]] = []

    def on_log(level: str, message: str) -> None:
        logs.append((str(level), str(message)))

    converted = 0
    skipped = 0
    errors: list[str] = []
    try:
        if kind == "asset_bundle":
            if not settings.should_extract_unity:
                skipped += 1
            else:
                bundle = AssetBundle.from_local(path, base_dir=Path(base_dir))
                try:
                    extracted, ignored, failures = bundle.extract_matching(
                        file_filter,
                        literal=literal,
                        settings=settings,
                        content_profile=content_profile,
                        on_log=on_log,
                        cancel_event=active_cancel_event,
                    )
                    converted += extracted
                    skipped += ignored
                    errors.extend(failures)
                finally:
                    # UnityPy resources must be released even when extraction fails.
                    bundle.release()
        elif kind == "sound":
            status = SoundFile.from_local(path, base_dir=Path(base_dir)).convert(
                settings=settings,
                on_log=on_log,
                cancel_event=active_cancel_event,
            )
            if status == "converted":
                converted += 1
            else:
                skipped += 1
        elif kind == "movie":
            status = MovieFile.from_local(path, base_dir=Path(base_dir)).convert(
                settings=settings,
                on_log=on_log,
                cancel_event=active_cancel_event,
            )
            if status == "converted":
                converted += 1
            else:
                skipped += 1
        else:
            raise ValueError(f"Unsupported conversion target kind: {kind}")
    except Exception as exc:
        errors.append(f"Conversion failed for {path.name}: {type(exc).__name__}: {exc}")
    finally:
        gc.collect()

    return {
        "converted": converted,
        "skipped": skipped,
        "errors": errors,
        "logs": logs,
    }


_ORIG_INSPECT_BUNDLE_CONTENT_WORKER = _inspect_bundle_content_worker
_ORIG_CONVERT_TARGET_WORKER = _convert_target_worker


def _run_thread_convert_worker(
    worker_fn: Callable[..., Any],
    payload: Any,
    thread_cancel_event: Any | None,
    *,
    acquire_unitypy_lock: bool = False,
) -> Any:
    """Invoke a stage worker on a thread with scoped cancellation and optional UnityPy lock."""
    _THREAD_POOL_CANCEL_LOCAL.event = thread_cancel_event
    try:
        lock_ctx = _IN_PROCESS_UNITYPY_LOCK if acquire_unitypy_lock else nullcontext()
        with lock_ctx:
            if (
                worker_fn is _ORIG_CONVERT_TARGET_WORKER
                or worker_fn is _ORIG_INSPECT_BUNDLE_CONTENT_WORKER
            ):
                return worker_fn(payload, cancel_event=thread_cancel_event)
            return worker_fn(payload)
    finally:
        _THREAD_POOL_CANCEL_LOCAL.event = None


def _iter_worker_results(
    worker: Callable[[Any], Any],
    jobs: list[Any],
    *,
    max_workers: int,
    cancel_event: threading.Event | None = None,
):
    """Yield bounded process-pool results without queueing the entire asset library."""
    worker_count = (
        1
        if Config.disable_multiprocessing
        else max(
            1,
            min(
                MAX_CONVERSION_WORKERS,
                available_cpu_count(),
                int(max_workers),
                len(jobs) or 1,
            ),
        )
    )
    if worker_count == 1:
        for index, payload in enumerate(jobs):
            if cancel_event is not None and cancel_event.is_set():
                break
            try:
                if (
                    worker is _ORIG_CONVERT_TARGET_WORKER
                    or worker is _ORIG_INSPECT_BUNDLE_CONTENT_WORKER
                ):
                    result = worker(payload, cancel_event=cancel_event)
                else:
                    result = worker(payload)
                yield index, result, None
            except Exception as exc:
                yield index, None, exc
        return

    pending: dict[Any, int] = {}
    next_index = 0
    stopped = False
    process_context = multiprocessing.get_context("spawn")
    process_cancel_event = (
        process_context.Event() if cancel_event is not None else None
    )
    with ProcessPoolExecutor(
        max_workers=worker_count,
        mp_context=process_context,
        initializer=_initialize_process_pool_cancel_event,
        initargs=(process_cancel_event,),
    ) as pool:
        while pending or not stopped:
            if cancel_event is not None and cancel_event.is_set():
                stopped = True
                if process_cancel_event is not None:
                    process_cancel_event.set()
                for future in tuple(pending):
                    future.cancel()

            while not stopped and next_index < len(jobs) and len(pending) < worker_count * 2:
                if cancel_event is not None and cancel_event.is_set():
                    stopped = True
                    break
                future = pool.submit(worker, jobs[next_index])
                pending[future] = next_index
                next_index += 1

            if not pending:
                break

            completed, _ = wait(
                tuple(pending),
                timeout=0.2,
                return_when=FIRST_COMPLETED,
            )
            for future in completed:
                index = pending.pop(future)
                if future.cancelled():
                    continue
                try:
                    yield index, future.result(), None
                except Exception as exc:
                    yield index, None, exc


_DEFAULT_ITER_WORKER_RESULTS = _iter_worker_results


class _StreamingStagePool:
    """Lazy, bounded executor for one streaming pipeline consumer stage."""

    def __init__(
        self,
        worker_fn: Callable[..., Any],
        *,
        max_workers: int,
        cancel_event: Any | None = None,
        pass_cancel_event: bool = False,
    ) -> None:
        self._worker_fn = worker_fn
        self._max_workers = max(1, int(max_workers))
        self._cancel_event = cancel_event
        self._pass_cancel_event = pass_cancel_event
        self._use_process_pool = (
            self._max_workers > 1 and not Config.disable_multiprocessing
        )
        self._pool: ThreadPoolExecutor | ProcessPoolExecutor | None = None
        self._process_cancel_event: Any | None = None

    @property
    def process_cancel_event(self) -> Any | None:
        return self._process_cancel_event

    def _ensure_pool(self) -> ThreadPoolExecutor | ProcessPoolExecutor:
        if self._pool is not None:
            return self._pool
        if not self._use_process_pool:
            self._pool = ThreadPoolExecutor(max_workers=1)
            return self._pool
        process_context = multiprocessing.get_context("spawn")
        if self._pass_cancel_event:
            self._process_cancel_event = process_context.Event()
            if self._cancel_event is not None and self._cancel_event.is_set():
                self._process_cancel_event.set()
            self._pool = ProcessPoolExecutor(
                max_workers=self._max_workers,
                mp_context=process_context,
                initializer=_initialize_process_pool_cancel_event,
                initargs=(self._process_cancel_event,),
            )
        else:
            self._pool = ProcessPoolExecutor(
                max_workers=self._max_workers,
                mp_context=process_context,
            )
        return self._pool

    def signal_cancel(self) -> None:
        if self._process_cancel_event is not None:
            self._process_cancel_event.set()

    def submit(self, payload: Any) -> Any:
        pool = self._ensure_pool()
        if not self._use_process_pool:
            needs_unitypy_lock = (
                self._worker_fn is _inspect_bundle_content_worker
                or self._worker_fn is _ORIG_INSPECT_BUNDLE_CONTENT_WORKER
                or (
                    (
                        self._worker_fn is _convert_target_worker
                        or self._worker_fn is _ORIG_CONVERT_TARGET_WORKER
                    )
                    and isinstance(payload, (tuple, list))
                    and len(payload) > 0
                    and payload[0] == "asset_bundle"
                )
            )
            if self._pass_cancel_event or needs_unitypy_lock:
                return pool.submit(
                    _run_thread_convert_worker,
                    self._worker_fn,
                    payload,
                    self._cancel_event if self._pass_cancel_event else None,
                    acquire_unitypy_lock=needs_unitypy_lock,
                )
        return pool.submit(self._worker_fn, payload)

    def shutdown(self, *, wait: bool = True, cancel_futures: bool = True) -> None:
        if self._pool is not None:
            pool = self._pool
            self._pool = None
            pool.shutdown(wait=wait, cancel_futures=cancel_futures)


MAX_BUNDLE_INSPECTION_WORKERS = 2


def _bundle_inspection_worker_count(
    settings: RuntimeSettings, task_count: int
) -> int:
    """Bound concurrent per-bundle inspection independently from download/conversion."""
    return min(
        MAX_BUNDLE_INSPECTION_WORKERS,
        _conversion_worker_count(settings, task_count),
    )


def _conversion_worker_count(settings: RuntimeSettings, task_count: int) -> int:
    if task_count <= 1 or Config.disable_multiprocessing:
        return 1
    return max(
        1,
        min(
            MAX_CONVERSION_WORKERS,
            available_cpu_count(),
            int(settings.max_convert_workers),
            task_count,
        ),
    )


def _emit_log(
    callbacks: DatamineCallbacks | None, level: str, message: str
) -> None:
    if callbacks is not None and callbacks.on_log is not None:
        callbacks.on_log(level, message)
    else:
        print(message)


def _emit_stage(callbacks: DatamineCallbacks | None, stage: str) -> None:
    if callbacks is not None and callbacks.on_stage is not None:
        callbacks.on_stage(stage)


def _emit_progress(
    callbacks: DatamineCallbacks | None,
    stage: str,
    done: int,
    total: int,
    current_item: str,
    summary: DatamineSummary,
) -> None:
    if callbacks is not None and callbacks.on_progress is not None:
        callbacks.on_progress(stage, done, total, current_item, replace(summary))


def _emit_telemetry(
    callbacks: DatamineCallbacks | None,
    event: dict[str, Any],
) -> None:
    on_tel = getattr(callbacks, "on_telemetry", None)
    if on_tel is not None:
        on_tel(event)


def _download_accepts_target_id(download_fn: Any) -> bool:
    """Return True when a bound download method accepts ``target_id``."""
    func = getattr(download_fn, "__func__", download_fn)
    if func is AbstractManifestFile.download:
        return True
    try:
        sig = inspect.signature(download_fn)
    except (TypeError, ValueError):
        return False
    for param in sig.parameters.values():
        if param.kind == inspect.Parameter.VAR_KEYWORD or param.name == "target_id":
            return True
    return False


def _is_external_process_cancelled(
    error: BaseException | None,
    worker_errors: Sequence[str],
) -> bool:
    """Return True when a conversion worker failed strictly due to cancellation."""
    if error is not None:
        return (
            isinstance(error, ExternalProcessCancelledError)
            or "ExternalProcessCancelledError" in f"{type(error).__name__}: {error}"
        )
    return bool(worker_errors) and all(
        "ExternalProcessCancelledError" in err for err in worker_errors
    )


def _discover_local_conversion_files(paths: Sequence[Path | str]) -> list[Path]:
    """Discover unique supported local raw assets in deterministic order."""
    discovered: list[Path] = []
    seen: set[str] = set()
    supported_ext = {".unity3d", ".awb", ".usm"}
    for raw in paths:
        path = Path(raw)
        candidates = (
            [path]
            if path.is_file()
            else (sorted(path.rglob("*")) if path.is_dir() else [])
        )
        for child in candidates:
            if not child.is_file() or child.suffix.lower() not in supported_ext:
                continue
            identity = str(child.resolve()).casefold()
            if identity not in seen:
                seen.add(identity)
                discovered.append(child)
    return discovered


def _build_retry_target(
    record: Mapping[str, Any],
    *,
    base_dir: Path,
    fallback_version: int,
    allow_local_path_fallback: bool = False,
) -> tuple[str, AssetBundle | CdbFile | SoundFile | MovieFile]:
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
        item: AssetBundle | CdbFile | SoundFile | MovieFile = AssetBundle(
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


class Dataminer:
    _mdb: MDB | None = None
    _cysp2skel: Cysp2Skel | None = None
    _cysp_base_dir: Path | None = None

    __slots__ = (
        "_version",
        "_settings",
        "_on_log",
        "_cancel_event",
        "_asset_manifest",
        "_sound_manifest",
        "_movie_manifest",
    )

    def __init__(
        self,
        *,
        version: int | None = None,
        settings: RuntimeSettings | None = None,
        on_log: Callable[[str, str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> None:
        self._settings: RuntimeSettings = (
            settings if settings is not None else RuntimeSettings.for_legacy_api()
        )
        self._on_log = on_log
        self._cancel_event = cancel_event
        resolved_version = version if version is not None else self._settings.version
        if resolved_version is None:
            resolved_version = version_finder.get_latest_version(
                Config.host, on_log=on_log, cancel_event=cancel_event
            )
        self._version: int = resolved_version
        base_dir = self._settings.resolve_output_dir()
        self._asset_manifest: AssetManifest = AssetManifest(
            resolved_version, base_dir=base_dir
        )
        self._sound_manifest: SoundManifest = SoundManifest(
            resolved_version, base_dir=base_dir
        )
        self._movie_manifest: MovieManifest = MovieManifest(
            resolved_version, base_dir=base_dir
        )

    @property
    def version(self) -> int:
        return self._version

    @property
    def settings(self) -> RuntimeSettings:
        return self._settings

    @settings.setter
    def settings(self, value: RuntimeSettings) -> None:
        previous_path = get_master_db_path(self._settings).resolve()
        next_path = get_master_db_path(value).resolve()
        self._settings = value
        if previous_path != next_path:
            Dataminer.reset_database_cache()

    @staticmethod
    def reset_database_cache() -> None:
        """Close cached SQLite state so an activated database can be reopened safely."""
        MetadataCatalog.clear_japanese_text_cache()
        if Dataminer._mdb is not None:
            Dataminer._mdb.close()
        Dataminer._mdb = None
        Dataminer._cysp2skel = None
        Dataminer._cysp_base_dir = None
        Cysp2Skel._unit_class_data = None

    @staticmethod
    def download_mdb(
        mdb_name: str = "master.db",
        *,
        on_log: Callable[[str, str], None] | None = None,
        force: bool = False,
    ) -> str:
        # Keep the historical no-argument API, but store the canonical DB beside
        # the application rather than inside the selected asset-download folder.
        dest = MASTER_DB_PATH if mdb_name == "master.db" else Path(mdb_name)
        Dataminer.reset_database_cache()
        updater = DatabaseUpdater(dest)
        installed = updater.ensure_latest(
            on_log=on_log,
            legacy_candidates=(
                Path.cwd() / "master.db",
                *bundled_database_candidates(),
            ),
            force=force,
        )
        return str(installed)

    @staticmethod
    def disable_multiprocessing() -> None:
        Config.disable_multiprocessing = True

    @staticmethod
    def enable_multiprocessing() -> None:
        Config.disable_multiprocessing = False

    def get_master_db_path(self) -> Path:
        """Return the active Master DB path for the configured provider."""
        return get_master_db_path(self._settings)

    @property
    def mdb(self) -> MDB:
        expected_db_path = self.get_master_db_path().resolve()
        cached_path = getattr(Dataminer._mdb, "path", None)
        if (
            Dataminer._mdb is not None
            and isinstance(cached_path, Path)
            and cached_path.resolve() != expected_db_path
        ):
            Dataminer.reset_database_cache()
        if Dataminer._mdb is None:
            source = getattr(
                self._settings, "master_db_source", MASTER_DB_SOURCE_OFFICIAL_CDB
            )
            legacy_candidates: tuple[Path | str, ...] = ()
            if source != MASTER_DB_SOURCE_OFFICIAL_CDB:
                output_legacy_db = self._settings.resolve_output_dir() / "master.db"
                legacy_candidates = (
                    output_legacy_db,
                    Path.cwd() / "master.db",
                    *bundled_database_candidates(),
                )
            db_path = DatabaseUpdater.for_settings(
                self._settings,
            ).ensure_latest(
                on_log=self._on_log,
                legacy_candidates=legacy_candidates,
                cancel_event=self._cancel_event,
            )
            Dataminer._mdb = MDB(db_path)
        return Dataminer._mdb

    def get_metadata_catalog(self) -> MetadataCatalog:
        """Return a schema-aware reader for the locally validated master database."""
        return MetadataCatalog(self.mdb)

    def get_asset_inventory(
        self,
        settings: RuntimeSettings | None = None,
    ) -> AssetInventory:
        """Return the local Unity object/text inventory for the active output folder."""
        active = settings or self._settings
        return AssetInventory(active.resolve_output_dir() / INVENTORY_FILENAME)
    def find_cdn_assets(
        self,
        query: str,
        *,
        limit: int = 500,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
        query_role: str = "unclassified_identifier",
        query_evidence: str = "",
        allowed_kinds: tuple[str, ...] | None = None,
    ) -> list[MetadataAssetMatch]:
        """Compatibility wrapper for a single typed CDN filename lookup."""
        needle = str(query or "").strip()
        if not needle:
            raise ValueError("Enter a Unit, Story, Skill, or other metadata ID first.")
        kinds = (
            tuple(str(value) for value in allowed_kinds)
            if allowed_kinds is not None
            else ("asset_bundle", "sound", "movie")
        )
        return self.find_cdn_asset_queries(
            (
                MetadataAssetQuery(
                    value=needle,
                    role=query_role,
                    manifest_kinds=kinds,
                    evidence=query_evidence,
                ),
            ),
            limit=limit,
            settings=settings,
            callbacks=callbacks,
            cancel_event=cancel_event,
        )

    def find_cdn_asset_queries(
        self,
        queries: tuple[MetadataAssetQuery, ...] | list[MetadataAssetQuery],
        *,
        limit: int = 500,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> list[MetadataAssetMatch]:
        """Search multiple typed DB identifiers against the CDN manifests in one pass.

        Each match retains the exact query value, semantic role, and DB relationship
        explanation. Duplicate manifest entries are merged without losing provenance.
        """
        active_queries = tuple(
            query for query in queries if str(getattr(query, "value", "")).strip()
        )
        if not active_queries:
            raise ValueError("At least one typed metadata identifier is required.")

        active = settings or self._settings
        active_limit = max(1, int(limit))
        dl = RobustDownloader(
            active,
            cancel_event=cancel_event,
            on_log=callbacks.on_log if callbacks else None,
            telemetry=getattr(callbacks, "transfer_mailbox", None),
        )
        try:
            _emit_stage(callbacks, "Loading CDN manifests for metadata cross-reference...")
            manifests = self.get_manifests(
                "",
                downloader=dl,
                mode=DownloadMode.SKIP,
                base_dir=active.resolve_output_dir(),
            )
            # Preserve deterministic ordering while loading/parsing the manifests only once.
            manifests.sort(
                key=lambda item: (
                    0 if _metadata_manifest_kind(item) == "sound"
                    else 2 if _metadata_manifest_kind(item) == "movie"
                    else 1
                )
            )

            results: dict[
                tuple[str, str, str, str, str, str], MetadataAssetMatch
            ] = {}
            # Preserve a fair share for each DB-linked identifier. A broad Unit ID
            # must not consume the whole display limit before prefab/bg/still IDs
            # have had a chance to contribute their more specific candidates.
            per_query_limit = max(25, active_limit // len(active_queries))
            for query_index, query in enumerate(active_queries, start=1):
                if cancel_event is not None and cancel_event.is_set():
                    break
                needle = str(query.value).strip()
                allowed = set(query.manifest_kinds)
                if not allowed:
                    continue
                allowed_manifest_names = {
                    str(name).strip().casefold()
                    for name in getattr(query, "manifest_names", ())
                    if str(name).strip()
                }
                query_match_count = 0

                for manifest_index, manifest in enumerate(manifests, start=1):
                    if cancel_event is not None and cancel_event.is_set():
                        break
                    remaining_query_matches = per_query_limit - query_match_count
                    if remaining_query_matches <= 0 or len(results) >= active_limit:
                        break
                    kind = _metadata_manifest_kind(manifest)
                    if kind not in allowed:
                        continue
                    manifest_name = str(getattr(manifest, "name", "") or "").strip()
                    if (
                        allowed_manifest_names
                        and manifest_name.casefold() not in allowed_manifest_names
                    ):
                        continue

                    _emit_stage(
                        callbacks,
                        f"Searching CDN query {query_index}/{len(active_queries)} "
                        f"({query.role}={needle}) in manifest {manifest_index}/{len(manifests)}: "
                        f"{manifest.name}",
                    )
                    try:
                        found = iter_manifest_asset_matches(
                            (manifest,),
                            needle,
                            limit=remaining_query_matches,
                            query_role=query.role,
                            query_evidence=query.evidence,
                            allowed_kinds=query.manifest_kinds,
                        )
                    except DownloadCancelledError:
                        break
                    except Exception as exc:
                        _emit_log(
                            callbacks,
                            "warn",
                            f"Could not search manifest {manifest.name} for "
                            f"{query.role}={needle}: {exc}",
                        )
                        continue

                    query_match_count += len(found)
                    for match in found:
                        key = (
                            match.manifest_name,
                            match.asset_name,
                            match.kind,
                            match.path,
                            match.hash,
                            match.raw_path,
                        )
                        existing = results.get(key)
                        if existing is None:
                            results[key] = match
                            continue
                        provenance = list(
                            zip(
                                existing.matched_queries,
                                existing.match_roles,
                                existing.match_evidence,
                            )
                        )
                        for record in zip(
                            match.matched_queries,
                            match.match_roles,
                            match.match_evidence,
                        ):
                            if record not in provenance:
                                provenance.append(record)
                        results[key] = replace(
                            existing,
                            matched_queries=tuple(item[0] for item in provenance),
                            match_roles=tuple(item[1] for item in provenance),
                            match_evidence=tuple(item[2] for item in provenance),
                        )

                    if len(results) >= active_limit:
                        _emit_log(
                            callbacks,
                            "warn",
                            f"CDN search reached the {active_limit}-match display limit; "
                            "narrow the metadata search.",
                        )
                        break

            return list(results.values())
        finally:
            dl.close()

    def cross_reference_metadata_with_indexed_unity_text(
        self,
        result: Any,
        *,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
        max_metadata_texts: int = 150,
        max_exact_text_matches: int = 5000,
        max_object_identifier_matches: int = 2500,
        max_cdn_candidates: int = 500,
    ) -> dict[str, Any]:
        """Cross-reference one master.db result with CDN candidates and indexed Unity evidence.

        Japanese text is matched by exact equality. Typed DB identifiers are
        separately searched as complete tokens in Unity object names/containers.
        CDN manifest matches remain filename candidates. None of these signals,
        alone or combined, proves semantic ownership.
        """
        active = settings or self._settings
        try:
            plan = build_metadata_search_plan(result)
            entity_label = plan.entity_label
            explanation = plan.explanation
            typed_queries = plan.typed_queries
        except ValueError as exc:
            # A text-only DB row can still be compared with locally indexed Unity
            # strings even when it has no usable identifier for CDN filename search.
            plan = None
            entity_label = (
                str(getattr(result, "title", "") or "").strip()
                or str(getattr(result, "table_name", "") or "Metadata row")
            )
            explanation = (
                "No supported DB identifier was available for CDN filename lookup. "
                "The selected row's Japanese strings can still be compared with the "
                "local Unity text inventory. " + str(exc)
            )
            typed_queries = ()
        reference_limit = max(1, min(999, int(max_metadata_texts)))
        collected_references = collect_metadata_japanese_texts(
            result,
            limit=reference_limit + 1,
        )
        references = collected_references[:reference_limit]
        references_truncated = len(collected_references) > reference_limit
        if cancel_event is not None and cancel_event.is_set():
            return {
                "entity_label": entity_label,
                "explanation": explanation,
                "cancelled": True,
                "links": [],
            }

        cdn_matches: list[MetadataAssetMatch] = []
        cdn_error = ""
        try:
            if typed_queries:
                if callbacks is not None:
                    _emit_stage(callbacks, "Searching CDN manifests for DB-linked resource candidates...")
                cdn_matches = self.find_cdn_asset_queries(
                    typed_queries,
                    limit=max_cdn_candidates,
                    settings=active,
                    callbacks=callbacks,
                    cancel_event=cancel_event,
                )
        except Exception as exc:
            if cancel_event is not None and cancel_event.is_set():
                return {
                    "entity_label": entity_label,
                    "explanation": explanation,
                    "cancelled": True,
                    "links": [],
                }
            cdn_error = f"{type(exc).__name__}: {exc}"
            _emit_log(
                callbacks,
                "warn",
                "[DB-UNITY] CDN manifest lookup failed; continuing with local Unity evidence: "
                + cdn_error,
            )
        if cancel_event is not None and cancel_event.is_set():
            return {
                "entity_label": entity_label,
                "explanation": explanation,
                "cancelled": True,
                "links": [],
            }

        inventory_path = active.resolve_output_dir() / INVENTORY_FILENAME
        inventory_available = inventory_path.is_file()
        indexed_text_matches: list[dict[str, object]] = []
        indexed_object_identifier_matches: list[dict[str, object]] = []
        inventory_error = ""
        active_version = max(
            0,
            int(getattr(self, "_version", active.version or 0) or 0),
        )
        object_queries = tuple(
            query
            for query in typed_queries
            if "asset_bundle" in tuple(query.manifest_kinds)
        )
        if inventory_available and (references or object_queries):
            try:
                if callbacks is not None:
                    _emit_stage(
                        callbacks,
                        "Comparing exact Japanese strings against the local Unity text inventory...",
                    )
                inventory = AssetInventory(inventory_path)
                if references:
                    indexed_text_matches = inventory.find_exact_japanese_texts(
                        (item.source_text for item in references),
                        truth_version=active_version,
                        limit=max_exact_text_matches,
                    )
                if object_queries:
                    if callbacks is not None:
                        _emit_stage(
                            callbacks,
                            "Searching typed DB identifiers in indexed Unity object names and containers...",
                        )
                    indexed_object_identifier_matches = inventory.find_object_identifier_matches(
                        object_queries,
                        truth_version=active_version,
                        limit=max_object_identifier_matches,
                    )
            except Exception as exc:
                inventory_error = f"{type(exc).__name__}: {exc}"
                _emit_log(
                    callbacks,
                    "warn",
                    "[DB-UNITY] Local Unity text inventory search failed: " + inventory_error,
                )

        links = build_metadata_unity_link_rows(
            references,
            indexed_text_matches,
            cdn_matches,
            indexed_object_identifier_matches,
        )
        return {
            "entity_label": entity_label,
            "explanation": explanation,
            "truth_version": active_version,
            "inventory_available": inventory_available,
            "inventory_error": inventory_error,
            "cdn_error": cdn_error,
            "metadata_text_reference_count": len(references),
            "metadata_text_reference_limit": reference_limit,
            "metadata_text_references_truncated": references_truncated,
            "exact_text_match_count": len(indexed_text_matches),
            "object_identifier_match_count": len(indexed_object_identifier_matches),
            "cdn_candidate_count": len(cdn_matches),
            "cdn_lookup_skipped": not bool(typed_queries),
            "link_count": len(links),
            "metadata_text_references": [
                {
                    "source_table": item.source_table,
                    "record_key": item.record_key,
                    "field_path": item.field_path,
                    "source_text": item.source_text,
                    "record_title": item.record_title,
                }
                for item in references
            ],
            "links": links,
            "evidence_policy": (
                "Identifier-only filename matches are candidates. Exact Japanese text matches "
                "mean the same string exists in a serialized Unity field. A combined link specifically means "
                "the CDN candidate and exact Japanese text match the same TruthVersion, manifest, CDN-relative path, "
                "and equal non-empty CDN pool token; when manifest content MD5 values are present, they must also agree. Typed object identifiers are separately reported as complete-token "
                "evidence from object_name/container fields only. Numeric namespaces can collide, so an identifier "
                "token does not establish semantic ownership."
            ),
        }

    def find_indexed_unity_objects(
        self,
        queries: list[str] | tuple[str, ...],
        *,
        limit: int = 250,
        settings: RuntimeSettings | None = None,
    ) -> list[dict[str, object]] | None:
        """Search the local Unity object inventory for DB-derived identifier candidates.

        Returns None when no inventory has been generated yet, and an empty list
        when an existing inventory contains no matching names/paths. These are
        literal substring hits, not proof of a semantic DB-to-object relationship.
        """
        active = settings or self._settings
        inventory_path = active.resolve_output_dir() / INVENTORY_FILENAME
        if not inventory_path.is_file():
            return None

        search_queries = tuple(dict.fromkeys(
            str(value).strip() for value in queries if str(value).strip()
        ))
        if not search_queries:
            return []

        active_limit = max(1, min(1000, int(limit)))
        per_query_limit = max(1, active_limit // len(search_queries))
        inventory = AssetInventory(inventory_path)
        found: dict[tuple[str, str, str, str, int, str], dict[str, object]] = {}

        for query in search_queries:
            for row in inventory.search_objects(query, limit=per_query_limit):
                identity = (
                    str(row.get("truth_version", "")),
                    str(row.get("manifest_name", "")),
                    str(row.get("raw_path", "")),
                    str(row.get("pool_token", row.get("content_hash", ""))),
                    int(row.get("path_id", 0) or 0),
                    str(row.get("object_type", "")),
                )
                existing = found.get(identity)
                if existing is None:
                    candidate = dict(row)
                    candidate["matched_queries"] = [query]
                    found[identity] = candidate
                else:
                    matched = existing.get("matched_queries")
                    if isinstance(matched, list) and query not in matched:
                        matched.append(query)
                if len(found) >= active_limit:
                    break
            if len(found) >= active_limit:
                break

        return sorted(
            found.values(),
            key=lambda row: (
                str(row.get("original_name", "")).casefold(),
                str(row.get("raw_path", "")).casefold(),
                int(row.get("path_id", 0) or 0),
            ),
        )

    def download_cdn_assets(
        self,
        matches: list[MetadataAssetMatch],
        *,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
        content_profile: str | BundleContentProfile | None = None,
        honor_skip_unindexed: bool = False,
    ) -> DatamineSummary:
        """Download exact manifest entries and preserve the requested bundle profile.

        Resolve each item by manifest, exposed filename, local and raw paths,
        size, pool token and optional content MD5. Filename-only filters can select
        multiple AssetBundles when their displayed names collide across folders.
        """
        if not matches:
            raise ValueError('Select at least one CDN asset match to download.')
        for match in matches:
            validate_queue_match(match)

        if isinstance(content_profile, BundleContentProfile):
            requested_content_profile = content_profile.value
        elif content_profile is None:
            # Metadata CDN downloads historically include every selected bundle.
            requested_content_profile = BundleContentProfile.ALL.value
        else:
            requested_content_profile = str(content_profile).strip()
        if requested_content_profile not in BundleContentProfile.choices():
            raise ValueError(
                f"Unknown AssetBundle content profile: {requested_content_profile!r}"
            )

        active = settings or self._settings
        manifest_filter = build_exact_regex(match.manifest_name for match in matches)
        downloader = RobustDownloader(
            active,
            cancel_event=cancel_event,
            on_log=callbacks.on_log if callbacks else None,
            telemetry=getattr(callbacks, "transfer_mailbox", None),
        )
        try:
            manifests = self.get_manifests(
                manifest_filter,
                downloader=downloader,
                mode=DownloadMode.SKIP,
                base_dir=active.resolve_output_dir(),
            )
            manifest_by_name = {str(item.name): item for item in manifests}
            if cancel_event is not None and cancel_event.is_set():
                return DatamineSummary(cancelled=True)

            bundles: list[AssetBundle] = []
            sounds: list[SoundFile] = []
            movies: list[MovieFile] = []
            seen: set[tuple[str, ...]] = set()
            identity_by_item_id: dict[int, _ResolvedTarget] = {}

            expected_classes = {
                "asset_bundle": "AssetBundle",
                "sound": "SoundFile",
                "movie": "MovieFile",
            }

            def _emit_unmatched_failed(unmatched: MetadataAssetMatch) -> None:
                rel_path = str(
                    getattr(unmatched, "raw_path", "")
                    or unmatched.path
                    or unmatched.asset_name
                )
                _emit_telemetry(
                    callbacks,
                    {
                        "kind": "dl_settled",
                        "target_id": canonical_telemetry_target_id(
                            unmatched.kind,
                            rel_path,
                            unmatched.hash,
                            unmatched.manifest_name,
                        ),
                        "kind_name": unmatched.kind,
                        "status": "failed",
                        "expected_size": max(0, int(unmatched.size or 0)),
                        "name": unmatched.asset_name,
                    },
                )

            for match in matches:
                if cancel_event is not None and cancel_event.is_set():
                    return DatamineSummary(cancelled=True)
                manifest = manifest_by_name.get(match.manifest_name)
                if manifest is None:
                    _emit_unmatched_failed(match)
                    raise ValueError(
                        f"Manifest '{match.manifest_name}' is no longer available. "
                        "Refresh CDN Explorer or Metadata search for the active TruthVersion and retry."
                    )
                if type(manifest).__name__ != {
                    "asset_bundle": "Manifest",
                    "sound": "SoundManifest",
                    "movie": "MovieManifest",
                }.get(match.kind):
                    _emit_unmatched_failed(match)
                    raise ValueError(
                        f"Manifest type changed for '{match.manifest_name}'. "
                        "Refresh CDN Explorer or Metadata search for the active TruthVersion and retry."
                    )

                expected_raw = (getattr(match, "raw_path", "") or "").replace("\\", "/")
                expected_md5 = (getattr(match, "content_md5", "") or "").strip().casefold()
                candidates = []
                for item in manifest.get_files(""):
                    if str(getattr(item, "name", "")) != match.asset_name:
                        continue
                    item_size = max(0, int(getattr(item, "size", 0) or 0))
                    if match.size and item_size != match.size:
                        continue
                    item_hash = str(getattr(item, "hash", "") or "")
                    if match.hash and item_hash != match.hash:
                        continue
                    if expected_raw and _manifest_raw_path(item) != expected_raw:
                        continue
                    # Media rows have no content digest. Never substitute the pool token.
                    item_md5 = str(getattr(item, "content_md5", "") or "").strip().casefold()
                    if expected_md5 and item_md5 != expected_md5:
                        continue

                    item_path_obj = Path(getattr(item, "path", ""))
                    base_dir = getattr(manifest, "_base_dir", None)
                    try:
                        relative_path = (
                            item_path_obj.relative_to(Path(base_dir)).as_posix()
                            if base_dir is not None
                            else item_path_obj.as_posix()
                        )
                    except ValueError:
                        relative_path = item_path_obj.as_posix()
                    expected_path = str(match.path or "").replace("\\", "/")
                    actual_path = (
                        item_path_obj.as_posix()
                        if Path(match.path or "").is_absolute()
                        else relative_path
                    )
                    if expected_path and expected_path != actual_path:
                        continue
                    candidates.append(item)

                if len(candidates) != 1:
                    _emit_unmatched_failed(match)
                    reason = "not found" if not candidates else "ambiguous"
                    raise ValueError(
                        f"Selected CDN entry '{match.asset_name}' in "
                        f"'{match.manifest_name}' is {reason} in the current manifest. "
                        "No files were queued. Refresh CDN Explorer or Metadata search for the active TruthVersion and retry."
                    )

                item = candidates[0]
                if isinstance(item, CdbFile) or is_cdb_or_sig_path(
                    getattr(item, "raw_path", ""), item.name, str(item.path)
                ):
                    _emit_unmatched_failed(match)
                    raise ValueError("CDB and signature files require the Master Data (CDB) panel.")
                expected_class = expected_classes.get(match.kind)
                if type(item).__name__ != expected_class:
                    _emit_unmatched_failed(match)
                    raise ValueError(
                        f"Selected CDN entry '{match.asset_name}' has an unexpected "
                        "manifest item type. No files were queued."
                    )

                identity = queue_item_identity(match)
                if identity in seen:
                    continue
                seen.add(identity)

                resolved = identity_by_item_id.get(id(item))
                if resolved is not None:
                    resolved.queue_identities.append(identity)
                    continue
                identity_by_item_id[id(item)] = _ResolvedTarget(
                    _target_identity_key(match.kind, item, match.manifest_name), [identity],
                )

                if match.kind == "asset_bundle":
                    bundles.append(item)
                elif match.kind == "sound":
                    sounds.append(item)
                elif match.kind == "movie":
                    movies.append(item)
                else:
                    raise ValueError(f"Unknown metadata CDN match kind: {match.kind}")

        finally:
            downloader.close()

        if cancel_event is not None and cancel_event.is_set():
            return DatamineSummary(cancelled=True)

        run_settings = replace(
            active,
            asset_content_profile=requested_content_profile,
        )
        prefiltered_bundles = 0
        unknown_content_skipped = 0
        pre_excluded_keys: list[tuple[str, str, str]] = []
        pre_excluded_identities: list[tuple[str, ...]] = []
        if bundles:
            if not honor_skip_unindexed:
                # Explicit CDN targets keep the caller's chosen content profile.
                # The default remains ALL for Metadata searches, whose selected
                # bundle identity is already the user's explicit content choice.
                run_settings.skip_unindexed_content_bundles = False
            elif (
                run_settings.skip_unindexed_content_bundles
                and requested_content_profile != BundleContentProfile.ALL.value
            ):
                index_path = run_settings.resolve_output_dir() / ".kyouka_bundle_index.json"
                content_index = BundleContentIndex(index_path)
                prefilter_tt_provider = load_typetree_provider(
                    getattr(run_settings, "typetree_path", ""),
                    strict=False,
                )
                for warn in prefilter_tt_provider.warnings:
                    _emit_log(callbacks, "warn", f"[TYPETREE] {warn}")
                prefilter_tt_fp = prefilter_tt_provider.typetree_fingerprint
                kept_bundles: list[AssetBundle] = []
                for bundle in bundles:
                    local_sha256 = ""
                    if bundle.path.is_file():
                        try:
                            local_sha256 = _local_file_integrity(
                                bundle.path,
                                expected_size=bundle.size,
                                manifest_content_md5=bundle.content_md5,
                            )[2]
                        except (OSError, RuntimeError, ValueError):
                            local_sha256 = ""
                    cached = content_index.lookup(
                        bundle.hash,
                        bundle.size,
                        bundle.raw_path,
                        manifest_content_md5=bundle.content_md5,
                        local_sha256=local_sha256,
                        typetree_fingerprint=prefilter_tt_fp,
                    )
                    if cached is None or not cached.matches(requested_content_profile):
                        if cached is None:
                            unknown_content_skipped += 1
                        else:
                            prefiltered_bundles += 1
                        resolved = identity_by_item_id[id(bundle)]
                        pre_excluded_keys.append(resolved.delta_key)
                        pre_excluded_identities.extend(resolved.queue_identities)
                        _emit_telemetry(
                            callbacks,
                            {
                                "kind": "prefilter_settled",
                                "target_id": item_canonical_telemetry_id(
                                    "asset_bundle", bundle
                                ),
                            },
                        )
                    else:
                        kept_bundles.append(bundle)
                bundles = kept_bundles
                if not bundles and not sounds and not movies:
                    return DatamineSummary(
                        total_targets=len(pre_excluded_keys),
                        content_filtered_bundles=prefiltered_bundles,
                        unknown_content_skipped=unknown_content_skipped,
                        excluded_target_keys=pre_excluded_keys,
                        excluded_queue_identities=pre_excluded_identities,
                    )

        _emit_log(
            callbacks,
            "info",
            f"[EXACT CDN QUEUE] Downloading {len(bundles)} selected AssetBundle(s), "
            f"{len(sounds)} audio file(s), and {len(movies)} video file(s) "
            f"from {len({match.manifest_name for match in matches})} manifest(s).",
        )
        workers = 1 if Config.disable_multiprocessing else max(1, run_settings.max_workers)
        summary = self._run_pipeline(
            bundles=bundles,
            sounds=sounds,
            movies=movies,
            file_filter="",
            literal=False,
            settings=run_settings,
            workers=workers,
            content_profile=requested_content_profile,
            prefiltered_bundles=prefiltered_bundles,
            unknown_content_skipped=unknown_content_skipped,
            index_asset_inventory=bool(bundles),
            target_identities=identity_by_item_id,
            callbacks=callbacks,
            cancel_event=cancel_event,
        )
        if pre_excluded_keys:
            summary.total_targets += len(pre_excluded_keys)
            summary.excluded_target_keys = pre_excluded_keys + list(summary.excluded_target_keys)
            summary.excluded_queue_identities[:0] = pre_excluded_identities
        return summary

    @property
    def cysp2skel(self) -> Cysp2Skel:
        base_dir = self._settings.resolve_output_dir()
        if Dataminer._cysp2skel is None or Dataminer._cysp_base_dir != base_dir:
            Dataminer._cysp_base_dir = base_dir
            Dataminer._cysp2skel = Cysp2Skel(
                base_dir / "a/spine/unitanimation", self.mdb
            )
        return Dataminer._cysp2skel

    def refresh_manifests(self) -> None:
        """Clear in-memory manifest caches so subsequent calls re-read."""
        self._asset_manifest.clear_cache()
        self._sound_manifest.clear_cache()
        self._movie_manifest.clear_cache()

    def get_manifests(
        self,
        match: str = "",
        *,
        literal: bool = False,
        downloader: RobustDownloader | None = None,
        mode: DownloadMode | None = None,
        base_dir: Path | None = None,
    ) -> list[Manifest | SoundManifest | MovieManifest]:
        resolved_base = base_dir if base_dir is not None else self._settings.resolve_output_dir()
        self._asset_manifest.bind_downloader(downloader, mode, base_dir=resolved_base)
        self._sound_manifest.bind_downloader(downloader, mode, base_dir=resolved_base)
        self._movie_manifest.bind_downloader(downloader, mode, base_dir=resolved_base)

        regex = compile_filter(match, literal=literal)
        manifests: list[Manifest | SoundManifest | MovieManifest] = []
        for asset_sub in self._asset_manifest.get_files(match, literal=literal):
            asset_sub.bind_downloader(downloader, mode, base_dir=resolved_base)
            manifests.append(asset_sub)

        for extra in (self._sound_manifest, self._movie_manifest):
            if regex is None or regex.search(extra.name):
                manifests.append(extra)
        return manifests

    def list_available_manifests(
        self,
        *,
        settings: RuntimeSettings | None = None,
        force_refresh: bool = False,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> list[Manifest | SoundManifest | MovieManifest]:
        active = settings or self._settings
        if force_refresh:
            self.refresh_manifests()
        dl = RobustDownloader(
            active,
            cancel_event=cancel_event,
            on_log=callbacks.on_log if callbacks else None,
            telemetry=getattr(callbacks, "transfer_mailbox", None),
        )
        mode = DownloadMode.REDOWNLOAD if force_refresh else DownloadMode.SKIP
        try:
            return self.get_manifests(
                "",
                downloader=dl,
                mode=mode,
                base_dir=active.resolve_output_dir(),
            )
        finally:
            dl.close()

    def preview_targets(
        self,
        *,
        manifest_filter: str,
        assetbundle_filter: str = "",
        file_filter: str = "",
        except_filter: str = "",
        literal: bool = False,
        cdn_path_filter: str = "*",
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> DataminePreview:
        """Resolve targets using CDN path, filename, and content filters before asset downloads."""
        compile_filter(manifest_filter, literal=literal)
        compile_filter(assetbundle_filter, literal=literal)
        compile_filter(file_filter, literal=literal)
        except_terms = parse_exclude_terms(except_filter)

        active = settings or self._settings
        content_profile = active.asset_content_profile
        if content_profile not in BundleContentProfile.choices():
            raise ValueError(f"Unknown AssetBundle content profile: {content_profile}")
        request_key = _preview_request_key(
            manifest_filter,
            assetbundle_filter,
            file_filter,
            except_terms,
            literal,
            active,
            self.version,
            cdn_path_filter,
        )
        content_index = (
            BundleContentIndex(active.resolve_output_dir() / ".kyouka_bundle_index.json")
            if content_profile != BundleContentProfile.ALL.value
            else None
        )
        preview_tt_fp = ""
        if content_index is not None:
            preview_tt_provider = load_typetree_provider(
                getattr(active, "typetree_path", ""),
                strict=False,
            )
            for warn in preview_tt_provider.warnings:
                _emit_log(callbacks, "warn", f"[TYPETREE] {warn}")
            preview_tt_fp = preview_tt_provider.typetree_fingerprint
        asset_inventory: AssetInventory | None = None
        if content_index is not None:
            try:
                asset_inventory = AssetInventory(
                    active.resolve_output_dir() / INVENTORY_FILENAME
                )
            except Exception as inventory_exc:
                preview_inventory_error = (
                    f"{type(inventory_exc).__name__}: {inventory_exc}"
                )
                _emit_log(
                    callbacks,
                    "warn",
                    "[ASSET INVENTORY] Could not open the local object inventory; "
                    f"content preview will continue without it: {preview_inventory_error}",
                )
        dl = RobustDownloader(
            active,
            cancel_event=cancel_event,
            on_log=callbacks.on_log if callbacks else None,
            telemetry=getattr(callbacks, "transfer_mailbox", None),
        )
        preview = DataminePreview(
            except_terms=except_terms,
            content_profile=content_profile,
            request_key=request_key,
        )
        try:
            _emit_stage(callbacks, "Checking manifest list...")
            manifests = self.get_manifests(
                manifest_filter,
                literal=literal,
                downloader=dl,
                mode=DownloadMode.SKIP,
                base_dir=active.resolve_output_dir(),
            )
            total_m = len(manifests)
            for idx, manifest in enumerate(manifests, start=1):
                if cancel_event is not None and cancel_event.is_set():
                    break
                preview.matched_manifests.append(manifest.name)
                _emit_stage(
                    callbacks,
                    f"Reading manifest ({idx}/{total_m}): {manifest.name}",
                )
                try:
                    if isinstance(manifest, Manifest):
                        selected = filter_files_by_cdn_path(
                            manifest.get_files(assetbundle_filter, literal=literal),
                            cdn_path_filter,
                        )
                        included, excluded = exclude_files_by_terms(selected, except_terms)
                        preview.excluded_targets += excluded
                        cdb_targets = [
                            item for item in included if isinstance(item, CdbFile)
                        ]
                        bundle_targets = [
                            item for item in included if isinstance(item, AssetBundle)
                        ]
                        preview.cdb_files.extend(cdb_targets)
                        if content_profile == BundleContentProfile.ALL.value:
                            preview.bundles.extend(bundle_targets)
                        elif bundle_targets:
                            if not HAS_UNITYPY and not active.skip_unindexed_content_bundles:
                                raise RuntimeError(
                                    "Content-aware bundle filtering requires UnityPy. "
                                    "Install it with: python -m pip install -r requirements.txt"
                                )
                            assert content_index is not None
                            for bundle in bundle_targets:
                                if cancel_event is not None and cancel_event.is_set():
                                    break
                                local_integrity: tuple[int, str, str] | None = None
                                if bundle.path.is_file():
                                    try:
                                        local_integrity = _local_file_integrity(
                                            bundle.path,
                                            expected_size=bundle.size,
                                            manifest_content_md5="",
                                        )
                                    except (OSError, RuntimeError, ValueError):
                                        local_integrity = None
                                local_sha256 = (
                                    local_integrity[2] if local_integrity is not None else ""
                                )
                                content = content_index.lookup(
                                    bundle.hash,
                                    bundle.size,
                                    bundle.raw_path,
                                    manifest_content_md5=bundle.content_md5,
                                    local_sha256=local_sha256,
                                    typetree_fingerprint=preview_tt_fp,
                                )
                                inventory_contains = True
                                if asset_inventory is not None:
                                    try:
                                        inventory_contains = asset_inventory.contains_bundle(
                                            truth_version=bundle.truth_version or self.version,
                                            manifest_name=bundle.manifest_name,
                                            raw_path=bundle.raw_path,
                                            pool_token=bundle.hash,
                                            manifest_content_md5=bundle.content_md5,
                                            local_sha256=local_sha256,
                                            expected_size=bundle.size,
                                        )
                                    except Exception as inventory_exc:
                                        inventory_contains = False
                                        preview.asset_inventory_failures += 1
                                        _emit_log(
                                            callbacks,
                                            "warn",
                                            f"[ASSET INVENTORY] Could not check {bundle.name}: "
                                            f"{type(inventory_exc).__name__}: {inventory_exc}",
                                        )

                                text_scan_current = False
                                if asset_inventory is not None and inventory_contains:
                                    try:
                                        text_scan_current = asset_inventory.has_current_text_scan(
                                            truth_version=bundle.truth_version or self.version,
                                            manifest_name=bundle.manifest_name,
                                            raw_path=bundle.raw_path,
                                            pool_token=bundle.hash,
                                            manifest_content_md5=bundle.content_md5,
                                            local_sha256=local_sha256,
                                            expected_size=bundle.size,
                                            typetree_fingerprint=preview_tt_fp,
                                        )
                                    except Exception as inventory_exc:
                                        preview.asset_inventory_failures += 1
                                        _emit_log(
                                            callbacks,
                                            "warn",
                                            f"[ASSET INVENTORY] Could not check text scan version for "
                                            f"{bundle.name}: {type(inventory_exc).__name__}: {inventory_exc}",
                                        )

                                inventory_needs_reindex = _inventory_needs_reindex(
                                    inventory_contains, text_scan_current
                                )
                                needs_inspection = content is None or (
                                    asset_inventory is not None and inventory_needs_reindex
                                )
                                if needs_inspection:
                                    try:
                                        # Re-validate manifest MD5 before inspecting. The
                                        # preliminary SHA-256 was measured without assuming
                                        # that the optional manifest digest is present.
                                        validated_integrity = _local_file_integrity(
                                            bundle.path,
                                            expected_size=bundle.size,
                                            manifest_content_md5=bundle.content_md5,
                                        )
                                        if validated_integrity != local_integrity:
                                            raise RuntimeError(
                                                "Local bundle changed or failed manifest verification before inspection."
                                            )
                                        local_integrity = validated_integrity
                                        if not local_integrity[2]:
                                            raise ValueError(
                                                "Local bundle bytes could not be verified for content inspection."
                                            )
                                        _emit_stage(
                                            callbacks,
                                            f"Inspecting cached bundle content: {bundle.name}",
                                        )
                                        inspected_content, object_records = bundle.inspect_bundle_details(
                                            typetree_path=getattr(active, "typetree_path", ""),
                                        )
                                        verified_integrity = _local_file_integrity(
                                            bundle.path,
                                            expected_size=bundle.size,
                                            manifest_content_md5=bundle.content_md5,
                                        )
                                        if verified_integrity != local_integrity:
                                            raise RuntimeError(
                                                "Local bundle changed while content inspection was running."
                                            )
                                        if asset_inventory is not None and inventory_needs_reindex:
                                            object_count = asset_inventory.index_bundle(
                                                truth_version=bundle.truth_version or self.version,
                                                manifest_name=bundle.manifest_name,
                                                raw_path=bundle.raw_path,
                                                original_name=bundle.original_name,
                                                pool_token=bundle.hash,
                                                manifest_content_md5=bundle.content_md5,
                                                expected_size=bundle.size,
                                                local_path=bundle.path,
                                                objects=object_records,
                                                expected_local_sha256=verified_integrity[2],
                                                text_scan_status=inspected_content.scan_status,
                                                text_bounds_profile="preview",
                                                typetree_fingerprint=preview_tt_fp,
                                            )
                                            preview.asset_inventory_indexed_bundles += 1
                                            preview.asset_inventory_indexed_objects += object_count
                                            inventory_action = "Re-indexed" if inventory_contains else "Indexed"
                                            _emit_log(
                                                callbacks,
                                                "info",
                                                f"[ASSET INVENTORY] {inventory_action} {object_count} Unity "
                                                f"object(s) from {bundle.name}.",
                                            )
                                        content_index.store(
                                            bundle.hash,
                                            bundle.size,
                                            bundle.raw_path,
                                            bundle.name,
                                            inspected_content,
                                            manifest_content_md5=bundle.content_md5,
                                            local_sha256=verified_integrity[2],
                                            typetree_fingerprint=preview_tt_fp,
                                            persist=False,
                                        )
                                        if content is None:
                                            preview.indexed_local_bundles += 1
                                        content = inspected_content
                                    except Exception as exc:
                                        if content is None:
                                            preview.content_scan_failures += 1
                                        if asset_inventory is not None and inventory_needs_reindex:
                                            preview.asset_inventory_failures += 1
                                        _emit_log(
                                            callbacks,
                                            "warn",
                                            f"[CONTENT INDEX] Could not inspect cached bundle "
                                            f"{bundle.name}; keeping it as unknown: {exc}",
                                        )
                                if content is None:
                                    if active.skip_unindexed_content_bundles:
                                        preview.unknown_content_skipped += 1
                                    else:
                                        preview.unknown_content_bundles += 1
                                        preview.bundles.append(bundle)
                                elif content.matches(content_profile):
                                    if content.unparsed_script_objects:
                                        _emit_log(
                                            callbacks,
                                            "warn",
                                            f"[CONTENT INDEX] {bundle.name} contains "
                                            f"{content.unparsed_script_objects} MonoBehaviour/"
                                            "ScriptableObject object(s) with unavailable TypeTrees. "
                                            "The bundle is kept conservatively because their serialized "
                                            "fields could not be searched for Japanese text.",
                                        )
                                    preview.bundles.append(bundle)
                                else:
                                    preview.content_filtered_bundles += 1
                    elif isinstance(manifest, SoundManifest):
                        selected = filter_files_by_cdn_path(
                            manifest.get_files(file_filter, literal=literal),
                            cdn_path_filter,
                        )
                        included, excluded = exclude_files_by_terms(selected, except_terms)
                        preview.sounds.extend(included)
                        preview.excluded_targets += excluded
                    elif isinstance(manifest, MovieManifest):
                        selected = filter_files_by_cdn_path(
                            manifest.get_files(file_filter, literal=literal),
                            cdn_path_filter,
                        )
                        included, excluded = exclude_files_by_terms(selected, except_terms)
                        preview.movies.extend(included)
                        preview.excluded_targets += excluded
                except DownloadCancelledError:
                    break
                except Exception as exc:
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[WARN] Failed to read manifest {manifest.name}: {exc}",
                    )
            if content_index is not None and content_index.dirty:
                try:
                    content_index.save()
                except OSError as exc:
                    preview.content_scan_failures += 1
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[CONTENT INDEX] Could not save the local bundle index: {exc}",
                    )
        finally:
            dl.close()
        if preview.excluded_targets:
            _emit_log(
                callbacks,
                "info",
                f"[EXCEPT] Excluded {preview.excluded_targets} downloadable targets by keyword.",
            )
        if content_profile != BundleContentProfile.ALL.value:
            _emit_log(
                callbacks,
                "info",
                f"[CONTENT] Profile={content_profile}; "
                f"{preview.content_filtered_bundles} cached non-matching bundle(s) skipped, "
                f"{preview.unknown_content_bundles} unknown bundle(s) queued for first-time inspection, "
                f"{preview.unknown_content_skipped} unknown bundle(s) skipped by strict cache-only mode.",
            )
        return preview

    def datamine(
        self,
        *,
        manifest_filter: str,
        assetbundle_filter: str = "",
        file_filter: str = "",
        except_filter: str = "",
        literal: bool = False,
        cdn_path_filter: str = "*",
        settings: RuntimeSettings | None = None,
        preview: DataminePreview | None = None,
        callbacks: DatamineCallbacks | None = None,
        delete_raw_after_convert: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> DatamineSummary:
        """
        Execute a resilient 3-stage streaming datamine pipeline:
          Stage 1: Download raw files via bounded ThreadPoolExecutor with timeout,
                   auto-retry, atomic .part writes, and skip/redownload handling.
          Stage 2: Inspect AssetBundles in a bounded CPU pool (<= 2 workers) with
                   parent-only integrity verification, inventory/content-index
                   commits, and profile retention gating.
          Stage 3: Extract/convert verified targets immediately while remaining
                   downloads continue under bounded backpressure.
        """
        active = settings or self._settings
        workers = 1 if Config.disable_multiprocessing else max(1, active.max_workers)

        requested_except_terms = parse_exclude_terms(except_filter)
        requested_key = _preview_request_key(
            manifest_filter,
            assetbundle_filter,
            file_filter,
            requested_except_terms,
            literal,
            active,
            self.version,
            cdn_path_filter,
        )
        resolved = (
            preview
            if preview is not None and preview.request_key == requested_key
            else self.preview_targets(
                manifest_filter=manifest_filter,
                assetbundle_filter=assetbundle_filter,
                file_filter=file_filter,
                except_filter=except_filter,
                literal=literal,
                cdn_path_filter=cdn_path_filter,
                settings=active,
                callbacks=callbacks,
                cancel_event=cancel_event,
            )
        )

        if cancel_event is not None and cancel_event.is_set():
            return DatamineSummary(cancelled=True)

        return self._run_pipeline(
            bundles=resolved.bundles,
            sounds=resolved.sounds,
            movies=resolved.movies,
            cdb_files=resolved.cdb_files,
            file_filter=file_filter,
            literal=literal,
            settings=active,
            workers=workers,
            excluded_targets=resolved.excluded_targets,
            content_profile=resolved.content_profile,
            prefiltered_bundles=resolved.content_filtered_bundles,
            unknown_content_skipped=resolved.unknown_content_skipped,
            content_scan_failures=resolved.content_scan_failures,
            delete_raw_after_convert=(
                delete_raw_after_convert is True and not resolved.asset_inventory_failures
            ),
            indexed_local_bundles=resolved.indexed_local_bundles,
            callbacks=callbacks,
            cancel_event=cancel_event,
        )

    def retry_failed(
        self,
        *,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> DatamineSummary:
        """Retry failed tasks through the stage that originally failed."""
        active = settings or self._settings
        records = self.load_failed_records()
        if not records:
            _emit_log(callbacks, "info", "No failed files were found in failed_tasks.json.")
            return DatamineSummary()

        aggregate = DatamineSummary()

        def merge_summary(part: DatamineSummary) -> None:
            for name in (
                "total_targets",
                "downloaded",
                "downloaded_bytes",
                "unmeasured_downloads",
                "skipped",
                "failed_downloads",
                "converted",
                "skipped_convert",
                "failed_converts",
                "excluded_targets",
                "content_filtered_bundles",
                "content_indexed_bundles",
                "content_scan_failures",
                "unknown_content_skipped",
                "asset_inventory_indexed_bundles",
                "asset_inventory_indexed_objects",
                "asset_inventory_failures",
            ):
                setattr(
                    aggregate,
                    name,
                    int(getattr(aggregate, name)) + int(getattr(part, name)),
                )
            aggregate.errors.extend(part.errors)
            aggregate.satisfied_target_keys.extend(part.satisfied_target_keys)
            aggregate.excluded_target_keys.extend(part.excluded_target_keys)
            aggregate.satisfied_queue_identities.extend(part.satisfied_queue_identities)
            aggregate.excluded_queue_identities.extend(part.excluded_queue_identities)
            aggregate.cancelled = aggregate.cancelled or part.cancelled

        def retry_scope(record: dict[str, Any]) -> tuple[str, bool, str]:
            return (
                str(record.get("file_filter", "") or ""),
                bool(record.get("literal", False)),
                str(record.get("asset_content_profile", active.asset_content_profile)),
            )

        def retry_task_key(record: dict[str, Any]) -> tuple[str, str, str, str, bool, str]:
            raw_path = str(record.get("raw_path") or record.get("local_path") or "")
            return (
                str(record.get("kind", "") or "").casefold(),
                raw_path.replace("\\", "/").casefold(),
                str(record.get("hash", "") or "").casefold(),
                str(record.get("file_filter", "") or ""),
                bool(record.get("literal", False)),
                str(record.get("asset_content_profile", active.asset_content_profile)),
            )

        local_groups: dict[tuple[str, bool, str], list[Path]] = {}
        cdn_download_groups: dict[tuple[str, bool, str], list[dict[str, Any]]] = {}
        cdn_conversion_groups: dict[tuple[str, bool, str], list[dict[str, Any]]] = {}
        download_task_keys: set[tuple[str, str, str, str, bool, str]] = set()

        for record in records:
            source = str(record.get("source", "cdn") or "cdn").casefold()
            stage = str(record.get("failure_stage", "download") or "download").casefold()
            scope = retry_scope(record)

            if source == "local":
                if stage != "conversion":
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[RETRY] Unsupported local failure stage '{stage}' remains queued.",
                    )
                    continue
                raw_path = str(record.get("local_path") or record.get("raw_path") or "")
                if raw_path:
                    local_groups.setdefault(scope, []).append(Path(raw_path))
                continue

            if source != "cdn":
                _emit_log(
                    callbacks,
                    "warn",
                    f"[RETRY] Unknown failure source '{source}' remains queued.",
                )
                continue

            if stage == "download":
                cdn_download_groups.setdefault(scope, []).append(record)
                download_task_keys.add(retry_task_key(record))
            elif stage == "conversion":
                cdn_conversion_groups.setdefault(scope, []).append(record)
            else:
                _emit_log(
                    callbacks,
                    "warn",
                    f"[RETRY] Unknown CDN failure stage '{stage}' remains queued.",
                )

        base_dir = active.resolve_output_dir()
        if getattr(callbacks, "on_telemetry", None) is not None:
            plan_dl_targets: list[tuple[str, int]] = []
            plan_proc_ids: list[str] = []
            for (_ff, _lit, cp), paths in local_groups.items():
                grp_settings = replace(
                    active, enable_convert=True, asset_content_profile=cp
                )
                for child in _discover_local_conversion_files(paths):
                    lkind = (
                        "asset_bundle"
                        if child.suffix.lower() == ".unity3d"
                        else "sound" if child.suffix.lower() == ".awb" else "movie"
                    )
                    if _conversion_enabled_for_kind(lkind, grp_settings):
                        plan_proc_ids.append(
                            canonical_telemetry_target_id(
                                lkind, str(child.resolve()), "", "local"
                            )
                        )
            for (_ff, _lit, cp), group in cdn_download_groups.items():
                grp_stage2 = cp != BundleContentProfile.ALL.value
                for record in group:
                    try:
                        rkind, probe_item = _build_retry_target(
                            record,
                            base_dir=base_dir,
                            fallback_version=self.version,
                            allow_local_path_fallback=False,
                        )
                    except (ValueError, KeyError, TypeError, OverflowError):
                        continue
                    rtid = item_canonical_telemetry_id(rkind, probe_item)
                    rsize = max(0, int(getattr(probe_item, "size", 0) or 0))
                    plan_dl_targets.append((rtid, rsize))
                    if rkind != "cdb" and (
                        (rkind == "asset_bundle" and grp_stage2)
                        or _conversion_enabled_for_kind(rkind, active)
                    ):
                        plan_proc_ids.append(rtid)
            for (_ff, _lit, cp), group in cdn_conversion_groups.items():
                conv_cfg = replace(
                    active, enable_convert=True, asset_content_profile=cp
                )
                for record in group:
                    rkind = str(record.get("kind", "") or "")
                    if rkind not in {"asset_bundle", "sound", "movie"}:
                        continue
                    if not _conversion_enabled_for_kind(rkind, conv_cfg):
                        continue
                    paired = retry_task_key(record) in download_task_keys
                    if paired and active.enable_convert:
                        continue
                    try:
                        _, probe_item = _build_retry_target(
                            record,
                            base_dir=base_dir,
                            fallback_version=self.version,
                            allow_local_path_fallback=True,
                        )
                    except (ValueError, KeyError, TypeError, OverflowError):
                        continue
                    rtid = item_canonical_telemetry_id(rkind, probe_item)
                    rsize = max(0, int(getattr(probe_item, "size", 0) or 0))
                    if paired:
                        plan_proc_ids.append(rtid)
                        continue
                    try:
                        act_sz = (
                            probe_item.path.stat().st_size
                            if probe_item.path.is_file()
                            else 0
                        )
                        is_curr = act_sz > 0 and (rsize <= 0 or act_sz == rsize)
                    except OSError:
                        is_curr = False
                    if not is_curr:
                        plan_dl_targets.append((rtid, rsize))
                    plan_proc_ids.append(rtid)
            _emit_telemetry(
                callbacks,
                {
                    "kind": "plan",
                    "dl_targets": plan_dl_targets,
                    "proc_ids": plan_proc_ids,
                },
            )

        # Local failures are already raw files on disk. Keep the existing explicit
        # local-conversion behavior, including its per-type conversion toggles.
        for (file_filter, literal, content_profile), paths in local_groups.items():
            if cancel_event is not None and cancel_event.is_set():
                aggregate.cancelled = True
                return aggregate
            group_settings = replace(active, asset_content_profile=content_profile)
            part = self.convert_local_files(
                paths,
                file_filter=file_filter,
                literal=literal,
                settings=group_settings,
                callbacks=callbacks,
                cancel_event=cancel_event,
            )
            merge_summary(part)

        # A failed download must go through the normal network stage. If the same
        # target also has a conversion failure, this pipeline owns that target for
        # this retry attempt so it cannot be converted twice or from stale bytes.
        for (file_filter, literal, content_profile), group in cdn_download_groups.items():
            if cancel_event is not None and cancel_event.is_set():
                aggregate.cancelled = True
                return aggregate

            base_dir = active.resolve_output_dir()
            bundles: list[AssetBundle] = []
            cdb_files: list[CdbFile] = []
            sounds: list[SoundFile] = []
            movies: list[MovieFile] = []
            for record in group:
                kind = str(record.get("kind", "") or "")
                raw_path = str(record.get("raw_path", "") or "")
                if not raw_path:
                    _emit_log(callbacks, "warn", "[RETRY] A CDN download record has no raw path.")
                    continue
                if kind not in {"asset_bundle", "cdb", "sound", "movie"}:
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[RETRY] Unsupported CDN download kind '{kind}' remains queued.",
                    )
                    continue
                try:
                    built_kind, built_item = _build_retry_target(
                        record,
                        base_dir=base_dir,
                        fallback_version=self.version,
                        allow_local_path_fallback=False,
                    )
                except (ValueError, KeyError, TypeError, OverflowError) as exc:
                    label = "CDB" if kind == "cdb" else kind
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[RETRY] Skipping unretryable {label} record "
                        f"{record.get('name') or raw_path}: {exc}",
                    )
                    continue
                if built_kind == "asset_bundle" and isinstance(built_item, AssetBundle):
                    bundles.append(built_item)
                elif built_kind == "cdb" and isinstance(built_item, CdbFile):
                    cdb_files.append(built_item)
                elif built_kind == "sound" and isinstance(built_item, SoundFile):
                    sounds.append(built_item)
                elif built_kind == "movie" and isinstance(built_item, MovieFile):
                    movies.append(built_item)

            if not (bundles or cdb_files or sounds or movies):
                continue

            workers = 1 if Config.disable_multiprocessing else max(1, active.max_workers)
            part = self._run_pipeline(
                bundles=bundles,
                sounds=sounds,
                movies=movies,
                cdb_files=cdb_files,
                file_filter=file_filter,
                literal=literal,
                settings=active,
                workers=workers,
                content_profile=content_profile,
                callbacks=callbacks,
                cancel_event=cancel_event,
            )
            merge_summary(part)

        # A CDN conversion failure is different: the raw download is already
        # available, so retry conversion directly. This deliberately bypasses
        # DownloadMode.REDOWNLOAD. Only missing/size-mismatched raw files fall back
        # to the normal CDN pipeline. Manual retry enables the master conversion
        # switch but still respects each user's per-type conversion toggles.
        base_dir = active.resolve_output_dir()
        for (file_filter, literal, content_profile), group in cdn_conversion_groups.items():
            if cancel_event is not None and cancel_event.is_set():
                aggregate.cancelled = True
                return aggregate

            conversion_settings = replace(
                active,
                enable_convert=True,
                asset_content_profile=content_profile,
            )
            ready_targets: list[tuple[str, AssetBundle | SoundFile | MovieFile, dict[str, Any]]] = []
            missing_targets: list[dict[str, Any]] = []

            for record in group:
                kind = str(record.get("kind", "") or "")
                task_key = retry_task_key(record)
                paired_download_retry = task_key in download_task_keys

                if kind not in {"asset_bundle", "sound", "movie"}:
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[RETRY] Unsupported CDN conversion kind '{kind}' remains queued.",
                    )
                    continue

                if not _conversion_enabled_for_kind(kind, conversion_settings):
                    _emit_log(
                        callbacks,
                        "info",
                        f"[RETRY] {record.get('name') or record.get('raw_path')}: "
                        "conversion remains pending because its per-type conversion option is disabled.",
                    )
                    continue

                # When the master conversion switch and this target's type are both
                # enabled, the paired download retry already runs conversion stage 2.
                if paired_download_retry and active.enable_convert:
                    continue

                raw_path = str(record.get("raw_path") or record.get("local_path") or "")
                if not raw_path:
                    _emit_log(
                        callbacks,
                        "warn",
                        "[RETRY] A CDN conversion record has no raw path; it remains queued.",
                    )
                    continue

                try:
                    _, built = _build_retry_target(
                        record,
                        base_dir=base_dir,
                        fallback_version=self.version,
                        allow_local_path_fallback=True,
                    )
                except (ValueError, KeyError, TypeError, OverflowError) as exc:
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[RETRY] Skipping unretryable CDN conversion record "
                        f"{record.get('name') or raw_path}: {exc}",
                    )
                    continue
                if not isinstance(built, (AssetBundle, SoundFile, MovieFile)):
                    continue
                item: AssetBundle | SoundFile | MovieFile = built
                size = max(0, int(getattr(item, "size", 0) or 0))

                try:
                    actual_size = item.path.stat().st_size if item.path.is_file() else 0
                    raw_is_current = actual_size > 0 and (size <= 0 or actual_size == size)
                except OSError:
                    raw_is_current = False

                if raw_is_current:
                    ready_targets.append((kind, item, record))
                elif paired_download_retry:
                    # The matching download stage has already attempted recovery.
                    # Do not start a second download or consume an unverified old file.
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[RETRY] {item.name}: raw file is still missing or does not match "
                        "the manifest size after the download retry; conversion remains queued.",
                    )
                    _emit_telemetry(
                        callbacks,
                        {
                            "kind": "proc_settled",
                            "target_id": item_canonical_telemetry_id(kind, item),
                            "outcome": "failed_download",
                            "name": item.name,
                        },
                    )
                else:
                    missing_targets.append(record)

            if missing_targets:
                bundles: list[AssetBundle] = []
                sounds: list[SoundFile] = []
                movies: list[MovieFile] = []
                for record in missing_targets:
                    try:
                        m_kind, m_item = _build_retry_target(
                            record,
                            base_dir=base_dir,
                            fallback_version=self.version,
                            allow_local_path_fallback=True,
                        )
                    except (ValueError, KeyError, TypeError, OverflowError):
                        continue
                    if m_kind == "asset_bundle" and isinstance(m_item, AssetBundle):
                        bundles.append(m_item)
                    elif m_kind == "sound" and isinstance(m_item, SoundFile):
                        sounds.append(m_item)
                    elif m_kind == "movie" and isinstance(m_item, MovieFile):
                        movies.append(m_item)

                if bundles or sounds or movies:
                    _emit_log(
                        callbacks,
                        "info",
                        f"[RETRY] {len(missing_targets)} conversion source file(s) are missing "
                        "or have the wrong size; recovering them through the CDN before conversion.",
                    )
                    workers = 1 if Config.disable_multiprocessing else max(1, active.max_workers)
                    part = self._run_pipeline(
                        bundles=bundles,
                        sounds=sounds,
                        movies=movies,
                        file_filter=file_filter,
                        literal=literal,
                        # This fallback exists because the raw file is missing or
                        # fails the manifest-size check. SKIP revalidates expected size;
                        # SKIP_ANY would incorrectly accept a non-empty stale file.
                        settings=replace(
                            conversion_settings,
                            download_mode=DownloadMode.SKIP.value,
                        ),
                        workers=workers,
                        content_profile=content_profile,
                        callbacks=callbacks,
                        cancel_event=cancel_event,
                    )
                    merge_summary(part)

            if not ready_targets:
                continue

            workers = _conversion_worker_count(conversion_settings, len(ready_targets))
            _emit_stage(
                callbacks,
                f"Retrying conversion for {len(ready_targets)} existing raw file(s) "
                f"({workers} process worker(s))...",
            )
            _emit_log(
                callbacks,
                "info",
                f"[RETRY] Conversion-only pass for {len(ready_targets)} CDN file(s); "
                "the existing raw files will not be downloaded again.",
            )
            jobs = [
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

            failed_records: list[dict[str, Any]] = []
            resolved_records: list[dict[str, Any]] = []
            completed = 0
            try:
                for index, result, error in _iter_worker_results(
                    _convert_target_worker,
                    jobs,
                    max_workers=workers,
                    cancel_event=cancel_event,
                ):
                    completed += 1
                    kind, item, original_record = ready_targets[index]
                    worker_errors: list[str] = []
                    if error is not None:
                        if _is_external_process_cancelled(error, ()):
                            aggregate.cancelled = True
                            _emit_telemetry(
                                callbacks,
                                {
                                    "kind": "proc_settled",
                                    "target_id": item_canonical_telemetry_id(kind, item),
                                    "outcome": "cancelled",
                                    "name": item.name,
                                },
                            )
                            continue
                        worker_errors.append(
                            f"Conversion worker failed for {item.name}: "
                            f"{type(error).__name__}: {error}"
                        )
                    else:
                        result = result or {}
                        raw_errors = [
                            str(value) for value in result.get("errors", ()) or ()
                        ]
                        if _is_external_process_cancelled(None, raw_errors):
                            aggregate.cancelled = True
                            for level, message in result.get("logs", ()) or ():
                                _emit_log(callbacks, level, message)
                            _emit_telemetry(
                                callbacks,
                                {
                                    "kind": "proc_settled",
                                    "target_id": item_canonical_telemetry_id(kind, item),
                                    "outcome": "cancelled",
                                    "name": item.name,
                                },
                            )
                            continue
                        aggregate.converted += int(result.get("converted", 0) or 0)
                        aggregate.skipped_convert += int(result.get("skipped", 0) or 0)
                        for level, message in result.get("logs", ()) or ():
                            _emit_log(callbacks, level, message)
                        worker_errors.extend(raw_errors)

                    if worker_errors:
                        aggregate.failed_converts += len(worker_errors)
                        aggregate.errors.extend(worker_errors)
                        for err_msg in worker_errors:
                            _emit_log(callbacks, "error", f"[CONV-FAIL] {err_msg}")
                        failed_records.append(
                            {**original_record, "failure_stage": "conversion", "error": "; ".join(worker_errors)}
                        )
                    else:
                        resolved_records.append(original_record)

                    _emit_telemetry(
                        callbacks,
                        {
                            "kind": "proc_settled",
                            "target_id": item_canonical_telemetry_id(kind, item),
                            "outcome": (
                                "failed_convert"
                                if worker_errors
                                else (
                                    "converted"
                                    if int((result or {}).get("converted", 0) or 0) > 0
                                    else "skipped_convert"
                                )
                            ),
                            "name": item.name,
                        },
                    )
                    _emit_progress(
                        callbacks,
                        "convert",
                        completed,
                        len(ready_targets),
                        item.name,
                        aggregate,
                    )
                    if completed % 25 == 0:
                        gc.collect()
            except KeyboardInterrupt:
                aggregate.cancelled = True
                _emit_log(callbacks, "warn", "[!] Conversion retry cancelled by user (Ctrl+C).")
            finally:
                Dataminer._save_failed_records(
                    failed_records,
                    resolved_records=resolved_records,
                )

            if cancel_event is not None and cancel_event.is_set():
                aggregate.cancelled = True
                _emit_log(
                    callbacks,
                    "warn",
                    "Conversion retry cancelled; unprocessed failed records were retained.",
                )
                return aggregate

        _emit_stage(callbacks, "Cancelled." if aggregate.cancelled else "Completed.")
        return aggregate

    @staticmethod
    def convert_local_files(
        paths: list[Path],
        *,
        file_filter: str = "",
        literal: bool = False,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> DatamineSummary:
        """Convert local raw assets offline using bounded parallel worker processes."""
        active = replace(settings or RuntimeSettings(), enable_convert=True)
        discovered = _discover_local_conversion_files(paths)

        summary = DatamineSummary(total_targets=len(discovered))
        if not discovered:
            _emit_log(
                callbacks,
                "warn",
                "No .unity3d, .awb, or .usm files were found in the selected location.",
            )
            return summary

        workers = _conversion_worker_count(active, len(discovered))
        _emit_stage(
            callbacks,
            f"Local Conversion ({len(discovered)} files · {workers} process worker(s))...",
        )
        _emit_log(
            callbacks,
            "info",
            f"Starting offline conversion for {len(discovered)} local files "
            f"(conversion workers={workers}; download workers are separate).",
        )

        jobs = [
            (
                (
                    "asset_bundle" if path.suffix.lower() == ".unity3d"
                    else "sound" if path.suffix.lower() == ".awb"
                    else "movie"
                ),
                str(path),
                str(path.parent),
                active,
                file_filter,
                literal,
                active.asset_content_profile,
            )
            for path in discovered
        ]
        _emit_telemetry(
            callbacks,
            {
                "kind": "batch_start",
                "dl_targets": [],
                "proc_ids": [
                    canonical_telemetry_target_id(
                        job[0], str(Path(job[1]).resolve()), "", "local"
                    )
                    for job in jobs
                    if _conversion_enabled_for_kind(job[0], active)
                ],
                "stage2_enabled": False,
            },
        )

        completed = 0
        local_failed_records: list[dict[str, Any]] = []
        resolved_local_records: list[dict[str, Any]] = []
        try:
            for index, result, error in _iter_worker_results(
                _convert_target_worker,
                jobs,
                max_workers=workers,
                cancel_event=cancel_event,
            ):
                completed += 1
                file_path = discovered[index]
                kind = jobs[index][0]
                worker_errors: list[str] = []
                if error is not None:
                    if _is_external_process_cancelled(error, ()):
                        summary.cancelled = True
                        _emit_telemetry(
                            callbacks,
                            {
                                "kind": "proc_settled",
                                "target_id": canonical_telemetry_target_id(
                                    kind, str(file_path.resolve()), "", "local"
                                ),
                                "outcome": "cancelled",
                                "name": file_path.name,
                            },
                        )
                        continue
                    worker_errors.append(
                        f"Conversion worker failed for {file_path.name}: "
                        f"{type(error).__name__}: {error}"
                    )
                else:
                    result = result or {}
                    raw_errors = [
                        str(value) for value in (result.get("errors") or ())
                    ]
                    if _is_external_process_cancelled(None, raw_errors):
                        summary.cancelled = True
                        for level, message in result.get("logs", ()) or ():
                            _emit_log(callbacks, level, message)
                        _emit_telemetry(
                            callbacks,
                            {
                                "kind": "proc_settled",
                                "target_id": canonical_telemetry_target_id(
                                    kind, str(file_path.resolve()), "", "local"
                                ),
                                "outcome": "cancelled",
                                "name": file_path.name,
                            },
                        )
                        continue
                    summary.converted += int(result["converted"])
                    summary.skipped_convert += int(result["skipped"])
                    for level, message in result["logs"]:
                        _emit_log(callbacks, level, message)
                    worker_errors.extend(raw_errors)

                if worker_errors:
                    summary.failed_converts += len(worker_errors)
                    summary.errors.extend(worker_errors)
                    for err_msg in worker_errors:
                        _emit_log(callbacks, "error", f"[CONV-FAIL] {err_msg}")

                if _conversion_enabled_for_kind(kind, active):
                    record = {
                        "source": "local",
                        "failure_stage": "conversion",
                        "kind": kind,
                        "raw_path": str(file_path.resolve()),
                        "local_path": str(file_path.resolve()),
                        "hash": "",
                        "size": file_path.stat().st_size if file_path.is_file() else 0,
                        "name": file_path.name,
                        "file_filter": file_filter,
                        "literal": literal,
                        "asset_content_profile": active.asset_content_profile,
                    }
                    if worker_errors:
                        local_failed_records.append({**record, "error": "; ".join(worker_errors)})
                    else:
                        resolved_local_records.append(record)

                _emit_telemetry(
                    callbacks,
                    {
                        "kind": "proc_settled",
                        "target_id": canonical_telemetry_target_id(
                            kind, str(file_path.resolve()), "", "local"
                        ),
                        "outcome": (
                            "failed_convert"
                            if worker_errors
                            else (
                                "converted"
                                if int(result.get("converted", 0) or 0) > 0
                                else "skipped_convert"
                            )
                        ),
                        "name": file_path.name,
                    },
                )
                _emit_progress(
                    callbacks, "convert", completed, len(discovered), file_path.name, summary
                )
                if completed % 25 == 0:
                    gc.collect()
        except KeyboardInterrupt:
            summary.cancelled = True
            _emit_log(callbacks, "warn", "[!] Conversion cancelled by user (Ctrl+C).")

        if cancel_event is not None and cancel_event.is_set():
            summary.cancelled = True
            _emit_log(callbacks, "warn", "Conversion cancelled; active files were allowed to finish safely.")

        Dataminer._save_failed_records(
            local_failed_records,
            resolved_records=resolved_local_records,
        )
        _emit_stage(callbacks, "Cancelled." if summary.cancelled else "Completed.")
        return summary

    def download_spine_dependencies(
        self,
        unit_id: int,
        *,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> DatamineSummary:
        """
        One-click helper that downloads & extracts all required Spine .cysp bundles
        (000000 base, common class motions, and unit variants) for a given 6-digit unit_id.
        """
        base = settings or self._settings
        spine_settings = replace(
            base,
            enable_convert=True,
            convert_text=False,
            convert_spine=True,
            convert_images=False,
            convert_storydata=False,
            convert_audio=False,
            convert_video=False,
            asset_content_profile=BundleContentProfile.SPINE_ONLY.value,
            skip_unindexed_content_bundles=False,
        )
        prefix = str(unit_id // 100)
        bundle_regex = rf"(?:000000|common|{prefix}[0-9]{{2}})"
        _emit_log(
            callbacks,
            "info",
            f"Downloading Spine .cysp dependencies for Unit {unit_id} (pattern: {bundle_regex})...",
        )
        return self.datamine(
            manifest_filter="spine",
            assetbundle_filter=bundle_regex,
            file_filter="cysp",
            literal=False,
            settings=spine_settings,
            callbacks=callbacks,
            cancel_event=cancel_event,
        )

    def _index_asset_inventory_only(
        self,
        ready_targets: list[tuple[str, AssetBundle | SoundFile | MovieFile]],
        newly_downloaded_bundles: set[str],
        *,
        settings: RuntimeSettings,
        callbacks: DatamineCallbacks | None,
        cancel_event: threading.Event | None,
        summary: DatamineSummary,
    ) -> None:
        """Index explicitly selected metadata bundles without applying content filters."""
        bundles = [
            item
            for kind, item in ready_targets
            if kind == "asset_bundle" and isinstance(item, AssetBundle)
        ]
        if not bundles:
            return

        try:
            inventory = AssetInventory(
                settings.resolve_output_dir() / INVENTORY_FILENAME
            )
        except Exception as exc:
            summary.asset_inventory_failures += len(bundles)
            _emit_log(
                callbacks,
                "warn",
                "[ASSET INVENTORY] Could not open the local object inventory; "
                f"selected metadata bundles remain downloaded but unindexed: {type(exc).__name__}: {exc}",
            )
            return

        scan_targets: list[AssetBundle] = []
        scan_integrity_by_identity: dict[str, tuple[int, str, str]] = {}
        meta_tt_path = str(getattr(settings, "typetree_path", "") or "").strip()
        meta_tt_provider = load_typetree_provider(meta_tt_path, strict=False)
        for warn in meta_tt_provider.warnings:
            _emit_log(callbacks, "warn", f"[TYPETREE] {warn}")
        meta_tt_fp = meta_tt_provider.typetree_fingerprint
        for bundle in bundles:
            local_integrity = None
            if bundle.path.is_file():
                try:
                    local_integrity = _local_file_integrity(
                        bundle.path,
                        expected_size=bundle.size,
                        manifest_content_md5=bundle.content_md5,
                    )
                except (OSError, RuntimeError, ValueError):
                    local_integrity = None
            local_sha256 = local_integrity[2] if local_integrity is not None else ""
            identity = _bundle_identity(bundle)
            if (
                local_integrity is not None
                and local_integrity[0] > 0
                and local_integrity[2]
            ):
                scan_integrity_by_identity[identity] = local_integrity
            try:
                already_indexed = inventory.contains_bundle(
                    truth_version=bundle.truth_version or getattr(self, "_version", 0),
                    manifest_name=bundle.manifest_name,
                    raw_path=bundle.raw_path,
                    pool_token=bundle.hash,
                    manifest_content_md5=bundle.content_md5,
                    local_sha256=local_sha256,
                    expected_size=bundle.size,
                )
            except Exception as exc:
                summary.asset_inventory_failures += 1
                _emit_log(
                    callbacks,
                    "warn",
                    f"[ASSET INVENTORY] Could not check {bundle.name}: {type(exc).__name__}: {exc}",
                )
                continue
            text_scan_current = False
            if already_indexed:
                try:
                    text_scan_current = inventory.has_current_text_scan(
                        truth_version=bundle.truth_version or getattr(self, "_version", 0),
                        manifest_name=bundle.manifest_name,
                        raw_path=bundle.raw_path,
                        pool_token=bundle.hash,
                        manifest_content_md5=bundle.content_md5,
                        local_sha256=local_sha256,
                        expected_size=bundle.size,
                        typetree_fingerprint=meta_tt_fp,
                    )
                except Exception as exc:
                    summary.asset_inventory_failures += 1
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[ASSET INVENTORY] Could not check text scan version for "
                        f"{bundle.name}: {type(exc).__name__}: {exc}",
                    )
                    continue
            if already_indexed and text_scan_current:
                continue

            # A selected bundle is eligible only when its exact local bytes
            # have a stable, verified digest. Newly downloaded status alone is
            # not proof that the file still exists or remained unchanged.
            local_is_current = (
                identity in scan_integrity_by_identity
                and scan_integrity_by_identity[identity][0] > 0
            )

            if local_is_current:
                scan_targets.append(bundle)
            else:
                summary.asset_inventory_failures += 1
                _emit_log(
                    callbacks,
                    "warn",
                    f"[ASSET INVENTORY] Cannot safely inspect {bundle.name}: the local file is "
                    "missing or its size differs from the selected manifest entry. "
                    "The download result is retained; use Redownload to refresh it.",
                )

        if not scan_targets:
            return

        scan_workers = _bundle_inspection_worker_count(settings, len(scan_targets))
        _emit_stage(
            callbacks,
            f"Indexing {len(scan_targets)} selected metadata bundle(s) "
            f"({scan_workers} process worker(s))...",
        )
        scan_jobs = [
            (
                str(bundle.path),
                str(bundle.base_dir),
                bundle.raw_path,
                bundle.hash,
                bundle.size,
                bundle.manifest_name,
                bundle.truth_version or getattr(self, "_version", 0),
                meta_tt_path,
            )
            for bundle in scan_targets
        ]

        completed = 0
        for index, result, error in _iter_worker_results(
            _inspect_bundle_content_worker,
            scan_jobs,
            max_workers=scan_workers,
            cancel_event=cancel_event,
        ):
            completed += 1
            bundle = scan_targets[index]
            if cancel_event is not None and cancel_event.is_set():
                summary.cancelled = True
                _emit_stage(callbacks, "Metadata bundle indexing cancelled by user.")
                return
            if error is not None:
                summary.asset_inventory_failures += 1
                _emit_log(
                    callbacks,
                    "warn",
                    f"[ASSET INVENTORY] Could not inspect {bundle.name}: "
                    f"{type(error).__name__}: {error}",
                )
            else:
                _content_summary, object_records = result
                try:
                    before_integrity = scan_integrity_by_identity.get(
                        _bundle_identity(bundle)
                    )
                    after_integrity = _local_file_integrity(
                        bundle.path,
                        expected_size=bundle.size,
                        manifest_content_md5=bundle.content_md5,
                    )
                    if before_integrity is None or after_integrity != before_integrity:
                        raise RuntimeError(
                            "Local bundle changed while metadata inventory inspection was running."
                        )
                    object_count = inventory.index_bundle(
                        truth_version=bundle.truth_version or getattr(self, "_version", 0),
                        manifest_name=bundle.manifest_name,
                        raw_path=bundle.raw_path,
                        original_name=bundle.original_name,
                        pool_token=bundle.hash,
                        manifest_content_md5=bundle.content_md5,
                        expected_size=bundle.size,
                        local_path=bundle.path,
                        objects=object_records,
                        expected_local_sha256=before_integrity[2],
                        text_scan_status=_content_summary.scan_status,
                        text_bounds_profile="preview",
                        typetree_fingerprint=meta_tt_fp,
                    )
                    summary.asset_inventory_indexed_bundles += 1
                    summary.asset_inventory_indexed_objects += object_count
                    _emit_log(
                        callbacks,
                        "info",
                        f"[ASSET INVENTORY] Indexed {object_count} Unity object(s) "
                        f"from metadata-selected bundle {bundle.name}.",
                    )
                except Exception as exc:
                    summary.asset_inventory_failures += 1
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[ASSET INVENTORY] Could not save {bundle.name}: "
                        f"{type(exc).__name__}: {exc}",
                    )
            _emit_progress(
                callbacks,
                "asset_inventory",
                completed,
                len(scan_targets),
                bundle.name,
                summary,
            )

    def _run_pipeline(
        self,
        *,
        bundles: list[AssetBundle],
        sounds: list[SoundFile],
        movies: list[MovieFile],
        file_filter: str,
        literal: bool,
        settings: RuntimeSettings,
        workers: int,
        cdb_files: list[CdbFile] | None = None,
        excluded_targets: int = 0,
        content_profile: str = BundleContentProfile.ALL.value,
        prefiltered_bundles: int = 0,
        unknown_content_skipped: int = 0,
        content_scan_failures: int = 0,
        indexed_local_bundles: int = 0,
        index_asset_inventory: bool = False,
        target_identities: Mapping[int, _ResolvedTarget] | None = None,
        callbacks: DatamineCallbacks | None = None,
        delete_raw_after_convert: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> DatamineSummary:
        cdb_files = list(cdb_files or ())
        summary = DatamineSummary(
            total_targets=len(bundles) + len(cdb_files) + len(sounds) + len(movies),
            excluded_targets=excluded_targets,
            content_filtered_bundles=prefiltered_bundles,
            unknown_content_skipped=unknown_content_skipped,
            content_scan_failures=content_scan_failures,
            content_indexed_bundles=indexed_local_bundles,
        )
        if summary.total_targets == 0:
            _emit_log(callbacks, "warn", "No files matched the selected filter.")
            return summary

        targets: list[tuple[str, AssetBundle | CdbFile | SoundFile | MovieFile]] = (
            [("asset_bundle", b) for b in bundles]
            + [("cdb", item) for item in cdb_files]
            + [("sound", s) for s in sounds]
            + [("movie", m) for m in movies]
        )
        if target_identities:
            # Distinct manifest rows must never race to replace the same raw file.
            destinations: set[Path] = set()
            for _, item in targets:
                path = Path(item.path)
                if path in destinations:
                    raise ValueError(
                        f"Multiple CDN entries resolve to '{path}'. "
                        "Select one entry per output path and retry."
                    )
                destinations.add(path)

        effective_cancel_event = (
            cancel_event if cancel_event is not None else threading.Event()
        )
        download_workers = max(1, min(MAX_DOWNLOAD_WORKERS, int(workers)))
        bundle_task_count = max(1, len(bundles))
        inspect_workers = _bundle_inspection_worker_count(settings, bundle_task_count)
        convert_task_count = max(1, len(bundles) + len(sounds) + len(movies))
        convert_workers = _conversion_worker_count(settings, convert_task_count)

        content_filtering_active = content_profile != BundleContentProfile.ALL.value
        output_dir = settings.resolve_output_dir()

        content_index: BundleContentIndex | None = (
            BundleContentIndex(output_dir / ".kyouka_bundle_index.json")
            if content_filtering_active and bundles
            else None
        )
        inventory: AssetInventory | None = None
        if bundles and (content_filtering_active or index_asset_inventory):
            try:
                inventory = AssetInventory(output_dir / INVENTORY_FILENAME)
            except Exception as inventory_exc:
                inventory_open_error = (
                    f"{type(inventory_exc).__name__}: {inventory_exc}"
                )
                if not content_filtering_active and index_asset_inventory:
                    summary.asset_inventory_failures += len(bundles)
                    _emit_log(
                        callbacks,
                        "warn",
                        "[ASSET INVENTORY] Could not open the local object inventory; "
                        f"selected metadata bundles remain downloaded but unindexed: "
                        f"{inventory_open_error}",
                    )
                else:
                    _emit_log(
                        callbacks,
                        "warn",
                        "[ASSET INVENTORY] Could not open the local object inventory; "
                        f"content filtering will continue without it: {inventory_open_error}",
                    )

        needs_stage2 = bool(
            bundles and (content_filtering_active or (index_asset_inventory and inventory is not None))
        )
        pipeline_tt_fp = ""
        if needs_stage2:
            pipeline_tt_path = str(getattr(settings, "typetree_path", "") or "").strip()
            pipeline_tt_provider = load_typetree_provider(pipeline_tt_path, strict=False)
            for warn in pipeline_tt_provider.warnings:
                _emit_log(callbacks, "warn", f"[TYPETREE] {warn}")
            pipeline_tt_fp = pipeline_tt_provider.typetree_fingerprint

        cleanup = None
        if (
            delete_raw_after_convert is True and settings.enable_convert
            and not cdb_files and target_identities is None
            and not content_scan_failures
            and (not content_filtering_active or inventory is not None)
        ):
            cleanup = RawCleanup(output_dir, targets)

        download_inflight_cap = max(download_workers, download_workers * 2)
        inspect_inflight_cap = max(2, inspect_workers * 2)
        inspect_queue_cap = max(4, inspect_workers * 2)
        convert_inflight_cap = max(2, convert_workers * 2)
        convert_queue_cap = max(4, convert_workers * 2)

        dl = RobustDownloader(
            settings,
            cancel_event=effective_cancel_event,
            on_log=callbacks.on_log if callbacks else None,
            telemetry=getattr(callbacks, "transfer_mailbox", None),
        )
        _emit_telemetry(
            callbacks,
            {
                "kind": "batch_start",
                "dl_targets": [
                    (
                        item_canonical_telemetry_id(k, it),
                        max(0, int(getattr(it, "size", 0) or 0)),
                    )
                    for k, it in targets
                ],
                "proc_ids": compute_proc_eligible(
                    targets, settings=settings, needs_stage2=needs_stage2
                ),
                "stage2_enabled": needs_stage2,
            },
        )

        cdb_attempt_records: list[tuple[CdbFile, str, str, str]] = []
        cdb_satisfied_keys: list[tuple[str, str, str]] = []
        scan_failed_item_ids: set[int] = set()
        newly_downloaded_bundles: set[str] = set()

        def _record_target(kind: str, item: Any, *, excluded: bool = False) -> None:
            if not excluded and id(item) in scan_failed_item_ids:
                return
            resolved = target_identities.get(id(item)) if target_identities else None
            key = resolved.delta_key if resolved else _target_identity_key(kind, item)
            if excluded:
                summary.excluded_target_keys.append(key)
                if resolved:
                    summary.excluded_queue_identities.extend(resolved.queue_identities)
            else:
                summary.satisfied_target_keys.append(key)
                if resolved:
                    summary.satisfied_queue_identities.extend(resolved.queue_identities)

        pending_failed_records: list[dict[str, Any]] = []
        pending_resolved_records: list[dict[str, Any]] = []
        ready_targets_sink: list[tuple[str, AssetBundle | SoundFile | MovieFile]] = []

        inspect_queue: deque[dict[str, Any]] = deque()
        convert_queue: deque[tuple[str, AssetBundle | SoundFile | MovieFile]] = deque()

        download_in_flight: dict[Any, tuple[str, AssetBundle | CdbFile | SoundFile | MovieFile]] = {}
        inspect_in_flight: dict[Any, dict[str, Any]] = {}
        convert_in_flight: dict[Any, tuple[str, AssetBundle | SoundFile | MovieFile]] = {}

        download_done = 0
        inspect_discovered_total = 0
        inspect_done = 0
        convert_scheduled_total = 0
        convert_done = 0
        content_stores_since_save = 0
        cancelled = False
        inspect_pool_broken = False
        inspect_broken_reason = ""
        convert_pool_broken = False
        convert_broken_reason = ""

        use_patched_iter = _iter_worker_results is not _DEFAULT_ITER_WORKER_RESULTS
        download_pool = ThreadPoolExecutor(max_workers=download_workers)
        inspect_pool = _StreamingStagePool(
            _inspect_bundle_content_worker,
            max_workers=inspect_workers,
            cancel_event=effective_cancel_event,
            pass_cancel_event=True,
        )
        convert_pool = _StreamingStagePool(
            _convert_target_worker,
            max_workers=convert_workers,
            cancel_event=effective_cancel_event,
            pass_cancel_event=True,
        )

        _emit_stage(
            callbacks,
            f"Streaming Pipeline: {summary.total_targets} target(s) "
            f"(DL={download_workers}, Inspect={inspect_workers if needs_stage2 else 0}, "
            f"Conv={convert_workers if settings.enable_convert else 0})...",
        )
        _emit_log(
            callbacks,
            "info",
            f"[Pipeline] Streaming {summary.total_targets} target(s) "
            f"(mode={settings.mode.value}, dl_workers={download_workers}, "
            f"inspect_workers={inspect_workers if needs_stage2 else 0}, "
            f"convert_workers={convert_workers if settings.enable_convert else 0})...",
        )

        def _flush_failed_records(*, force: bool = False) -> None:
            if not pending_failed_records and not pending_resolved_records:
                return
            if (
                not force
                and (len(pending_failed_records) + len(pending_resolved_records)) < 25
            ):
                return
            self._save_failed_records(
                list(pending_failed_records),
                resolved_records=list(pending_resolved_records),
            )
            pending_failed_records.clear()
            pending_resolved_records.clear()

        def _download_item(
            kind: str, item: AssetBundle | CdbFile | SoundFile | MovieFile
        ) -> tuple[str, AssetBundle | CdbFile | SoundFile | MovieFile, str, str]:
            try:
                item_mode = settings.mode
                if kind == "cdb" and item_mode == DownloadMode.SKIP_ANY:
                    # CDB acquisition never permits the explicit cache-integrity bypass.
                    item_mode = DownloadMode.SKIP
                if isinstance(item, AbstractManifestFile) and _download_accepts_target_id(
                    item.download
                ):
                    status = item.download(
                        downloader=dl,
                        mode=item_mode,
                        quiet=True,
                        target_id=item_canonical_telemetry_id(kind, item),
                    )
                else:
                    status = item.download(downloader=dl, mode=item_mode, quiet=True)
                return kind, item, status, ""
            except DownloadCancelledError as exc:
                return kind, item, "cancelled", str(exc)
            except Exception as exc:
                return kind, item, "failed", f"{type(exc).__name__}: {exc}"

        def _record_conversion_failure(
            kind: str,
            item: AssetBundle | SoundFile | MovieFile,
            err_msg: str,
        ) -> None:
            nonlocal convert_done
            if _conversion_enabled_for_kind(kind, settings):
                summary.failed_converts += 1
                summary.errors.append(err_msg)
                _emit_log(callbacks, "error", f"  [CONV-FAIL] {err_msg}")
                pending_failed_records.append(
                    _failed_record_for_target(
                        kind,
                        item,
                        failure_stage="conversion",
                        error=err_msg,
                        file_filter=file_filter,
                        literal=literal,
                        content_profile=content_profile,
                    )
                )
            else:
                summary.skipped_convert += 1
                _record_target(kind, item)
            convert_done += 1
            _emit_telemetry(
                callbacks,
                {
                    "kind": "proc_settled",
                    "target_id": item_canonical_telemetry_id(kind, item),
                    "outcome": (
                        "failed_convert"
                        if _conversion_enabled_for_kind(kind, settings)
                        else "skipped_convert"
                    ),
                    "name": item.name,
                },
            )
            _emit_progress(
                callbacks,
                "convert",
                convert_done,
                max(convert_done, convert_scheduled_total),
                item.name,
                summary,
            )

        def _enqueue_conversion(
            kind: str, item: AssetBundle | SoundFile | MovieFile
        ) -> None:
            nonlocal convert_scheduled_total
            if cancelled:
                return
            if not settings.enable_convert:
                _record_target(kind, item)
                if kind == "asset_bundle" and (needs_stage2 or index_asset_inventory):
                    _emit_telemetry(
                        callbacks,
                        {
                            "kind": "proc_settled",
                            "target_id": item_canonical_telemetry_id(kind, item),
                            "outcome": (
                                "skipped_convert" if needs_stage2 else "inventory_failed"
                            ),
                            "name": item.name,
                        },
                    )
                return
            convert_scheduled_total += 1
            if convert_pool_broken:
                _record_conversion_failure(
                    kind,
                    item,
                    f"Conversion worker pool crashed for {item.name}: {convert_broken_reason}",
                )
                return
            convert_queue.append((kind, item))

        def _apply_profile_and_route(
            item: AssetBundle,
            content: BundleContentSummary,
            *,
            after_integrity: tuple[int, str, str] | None,
            was_downloaded_now: bool,
        ) -> None:
            if not content_filtering_active:
                _enqueue_conversion("asset_bundle", item)
                return

            if content.matches(content_profile):
                if content.unparsed_script_objects:
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[CONTENT INDEX] {item.name} contains "
                        f"{content.unparsed_script_objects} MonoBehaviour/"
                        "ScriptableObject object(s). Raw bundle is retained; "
                        "those objects are not parsed yet.",
                    )
                _enqueue_conversion("asset_bundle", item)
                return

            if was_downloaded_now:
                try:
                    current_integrity = _local_file_integrity(
                        item.path,
                        expected_size=item.size,
                        manifest_content_md5=item.content_md5,
                    )
                    if (
                        not current_integrity[2]
                        or (
                            after_integrity is not None
                            and current_integrity != after_integrity
                        )
                    ):
                        raise RuntimeError(
                            "The downloaded file no longer matches the bytes that were classified."
                        )
                    item.path.unlink(missing_ok=True)
                except Exception as exc:
                    summary.content_scan_failures += 1
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[CONTENT INDEX] Cannot safely remove non-matching bundle "
                        f"{item.name}; retaining the raw file: {exc}",
                    )
                    _emit_telemetry(
                        callbacks,
                        {
                            "kind": "proc_settled",
                            "target_id": item_canonical_telemetry_id("asset_bundle", item),
                            "outcome": "content_filtered",
                            "name": item.name,
                        },
                    )
                    return

            summary.content_filtered_bundles += 1
            _record_target("asset_bundle", item, excluded=True)
            _emit_telemetry(
                callbacks,
                {
                    "kind": "proc_settled",
                    "target_id": item_canonical_telemetry_id("asset_bundle", item),
                    "outcome": "content_filtered",
                    "name": item.name,
                },
            )
            _emit_log(
                callbacks,
                "info",
                f"[CONTENT INDEX] {item.name}: no objects for profile "
                f"'{content_profile}'; "
                f"{'new download removed' if was_downloaded_now else 'existing local file kept'}.",
            )

        def _emit_inspect_progress(item_name: str) -> None:
            if inspect_discovered_total <= 0:
                return
            stage_name = "content_index" if content_filtering_active else "asset_inventory"
            _emit_progress(
                callbacks,
                stage_name,
                inspect_done,
                inspect_discovered_total,
                item_name,
                summary,
            )

        def _route_bundle_stage2(item: AssetBundle, *, was_downloaded_now: bool) -> None:
            nonlocal inspect_discovered_total, inspect_done
            if index_asset_inventory and inventory is None:
                scan_failed_item_ids.add(id(item))
            if not needs_stage2:
                _enqueue_conversion("asset_bundle", item)
                return

            local_integrity = None
            if item.path.is_file():
                try:
                    local_integrity = _local_file_integrity(
                        item.path,
                        expected_size=item.size,
                        manifest_content_md5="",
                    )
                except (OSError, RuntimeError, ValueError):
                    local_integrity = None
            local_sha256 = local_integrity[2] if local_integrity is not None else ""

            cached_content = (
                content_index.lookup(
                    item.hash,
                    item.size,
                    item.raw_path,
                    manifest_content_md5=item.content_md5,
                    local_sha256=local_sha256,
                    typetree_fingerprint=pipeline_tt_fp,
                )
                if content_index is not None
                else None
            )
            content_missing = content_index is not None and cached_content is None

            inventory_missing = False
            if inventory is not None:
                try:
                    already_indexed = inventory.contains_bundle(
                        truth_version=item.truth_version or self.version,
                        manifest_name=item.manifest_name,
                        raw_path=item.raw_path,
                        pool_token=item.hash,
                        manifest_content_md5=item.content_md5,
                        local_sha256=local_sha256,
                        expected_size=item.size,
                    )
                    text_scan_current = (
                        inventory.has_current_text_scan(
                            truth_version=item.truth_version or self.version,
                            manifest_name=item.manifest_name,
                            raw_path=item.raw_path,
                            pool_token=item.hash,
                            manifest_content_md5=item.content_md5,
                            local_sha256=local_sha256,
                            expected_size=item.size,
                            typetree_fingerprint=pipeline_tt_fp,
                        )
                        if already_indexed
                        else False
                    )
                    inventory_missing = not (already_indexed and text_scan_current)
                except Exception as exc:
                    summary.asset_inventory_failures += 1
                    scan_failed_item_ids.add(id(item))
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[ASSET INVENTORY] Could not check {item.name}: "
                        f"{type(exc).__name__}: {exc}",
                    )
                    inventory_missing = False

            if not content_missing and not inventory_missing:
                if content_filtering_active and cached_content is not None:
                    _apply_profile_and_route(
                        item,
                        cached_content,
                        after_integrity=local_integrity,
                        was_downloaded_now=was_downloaded_now,
                    )
                else:
                    _enqueue_conversion("asset_bundle", item)
                return

            try:
                before_integrity = _local_file_integrity(
                    item.path,
                    expected_size=item.size,
                    manifest_content_md5=item.content_md5,
                )
            except (OSError, RuntimeError, ValueError):
                before_integrity = None

            safe_to_scan = (
                before_integrity is not None
                and bool(before_integrity[2])
                and (local_integrity is None or local_integrity == before_integrity)
            )
            if not safe_to_scan:
                scan_failed_item_ids.add(id(item))
                if content_filtering_active:
                    summary.content_scan_failures += 1
                    if inventory is None or inventory_missing:
                        summary.asset_inventory_failures += 1
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[CONTENT INDEX] Cannot safely inspect {item.name}: the local file "
                        "is absent or does not match the current manifest integrity. Keeping it "
                        "without indexing; use Skip or Redownload to refresh it.",
                    )
                else:
                    summary.asset_inventory_failures += 1
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[ASSET INVENTORY] Cannot safely inspect {item.name}: the local file is "
                        "missing or its size differs from the selected manifest entry. "
                        "The download result is retained; use Redownload to refresh it.",
                    )
                _enqueue_conversion("asset_bundle", item)
                return

            inspect_discovered_total += 1
            if inspect_pool_broken:
                inspect_done += 1
                scan_failed_item_ids.add(id(item))
                if content_filtering_active:
                    summary.content_scan_failures += 1
                if inventory is None or inventory_missing:
                    summary.asset_inventory_failures += 1
                _emit_log(
                    callbacks,
                    "warn",
                    f"[CONTENT INDEX] Inspection worker pool unavailable for {item.name}; "
                    f"keeping the raw bundle: {inspect_broken_reason}",
                )
                _emit_inspect_progress(item.name)
                _enqueue_conversion("asset_bundle", item)
                return

            inspect_queue.append(
                {
                    "item": item,
                    "before_integrity": before_integrity,
                    "inventory_missing": inventory_missing,
                    "was_downloaded_now": was_downloaded_now,
                    "cached_before": cached_content,
                }
            )

        def _handle_broken_inspect_pool(
            exc: BaseException,
            failed_task: dict[str, Any] | None = None,
        ) -> None:
            nonlocal inspect_pool_broken, inspect_broken_reason, inspect_done
            if not inspect_pool_broken:
                inspect_pool_broken = True
                inspect_broken_reason = f"{type(exc).__name__}: {exc}"

            tasks_to_recover: list[dict[str, Any]] = []
            if failed_task is not None:
                tasks_to_recover.append(failed_task)

            for fut, pending_task in list(inspect_in_flight.items()):
                if fut.cancel():
                    inspect_in_flight.pop(fut, None)
                    tasks_to_recover.append(pending_task)

            while inspect_queue:
                tasks_to_recover.append(inspect_queue.popleft())

            for task in tasks_to_recover:
                bundle = task["item"]
                inspect_done += 1
                scan_failed_item_ids.add(id(bundle))
                if content_filtering_active:
                    summary.content_scan_failures += 1
                if inventory is None or task["inventory_missing"]:
                    summary.asset_inventory_failures += 1
                _emit_log(
                    callbacks,
                    "warn",
                    f"[CONTENT INDEX] Inspection worker crashed for {bundle.name}; "
                    f"keeping the raw bundle: {inspect_broken_reason}",
                )
                _emit_inspect_progress(bundle.name)
                _enqueue_conversion("asset_bundle", bundle)

        def _handle_broken_convert_pool(
            exc: BaseException,
            failed_target: tuple[str, AssetBundle | SoundFile | MovieFile] | None = None,
        ) -> None:
            nonlocal convert_pool_broken, convert_broken_reason
            if not convert_pool_broken:
                convert_pool_broken = True
                convert_broken_reason = f"{type(exc).__name__}: {exc}"

            if failed_target is not None:
                fk, fi = failed_target
                _record_conversion_failure(
                    fk,
                    fi,
                    f"Conversion worker failed for {fi.name}: {convert_broken_reason}",
                )

            for fut, (fk, fi) in list(convert_in_flight.items()):
                if fut.cancel():
                    convert_in_flight.pop(fut, None)
                    _record_conversion_failure(
                        fk,
                        fi,
                        f"Conversion worker pool crashed for {fi.name}: {convert_broken_reason}",
                    )

            while convert_queue:
                qk, qi = convert_queue.popleft()
                _record_conversion_failure(
                    qk,
                    qi,
                    f"Conversion worker pool crashed for {qi.name}: {convert_broken_reason}",
                )

        def _process_inspection_result(
            task: dict[str, Any],
            result: Any,
            error: BaseException | None,
        ) -> None:
            nonlocal inspect_done, content_stores_since_save
            item: AssetBundle = task["item"]
            before_integrity: tuple[int, str, str] = task["before_integrity"]
            inventory_missing: bool = task["inventory_missing"]
            was_downloaded_now: bool = task["was_downloaded_now"]
            cached_before: BundleContentSummary | None = task["cached_before"]

            if cancelled:
                if isinstance(result, tuple) and len(result) == 2:
                    _cs, obj_records = result
                    del obj_records
                return

            if error is not None:
                if isinstance(error, BrokenProcessPool):
                    _handle_broken_inspect_pool(error, task)
                    return
                if effective_cancel_event.is_set() and (
                    isinstance(error, ExternalProcessCancelledError)
                    or "ExternalProcessCancelledError" in f"{type(error).__name__}: {error}"
                ):
                    return
                inspect_done += 1
                scan_failed_item_ids.add(id(item))
                if content_filtering_active:
                    summary.content_scan_failures += 1
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[CONTENT INDEX] Could not inspect {item.name}; "
                        f"keeping the raw bundle rather than excluding it: "
                        f"{type(error).__name__}: {error}",
                    )
                else:
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[ASSET INVENTORY] Could not inspect {item.name}: "
                        f"{type(error).__name__}: {error}",
                    )
                if inventory is None or inventory_missing:
                    summary.asset_inventory_failures += 1
                _emit_inspect_progress(item.name)
                _enqueue_conversion("asset_bundle", item)
                return

            content_summary, object_records = result
            try:
                after_integrity = _local_file_integrity(
                    item.path,
                    expected_size=item.size,
                    manifest_content_md5=item.content_md5,
                )
                if after_integrity != before_integrity:
                    raise RuntimeError(
                        "Local bundle changed while content inspection was running."
                    )
                if inventory is not None and inventory_missing:
                    object_count = inventory.index_bundle(
                        truth_version=item.truth_version or self.version,
                        manifest_name=item.manifest_name,
                        raw_path=item.raw_path,
                        original_name=item.original_name,
                        pool_token=item.hash,
                        manifest_content_md5=item.content_md5,
                        expected_size=item.size,
                        local_path=item.path,
                        objects=object_records,
                        expected_local_sha256=after_integrity[2],
                        text_scan_status=content_summary.scan_status,
                        text_bounds_profile="preview",
                        typetree_fingerprint=pipeline_tt_fp,
                    )
                    summary.asset_inventory_indexed_bundles += 1
                    summary.asset_inventory_indexed_objects += object_count
                    _emit_log(
                        callbacks,
                        "info",
                        f"[ASSET INVENTORY] Indexed {object_count} Unity object(s) "
                        f"from {item.name}.",
                    )
                elif content_filtering_active and inventory is None:
                    summary.asset_inventory_failures += 1
            except Exception as integrity_exc:
                inspect_done += 1
                scan_failed_item_ids.add(id(item))
                if content_filtering_active:
                    summary.content_scan_failures += 1
                if inventory is not None and inventory_missing:
                    summary.asset_inventory_failures += 1
                _emit_log(
                    callbacks,
                    "warn",
                    f"[CONTENT INDEX] Could not validate inspected bundle "
                    f"{item.name}; keeping the raw file: {integrity_exc}",
                )
                _emit_inspect_progress(item.name)
                _enqueue_conversion("asset_bundle", item)
                return
            finally:
                del object_records

            if content_index is not None:
                content_index.store(
                    item.hash,
                    item.size,
                    item.raw_path,
                    item.name,
                    content_summary,
                    manifest_content_md5=item.content_md5,
                    local_sha256=after_integrity[2],
                    typetree_fingerprint=pipeline_tt_fp,
                    persist=False,
                )
                if cached_before is None:
                    summary.content_indexed_bundles += 1
                content_stores_since_save += 1
                if content_stores_since_save >= 25 and content_index.dirty:
                    try:
                        content_index.save()
                        content_stores_since_save = 0
                    except OSError as exc:
                        summary.content_scan_failures += 1
                        _emit_log(
                            callbacks,
                            "warn",
                            f"[CONTENT INDEX] Could not save the local bundle index: {exc}",
                        )

            inspect_done += 1
            _emit_inspect_progress(item.name)
            _apply_profile_and_route(
                item,
                content_summary,
                after_integrity=after_integrity,
                was_downloaded_now=was_downloaded_now,
            )

        def _process_conversion_result(
            kind: str,
            item: AssetBundle | SoundFile | MovieFile,
            result: Any,
            error: BaseException | None,
        ) -> None:
            nonlocal convert_done, cancelled
            if error is not None:
                if isinstance(error, BrokenProcessPool):
                    _handle_broken_convert_pool(error, (kind, item))
                    return
                if _is_external_process_cancelled(error, ()):
                    cancelled = True
                    summary.cancelled = True
                    _emit_telemetry(
                        callbacks,
                        {
                            "kind": "proc_settled",
                            "target_id": item_canonical_telemetry_id(kind, item),
                            "outcome": "cancelled",
                            "name": item.name,
                        },
                    )
                    return
                _record_conversion_failure(
                    kind,
                    item,
                    f"Conversion worker failed for {item.name}: "
                    f"{type(error).__name__}: {error}",
                )
                return

            result = result or {}
            worker_errors = [
                str(value) for value in (result.get("errors", ()) or ())
            ]
            if _is_external_process_cancelled(None, worker_errors):
                cancelled = True
                summary.cancelled = True
                for level, message in result.get("logs", ()) or ():
                    _emit_log(callbacks, level, message)
                _emit_telemetry(
                    callbacks,
                    {
                        "kind": "proc_settled",
                        "target_id": item_canonical_telemetry_id(kind, item),
                        "outcome": "cancelled",
                        "name": item.name,
                    },
                )
                return

            convert_done += 1
            summary.converted += int(result.get("converted", 0) or 0)
            summary.skipped_convert += int(result.get("skipped", 0) or 0)
            for level, message in result.get("logs", ()) or ():
                _emit_log(callbacks, level, message)

            if worker_errors:
                summary.failed_converts += len(worker_errors)
                summary.errors.extend(worker_errors)
                for err_msg in worker_errors:
                    _emit_log(callbacks, "error", f"  [CONV-FAIL] {err_msg}")
                pending_failed_records.append(
                    _failed_record_for_target(
                        kind,
                        item,
                        failure_stage="conversion",
                        error="; ".join(worker_errors),
                        file_filter=file_filter,
                        literal=literal,
                        content_profile=content_profile,
                    )
                )
            elif _conversion_enabled_for_kind(kind, settings):
                pending_resolved_records.append(
                    _failed_record_for_target(
                        kind,
                        item,
                        failure_stage="conversion",
                        error="",
                        file_filter=file_filter,
                        literal=literal,
                        content_profile=content_profile,
                    )
                )
            if not worker_errors:
                if cleanup is not None:
                    cleanup.converted(item, result)
                _record_target(kind, item)

            _emit_telemetry(
                callbacks,
                {
                    "kind": "proc_settled",
                    "target_id": item_canonical_telemetry_id(kind, item),
                    "outcome": (
                        "failed_convert"
                        if worker_errors
                        else (
                            "converted"
                            if int(result.get("converted", 0) or 0) > 0
                            else "skipped_convert"
                        )
                    ),
                    "name": item.name,
                },
            )
            _emit_progress(
                callbacks,
                "convert",
                convert_done,
                max(convert_done, convert_scheduled_total),
                item.name,
                summary,
            )

        def _initiate_cancel() -> None:
            nonlocal cancelled
            if not cancelled:
                cancelled = True
                summary.cancelled = True
                effective_cancel_event.set()
                dl.cancel()
                inspect_pool.signal_cancel()
                convert_pool.signal_cancel()
                inspect_queue.clear()
                convert_queue.clear()
                for fut in tuple(download_in_flight):
                    if fut.cancel():
                        download_in_flight.pop(fut, None)
                for fut in tuple(inspect_in_flight):
                    if fut.cancel():
                        inspect_in_flight.pop(fut, None)
                for fut in tuple(convert_in_flight):
                    if fut.cancel():
                        convert_in_flight.pop(fut, None)

        try:
            next_target_idx = 0
            gc_counter = 0
            while (
                download_in_flight
                or inspect_in_flight
                or convert_in_flight
                or (
                    not cancelled
                    and (
                        next_target_idx < len(targets)
                        or inspect_queue
                        or convert_queue
                    )
                )
            ):
                if effective_cancel_event.is_set() or dl.is_cancelled:
                    _initiate_cancel()

                # Stage 3: feed conversion workers first to relieve downstream backpressure.
                while (
                    not cancelled
                    and not convert_pool_broken
                    and convert_queue
                    and len(convert_in_flight) < convert_inflight_cap
                ):
                    c_kind, c_item = convert_queue.popleft()
                    payload = (
                        c_kind,
                        str(c_item.path),
                        str(output_dir),
                        settings,
                        file_filter,
                        literal,
                        content_profile,
                    )
                    if cleanup is not None and id(c_item) in cleanup.originals:
                        payload += (True,)
                    if use_patched_iter:
                        try:
                            for _idx, res, err in _iter_worker_results(
                                _convert_target_worker,
                                [payload],
                                max_workers=convert_workers,
                                cancel_event=effective_cancel_event,
                            ):
                                _process_conversion_result(c_kind, c_item, res, err)
                        except Exception as exc:
                            _process_conversion_result(c_kind, c_item, None, exc)
                    else:
                        try:
                            fut = convert_pool.submit(payload)
                            convert_in_flight[fut] = (c_kind, c_item)
                        except (BrokenProcessPool, OSError, RuntimeError) as exc:
                            _handle_broken_convert_pool(exc, (c_kind, c_item))
                            break

                # Stage 2: feed bundle inspection workers when downstream queue has capacity.
                while (
                    not cancelled
                    and not inspect_pool_broken
                    and inspect_queue
                    and len(inspect_in_flight) < inspect_inflight_cap
                    and len(convert_queue) < convert_queue_cap
                ):
                    task = inspect_queue.popleft()
                    b_item: AssetBundle = task["item"]
                    payload = (
                        str(b_item.path),
                        str(b_item.base_dir),
                        b_item.raw_path,
                        b_item.hash,
                        b_item.size,
                        b_item.manifest_name,
                        b_item.truth_version or self.version,
                        pipeline_tt_path,
                    )
                    if use_patched_iter:
                        try:
                            for _idx, res, err in _iter_worker_results(
                                _inspect_bundle_content_worker,
                                [payload],
                                max_workers=inspect_workers,
                                cancel_event=effective_cancel_event,
                            ):
                                _process_inspection_result(task, res, err)
                        except Exception as exc:
                            _process_inspection_result(task, None, exc)
                    else:
                        try:
                            fut = inspect_pool.submit(payload)
                            inspect_in_flight[fut] = task
                        except (BrokenProcessPool, OSError, RuntimeError) as exc:
                            _handle_broken_inspect_pool(exc, task)
                            break

                # Stage 1: feed bounded downloads while upstream staging queues are below cap.
                while (
                    not cancelled
                    and next_target_idx < len(targets)
                    and len(download_in_flight) < download_inflight_cap
                    and len(inspect_queue) < inspect_queue_cap
                    and len(convert_queue) < convert_queue_cap
                ):
                    d_kind, d_item = targets[next_target_idx]
                    fut = download_pool.submit(_download_item, d_kind, d_item)
                    download_in_flight[fut] = (d_kind, d_item)
                    next_target_idx += 1

                active_futures = (
                    list(convert_in_flight)
                    + list(inspect_in_flight)
                    + list(download_in_flight)
                )
                if not active_futures:
                    if cancelled:
                        break
                    if not inspect_queue and not convert_queue and next_target_idx >= len(targets):
                        break
                    continue

                completed, _ = wait(
                    active_futures,
                    timeout=0.1,
                    return_when=FIRST_COMPLETED,
                )
                if effective_cancel_event.is_set() or dl.is_cancelled:
                    _initiate_cancel()
                if not completed:
                    continue

                completed_set = set(completed)

                # Drain Stage 3 completions first to immediately open backpressure capacity.
                for fut in [f for f in list(convert_in_flight) if f in completed_set]:
                    c_kind, c_item = convert_in_flight.pop(fut)
                    if fut.cancelled():
                        continue
                    try:
                        res = fut.result()
                        _process_conversion_result(c_kind, c_item, res, None)
                    except Exception as exc:
                        _process_conversion_result(c_kind, c_item, None, exc)
                    gc_counter += 1

                # Drain Stage 2 completions (parent-only integrity & DB commits).
                for fut in [f for f in list(inspect_in_flight) if f in completed_set]:
                    task = inspect_in_flight.pop(fut)
                    if fut.cancelled():
                        continue
                    try:
                        res = fut.result()
                        _process_inspection_result(task, res, None)
                    except Exception as exc:
                        _process_inspection_result(task, None, exc)
                    gc_counter += 1

                # Drain Stage 1 completions and route directly into Stage 2 or Stage 3.
                for fut in [f for f in list(download_in_flight) if f in completed_set]:
                    orig_kind, orig_item = download_in_flight.pop(fut)
                    if fut.cancelled():
                        continue
                    try:
                        k, obj, status, msg = fut.result()
                    except Exception as exc:
                        k, obj = orig_kind, orig_item
                        status = "failed"
                        msg = f"{type(exc).__name__}: {exc}"

                    was_downloaded_now = (
                        status == "downloaded" and isinstance(obj, AssetBundle)
                    )
                    if was_downloaded_now:
                        newly_downloaded_bundles.add(_bundle_identity(obj))
                    if k == "cdb" and isinstance(obj, CdbFile):
                        cdb_attempt_records.append(
                            (
                                obj,
                                status,
                                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                msg,
                            )
                        )
                        if status in {"downloaded", "skipped"}:
                            cdb_satisfied_keys.append(_target_identity_key("cdb", obj))
                    if status in {"downloaded", "skipped"}:
                        pending_resolved_records.append(
                            _failed_record_for_target(
                                k,
                                obj,
                                failure_stage="download",
                                error="",
                                file_filter=file_filter,
                                literal=literal,
                                content_profile=content_profile,
                            )
                        )
                    download_done += 1
                    ready_count_before = len(ready_targets_sink)
                    track = cleanup is not None and _conversion_enabled_for_kind(k, settings)
                    self._handle_download_result(
                        download_done,
                        summary.total_targets,
                        k,
                        obj,
                        status,
                        msg,
                        file_filter,
                        literal,
                        summary,
                        ready_targets_sink,
                        pending_failed_records,
                        callbacks,
                        content_profile,
                        cleanup=cleanup if track else None,
                    )
                    _emit_telemetry(
                        callbacks,
                        {
                            "kind": "dl_settled",
                            "target_id": item_canonical_telemetry_id(k, obj),
                            "kind_name": k,
                            "status": status,
                            "expected_size": max(0, int(getattr(obj, "size", 0) or 0)),
                            "name": obj.name,
                        },
                    )
                    if status == "cancelled":
                        _initiate_cancel()
                    elif not cancelled and len(ready_targets_sink) > ready_count_before:
                        ready_kind, ready_obj = ready_targets_sink.pop()
                        if ready_kind == "asset_bundle" and isinstance(ready_obj, AssetBundle):
                            _route_bundle_stage2(
                                ready_obj,
                                was_downloaded_now=was_downloaded_now,
                            )
                        else:
                            _enqueue_conversion(ready_kind, ready_obj)

                _flush_failed_records(force=False)
                if gc_counter >= 25:
                    gc_counter = 0
                    gc.collect()
        except KeyboardInterrupt:
            _initiate_cancel()
            _emit_log(
                callbacks,
                "warn",
                "[!] Pipeline cancelled by user (Ctrl+C). Temporary (.part) files were cleaned up.",
            )
        finally:
            for pool in (download_pool, inspect_pool, convert_pool):
                try:
                    pool.shutdown(wait=True, cancel_futures=True)
                except Exception as exc:
                    cleanup = None
                    _emit_log(callbacks, "warn", f"Worker shutdown failed: {exc}")
            dl.close()
            if content_index is not None and content_index.dirty:
                try:
                    content_index.save()
                except OSError as exc:
                    summary.content_scan_failures += 1
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[CONTENT INDEX] Could not save the local bundle index: {exc}",
                    )
            _flush_failed_records(force=True)

        if cdb_attempt_records:
            try:
                from .cdb_provenance import write_cdb_provenance_report

                report_path, integrity_failures = write_cdb_provenance_report(
                    cdb_attempt_records,
                    output_dir=output_dir,
                    truth_version=self.version,
                )
                _emit_log(
                    callbacks,
                    "success" if not integrity_failures else "error",
                    f"[CDB PROVENANCE] Batch report: {report_path} "
                    f"({integrity_failures} local integrity failure(s)).",
                )
                if integrity_failures:
                    summary.failed_downloads += integrity_failures
                    summary.errors.append(
                        f"CDB provenance detected {integrity_failures} local integrity failure(s)."
                    )
                else:
                    summary.satisfied_target_keys.extend(cdb_satisfied_keys)
            except Exception as exc:
                summary.failed_downloads += 1
                summary.errors.append(f"CDB provenance report failed: {type(exc).__name__}: {exc}")
                _emit_log(callbacks, "error", summary.errors[-1])

        if (
            cleanup is not None and not summary.cancelled and not cancelled
            and not effective_cancel_event.is_set() and not scan_failed_item_ids
            and not summary.content_scan_failures and not summary.asset_inventory_failures
            and not summary.failed_downloads and not summary.failed_converts
            and not summary.errors and not inspect_pool_broken and not convert_pool_broken
        ):
            if cleanup.blocked:
                _emit_log(callbacks, "warn", "Cleanup skipped: unsafe paths or tracking limit reached.")
            elif cleanup.outputs:
                def warn(message: str) -> None:
                    _emit_log(callbacks, "warn", message)

                try:
                    queue = runtime_state_path("failed_tasks.json")
                    with _FAILED_TASKS_LOCK, _failed_tasks_process_lock(queue):
                        pending = self.load_failed_records(path=queue)
                        cleanup.remove_verified(pending, warn, effective_cancel_event)
                except (OSError, RuntimeError, ValueError) as exc:
                    warn(f"Raw cleanup stopped: {exc}")

        if summary.cancelled or effective_cancel_event.is_set():
            summary.cancelled = True
            _emit_stage(callbacks, "Cancelled by user.")
            return summary

        if not settings.enable_convert:
            _emit_log(
                callbacks,
                "info",
                "[Stage 3/3] Conversion is disabled in settings (raw downloads only).",
            )
        _emit_stage(callbacks, "Completed.")
        return summary

    @staticmethod
    def _handle_download_result(
        done: int,
        total: int,
        kind: str,
        obj: AssetBundle | CdbFile | SoundFile | MovieFile,
        status: str,
        msg: str,
        file_filter: str,
        literal: bool,
        summary: DatamineSummary,
        ready_targets: list[tuple[str, AssetBundle | SoundFile | MovieFile]],
        failed_records: list[dict[str, Any]],
        callbacks: DatamineCallbacks | None,
        content_profile: str = BundleContentProfile.ALL.value,
        *,
        cleanup: RawCleanup | None = None,
    ) -> None:
        if status == "downloaded":
            summary.downloaded += 1
            try:
                path = Path(obj.path)
                summary.downloaded_bytes += path.stat().st_size
                if cleanup is not None and not is_cdb_or_sig_path(_manifest_raw_path(obj), obj.name, str(path)):
                    cleanup.downloaded(obj)
            except (OSError, ValueError) as exc:
                summary.unmeasured_downloads += 1
                _emit_log(callbacks, "warn", f"Total Size incomplete for {obj.name}: {exc}")
            if kind != "cdb":
                ready_targets.append((kind, obj))
            _emit_log(
                callbacks,
                "success",
                f"  [{done}/{total}] [DL  ] {obj.name} -> {obj.path}",
            )
        elif status == "skipped":
            summary.skipped += 1
            if kind != "cdb":
                ready_targets.append((kind, obj))
            _emit_log(callbacks, "skip", f"  [{done}/{total}] [SKIP] {obj.name}")
        elif status == "cancelled":
            summary.cancelled = True
        else:
            summary.failed_downloads += 1
            summary.errors.append(f"DL {obj.name}: {msg}")
            _emit_log(
                callbacks,
                "error",
                f"  [{done}/{total}] [FAIL] {obj.name} ({msg})",
            )
            raw_path = str(getattr(obj, "raw_path", "") or obj._path.as_posix())
            failed_records.append(
                {
                    "source": "cdn",
                    "failure_stage": "download",
                    "kind": kind,
                    "raw_path": raw_path,
                    "hash": obj.hash,
                    "content_md5": str(getattr(obj, "content_md5", "") or ""),
                    "manifest_name": str(getattr(obj, "manifest_name", "") or ""),
                    "truth_version": getattr(obj, "truth_version", None),
                    "size": obj.size,
                    "name": obj.name,
                    "file_filter": file_filter,
                    "literal": literal,
                    "asset_content_profile": content_profile,
                    "error": msg,
                }
            )
        _emit_progress(callbacks, "download", done, total, obj.name, summary)

    @staticmethod
    def _save_failed_records(
        records: list[dict[str, Any]],
        *,
        resolved_records: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
        queue_path: Path | None = None,
    ) -> None:
        """Merge failures under thread and cross-process locks."""
        path = (
            Path(queue_path)
            if queue_path is not None
            else runtime_state_path("failed_tasks.json")
        )
        with _FAILED_TASKS_LOCK:
            with _failed_tasks_process_lock(path):
                existing = Dataminer.load_failed_records(path=path)
                resolved_keys = {
                    _failed_record_identity(record) for record in resolved_records
                }
                merged = {
                    _failed_record_identity(record): record
                    for record in existing
                    if _failed_record_identity(record) not in resolved_keys
                }
                for record in records:
                    merged[_failed_record_identity(record)] = dict(record)

                if merged:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    temporary = path.with_name(
                        f".{path.name}.{threading.get_ident()}.tmp"
                    )
                    try:
                        temporary.write_text(
                            json.dumps(list(merged.values()), indent=2, ensure_ascii=False),
                            encoding="utf-8",
                        )
                        temporary.replace(path)
                    finally:
                        temporary.unlink(missing_ok=True)
                elif path.exists():
                    path.unlink()

    @staticmethod
    def load_failed_records(*, path: Path | None = None) -> list[dict[str, Any]]:
        path = (
            Path(path) if path is not None else runtime_state_path("failed_tasks.json")
        )
        with _FAILED_TASKS_LOCK:
            if not path.exists():
                return []
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                return []
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                raise RuntimeError(
                    f"Failed-task queue is unreadable; refusing to overwrite the original file: {path}"
                ) from exc
            if not isinstance(data, list):
                raise RuntimeError(
                    f"Failed-task queue has an invalid root value; refusing to overwrite the original file: {path}"
                )
            for index, item in enumerate(data):
                if not isinstance(item, dict):
                    raise RuntimeError(
                        f"Failed-task queue contains a malformed record at index {index}; "
                        f"refusing to overwrite the original file: {path}"
                    )
                size_value = item.get("size", 0)
                # Older queue snapshots may omit size or store it as a numeric
                # string, but a present value must be an integer quantity. In
                # particular, bool and float must not pass Python's int checks.
                if isinstance(size_value, bool) or not isinstance(size_value, (int, str)):
                    raise RuntimeError(
                        f"Failed-task queue record {index} has an invalid size field; "
                        f"refusing to overwrite the original file: {path}"
                    )
                try:
                    size = int(size_value)
                except (TypeError, ValueError, OverflowError) as exc:
                    raise RuntimeError(
                        f"Failed-task queue record {index} has an invalid size field; "
                        f"refusing to overwrite the original file: {path}"
                    ) from exc
                if size < 0:
                    raise RuntimeError(
                        f"Failed-task queue record {index} has a negative size; "
                        f"refusing to overwrite the original file: {path}"
                    )
            return data

    @staticmethod
    def clear_failed_records() -> None:
        path = runtime_state_path("failed_tasks.json")
        with _FAILED_TASKS_LOCK:
            with _failed_tasks_process_lock(path):
                if path.exists():
                    path.unlink()

    def get_skel(
        self,
        unit_id: int,
        *,
        on_log: Callable[[str, str], None] | None = None,
    ) -> Path | None:
        buffer = self.cysp2skel.get_skeleton_buffer(unit_id)
        if buffer is None:
            err = self.cysp2skel.last_error or f"Unable to find data for unit_id={unit_id}"
            if on_log:
                on_log("error", err)
            else:
                print(err)
            return None
        base_dir = self._settings.resolve_output_dir()
        path = base_dir / f"a/spine/sdnormal/spine_{unit_id}/{unit_id}.skel"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as f:
            f.write(buffer.read())
        msg = f"EX {path.absolute()}"
        if on_log:
            on_log("success", msg)
        else:
            print(msg)
        return path
