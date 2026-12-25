"""Contain application-generated output paths within the selected output root."""
from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath
from urllib.parse import quote

_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:")
_SQLITE_URI_MODES = frozenset({"ro", "rw", "rwc", "memory"})
_INVALID_WINDOWS_COMPONENT_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')
_WINDOWS_RESERVED_COMPONENT_NAMES = {
    "con",
    "prn",
    "aux",
    "nul",
    "conin$",
    "conout$",
}
_WINDOWS_RESERVED_NUMBERED_NAME = re.compile(r"^(?:com|lpt)[1-9¹²³]$")



def _validate_windows_component(component: str) -> None:
    """Reject names that Windows cannot safely represent as ordinary files."""
    if component.endswith((" ", ".")):
        raise ValueError(
            f"Output path component cannot end with a space or period: {component!r}"
        )
    if _INVALID_WINDOWS_COMPONENT_CHARS.search(component):
        raise ValueError(
            f"Output path component contains a character not allowed on Windows: {component!r}"
        )

    # Windows reserves DOS device basenames even when an extension is present.
    device_stem = component.split(".", 1)[0].rstrip(" .").casefold()
    if (
        device_stem in _WINDOWS_RESERVED_COMPONENT_NAMES
        or _WINDOWS_RESERVED_NUMBERED_NAME.fullmatch(device_stem)
    ):
        raise ValueError(
            f"Windows reserved device names cannot be used in output paths: {component!r}"
        )


def validate_output_path_component(component: str) -> str:
    """Validate one output filename component without resolving its parent path."""
    value = str(component or "")
    if not value or value in {".", ".."} or "/" in value or chr(92) in value:
        raise ValueError(f"Invalid output path component: {value!r}")
    _validate_windows_component(value)
    return value


def _normalize_resolved_path(path: Path) -> Path:
    """Normalize transient Windows extended-length prefixes from Path.resolve()."""
    if os.name == "nt":
        raw = str(path)
        if raw[:8].upper() == "\\\\?\\UNC\\":
            return Path("\\\\" + raw[8:])
        if raw.startswith("\\\\?\\"):
            return Path(raw[4:])
    return path


def resolve_output_path(base_dir: Path | str, relative_path: Path | str) -> Path:
    """Resolve an untrusted manifest/container path beneath the output directory."""
    raw = str(relative_path or "").replace(chr(92), "/")
    if not raw or not raw.strip() or chr(0) in raw:
        raise ValueError("Output path is empty or contains a NUL character.")
    if raw.startswith("/") or _WINDOWS_DRIVE.match(raw):
        raise ValueError(f"Absolute output paths are not allowed: {raw!r}")

    parsed = PurePosixPath(raw)
    if parsed.is_absolute() or any(part == ".." for part in parsed.parts):
        raise ValueError(f"Output path escapes the selected output directory: {raw!r}")
    parts = tuple(part for part in parsed.parts if part not in {"", "."})
    if not parts:
        raise ValueError("Output path does not identify a file.")
    for part in parts:
        _validate_windows_component(part)

    # Keep the caller's original path spelling (notably Windows long vs short
    # aliases) while validating containment using canonical resolved paths.
    root = Path(base_dir).expanduser()
    resolved_root = _normalize_resolved_path(root.resolve())
    candidate = root.joinpath(*parts)
    resolved_candidate = _normalize_resolved_path(candidate.resolve())
    try:
        resolved_candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(
            f"Output path resolves outside the selected output directory: {raw!r}"
        ) from exc
    return candidate


def _validate_unc_remainder(unc_remainder: str, original: str) -> None:
    """Validate `<host>/<share...>` structure for a Windows UNC path."""
    host, sep, path_part = unc_remainder.partition("/")
    share = path_part.partition("/")[0]
    if (
        not host
        or not sep
        or not share
        or host in {".", "..", "?"}
        or any(ch in host for ch in "?#% \t\r\n")
    ):
        raise ValueError(f"Malformed UNC path for SQLite URI: {original!r}")


def _strip_windows_extended_prefix(raw_path: str) -> str:
    """Normalize a resolved filesystem path string for RFC 8089 / SQLite file URIs.

    Strips Windows Win32 extended-length prefixes (``\\\\?\\UNC\\`` before
    ``\\\\?\\<Drive>:\\``), converts backslashes to forward slashes, and fails
    closed on unsupported Win32 device/volume namespaces or relative paths.
    """
    if not raw_path or "\x00" in raw_path:
        raise ValueError(f"SQLite file URI path is empty or contains a NUL byte: {raw_path!r}")

    slashed = raw_path.replace("\\", "/")

    # Extended UNC must be checked before extended drive or generic //?/ rejection.
    if slashed[:8].upper() == "//?/UNC/":
        unc_rest = slashed[8:]
        _validate_unc_remainder(unc_rest, raw_path)
        return "//" + unc_rest

    if (
        slashed.startswith("//?/")
        and len(slashed) >= 7
        and slashed[4].isascii()
        and slashed[4].isalpha()
        and slashed[5:7] == ":/"
    ):
        return slashed[4:]

    if slashed.startswith("//?/") or slashed == "//?":
        raise ValueError(f"Unsupported Windows extended path for SQLite URI: {raw_path!r}")

    if slashed.startswith("//./") or slashed == "//.":
        raise ValueError(f"Unsupported Windows device path for SQLite URI: {raw_path!r}")

    if slashed.startswith("//"):
        _validate_unc_remainder(slashed[2:], raw_path)
        return slashed

    if (
        len(slashed) >= 3
        and slashed[0].isascii()
        and slashed[0].isalpha()
        and slashed[1:3] == ":/"
    ):
        return slashed

    if slashed.startswith("/"):
        return slashed

    raise ValueError(f"SQLite file URI requires an absolute path: {raw_path!r}")


def build_sqlite_file_uri(
    path: Path | str,
    *,
    mode: str = "ro",
    immutable: bool = False,
    resolve: bool = True,
) -> str:
    """Build an RFC 8089 / SQLite ``file:`` URI without ``//%3F/`` authority bugs."""
    if mode not in _SQLITE_URI_MODES:
        raise ValueError(f"Unsupported SQLite URI mode: {mode!r}")

    target: Path | str = Path(path).expanduser().resolve() if resolve else path
    normalized = _strip_windows_extended_prefix(os.fspath(target))

    if (
        len(normalized) >= 3
        and normalized[0].isascii()
        and normalized[0].isalpha()
        and normalized[1:3] == ":/"
    ):
        drive = normalized[:2]
        encoded_path = quote(normalized[2:], safe="/")
        base_uri = f"file:///{drive}{encoded_path}"
    elif normalized.startswith("//"):
        host, _, path_part = normalized[2:].partition("/")
        encoded_path = quote("/" + path_part, safe="/")
        base_uri = f"file://{host}{encoded_path}"
    else:
        encoded_path = quote(normalized, safe="/")
        base_uri = f"file://{encoded_path}"

    query = f"mode={mode}&immutable=1" if immutable else f"mode={mode}"
    return f"{base_uri}?{query}"


__all__ = [
    "build_sqlite_file_uri",
    "resolve_output_path",
    "validate_output_path_component",
]
