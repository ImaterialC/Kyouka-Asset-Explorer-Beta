"""Contain application-generated output paths within the selected output root."""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath


_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:")


def resolve_output_path(base_dir: Path | str, relative_path: Path | str) -> Path:
    """Resolve an untrusted manifest/container path beneath the output directory."""
    raw = str(relative_path or "").strip().replace(chr(92), "/")
    if not raw or chr(0) in raw:
        raise ValueError("Output path is empty or contains a NUL character.")
    if raw.startswith("/") or _WINDOWS_DRIVE.match(raw):
        raise ValueError(f"Absolute output paths are not allowed: {raw!r}")

    parsed = PurePosixPath(raw)
    if parsed.is_absolute() or any(part == ".." for part in parsed.parts):
        raise ValueError(f"Output path escapes the selected output directory: {raw!r}")
    parts = tuple(part for part in parsed.parts if part not in {"", "."})
    if not parts:
        raise ValueError("Output path does not identify a file.")

    # Keep the caller's original path spelling (notably Windows long vs short
    # aliases) while validating containment using canonical resolved paths.
    root = Path(base_dir).expanduser()
    resolved_root = root.resolve()
    candidate = root.joinpath(*parts)
    resolved_candidate = candidate.resolve()
    try:
        resolved_candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(
            f"Output path resolves outside the selected output directory: {raw!r}"
        ) from exc
    return candidate


__all__ = ["resolve_output_path"]
