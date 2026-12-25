"""Top-level dataminer workers, cancellation plumbing, worker policies, and stage pools."""
from __future__ import annotations

import gc
import multiprocessing
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import (
    FIRST_COMPLETED,
    ProcessPoolExecutor,
    ThreadPoolExecutor,
    wait,
)
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Literal

from .asset_bundle import AssetBundle
from .bundle_content_index import BundleContentSummary
from .config import (
    MAX_CONVERSION_WORKERS,
    Config,
    RuntimeSettings,
    available_cpu_count,
)
from .files import MovieFile, SoundFile
from .process_control import ExternalProcessCancelledError
from .raw_cleanup import capture_outputs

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
    except Exception as exc:  # noqa: BLE001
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
    cpu_count_fn: Callable[[], int] = available_cpu_count,
):
    """Yield bounded process-pool results without queueing the entire asset library."""
    worker_count = (
        1
        if Config.disable_multiprocessing
        else max(
            1,
            min(
                MAX_CONVERSION_WORKERS,
                cpu_count_fn(),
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
            except Exception as exc:  # noqa: BLE001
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
                except Exception as exc:  # noqa: BLE001
                    yield index, None, exc


_UNITYPY_LOCK_MODES = ("auto", "none", "always", "asset_bundle")


class _StreamingStagePool:
    """Lazy, bounded executor for one streaming pipeline consumer stage."""

    def __init__(
        self,
        worker_fn: Callable[..., Any],
        *,
        max_workers: int,
        cancel_event: Any | None = None,
        pass_cancel_event: bool = False,
        unitypy_lock_mode: Literal["auto", "none", "always", "asset_bundle"] = "auto",
    ) -> None:
        if unitypy_lock_mode not in _UNITYPY_LOCK_MODES:
            raise ValueError(f"Unsupported unitypy_lock_mode: {unitypy_lock_mode!r}")
        self._worker_fn = worker_fn
        self._max_workers = max(1, int(max_workers))
        self._cancel_event = cancel_event
        self._pass_cancel_event = pass_cancel_event
        self._unitypy_lock_mode = unitypy_lock_mode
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

    def _needs_unitypy_lock(self, payload: Any) -> bool:
        if self._unitypy_lock_mode == "always":
            return True
        if self._unitypy_lock_mode == "none":
            return False
        is_asset_bundle_payload = (
            isinstance(payload, (tuple, list))
            and len(payload) > 0
            and payload[0] == "asset_bundle"
        )
        if self._unitypy_lock_mode == "asset_bundle":
            return is_asset_bundle_payload
        return (
            self._worker_fn is _inspect_bundle_content_worker
            or self._worker_fn is _ORIG_INSPECT_BUNDLE_CONTENT_WORKER
            or (
                (
                    self._worker_fn is _convert_target_worker
                    or self._worker_fn is _ORIG_CONVERT_TARGET_WORKER
                )
                and is_asset_bundle_payload
            )
        )

    def signal_cancel(self) -> None:
        if self._process_cancel_event is not None:
            self._process_cancel_event.set()

    def submit(self, payload: Any) -> Any:
        pool = self._ensure_pool()
        if not self._use_process_pool:
            needs_unitypy_lock = self._needs_unitypy_lock(payload)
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


def _conversion_worker_count(
    settings: RuntimeSettings,
    task_count: int,
    *,
    cpu_count_fn: Callable[[], int] = available_cpu_count,
) -> int:
    if task_count <= 1 or Config.disable_multiprocessing:
        return 1
    return max(
        1,
        min(
            MAX_CONVERSION_WORKERS,
            cpu_count_fn(),
            int(settings.max_convert_workers),
            task_count,
        ),
    )


def _bundle_inspection_worker_count(
    settings: RuntimeSettings,
    task_count: int,
    *,
    conversion_worker_count_fn: Callable[[RuntimeSettings, int], int] | None = None,
    max_inspection_workers: int = MAX_BUNDLE_INSPECTION_WORKERS,
) -> int:
    """Bound concurrent per-bundle inspection independently from download/conversion."""
    conv_fn = (
        conversion_worker_count_fn
        if conversion_worker_count_fn is not None
        else _conversion_worker_count
    )
    return min(max_inspection_workers, conv_fn(settings, task_count))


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
