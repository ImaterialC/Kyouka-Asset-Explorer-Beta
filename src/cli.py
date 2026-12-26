#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
src/cli.py
==========
Interactive CLI for PriconneRe:TL — Kyouka: Asset Explorer (Beta).
Eliminates manual script editing, integrates the Cygames asset glossary,
provides upfront download/converter configuration, dry-run previews,
and failed-download retries.
"""

from __future__ import annotations

import argparse
import math
import sys

from . import __version__
from .bundle_content_index import BundleContentProfile
from .config import (
    Config,
    DownloadMode,
    RuntimeSettings,
    SETTINGS_PATH,
    LEGACY_SETTINGS_PATH,
    normalize_image_format,
)
from .dataminer import DataminePreview, Dataminer, DatamineSummary
from .files.file_container import compile_filter
from .glossary import (
    ASSET_GLOSSARY,
    decode_unit_id,
    explain_asset_name,
    explain_manifest_name,
    search_glossary,
)
from .preset_resolver import resolve_preset_targets

PRESETS: list[dict[str, str]] = [
    {
        "label": "Master Data (CDB) — Raw CDN acquisition",
        "manifest_filter": "assetmanifest",
        "assetbundle_filter": r"^masterdata_master_.*\.cdb(?:\.sig)?$",
        "file_filter": "",
        "target_family": "cdb",
        "cdn": "a/",
        "desc": (
            "Acquire only live-manifest Master Data CDB files and .sig companions as opaque raw bytes. "
            "Preview is required; exact manifest size and content MD5 are verified. No Unity parsing, "
            "decryption, or conversion is performed."
        ),
    },
    {
        "label": "Story Dialogue Scripts (storydata -> .json)",
        "manifest_filter": r"^storydata2_assetmanifest$",
        "assetbundle_filter": r"^storydata_\d+\.unity3d$",
        "file_filter": "",
        "cdn": "a/",
        "desc": (
            "ADV story dialogue script bundles only (~9,541 targets / ~76.9 MiB; excludes CGs, Spine, "
            "and movie subtitles). Pair with Storydata (.json) conversion."
        ),
    },
    {
        "label": "Movie Subtitles (storydata_movie_)",
        "manifest_filter": r"^storydata2_assetmanifest$",
        "assetbundle_filter": r"^storydata_movie_",
        "file_filter": "",
        "cdn": "a/",
        "desc": (
            "Anime and cutscene subtitle bundles from storydata2_assetmanifest (~477 targets / ~1.17 MiB). "
            "Enable Storydata (.json) or TextAssets (.txt) conversion to export .subtitle.json files."
        ),
    },
    {
        "label": "UI & System Text (consttext)",
        "manifest_filter": r"^consttext2_assetmanifest$",
        "assetbundle_filter": r"^consttext_consttext\.unity3d$",
        "file_filter": "",
        "cdn": "a/",
        "desc": (
            "UI and system constant text bundle from consttext2_assetmanifest (~1 target / ~0.19 MiB). "
            "Enable TextAssets (.txt) conversion to export structured .consttext.json files alongside TextAssets."
        ),
    },
    {
        "label": "Bond Dialogue (lipsync_love_)",
        "manifest_filter": r"^lipsyncothers2_assetmanifest$",
        "assetbundle_filter": r"^lipsyncothers_lipsync_love_\d+\.unity3d$",
        "file_filter": "",
        "cdn": "a/",
        "desc": (
            "Character bond dialogue bundles from lipsyncothers2_assetmanifest (~356 targets / ~1.5 MiB). "
            "Narrow AssetBundle Filter to a unit ID (e.g. 1413) or swap 'love' for 'gacha' (~356 targets). "
            "Enable TextAssets (.txt) conversion to export structured .lipsync.json files."
        ),
    },
    {
        "label": "NGUI UI Texture Atlases (atlasngui)",
        "manifest_filter": r"^atlasngui2_assetmanifest$",
        "assetbundle_filter": r"^atlasngui_",
        "file_filter": "",
        "cdn": "a/",
        "desc": (
            "NGUI UI texture atlas bundles from atlasngui2_assetmanifest (~580 targets / ~138.4 MiB). "
            "Enable Images conversion to export sprite textures and .atlas.json metadata."
        ),
    },
    {
        "label": "Story & Bond CG Illustrations (storydata_still_*)",
        "manifest_filter": r"^storydata2_assetmanifest$",
        "assetbundle_filter": r"^storydata_still_",
        "file_filter": "",
        "cdn": "a/",
        "desc": (
            "Static story and character bond CG illustrations only (~3,232 targets / ~714.7 MiB; "
            "excludes Spine animated stills). Enable Images (.png/.webp); use Explorer for one character."
        ),
    },
    {
        "label": "Visual Novel Backgrounds (bg_bg_*)",
        "manifest_filter": r"^bg2_assetmanifest$",
        "assetbundle_filter": r"^bg_bg_",
        "file_filter": "",
        "cdn": "a/",
        "desc": (
            "Story and menu background bundles only (~5,638 targets / ~1,372.2 MiB; excludes unit stills "
            "and profile cards). Enable Images (.png/.webp) conversion."
        ),
    },
    {
        "label": "Spine2D Chibi Rigs (spine)",
        "manifest_filter": r"^spine2_assetmanifest$",
        "assetbundle_filter": r"^spine_",
        "file_filter": "",
        "cdn": "a/",
        "desc": (
            "2D chibi skeletal animation bundles from spine2_assetmanifest (~8,563 targets / ~856.4 MiB). "
            "Use the Spine tab to assemble .skel rigs, or use Explorer for a single character."
        ),
    },
    {
        "label": "Character Voice Audio (v/ - vo_*)",
        "manifest_filter": r"^soundmanifest$",
        "assetbundle_filter": "",
        "file_filter": r"^vo_",
        "cdn": "v/",
        "desc": (
            "Story dialogue and character voice audio (.acb/.awb). Very large set (~25,038 targets / "
            "~30.2 GiB): narrow File Filter (e.g. ^vo_cmn_ or Unit ID) or use Explorer for one character."
        ),
    },
    {
        "label": "Background Music / BGM (b/ - bgm_*)",
        "manifest_filter": r"^soundmanifest$",
        "assetbundle_filter": "",
        "file_filter": r"^bgm_",
        "cdn": "b/",
        "desc": (
            "Game background music (.acb/.awb) from soundmanifest (~2,504 targets / ~4.0 GiB). "
            "Enable Audio (.wav) and configure Audio Codec via Settings -> Auto-Detect to convert."
        ),
    },
    {
        "label": "Sound Effects / SE (s/ - se_*)",
        "manifest_filter": r"^soundmanifest$",
        "assetbundle_filter": "",
        "file_filter": r"^se_",
        "cdn": "s/",
        "desc": (
            "UI, battle, and cutscene sound effects (.acb/.awb; ~3,345 targets / ~1.5 GiB; excludes "
            "ambient loops). Enable Audio (.wav) with vgmstream-cli to convert."
        ),
    },
    {
        "label": "Union Burst Cut-Ins (m/ - cutin_*)",
        "manifest_filter": r"^movie2manifest$",
        "assetbundle_filter": "",
        "file_filter": r"^cutin_",
        "cdn": "m/",
        "desc": (
            "Character Union Burst cut-in videos (.usm) from movie2manifest (~375 targets / ~993.5 MiB). "
            "Enable Video (.mp4) with UsmToolkit to convert. For per-character 3*/6* character_* "
            "animations or one character, use Explorer's UB / Char chip."
        ),
    },
    {
        "label": "Story Cutscene Videos (m/ - story_*)",
        "manifest_filter": r"^movie2manifest$",
        "assetbundle_filter": "",
        "file_filter": r"^story_",
        "cdn": "m/",
        "desc": (
            "Anime and story cutscene videos (.usm) from movie2manifest. Very large set (~1,057 targets / "
            "~63.7 GiB): preview or add a File Filter first, or pick episodes in Explorer; subtitles live "
            "in Movie Subtitles."
        ),
    },
    {
        "label": "All CDN Targets (* — clear filters)",
        "manifest_filter": "__CUSTOM__",
        "assetbundle_filter": "",
        "file_filter": "",
        "cdn": "*",
        "desc": "Desktop UI: clear all target filters and include every CDN root. CLI: enter custom filters manually.",
    },
]


def _compose_preset_extra_filter(base_filter: str, extra: str) -> str:
    """Safely narrow a preset regex with an additional CLI pattern.

    Validates ``base_filter`` and ``extra`` standalone, anchors and isolates
    both sides in lookaheads so top-level ``|``, ``$``-anchored bases, and
    unanchored bases all compose cleanly, and validates the final regex.
    """
    cleaned_extra = str(extra or "").strip()
    cleaned_base = str(base_filter or "").strip()
    if cleaned_base:
        compile_filter(cleaned_base)
    if not cleaned_extra:
        return cleaned_base
    compile_filter(cleaned_extra)
    if not cleaned_base:
        return cleaned_extra
    composed = f"^(?=.*?(?:{cleaned_base}))(?=.*?(?:{cleaned_extra}))"
    compile_filter(composed)
    return composed


def _format_bytes(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0 B"
    units = ("B", "KB", "MB", "GB", "TB")
    size = float(num_bytes)
    for unit in units:
        if size < 1024.0 or unit == units[-1]:
            return f"{size:.2f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{num_bytes} B"


def _ask_yes_no(prompt: str, default: bool) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        ans = input(f"{prompt} [{hint}]: ").strip().lower()
        if not ans:
            return default
        if ans in {"y", "yes", "ya"}:
            return True
        if ans in {"n", "no"}:
            return False
        print("  Enter 'y' or 'n'.")


def _tool_status(path_exists: bool) -> str:
    return "AVAILABLE" if path_exists else "NOT FOUND"


def _print_settings_banner(settings: RuntimeSettings) -> None:
    mode_desc = {
        DownloadMode.SKIP: "SKIP when size matches (automatically redownload if corrupted)",
        DownloadMode.SKIP_ANY: "SKIP all existing files (fastest)",
        DownloadMode.REDOWNLOAD: "REDOWNLOAD and overwrite all files",
    }[settings.mode]

    if not settings.enable_convert:
        conv_desc = "OFF (raw downloads only)"
    else:
        enabled: list[str] = []
        if settings.convert_images:
            enabled.append(f"Image({settings.image_format})")
        if settings.convert_storydata:
            enabled.append("Storydata(.json)")
        if settings.convert_text:
            enabled.append("TextAssets(.txt)")
        if settings.convert_spine:
            enabled.append("Spine(.cysp)")
        if settings.convert_audio:
            enabled.append("Audio(.wav)")
        if settings.convert_video:
            enabled.append("Video(.mp4)")
        conv_desc = "ON -> " + (", ".join(enabled) if enabled else "no conversion types enabled")

    ver_desc = str(settings.version) if settings.version else "Auto-detect latest"
    print("\n------------------------------------------------------------")
    print("  ACTIVE SETTINGS (kyouka_config.json)")
    print("------------------------------------------------------------")
    print(f"  Output Folder  : {settings.resolve_output_dir().resolve()}")
    print(f"  Existing File Mode : {mode_desc}")
    print(f"  Converter      : {conv_desc}")
    print(
        f"  Asset Content  : {BundleContentProfile.label(settings.asset_content_profile)} "
        f"(strict cache-only={settings.skip_unindexed_content_bundles})"
    )
    print(
        f"  Stability       : workers={settings.max_workers}, "
        f"timeout={settings.connect_timeout}s/{settings.read_timeout}s, "
        f"retry={settings.max_retries}x"
    )
    print(f"  TruthVersion   : {ver_desc}")
    print("------------------------------------------------------------")


def configure_settings_wizard(settings: RuntimeSettings) -> RuntimeSettings:
    print("\n================ INITIAL SETTINGS ================")

    out_in = input(f"\n[0] Output folder for downloaded files [{settings.output_dir}]: ").strip()
    if out_in:
        settings.output_dir = out_in

    print("\n[1] Handling files that have already been downloaded:")
    print("    (1) Skip if the file exists and its size matches (redownload if corrupted) [Recommended]")
    print("    (2) Skip all existing files without checking their size (fastest)")
    print("    (3) Redownload and overwrite all files")
    mode_map = {
        "1": DownloadMode.SKIP.value,
        "2": DownloadMode.SKIP_ANY.value,
        "3": DownloadMode.REDOWNLOAD.value,
    }
    rev_map = {v: k for k, v in mode_map.items()}
    cur_mode_key = rev_map.get(settings.download_mode, "1")
    choice = input(f"    Choose [1-3, default {cur_mode_key}]: ").strip() or cur_mode_key
    settings.download_mode = mode_map.get(choice, DownloadMode.SKIP.value)

    print("\n[2] Conversion Settings (disabled unless explicitly enabled):")
    settings.enable_convert = _ask_yes_no(
        "    Enable automatic conversion after downloads finish?",
        settings.enable_convert,
    )
    if settings.enable_convert:
        vgm_ok = settings.resolve_vgmstream_path() is not None
        usm_path = settings.resolve_usmtoolkit_path()
        usm_adx_ok = (
            usm_path is not None
            and settings.resolve_usmtoolkit_adx_vgmstream_path(usm_path) is not None
        )
        if usm_path is None:
            usm_status_label = "not detected"
        elif usm_adx_ok:
            usm_status_label = "ready"
        else:
            usm_status_label = "partial (missing vgmstream\\test.exe for ADX audio)"
        settings.convert_images = _ask_yes_no(
            f"      - Convert Unity Images (.unity3d -> {settings.image_format})?",
            settings.convert_images,
        )
        if settings.convert_images:
            fmt = (
                input(f"        Image format (.png / .webp / .jpg) [{settings.image_format}]: ").strip()
                or settings.image_format
            )
            try:
                fmt = normalize_image_format(fmt)
            except ValueError as exc:
                try:
                    current_format = normalize_image_format(settings.image_format)
                except ValueError:
                    current_format = ".png"
                print(f"        {exc} Keeping {current_format}.")
                fmt = current_format
            settings.image_format = fmt
            Config.image_format = fmt
        settings.convert_storydata = _ask_yes_no(
            "      - Convert Storydata Dialog (.unity3d -> .json)?",
            settings.convert_storydata,
        )
        settings.convert_text = _ask_yes_no(
            "      - Extract ordinary Unity TextAssets (.unity3d -> .txt)?",
            settings.convert_text,
        )
        settings.convert_spine = _ask_yes_no(
            "      - Extract Spine .cysp objects separately?",
            settings.convert_spine,
        )
        settings.convert_audio = _ask_yes_no(
            f"      - Convert Audio (.awb -> .wav) [vgmstream: {_tool_status(vgm_ok)}]?",
            settings.convert_audio,
        )
        settings.convert_video = _ask_yes_no(
            f"      - Convert Video (.usm -> .mp4) [UsmToolkit: {usm_status_label}]?",
            settings.convert_video,
        )

    print("\n[3] AssetBundle Content Filter:")
    profile_values = BundleContentProfile.choices()
    for idx, profile in enumerate(profile_values, start=1):
        print(f"    ({idx}) {BundleContentProfile.label(profile)}")
    current_profile = (
        profile_values.index(settings.asset_content_profile) + 1
        if settings.asset_content_profile in profile_values
        else 1
    )
    profile_choice = input(
        f"    Choose [1-{len(profile_values)}; default {current_profile}]: "
    ).strip()
    if profile_choice.isdigit() and 1 <= int(profile_choice) <= len(profile_values):
        settings.asset_content_profile = profile_values[int(profile_choice) - 1]
    settings.skip_unindexed_content_bundles = _ask_yes_no(
        "    Strict cache-only mode? Skip unknown bundles instead of one-time download/inspection",
        settings.skip_unindexed_content_bundles,
    )
    print(
        "    Note: the first scan must download unknown .unity3d containers once. "
        "A mixed bundle can still contain textures even when only text/story objects are extracted. "
        "Bundles with unparsed MonoBehaviour/ScriptableObject candidates are retained safely but not parsed."
    )

    print("\n[4] Stability Settings (reduce freezes and crashes):")
    w_in = input(
        f"    Number of parallel download workers (1 = safest; 2-4 recommended) [{settings.max_workers}]: "
    ).strip()
    if w_in.isdigit():
        settings.max_workers = max(1, min(12, int(w_in)))

    c_in = input(
        f"    Number of parallel conversion / parse processes (1-8) [{settings.max_convert_workers}]: "
    ).strip()
    if c_in.isdigit():
        settings.max_convert_workers = max(1, min(8, int(c_in)))

    t_in = input(f"    Read timeout per file (seconds) [{settings.read_timeout}]: ").strip()
    if t_in.isdigit():
        settings.read_timeout = max(5, int(t_in))

    r_in = input(f"    Number of retries after a failure [{settings.max_retries}]: ").strip()
    if r_in.isdigit():
        settings.max_retries = max(0, min(10, int(r_in)))

    v_hint = str(settings.version) if settings.version else "auto"
    v_in = input(
        f"    Manual TruthVersion (enter a number or 'auto' for automatic detection) [{v_hint}]: "
    ).strip()
    if v_in.lower() == "auto":
        settings.version = None
    elif v_in.isdigit():
        settings.version = int(v_in)

    settings.save()
    print(f"\n[OK] Settings saved to {SETTINGS_PATH.resolve()}.")
    return settings


def _print_summary(summary: DatamineSummary) -> None:
    print("\n================ TASK SUMMARY ================")
    print(f"  Total Target      : {summary.total_targets}")
    print(f"  Downloaded : {summary.downloaded}")
    print(f"  Skipped : {summary.skipped}")
    print(f"  Download Failures    : {summary.failed_downloads}")
    print(f"  Excluded by Except   : {summary.excluded_targets}")
    print(f"  Content-filtered bundles: {summary.content_filtered_bundles}")
    print(f"  New content indexes   : {summary.content_indexed_bundles}")
    print(f"  Content scan warnings : {summary.content_scan_failures}")
    print(f"  Unknown skipped (cache-only): {summary.unknown_content_skipped}")
    if summary.converted or summary.skipped_convert or summary.failed_converts:
        print(f"  Converted : {summary.converted}")
        print(f"  Conversion Skips : {summary.skipped_convert}")
        print(f"  Conversion Failures    : {summary.failed_converts}")
    if summary.cancelled:
        print("  Status            : Cancelled by user (Ctrl+C)")
    if summary.failed_downloads > 0:
        print("  Info              : Failed files were recorded in 'failed_tasks.json' (use the Retry menu).")
    print("==================================================")


def _confirm_and_run(
    dm: Dataminer,
    settings: RuntimeSettings,
    *,
    manifest_filter: str,
    assetbundle_filter: str,
    file_filter: str,
    except_filter: str = "",
    literal: bool = False,
    cdn_path_filter: str = "*",
) -> None:
    print("\nChecking manifests and counting target files (preview)...")
    preview: DataminePreview = dm.preview_targets(
        manifest_filter=manifest_filter,
        assetbundle_filter=assetbundle_filter,
        file_filter=file_filter,
        except_filter=except_filter,
        literal=literal,
        cdn_path_filter=cdn_path_filter,
        settings=settings,
    )

    print(f"\nMatching manifests ({len(preview.matched_manifests)}):")
    for mname in preview.matched_manifests[:12]:
        print(f"  - {mname:<32} | {explain_manifest_name(mname)}")
    if len(preview.matched_manifests) > 12:
        print(f"  ... and {len(preview.matched_manifests) - 12} more manifests.")

    print(
        f"\nMatching files : {preview.total_files} "
        f"(Bundle: {len(preview.bundles)}, Audio: {len(preview.sounds)}, Video: {len(preview.movies)})"
    )
    print(f"Excluded by Except: {preview.excluded_targets}")
    print(f"Content profile  : {BundleContentProfile.label(preview.content_profile)}")
    print(f"Cached non-match : {preview.content_filtered_bundles} bundle(s) skipped before download")
    print(f"Unknown bundles  : {preview.unknown_content_bundles} queued for one-time scan")
    print(f"Strict skipped   : {preview.unknown_content_skipped} unindexed bundle(s)")
    if preview.content_scan_failures:
        print(f"Scan warnings    : {preview.content_scan_failures}")
    print(f"Estimated size  : {_format_bytes(preview.total_bytes)}")
    if preview.unknown_content_bundles:
        print(
            "Note: first-use candidates must be downloaded once to inspect their internal Unity objects. "
            "After indexing, known image-only/Spine-only bundles can be skipped before download."
        )

    if preview.total_files == 0:
        print("No files matched the selected filters.")
        return

    sample_names = (
        [b.name for b in preview.bundles[:5]]
        + [s.name for s in preview.sounds[:5]]
        + [m.name for m in preview.movies[:5]]
    )[:6]
    print("Sample files:")
    for name in sample_names:
        print(f"  * {name}")

    if not _ask_yes_no("\nContinue downloading with the active settings?", True):
        print("Cancelled.")
        return

    summary = dm.datamine(
        manifest_filter=manifest_filter,
        assetbundle_filter=assetbundle_filter,
        file_filter=file_filter,
        except_filter=except_filter,
        literal=literal,
        cdn_path_filter=cdn_path_filter,
        settings=settings,
        preview=preview,
    )
    _print_summary(summary)


def _preset_download_menu(dm: Dataminer, settings: RuntimeSettings) -> None:
    print("\n================ SELECT DOWNLOAD TARGET ================")
    print("Presets are verified against the active TruthVersion and restricted to their CDN root path.")
    for idx, preset in enumerate(PRESETS, start=1):
        print(f"  [{idx:>2}] [{preset['cdn']:<2}] {preset['label']}")
        print(f"            {preset['desc']}")
    print("  [ 0] Back")

    raw = input(f"\nChoose a number [0-{len(PRESETS)}]: ").strip()
    if raw == "0" or not raw:
        return
    if not raw.isdigit() or not (1 <= int(raw) <= len(PRESETS)):
        print("Invalid selection.")
        return

    selected = PRESETS[int(raw) - 1]
    if selected["manifest_filter"] == "__CUSTOM__":
        print("\nTips: Use Python regular expressions, or leave the field empty to match everything.")
        print("      Example manifests: bg, storydata, event, spine, unit, icon, sound, movie")
        manifest_filter = input("  manifest_filter    : ").strip()
        assetbundle_filter = input("  assetbundle_filter : ").strip()
        file_filter = input("  file_filter        : ").strip()
    else:
        try:
            candidates = dm.get_manifests(
                selected["manifest_filter"],
                base_dir=settings.resolve_output_dir(),
            )
            resolution = resolve_preset_targets(selected, candidates)
        except Exception as exc:
            print(f"Preset could not be verified against the active CDN: {exc}")
            print("No download was started. Use the Manifest Browser or Custom Filters.")
            return

        manifest_filter = resolution.manifest_filter
        assetbundle_filter = selected["assetbundle_filter"]
        file_filter = selected["file_filter"]
        print(
            f"Verified {resolution.total_targets:,} target(s) across "
            f"{len(resolution.manifest_names)} exact manifest(s): "
            f"{', '.join(resolution.manifest_names[:5])}"
        )
        if selected.get("target_family") == "cdb":
            print("Stage A Master Data (CDB) targets are locked to exact .cdb/.sig files.")
        else:
            extra = input(
                "Optional additional name pattern (bundle filename for a/ assets; target filename for audio/video; leave blank for all): "
            ).strip()
            if extra:
                try:
                    if selected["cdn"] in ("v/", "b/", "s/", "m/"):
                        file_filter = _compose_preset_extra_filter(file_filter, extra)
                    else:
                        assetbundle_filter = _compose_preset_extra_filter(
                            assetbundle_filter, extra
                        )
                except ValueError as exc:
                    print(f"Invalid additional name pattern: {exc}")
                    print("No download was started.")
                    return

    if selected.get("target_family") == "cdb":
        except_filter = ""
    else:
        except_filter = input(
            "Optional Except keywords (comma-separated; matching downloadable filenames are skipped): "
        ).strip()
    _confirm_and_run(
        dm,
        settings,
        manifest_filter=manifest_filter,
        assetbundle_filter=assetbundle_filter,
        file_filter=file_filter,
        except_filter=except_filter,
        cdn_path_filter=str(selected.get("cdn", "*") or "*"),
    )


def _browse_manifests_menu(dm: Dataminer, settings: RuntimeSettings) -> None:
    print("\nFetching the manifest list from the CDN...")
    manifests = dm.list_available_manifests(settings=settings)
    if not manifests:
        print("No manifests were found.")
        return

    kw = input("Filter manifest names (leave empty to show all): ").strip().lower()
    filtered = [m for m in manifests if not kw or kw in m.name.lower()]
    if not filtered:
        print(f"No manifests matched '{kw}'.")
        return

    print(f"\nManifest List ({len(filtered)} found):")
    for idx, manifest in enumerate(filtered, start=1):
        desc = explain_manifest_name(manifest.name)
        print(f"  [{idx:>3}] {manifest.name:<34} | {desc}")

    pick = input("\nChoose a manifest number to download (or 0 to cancel): ").strip()
    if not pick.isdigit() or int(pick) == 0:
        return
    pos = int(pick) - 1
    if not (0 <= pos < len(filtered)):
        print("Number out of range.")
        return

    chosen = filtered[pos]
    print(f"\nSelected: {chosen.name} ({explain_manifest_name(chosen.name)})")
    if chosen.name in ("soundmanifest", "movie2manifest"):
        bundle_filter = ""
        file_filter = input("Optional file_filter (regex; leave empty for all): ").strip()
    else:
        bundle_filter = input("Optional assetbundle_filter (regex; leave empty for all): ").strip()
        file_filter = input("Optional file_filter for extraction (regex; leave empty for all): ").strip()

    except_filter = input(
        "Optional Except keywords (comma-separated; matching downloadable filenames are skipped): "
    ).strip()
    _confirm_and_run(
        dm,
        settings,
        manifest_filter=f"^{chosen.name}$",
        assetbundle_filter=bundle_filter,
        file_filter=file_filter,
        except_filter=except_filter,
    )


def _glossary_menu() -> None:
    while True:
        print("\n=========== CYGAMES ASSET GLOSSARY & DECODER ===========")
        print("  [1] Main CDN Folder Map (a/, m/, v/, b/, s/)")
        print("  [2] Full Developer Codename List (hatsune, shiori, etc.)")
        print("  [3] Search the Glossary")
        print("  [4] Decode File Names / Paths / Story IDs (7 digits) / Unit IDs (6 digits)")
        print("  [0] Back")
        sub = input("Choose [0-4]: ").strip()

        if sub == "0" or not sub:
            return
        if sub == "1":
            print("\nCDN Folder Map:")
            for term in ASSET_GLOSSARY:
                if term.scope == "CDN Path":
                    print(f"  {term.code:<6} | {term.meaning}")
                    print(f"         -> {term.notes}")
        elif sub == "2":
            print("\nCodename & Term List:")
            for term in ASSET_GLOSSARY:
                print(f"  [{term.scope:<10}] {term.code:<16} -> {term.meaning}")
                print(f"               {term.notes}")
        elif sub == "3":
            kw = input("Search keyword: ").strip()
            results = search_glossary(kw)
            if not results:
                print("  No matching terms were found.")
            for term in results:
                print(f"  [{term.scope}] {term.code}: {term.meaning}")
                print(f"      {term.notes}")
        elif sub == "4":
            target = input("Enter an asset path, table name, or numeric ID: ").strip()
            if target:
                for line in explain_asset_name(target):
                    print(f"  * {line}")
        else:
            print("Invalid selection.")


def _skel_builder_menu(dm: Dataminer, settings: RuntimeSettings) -> None:
    print("\n=========== BUILD SPINE .SKEL FROM .CYSP ===========")
    uid_str = input("Enter a 6-digit Unit ID (for example, 100111; enter 0 to cancel): ").strip()
    if not uid_str or uid_str == "0":
        return
    if not uid_str.isdigit() or len(uid_str) != 6:
        print("Unit ID must be exactly 6 digits.")
        return
    print(f"Info Unit: {decode_unit_id(uid_str)}")
    if _ask_yes_no("Download the required Spine assets (000000 + common + unit) first?", False):
        summary = dm.download_spine_dependencies(int(uid_str), settings=settings)
        _print_summary(summary)
    try:
        dm.get_skel(int(uid_str))
    except Exception as exc:
        print(f"[ERROR] Failed to build .skel: {exc}")


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=f"PriconneRe:TL — Kyouka: Asset Explorer v{__version__} (Beta) - GUI & CLI"
    )
    parser.add_argument(
        "--app-version",
        action="version",
        version=f"PriconneRe:TL — Kyouka: Asset Explorer v{__version__} (Beta)",
        help="Show the application version and exit",
    )
    parser.add_argument("--gui", action="store_true", help="Launch the desktop GUI (default)")
    parser.add_argument("--cli", action="store_true", help="Launch the interactive terminal menu")
    parser.add_argument("--manifest", help="Filter manifest names")
    parser.add_argument("--bundle", default="", help="Filter asset bundles")
    parser.add_argument("--file", default="", help="Filter files inside bundles, audio, or video")
    parser.add_argument(
        "--content-profile",
        choices=BundleContentProfile.choices(),
        help=(
            "Select AssetBundle contents: all, text_story, story, text, images, or spine. "
            "Unknown bundles are downloaded once and indexed unless strict cache-only mode is enabled."
        ),
    )
    parser.add_argument(
        "--skip-unindexed-content-bundles",
        action="store_true",
        help="Strict cache-only mode: skip AssetBundles with no cached content index (may miss new text).",
    )
    parser.add_argument(
        "--except",
        dest="except_filter",
        default="",
        help="Skip downloadable filenames containing any comma-separated keyword (case-insensitive)",
    )
    parser.add_argument(
        "--literal",
        action="store_true",
        help="Use literal search instead of regular expressions",
    )
    parser.add_argument(
        "--mode",
        choices=[m.value for m in DownloadMode],
        help="Existing file handling mode: skip, skip_any, or redownload",
    )
    parser.add_argument(
        "--convert",
        action="store_true",
        help="Enable conversion for this CLI run",
    )
    parser.add_argument(
        "--no-convert",
        action="store_true",
        help="Disable conversion (raw downloads only)",
    )
    parser.add_argument("--workers", type=int, help="Number of parallel download workers")
    parser.add_argument(
        "--convert-workers",
        type=int,
        help="Number of parallel parsing/conversion worker processes (1-8)",
    )
    parser.add_argument("--version", type=int, help="Override TruthVersion manually")
    parser.add_argument("--output", help="Output folder for downloaded files")
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="Retry failed files recorded in failed_tasks.json",
    )
    parser.add_argument(
        "--explain",
        help="Explain an asset name, codename, Story ID, or Unit ID using the glossary, then exit",
    )
    parser.add_argument(
        "--resolve-alias",
        metavar="QUERY",
        help=(
            "Resolve a character, costume variant, Romaji, or feature alias using the "
            "read-only alias catalog, print structured JSON, then exit"
        ),
    )
    parser.add_argument(
        "--alias-db",
        metavar="PATH",
        help="Optional read-only master.db or decoded 0003.cdb SQLite path for --resolve-alias",
    )
    parser.add_argument(
        "--validate-sample",
        metavar="PATH",
        help="Run the read-only Parser Validation Lab on one local sample file",
    )
    parser.add_argument(
        "--inspect-cdb",
        "--extract-cdb",
        dest="inspect_cdb",
        metavar="PATH",
        help="Run the read-only Coneshell V3 CDB inspector on one local .cdb/.sig sample",
    )
    parser.add_argument(
        "--export-cdb-text",
        metavar="PATH",
        help="Read-only standalone non-Story text extraction from a V3 .cdb or decoded obfuscated .sqlite",
    )
    parser.add_argument(
        "--export-unity-text",
        metavar="PATH",
        help="Read-only standalone streaming JP text corpus export from a local .unity3d/.asset file or directory",
    )
    parser.add_argument(
        "--unity-overwrite",
        action="store_true",
        help="Allow atomic overwrite of existing --export-unity-text output files",
    )
    parser.add_argument(
        "--include-non-japanese",
        action="store_true",
        help="Include non-Japanese decoded strings in --export-unity-text outputs",
    )
    parser.add_argument(
        "--typetree-path",
        metavar="PATH",
        help=(
            "Optional read-only TypeTree JSON file/folder or DummyDll folder/file "
            "for stripped MonoBehaviour inspection/extraction"
        ),
    )
    parser.add_argument(
        "--export-dir",
        metavar="PATH",
        help="Destination directory for --export-cdb-text or --export-unity-text outputs and coverage JSON",
    )
    parser.add_argument(
        "--export-format",
        choices=("csv", "tsv", "json", "all"),
        default=None,
        help="Output format for --export-cdb-text or --export-unity-text (default: csv)",
    )
    parser.add_argument(
        "--export-categories",
        metavar="LIST",
        help=(
            "Comma-separated subset of homescreen,guildhouse,skill,monster,item,equipment,"
            "ex_equipment,furniture,caravan,profile_ui,talent_knight,abyss_deep or 'all' (default: all 12)"
        ),
    )
    parser.add_argument(
        "--export-scope",
        choices=("tier1", "tier1_plus_residual", "full_jp"),
        default=None,
        help=(
            "Extraction scope for --export-cdb-text: 'tier1' (default, 12 curated categories), "
            "'tier1_plus_residual' (Tier 1 + all remaining JP text), or 'full_jp' (anchor-free all JP text)"
        ),
    )
    parser.add_argument(
        "--expected-size",
        type=int,
        help="Optional manifest byte size for --validate-sample / --inspect-cdb",
    )
    parser.add_argument(
        "--expected-md5",
        help="Optional 32-character manifest content MD5 (not the CDN pool token)",
    )
    parser.add_argument(
        "--expected-sha256",
        help="Optional 64-character expected input SHA-256 for --validate-sample / --inspect-cdb",
    )
    parser.add_argument(
        "--expected-output-sha256",
        help="Optional 64-character expected decoded SQLite SHA-256 for V3 CDB inspection",
    )
    parser.add_argument(
        "--cdb-cert",
        metavar="PATH",
        help="Optional 472-byte VFS certificate for V3 CDB RSA verification",
    )
    parser.add_argument(
        "--cdb-tally",
        metavar="PATH",
        help="Optional 524-byte tally for V3 CDB RSA verification (first 472 bytes used)",
    )
    parser.add_argument(
        "--cdb-skip-signature",
        action="store_true",
        help="Explicitly skip V3 CDB RSA verification (outcome is partial; exit code 2)",
    )
    parser.add_argument(
        "--cdb-output",
        metavar="PATH",
        help="Optional destination path to atomically promote validated V3 SQLite output",
    )
    parser.add_argument(
        "--cdb-overwrite",
        action="store_true",
        help="Allow atomic overwrite of an existing --cdb-output regular file",
    )
    parser.add_argument(
        "--report-json",
        "--report",
        dest="report_json",
        metavar="PATH",
        help="Optional JSON report destination for --validate-sample / --inspect-cdb / --export-cdb-text / --export-unity-text",
    )
    parser.add_argument(
        "--max-objects",
        type=int,
        default=100_000,
        help="Maximum Unity objects to inspect (default: 100000; capped at 1000000)",
    )
    parser.add_argument(
        "--max-text-samples",
        type=int,
        default=20,
        help="Maximum Japanese text samples to include in the JSON report (default: 20; capped at 100)",
    )
    parser.add_argument(
        "--update-master-db",
        action="store_true",
        help="Check CDN/provider freshness and update the active Master DB headlessly, then exit",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit exactly one UTF-8 JSON result object on stdout (requires --update-master-db)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force Master DB re-fetch or local rebuild even if already current (requires --update-master-db)",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Check Master DB freshness without downloading or modifying local files (requires --update-master-db)",
    )
    parser.add_argument(
        "--lock-timeout",
        type=float,
        default=None,
        metavar="SECONDS",
        help="Max seconds to wait for the Master DB update lock (default: 30; requires --update-master-db)",
    )
    return parser


def _summary_exit_code(summary: DatamineSummary) -> int:
    """Return a failing process status for failed or cancelled datamine work."""
    if summary.cancelled:
        return 130
    if summary.failed_downloads or summary.failed_converts:
        return 1
    return 0


def _run_update_master_db(args: argparse.Namespace, settings: RuntimeSettings) -> int:
    import contextlib
    import json
    from pathlib import Path

    from .config import MASTER_DB_SOURCE_OFFICIAL_CDB, get_master_db_path
    from .db_updater import (
        DatabaseUpdateCancelledError,
        DatabaseUpdateError,
        DatabaseUpdater,
        MasterDbUpdateResult,
        bundled_database_candidates,
    )

    emit_json = bool(getattr(args, "json", False))
    force = bool(getattr(args, "force", False))
    check_only = bool(getattr(args, "check_only", False))
    raw_timeout = getattr(args, "lock_timeout", None)
    lock_timeout = 30.0 if raw_timeout is None else float(raw_timeout)

    if emit_json and hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001, S110
            pass

    def _on_log(level: str, message: str) -> None:
        print(f"[{str(level).upper()}] {message}", file=sys.stderr)

    active_source = str(
        getattr(settings, "master_db_source", MASTER_DB_SOURCE_OFFICIAL_CDB)
        or MASTER_DB_SOURCE_OFFICIAL_CDB
    )
    active_db = get_master_db_path(settings).expanduser().resolve()

    legacy_candidates: tuple[Path, ...] = ()
    if not check_only and active_source != MASTER_DB_SOURCE_OFFICIAL_CDB:
        legacy_candidates = (
            settings.resolve_output_dir() / "master.db",
            Path.cwd() / "master.db",
            *bundled_database_candidates(),
        )

    updater: DatabaseUpdater | None = None
    result: MasterDbUpdateResult
    exit_code = 0

    def _fallback_snapshot() -> dict[str, object]:
        if updater is not None:
            try:
                return updater._snapshot_local_db_state()
            except Exception:  # noqa: BLE001, S110
                pass
        return {
            "truth_version": None,
            "sha256": None,
            "adapter_schema_version": None,
            "adapter_contract_sha256": None,
            "table_count": None,
            "rsa_signature_status": None,
            "aes_gcm_status": None,
        }

    redirect_ctx = (
        contextlib.redirect_stdout(sys.stderr)
        if emit_json
        else contextlib.nullcontext()
    )
    with redirect_ctx:
        try:
            updater = DatabaseUpdater.for_settings(settings, db_path=active_db)
            result = updater.ensure_latest_detailed(
                on_log=_on_log,
                legacy_candidates=legacy_candidates,
                force=force,
                check_only=check_only,
                lock_timeout=lock_timeout,
            )
            exit_code = 0
        except (KeyboardInterrupt, DatabaseUpdateCancelledError) as exc:
            snap = _fallback_snapshot()
            err_text = (str(exc).strip() or "Master DB update cancelled.")[:500]
            result = MasterDbUpdateResult(
                status="cancelled",
                updated=False,
                provider=updater.provider if updater is not None else active_source,
                db_path=updater.db_path if updater is not None else active_db,
                previous_truth_version=snap["truth_version"],
                truth_version=snap["truth_version"],
                previous_sha256=snap["sha256"],
                sha256=snap["sha256"],
                adapter_schema_version=snap["adapter_schema_version"],
                adapter_contract_sha256=snap["adapter_contract_sha256"],
                table_count=snap["table_count"],
                rsa_signature_status=snap["rsa_signature_status"],
                aes_gcm_status=snap["aes_gcm_status"],
                warnings=(),
                error=err_text,
            )
            exit_code = 130
        except Exception as exc:  # noqa: BLE001
            snap = _fallback_snapshot()
            err_text = (
                str(exc)
                if isinstance(exc, DatabaseUpdateError)
                else f"{type(exc).__name__}: {exc}"
            )[:500]
            result = MasterDbUpdateResult(
                status="error",
                updated=False,
                provider=updater.provider if updater is not None else active_source,
                db_path=updater.db_path if updater is not None else active_db,
                previous_truth_version=snap["truth_version"],
                truth_version=snap["truth_version"],
                previous_sha256=snap["sha256"],
                sha256=snap["sha256"],
                adapter_schema_version=snap["adapter_schema_version"],
                adapter_contract_sha256=snap["adapter_contract_sha256"],
                table_count=snap["table_count"],
                rsa_signature_status=snap["rsa_signature_status"],
                aes_gcm_status=snap["aes_gcm_status"],
                warnings=(),
                error=err_text,
            )
            exit_code = 1

    if emit_json:
        print(
            json.dumps(
                result.to_json_dict(application_version=__version__),
                ensure_ascii=False,
            )
        )
    else:
        print(f"Master DB status  : {result.status} (updated={result.updated})")
        print(f"Provider          : {result.provider}")
        print(f"DB path           : {result.db_path}")
        print(
            f"TruthVersion      : {result.previous_truth_version or 'none'} -> "
            f"{result.truth_version or 'none'}"
        )
        if result.table_count is not None:
            print(f"Tables            : {result.table_count}")
        for warning in result.warnings:
            print(f"[WARNING] {warning}")
        if result.error:
            print(f"[ERROR] {result.error}")

    return exit_code


def _run_noninteractive(args: argparse.Namespace, settings: RuntimeSettings) -> int:
    if getattr(args, "update_master_db", False):
        return _run_update_master_db(args, settings)

    export_unity_target = getattr(args, "export_unity_text", None)
    if export_unity_target:
        from .unity_text_export import (
            export_unity_bundle_texts,
            format_unity_export_summary,
        )

        report = export_unity_bundle_texts(
            export_unity_target,
            args.export_dir,
            export_format=getattr(args, "export_format", None) or "csv",
            include_non_japanese=bool(getattr(args, "include_non_japanese", False)),
            overwrite=bool(getattr(args, "unity_overwrite", False)),
            max_objects=min(1_000_000, max(1, int(getattr(args, "max_objects", 100_000)))),
            report_json_path=getattr(args, "report_json", None),
            typetree_path=getattr(args, "typetree_path", None),
        )
        print(format_unity_export_summary(report))
        return int(report.get("exit_code", 1))

    export_cdb_target = getattr(args, "export_cdb_text", None)
    if export_cdb_target:
        from .cdb_anchor_map import (
            export_cdb_nonstory_texts,
            format_cdb_export_summary,
        )
        from .coneshell_v3 import _write_json_atomic

        raw_categories = getattr(args, "export_categories", None)
        if raw_categories is not None:
            parsed_cats = [
                item.strip().lower() for item in raw_categories.split(",") if item.strip()
            ]
            categories = None if "all" in parsed_cats else parsed_cats
        else:
            categories = None
        report = export_cdb_nonstory_texts(
            export_cdb_target,
            args.export_dir,
            categories=categories,
            export_format=getattr(args, "export_format", None) or "csv",
            export_scope=getattr(args, "export_scope", None) or "tier1",
            certificate_path=getattr(args, "cdb_cert", None),
            tally_path=getattr(args, "cdb_tally", None),
            skip_signature=bool(getattr(args, "cdb_skip_signature", False)),
            output_sqlite_path=getattr(args, "cdb_output", None),
            report_json_path=getattr(args, "report_json", None),
            overwrite=bool(getattr(args, "cdb_overwrite", False)),
            expected_size=getattr(args, "expected_size", None),
            expected_md5=getattr(args, "expected_md5", None),
            expected_sha256=getattr(args, "expected_sha256", None),
            expected_output_sha256=getattr(args, "expected_output_sha256", None),
        )
        print(format_cdb_export_summary(report))
        report_json = getattr(args, "report_json", None)
        if report_json:
            from pathlib import Path

            try:
                _write_json_atomic(
                    Path(report_json).expanduser(),
                    report,
                    overwrite=bool(getattr(args, "cdb_overwrite", False)),
                )
                print(f"JSON report: {Path(report_json).expanduser()}")
            except Exception as exc:
                print(f"[WARNING] JSON report could not be saved: {exc}", file=sys.stderr)
        if report.get("provenance_write_error"):
            print(
                f"[WARNING] Provenance JSON could not be saved: {report['provenance_write_error']}",
                file=sys.stderr,
            )
        return int(report.get("exit_code", 1))

    sample_target = getattr(args, "validate_sample", None) or getattr(args, "inspect_cdb", None)
    if sample_target:
        from .parser_lab import (
            format_parser_lab_summary,
            run_parser_lab,
            save_parser_lab_report,
        )

        report = None
        try:
            report = run_parser_lab(
                sample_target,
                expected_size=getattr(args, "expected_size", None),
                expected_md5=getattr(args, "expected_md5", None) or "",
                expected_sha256=getattr(args, "expected_sha256", None) or "",
                expected_output_sha256=getattr(args, "expected_output_sha256", None) or "",
                max_objects=getattr(args, "max_objects", 100_000),
                max_text_samples=getattr(args, "max_text_samples", 20),
                certificate_path=getattr(args, "cdb_cert", None),
                tally_path=getattr(args, "cdb_tally", None),
                skip_signature=bool(getattr(args, "cdb_skip_signature", False)),
                output_sqlite_path=getattr(args, "cdb_output", None),
                overwrite=bool(getattr(args, "cdb_overwrite", False)),
                typetree_path=getattr(args, "typetree_path", None),
            )
            print(format_parser_lab_summary(report))
            report_json = getattr(args, "report_json", None)
            if report_json:
                try:
                    saved = save_parser_lab_report(report, report_json)
                    print(f"JSON report: {saved}")
                except (OSError, ValueError) as exc:
                    if report.output_promoted:
                        err_msg = f"JSON report could not be saved after output promotion: {exc}"
                        report.warnings.append(err_msg)
                        print(f"[WARNING] {err_msg}", file=sys.stderr)
                    else:
                        raise
        except (OSError, ValueError) as exc:
            print(f"[ERROR] Parser Validation Lab: {exc}")
            return 2
        return {
            "complete": 0,
            "partial": 2,
            "failed": 1,
            "unsupported": 3,
        }.get(report.outcome, 1)

    resolve_alias_query = getattr(args, "resolve_alias", None)
    if resolve_alias_query is not None:
        import json
        from .alias_catalog import AliasCatalog
        from .config import APP_ROOT, get_master_db_path

        if hasattr(sys.stdout, "reconfigure"):
            try:
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

        alias_db_arg = getattr(args, "alias_db", None)
        if alias_db_arg:
            try:
                from .alias_catalog import load_units_from_sqlite

                units = load_units_from_sqlite(alias_db_arg)
                catalog = AliasCatalog(units=units)
            except (OSError, ValueError) as exc:
                print(f"[ERROR] Alias DB could not be opened: {exc}", file=sys.stderr)
                return 2
        else:
            default_db = get_master_db_path(settings, app_root=APP_ROOT)
            if default_db.is_file():
                catalog = AliasCatalog.from_sqlite(default_db)
            else:
                catalog = AliasCatalog()

        resolution = catalog.resolve(resolve_alias_query)
        print(json.dumps(resolution.to_dict(), indent=2, ensure_ascii=False))
        return 0

    if args.explain:
        for line in explain_asset_name(args.explain):
            print(line)
        return 0

    if args.mode:
        settings.download_mode = args.mode
    if args.convert:
        settings.enable_convert = True
    if args.no_convert:
        settings.enable_convert = False
    if args.workers:
        settings.max_workers = max(1, min(12, args.workers))
    if args.convert_workers is not None:
        settings.max_convert_workers = max(1, min(8, args.convert_workers))
    if args.version:
        settings.version = args.version
    if args.output:
        settings.output_dir = args.output
    if args.content_profile is not None:
        settings.asset_content_profile = args.content_profile
    if args.skip_unindexed_content_bundles:
        settings.skip_unindexed_content_bundles = True
    if getattr(args, "typetree_path", None) is not None:
        settings.typetree_path = args.typetree_path

    dm = Dataminer(version=settings.version, settings=settings)

    if args.retry_failed:
        summary = dm.retry_failed(settings=settings)
        _print_summary(summary)
        return _summary_exit_code(summary)

    if args.manifest is not None:
        summary = dm.datamine(
            manifest_filter=args.manifest,
            assetbundle_filter=args.bundle,
            file_filter=args.file,
            except_filter=args.except_filter,
            literal=args.literal,
            settings=settings,
        )
        _print_summary(summary)
        return _summary_exit_code(summary)

    return 0


def _print_cli_help() -> None:
    print("\n================ KYOUKA ASSET EXPLORER HELP ================")
    print(f"PriconneRe:TL — Kyouka: Asset Explorer v{__version__} (Beta)")
    print("Created by Cornelia · Princess Connect! Re:Dive")
    print("Browse, download, and convert Princess Connect! Re:Dive assets")
    print("using CDN manifests and local files.")
    print()
    print("Main workflow:")
    print("  1. Choose a preset or browse CDN manifests.")
    print("  2. Preview matching files and estimated download size.")
    print("  3. Review file handling and conversion settings.")
    print("  4. Choose an AssetBundle content profile (--content-profile text_story/text/story/images/spine).")
    print("  5. Unknown bundles are downloaded once for indexing; later runs can skip non-matching bundles.")
    print("  6. Optionally exclude comma-separated keywords with the --except argument.")
    print("  7. Start the download, then inspect the activity summary.")
    print()
    print("Optional converters:")
    print("  UnityPy       - Unity AssetBundle extraction (.unity3d)")
    print("  vgmstream-cli - Audio conversion (.awb to .wav)")
    print("  UsmToolkit    - Video conversion (.usm to .mp4)")
    print()
    print("Parser Validation Lab & Read-Only Coneshell V3 CDB Inspector:")
    print("  python kyouka_asset_explorer.py --validate-sample path/to/sample.unity3d")
    print("  python kyouka_asset_explorer.py --inspect-cdb path/to/masterdata_master_0003.cdb --cdb-cert cert.bin --cdb-output decoded.sqlite")
    print("  python kyouka_asset_explorer.py --export-cdb-text path/to/masterdata_master_0003.cdb --export-dir out_text --export-format csv --cdb-cert cert.bin")
    print("  python kyouka_asset_explorer.py --export-unity-text path/to/bundles_or_file.unity3d --export-dir out_unity --export-format all")
    print("  python kyouka_asset_explorer.py --update-master-db --json")
    print("  Add --export-scope tier1_plus_residual or --export-scope full_jp for schema-agnostic full JP extraction + cdb_jp_coverage.json.")
    print("  Add --expected-size N --expected-md5 HEX --expected-sha256 HEX to check manifest identity.")
    print("  Add --report-json report.json (or --report report.json) to save the staged diagnostic.")
    print("  Use --cdb-skip-signature for partial V3 extraction (exit code 2); 0004.cdb and .sig exit 3 (unsupported).")
    print()
    print("Use the --help option for command-line arguments.")
    print("============================================================")


def run_interactive() -> None:
    print("============================================================")
    print(f"   PriconneRe:TL — Kyouka: Asset Explorer v{__version__} (Beta)")
    print("   Created by Cornelia · Princess Connect! Re:Dive")
    print("   Tips: Run 'python kyouka_asset_explorer.py' to open the desktop GUI.")
    print("============================================================")

    first_run = not SETTINGS_PATH.exists() and not LEGACY_SETTINGS_PATH.exists()
    settings = RuntimeSettings.load()
    if first_run:
        print("\nNo settings file was found. Please configure your preferences first.")
        settings = configure_settings_wizard(settings)

    dm: Dataminer | None = None

    def get_dm() -> Dataminer:
        nonlocal dm
        if dm is None or (settings.version is not None and dm.version != settings.version):
            dm = Dataminer(version=settings.version, settings=settings)
        else:
            dm.settings = settings
        return dm

    while True:
        _print_settings_banner(settings)
        failed_count = len(Dataminer.load_failed_records())
        retry_badge = f" ({failed_count} files)" if failed_count else ""

        print("  [1] Quick Download with Presets (CDN Glossary)")
        print("  [2] Browse CDN Manifest List (with Descriptions)")
        print("  [3] Configure Settings (Skip/Redownload, Conversion, Stability)")
        print("  [4] Open the Cygames Asset Glossary & Decoder")
        print(f"  [5] Retry Previously Failed Files{retry_badge}")
        print("  [6] Build Spine .skel from .cysp (Unit ID)")
        print("  [7] Help & About")
        print("  [0] Exit")

        try:
            choice = input("\nChoose a menu option [0-7]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExit.")
            return

        if choice == "0":
            print("Goodbye!")
            return
        if choice == "1":
            try:
                _preset_download_menu(get_dm(), settings)
            except Exception as exc:
                print(f"[ERROR] An error occurred: {exc}")
        elif choice == "2":
            try:
                _browse_manifests_menu(get_dm(), settings)
            except Exception as exc:
                print(f"[ERROR] An error occurred: {exc}")
        elif choice == "3":
            settings = configure_settings_wizard(settings)
            if dm is not None:
                dm.settings = settings
        elif choice == "4":
            _glossary_menu()
        elif choice == "5":
            if failed_count == 0:
                print("\nNo failed files are listed (failed_tasks.json is empty).")
            else:
                try:
                    summary = get_dm().retry_failed(settings=settings)
                    _print_summary(summary)
                except Exception as exc:
                    print(f"[ERROR] Unable to retry failed files: {exc}")
        elif choice == "6":
            try:
                _skel_builder_menu(get_dm(), settings)
            except Exception as exc:
                print(f"[ERROR] An error occurred: {exc}")
        elif choice == "7":
            _print_cli_help()
        else:
            print("Unknown selection. Enter a number from 0 to 7.")


def main(argv: list[str] | None = None) -> None:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    has_sample_cmd = bool(args.validate_sample or args.inspect_cdb)
    has_export_cdb = bool(args.export_cdb_text)
    has_export_unity = bool(args.export_unity_text)
    has_resolve_alias = args.resolve_alias is not None
    has_update_master_db = bool(args.update_master_db)
    selected_ops = sum(
        bool(x)
        for x in (
            args.validate_sample,
            args.inspect_cdb,
            args.export_cdb_text,
            args.export_unity_text,
            has_resolve_alias,
            has_update_master_db,
        )
    )
    if selected_ops > 1:
        parser.error(
            "Use only one of --validate-sample, --inspect-cdb, --export-cdb-text, "
            "--export-unity-text, --resolve-alias, or --update-master-db"
        )
    if not has_update_master_db and (
        args.json or args.force or args.check_only or args.lock_timeout is not None
    ):
        parser.error(
            "--json, --force, --check-only, and --lock-timeout require --update-master-db"
        )
    if args.check_only and args.force:
        parser.error("--check-only cannot be combined with --force")
    if args.lock_timeout is not None and (
        not math.isfinite(args.lock_timeout) or args.lock_timeout <= 0
    ):
        parser.error("--lock-timeout must be a positive finite number of seconds")
    if has_update_master_db and any(
        (
            args.gui,
            args.cli,
            args.manifest is not None,
            args.retry_failed,
            bool(args.explain),
            bool(args.bundle),
            bool(args.file),
            bool(args.except_filter),
            args.literal,
            args.mode is not None,
            args.convert,
            args.no_convert,
            args.workers is not None,
            args.convert_workers is not None,
            args.version is not None,
            args.output is not None,
            args.content_profile is not None,
            args.skip_unindexed_content_bundles,
            bool(getattr(args, "typetree_path", None)),
        )
    ):
        parser.error(
            "--update-master-db cannot be combined with download, interactive, or filter options"
        )
    if args.alias_db and not has_resolve_alias:
        parser.error("--alias-db requires --resolve-alias")
    if has_export_cdb and not args.export_dir:
        parser.error("--export-cdb-text requires --export-dir")
    if has_export_unity and not args.export_dir:
        parser.error("--export-unity-text requires --export-dir")
    if not (has_export_cdb or has_export_unity) and (
        args.export_dir is not None or args.export_format is not None
    ):
        parser.error("--export-dir and --export-format require --export-cdb-text or --export-unity-text")
    if not has_export_cdb and args.export_categories is not None:
        parser.error("--export-categories requires --export-cdb-text")
    if not has_export_cdb and args.export_scope is not None:
        parser.error("--export-scope requires --export-cdb-text")
    if not has_export_unity and (args.unity_overwrite or args.include_non_japanese):
        parser.error("--unity-overwrite and --include-non-japanese require --export-unity-text")
    if getattr(args, "typetree_path", None) and not (
        args.validate_sample
        or has_export_unity
        or args.manifest is not None
        or args.retry_failed
    ):
        parser.error(
            "--typetree-path requires --validate-sample, --export-unity-text, --manifest, or --retry-failed"
        )
    if (
        args.export_scope == "full_jp"
        and args.export_categories is not None
        and bool(args.export_categories.strip())
    ):
        parser.error("--export-categories cannot be combined with --export-scope full_jp")
    if args.export_categories is not None:
        from .cdb_anchor_map import EXPORT_CATEGORIES

        raw_cats = [item.strip().lower() for item in args.export_categories.split(",") if item.strip()]
        valid_cats = set(EXPORT_CATEGORIES) | {"all"}
        invalid_cats = [cat for cat in raw_cats if cat not in valid_cats]
        if not raw_cats or invalid_cats:
            parser.error(
                "--export-categories must be 'all' or a non-empty comma-separated subset of: "
                + ", ".join(EXPORT_CATEGORIES)
            )
    if args.expected_size is not None and args.expected_size < 0:
        parser.error("--expected-size cannot be negative")
    if args.max_objects < 1:
        parser.error("--max-objects must be at least 1")
    if args.max_text_samples < 0:
        parser.error("--max-text-samples cannot be negative")
    if args.report_json and not (has_sample_cmd or has_export_cdb or has_export_unity):
        parser.error(
            "--report-json/--report requires --validate-sample, --inspect-cdb, "
            "--export-cdb-text, or --export-unity-text"
        )
    if (
        args.expected_size is not None
        or args.expected_md5
        or args.expected_sha256
        or args.expected_output_sha256
    ) and not (has_sample_cmd or has_export_cdb):
        parser.error(
            "--expected-size, --expected-md5, --expected-sha256, and --expected-output-sha256 "
            "require --validate-sample, --inspect-cdb, or --export-cdb-text"
        )
    if (
        args.cdb_cert
        or args.cdb_tally
        or args.cdb_skip_signature
        or args.cdb_output
        or args.cdb_overwrite
    ) and not (has_sample_cmd or has_export_cdb):
        parser.error("--cdb-* options require --validate-sample, --inspect-cdb, or --export-cdb-text")
    if args.cdb_cert and args.cdb_tally:
        parser.error("--cdb-cert and --cdb-tally cannot be combined")
    if args.cdb_skip_signature and (args.cdb_cert or args.cdb_tally):
        parser.error("--cdb-skip-signature cannot be combined with --cdb-cert or --cdb-tally")
    if args.cdb_overwrite and not args.cdb_output and not has_export_cdb:
        parser.error("--cdb-overwrite requires --cdb-output (or --export-cdb-text)")
    if not (has_sample_cmd or has_export_unity) and args.max_objects != 100_000:
        parser.error("--max-objects requires --validate-sample, --inspect-cdb, or --export-unity-text")
    if not has_sample_cmd and args.max_text_samples != 20:
        parser.error("--max-text-samples requires --validate-sample or --inspect-cdb")

    if has_update_master_db:
        # Read-only load of active user settings (provider, timeouts, output_dir);
        # never writes kyouka_config.json.
        settings = RuntimeSettings.load()
        code = _run_noninteractive(args, settings)
        sys.exit(code)

    if has_sample_cmd or has_export_cdb or has_export_unity or has_resolve_alias:
        # The local Parser Lab / CDB inspector / CDB text exporter / alias resolver
        # is independent of downloader/runtime settings. Keep this path read-only
        # with respect to the user's application config.
        code = _run_noninteractive(args, RuntimeSettings())
        sys.exit(code)

    settings = RuntimeSettings.load()
    if (
        args.explain
        or args.retry_failed
        or args.manifest is not None
        or args.content_profile is not None
        or args.skip_unindexed_content_bundles
    ):
        code = _run_noninteractive(args, settings)
        sys.exit(code)

    run_interactive()


if __name__ == "__main__":
    main()
