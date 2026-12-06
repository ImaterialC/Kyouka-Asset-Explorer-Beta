"""Contain application-generated output paths within the selected output root."""
from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath


_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:")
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


__all__ = ["resolve_output_path", "validate_output_path_component"]
