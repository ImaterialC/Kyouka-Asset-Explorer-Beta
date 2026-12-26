"""One-shot cleanup of verified downloads. No preference is persisted."""
from __future__ import annotations

import stat
import threading
from contextlib import AbstractContextManager, contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterator

from .asset_inventory import _local_file_integrity
from .path_safety import _normalize_resolved_path


class RunCancellation(threading.Event):
    """Make accepting a GUI cancellation mutually exclusive with committing cleanup."""

    def __init__(self) -> None:
        super().__init__()
        self._gate = threading.Lock()
        self._committed = False

    def clear(self) -> None:
        with self._gate:
            self._committed = False
            super().clear()

    def set(self) -> None:
        with self._gate:
            if not self._committed:
                super().set()

    def commit_cleanup(self) -> bool:
        with self._gate:
            if self.is_set() or self._committed:
                return False
            self._committed = True
            return True


# A worker may produce many derivatives. Retain only bounded, plain metadata.
_MAX_OUTPUTS = 256
_MAX_ENTRIES = 8192
_Stamp = tuple[int, int, int, int]
_Output = tuple[str, _Stamp]
_outputs: ContextVar[list[_Output] | None] = ContextVar("written_outputs", default=None)


def _stamp(path: Path) -> _Stamp:
    info = path.lstat()
    if (not path.is_file() or path.is_symlink() or info.st_nlink != 1
            or info.st_size <= 0 or not info.st_ino):
        raise ValueError("not a unique, nonempty regular file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


@contextmanager
def capture_outputs() -> Iterator[list[_Output]]:
    outputs: list[_Output] = []
    token = _outputs.set(outputs)
    try:
        yield outputs
    finally:
        _outputs.reset(token)


def veto_cleanup() -> None:
    """Discard this conversion's evidence and ignore subsequent writes."""
    outputs = _outputs.get()
    if outputs is not None:
        outputs.clear()
        _outputs.set(None)


def note_output(path: Path) -> None:
    """Called only after a writer has installed its output, never from a log."""
    outputs = _outputs.get()
    if outputs is None or len(outputs) > _MAX_OUTPUTS:
        return
    try:
        outputs.append((str(path.absolute()), _stamp(path)))
    except (OSError, ValueError):
        # An unverifiable output vetoes cleanup without changing conversion status.
        outputs.append(("", (0, 0, 0, 0)))


@dataclass(frozen=True)
class _Original:
    path: Path
    raw_key: str
    stamp: _Stamp
    digest: str


class RawCleanup:
    """Parent-only state. A worker result can nominate a file, never delete it."""

    def __init__(self, root: Path, targets: list[tuple[str, Any]]) -> None:
        self.root = _normalize_resolved_path(root.resolve())
        self.originals: dict[int, _Original] = {}
        self.outputs: dict[int, list[_Output]] = {}
        self._count = 0
        self._raw_paths: set[Path] = set()
        self._shared: set[Path] = set()
        self._written: set[Path] = set()
        self.blocked = len(targets) > _MAX_ENTRIES
        if not self.blocked:
            for _, item in targets:
                try:
                    dest = _normalize_resolved_path(Path(item.path).resolve())
                    if dest in self._raw_paths:
                        self._shared.add(dest)
                    self._raw_paths.add(dest)
                except (OSError, ValueError, RuntimeError):
                    self.blocked = True
                    break

    def _checked_path(self, path: Path) -> Path:
        # Windows expands 8.3 names during resolve. Inspect the original
        # components first so resolution cannot hide even an in-root link.
        absolute = path.absolute()
        if ".." in absolute.parts:
            raise ValueError("parent traversal")
        for component in (*reversed(absolute.parents), absolute):
            info = component.lstat()
            if (stat.S_ISLNK(info.st_mode) or
                    getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise ValueError("redirected path")
        resolved = _normalize_resolved_path(absolute.resolve(strict=True))
        resolved.relative_to(self.root)
        return resolved

    def downloaded(self, item: Any) -> None:
        if self.blocked:
            return
        try:
            path = self._checked_path(Path(item.path))
            if path in self._shared or path not in self._raw_paths:
                return
            stamp = _stamp(path)
            digest = _local_file_integrity(
                path, expected_size=item.size,
                manifest_content_md5=getattr(item, "content_md5", ""),
            )[2]
            if digest and stamp == _stamp(path):
                self.originals[id(item)] = _Original(
                    path, str(item.raw_path).replace(chr(92), "/").casefold(), stamp, digest
                )
        except (OSError, RuntimeError, ValueError):
            return

    def converted(self, item: Any, result: dict[str, Any]) -> None:
        if self.blocked or id(item) not in self.originals:
            return
        count = int(result.get("converted", 0) or 0)
        outputs = result.get("written_outputs") or []
        if count <= 0 or result.get("errors") or not count <= len(outputs) <= _MAX_OUTPUTS:
            return
        self._count += len(outputs)
        if self._count > _MAX_ENTRIES:
            self.blocked = True
            return
        for path, _ in outputs:
            try:
                dest = self._checked_path(Path(path))
            except (OSError, RuntimeError, ValueError):
                return
            if dest in self._written:
                self._shared.add(dest)
            self._written.add(dest)
        self.outputs[id(item)] = outputs

    @staticmethod
    def _pending_paths(
        failures: list[dict[str, Any]],
    ) -> tuple[set[str], set[Path]]:
        pending: set[str] = set()
        local: set[Path] = set()
        for record in failures:
            keys = {"raw_path", "local_path"}.intersection(record)
            if not keys or any(
                not isinstance(record[k], str) or not record[k].strip()
                or "\0" in record[k] or ".." in Path(record[k]).parts
                for k in keys
            ):
                raise ValueError("malformed failed-task identity")
            if "raw_path" in keys:
                pending.add(record["raw_path"].replace(chr(92), "/").casefold())
            if "local_path" in keys:
                local.add(_normalize_resolved_path(Path(record["local_path"]).resolve()))
        return pending, local

    def _check_outputs(self, key: int) -> None:
        for name, stamp in self.outputs[key]:
            dest = self._checked_path(Path(name))
            if dest in self._raw_paths or dest in self._shared or _stamp(dest) != stamp:
                raise ValueError("output changed or is shared")

    def remove_verified(
        self,
        failures: list[dict[str, Any]],
        warn: Callable[[str], None],
        cancel: threading.Event,
        *,
        locked_failures: Callable[[], AbstractContextManager[list[dict[str, Any]]]] | None = None,
    ) -> None:
        """Hash outside queue locks, then revalidate under the writer lock."""
        if self.blocked or not isinstance(cancel, RunCancellation):
            warn("Cleanup skipped: unsafe tracking state or missing cancellation gate.")
            return
        try:
            pending, local = self._pending_paths(failures)
        except ValueError as exc:
            warn(f"Cleanup skipped: {exc}.")
            return
        committed = False
        for key in self.outputs:
            if cancel.is_set():
                return
            original = self.originals[key]
            path = original.path
            if original.raw_key in pending or path in local:
                continue
            try:
                self._check_outputs(key)
                self._checked_path(path)
                digest = _local_file_integrity(
                    path, expected_size=original.stamp[2], manifest_content_md5=""
                )[2]
                if digest != original.digest:
                    raise ValueError("download changed")
            except (OSError, ValueError, RuntimeError) as exc:
                warn(f"Kept raw file {path}: {exc}")
                continue

            if cancel.is_set():
                return
            try:
                with locked_failures() if locked_failures else nullcontext(failures) as latest:
                    current, current_local = self._pending_paths(latest)
                    if original.raw_key in current or path in current_local:
                        continue
                    self._check_outputs(key)
                    if original.stamp != _stamp(self._checked_path(path)):
                        raise ValueError("download changed")
                    # Remain cancellable through verification, right up to the
                    # first irreversible operation. GUI cancellation and close use
                    # the same gate and cannot turn a committed run into a cancel.
                    if not committed:
                        if not cancel.commit_cleanup():
                            return
                        committed = True
                    if cancel.is_set():
                        return
                    path.unlink()
            except (OSError, ValueError, RuntimeError) as exc:
                warn(f"Kept raw file {path}: {exc}")
