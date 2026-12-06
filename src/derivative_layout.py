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
from pathlib import Path
from typing import Iterator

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
    if lower.endswith(".atlas.txt"):
        return filename[: -len(".atlas.txt")], ".atlas.txt"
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


def resolve_and_claim_derivative_path(
    base_dir: Path,
    rel_dir: Path,
    filename: str,
    *,
    source_identity: str,
    use_layout_registry: bool = True,
    persist_claim: bool = True,
) -> Path:
    """Resolve a safe derivative path under ``base_dir`` with deterministic collision handling."""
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

    if not use_layout_registry:
        return candidate

    state_path = base_dir / DERIVATIVE_LAYOUT_FILENAME
    rel_key = rel_target.as_posix().casefold()
    with _layout_transaction_lock(state_path):
        claims = _read_claims(state_path)
        owner = claims.get(rel_key)
        if owner == source_identity:
            return candidate
        if owner is None and not candidate.exists():
            if persist_claim:
                claims[rel_key] = source_identity
                _write_claims_atomic(state_path, claims)
            return candidate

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
                return disambig_path
            if d_owner is None and not disambig_path.exists():
                if persist_claim:
                    claims[disambig_key] = source_identity
                    _write_claims_atomic(state_path, claims)
                return disambig_path

    raise ValueError(
        f"Unable to allocate unique derivative output path for {filename!r} under {base_dir}"
    )


__all__ = [
    "DEFAULT_LAYOUT_LOCK_TIMEOUT_SECONDS",
    "DERIVATIVE_LAYOUT_FILENAME",
    "MAX_TEMP_OVERHEAD",
    "WINDOWS_MAX_PATH",
    "claimed_paths_for_source_prefix",
    "enforce_windows_path_ceiling",
    "resolve_and_claim_derivative_path",
    "sanitize_bundle_stem",
    "sniff_skel_payload_extension",
]
