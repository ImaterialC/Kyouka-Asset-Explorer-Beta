"""Derivative-only output layout helpers, Windows path ceiling guards, and .skel header sniffing."""
from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Sequence

from .path_safety import resolve_output_path, validate_output_path_component

DERIVATIVE_LAYOUT_FILENAME = ".kyouka_derivative_layout.json"
DEFAULT_LAYOUT_LOCK_TIMEOUT_SECONDS = 10.0
WINDOWS_MAX_PATH = 259
# Reserve space for ".{name}.{pid}.{32hex}.tmp" and "_{path_id}_{sha10}.raw"
MAX_TEMP_OVERHEAD = 56

_INVALID_COMPONENT_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_SPINE_VERSION_RE = re.compile(rb"^\d+\.\d+(?:\.\d+)?(?:[-+a-zA-Z0-9._]*)?$")
_LAYOUT_LOCK = threading.RLock()


@contextmanager
def _layout_transaction_lock(
    path: Path,
    *,
    timeout: float = DEFAULT_LAYOUT_LOCK_TIMEOUT_SECONDS,
) -> Iterator[None]:
    """Serialize derivative-layout claim updates across threads and processes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(f"{path.name}.lock")
    wait_seconds = max(0.0, float(timeout))
    with _LAYOUT_LOCK:
        with lock_path.open("a+b") as lock_file:
            deadline = time.monotonic() + wait_seconds
            if os.name == "nt":
                import msvcrt

                lock_file.seek(0)
                while True:
                    try:
                        msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError as exc:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise TimeoutError(
                                f"Timed out after {wait_seconds:.2f}s waiting for derivative layout lock {lock_path.name}."
                            ) from exc
                        time.sleep(min(0.05, max(0.005, remaining)))
                try:
                    yield
                finally:
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                while True:
                    try:
                        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except OSError as exc:
                        if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK}:
                            raise
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise TimeoutError(
                                f"Timed out after {wait_seconds:.2f}s waiting for derivative layout lock {lock_path.name}."
                            ) from exc
                        time.sleep(min(0.05, max(0.005, remaining)))
                try:
                    yield
                finally:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _read_varint(buf: bytes, offset: int) -> tuple[int, int] | None:
    value = 0
    shift = 0
    pos = offset
    for _ in range(5):
        if pos >= len(buf):
            return None
        b = buf[pos]
        pos += 1
        value |= (b & 0x7F) << shift
        if not (b & 0x80):
            return value, pos
        shift += 7
    return None


def _looks_like_spine_binary_header(head: bytes) -> bool:
    """Return True if the <=64-byte header matches Spine binary or non-JSON binary."""
    if len(head) >= 12:
        # Fixed 8-byte hash + length-prefixed version string (e.g. "3.8.99")
        raw_len = head[8]
        for v_len in (raw_len, raw_len - 1):
            if 3 <= v_len <= 24 and 9 + v_len <= len(head):
                if _SPINE_VERSION_RE.fullmatch(head[9 : 9 + v_len]):
                    return True
        if len(head) >= 16:
            for endian in ("big", "little"):
                v_len = int.from_bytes(head[8:12], endian)  # type: ignore[arg-type]
                if 3 <= v_len <= 24 and 12 + v_len <= len(head):
                    if _SPINE_VERSION_RE.fullmatch(head[12 : 12 + v_len]):
                        return True

    # Varint-prefixed hash string + varint-prefixed version string (Spine 3.x / 4.x)
    parsed1 = _read_varint(head, 0)
    if parsed1 is not None:
        n1, pos1 = parsed1
        for h_len in (n1 - 1, n1):
            if 0 <= h_len <= 32 and pos1 + h_len < len(head):
                parsed2 = _read_varint(head, pos1 + h_len)
                if parsed2 is None:
                    continue
                n2, pos2 = parsed2
                for v_len in (n2 - 1, n2):
                    if 3 <= v_len <= 24 and pos2 + v_len <= len(head):
                        if _SPINE_VERSION_RE.fullmatch(head[pos2 : pos2 + v_len]):
                            return True

    # Non-JSON binary (NUL bytes, binary control bytes, or non-UTF-8 bytes)
    if any(b == 0 or (b < 0x20 and b not in (9, 10, 13)) for b in head):
        return True
    try:
        # Trim up to 3 trailing bytes in case a 64-byte slice cut a multi-byte UTF-8 char
        sample = head[:-3] if len(head) == 64 else head
        sample.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return True
    return False


def sniff_skel_payload_extension(payload: bytes | bytearray | memoryview) -> tuple[str, str | None]:
    """Classify a .skel-named TextAsset payload using at most its first 64 bytes.

    Returns ``(extension, warning_message)`` where ``extension`` is ``'.skel'``,
    ``'.json'``, or ``'.txt'``. Never mutates the payload bytes.
    """
    head = bytes(payload[:64])
    if not head:
        return ".txt", "Empty .skel payload; saving as .txt without modifying bytes."

    stripped = head.lstrip(b"\xef\xbb\xbf").lstrip(b" \t\r\n")
    if stripped.startswith(b"{"):
        if b'"skeleton"' in stripped or b'"bones"' in stripped:
            return ".json", None
        return (
            ".txt",
            "Ambiguous JSON-like .skel payload (missing 'skeleton'/'bones' header keys); "
            "saving as .txt without modifying bytes.",
        )

    if _looks_like_spine_binary_header(head):
        return ".skel", None

    return (
        ".txt",
        "Unknown/ambiguous .skel text payload (not a recognized Spine binary or JSON header); "
        "saving as .txt without modifying bytes.",
    )


def sanitize_bundle_stem(raw_name: str) -> str:
    """Sanitize a parent bundle or media filename stem for derivative prefixing."""
    name = str(raw_name or "").strip()
    lower = name.casefold()
    for suffix in (".unity3d", ".awb", ".usm", ".bytes"):
        if lower.endswith(suffix):
            name = name[: len(name) - len(suffix)]
            break
    cleaned = _INVALID_COMPONENT_CHARS.sub("_", name).strip(" .")
    return cleaned or "bundle"


def _split_derivative_name(filename: str) -> tuple[str, str]:
    lower = filename.casefold()
    for compound_ext in (
        ".atlas.txt",
        ".atlas.json",
        ".subtitle.json",
        ".consttext.json",
        ".uitext.json",
        ".lipsync.json",
    ):
        if lower.endswith(compound_ext):
            return filename[: -len(compound_ext)], filename[len(filename) - len(compound_ext) :]
    idx = filename.rfind(".")
    if idx > 0:
        return filename[:idx], filename[idx:]
    return filename, ""


def enforce_windows_path_ceiling(
    target_dir: Path,
    filename: str,
    *,
    source_identity: str,
) -> str:
    """Ensure ``target_dir / filename`` plus temp-file overhead stays within 260 chars."""
    validate_output_path_component(filename)
    try:
        dir_str = str(target_dir.resolve())
    except OSError:
        dir_str = os.path.abspath(os.fspath(target_dir))

    if len(dir_str) + 1 + len(filename) + MAX_TEMP_OVERHEAD <= WINDOWS_MAX_PATH:
        return filename

    max_name_len = WINDOWS_MAX_PATH - len(dir_str) - 1 - MAX_TEMP_OVERHEAD
    if max_name_len < 16:
        raise ValueError(
            f"Output directory path leaves insufficient room for Windows 260-char safety: {dir_str}"
        )

    stem, ext = _split_derivative_name(filename)
    digest = hashlib.sha256(f"{source_identity}|{filename}".encode("utf-8")).hexdigest()[:8]
    keep_len = max_name_len - len(ext) - 1 - len(digest)
    if keep_len < 1:
        raise ValueError(
            f"Output extension {ext!r} exceeds available Windows 260-char filename budget in {dir_str}"
        )
    short_stem = stem[:keep_len].rstrip(" .") or "item"
    truncated = f"{short_stem}_{digest}{ext}"
    validate_output_path_component(truncated)
    return truncated


def _read_claims(state_path: Path) -> dict[str, str]:
    if not state_path.is_file():
        return {}
    try:
        raw = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    entries = raw.get("claims")
    if not isinstance(entries, dict):
        return {}
    return {
        str(k): str(v)
        for k, v in entries.items()
        if isinstance(k, str) and isinstance(v, str)
    }


def _write_claims_atomic(state_path: Path, claims: dict[str, str]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_name(
        f".{state_path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    )
    try:
        payload = {"format_version": 1, "claims": claims}
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
            encoding="utf-8",
        )
        os.replace(tmp_path, state_path)
    finally:
        tmp_path.unlink(missing_ok=True)


def claimed_paths_for_source_prefix(
    base_dir: Path,
    source_prefix: str,
) -> list[Path]:
    """Return resolved existing paths under ``base_dir`` claimed by ``source_prefix``."""
    state_path = base_dir / DERIVATIVE_LAYOUT_FILENAME
    if not state_path.is_file():
        return []
    with _layout_transaction_lock(state_path):
        claims = _read_claims(state_path)
    matched: list[Path] = []
    for rel_key, owner in claims.items():
        if owner.startswith(source_prefix):
            try:
                candidate = resolve_output_path(base_dir, rel_key)
            except ValueError:
                continue
            if candidate.exists():
                matched.append(candidate)
    return matched


@dataclass(frozen=True)
class DerivativeClaimRequest:
    """Descriptor for one derivative output path claim in a batch."""

    base_dir: Path
    rel_dir: Path
    filename: str
    source_identity: str


def _prepare_claim_parts(
    base_dir: Path,
    rel_dir: Path,
    filename: str,
    *,
    source_identity: str,
) -> tuple[Path, Path, Path, str]:
    rel_clean = Path(".") if str(rel_dir) in ("", ".") else rel_dir
    rel_target = rel_clean / filename if rel_clean != Path(".") else Path(filename)
    candidate = resolve_output_path(base_dir, rel_target)
    safe_name = enforce_windows_path_ceiling(
        candidate.parent,
        candidate.name,
        source_identity=source_identity,
    )
    if safe_name != candidate.name:
        rel_target = rel_clean / safe_name if rel_clean != Path(".") else Path(safe_name)
        candidate = resolve_output_path(base_dir, rel_target)
    return rel_clean, rel_target, candidate, safe_name


def _allocate_claim_path(
    base_dir: Path,
    rel_clean: Path,
    rel_target: Path,
    candidate: Path,
    safe_name: str,
    claims: dict[str, str],
    *,
    source_identity: str,
    filename: str,
) -> tuple[Path, str, bool]:
    """Resolve an unclaimed or matching-owner path against ``claims``.

    Returns ``(resolved_path, rel_key, is_new_claim)``.
    """
    rel_key = rel_target.as_posix().casefold()
    owner = claims.get(rel_key)
    if owner == source_identity:
        return candidate, rel_key, False
    if owner is None and not candidate.exists():
        return candidate, rel_key, True

    # Case-insensitive path collision with a different source or untracked pre-existing file.
    stem, ext = _split_derivative_name(safe_name)
    for hash_len in (8, 16):
        digest = hashlib.sha256(source_identity.encode("utf-8")).hexdigest()[:hash_len]
        disambig_raw = f"{stem}__{digest}{ext}"
        disambig_name = enforce_windows_path_ceiling(
            candidate.parent,
            disambig_raw,
            source_identity=source_identity,
        )
        disambig_rel = (
            rel_clean / disambig_name
            if rel_clean != Path(".")
            else Path(disambig_name)
        )
        disambig_key = disambig_rel.as_posix().casefold()
        disambig_path = resolve_output_path(base_dir, disambig_rel)
        d_owner = claims.get(disambig_key)
        if d_owner == source_identity:
            return disambig_path, disambig_key, False
        if d_owner is None and not disambig_path.exists():
            return disambig_path, disambig_key, True

    raise ValueError(
        f"Unable to allocate unique derivative output path for {filename!r} under {base_dir}"
    )


class DerivativeLayoutSession:
    """Batch derivative layout claim updates across objects within one bundle.

    Loads ``.kyouka_derivative_layout.json`` at most once lazily, resolves and
    tracks new claims in memory, and merges + atomically writes dirty claims
    under ``_layout_transaction_lock`` once on ``flush()`` / context exit.
    """

    def __init__(
        self,
        base_dir: Path,
        *,
        lock_timeout: float = DEFAULT_LAYOUT_LOCK_TIMEOUT_SECONDS,
    ) -> None:
        self.base_dir = Path(base_dir)
        self._state_path = self.base_dir / DERIVATIVE_LAYOUT_FILENAME
        try:
            self._resolved_state_path = self._state_path.resolve()
        except OSError:
            self._resolved_state_path = Path(os.path.abspath(os.fspath(self._state_path)))
        self._lock_timeout = float(lock_timeout)
        self._loaded = False
        self._claims: dict[str, str] = {}
        self._dirty_claims: dict[str, str] = {}
        self._preclaimed_paths: dict[str, Path] = {}

    def matches_state_path(self, state_path: Path) -> bool:
        try:
            return state_path.resolve() == self._resolved_state_path
        except OSError:
            return os.path.abspath(os.fspath(state_path)) == os.path.abspath(
                os.fspath(self._state_path)
            )

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        if self._state_path.is_file():
            with _layout_transaction_lock(self._state_path, timeout=self._lock_timeout):
                self._claims = _read_claims(self._state_path)
        else:
            self._claims = {}
        self._loaded = True

    def resolve_and_claim(
        self,
        base_dir: Path,
        rel_clean: Path,
        rel_target: Path,
        candidate: Path,
        safe_name: str,
        *,
        source_identity: str,
        filename: str,
        persist_claim: bool = True,
    ) -> Path:
        if persist_claim and source_identity in self._preclaimed_paths:
            return self._preclaimed_paths[source_identity]
        self._ensure_loaded()
        chosen_path, chosen_key, is_new = _allocate_claim_path(
            base_dir,
            rel_clean,
            rel_target,
            candidate,
            safe_name,
            self._claims,
            source_identity=source_identity,
            filename=filename,
        )
        if is_new and persist_claim:
            self._claims[chosen_key] = source_identity
            self._dirty_claims[chosen_key] = source_identity
        return chosen_path

    def preclaim_batch(
        self,
        requests: Sequence[DerivativeClaimRequest],
    ) -> dict[str, Path]:
        """Atomically reserve all requested derivative paths before disk writes.

        Acquires ``_layout_transaction_lock`` once, reads the latest on-disk
        claims, allocates collision-free paths for every request, writes
        ``.kyouka_derivative_layout.json`` at most once if any claim is new,
        and caches ``source_identity -> Path`` for the session.
        """
        if not requests:
            return {}

        results: dict[str, Path] = {}
        pending: list[tuple[DerivativeClaimRequest, Path, Path, Path, str]] = []
        for req in requests:
            if req.source_identity in self._preclaimed_paths:
                results[req.source_identity] = self._preclaimed_paths[req.source_identity]
                continue
            rel_clean, rel_target, candidate, safe_name = _prepare_claim_parts(
                req.base_dir,
                req.rel_dir,
                req.filename,
                source_identity=req.source_identity,
            )
            state_path = req.base_dir / DERIVATIVE_LAYOUT_FILENAME
            if not self.matches_state_path(state_path):
                # Outside this session's base_dir: fall back to direct locked claim.
                chosen = resolve_and_claim_derivative_path(
                    req.base_dir,
                    req.rel_dir,
                    req.filename,
                    source_identity=req.source_identity,
                    use_layout_registry=True,
                    persist_claim=True,
                    session=None,
                )
                self._preclaimed_paths[req.source_identity] = chosen
                results[req.source_identity] = chosen
                continue
            pending.append((req, rel_clean, rel_target, candidate, safe_name))

        if not pending:
            return results

        with _layout_transaction_lock(self._state_path, timeout=self._lock_timeout):
            latest = _read_claims(self._state_path)
            wrote = False
            for req, rel_clean, rel_target, candidate, safe_name in pending:
                chosen_path, chosen_key, is_new = _allocate_claim_path(
                    req.base_dir,
                    rel_clean,
                    rel_target,
                    candidate,
                    safe_name,
                    latest,
                    source_identity=req.source_identity,
                    filename=req.filename,
                )
                if is_new:
                    latest[chosen_key] = req.source_identity
                    wrote = True
                self._preclaimed_paths[req.source_identity] = chosen_path
                results[req.source_identity] = chosen_path
            if wrote:
                _write_claims_atomic(self._state_path, latest)
            self._claims = latest
            self._loaded = True
        return results

    def flush(self) -> bool:
        """Merge pending claims with the latest on-disk registry once atomically."""
        if not self._dirty_claims:
            return False
        wrote = False
        with _layout_transaction_lock(self._state_path, timeout=self._lock_timeout):
            latest = _read_claims(self._state_path)
            for rel_key, source_identity in self._dirty_claims.items():
                existing = latest.get(rel_key)
                if existing is None:
                    latest[rel_key] = source_identity
                    wrote = True
                elif existing == source_identity:
                    continue
                # If another concurrent process claimed rel_key while this
                # session was active, keep the existing owner intact rather
                # than overwriting its provenance entry.
            if wrote:
                _write_claims_atomic(self._state_path, latest)
            self._claims = latest
            self._dirty_claims.clear()
        return wrote

    def __enter__(self) -> "DerivativeLayoutSession":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if exc_type is not None:
            try:
                self.flush()
            except Exception:
                pass
            return None
        self.flush()
        return None


@contextmanager
def batch_derivative_claims(
    base_dir: Path,
    *,
    lock_timeout: float = DEFAULT_LAYOUT_LOCK_TIMEOUT_SECONDS,
) -> Iterator[DerivativeLayoutSession]:
    """Context manager yielding a per-bundle ``DerivativeLayoutSession``."""
    with DerivativeLayoutSession(base_dir, lock_timeout=lock_timeout) as session:
        yield session


def resolve_and_claim_derivative_path(
    base_dir: Path,
    rel_dir: Path,
    filename: str,
    *,
    source_identity: str,
    use_layout_registry: bool = True,
    persist_claim: bool = True,
    session: DerivativeLayoutSession | None = None,
) -> Path:
    """Resolve a safe derivative path under ``base_dir`` with deterministic collision handling."""
    rel_clean, rel_target, candidate, safe_name = _prepare_claim_parts(
        base_dir,
        rel_dir,
        filename,
        source_identity=source_identity,
    )

    if not use_layout_registry:
        return candidate

    state_path = base_dir / DERIVATIVE_LAYOUT_FILENAME
    if session is not None and session.matches_state_path(state_path):
        return session.resolve_and_claim(
            base_dir,
            rel_clean,
            rel_target,
            candidate,
            safe_name,
            source_identity=source_identity,
            filename=filename,
            persist_claim=persist_claim,
        )

    with _layout_transaction_lock(state_path):
        claims = _read_claims(state_path)
        chosen_path, chosen_key, is_new = _allocate_claim_path(
            base_dir,
            rel_clean,
            rel_target,
            candidate,
            safe_name,
            claims,
            source_identity=source_identity,
            filename=filename,
        )
        if is_new and persist_claim:
            claims[chosen_key] = source_identity
            _write_claims_atomic(state_path, claims)
        return chosen_path


__all__ = [
    "DEFAULT_LAYOUT_LOCK_TIMEOUT_SECONDS",
    "DERIVATIVE_LAYOUT_FILENAME",
    "DerivativeClaimRequest",
    "DerivativeLayoutSession",
    "MAX_TEMP_OVERHEAD",
    "WINDOWS_MAX_PATH",
    "batch_derivative_claims",
    "claimed_paths_for_source_prefix",
    "enforce_windows_path_ceiling",
    "resolve_and_claim_derivative_path",
    "sanitize_bundle_stem",
    "sniff_skel_payload_extension",
]
