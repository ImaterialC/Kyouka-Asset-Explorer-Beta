"""Resolve Quick Download presets against real manifest contents.

Preset strings are discovery patterns, not guaranteed manifest IDs. This module
turns them into exact manifest-name filters only after at least one matching
download target has been found in the active TruthVersion.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from .files.cdb_file import CdbFile
from .files.file_container import cdn_root_from_path, compile_filter, filter_files_by_cdn_path


class PresetResolutionError(ValueError):
    """Explain exactly why a quick preset could not be verified for this TruthVersion."""

    def __init__(
        self,
        *,
        preset_label: str,
        manifest_pattern: str,
        checked_manifests: list[tuple[str, str, int]],
    ) -> None:
        self.preset_label = preset_label
        self.manifest_pattern = manifest_pattern
        self.checked_manifests = tuple(checked_manifests)
        if not checked_manifests:
            message = (
                f"No CDN manifest matched the manifest filter '{manifest_pattern}' "
                f"for preset '{preset_label}' in the active TruthVersion. "
                "The preset definition may not match the current manifest naming."
            )
        else:
            details = "; ".join(
                f"{name}: {count} target(s) matched '{target_pattern}'"
                for name, target_pattern, count in checked_manifests[:6]
            )
            if len(checked_manifests) > 6:
                details += f"; plus {len(checked_manifests) - 6} more manifest(s)"
            message = (
                f"No downloadable files matched preset '{preset_label}'. "
                f"Manifest filter: '{manifest_pattern}'. Checked: {details}. "
                "This indicates that the selected target pattern did not match the "
                "files currently listed in those manifest(s)."
            )
        super().__init__(message)


def manifest_cdn_path_filter(manifests: Iterable[Any]) -> str:
    """Return the exact CDN root set represented by selected manifest objects."""
    roots: set[str] = set()
    for manifest in manifests:
        name = str(getattr(manifest, "name", "") or "").strip().casefold()
        kind = type(manifest).__name__
        if kind == "Manifest" or name.endswith("assetmanifest"):
            roots.add("a/")
        elif kind == "SoundManifest" or name == "soundmanifest":
            roots.update(("v/", "b/", "s/"))
        elif kind == "MovieManifest" or name == "movie2manifest":
            roots.add("m/")
        else:
            raise ValueError(
                f"Cannot safely determine the CDN root for manifest '{name or kind}'. "
                "Inspect its manifest type before sending it to Download."
            )
    if not roots:
        raise ValueError("No supported CDN roots were found for the selected manifests.")
    order = ("a/", "v/", "b/", "s/", "m/")
    return "|".join(root for root in order if root in roots)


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

    preset_label = str(preset.get("label", "Quick Target Preset"))
    matched_names: list[str] = []
    target_counts: list[int] = []
    checked_manifests: list[tuple[str, str, int]] = []
    seen: set[str] = set()

    for manifest in manifests:
        name = str(getattr(manifest, "name", "")).strip()
        if not name or name in seen:
            continue
        if manifest_regex is not None and manifest_regex.search(name) is None:
            continue

        manifest_kind = type(manifest).__name__
        target_family = str(preset.get("target_family", "")).strip().casefold()
        if manifest_kind == "Manifest":
            target_pattern = assetbundle_filter
        elif manifest_kind in {"SoundManifest", "MovieManifest"}:
            target_pattern = file_filter
        else:
            continue

        targets = filter_files_by_cdn_path(
            manifest.get_files(target_pattern), str(preset.get("cdn", "*") or "*")
        )
        if target_family == "cdb":
            targets = [item for item in targets if isinstance(item, CdbFile)]
        target_count = len(targets)
        checked_manifests.append((name, target_pattern, target_count))
        if target_count <= 0:
            continue

        seen.add(name)
        matched_names.append(name)
        target_counts.append(target_count)

    if not matched_names:
        raise PresetResolutionError(
            preset_label=preset_label,
            manifest_pattern=manifest_pattern,
            checked_manifests=checked_manifests,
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
    cdn_path_filter: str = "*"


def build_exact_target_filters(
    manifest_name: str,
    target_name: str,
    *,
    raw_cdn_path: str | None = None,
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

    cdn_root = cdn_root_from_path(raw_cdn_path) if raw_cdn_path else ""
    if not cdn_root:
        manifest_key = manifest.casefold()
        if manifest_key == "soundmanifest":
            cdn_root_filter = "v/|b/|s/"
        elif manifest_key == "movie2manifest":
            cdn_root_filter = "m/"
        elif manifest_key.endswith("assetmanifest") or manifest_key == "assetmanifest":
            cdn_root_filter = "a/"
        else:
            cdn_root_filter = "*"
    else:
        cdn_root_filter = cdn_root

    if extension == ".unity3d":
        return ExactTargetFilters(
            manifest_filter=manifest_filter,
            assetbundle_filter=f"^(?:{escaped_target})$",
            file_filter="",
            requires_all_bundle_content=True,
            cdn_path_filter=cdn_root_filter,
        )
    if extension in {".awb", ".acb", ".usm"}:
        return ExactTargetFilters(
            manifest_filter=manifest_filter,
            assetbundle_filter="",
            file_filter=f"^(?:{escaped_target})$",
            requires_all_bundle_content=False,
            cdn_path_filter=cdn_root_filter,
        )
    raise ValueError(
        f"Unsupported manifest target type for '{target}'. "
        "Expected .unity3d, .awb, .acb, or .usm."
    )


__all__ = [
    "ExactTargetFilters",
    "PresetResolution",
    "PresetResolutionError",
    "build_exact_target_filters",
    "manifest_cdn_path_filter",
    "resolve_preset_targets",
]
