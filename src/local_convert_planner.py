"""Local raw-asset discovery and offline conversion job preparation.

Owns deterministic file discovery across mixed file/folder inputs, supported
suffix allowlisting, per-kind conversion-toggle checks, and worker job payload
construction. Worker execution, progress callbacks, and failure persistence stay
in Dataminer.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .config import RuntimeSettings
from .progress_telemetry import canonical_telemetry_target_id

SUPPORTED_LOCAL_CONVERSION_SUFFIXES: frozenset[str] = frozenset(
    {".unity3d", ".awb", ".usm"}
)

LocalConversionJob = tuple[str, str, str, RuntimeSettings, str, bool, str]


@dataclass(frozen=True)
class LocalConversionPlan:
    """Prepared offline conversion inputs ready for worker dispatch."""

    active_settings: RuntimeSettings
    discovered: tuple[Path, ...]
    jobs: tuple[LocalConversionJob, ...]
    telemetry_proc_ids: tuple[str, ...]


def conversion_enabled_for_kind(kind: str, settings: RuntimeSettings) -> bool:
    """Return True when per-type conversion is enabled for ``kind``."""
    if kind == "asset_bundle":
        return settings.should_extract_unity
    if kind == "sound":
        return settings.should_convert_audio
    if kind == "movie":
        return settings.should_convert_video
    return False


def local_asset_kind_for_path(path: Path) -> str:
    """Map a supported local raw-asset path suffix to its pipeline kind."""
    suffix = path.suffix.lower()
    if suffix == ".unity3d":
        return "asset_bundle"
    if suffix == ".awb":
        return "sound"
    return "movie"


def discover_local_conversion_files(paths: Sequence[Path | str]) -> list[Path]:
    """Discover unique supported local raw assets in deterministic order."""
    discovered: list[Path] = []
    seen: set[str] = set()
    for raw in paths:
        path = Path(raw)
        candidates = (
            [path]
            if path.is_file()
            else (sorted(path.rglob("*")) if path.is_dir() else [])
        )
        for child in candidates:
            if (
                not child.is_file()
                or child.suffix.lower() not in SUPPORTED_LOCAL_CONVERSION_SUFFIXES
            ):
                continue
            identity = str(child.resolve()).casefold()
            if identity not in seen:
                seen.add(identity)
                discovered.append(child)
    return discovered


def prepare_local_conversion_plan(
    paths: Sequence[Path | str],
    *,
    file_filter: str = "",
    literal: bool = False,
    settings: RuntimeSettings | None = None,
) -> LocalConversionPlan:
    """Discover local raw assets and construct conversion worker job payloads."""
    active = replace(settings or RuntimeSettings(), enable_convert=True)
    discovered = tuple(discover_local_conversion_files(paths))
    jobs = tuple(
        (
            local_asset_kind_for_path(path),
            str(path),
            str(path.parent),
            active,
            file_filter,
            literal,
            active.asset_content_profile,
        )
        for path in discovered
    )
    telemetry_proc_ids = tuple(
        canonical_telemetry_target_id(
            job[0], str(Path(job[1]).resolve()), "", "local"
        )
        for job in jobs
        if conversion_enabled_for_kind(job[0], active)
    )
    return LocalConversionPlan(
        active_settings=active,
        discovered=discovered,
        jobs=jobs,
        telemetry_proc_ids=telemetry_proc_ids,
    )


def build_local_conversion_record(
    kind: str,
    file_path: Path,
    *,
    file_filter: str,
    literal: bool,
    content_profile: str,
) -> dict[str, Any]:
    """Build a persisted local-conversion failure/resolution record."""
    resolved = str(file_path.resolve())
    return {
        "source": "local",
        "failure_stage": "conversion",
        "kind": kind,
        "raw_path": resolved,
        "local_path": resolved,
        "hash": "",
        "size": file_path.stat().st_size if file_path.is_file() else 0,
        "name": file_path.name,
        "file_filter": file_filter,
        "literal": literal,
        "asset_content_profile": content_profile,
    }
