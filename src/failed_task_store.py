"""Cross-process persistent failed-task queue store.

Owns failed-record construction, stable 11-field failure identity, in-process +
persistent OS file locking, fail-closed loading, atomic merge/save, and clear.
Callers pass explicit queue paths so state-path resolution stays at the boundary.
"""
from __future__ import annotations

import json
import os
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .bundle_content_index import BundleContentProfile

if TYPE_CHECKING:
    from .asset_bundle import AssetBundle
    from .files import CdbFile, MovieFile, SoundFile


FAILED_TASKS_LOCK = threading.RLock()


@contextmanager
def failed_tasks_process_lock(path: Path) -> Iterator[None]:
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


def failed_record_identity(
    record: Mapping[str, Any],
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


def failed_record_for_target(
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
    """Build a persisted failed-task record preserving provenance and scope."""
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


def load_failed_records(path: Path) -> list[dict[str, Any]]:
    """Load and strictly validate a failed-task queue file (fail-closed)."""
    queue_path = Path(path)
    with FAILED_TASKS_LOCK:
        if not queue_path.exists():
            return []
        try:
            data = json.loads(queue_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise RuntimeError(
                f"Failed-task queue is unreadable; refusing to overwrite the original file: {queue_path}"
            ) from exc
        if not isinstance(data, list):
            raise RuntimeError(  # noqa: TRY004
                f"Failed-task queue has an invalid root value; refusing to overwrite the original file: {queue_path}"
            )
        for index, item in enumerate(data):
            if not isinstance(item, dict):
                raise RuntimeError(  # noqa: TRY004
                    f"Failed-task queue contains a malformed record at index {index}; "
                    f"refusing to overwrite the original file: {queue_path}"
                )
            size_value = item.get("size", 0)
            # Older queue snapshots may omit size or store it as a numeric
            # string, but a present value must be an integer quantity. In
            # particular, bool and float must not pass Python's int checks.
            if isinstance(size_value, bool) or not isinstance(size_value, (int, str)):
                raise RuntimeError(  # noqa: TRY004
                    f"Failed-task queue record {index} has an invalid size field; "
                    f"refusing to overwrite the original file: {queue_path}"
                )
            try:
                size = int(size_value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise RuntimeError(
                    f"Failed-task queue record {index} has an invalid size field; "
                    f"refusing to overwrite the original file: {queue_path}"
                ) from exc
            if size < 0:
                raise RuntimeError(
                    f"Failed-task queue record {index} has a negative size; "
                    f"refusing to overwrite the original file: {queue_path}"
                )
        return data


def save_failed_records(
    path: Path,
    records: Sequence[Mapping[str, Any]],
    *,
    resolved_records: Sequence[Mapping[str, Any]] = (),
) -> None:
    """Merge failures under thread and cross-process locks with atomic replace."""
    queue_path = Path(path)
    with FAILED_TASKS_LOCK, failed_tasks_process_lock(queue_path):
        existing = load_failed_records(queue_path)
        resolved_keys = {
            failed_record_identity(record) for record in resolved_records
        }
        merged = {
            failed_record_identity(record): record
            for record in existing
            if failed_record_identity(record) not in resolved_keys
        }
        for record in records:
            merged[failed_record_identity(record)] = dict(record)

        if merged:
            queue_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = queue_path.with_name(
                f".{queue_path.name}.{threading.get_ident()}.tmp"
            )
            try:
                temporary.write_text(
                    json.dumps(list(merged.values()), indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
                temporary.replace(queue_path)
            finally:
                temporary.unlink(missing_ok=True)
        elif queue_path.exists():
            queue_path.unlink()


def clear_failed_records(path: Path) -> None:
    """Delete a failed-task queue file under thread and cross-process locks."""
    queue_path = Path(path)
    with FAILED_TASKS_LOCK, failed_tasks_process_lock(queue_path):
        if queue_path.exists():
            queue_path.unlink()
