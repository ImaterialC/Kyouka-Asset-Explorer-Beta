"""Resolve Quick Download presets against real manifest contents.

Preset strings are discovery patterns, not guaranteed manifest IDs. This module
turns them into exact manifest-name filters only after at least one matching
download target has been found in the active TruthVersion.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from .files.file_container import compile_filter


@dataclass(frozen=True)
class PresetResolution:
    """Exact manifest selection proven to contain matching downloadable files."""

    manifest_filter: str
    manifest_names: tuple[str, ...]
    target_counts: tuple[int, ...]

    @property
    def total_targets(self) -> int:
        return sum(self.target_counts)


def resolve_preset_targets(
    preset: Mapping[str, str],
    manifests: Iterable[Any],
) -> PresetResolution:
    """Resolve a preset against actual manifest entries, never just its labels.

    Asset manifests are checked with assetbundle_filter because that filter
    chooses downloadable .unity3d files. Sound and movie manifests are checked
    with file_filter because their file targets are audio/video files.
    A manifest is included in the result only when at least one target matches.
    """
    manifest_pattern = str(preset.get("manifest_filter", "")).strip()
    if manifest_pattern == "__CUSTOM__":
        raise ValueError("Custom filters must be entered manually.")

    manifest_regex = compile_filter(manifest_pattern)
    assetbundle_filter = str(preset.get("assetbundle_filter", "")).strip()
    file_filter = str(preset.get("file_filter", "")).strip()

    matched_names: list[str] = []
    target_counts: list[int] = []
    seen: set[str] = set()

    for manifest in manifests:
        name = str(getattr(manifest, "name", "")).strip()
        if not name or name in seen:
            continue
        if manifest_regex is not None and manifest_regex.search(name) is None:
            continue

        manifest_kind = type(manifest).__name__
        if manifest_kind == "Manifest":
            target_pattern = assetbundle_filter
        elif manifest_kind in {"SoundManifest", "MovieManifest"}:
            target_pattern = file_filter
        else:
            continue

        targets = manifest.get_files(target_pattern)
        target_count = len(targets)
        if target_count <= 0:
            continue

        seen.add(name)
        matched_names.append(name)
        target_counts.append(target_count)

    if not matched_names:
        raise ValueError(
            "No downloadable files matched this preset in the active TruthVersion. "
            "Nothing was applied. Load the Manifest Browser and inspect the actual "
            "manifest contents, or use Custom Filters."
        )

    exact_names = "|".join(re.escape(name) for name in matched_names)
    exact_filter = f"^(?:{exact_names})$"
    return PresetResolution(
        manifest_filter=exact_filter,
        manifest_names=tuple(matched_names),
        target_counts=tuple(target_counts),
    )


@dataclass(frozen=True)
class ExactTargetFilters:
    """Exact Download-tab filters for one concrete manifest entry."""

    manifest_filter: str
    assetbundle_filter: str
    file_filter: str
    requires_all_bundle_content: bool = False


def build_exact_target_filters(
    manifest_name: str,
    target_name: str,
) -> ExactTargetFilters:
    """Build a safe, exact target filter for one inspected manifest entry.

    Unity AssetBundles are selected with AssetBundle Filter. Audio/video targets
    are selected with File Filter. For a specifically chosen Unity bundle, the
    caller must use the one-shot all-content profile so a global content profile
    cannot silently suppress the requested bundle.
    """
    manifest = str(manifest_name or "").strip()
    target = str(target_name or "").strip()
    if not manifest:
        raise ValueError("The selected CDN manifest has no name.")
    if not target:
        raise ValueError("The selected manifest entry has no filename.")

    escaped_manifest = re.escape(manifest)
    escaped_target = re.escape(target)
    manifest_filter = f"^(?:{escaped_manifest})$"
    suffix = target.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)
    extension = f".{suffix[-1].casefold()}" if len(suffix) == 2 else ""

    if extension == ".unity3d":
        return ExactTargetFilters(
            manifest_filter=manifest_filter,
            assetbundle_filter=f"^(?:{escaped_target})$",
            file_filter="",
            requires_all_bundle_content=True,
        )
    if extension in {".awb", ".acb", ".usm"}:
        return ExactTargetFilters(
            manifest_filter=manifest_filter,
            assetbundle_filter="",
            file_filter=f"^(?:{escaped_target})$",
            requires_all_bundle_content=False,
        )
    raise ValueError(
        f"Unsupported manifest target type for '{target}'. "
        "Expected .unity3d, .awb, .acb, or .usm."
    )


__all__ = [
    "ExactTargetFilters",
    "PresetResolution",
    "build_exact_target_filters",
    "resolve_preset_targets",
]
