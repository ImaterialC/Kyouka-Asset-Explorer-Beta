"""Headless regression tests for preset capabilities, modular UI panels, and Options menu."""
from __future__ import annotations

import ast
import json
import re
import sqlite3
import tempfile
import threading
import tkinter as tk
from tkinter import ttk
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import src.config as config_module
from src.alias_catalog import AliasCatalog, AliasResolution
from src.cli import PRESETS
from src.config import MASTER_DB_SOURCE_ROBO_NINON, RuntimeSettings
from src.download_handoff import DownloadTabEvent, DownloadTabState
from src.metadata_asset_links import MetadataAssetMatch
from src.gui import (
    CDN_PATH_VALUE_TO_LABEL,
    COLORS,
    DELTA_PRESET,
    KyoukaAssetExplorerApp,
    MASTER_DB_PROVIDER_LABELS,
)
from src.mdb import MDB
from src.metadata_catalog import MetadataCatalog, MetadataSearchResult
from src.preset_capabilities import (
    ALL_CONVERSION_FIELDS,
    CDB_ASSETBUNDLE_FILTER,
    CDB_CDN_PATH_FILTER,
    CDB_MANIFEST_FILTER,
    PresetCapabilityKind,
    resolve_preset_capability,
)
from src.preset_resolver import build_exact_target_filters
from src.ui.download_right_panel import (
    DownloadRightPanelWidgets,
    build_download_right_panel,
)
from src.ui.metadata_footer import (
    METADATA_EXPORT_LABELS,
    MetadataFooterWidgets,
    build_metadata_footer,
)


class FakeValue:
    def __init__(self, value=None) -> None:
        self.value = value

    def get(self):
        return self.value

    def set(self, value) -> None:
        self.value = value


class FakeGridWidget:
    def __init__(self, name: str = "widget", *, mapped: bool = True) -> None:
        self.name = name
        self.mapped = mapped
        self.state: str | None = None
        self.configured: list[dict] = []
        self.grid_calls: list[dict] = []

    def grid(self, **kwargs) -> None:
        self.mapped = True
        self.grid_calls.append(dict(kwargs))

    def grid_remove(self) -> None:
        self.mapped = False

    def configure(self, **kwargs) -> None:
        if "state" in kwargs:
            self.state = str(kwargs["state"])
        self.configured.append(dict(kwargs))

    def winfo_ismapped(self) -> bool:
        return self.mapped

    def winfo_exists(self) -> bool:
        return True


class FakeTreeview:
    def __init__(self) -> None:
        self.rows: list[tuple[str, tuple]] = []
        self._selection: tuple[str, ...] = ()
        self.focused: str | None = None
        self.cleared_selections: list[tuple[str, ...]] = []

    def selection(self) -> tuple[str, ...]:
        return self._selection

    def selection_set(self, *items: str) -> None:
        self._selection = tuple(items)

    def selection_remove(self, *items: str) -> None:
        self.cleared_selections.append(tuple(items))
        self._selection = tuple(item for item in self._selection if item not in items)

    def get_children(self) -> tuple[str, ...]:
        return tuple(iid for iid, _values in self.rows)

    def delete(self, *items: str) -> None:
        drop = set(items)
        self.rows = [(iid, values) for iid, values in self.rows if iid not in drop]

    def insert(self, _parent: str, _index: str, *, iid: str, values: tuple, **_kw) -> str:
        self.rows.append((iid, values))
        return iid

    def focus(self, item: str) -> None:
        self.focused = item


class PresetCapabilitiesAndUiTests(unittest.TestCase):
    def test_resolve_all_six_preset_capabilities_without_label_heuristics(self) -> None:
        delta_profile = resolve_preset_capability(DELTA_PRESET)
        self.assertEqual(delta_profile.kind, PresetCapabilityKind.DELTA)
        self.assertTrue(delta_profile.is_special)
        self.assertEqual(delta_profile.panel_mode, "delta")
        self.assertTrue(delta_profile.show_bundle_content_filter)
        self.assertEqual(delta_profile.allowed_conversion_fields, ALL_CONVERSION_FIELDS)
        self.assertFalse(delta_profile.show_preview_targets_button)
        self.assertFalse(delta_profile.show_download_metadata_button)

        saved_delta = resolve_preset_capability(
            {"preset_type": "custom", "preset_kind": "delta", "label": "Sound Music Fake"}
        )
        self.assertEqual(saved_delta.kind, PresetCapabilityKind.DELTA)

        cdb_builtin = next(p for p in PRESETS if p.get("target_family") == "cdb")
        cdb_profile = resolve_preset_capability(cdb_builtin)
        self.assertEqual(cdb_profile.kind, PresetCapabilityKind.CDB)
        self.assertTrue(cdb_profile.is_special)
        self.assertEqual(cdb_profile.panel_mode, "cdb")
        self.assertTrue(cdb_profile.lock_target_filters)
        self.assertFalse(cdb_profile.show_file_filter)
        self.assertFalse(cdb_profile.show_exclude_filter)
        self.assertFalse(cdb_profile.show_bundle_content_filter)
        self.assertEqual(cdb_profile.allowed_conversion_fields, ())
        self.assertTrue(cdb_profile.show_preview_targets_button)
        self.assertFalse(cdb_profile.show_download_metadata_button)

        saved_cdb = resolve_preset_capability(
            {"preset_type": "custom", "preset_kind": "cdb", "cdn": "SAVED", "cdn_path_filter": "*"}
        )
        self.assertEqual(saved_cdb.kind, PresetCapabilityKind.CDB)

        # Misleading label must never override typed metadata / cdn_path_filter
        ab_profile = resolve_preset_capability(
            {"label": "Video Movie Sound Fake", "cdn": "a/", "preset_type": "builtin"}
        )
        self.assertEqual(ab_profile.kind, PresetCapabilityKind.ASSET_BUNDLE)
        self.assertFalse(ab_profile.is_special)
        self.assertEqual(ab_profile.panel_mode, "standard")
        self.assertTrue(ab_profile.show_bundle_content_filter)
        self.assertEqual(
            ab_profile.allowed_conversion_fields,
            ("convert_images", "convert_storydata", "convert_text", "convert_spine"),
        )

        sound_profile = resolve_preset_capability(
            {"label": "AssetBundle Fake", "cdn": "SAVED", "cdn_path_filter": "v/|b/|s/"}
        )
        self.assertEqual(sound_profile.kind, PresetCapabilityKind.SOUND)
        self.assertFalse(sound_profile.show_assetbundle_filter)
        self.assertFalse(sound_profile.show_bundle_content_filter)
        self.assertTrue(sound_profile.show_file_filter)
        self.assertEqual(sound_profile.allowed_conversion_fields, ("convert_audio",))

        movie_profile = resolve_preset_capability({"cdn": "m/"})
        self.assertEqual(movie_profile.kind, PresetCapabilityKind.MOVIE)
        self.assertFalse(movie_profile.show_assetbundle_filter)
        self.assertFalse(movie_profile.show_bundle_content_filter)
        self.assertTrue(movie_profile.show_file_filter)
        self.assertEqual(movie_profile.allowed_conversion_fields, ("convert_video",))

        custom_profile = resolve_preset_capability({"cdn": "*", "manifest_filter": "__CUSTOM__"})
        self.assertEqual(custom_profile.kind, PresetCapabilityKind.CUSTOM)
        self.assertEqual(custom_profile.allowed_conversion_fields, ALL_CONVERSION_FIELDS)
        self.assertTrue(custom_profile.show_assetbundle_filter)
        self.assertTrue(custom_profile.show_bundle_content_filter)

    def _make_fake_panel(self) -> DownloadRightPanelWidgets:
        panel = object.__new__(DownloadRightPanelWidgets)
        for name in (
            "queue_card", "queue_parked_bar", "queue_parked_label", "btn_queue_resume",
            "queue_headline_label", "queue_source_badge_label", "queue_detail_label",
            "queue_version_warn_label", "btn_queue_return", "target_summary_box",
            "target_summary_title_label", "target_summary_desc_label", "selected_preset_notice_frame",
            "selected_preset_notice_label", "advanced_toggle_bar", "advanced_drawer_frame",
            "btn_advanced_toggle", "advanced_badge_label",
        ):
            setattr(panel, name, FakeGridWidget(name))
        panel.delta_panel = FakeGridWidget("delta_panel")
        panel.cdb_panel = FakeGridWidget("cdb_panel")
        panel.standard_panel = FakeGridWidget("standard_panel")
        panel.bundle_filter_label = FakeGridWidget("bundle_filter_label")
        panel.bundle_filter_entry = FakeGridWidget("bundle_filter_entry")
        panel.file_filter_label = FakeGridWidget("file_filter_label")
        panel.file_filter_entry = FakeGridWidget("file_filter_entry")
        panel.except_box = FakeGridWidget("except_box")
        panel.content_box = FakeGridWidget("content_box")
        panel.run_box = FakeGridWidget("run_box")
        panel.quick_enable_conv_check = FakeGridWidget("quick_enable_conv_check")
        panel.sub_conv = FakeGridWidget("sub_conv")
        panel.quick_conv_checks_by_field = {
            field: FakeGridWidget(field) for field in ALL_CONVERSION_FIELDS
        }
        panel.quick_flatten_output_check = FakeGridWidget("quick_flatten_output_check")
        panel.quick_flatten_warn_label = FakeGridWidget("quick_flatten_warn_label")
        panel.quick_prefix_filenames_check = FakeGridWidget("quick_prefix_filenames_check")
        panel.delta_baseline_status_var = FakeValue("")
        panel.delta_scope_var = FakeValue("all")
        panel.delta_legacy_scope_var = FakeValue("")
        panel.delta_legacy_scope_label = FakeGridWidget("delta_legacy_scope_label", mapped=False)
        panel.delta_include_media_var = FakeValue(False)
        panel.cdb_decode_sqlite_var = FakeValue(False)
        panel.cdb_export_nonstory_var = FakeValue(False)
        panel.cdb_skip_signature_var = FakeValue(False)
        panel.cdb_overwrite_var = FakeValue(False)
        panel.cdb_output_sqlite_entry = FakeGridWidget("cdb_output_sqlite_entry")
        panel.cdb_output_sqlite_browse_btn = FakeGridWidget("cdb_output_sqlite_browse_btn")
        panel.cdb_category_checks = {"homescreen": FakeGridWidget("homescreen")}
        panel.cdb_export_format_combo = FakeGridWidget("cdb_export_format_combo")
        panel.cdb_export_dir_entry = FakeGridWidget("cdb_export_dir_entry")
        panel.cdb_export_dir_browse_btn = FakeGridWidget("cdb_export_dir_browse_btn")
        panel.cdb_cert_entry = FakeGridWidget("cdb_cert_entry")
        panel.cdb_cert_browse_btn = FakeGridWidget("cdb_cert_browse_btn")
        panel.cdb_tally_entry = FakeGridWidget("cdb_tally_entry")
        panel.cdb_tally_browse_btn = FakeGridWidget("cdb_tally_browse_btn")
        return panel

    def _make_capability_app(self) -> tuple[KyoukaAssetExplorerApp, DownloadRightPanelWidgets]:
        panel = self._make_fake_panel()
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = False
        app.settings = RuntimeSettings()
        app._download_right_panel = panel
        app._preset_entries = [dict(DELTA_PRESET), *[{**p, "preset_type": "builtin"} for p in PRESETS]]
        app._preset_status_by_index = {}
        app.preset_tree = FakeTreeview()
        for idx, entry in enumerate(app._preset_entries):
            app.preset_tree.insert("", "end", iid=str(idx), values=(entry.get("cdn", "*"), entry.get("label", "")))
        app.btn_delete_preset = FakeGridWidget("btn_delete_preset")
        app.btn_run_delta = FakeGridWidget("btn_run_delta")
        app.btn_preview = FakeGridWidget("btn_preview")
        app.btn_download = FakeGridWidget("btn_download")
        app.btn_save_preset = FakeGridWidget("btn_save_preset")
        app.delta_include_media_check = FakeGridWidget("delta_include_media_check")
        app.delta_scope_var = panel.delta_scope_var
        app.delta_legacy_scope_var = panel.delta_legacy_scope_var
        app.delta_legacy_scope_label = panel.delta_legacy_scope_label
        app.delta_include_media_var = panel.delta_include_media_var
        app.preset_desc_var = FakeValue("")
        app.stage_var = FakeValue("")
        app.manifest_filter_var = FakeValue("")
        app.bundle_filter_var = FakeValue("")
        app.file_filter_var = FakeValue("")
        app.except_filter_var = FakeValue("")
        app.literal_search_var = FakeValue(False)
        app.cdn_path_display_var = FakeValue("* — All CDN Paths")
        app.asset_content_profile_var = FakeValue("All supported")
        app.filter_status_label = FakeGridWidget("filter_status_label")
        app.action_target_summary_var = FakeValue("")
        app.action_preview_summary_var = FakeValue("")
        app._exact_target_requires_all_content = False
        app._last_preview = None
        app._last_preview_key = None
        app._show_download_targets_tab = Mock()
        app._append_log = Mock()
        return app, panel

    def test_exact_target_and_manifest_handoff_clear_delta_selection_and_restore_capability(self) -> None:
        app, panel = self._make_capability_app()

        # Start selected on row "0" (DELTA)
        app.preset_tree.selection_set("0")
        KyoukaAssetExplorerApp._on_preset_selected(app)
        self.assertEqual(app._active_capability.kind, PresetCapabilityKind.DELTA)
        self.assertFalse(app.btn_preview.mapped)
        self.assertFalse(app.btn_download.mapped)
        self.assertTrue(panel.delta_panel.mapped)
        self.assertEqual(KyoukaAssetExplorerApp._effective_filters(app), ("", "", "", False, "*"))

        # Hand off exact .unity3d target (a/) even if a stale capability override existed
        app._active_capability_override = resolve_preset_capability(DELTA_PRESET)
        applied = KyoukaAssetExplorerApp._apply_exact_download_target(
            app,
            "storydata2_assetmanifest",
            "storydata_1001.unity3d",
            raw_cdn_path="a/storydata_1001.unity3d",
        )
        self.assertTrue(applied)
        self.assertEqual(app.preset_tree.selection(), ())
        self.assertIsNone(app._active_capability_override)
        self.assertEqual(app._active_capability.kind, PresetCapabilityKind.ASSET_BUNDLE)
        self.assertTrue(panel.standard_panel.mapped)
        self.assertFalse(panel.delta_panel.mapped)
        self.assertTrue(app.btn_preview.mapped)
        self.assertTrue(app.btn_download.mapped)
        self.assertEqual(
            KyoukaAssetExplorerApp._effective_filters(app),
            ("^(?:storydata2_assetmanifest)$", r"^(?:storydata_1001\.unity3d)$", "", False, "a/"),
        )

        # Return to row "0" (DELTA), then send an m/ Movie manifest to Download tab
        app.preset_tree.selection_set("0")
        KyoukaAssetExplorerApp._on_preset_selected(app)
        self.assertEqual(app._active_capability.kind, PresetCapabilityKind.DELTA)
        app._active_capability_override = resolve_preset_capability(DELTA_PRESET)
        app._get_selected_manifests = Mock(return_value=[SimpleNamespace(name="movie2manifest")])
        KyoukaAssetExplorerApp._send_manifest_to_download_tab(app)

        self.assertEqual(app.preset_tree.selection(), ())
        self.assertIsNone(app._active_capability_override)
        self.assertEqual(app._active_capability.kind, PresetCapabilityKind.MOVIE)
        self.assertTrue(panel.standard_panel.mapped)
        self.assertTrue(app.btn_preview.mapped)
        self.assertTrue(app.btn_download.mapped)
        self.assertEqual(
            KyoukaAssetExplorerApp._effective_filters(app),
            ("^movie2manifest$", "", "", False, "m/"),
        )

    def test_manual_cdn_path_edit_transitions_from_sound_preset_to_asset_bundle(self) -> None:
        app, panel = self._make_capability_app()
        voice_idx = str(
            next(i for i, item in enumerate(app._preset_entries) if item.get("cdn") == "v/")
        )
        app.preset_tree.selection_set(voice_idx)
        KyoukaAssetExplorerApp._on_preset_selected(app)
        self.assertEqual(app._active_capability.kind, PresetCapabilityKind.CUSTOM)
        app._set_cdn_path_filter_value("v/")
        app._dispatch_download_event(DownloadTabEvent(
            "preset_applied", int(voice_idx), "builtin", capability=PresetCapabilityKind.SOUND
        ))
        self.assertEqual(app._active_capability.kind, PresetCapabilityKind.SOUND)
        self.assertTrue(panel.quick_conv_checks_by_field["convert_audio"].mapped)
        self.assertFalse(panel.quick_conv_checks_by_field["convert_images"].mapped)

        # Manual CDN Path changes update capability immediately across a/ -> v/ -> m/ -> *
        app.cdn_path_display_var.set(CDN_PATH_VALUE_TO_LABEL["a/"])
        KyoukaAssetExplorerApp._on_manual_filter_edit(app)
        self.assertEqual(app.preset_tree.selection(), ())
        self.assertEqual(app._active_capability_profile().kind, PresetCapabilityKind.ASSET_BUNDLE)
        self.assertEqual(app._active_capability.kind, PresetCapabilityKind.ASSET_BUNDLE)
        self.assertTrue(panel.quick_conv_checks_by_field["convert_images"].mapped)
        self.assertFalse(panel.quick_conv_checks_by_field["convert_audio"].mapped)

        app.cdn_path_display_var.set(CDN_PATH_VALUE_TO_LABEL["v/"])
        KyoukaAssetExplorerApp._on_manual_filter_edit(app)
        self.assertEqual(app._active_capability.kind, PresetCapabilityKind.SOUND)
        self.assertTrue(panel.quick_conv_checks_by_field["convert_audio"].mapped)

        app.cdn_path_display_var.set(CDN_PATH_VALUE_TO_LABEL["m/"])
        KyoukaAssetExplorerApp._on_manual_filter_edit(app)
        self.assertEqual(app._active_capability.kind, PresetCapabilityKind.MOVIE)
        self.assertTrue(panel.quick_conv_checks_by_field["convert_video"].mapped)

        app.cdn_path_display_var.set(CDN_PATH_VALUE_TO_LABEL["*"])
        KyoukaAssetExplorerApp._on_manual_filter_edit(app)
        self.assertEqual(app._active_capability.kind, PresetCapabilityKind.CUSTOM)
        for field in ALL_CONVERSION_FIELDS:
            self.assertTrue(panel.quick_conv_checks_by_field[field].mapped)

    def test_cdb_local_action_accepts_complete_outcome_and_forwards_overwrite_opt_in(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root_dir = Path(temp)
            cdb_file = root_dir / "a" / "masterdata_master_0003.cdb"
            cdb_file.parent.mkdir(parents=True, exist_ok=True)
            cdb_file.write_bytes(b"placeholder")
            cert_file = root_dir / "cert.bin"
            cert_file.write_bytes(b"\x00" * 472)

            panel = SimpleNamespace(
                cdb_decode_sqlite_var=FakeValue(True),
                cdb_export_nonstory_var=FakeValue(False),
                cdb_category_vars={
                    "homescreen": FakeValue(True),
                    "guildhouse": FakeValue(False),
                    "skill": FakeValue(False),
                    "monster": FakeValue(False),
                },
                cdb_export_format_var=FakeValue("csv"),
                cdb_skip_signature_var=FakeValue(False),
                cdb_overwrite_var=FakeValue(False),
                cdb_cert_path_var=FakeValue(str(cert_file)),
                cdb_tally_path_var=FakeValue(""),
                cdb_output_sqlite_var=FakeValue(str(root_dir / "decoded.sqlite")),
                cdb_export_dir_var=FakeValue(str(root_dir / "export")),
                cdb_local_input_var=FakeValue(""),
            )

            app = object.__new__(KyoukaAssetExplorerApp)
            app.root = object()
            app.settings = RuntimeSettings(output_dir=str(root_dir))
            app._download_right_panel = panel
            app.stage_var = FakeValue("")

            def run_bg(task_fn, *, on_done=None, on_error=None, show_log=False):
                cb = SimpleNamespace(on_stage=Mock(), on_log=Mock())
                result = task_fn(cb, threading.Event())
                if on_done:
                    on_done(result)

            app._run_in_background = run_bg
            complete_report = {"outcome": "complete"}
            with (
                patch("src.gui.inspect_cdb_v3", return_value=complete_report) as mock_inspect,
                patch("src.gui.messagebox.showinfo") as info,
                patch("src.gui.messagebox.showerror") as err,
            ):
                KyoukaAssetExplorerApp._start_cdb_local_action(app)

            mock_inspect.assert_called_once()
            self.assertTrue(Path(mock_inspect.call_args.args[0]).samefile(cdb_file))
            self.assertFalse(mock_inspect.call_args.kwargs["overwrite"])
            info.assert_called_once()
            err.assert_not_called()

            # Checking cdb_overwrite_var forwards overwrite=True
            panel.cdb_overwrite_var.set(True)
            with (
                patch("src.gui.inspect_cdb_v3", return_value=complete_report) as mock_inspect,
                patch("src.gui.messagebox.showinfo") as info,
                patch("src.gui.messagebox.showerror") as err,
            ):
                KyoukaAssetExplorerApp._start_cdb_local_action(app)

            mock_inspect.assert_called_once()
            self.assertTrue(mock_inspect.call_args.kwargs["overwrite"])
            info.assert_called_once()
            err.assert_not_called()

    def test_cdb_manifest_filter_matches_only_masterdata_assetmanifest(self) -> None:
        pattern = re.compile(CDB_MANIFEST_FILTER, re.IGNORECASE)
        self.assertIsNotNone(pattern.search("masterdata_assetmanifest"))
        self.assertIsNone(pattern.search("storydata2_assetmanifest"))
        self.assertIsNone(pattern.search("icon2_assetmanifest"))

    def test_capability_transitions_switch_panels_and_widget_visibility(self) -> None:
        panel = self._make_fake_panel()

        # 1. DELTA
        panel.apply_capability(resolve_preset_capability(DELTA_PRESET))
        self.assertTrue(panel.delta_panel.mapped)
        self.assertFalse(panel.cdb_panel.mapped)
        self.assertFalse(panel.standard_panel.mapped)
        self.assertTrue(panel.content_box.mapped)
        self.assertTrue(panel.run_box.mapped)
        self.assertTrue(panel.quick_enable_conv_check.mapped)
        for field in ALL_CONVERSION_FIELDS:
            self.assertTrue(panel.quick_conv_checks_by_field[field].mapped)
        self.assertFalse(panel.quick_flatten_output_check.mapped)

        # 2. CDB
        panel.apply_capability(resolve_preset_capability({"target_family": "cdb"}))
        self.assertFalse(panel.delta_panel.mapped)
        self.assertTrue(panel.cdb_panel.mapped)
        self.assertFalse(panel.standard_panel.mapped)
        self.assertFalse(panel.content_box.mapped)
        self.assertFalse(panel.run_box.mapped)

        # 3. ASSET_BUNDLE
        panel.apply_capability(resolve_preset_capability({"cdn": "a/"}))
        self.assertTrue(panel.standard_panel.mapped)
        self.assertTrue(panel.bundle_filter_entry.mapped)
        self.assertTrue(panel.content_box.mapped)
        self.assertTrue(panel.quick_conv_checks_by_field["convert_images"].mapped)
        self.assertFalse(panel.quick_conv_checks_by_field["convert_audio"].mapped)
        self.assertFalse(panel.quick_conv_checks_by_field["convert_video"].mapped)

        # 4. SOUND
        panel.apply_capability(resolve_preset_capability({"cdn": "v/"}))
        self.assertTrue(panel.standard_panel.mapped)
        self.assertFalse(panel.bundle_filter_entry.mapped)
        self.assertFalse(panel.content_box.mapped)
        self.assertTrue(panel.file_filter_entry.mapped)
        self.assertTrue(panel.quick_conv_checks_by_field["convert_audio"].mapped)
        self.assertFalse(panel.quick_conv_checks_by_field["convert_images"].mapped)
        self.assertFalse(panel.quick_conv_checks_by_field["convert_video"].mapped)

        # 5. MOVIE
        panel.apply_capability(resolve_preset_capability({"cdn": "m/"}))
        self.assertFalse(panel.bundle_filter_entry.mapped)
        self.assertFalse(panel.content_box.mapped)
        self.assertTrue(panel.quick_conv_checks_by_field["convert_video"].mapped)
        self.assertFalse(panel.quick_conv_checks_by_field["convert_audio"].mapped)

        # 6. CUSTOM
        panel.apply_capability(resolve_preset_capability({"cdn": "*"}))
        self.assertTrue(panel.bundle_filter_entry.mapped)
        self.assertTrue(panel.content_box.mapped)
        for field in ALL_CONVERSION_FIELDS:
            self.assertTrue(panel.quick_conv_checks_by_field[field].mapped)

    def test_non_leakage_of_hidden_unity_filters_and_cdb_exact_target_rejection(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.settings = RuntimeSettings(
            enable_convert=True,
            convert_images=True,
            convert_text=True,
            convert_storydata=True,
            convert_spine=True,
            convert_audio=True,
            convert_video=True,
            flatten_extracted_output=True,
            prefix_extracted_filenames=True,
            asset_content_profile="text_story",
            skip_unindexed_content_bundles=True,
        )
        app.manifest_filter_var = FakeValue("story")
        app.bundle_filter_var = FakeValue("storydata")
        app.file_filter_var = FakeValue("secret_obj")
        app.except_filter_var = FakeValue("dummy")
        app.literal_search_var = FakeValue(True)
        app.cdn_path_display_var = FakeValue("a/ — Unity AssetBundles")
        app._exact_target_requires_all_content = False
        app.preset_tree = FakeTreeview()
        app._preset_entries = [
            dict(DELTA_PRESET),
            dict(next(p for p in PRESETS if p.get("target_family") == "cdb")),
            dict(next(p for p in PRESETS if p.get("cdn") == "v/")),
            dict(next(p for p in PRESETS if p.get("cdn") == "m/")),
            dict(
                next(
                    p
                    for p in PRESETS
                    if p.get("cdn") == "a/" and p.get("target_family") != "cdb"
                )
            ),
        ]

        # DELTA must clear manual filters and flatten/prefix, while honoring Bundle Content & conversions
        app.preset_tree.selection_set("0")
        app._download_state = DownloadTabState(highlighted_preset_kind="delta")
        self.assertEqual(KyoukaAssetExplorerApp._effective_filters(app), ("", "", "", False, "*"))
        self.assertEqual(KyoukaAssetExplorerApp._effective_except_filter(app), "")
        delta_settings = KyoukaAssetExplorerApp._settings_for_current_target(app)
        self.assertTrue(delta_settings.enable_convert)
        self.assertTrue(delta_settings.convert_images)
        self.assertTrue(delta_settings.convert_audio)
        self.assertTrue(delta_settings.convert_video)
        self.assertEqual(delta_settings.asset_content_profile, "text_story")
        self.assertTrue(delta_settings.skip_unindexed_content_bundles)
        self.assertFalse(delta_settings.flatten_extracted_output)
        self.assertFalse(delta_settings.prefix_extracted_filenames)

        # CDB must lock filters to canonical Stage A CDB target and disable all conversions
        app.preset_tree.selection_set("1")
        app._download_state = DownloadTabState(highlighted_preset_kind="cdb")
        self.assertEqual(
            KyoukaAssetExplorerApp._effective_filters(app),
            (CDB_MANIFEST_FILTER, CDB_ASSETBUNDLE_FILTER, "", False, CDB_CDN_PATH_FILTER),
        )
        self.assertEqual(KyoukaAssetExplorerApp._effective_except_filter(app), "")
        cdb_settings = KyoukaAssetExplorerApp._settings_for_current_target(app)
        self.assertFalse(cdb_settings.enable_convert)
        self.assertFalse(cdb_settings.convert_images)
        self.assertFalse(cdb_settings.convert_storydata)
        self.assertFalse(cdb_settings.convert_text)
        self.assertFalse(cdb_settings.convert_spine)
        self.assertFalse(cdb_settings.convert_audio)
        self.assertFalse(cdb_settings.convert_video)
        self.assertFalse(cdb_settings.flatten_extracted_output)
        self.assertFalse(cdb_settings.prefix_extracted_filenames)
        self.assertEqual(cdb_settings.asset_content_profile, "all")

        # SOUND must clear hidden assetbundle_filter & non-audio conversions
        app.preset_tree.selection_set("2")
        app._download_state = DownloadTabState(applied_kind=PresetCapabilityKind.SOUND)
        mf, bf, ff, _lit, _cdn = KyoukaAssetExplorerApp._effective_filters(app)
        self.assertEqual(bf, "")
        self.assertEqual(ff, "secret_obj")
        sound_settings = KyoukaAssetExplorerApp._settings_for_current_target(app)
        self.assertTrue(sound_settings.convert_audio)
        self.assertFalse(sound_settings.convert_images)
        self.assertFalse(sound_settings.convert_video)
        self.assertEqual(sound_settings.asset_content_profile, "all")

        # MOVIE must clear hidden assetbundle_filter & non-video conversions
        app.preset_tree.selection_set("3")
        app._download_state = DownloadTabState(applied_kind=PresetCapabilityKind.MOVIE)
        _mf, bf, _ff, _lit, _cdn = KyoukaAssetExplorerApp._effective_filters(app)
        self.assertEqual(bf, "")
        movie_settings = KyoukaAssetExplorerApp._settings_for_current_target(app)
        self.assertTrue(movie_settings.convert_video)
        self.assertFalse(movie_settings.convert_audio)
        self.assertFalse(movie_settings.convert_images)

        # ASSET_BUNDLE must clear audio/video conversions
        app.preset_tree.selection_set("4")
        app._download_state = DownloadTabState(applied_kind=PresetCapabilityKind.ASSET_BUNDLE)
        ab_settings = KyoukaAssetExplorerApp._settings_for_current_target(app)
        self.assertTrue(ab_settings.convert_images)
        self.assertFalse(ab_settings.convert_audio)
        self.assertFalse(ab_settings.convert_video)

        # .cdb and .sig must remain rejected by Unity exact-target whitelist
        for target_name in ("masterdata_master_0003.cdb", "masterdata_master_0004.cdb.sig"):
            with self.assertRaisesRegex(ValueError, "Unsupported manifest target type"):
                build_exact_target_filters(
                    "assetmanifest", target_name, raw_cdn_path=f"a/{target_name}"
                )
            with patch("src.gui.messagebox.showwarning") as warn:
                app._busy = False
                self.assertFalse(
                    KyoukaAssetExplorerApp._apply_exact_download_target(
                        app, "assetmanifest", target_name, raw_cdn_path=f"a/{target_name}"
                    )
                )
                warn.assert_called_once()

    def test_tooltip_modules_stay_light_and_localized(self) -> None:
        ui_dir = Path(__file__).resolve().parents[1] / "src" / "ui"
        forbidden_runtime_deps = {"gui", "config", "dataminer", "UnityPy"}
        for name in (
            "palette.py",
            "tooltips.py",
            "quick_guide_dialog.py",
            "failed_tab.py",
            "spine_tab.py",
            "log_tab.py",
            "glossary_tab.py",
            "manifests_tab.py",
            "manifest_inspect_dialog.py",
            "settings_tab.py",
            "metadata_tab.py",
            "metadata_dialogs.py",
            "download_tab.py",
            "preview_tab.py",
            "delta_review_dialog.py",
        ):
            with self.subTest(module=name):
                source = (ui_dir / name).read_text(encoding="utf-8")
                self.assertNotRegex(
                    source,
                    r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f\uff66-\uff9d]",
                )
                for node in ast.walk(ast.parse(source)):
                    if (
                        name.endswith("_tab.py")
                        or name in {
                            "manifest_inspect_dialog.py",
                            "metadata_dialogs.py",
                            "delta_review_dialog.py",
                        }
                    ) and isinstance(node, (ast.Import, ast.ImportFrom)):
                        modules = [alias.name for alias in node.names]
                        if isinstance(node, ast.ImportFrom):
                            modules.append(node.module or "")
                        for module in modules:
                            self.assertFalse(forbidden_runtime_deps.intersection(module.split(".")))
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            self.assertNotIn(alias.name.split(".")[0], {"PIL", "pystray", "UnityPy"})
                    elif isinstance(node, ast.ImportFrom):
                        self.assertNotIn((node.module or "").split(".")[0], {"PIL", "pystray", "UnityPy"})

    def test_ui_modules_do_not_import_gui_and_no_tuple_pady_on_tk_label(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        ui_dir = repo_root / "src" / "ui"
        for py_file in ui_dir.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotIn("gui", alias.name.split("."))
                elif isinstance(node, ast.ImportFrom):
                    module_name = node.module or ""
                    self.assertNotIn("gui", module_name.split("."))
                    if node.level > 0:
                        for alias in node.names:
                            self.assertNotEqual(alias.name, "gui")

        for py_file in [repo_root / "src" / "gui.py", *ui_dir.glob("*.py")]:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr == "Label" and getattr(node.func.value, "id", "") == "tk":
                        for kw in node.keywords:
                            if kw.arg == "pady":
                                self.assertNotIsInstance(
                                    kw.value,
                                    (ast.Tuple, ast.List),
                                    f"Tuple pady on tk.Label in {py_file}:{node.lineno}",
                                )

    def test_cdb_local_action_validates_rsa_and_runs_in_background(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root_dir = Path(temp)
            cdb_file = root_dir / "a" / "masterdata_master_0003.cdb"
            cdb_file.parent.mkdir(parents=True, exist_ok=True)
            cdb_file.write_bytes(b"placeholder")

            panel = SimpleNamespace(
                cdb_decode_sqlite_var=FakeValue(True),
                cdb_export_nonstory_var=FakeValue(True),
                cdb_category_vars={
                    "homescreen": FakeValue(True),
                    "guildhouse": FakeValue(False),
                    "skill": FakeValue(True),
                    "monster": FakeValue(False),
                },
                cdb_export_format_var=FakeValue("csv"),
                cdb_skip_signature_var=FakeValue(False),
                cdb_cert_path_var=FakeValue(""),
                cdb_tally_path_var=FakeValue(""),
                cdb_output_sqlite_var=FakeValue(str(root_dir / "out.sqlite")),
                cdb_export_dir_var=FakeValue(str(root_dir / "export")),
                cdb_local_input_var=FakeValue(""),
            )

            app = object.__new__(KyoukaAssetExplorerApp)
            app.root = object()
            app.settings = RuntimeSettings(output_dir=str(root_dir))
            app._download_right_panel = panel
            app.stage_var = FakeValue("")
            app._run_in_background = Mock()

            # Missing RSA cert/tally and skip_signature=False -> blocked with warning
            with patch("src.gui.messagebox.showwarning") as warn:
                KyoukaAssetExplorerApp._start_cdb_local_action(app)
                warn.assert_called_once()
                app._run_in_background.assert_not_called()

            # Valid skip_signature=True -> dispatched to background worker calling export_cdb_nonstory_texts
            panel.cdb_skip_signature_var.set(True)
            captured = {}

            def run_bg(task_fn, *, on_done=None, on_error=None, show_log=False):
                captured["show_log"] = show_log
                cb = SimpleNamespace(on_stage=Mock(), on_log=Mock())
                result = task_fn(cb, threading.Event())
                if on_done:
                    on_done(result)

            app._run_in_background = run_bg
            fake_report = {"outcome": "partial", "exported_row_counts": {"total_exported_entries": 2}}
            with (
                patch("src.gui.export_cdb_nonstory_texts", return_value=fake_report) as mock_export,
                patch("src.gui.format_cdb_export_summary", return_value="CDB_OK"),
                patch("src.gui.messagebox.showinfo") as info,
            ):
                KyoukaAssetExplorerApp._start_cdb_local_action(app)

            self.assertTrue(captured["show_log"])
            mock_export.assert_called_once()
            self.assertTrue(Path(mock_export.call_args.args[0]).samefile(cdb_file))
            self.assertEqual(mock_export.call_args.kwargs["categories"], ["homescreen", "skill"])
            self.assertTrue(mock_export.call_args.kwargs["skip_signature"])
            info.assert_called_once()

            # Missing 0003.cdb is discovered inside background worker and surfaces not_found dialog
            cdb_file.unlink()
            bg_calls = 0

            def run_bg_track(task_fn, *, on_done=None, on_error=None, show_log=False):
                nonlocal bg_calls
                bg_calls += 1
                cb = SimpleNamespace(on_stage=Mock(), on_log=Mock())
                result = task_fn(cb, threading.Event())
                if on_done:
                    on_done(result)

            app._run_in_background = run_bg_track
            with (
                patch("src.gui.export_cdb_nonstory_texts") as mock_export_missing,
                patch("src.gui.messagebox.showinfo") as info_missing,
                patch("src.gui.messagebox.showerror") as err_missing,
            ):
                KyoukaAssetExplorerApp._start_cdb_local_action(app)
            self.assertEqual(bg_calls, 1)
            mock_export_missing.assert_not_called()
            err_missing.assert_not_called()
            info_missing.assert_called_once()
            self.assertEqual(info_missing.call_args.args[0], "Local 0003.cdb Not Found")

    def test_cdb_toggle_sync_off_on_off(self) -> None:
        panel = self._make_fake_panel()

        # Initial all-False state: decode/export disabled, cert/tally enabled
        panel.sync_cdb_option_states()
        self.assertEqual(panel.cdb_output_sqlite_entry.state, "disabled")
        self.assertEqual(panel.cdb_output_sqlite_browse_btn.state, "disabled")
        self.assertEqual(panel.cdb_category_checks["homescreen"].state, "disabled")
        self.assertEqual(panel.cdb_export_format_combo.state, "disabled")
        self.assertEqual(panel.cdb_export_dir_entry.state, "disabled")
        self.assertEqual(panel.cdb_export_dir_browse_btn.state, "disabled")
        self.assertEqual(panel.cdb_cert_entry.state, "normal")
        self.assertEqual(panel.cdb_cert_browse_btn.state, "normal")
        self.assertEqual(panel.cdb_tally_entry.state, "normal")
        self.assertEqual(panel.cdb_tally_browse_btn.state, "normal")

        # Toggle all ON -> decode/export enabled (combo readonly), cert/tally disabled
        panel.cdb_decode_sqlite_var.set(True)
        panel.cdb_export_nonstory_var.set(True)
        panel.cdb_skip_signature_var.set(True)
        panel.sync_cdb_option_states()
        self.assertEqual(panel.cdb_output_sqlite_entry.state, "normal")
        self.assertEqual(panel.cdb_output_sqlite_browse_btn.state, "normal")
        self.assertEqual(panel.cdb_category_checks["homescreen"].state, "normal")
        self.assertEqual(panel.cdb_export_format_combo.state, "readonly")
        self.assertEqual(panel.cdb_export_dir_entry.state, "normal")
        self.assertEqual(panel.cdb_export_dir_browse_btn.state, "normal")
        self.assertEqual(panel.cdb_cert_entry.state, "disabled")
        self.assertEqual(panel.cdb_cert_browse_btn.state, "disabled")
        self.assertEqual(panel.cdb_tally_entry.state, "disabled")
        self.assertEqual(panel.cdb_tally_browse_btn.state, "disabled")

        # Toggle all OFF -> decode/export disabled again, cert/tally re-enabled
        panel.cdb_decode_sqlite_var.set(False)
        panel.cdb_export_nonstory_var.set(False)
        panel.cdb_skip_signature_var.set(False)
        panel.sync_cdb_option_states()
        self.assertEqual(panel.cdb_output_sqlite_entry.state, "disabled")
        self.assertEqual(panel.cdb_output_sqlite_browse_btn.state, "disabled")
        self.assertEqual(panel.cdb_category_checks["homescreen"].state, "disabled")
        self.assertEqual(panel.cdb_export_format_combo.state, "disabled")
        self.assertEqual(panel.cdb_export_dir_entry.state, "disabled")
        self.assertEqual(panel.cdb_export_dir_browse_btn.state, "disabled")
        self.assertEqual(panel.cdb_cert_entry.state, "normal")
        self.assertEqual(panel.cdb_cert_browse_btn.state, "normal")
        self.assertEqual(panel.cdb_tally_entry.state, "normal")
        self.assertEqual(panel.cdb_tally_browse_btn.state, "normal")

    def test_metadata_footer_menubutton_state_sync_and_callbacks(self) -> None:
        menu = Mock()
        footer = MetadataFooterWidgets(
            container=Mock(),
            btn_export_menu=Mock(),
            export_menu=menu,
            btn_find_related_cdn=Mock(),
            btn_cross_reference_unity=Mock(),
            menu_item_labels=METADATA_EXPORT_LABELS,
        )
        self.assertEqual(len(footer.menu_item_labels), 5)

        footer.set_db_export_enabled(False)
        self.assertEqual(menu.entryconfigure.call_count, 4)
        for idx in (0, 1, 2, 3):
            menu.entryconfigure.assert_any_call(idx, state="disabled")

        menu.entryconfigure.reset_mock()
        footer.set_db_export_enabled(True)
        for idx in (0, 1, 2, 3):
            menu.entryconfigure.assert_any_call(idx, state="normal")

        for method_name in (
            "_export_metadata_results",
            "_export_translation_entries",
            "_export_all_japanese_text",
            "_export_metadata_category_corpus",
            "_export_indexed_unity_text",
        ):
            self.assertTrue(callable(getattr(KyoukaAssetExplorerApp, method_name)))

    def test_metadata_alias_banner_updates_outside_tree_without_shifting_iids(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._require_master_db = Mock(return_value=True)
        app.metadata_query_var = FakeValue("summer kyouka")
        app.metadata_category_var = FakeValue("All metadata categories")
        app.metadata_count_var = FakeValue("")
        app.metadata_alias_banner_var = FakeValue("")
        app.metadata_alias_banner_label = FakeGridWidget("alias_banner", mapped=False)
        app.metadata_tree = FakeTreeview()
        app.metadata_tree.rows = [("stale", ("old",))]
        app.metadata_tree.selection_set("stale")
        app._show_selected_metadata_record = Mock()
        app._set_metadata_detail = Mock()

        class ResultList(list):
            alias_resolution = None

        fake_results = ResultList(
            [
                MetadataSearchResult(
                    table_name="unit_data",
                    key="122701",
                    title="キョウカ（サマー）",
                    preview="Summer Kyouka",
                    values={"unit_id": 122701},
                ),
                MetadataSearchResult(
                    table_name="unit_comments",
                    key="1227001",
                    title="Comment",
                    preview="Hello",
                    values={"id": 1227001},
                ),
            ]
        )
        fake_results.alias_resolution = AliasResolution(
            original_query="summer kyouka",
            normalized_query="summer kyouka",
            expanded_terms=("キョウカ（サマー）",),
            summary_note="Resolved alias 'summer kyouka' -> キョウカ（サマー） [122701]",
        )
        catalog = Mock()
        catalog.search.return_value = fake_results
        app._get_dataminer = Mock(return_value=SimpleNamespace(get_metadata_catalog=lambda: catalog))

        def run_bg(task_fn, *, on_done=None, **_kwargs):
            res = task_fn(SimpleNamespace(on_stage=Mock()), threading.Event())
            if on_done:
                on_done(res)

        app._run_in_background = run_bg
        KyoukaAssetExplorerApp._start_metadata_search(app)

        # Selection cleared on rebuild, tree holds strictly result rows with exact iids 0, 1
        self.assertIn(("stale",), app.metadata_tree.cleared_selections)
        self.assertEqual(app.metadata_tree.get_children(), ("0", "1"))
        self.assertIn("Resolved alias", app.metadata_alias_banner_var.get())
        self.assertTrue(app.metadata_alias_banner_label.mapped)
        self.assertNotIn("Resolved alias", app.metadata_count_var.get())

        # Subsequent search without alias expansion hides and clears banner cleanly
        plain_results = ResultList([fake_results[0]])
        plain_results.alias_resolution = AliasResolution(
            original_query="122701",
            normalized_query="122701",
        )
        catalog.search.return_value = plain_results
        app.metadata_query_var.set("122701")
        KyoukaAssetExplorerApp._start_metadata_search(app)

        self.assertEqual(app.metadata_alias_banner_var.get(), "")
        self.assertFalse(app.metadata_alias_banner_label.mapped)
        self.assertEqual(app.metadata_tree.get_children(), ("0",))

    def test_options_menu_edit_open_and_reload_aliases(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            alias_path = Path(temp) / "user_aliases.json"
            app = object.__new__(KyoukaAssetExplorerApp)
            app.root = object()
            app.stage_var = FakeValue("")
            app.metadata_alias_banner_var = FakeValue("")
            app.metadata_alias_banner_label = FakeGridWidget("alias_banner", mapped=False)
            app._append_log = Mock()

            # 1. Missing user_aliases.json -> writes valid schema_version=1 template & opens file
            with (
                patch("src.alias_catalog.runtime_state_path", return_value=alias_path),
                patch("src.gui.runtime_state_path", return_value=alias_path),
                patch("src.gui._open_file_in_os") as open_file,
                patch("src.gui.messagebox.showwarning") as warn,
            ):
                KyoukaAssetExplorerApp._edit_user_aliases(app)
                open_file.assert_called_once_with(alias_path)
                warn.assert_not_called()
            payload = json.loads(alias_path.read_text(encoding="utf-8"))
            self.assertEqual(
                payload,
                {"schema_version": 1, "characters": {}, "variants": {}, "features": {}},
            )

            # 2. Corrupt user_aliases.json -> never overwritten, warns user, still opens file
            corrupt_bytes = b"{broken json"
            alias_path.write_bytes(corrupt_bytes)
            with (
                patch("src.alias_catalog.runtime_state_path", return_value=alias_path),
                patch("src.gui.runtime_state_path", return_value=alias_path),
                patch("src.gui._open_file_in_os") as open_file,
                patch("src.gui.messagebox.showwarning") as warn,
            ):
                KyoukaAssetExplorerApp._edit_user_aliases(app)
                open_file.assert_called_once_with(alias_path)
                warn.assert_called_once()
            self.assertEqual(alias_path.read_bytes(), corrupt_bytes)

            # 3. Open Alias Folder opens containing folder
            with (
                patch("src.gui.runtime_state_path", return_value=alias_path),
                patch("src.gui._open_folder_in_os") as open_folder,
            ):
                KyoukaAssetExplorerApp._open_alias_folder(app)
                open_folder.assert_called_once_with(alias_path.parent)

            # 4. Reload Aliases clears MetadataCatalog cache and surfaces warnings on corrupt JSON
            with (
                patch("src.alias_catalog.runtime_state_path", return_value=alias_path),
                patch.object(MetadataCatalog, "clear_japanese_text_cache") as clear_cache,
                patch("src.gui.messagebox.showwarning") as warn,
            ):
                KyoukaAssetExplorerApp._reload_aliases(app)
                clear_cache.assert_called_once()
                warn.assert_called_once()
                self.assertIn("Alias reload warning", app.metadata_alias_banner_var.get())

            # 5. Reload Aliases clears banner when JSON is valid
            alias_path.write_text(
                json.dumps({"schema_version": 1, "characters": {"キョウカ": ["kyouka_custom"]}, "variants": {}, "features": {}}),
                encoding="utf-8",
            )
            with (
                patch("src.alias_catalog.runtime_state_path", return_value=alias_path),
                patch.object(MetadataCatalog, "clear_japanese_text_cache") as clear_cache,
                patch("src.gui.messagebox.showwarning") as warn,
            ):
                KyoukaAssetExplorerApp._reload_aliases(app)
                clear_cache.assert_called_once()
                warn.assert_not_called()
                self.assertEqual(app.metadata_alias_banner_var.get(), "")
                self.assertIn("cleanly", app.stage_var.get())

            # 6. Lock timeout on Edit User Aliases surfaces clean error dialog
            with (
                patch("src.gui.ensure_user_aliases_template", side_effect=TimeoutError("lock busy")),
                patch("src.gui.messagebox.showerror") as err,
            ):
                KyoukaAssetExplorerApp._edit_user_aliases(app)
                err.assert_called_once()

    def test_e2e_alias_reload_updates_fresh_metadata_catalog_search(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            tmp_dir = Path(temp)
            db_path = tmp_dir / "master.db"
            conn = sqlite3.connect(db_path)
            try:
                with conn:
                    conn.execute(
                        "CREATE TABLE unit_data "
                        "(unit_id INTEGER PRIMARY KEY, unit_name TEXT, unit_name_jp TEXT, kana TEXT)"
                    )
                    conn.execute(
                        "INSERT INTO unit_data VALUES (103601, 'Kyouka', 'キョウカ', 'きょうか')"
                    )
                    conn.execute(
                        "CREATE TABLE unit_comments "
                        "(id INTEGER PRIMARY KEY, unit_id INTEGER, description TEXT)"
                    )
                    conn.execute(
                        "INSERT INTO unit_comments VALUES (1036001, 103601, 'キョウカのお気に入りセリフ')"
                    )
            finally:
                conn.close()

            alias_path = tmp_dir / "user_aliases.json"
            alias_path.write_text(
                json.dumps({"schema_version": 1, "characters": {}, "variants": {}, "features": {}}),
                encoding="utf-8",
            )

            app = object.__new__(KyoukaAssetExplorerApp)
            app.root = object()
            app.stage_var = FakeValue("")
            app.metadata_alias_banner_var = FakeValue("")
            app.metadata_alias_banner_label = FakeGridWidget("alias_banner", mapped=False)
            app._append_log = Mock()

            MetadataCatalog.clear_japanese_text_cache()
            db = MDB(db_path)
            try:
                with patch("src.alias_catalog.runtime_state_path", return_value=alias_path):
                    before = MetadataCatalog(db).search("kyoukacustom99")
                    self.assertEqual(len(before), 0)

                    # Write a new custom alias and reload without restarting
                    alias_path.write_text(
                        json.dumps(
                            {
                                "schema_version": 1,
                                "characters": {"キョウカ": ["kyoukacustom99"]},
                                "variants": {},
                                "features": {},
                            }
                        ),
                        encoding="utf-8",
                    )
                    with patch("src.gui.messagebox.showwarning") as warn:
                        KyoukaAssetExplorerApp._reload_aliases(app)
                        warn.assert_not_called()

                    after = MetadataCatalog(db).search("kyoukacustom99")
                    self.assertIsNotNone(after.alias_resolution)
                    self.assertTrue(after.alias_resolution.has_expansion)
                    self.assertIn("キョウカ", after.alias_resolution.expanded_terms)
                    self.assertTrue(
                        any(item.values.get("unit_id") == 103601 for item in after),
                        f"Expected unit_id=103601 in results, got: {after}",
                    )
            finally:
                MetadataCatalog.clear_japanese_text_cache()
                db.close()

    def test_real_tk_panels_switch_and_footer_constructs_cleanly_when_display_available(self) -> None:
        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable in this environment: {exc}")

        try:
            container = tk.Frame(root)
            container.pack(fill="both", expand=True)
            right = ttk.Frame(container)
            right.pack(fill="both", expand=True)

            panel = build_download_right_panel(
                right,
                colors={"surface": "#FFFFFF", "success": "#438866", "danger": "#B84F67"},
                cdn_path_choices=(("a/ — Unity AssetBundles", "a/"), ("* — All CDN Paths", "*")),
                bundle_content_options={"All supported": "all"},
                initial_filter_scope="ASSET MODE",
                initial_mode="skip",
                on_manual_filter_edit=lambda: None,
                on_validate_filters=lambda: None,
                on_content_profile_changed=lambda: None,
                on_quick_mode_changed=lambda: None,
                on_quick_conv_toggled=lambda: None,
                on_push_quick_settings=lambda: None,
                on_run_delta=lambda: None,
                on_run_cdb_local=lambda: None,
                bind_tooltip=lambda _w, _fn: None,
            )
            for sample in (
                DELTA_PRESET,
                {"target_family": "cdb"},
                {"cdn": "a/"},
                {"cdn": "v/"},
                {"cdn": "m/"},
                {"cdn": "*"},
            ):
                panel.apply_capability(resolve_preset_capability(sample))
                root.update_idletasks()

            # Real-Tk CDB checkbutton command wiring (off -> on -> off)
            panel.apply_capability(resolve_preset_capability({"target_family": "cdb"}))
            root.update_idletasks()
            self.assertEqual(str(panel.cdb_output_sqlite_entry.cget("state")), "disabled")
            self.assertEqual(str(panel.cdb_export_format_combo.cget("state")), "disabled")
            self.assertEqual(str(panel.cdb_cert_entry.cget("state")), "normal")

            panel.cdb_decode_sqlite_check.invoke()
            panel.cdb_export_nonstory_check.invoke()
            panel.cdb_skip_signature_check.invoke()
            root.update_idletasks()
            self.assertEqual(str(panel.cdb_output_sqlite_entry.cget("state")), "normal")
            self.assertEqual(str(panel.cdb_category_checks["homescreen"].cget("state")), "normal")
            self.assertEqual(str(panel.cdb_export_format_combo.cget("state")), "readonly")
            self.assertEqual(str(panel.cdb_cert_entry.cget("state")), "disabled")

            panel.cdb_decode_sqlite_check.invoke()
            panel.cdb_export_nonstory_check.invoke()
            panel.cdb_skip_signature_check.invoke()
            root.update_idletasks()
            self.assertEqual(str(panel.cdb_output_sqlite_entry.cget("state")), "disabled")
            self.assertEqual(str(panel.cdb_category_checks["homescreen"].cget("state")), "disabled")
            self.assertEqual(str(panel.cdb_export_format_combo.cget("state")), "disabled")
            self.assertEqual(str(panel.cdb_cert_entry.cget("state")), "normal")

            footer = build_metadata_footer(
                container,
                on_export_results=lambda: None,
                on_export_translation=lambda: None,
                on_export_all_japanese=lambda: None,
                on_export_category_corpus=lambda: None,
                on_export_unity_text=lambda: None,
                on_find_related_cdn=lambda: None,
                on_cross_reference_unity=lambda: None,
                on_menu_hint=lambda _text: None,
                bind_tooltip=lambda _w, _fn: None,
            )
            footer.container.pack(fill="x")
            footer.set_db_export_enabled(False)
            footer.set_db_export_enabled(True)
            root.update_idletasks()
            self.assertEqual(footer.export_menu.index("end"), 4)

            # Also verify full menubar, Download tab, and Metadata tab construction in real Tk
            app = object.__new__(KyoukaAssetExplorerApp)
            app.root = root
            app.settings = RuntimeSettings()
            app._user_presets = []
            app._preset_entries = [
                dict(DELTA_PRESET),
                *[{**p, "preset_type": "builtin"} for p in PRESETS],
            ]
            app._preset_status_by_index = {}
            app._busy = False
            app._last_preview = None
            app._last_preview_key = None
            app._exact_target_requires_all_content = False
            app._metadata_download_queue = []
            app.version_var = tk.StringVar(value="10071800")
            app.stage_var = tk.StringVar(value="Ready.")
            app.notebook = ttk.Notebook(container)
            app.notebook.pack(fill="both", expand=True)

            KyoukaAssetExplorerApp._build_menubar(app)
            KyoukaAssetExplorerApp._build_tab_download(app)
            KyoukaAssetExplorerApp._build_tab_metadata(app)
            root.update_idletasks()

            # Cycle preset selections in live preset_tree (Delta -> CDB -> AssetBundle -> Sound -> Movie -> Custom)
            def _find_entry_idx(kind: PresetCapabilityKind) -> str:
                return str(
                    next(
                        i
                        for i, entry in enumerate(app._preset_entries)
                        if resolve_preset_capability(entry).kind == kind
                    )
                )

            delta_idx = _find_entry_idx(PresetCapabilityKind.DELTA)
            cdb_idx = _find_entry_idx(PresetCapabilityKind.CDB)
            asset_idx = _find_entry_idx(PresetCapabilityKind.ASSET_BUNDLE)
            sound_idx = _find_entry_idx(PresetCapabilityKind.SOUND)
            movie_idx = _find_entry_idx(PresetCapabilityKind.MOVIE)
            custom_idx = _find_entry_idx(PresetCapabilityKind.CUSTOM)
            self.assertFalse(hasattr(panel, "delta_scope_combo"))
            self.assertFalse(panel.delta_legacy_scope_label.winfo_ismapped())
            for idx, expected_kind in (
                (delta_idx, PresetCapabilityKind.DELTA),
                (cdb_idx, PresetCapabilityKind.CDB),
                (asset_idx, PresetCapabilityKind.ASSET_BUNDLE),
                (sound_idx, PresetCapabilityKind.SOUND),
                (movie_idx, PresetCapabilityKind.MOVIE),
                (custom_idx, PresetCapabilityKind.CUSTOM),
            ):
                app.preset_tree.selection_set(idx)
                KyoukaAssetExplorerApp._on_preset_selected(app)
                if expected_kind not in (PresetCapabilityKind.DELTA, PresetCapabilityKind.CDB):
                    entry = app._preset_entries[int(idx)]
                    app._set_cdn_path_filter_value(entry["cdn"])
                    app._dispatch_download_event(DownloadTabEvent(
                        "preset_applied", int(idx), "builtin", entry["label"], capability=expected_kind
                    ))
                root.update_idletasks()
                self.assertEqual(
                    KyoukaAssetExplorerApp._active_capability_profile(app).kind,
                    expected_kind,
                )
            app.preset_tree.selection_set(delta_idx)
            KyoukaAssetExplorerApp._on_preset_selected(app)
            root.update()
            app_panel = app._download_right_panel
            self.assertFalse(hasattr(app_panel, "delta_scope_combo"))
            self.assertFalse(app_panel.delta_legacy_scope_label.winfo_ismapped())
            self.assertTrue(app_panel.content_box.winfo_ismapped())
            self.assertTrue(app_panel.run_box.winfo_ismapped())
            self.assertFalse(app_panel.quick_flatten_output_check.winfo_ismapped())

            self.assertEqual(app.options_menu.entrycget(0, "label"), "Edit User Aliases (user_aliases.json)...")
            self.assertEqual(app.options_menu.entrycget(1, "label"), "Open Alias Folder...")
            self.assertEqual(app.options_menu.entrycget(3, "label"), "Reload Aliases")

            # Verify CDB default path hints refresh & button labels
            self.assertEqual(str(panel.btn_cdb_local_run.cget("text")), "Decode / Export 0003.cdb Now")
            panel.update_cdb_default_path_hints(Path("D:/OutA"))
            self.assertIn("OutA", panel.cdb_output_sqlite_hint_var.get())
            self.assertIn("OutA", panel.cdb_export_dir_hint_var.get())
            panel.update_cdb_default_path_hints(Path("D:/OutB"))
            self.assertIn("OutB", panel.cdb_output_sqlite_hint_var.get())
            self.assertIn("OutB", panel.cdb_export_dir_hint_var.get())

            app.preset_tree.selection_set(cdb_idx)  # CDB
            KyoukaAssetExplorerApp._on_preset_selected(app)
            self.assertEqual(str(app.btn_download.cget("text")), "Download / Update Raw CDB")
            app.preset_tree.selection_set(asset_idx)  # AssetBundle
            KyoukaAssetExplorerApp._on_preset_selected(app)
            self.assertEqual(str(app.btn_download.cget("text")), "Start Download")
        finally:
            root.destroy()

    def test_cdb_post_download_reporting_on_skipped_stage_a_and_occupied_explicit_dir(self) -> None:
        from src.dataminer import DatamineSummary

        with tempfile.TemporaryDirectory() as temp:
            root_dir = Path(temp)
            cdb_file = root_dir / "a" / "masterdata_master_0003.cdb"
            cdb_file.parent.mkdir(parents=True, exist_ok=True)
            cdb_file.write_bytes(b"placeholder")
            explicit_export = root_dir / "occupied_export"
            explicit_export.mkdir(parents=True)
            (explicit_export / "homescreen.csv").write_text("existing", encoding="utf-8")

            panel = SimpleNamespace(
                cdb_decode_sqlite_var=FakeValue(True),
                cdb_export_nonstory_var=FakeValue(True),
                cdb_category_vars={
                    "homescreen": FakeValue(True),
                    "guildhouse": FakeValue(False),
                    "skill": FakeValue(False),
                    "monster": FakeValue(False),
                },
                cdb_export_format_var=FakeValue("csv"),
                cdb_skip_signature_var=FakeValue(True),
                cdb_overwrite_var=FakeValue(False),
                cdb_cert_path_var=FakeValue(""),
                cdb_tally_path_var=FakeValue(""),
                cdb_output_sqlite_var=FakeValue(str(root_dir / "out.sqlite")),
                cdb_export_dir_var=FakeValue(str(explicit_export)),
                cdb_local_input_var=FakeValue(""),
            )

            app = object.__new__(KyoukaAssetExplorerApp)
            app.root = object()
            app.settings = RuntimeSettings(output_dir=str(root_dir))
            app._download_right_panel = panel
            app._busy = False
            app._last_preview = None
            app._last_preview_key = None
            app._exact_target_requires_all_content = False
            app.preset_tree = FakeTreeview()
            app._preset_entries = [dict(DELTA_PRESET), dict(PRESETS[0])]
            app.preset_tree.selection_set("1")  # CDB
            app._download_state = DownloadTabState(highlighted_preset_kind="cdb")
            app.manifest_filter_var = FakeValue(CDB_MANIFEST_FILTER)
            app.bundle_filter_var = FakeValue(CDB_ASSETBUNDLE_FILTER)
            app.file_filter_var = FakeValue("")
            app.except_filter_var = FakeValue("")
            app.literal_search_var = FakeValue(False)
            app.cdn_path_display_var = FakeValue("a/ — Unity AssetBundles")
            app.stats_var = FakeValue("")
            app.stage_var = FakeValue("")
            app.filter_status_label = SimpleNamespace(cget=lambda _k: "Valid")
            app._validate_filters_live = lambda: True
            app._refresh_failed_table = Mock()
            logs: list[tuple[str, str]] = []
            app._append_log = lambda lvl, msg: logs.append((lvl, msg))

            # Stage A skipped pre-existing 0003.cdb (0 DL, 1 SKIP) -> C1/C2 still executes!
            stage_a_summary = DatamineSummary(total_targets=1, downloaded=0, skipped=1, failed_downloads=0)
            dm_mock = SimpleNamespace(datamine=Mock(return_value=stage_a_summary))
            app._get_dataminer = Mock(return_value=dm_mock)

            msgbox_calls_during_worker: list[str] = []
            worker_finished = False

            def run_bg(task_fn, *, on_done=None, **_kw):
                nonlocal worker_finished
                cb = SimpleNamespace(on_stage=Mock(), on_log=lambda lvl, msg: logs.append((lvl, msg)))
                with (
                    patch("src.gui.messagebox.showerror", side_effect=lambda *a, **k: msgbox_calls_during_worker.append("err")),
                    patch("src.gui.messagebox.showinfo", side_effect=lambda *a, **k: msgbox_calls_during_worker.append("info")),
                    patch("src.gui.messagebox.showwarning", side_effect=lambda *a, **k: msgbox_calls_during_worker.append("warn")),
                ):
                    result = task_fn(cb, threading.Event())
                worker_finished = True
                if on_done:
                    on_done(result)

            app._run_in_background = run_bg
            failed_export_report = {
                "outcome": "failed",
                "exit_code": 1,
                "first_failed_stage": "export_write",
                "message": f"Destination already exists; pass --overwrite explicitly: {explicit_export / 'homescreen.csv'}.",
                "export_dir": str(explicit_export),
                "exported_row_counts": {"by_category": {}, "total_exported_entries": 0},
            }
            with (
                patch("src.gui.export_cdb_nonstory_texts", return_value=failed_export_report) as mock_export,
                patch("src.gui.DownloadCompleteDialog") as main_dlg,
                patch("src.gui.messagebox.showerror") as main_err,
            ):
                KyoukaAssetExplorerApp._start_download(app)

            self.assertTrue(worker_finished)
            self.assertEqual(msgbox_calls_during_worker, [])
            mock_export.assert_called_once()
            self.assertEqual(stage_a_summary.converted, 0)
            self.assertIsNotNone(stage_a_summary.cdb_post_summary)
            self.assertEqual(stage_a_summary.cdb_post_summary["outcome"], "failed")
            self.assertEqual(stage_a_summary.cdb_post_summary["first_failed_stage"], "export_write")
            self.assertIn("1 failed", app.stage_var.get())
            self.assertNotIn("0 failed", app.stage_var.get())
            self.assertIn(str(explicit_export), app.stage_var.get())
            self.assertTrue(any("=== SUMMARY (" in m for _lvl, m in logs))
            self.assertFalse(any("RINGKASAN" in m for _lvl, m in logs))
            self.assertTrue(any(lvl == "error" and "[CDB SUMMARY]" in m for lvl, m in logs))
            main_dlg.assert_called_once()
            main_err.assert_not_called()

            # Even if .sig failed download in Stage A, valid local 0003.cdb still runs C1/C2
            logs.clear()
            sig_fail_summary = DatamineSummary(
                total_targets=2, downloaded=0, skipped=1, failed_downloads=1,
                errors=["Download failed for masterdata_master_0004.cdb.sig"],
            )
            dm_mock.datamine.return_value = sig_fail_summary
            ok_report = {
                "outcome": "partial",
                "exit_code": 2,
                "first_failed_stage": None,
                "message": "Exported.",
                "export_dir": str(root_dir / "cdb_nonstory_export" / "run_20261206_000001"),
                "cdb_decryption": {"output_sqlite_path": str(root_dir / "out.sqlite"), "output_sqlite_reused_identical": True},
                "exported_row_counts": {"by_category": {"homescreen": {"table_rows": 4, "exported_entries": 4}}, "total_exported_entries": 4},
            }
            with (
                patch("src.gui.export_cdb_nonstory_texts", return_value=ok_report),
                patch("src.gui.DownloadCompleteDialog") as main_info_dlg,
                patch("src.gui.messagebox.showinfo") as main_info,
            ):
                KyoukaAssetExplorerApp._start_download(app)
            self.assertEqual(sig_fail_summary.cdb_post_summary["outcome"], "partial")
            self.assertTrue(sig_fail_summary.cdb_post_summary["reused_identical"])
            main_info_dlg.assert_called_once()
            main_info.assert_not_called()

            # Specifically, a .sig failure on 0003.cdb itself ("DL masterdata_master_0003.cdb.sig: HTTP 404")
            # must NOT false-trigger the 0003.cdb download-failure guard when local 0003.cdb is valid.
            logs.clear()
            sig_0003_fail_summary = DatamineSummary(
                total_targets=2,
                downloaded=1,
                skipped=0,
                failed_downloads=1,
                errors=["DL masterdata_master_0003.cdb.sig: HTTP 404"],
            )
            dm_mock.datamine.return_value = sig_0003_fail_summary
            with (
                patch("src.gui.export_cdb_nonstory_texts", return_value=ok_report) as mock_sig_export,
                patch("src.gui.DownloadCompleteDialog") as main_sig_dlg,
                patch("src.gui.messagebox.showinfo") as main_sig_info,
            ):
                KyoukaAssetExplorerApp._start_download(app)
            mock_sig_export.assert_called_once()
            self.assertEqual(sig_0003_fail_summary.cdb_post_summary["outcome"], "partial")
            self.assertTrue(sig_0003_fail_summary.cdb_post_summary["reused_identical"])
            main_sig_dlg.assert_called_once()
            main_sig_info.assert_not_called()

            # If 0003.cdb itself failed Stage A download, C1/C2 reports skipped explicitly
            logs.clear()
            cdb_fail_summary = DatamineSummary(
                total_targets=1, downloaded=0, skipped=0, failed_downloads=1,
                errors=["Download failed for masterdata_master_0003.cdb"],
            )
            dm_mock.datamine.return_value = cdb_fail_summary
            with (
                patch("src.gui.export_cdb_nonstory_texts") as mock_skip_export,
                patch("src.gui.DownloadCompleteDialog") as main_warn_dlg,
                patch("src.gui.messagebox.showwarning") as main_warn,
            ):
                KyoukaAssetExplorerApp._start_download(app)
            mock_skip_export.assert_not_called()
            self.assertEqual(cdb_fail_summary.cdb_post_summary["outcome"], "skipped")
            main_warn_dlg.assert_called_once()
            main_warn.assert_not_called()

    def test_cdb_c1_only_does_not_surface_deleted_temp_sqlite_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root_dir = Path(temp)
            cdb_file = root_dir / "a" / "masterdata_master_0003.cdb"
            cdb_file.parent.mkdir(parents=True, exist_ok=True)
            cdb_file.write_bytes(b"placeholder")

            panel = SimpleNamespace(
                cdb_decode_sqlite_var=FakeValue(False),
                cdb_export_nonstory_var=FakeValue(False),
                cdb_category_vars={
                    "homescreen": FakeValue(False),
                    "guildhouse": FakeValue(False),
                    "skill": FakeValue(False),
                    "monster": FakeValue(False),
                },
                cdb_export_format_var=FakeValue("csv"),
                cdb_skip_signature_var=FakeValue(True),
                cdb_overwrite_var=FakeValue(False),
                cdb_cert_path_var=FakeValue(""),
                cdb_tally_path_var=FakeValue(""),
                cdb_output_sqlite_var=FakeValue(str(root_dir / "unused.sqlite")),
                cdb_export_dir_var=FakeValue(""),
                cdb_local_input_var=FakeValue(""),
            )

            app = object.__new__(KyoukaAssetExplorerApp)
            app.root = object()
            app.settings = RuntimeSettings(output_dir=str(root_dir))
            app._download_right_panel = panel
            app.stage_var = FakeValue("")

            captured_enriched: dict[str, Any] = {}

            def run_bg(task_fn, *, on_done=None, on_error=None, show_log=False):
                cb = SimpleNamespace(on_stage=Mock(), on_log=Mock())
                result = task_fn(cb, threading.Event())
                captured_enriched.update(result)
                if on_done:
                    on_done(result)

            app._run_in_background = run_bg

            def fake_inspect(_src, temp_sqlite, **_kw):
                return {
                    "outcome": "partial",
                    "exit_code": 2,
                    "first_failed_stage": None,
                    "message": "Verified C1 in temp SQLite.",
                    "output": {"path": str(temp_sqlite), "reused_identical": True},
                }

            with (
                patch("src.gui.inspect_cdb_v3", side_effect=fake_inspect) as mock_inspect,
                patch("src.gui.messagebox.showinfo") as main_info,
            ):
                KyoukaAssetExplorerApp._start_cdb_local_action(app)

            mock_inspect.assert_called_once()
            cdb_summary = captured_enriched.get("_cdb_summary")
            self.assertIsNotNone(cdb_summary)
            self.assertEqual(cdb_summary["outcome"], "partial")
            self.assertFalse(cdb_summary["decode_sqlite"])
            self.assertIsNone(cdb_summary["sqlite_path"])
            self.assertFalse(cdb_summary["reused_identical"])
            main_info.assert_called_once()
            dialog_detail = main_info.call_args.args[1]
            self.assertNotIn("SQLite path:", dialog_detail)
            self.assertNotIn("inspect_0003.sqlite", dialog_detail)
            self.assertNotIn("unused.sqlite", dialog_detail)

    def test_flatten_checkbox_auto_suggests_prefix_and_allows_explicit_uncheck(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            cfg_path = Path(temp) / "kyouka_config.json"
            app = object.__new__(KyoukaAssetExplorerApp)
            app.settings = RuntimeSettings()
            app.settings.save = lambda: RuntimeSettings.save(app.settings, cfg_path)
            app.quick_enable_conv_var = FakeValue(True)
            app.quick_conv_img = FakeValue(True)
            app.quick_conv_story = FakeValue(True)
            app.quick_conv_text = FakeValue(True)
            app.quick_conv_spine = FakeValue(False)
            app.quick_conv_audio = FakeValue(False)
            app.quick_conv_video = FakeValue(False)
            app.quick_flatten_output_var = FakeValue(False)
            app.quick_prefix_filenames_var = FakeValue(False)
            app.set_enable_conv = FakeValue(True)
            app.set_conv_img = FakeValue(True)
            app.set_conv_story = FakeValue(True)
            app.set_conv_text = FakeValue(True)
            app.set_conv_spine = FakeValue(False)
            app.set_conv_audio = FakeValue(False)
            app.set_conv_video = FakeValue(False)

            # Turn Flatten ON -> auto-checks Prefix
            app.quick_flatten_output_var.set(True)
            KyoukaAssetExplorerApp._on_flatten_toggled(app)
            self.assertTrue(app.quick_prefix_filenames_var.get())
            self.assertTrue(app.settings.flatten_extracted_output)
            self.assertTrue(app.settings.prefix_extracted_filenames)

            # User explicitly unchecks Prefix -> Flatten stays ON, Prefix stays OFF
            app.quick_prefix_filenames_var.set(False)
            KyoukaAssetExplorerApp._push_quick_settings(app)
            self.assertTrue(app.settings.flatten_extracted_output)
            self.assertFalse(app.settings.prefix_extracted_filenames)

            # Reload persisted settings
            reloaded = RuntimeSettings.load(cfg_path)
            self.assertTrue(reloaded.flatten_extracted_output)
            self.assertFalse(reloaded.prefix_extracted_filenames)

    def test_delta_content_filtered_bundles_stay_pending_while_satisfied_targets_resolve(self) -> None:
        from src.asset_bundle import AssetBundle
        from src.bundle_content_index import BundleContentIndex, BundleContentSummary
        from src.dataminer import Dataminer
        from src.delta_update import ManifestTarget, prepare_delta_plan

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base_targets = [
                ManifestTarget(
                    manifest_name="storydata2_assetmanifest",
                    kind="asset_bundle",
                    asset_name="base.unity3d",
                    cdn_path="a/base.unity3d",
                    local_path="a/base.unity3d",
                    content_hash="h-base",
                    size=10,
                )
            ]
            prepare_delta_plan(
                output_dir=root,
                current_truth_version=1000,
                current_targets=base_targets,
            )

            story_target = ManifestTarget(
                manifest_name="storydata2_assetmanifest",
                kind="asset_bundle",
                asset_name="storydata_1001.unity3d",
                cdn_path="a/storydata_1001.unity3d",
                local_path="a/storydata/assetbundle/storydata_1001.unity3d",
                content_hash="h-story",
                size=11,
            )
            image_target = ManifestTarget(
                manifest_name="still2_assetmanifest",
                kind="asset_bundle",
                asset_name="still_2002.unity3d",
                cdn_path="a/still_2002.unity3d",
                local_path="a/still/assetbundle/still_2002.unity3d",
                content_hash="h-still",
                size=12,
            )
            plan = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1001,
                current_targets=[*base_targets, story_target, image_target],
            )
            selected = plan.select("all")
            self.assertEqual(len(selected), 2)

            story_bundle = AssetBundle(
                "a/storydata_1001.unity3d",
                "h-story",
                11,
                base_dir=root,
                manifest_name="storydata2_assetmanifest",
            )
            image_bundle = AssetBundle(
                "a/still_2002.unity3d",
                "h-still",
                12,
                base_dir=root,
                manifest_name="still2_assetmanifest",
            )
            story_bundle.path.parent.mkdir(parents=True, exist_ok=True)
            story_bundle.path.write_bytes(b"story-bytes")
            image_bundle.path.parent.mkdir(parents=True, exist_ok=True)
            image_bundle.path.write_bytes(b"image-bytes!")

            # Seed local BundleContentIndex so image_bundle is classified as image-only
            # and story_bundle as story-bearing; image_bundle will be content_filtered_bundles.
            import hashlib
            story_sha = hashlib.sha256(b"story-bytes").hexdigest()
            image_sha = hashlib.sha256(b"image-bytes!").hexdigest()
            idx = BundleContentIndex(root / ".kyouka_bundle_index.json")
            idx.store(
                "h-story",
                11,
                "a/storydata_1001.unity3d",
                "storydata_1001.unity3d",
                BundleContentSummary(story_assets=1),
                local_sha256=story_sha,
            )
            idx.store(
                "h-still",
                12,
                "a/still_2002.unity3d",
                "still_2002.unity3d",
                BundleContentSummary(image_assets=1),
                local_sha256=image_sha,
            )

            class FakeManifest:
                def __init__(self, name: str, items: list[AssetBundle]) -> None:
                    self.name = name
                    self._base_dir = root
                    self._items = items

                def get_files(self, _pat: str = "") -> list[AssetBundle]:
                    return list(self._items)

            FakeManifest.__name__ = "Manifest"
            manifests = [
                FakeManifest("storydata2_assetmanifest", [story_bundle]),
                FakeManifest("still2_assetmanifest", [image_bundle]),
            ]

            settings = RuntimeSettings(
                output_dir=str(root),
                asset_content_profile="text_story",
                skip_unindexed_content_bundles=False,
                enable_convert=False,
                download_mode="skip",
            )
            miner = Dataminer(version=1001, settings=settings)

            app = object.__new__(KyoukaAssetExplorerApp)
            app.settings = settings
            app.delta_include_media_var = FakeValue(False)
            app._get_dataminer = Mock(return_value=miner)
            app._merge_download_summaries = KyoukaAssetExplorerApp._merge_download_summaries
            app._on_pipeline_finished = Mock()

            def run_bg(task_fn, *, on_done=None, **_kwargs):
                cb = SimpleNamespace(on_stage=Mock(), on_log=Mock(), on_progress=Mock())
                res = task_fn(cb, threading.Event())
                if on_done:
                    on_done(res)

            app._run_in_background = run_bg

            def fake_inspect_worker(payload, *_args, **_kwargs):
                bundle_path = str(payload[0])
                if "storydata_1001" in bundle_path:
                    return (BundleContentSummary(story_assets=1), [])
                return (BundleContentSummary(image_assets=1), [])

            with (
                patch("src.config.Config.disable_multiprocessing", True),
                patch.object(Dataminer, "get_manifests", return_value=manifests),
                patch("src.dataminer._inspect_bundle_content_worker", side_effect=fake_inspect_worker),
                patch.object(AssetBundle, "download", return_value="skipped"),
            ):
                KyoukaAssetExplorerApp._download_delta_selection(app, plan, selected)

            # story_target resolved; image_target (content_filtered) MUST remain queued!
            refreshed = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1001,
                current_targets=[*base_targets, story_target, image_target],
            )
            remaining = refreshed.select("all")
            self.assertEqual([t.asset_name for t in remaining], ["still_2002.unity3d"])

            # Now test when ALL selected targets are content-filtered -> nothing resolved.
            with (
                patch("src.config.Config.disable_multiprocessing", True),
                patch.object(Dataminer, "get_manifests", return_value=[manifests[1]]),
                patch("src.dataminer._inspect_bundle_content_worker", side_effect=fake_inspect_worker),
                patch.object(AssetBundle, "download", return_value="skipped"),
            ):
                KyoukaAssetExplorerApp._download_delta_selection(app, refreshed, remaining)

            after_all_filtered = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1001,
                current_targets=[*base_targets, story_target, image_target],
            )
            self.assertEqual(
                [t.asset_name for t in after_all_filtered.select("all")],
                ["still_2002.unity3d"],
            )

    def test_legacy_delta_scope_badge_and_execution_compatibility(self) -> None:
        app, panel = self._make_capability_app()
        app._preset_entries.append(
            {
                "id": "legacy-event-delta",
                "name": "Legacy Event Delta",
                "label": "Legacy Event Delta",
                "cdn": "SAVED",
                "preset_type": "custom",
                "preset_kind": "delta",
                "delta_scope": "event",
                "delta_include_media": True,
            }
        )
        legacy_idx = str(len(app._preset_entries) - 1)
        app.preset_tree.insert("", "end", iid=legacy_idx, values=("SAVED", "Legacy Event Delta"))

        # Built-in Delta hides legacy badge and uses scope="all"
        app.preset_tree.selection_set("0")
        KyoukaAssetExplorerApp._on_preset_selected(app)
        self.assertFalse(panel.delta_legacy_scope_label.mapped)
        self.assertEqual(panel.delta_scope_var.get(), "all")

        # Selecting legacy Delta recipe with delta_scope="event" shows muted badge
        app.preset_tree.selection_set(legacy_idx)
        KyoukaAssetExplorerApp._on_preset_selected(app)
        self.assertTrue(panel.delta_legacy_scope_label.mapped)
        self.assertEqual(
            panel.delta_legacy_scope_var.get(),
            "Legacy saved scope active: Event-linked only",
        )
        self.assertTrue(panel.delta_include_media_var.get())
        self.assertEqual(panel.delta_scope_var.get(), "event")

        # Running Delta Update honors legacy scope="event"
        app.version_var = FakeValue("10071800")
        app._run_in_background = Mock()
        fake_plan = Mock()
        fake_plan.select.return_value = []
        fake_plan.added_count = 0
        fake_plan.changed_count = 0
        fake_plan.changed_master_records = 0
        fake_plan.unit_candidate_count = 0
        fake_plan.event_candidate_count = 0
        fake_plan.master_snapshot_available = False
        fake_plan.pending_master_translation_items = []
        fake_plan.baseline_initialized = False
        fake_plan.baseline_truth_version = 10071700
        fake_plan.master_baseline_initialized = False
        fake_plan.master_snapshot_truncated_tables = ()
        fake_plan.current_truth_version = 10071800

        with tempfile.TemporaryDirectory() as td:
            app.settings = RuntimeSettings(output_dir=td)
            KyoukaAssetExplorerApp._start_delta_update(app)
            task_fn = app._run_in_background.call_args.args[0]
            dm = Mock()
            dm.version = 10071800
            dm.get_manifests.return_value = []
            app._get_dataminer = Mock(return_value=dm)
            with (
                patch("src.gui.DatabaseUpdater.for_settings", side_effect=RuntimeError("offline")),
                patch("src.gui.DatabaseUpdater.validate_database_file", return_value=SimpleNamespace(valid=False)),
                patch("src.gui.RobustDownloader"),
                patch("src.gui.build_manifest_targets", return_value=[]),
                patch("src.gui.prepare_delta_plan", return_value=fake_plan),
            ):
                task_fn(SimpleNamespace(on_stage=Mock(), on_log=Mock()), threading.Event())
            fake_plan.select.assert_called_once_with("event", include_media=True)

        # Switching back to built-in Delta clears and hides the legacy badge
        app.preset_tree.selection_set("0")
        KyoukaAssetExplorerApp._on_preset_selected(app)
        self.assertFalse(panel.delta_legacy_scope_label.mapped)
        self.assertEqual(panel.delta_legacy_scope_var.get(), "")

    def test_settings_codec_auto_detect_matrix_and_non_mutation(self) -> None:
        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable in this environment: {exc}")

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            custom_vgm = tmp / "custom_vgm.exe"
            custom_usm = tmp / "custom_usm.exe"
            bundled_dir = tmp / "usmtoolkit"
            bundled_vgm_dir = bundled_dir / "vgmstream"
            bundled_vgm_dir.mkdir(parents=True)
            bundled_vgm = bundled_vgm_dir / "vgmstream-cli.exe"
            bundled_usm = bundled_dir / "UsmToolkit.exe"
            path_vgm = tmp / "path_vgm.exe"
            for f in (custom_vgm, custom_usm, bundled_vgm, bundled_usm, path_vgm):
                f.write_bytes(b"exe")
            config_file = tmp / "kyouka_config.json"

            try:
                app = object.__new__(KyoukaAssetExplorerApp)
                app.root = root
                app.settings = RuntimeSettings(output_dir=str(tmp))
                app._explicit_widget_tooltips = {}
                app._settings_tab_widgets = []
                app._append_log = Mock()
                app.notebook = ttk.Notebook(root)
                app.quick_mode_combo = Mock()
                app.quick_enable_conv_var = FakeValue(False)
                app.quick_conv_img = FakeValue(True)
                app.quick_conv_story = FakeValue(True)
                app.quick_conv_text = FakeValue(True)
                app.quick_conv_spine = FakeValue(False)
                app.quick_conv_audio = FakeValue(False)
                app.quick_conv_video = FakeValue(False)
                app._quick_conv_checks = []
                app.asset_content_profile_var = FakeValue("All supported")
                app.skip_unindexed_content_var = FakeValue(False)
                app._update_download_action_summary = Mock()

                KyoukaAssetExplorerApp._build_tab_settings(app)
                self.assertFalse(hasattr(app, "audio_codec_hint_label"))
                self.assertFalse(hasattr(app, "video_codec_hint_label"))
                self.assertFalse(hasattr(app, "audio_codec_hint_var"))
                self.assertFalse(hasattr(app, "video_codec_hint_var"))

                # 1. None installed: clean, non-fatal, blank textboxes, strict base labels
                with (
                    patch("src.config.Config.vgmstream_path", tmp / "missing_vgm"),
                    patch("src.config.Config.usmtoolkit_path", tmp / "missing_usm"),
                    patch("src.config.shutil.which", return_value=None),
                    patch("src.gui.messagebox.showinfo") as info,
                ):
                    KyoukaAssetExplorerApp._sync_settings_to_widgets(app)
                    self.assertEqual(app.audio_codec_label.cget("text"), "Audio Codec:")
                    self.assertEqual(app.video_codec_label.cget("text"), "Video Codec:")
                    self.assertEqual(app.set_vgm_path.get(), "")
                    self.assertEqual(app.set_usm_path.get(), "")
                    KyoukaAssetExplorerApp._auto_detect_codecs(app)
                    info.assert_called_once()
                    self.assertEqual(app.set_vgm_path.get(), "")
                    self.assertEqual(app.set_usm_path.get(), "")
                    self.assertFalse(config_file.exists())

                # 2. Bundled defaults resolved on open: populates textboxes WITHOUT mutating settings or saving config
                with (
                    patch("src.config.Config.vgmstream_path", bundled_vgm),
                    patch("src.config.Config.usmtoolkit_path", bundled_usm),
                    patch("src.config.shutil.which", return_value=None),
                    patch("src.config.SETTINGS_PATH", config_file),
                ):
                    KyoukaAssetExplorerApp._sync_settings_to_widgets(app)
                    self.assertEqual(app.settings.vgmstream_path, "")
                    self.assertEqual(app.settings.usmtoolkit_path, "")
                    self.assertEqual(Path(app.set_vgm_path.get()).resolve(), bundled_vgm.resolve())
                    self.assertEqual(Path(app.set_usm_path.get()).resolve(), bundled_usm.resolve())
                    self.assertEqual(app.audio_codec_label.cget("text"), "Audio Codec:")
                    self.assertEqual(app.video_codec_label.cget("text"), "Video Codec:")
                    self.assertFalse(config_file.exists())

                # 3. PATH-only detection via Auto-Detect populates blank fields without saving
                app.settings = RuntimeSettings(output_dir=str(tmp))
                with (
                    patch("src.config.Config.vgmstream_path", tmp / "missing_vgm"),
                    patch("src.config.Config.usmtoolkit_path", tmp / "missing_usm"),
                    patch(
                        "src.config.shutil.which",
                        side_effect=lambda exe: str(path_vgm) if "vgm" in exe else None,
                    ),
                    patch("src.gui.messagebox.showinfo"),
                ):
                    KyoukaAssetExplorerApp._sync_settings_to_widgets(app)
                    self.assertEqual(Path(app.set_vgm_path.get()).resolve(), path_vgm.resolve())
                    app.set_vgm_path.set("")
                    KyoukaAssetExplorerApp._auto_detect_codecs(app)
                    self.assertEqual(Path(app.set_vgm_path.get()).resolve(), path_vgm.resolve())
                    self.assertEqual(app.set_usm_path.get(), "")
                    self.assertEqual(app.settings.vgmstream_path, "")
                    self.assertEqual(app.audio_codec_label.cget("text"), "Audio Codec:")
                    self.assertFalse(config_file.exists())

                # 4. Explicit valid manual override is NEVER overwritten by Auto-Detect
                #    and missing vgmstream/test.exe triggers a showwarning dialog (not showinfo)
                app.settings = RuntimeSettings(
                    output_dir=str(tmp),
                    vgmstream_path=str(custom_vgm),
                    usmtoolkit_path="",
                )
                with (
                    patch("src.config.Config.vgmstream_path", bundled_vgm),
                    patch("src.config.Config.usmtoolkit_path", bundled_usm),
                    patch("src.config.shutil.which", return_value=None),
                    patch("src.gui.messagebox.showinfo") as info,
                    patch("src.gui.messagebox.showwarning") as warn,
                ):
                    KyoukaAssetExplorerApp._sync_settings_to_widgets(app)
                    self.assertEqual(app.set_vgm_path.get(), str(custom_vgm))
                    self.assertEqual(Path(app.set_usm_path.get()).resolve(), bundled_usm.resolve())
                    KyoukaAssetExplorerApp._auto_detect_codecs(app)
                    self.assertEqual(app.set_vgm_path.get(), str(custom_vgm))
                    self.assertEqual(Path(app.set_usm_path.get()).resolve(), bundled_usm.resolve())
                    self.assertEqual(app.audio_codec_label.cget("text"), "Audio Codec:")
                    self.assertEqual(app.video_codec_label.cget("text"), "Video Codec:")
                    info.assert_not_called()
                    warn.assert_called_once()
                    dialog_msg = warn.call_args.args[1]
                    self.assertIn("vgmstream\\test.exe", dialog_msg)
                    self.assertIn("vgmstream-cli.exe", dialog_msg)
                    self.assertFalse((bundled_vgm_dir / "test.exe").exists())
                    self.assertFalse(config_file.exists())
            finally:
                root.destroy()

    def test_unrelated_settings_save_does_not_pin_auto_detected_codec_paths(self) -> None:
        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable in this environment: {exc}")

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bundled_dir = tmp / "usmtoolkit"
            bundled_vgm_dir = bundled_dir / "vgmstream"
            bundled_vgm_dir.mkdir(parents=True)
            bundled_vgm = bundled_vgm_dir / "vgmstream-cli.exe"
            bundled_usm = bundled_dir / "UsmToolkit.exe"
            custom_vgm = tmp / "custom_vgm.exe"
            for f in (bundled_vgm, bundled_usm, custom_vgm):
                f.write_bytes(b"exe")
            config_file = tmp / "kyouka_config.json"

            try:
                app = object.__new__(KyoukaAssetExplorerApp)
                app.root = root
                app.settings = RuntimeSettings(output_dir=str(tmp))
                app._explicit_widget_tooltips = {}
                app._settings_tab_widgets = []
                app._append_log = Mock()
                app._sync_truth_version_label = Mock()
                app._invalidate_download_preview = Mock()
                app._render_download_workspace = Mock()
                app._invalidate_explorer_alias_cache = Mock()
                app._refresh_tool_badges = Mock()
                app._refresh_master_db_status = Mock()
                app._dm_lock = threading.Lock()
                app._dm = None
                app.notebook = ttk.Notebook(root)
                app.quick_mode_combo = Mock()
                app.quick_enable_conv_var = FakeValue(False)
                app.quick_conv_img = FakeValue(True)
                app.quick_conv_story = FakeValue(True)
                app.quick_conv_text = FakeValue(True)
                app.quick_conv_spine = FakeValue(False)
                app.quick_conv_audio = FakeValue(False)
                app.quick_conv_video = FakeValue(False)
                app._quick_conv_checks = []
                app.asset_content_profile_var = FakeValue("All supported")
                app.skip_unindexed_content_var = FakeValue(False)
                app._update_download_action_summary = Mock()

                with (
                    patch("src.config.Config.vgmstream_path", bundled_vgm),
                    patch("src.config.Config.usmtoolkit_path", bundled_usm),
                    patch("src.config.shutil.which", return_value=None),
                    patch.object(config_module, "SETTINGS_PATH", config_file),
                    patch("src.gui.SETTINGS_PATH", config_file),
                    patch("src.gui.messagebox.showinfo"),
                    patch("src.gui.messagebox.showerror") as showerror,
                ):
                    KyoukaAssetExplorerApp._build_tab_settings(app)
                    KyoukaAssetExplorerApp._sync_settings_to_widgets(app)
                    self.assertEqual(Path(app.set_vgm_path.get()).resolve(), bundled_vgm.resolve())
                    self.assertEqual(Path(app.set_usm_path.get()).resolve(), bundled_usm.resolve())

                    # 1. Edit an unrelated setting and save -> auto-detected codec paths stay "" in config
                    app.set_workers.set(6)
                    KyoukaAssetExplorerApp._save_settings_from_tab(app)
                    showerror.assert_not_called()
                    loaded = RuntimeSettings.load(path=config_file)
                    self.assertEqual(loaded.max_workers, 6)
                    self.assertEqual(loaded.vgmstream_path, "")
                    self.assertEqual(loaded.usmtoolkit_path, "")
                    self.assertEqual(Path(app.set_vgm_path.get()).resolve(), bundled_vgm.resolve())
                    self.assertEqual(Path(app.set_usm_path.get()).resolve(), bundled_usm.resolve())

                    # 2. Explicit custom override IS saved
                    app.set_vgm_path.set(str(custom_vgm))
                    KyoukaAssetExplorerApp._save_settings_from_tab(app)
                    loaded = RuntimeSettings.load(path=config_file)
                    self.assertEqual(loaded.vgmstream_path, str(custom_vgm))
                    self.assertEqual(loaded.usmtoolkit_path, "")

                    # 3. Clearing the custom override back to blank reverts config to ""
                    app.set_vgm_path.set("")
                    KyoukaAssetExplorerApp._save_settings_from_tab(app)
                    loaded = RuntimeSettings.load(path=config_file)
                    self.assertEqual(loaded.vgmstream_path, "")
                    self.assertEqual(Path(app.set_vgm_path.get()).resolve(), bundled_vgm.resolve())
            finally:
                root.destroy()

    def test_settings_explicit_tooltips_cover_every_control_and_survive_renames(self) -> None:
        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable in this environment: {exc}")

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bundled_vgm = tmp / "vgmstream-cli.exe"
            bundled_usm = tmp / "UsmToolkit.exe"
            bundled_vgm.write_bytes(b"exe")
            bundled_usm.write_bytes(b"exe")
            try:
                app = object.__new__(KyoukaAssetExplorerApp)
                app.root = root
                app.settings = RuntimeSettings(output_dir=str(tmp))
                app._explicit_widget_tooltips = {}
                app._settings_tab_widgets = []
                app.notebook = ttk.Notebook(root)
                with (
                    patch("src.config.Config.vgmstream_path", bundled_vgm),
                    patch("src.config.Config.usmtoolkit_path", bundled_usm),
                    patch("src.config.shutil.which", return_value=None),
                ):
                    KyoukaAssetExplorerApp._build_tab_settings(app)
                KyoukaAssetExplorerApp._install_control_tooltips(app, app.notebook)

                self.assertGreaterEqual(len(app._settings_tab_widgets), 28)
                for control in (app.set_mode_combo, app.btn_reset_settings):
                    self.assertTrue(app._tooltip_widget_text(control).startswith("⚠️"))
                self.assertFalse(app._tooltip_widget_text(app.btn_browse_output_dir).startswith("⚠"))
                for widget in app._settings_tab_widgets:
                    self.assertIn(widget, app._explicit_widget_tooltips)
                    tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, widget)
                    self.assertTrue(tip.strip())
                    self.assertNotIn("Enter or choose a value", tip)
                    self.assertTrue(getattr(widget, "_kyouka_tooltip_attached", False))

                # Left labels remain strictly "Audio Codec:" / "Video Codec:", tool names live in tooltips
                self.assertEqual(app.audio_codec_label.cget("text"), "Audio Codec:")
                self.assertEqual(app.video_codec_label.cget("text"), "Video Codec:")
                audio_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, app.audio_codec_label)
                video_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, app.video_codec_label)
                self.assertIn("vgmstream-cli", audio_tip)
                self.assertIn("UsmToolkit", video_tip)
                self.assertIn("vgmstream\\test.exe", video_tip)

                # Visible Master DB UI hides "Robo Ninon"
                combo_values = tuple(app.master_db_source_combo.cget("values"))
                self.assertEqual(
                    combo_values,
                    ("Official Direct CDN (0003.cdb)", "Third-Party Mirror", "Custom URL"),
                )
                self.assertNotIn("Robo Ninon", " ".join(combo_values))
                db_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, app.master_db_source_combo)
                self.assertNotIn("Robo Ninon", db_tip)
                self.assertIn("Third-Party Mirror", db_tip)
            finally:
                root.destroy()

    def test_header_video_codec_badge_warns_when_vgmstream_test_exe_missing(self) -> None:
        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable in this environment: {exc}")

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            usm_dir = tmp / "usmtoolkit"
            vgm_dir = usm_dir / "vgmstream"
            vgm_dir.mkdir(parents=True)
            usm_exe = usm_dir / "UsmToolkit.exe"
            vgm_cli = vgm_dir / "vgmstream-cli.exe"
            usm_exe.write_bytes(b"usm")
            vgm_cli.write_bytes(b"vgm")

            try:
                app = object.__new__(KyoukaAssetExplorerApp)
                app.root = root
                app.badge_unity = tk.Label(root)
                app.badge_vgm = tk.Label(root)
                app.badge_usm = tk.Label(root)

                # 1. Missing UsmToolkit -> Not Found
                app.settings = RuntimeSettings(output_dir=str(tmp))
                with (
                    patch("src.config.Config.vgmstream_path", tmp / "missing_vgm"),
                    patch("src.config.Config.usmtoolkit_path", tmp / "missing_usm"),
                    patch("src.config.shutil.which", return_value=None),
                ):
                    KyoukaAssetExplorerApp._refresh_tool_badges(app)
                    self.assertEqual(app.badge_usm.cget("text"), "Video codec: Not Found")
                    self.assertIn("not found", KyoukaAssetExplorerApp._video_codec_badge_tooltip(app).casefold())

                # 2. UsmToolkit + vgmstream-cli present WITHOUT vgmstream/test.exe -> warning, not green OK
                app.settings = RuntimeSettings(
                    output_dir=str(tmp),
                    vgmstream_path=str(vgm_cli),
                    usmtoolkit_path=str(usm_exe),
                )
                KyoukaAssetExplorerApp._refresh_tool_badges(app)
                self.assertEqual(app.badge_vgm.cget("text"), "Audio codec: OK")
                self.assertEqual(
                    app.badge_usm.cget("text"),
                    "Video codec: Missing vgmstream\\test.exe",
                )
                self.assertNotEqual(app.badge_usm.cget("text"), "Video codec: OK")
                self.assertEqual(app.badge_usm.cget("fg"), COLORS["warn"])
                tip = KyoukaAssetExplorerApp._video_codec_badge_tooltip(app)
                self.assertIn("vgmstream\\test.exe", tip)
                self.assertIn("vgmstream-cli.exe", tip)
                self.assertFalse((vgm_dir / "test.exe").exists())

                # 3. Once user creates vgmstream/test.exe -> green Video codec: OK
                (vgm_dir / "test.exe").write_bytes(b"vgm")
                KyoukaAssetExplorerApp._refresh_tool_badges(app)
                self.assertEqual(app.badge_usm.cget("text"), "Video codec: OK")
                self.assertEqual(app.badge_usm.cget("fg"), COLORS["success"])

                # 4. Badge tooltips describe file presence only, and badge colors meet WCAG AA (>= 4.5:1)
                audio_tip = KyoukaAssetExplorerApp._audio_codec_badge_tooltip(app)
                video_tip = KyoukaAssetExplorerApp._video_codec_badge_tooltip(app)
                self.assertIn("file presence check only", audio_tip.casefold())
                self.assertIn("file presence check only", video_tip.casefold())

                def _rel_lum(hex_color: str) -> float:
                    vals = [int(hex_color.lstrip("#")[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
                    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals]
                    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

                def _contrast(fg: str, bg: str) -> float:
                    l1, l2 = _rel_lum(fg), _rel_lum(bg)
                    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)

                self.assertGreaterEqual(_contrast(str(app.badge_usm.cget("fg")), str(app.badge_usm.cget("bg"))), 4.5)
                self.assertGreaterEqual(_contrast(COLORS["warn"], "#F7ECD3"), 4.5)
                self.assertGreaterEqual(_contrast(COLORS["success"], "#E3F2E9"), 4.5)

                app.master_db_status_var = FakeValue("")
                app.master_db_info_label = tk.Label(root)
                KyoukaAssetExplorerApp._set_master_db_status(app, "Checking...", "checking")
                self.assertGreaterEqual(
                    _contrast(str(app.master_db_info_label.cget("fg")), str(app.master_db_info_label.cget("bg"))),
                    4.5,
                )
            finally:
                root.destroy()

    def test_orphaned_roboninon_mirror_tooltip_and_helper_removed(self) -> None:
        self.assertFalse(hasattr(KyoukaAssetExplorerApp, "_open_roboninon_site"))
        app = object.__new__(KyoukaAssetExplorerApp)
        app._explicit_widget_tooltips = {}

        class TooltipWidget:
            master = None

            def __init__(self, text: str) -> None:
                self.text = text

            def cget(self, option: str) -> str:
                return self.text if option == "text" else ""

            def winfo_class(self) -> str:
                return "Label"

        for label in ("Third-Party Mirror Site ↗", "Robo Ninon Site ↗"):
            with self.subTest(label=label):
                tooltip = KyoukaAssetExplorerApp._tooltip_widget_text(app, TooltipWidget(label))
                self.assertNotIn("Third-Party Mirror Site", tooltip)
                self.assertNotIn("Robo Ninon Site", tooltip)

    def test_visible_ui_hides_robo_ninon_while_preserving_internal_key(self) -> None:
        self.assertEqual(
            MASTER_DB_PROVIDER_LABELS,
            (
                ("Official Direct CDN (0003.cdb)", "official_cdb"),
                ("Third-Party Mirror", MASTER_DB_SOURCE_ROBO_NINON),
                ("Custom URL", "custom"),
            ),
        )
        short, detail = KyoukaAssetExplorerApp._format_master_db_badge_status(
            MASTER_DB_SOURCE_ROBO_NINON, {}
        )
        self.assertEqual(short, "OK (Third-Party Mirror)")
        self.assertNotIn("Robo Ninon", short)
        self.assertNotIn("Robo Ninon", detail)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            legacy_db = root / "master.db"
            legacy_db.write_bytes(b"sqlite")
            app = object.__new__(KyoukaAssetExplorerApp)
            app.settings = RuntimeSettings(master_db_source=MASTER_DB_SOURCE_ROBO_NINON)
            app.master_db_status_var = FakeValue("")
            app.master_db_info_label = Mock()
            app._set_metadata_availability = Mock()
            fake_updater = Mock()
            fake_updater.get_local_metadata.return_value = {
                "source": "Robo Ninon",
                "source_url": "https://roboninon.win/db/download",
                "version": "10071800",
            }
            with (
                patch("src.gui.MASTER_DB_PATH", legacy_db),
                patch("src.gui.DatabaseUpdater", return_value=fake_updater),
            ):
                KyoukaAssetExplorerApp._refresh_master_db_status(app)
            self.assertNotIn("Robo Ninon", app.master_db_status_var.get())
            self.assertIn("Third-Party Mirror", app.master_db_status_var.get())

    def test_stage2_pruned_builtin_presets_contract(self) -> None:
        from src.asset_bundle import AssetBundle
        from src.preset_resolver import resolve_preset_targets

        expected_asset_presets = {
            "Story Dialogue Scripts (storydata -> .json)": (
                "storydata2_assetmanifest",
                "storydata_1036001.unity3d",
                "storydata_still_103600701.unity3d",
            ),
            "Movie Subtitles (storydata_movie_)": (
                "storydata2_assetmanifest",
                "storydata_movie_210800901.unity3d",
                "storydata_1036001.unity3d",
            ),
            "UI & System Text (consttext)": (
                "consttext2_assetmanifest",
                "consttext_consttext.unity3d",
                "consttext_other.unity3d",
            ),
            "NGUI UI Texture Atlases (atlasngui)": (
                "atlasngui2_assetmanifest",
                "atlasngui_ui.unity3d",
                "other_atlasngui.unity3d",
            ),
            "Story & Bond CG Illustrations (storydata_still_*)": (
                "storydata2_assetmanifest",
                "storydata_still_103600701.unity3d",
                "storydata_spine_still_103600701.unity3d",
            ),
            "Visual Novel Backgrounds (bg_bg_*)": (
                "bg2_assetmanifest",
                "bg_bg_500001.unity3d",
                "bg_still_unit_103631.unity3d",
            ),
            "Spine2D Chibi Rigs (spine)": (
                "spine2_assetmanifest",
                "spine_sdnormal_103631.unity3d",
                "other_spine_103631.unity3d",
            ),
        }
        expected_media_presets = {
            "Character Voice Audio (v/ - vo_*)": (
                "SoundManifest",
                "soundmanifest",
                "v/",
                PresetCapabilityKind.SOUND,
                "vo_cmn_103601.awb",
                "bgm_0001.awb",
            ),
            "Background Music / BGM (b/ - bgm_*)": (
                "SoundManifest",
                "soundmanifest",
                "b/",
                PresetCapabilityKind.SOUND,
                "bgm_0001.awb",
                "se_btl_001.acb",
            ),
            "Sound Effects / SE (s/ - se_*)": (
                "SoundManifest",
                "soundmanifest",
                "s/",
                PresetCapabilityKind.SOUND,
                "se_btl_001.acb",
                "amb_adv_bugs_noise_01.acb",
            ),
            "Union Burst Cut-Ins (m/ - cutin_*)": (
                "MovieManifest",
                "movie2manifest",
                "m/",
                PresetCapabilityKind.MOVIE,
                "cutin_103601.usm",
                "story_000044201.usm",
            ),
            "Story Cutscene Videos (m/ - story_*)": (
                "MovieManifest",
                "movie2manifest",
                "m/",
                PresetCapabilityKind.MOVIE,
                "story_000044201.usm",
                "cutin_103601.usm",
            ),
        }

        by_label = {preset["label"]: preset for preset in PRESETS}
        self.assertEqual(len(PRESETS), 15)
        self.assertEqual(PRESETS[0].get("target_family"), "cdb")
        self.assertEqual(PRESETS[-1].get("manifest_filter"), "__CUSTOM__")
        for removed in ("card2_assetmanifest", "hatsune", "shiori", "mypage", "icon2_assetmanifest", "unit2_assetmanifest"):
            self.assertFalse(any(removed in str(p) for p in PRESETS), f"Unexpected legacy token {removed!r}")

        for label, (manifest_name, good_name, bad_name) in expected_asset_presets.items():
            with self.subTest(label=label):
                self.assertIn(label, by_label)
                preset = by_label[label]
                self.assertEqual(preset["cdn"], "a/")
                self.assertEqual(preset["file_filter"], "")
                self.assertTrue(preset["assetbundle_filter"])
                self.assertEqual(
                    resolve_preset_capability(preset).kind,
                    PresetCapabilityKind.ASSET_BUNDLE,
                )
                re.compile(preset["manifest_filter"])
                re.compile(preset["assetbundle_filter"])

                class FakeManifest:
                    def __init__(self, m_name: str, names: tuple[str, ...]) -> None:
                        self.name = m_name
                        self._bundles = [
                            AssetBundle(f"a/{n}", "hash", 123, manifest_name=m_name)
                            for n in names
                        ]

                    def get_files(self, pattern: str = "") -> list[AssetBundle]:
                        return [
                            b for b in self._bundles
                            if not pattern or re.search(pattern, b.name)
                        ]

                FakeManifest.__name__ = "Manifest"
                resolution = resolve_preset_targets(
                    preset,
                    [FakeManifest(manifest_name, (good_name, bad_name))],
                )
                self.assertEqual(resolution.total_targets, 1)
                self.assertEqual(resolution.manifest_names, (manifest_name,))

        for label, (m_kind, manifest_name, cdn, cap_kind, good_name, bad_name) in expected_media_presets.items():
            with self.subTest(label=label):
                self.assertIn(label, by_label)
                preset = by_label[label]
                self.assertEqual(preset["cdn"], cdn)
                self.assertEqual(preset["assetbundle_filter"], "")
                self.assertTrue(preset["file_filter"])
                self.assertEqual(resolve_preset_capability(preset).kind, cap_kind)
                re.compile(preset["manifest_filter"])
                re.compile(preset["file_filter"])

                class FakeMediaManifest:
                    def __init__(self, m_name: str, root: str, names: tuple[str, ...]) -> None:
                        self.name = m_name
                        self._items = [
                            SimpleNamespace(name=n, raw_path=f"{root}{n}") for n in names
                        ]

                    def get_files(self, pattern: str = "") -> list[object]:
                        return [
                            item for item in self._items
                            if not pattern or re.search(pattern, item.name)
                        ]

                FakeMediaManifest.__name__ = m_kind
                resolution = resolve_preset_targets(
                    preset,
                    [FakeMediaManifest(manifest_name, cdn, (good_name, bad_name))],
                )
                self.assertEqual(resolution.total_targets, 1)
                self.assertEqual(resolution.manifest_names, (manifest_name,))

    def test_real_tk_cdb_panel_renders_12_categories_toggles_and_legacy_apply(self) -> None:
        import tkinter as tk
        from tkinter import ttk
        from src.cdb_anchor_map import EXPORT_CATEGORIES
        from src.ui.download_right_panel import (
            CDB_EXPORT_CATEGORY_LABELS,
            build_download_right_panel,
        )

        self.assertEqual(
            tuple(key for key, _lbl in CDB_EXPORT_CATEGORY_LABELS),
            EXPORT_CATEGORIES,
        )

        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")

        try:
            container = ttk.Frame(root)
            container.pack(fill="both", expand=True)
            tooltip_callbacks = {}
            panel = build_download_right_panel(
                container,
                colors={
                    "surface": "#FFFFFF",
                    "surface_alt": "#F5F2FB",
                    "text": "#221E33",
                    "muted": "#6F6782",
                    "accent": "#9474C8",
                    "success": "#438866",
                    "gold": "#9A6700",
                },
                cdn_path_choices=[("a/ — Unity AssetBundles", "a/")],
                bundle_content_options={"All supported": "all"},
                initial_filter_scope="Manifest + Bundle",
                initial_mode="skip",
                on_manual_filter_edit=lambda: None,
                on_validate_filters=lambda: None,
                on_content_profile_changed=lambda: None,
                on_quick_mode_changed=lambda: None,
                on_quick_conv_toggled=lambda: None,
                on_push_quick_settings=lambda: None,
                on_run_delta=lambda: None,
                on_run_cdb_local=lambda: None,
                bind_tooltip=lambda widget, callback: tooltip_callbacks.__setitem__(widget, callback),
            )
            panel.apply_capability(resolve_preset_capability(PRESETS[0]))
            root.update_idletasks()

            self.assertEqual(tuple(panel.cdb_category_checks.keys()), EXPORT_CATEGORIES)
            self.assertEqual(len(panel.cdb_category_checks), 12)
            self.assertIn("12 CDB Categories", str(panel.cdb_export_nonstory_check.cget("text")))
            export_tip = tooltip_callbacks[panel.cdb_export_nonstory_check](None)
            self.assertIn("Talent / Knight", export_tip)
            self.assertIn("Abyss / Deep", export_tip)
            self.assertNotIn("[optional]", export_tip)
            local_run_tip = tooltip_callbacks[panel.btn_cdb_local_run](None)
            self.assertIn("C1/C2/C3/M-04A", local_run_tip)
            self.assertIn("all 12 categories", local_run_tip)
            self.assertNotIn("Phase C2 non-Story export", local_run_tip)
            # Verify 4x3 grid coordinates (rows 1..3, cols 0..3)
            coords = [
                (
                    int(panel.cdb_category_checks[cat].grid_info()["row"]),
                    int(panel.cdb_category_checks[cat].grid_info()["column"]),
                )
                for cat in EXPORT_CATEGORIES
            ]
            self.assertEqual(
                coords,
                [(1 + idx // 4, idx % 4) for idx in range(12)],
            )
            self.assertEqual(len(panel.cdb_category_toggle_buttons), 2)
            self.assertEqual(
                [str(btn.cget("text")) for btn in panel.cdb_category_toggle_buttons],
                ["Select All", "None"],
            )

            # Toggle buttons disabled until export_nonstory is enabled
            for btn in panel.cdb_category_toggle_buttons:
                self.assertEqual(str(btn.cget("state")), "disabled")

            panel.cdb_export_nonstory_check.invoke()
            root.update_idletasks()
            for btn in panel.cdb_category_toggle_buttons:
                self.assertEqual(str(btn.cget("state")), "normal")

            btn_all, btn_none = panel.cdb_category_toggle_buttons
            btn_none.invoke()
            self.assertEqual([k for k, v in panel.cdb_category_vars.items() if v.get()], [])

            btn_all.invoke()
            self.assertEqual(
                [k for k, v in panel.cdb_category_vars.items() if v.get()],
                list(EXPORT_CATEGORIES),
            )

            # _collect_cdb_panel_options forwards selected C3 categories
            btn_none.invoke()
            panel.cdb_category_vars["item"].set(True)
            panel.cdb_category_vars["furniture"].set(True)
            panel.cdb_skip_signature_var.set(True)

            app = object.__new__(KyoukaAssetExplorerApp)
            app.root = root
            app._download_right_panel = panel
            opts = KyoukaAssetExplorerApp._collect_cdb_panel_options(app)
            self.assertEqual(opts["categories"], ["item", "furniture"])

            # Applying legacy 4-category recipe selects only those 4 categories
            KyoukaAssetExplorerApp._apply_cdb_panel_fields(
                app,
                {
                    "cdb_decode_sqlite": True,
                    "cdb_export_nonstory": True,
                    "cdb_export_categories": ["homescreen", "guildhouse", "skill", "monster"],
                    "cdb_export_format": "csv",
                    "cdb_skip_signature": True,
                },
            )
            self.assertEqual(
                [k for k, v in panel.cdb_category_vars.items() if v.get()],
                ["homescreen", "guildhouse", "skill", "monster"],
            )

            # Applying legacy 10-category recipe selects only those 10 categories (leaving Option A cats unchecked)
            legacy_10_cats = [
                "homescreen",
                "guildhouse",
                "skill",
                "monster",
                "item",
                "equipment",
                "ex_equipment",
                "furniture",
                "caravan",
                "profile_ui",
            ]
            KyoukaAssetExplorerApp._apply_cdb_panel_fields(
                app,
                {
                    "cdb_decode_sqlite": True,
                    "cdb_export_nonstory": True,
                    "cdb_export_categories": legacy_10_cats,
                    "cdb_export_format": "csv",
                    "cdb_skip_signature": True,
                },
            )
            self.assertEqual(
                [k for k, v in panel.cdb_category_vars.items() if v.get()],
                legacy_10_cats,
            )
        finally:
            root.destroy()

    def test_completion_dialog_formats_optional_missing_category_status(self) -> None:
        from src.gui import KyoukaAssetExplorerApp
        from src.ui.completion_dialog import DownloadCompleteDialog

        cdb_info = {
            "outcome": "complete",
            "export_nonstory": True,
            "export_dir": "out/cdb",
            "by_category": {
                "item": {"status": "resolved", "table_rows": 10, "exported_entries": 20},
                "ex_equipment": {"status": "partial", "table_rows": 3, "exported_entries": 6},
                "caravan": {"status": "optional_missing", "table_rows": 0, "exported_entries": 0},
            },
            "category_statuses": {
                "item": "resolved",
                "ex_equipment": "partial",
                "caravan": "optional_missing",
            },
            "total_exported_entries": 26,
            "warnings": [
                "Optional table caravan_dish (caravan) is absent or empty; skipped.",
                "Warning 2",
                "Warning 3",
                "Warning 4",
                "Warning 5",
            ],
        }
        lines = DownloadCompleteDialog._format_cdb_lines(cdb_info)
        joined = "\n".join(lines)
        self.assertIn("item=20", joined)
        self.assertIn("ex_equipment=6 (partial)", joined)
        self.assertIn("caravan=0 (optional_missing)", joined)
        self.assertIn("Warnings:", joined)
        self.assertIn("(+2 more)", joined)

        gui_detail = KyoukaAssetExplorerApp._format_cdb_completion_detail(None, cdb_info)
        self.assertIn("ex_equipment=6 (partial)", gui_detail)
        self.assertIn("caravan=0 (optional_missing)", gui_detail)
        self.assertIn("(+2 more)", gui_detail)

    def test_story_capability_survives_movie_highlight_and_failed_verification(self):
        app, panel = self._make_capability_app()
        app.version_var = FakeValue("10071800")
        app.notebook = Mock()
        app.preview_tab = object()
        app.preview_tree = Mock()
        app.preview_tree.get_children.return_value = ()
        app.preview_summary_var = FakeValue("")
        app._run_in_background = Mock()
        app._get_dataminer = Mock()
        story = next(i for i, p in enumerate(app._preset_entries)
                     if p["label"].startswith("Story Dialogue"))
        movie = next(i for i, p in enumerate(app._preset_entries)
                     if p["label"].startswith("Union Burst"))
        entry = app._preset_entries[story]
        app.preset_tree.selection_set(str(story))
        app._on_preset_selected()
        app._apply_selected_quick_preset()
        app._run_in_background.call_args.kwargs["on_done"](("resolved", SimpleNamespace(
            manifest_filter=entry["manifest_filter"], manifest_names=["storydata2_assetmanifest"],
            total_targets=4,
        )))
        app.preset_tree.selection_set(str(movie))
        app._on_preset_selected()
        self.assertTrue(panel.selected_preset_notice_frame.mapped)
        self.assertEqual(app._active_capability_profile().kind, PresetCapabilityKind.ASSET_BUNDLE)
        self.assertEqual(app._effective_filters()[1], entry["assetbundle_filter"])
        self.assertEqual(app._download_state.applied_label, entry["label"])
        for start, method in ((app._start_preview, "preview_targets"), (app._start_download, "datamine")):
            start()
            task = app._run_in_background.call_args.args[0]
            task(Mock(), threading.Event())
            call = getattr(app._get_dataminer.return_value, method).call_args
            self.assertEqual(call.kwargs["assetbundle_filter"], entry["assetbundle_filter"])
            self.assertEqual(call.kwargs["cdn_path_filter"], "a/")
        app._apply_selected_quick_preset()
        with patch("src.gui.messagebox.showerror"):
            app._run_in_background.call_args.kwargs["on_error"](RuntimeError("cancelled"))
        self.assertEqual(app._effective_filters()[1], entry["assetbundle_filter"])
        self.assertFalse(panel.selected_preset_notice_frame.mapped)
        app.preset_tree.selection_set(str(movie))
        app._on_preset_selected()
        app._apply_selected_quick_preset()
        app._run_in_background.call_args.kwargs["on_done"](("resolved", SimpleNamespace(
            manifest_filter="movie2manifest", manifest_names=["movie2manifest"], total_targets=1,
        )))
        self.assertEqual(app._active_capability_profile().kind, PresetCapabilityKind.MOVIE)
        self.assertEqual(app._effective_filters()[1], "")

    def test_empty_selection_restores_applied_filters_and_preserves_parked_queue(self):
        app, panel = self._make_capability_app()
        match = MetadataAssetMatch("manifest", "example", "asset_bundle", 10, "a/example")
        app._queue_metadata_targets([match], origin="explorer", source_truth_version=100)
        app._preset_entries.append(dict(preset_type="custom", name="Saved", label="Saved"))
        app.manifest_filter_var.set("storydata")
        app._on_manual_filter_edit()
        applied = app._download_state
        filters = app._effective_filters()
        for index in (len(app._preset_entries) - 1, 0, 1):
            with self.subTest(index=index):
                app.preset_tree.selection_set(str(index))
                app._on_preset_selected()
                if index == 0:
                    self.assertTrue(panel.delta_panel.mapped)
                    self.assertEqual(app.delta_include_media_check.state, "normal")
                elif index == 1:
                    self.assertTrue(panel.cdb_panel.mapped)
                else:
                    self.assertTrue(panel.selected_preset_notice_frame.mapped)
                    self.assertEqual(app.btn_delete_preset.state, "normal")
                app.preset_tree.selection_remove(str(index))
                app._on_preset_selected(object())
                self.assertEqual(app._download_state, applied)
                self.assertEqual(app._effective_filters(), filters)
                self.assertTrue(panel.standard_panel.mapped)
                self.assertFalse(panel.selected_preset_notice_frame.mapped)
                self.assertFalse(panel.delta_panel.mapped or panel.cdb_panel.mapped)
                self.assertFalse(app._queue_active())
                self.assertEqual([item.match for item in app._queued_download_items], [match])
                for widget in (app.btn_delete_preset, app.btn_run_delta, app.delta_include_media_check):
                    self.assertEqual(widget.state, "disabled")

    def test_busy_version_event_preserves_cdb_lock_and_rejects_deselection(self):
        app, panel = self._make_capability_app()
        app.version_var = FakeValue("100")
        match = MetadataAssetMatch("manifest", "example", "asset_bundle", 10, "a/example")
        app._queue_metadata_targets([match], source_truth_version=100)
        panel.cdb_decode_sqlite_var.set(True)
        panel.cdb_export_nonstory_var.set(True)
        panel.cdb_category_toggle_buttons = (FakeGridWidget("toggle"),)
        app.preset_tree.selection_set("1")
        app._on_preset_selected()
        controls = [
            panel.cdb_output_sqlite_entry, panel.cdb_output_sqlite_browse_btn,
            *panel.cdb_category_checks.values(), *panel.cdb_category_toggle_buttons,
            panel.cdb_export_format_combo, panel.cdb_export_dir_entry, panel.cdb_export_dir_browse_btn,
            panel.cdb_cert_entry, panel.cdb_cert_browse_btn, panel.cdb_tally_entry, panel.cdb_tally_browse_btn,
        ]
        unlocked = [control.state for control in controls]
        self.assertEqual(set(unlocked), {"normal", "readonly"})
        app._busy = True
        for control in controls:
            control.configure(state="disabled")
        app.preset_tree.selection_remove("1")
        app._on_preset_selected(object())
        self.assertEqual(app.preset_tree.selection(), ("1",))
        app._set_detected_truth_version(101)
        self.assertTrue(app._queue_summary().truth_version_mismatch)
        self.assertEqual([control.state for control in controls], ["disabled"] * len(controls))
        app.btn_cancel = FakeGridWidget("cancel")
        app._set_busy(False)
        self.assertEqual([control.state for control in controls], unlocked)

    def test_stage3_focus_rescue_checks_unmapped_ancestor(self):
        app, panel = self._make_capability_app()
        app.root = Mock()
        child = app.root.focus_get.return_value
        child.master.winfo_manager.return_value = ""
        panel.btn_apply_selected_preset = Mock()
        panel.btn_apply_selected_preset.winfo_ismapped.return_value = False
        panel.btn_advanced_toggle = Mock(master=app.root)
        panel.manifest_filter_entry = Mock()
        panel.cdn_path_combo = Mock()
        app.btn_browse_explorer = Mock()
        app._move_focus_from_unmapped_widget(resolve_preset_capability({"cdn": "a/"}))
        panel.btn_advanced_toggle.focus_set.assert_called_once()

    def test_stage3_tk_inner_viewport_and_busy_transitions(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable: {exc}")
        self.addCleanup(root.destroy)
        root.geometry("980x680")
        root.tk.call("tk", "scaling", 2.0)
        errors = []
        root.report_callback_exception = lambda *error: errors.append(error)
        app = object.__new__(KyoukaAssetExplorerApp)
        app.root = root
        app._setup_style()
        app.settings = RuntimeSettings()
        app._preset_entries = [dict(DELTA_PRESET), *[dict(p) for p in PRESETS]]
        app._preset_status_by_index = {}
        app._busy = app._exact_target_requires_all_content = False
        app._queued_download_items = []
        app._append_log = Mock()
        app.version_var = tk.StringVar(value="10071800")
        app._startup_truth_version = 10071800
        app.stage_var = tk.StringVar()
        app.notebook = ttk.Notebook(root)
        app.notebook.pack(fill="both", expand=True)
        app.btn_cancel = ttk.Button(root)
        app._build_tab_download()
        root.update()
        panel = app._download_right_panel
        canvas = app.download_filter_canvas

        def fits(viewport, *buttons):
            root.update()
            self.assertFalse(errors)
            for button in buttons:
                with self.subTest(button=button.cget("text"), width=viewport.winfo_width()):
                    self.assertTrue(button.winfo_ismapped())
                    self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
                    left = button.winfo_rootx() - viewport.winfo_rootx()
                    self.assertGreaterEqual(left, 0)
                    self.assertLessEqual(left + button.winfo_width(), viewport.winfo_width())

        def footer():
            fits(app.download_tab, app.btn_preview, app.btn_download)
            self.assertLessEqual(app.btn_download.master.master.winfo_reqwidth(), 980)

        self.assertIn("Skip Any still verifies size and MD5", app._tooltip_widget_text(panel.cdb_mode_combo))
        for control in (panel.cdb_mode_combo, panel.cdb_skip_signature_check, panel.cdb_overwrite_check,
                        panel.quick_mode_combo, panel.quick_delete_raw_check, app.btn_delete_preset,
                        panel.btn_queue_clear, panel.btn_queue_parked_clear):
            self.assertTrue(app._tooltip_widget_text(control).startswith("⚠️"), control)
        fits(canvas, panel.btn_run_delta)
        self.assertFalse(panel.quick_delete_raw_check.winfo_ismapped())
        app.preset_tree.selection_set("1")
        root.update()
        fits(canvas, panel.btn_cdb_local_run)
        self.assertFalse(panel.quick_delete_raw_check.winfo_ismapped())
        footer()
        match = MetadataAssetMatch("manifest", "example", "asset_bundle", 10, "a/example")
        app._queue_metadata_targets([match], origin="explorer", source_truth_version=10071700)
        fits(canvas, panel.btn_queue_return, panel.btn_queue_clear)
        footer()
        self.assertTrue(panel.queue_version_warn_label.winfo_ismapped())
        self.assertFalse(panel.advanced_toggle_bar.winfo_ismapped())
        app._set_busy(True)
        self.assertTrue(panel.btn_queue_clear.instate(["disabled"]))
        self.assertTrue(app.btn_browse_explorer.instate(["disabled"]))
        app._set_busy(False)
        self.assertTrue(app._queue_active())
        self.assertFalse(panel.btn_queue_clear.instate(["disabled"]))
        app.preset_tree.selection_set("1")
        root.update()
        panel.cdb_decode_sqlite_var.set(True)
        panel.cdb_export_nonstory_var.set(True)
        panel.sync_cdb_option_states()
        app._set_busy(True)
        app._set_detected_truth_version(10071801)
        root.update()
        for control in (panel.cdb_output_sqlite_entry, panel.cdb_export_format_combo,
                        panel.cdb_export_dir_browse_btn, panel.btn_cdb_local_run):
            self.assertTrue(control.instate(["disabled"]))
        app._set_busy(False)
        root.update()
        self.assertTrue(panel.cdb_export_format_combo.instate(["readonly", "!disabled"]))
        self.assertTrue(panel.cdb_export_scope_combo.instate(["readonly", "!disabled"]))
        for combo in (panel.cdb_export_scope_combo, panel.cdb_export_format_combo):
            self.assertTrue(combo.winfo_ismapped())
            left = combo.winfo_rootx() - canvas.winfo_rootx()
            self.assertGreaterEqual(left, 0)
            self.assertLessEqual(left + combo.winfo_width(), canvas.winfo_width())
        sx1, sy1 = panel.cdb_export_scope_combo.winfo_rootx(), panel.cdb_export_scope_combo.winfo_rooty()
        sx2, sy2 = sx1 + panel.cdb_export_scope_combo.winfo_width(), sy1 + panel.cdb_export_scope_combo.winfo_height()
        fx1, fy1 = panel.cdb_export_format_combo.winfo_rootx(), panel.cdb_export_format_combo.winfo_rooty()
        fx2, fy2 = fx1 + panel.cdb_export_format_combo.winfo_width(), fy1 + panel.cdb_export_format_combo.winfo_height()
        self.assertTrue(sx2 <= fx1 or fx2 <= sx1 or sy2 <= fy1 or fy2 <= sy1)
        app._resume_queue()
        root.update()
        movie = next(i for i, p in enumerate(app._preset_entries) if p.get("cdn") == "m/")
        app.preset_tree.selection_set(str(movie))
        root.update()
        self.assertTrue(app._queue_active())
        app._apply_all_target_fallback()
        app._preset_entries[movie]["label"] += " long preset name" * 8
        app.preset_tree.selection_set(str(movie))
        root.update()
        for expanded in (True, False):
            self.assertEqual(app._download_state.advanced_expanded, expanded)
            fits(canvas, panel.btn_queue_resume, panel.btn_queue_parked_clear,
                 panel.btn_apply_selected_preset, panel.btn_advanced_toggle)
            footer()
            panel.btn_advanced_toggle.invoke()
            root.update()
        panel.btn_queue_resume.configure(text="Use Queue (1,234,567)")
        panel.update_wraplengths(canvas.winfo_width())
        fits(canvas, panel.btn_queue_resume, panel.btn_queue_parked_clear)
        panel.manifest_filter_entry.focus_force()
        root.update()
        panel.btn_advanced_toggle.invoke()
        root.update()
        self.assertFalse(panel.advanced_drawer_frame.winfo_ismapped())
        self.assertIsNot(root.focus_get(), panel.manifest_filter_entry)
        app.settings.enable_convert = True
        app.settings.convert_images = True
        app.quick_enable_conv_var.set(True)
        app._update_quick_conv_state()
        fits(canvas, panel.quick_delete_raw_check)
        panel.quick_delete_raw_check.invoke()
        self.assertTrue(app.quick_delete_raw_var.get())
        app._set_busy(True)
        self.assertTrue(panel.quick_delete_raw_check.instate(["disabled"]))
        app._set_busy(False)
        app._resume_queue()
        root.update()
        self.assertFalse(app.quick_delete_raw_var.get())
        self.assertFalse(panel.quick_delete_raw_check.winfo_ismapped())
        self.assertFalse(panel.advanced_toggle_bar.winfo_ismapped())
        app._clear_metadata_queue()
        fits(canvas, panel.btn_advanced_toggle)
        footer()
        self.assertFalse(errors)

    def test_wave5a_cdb_panel_simplification_tooltips_and_neutral_browse_fallback(self) -> None:
        from src.ui.download_right_panel import CDB_EXPORT_CATEGORY_LABELS

        # 5A.2: (opt) removed from UI labels while backend optional_missing remains intact
        labels_by_key = dict(CDB_EXPORT_CATEGORY_LABELS)
        self.assertEqual(labels_by_key["ex_equipment"], "EX Equip")
        self.assertEqual(labels_by_key["caravan"], "Caravan")

        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable in this environment: {exc}")

        try:
            app = object.__new__(KyoukaAssetExplorerApp)
            app.root = root
            app.settings = RuntimeSettings()
            app._user_presets = []
            app._preset_entries = [dict(DELTA_PRESET), *[{**p, "preset_type": "builtin"} for p in PRESETS]]
            app._preset_status_by_index = {}
            app._busy = False
            app._last_preview = None
            app._last_preview_key = None
            app._exact_target_requires_all_content = False
            app._metadata_download_queue = []
            app._explicit_widget_tooltips = {}
            app.version_var = tk.StringVar(value="10071800")
            app.stage_var = tk.StringVar(value="Ready.")
            app.notebook = ttk.Notebook(root)
            app.notebook.pack(fill="both", expand=True)

            KyoukaAssetExplorerApp._build_tab_download(app)
            app.preset_tree.selection_set("1")  # CDB
            KyoukaAssetExplorerApp._on_preset_selected(app)
            root.update_idletasks()

            panel = app._download_right_panel
            # 5A.3: Locked Stage A Targets LabelFrame & readonly regex Entry widgets removed
            descendants: list[tk.Misc] = []
            stack = [panel.cdb_panel]
            while stack:
                w = stack.pop()
                descendants.append(w)
                try:
                    stack.extend(w.winfo_children())
                except tk.TclError:
                    pass

            labelframes = [w for w in descendants if isinstance(w, ttk.LabelFrame)]
            self.assertFalse(any("Locked Stage A Targets" in str(lf.cget("text")) for lf in labelframes))
            readonly_entries = [
                w for w in descendants
                if isinstance(w, ttk.Entry)
                and not isinstance(w, ttk.Combobox)
                and str(w.cget("state")) == "readonly"
            ]
            self.assertEqual(readonly_entries, [])

            # Single concise visible Stage A + 0004.cdb/.sig boundary banner remains
            self.assertIsNotNone(panel.cdb_info_banner)
            banner_text = str(panel.cdb_info_banner.cget("text"))
            self.assertIn("locked", banner_text.casefold())
            self.assertIn("0004.cdb", banner_text)
            self.assertIn(".sig", banner_text)
            self.assertIn("UnityPy", banner_text)
            banner_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, panel.cdb_info_banner)
            self.assertIn(CDB_CDN_PATH_FILTER, banner_tip)
            self.assertIn(CDB_MANIFEST_FILTER, banner_tip)
            self.assertIn(CDB_ASSETBUNDLE_FILTER, banner_tip)

            # 5A.4: Export Directory hint distinguishes blank auto-run_* vs explicit custom override
            panel.update_cdb_default_path_hints(Path("D:/Out5A"))
            hint_text = panel.cdb_export_dir_hint_var.get()
            self.assertIn("Default when blank:", hint_text)
            self.assertIn("run_YYYYMMDD_HHMMSS", hint_text)
            self.assertIn("Overwrite off", hint_text)
            self.assertIn("fails safely", hint_text)

            # 5A.1: Every interactive descendant across CDB, Delta, Standard, Content, Run boxes,
            # and btn_download has an explicit tooltip (zero generic/misleading phrases)
            banned_phrases = (
                "Run the '",
                "Select one or more rows",
                "Save Settings",
                "Enter or choose",
                "Turn on or off:",
            )
            interactive_types = (ttk.Button, ttk.Checkbutton, ttk.Entry, ttk.Combobox)
            interactive_cdb = [w for w in descendants if isinstance(w, interactive_types)]
            self.assertGreaterEqual(len(interactive_cdb), 28)
            for widget in interactive_cdb:
                self.assertIn(widget, app._explicit_widget_tooltips)
                self.assertTrue(getattr(widget, "_kyouka_tooltip_attached", False))
                tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, widget)
                self.assertTrue(tip.strip())
                for banned in banned_phrases:
                    self.assertNotIn(banned, tip, msg=f"Banned phrase {banned!r} in tooltip {tip!r}")

            for container in (panel.delta_panel, panel.standard_panel, panel.content_box, panel.run_box):
                c_stack = [container]
                while c_stack:
                    cw = c_stack.pop()
                    try:
                        c_stack.extend(cw.winfo_children())
                    except tk.TclError:
                        pass
                    if isinstance(cw, interactive_types):
                        self.assertIn(cw, app._explicit_widget_tooltips)
                        self.assertTrue(getattr(cw, "_kyouka_tooltip_attached", False))
                        ctip = KyoukaAssetExplorerApp._tooltip_widget_text(app, cw)
                        self.assertTrue(ctip.strip())
                        for banned in banned_phrases:
                            self.assertNotIn(
                                banned, ctip, msg=f"Banned phrase {banned!r} in tooltip {ctip!r}"
                            )

            # All 6 shared conversion checkbuttons have specific format/tooltips
            for field_name, cb in panel.quick_conv_checks_by_field.items():
                self.assertIn(cb, app._explicit_widget_tooltips)
                cb_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, cb)
                self.assertTrue(cb_tip.strip(), msg=f"Missing tooltip for {field_name}")

            # btn_download dynamic tooltip in both CDB and Standard modes
            cdb_dl_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, app.btn_download)
            self.assertIn("Stage A", cdb_dl_tip)
            self.assertIn("0003.cdb", cdb_dl_tip)
            self.assertIn(".sig", cdb_dl_tip)
            for banned in banned_phrases:
                self.assertNotIn(banned, cdb_dl_tip)

            story_idx = next(
                i
                for i, p in enumerate(app._preset_entries)
                if p.get("cdn") == "a/" and p.get("target_family") != "cdb"
            )
            app.preset_tree.selection_set(str(story_idx))
            KyoukaAssetExplorerApp._on_preset_selected(app)
            root.update_idletasks()
            std_dl_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, app.btn_download)
            self.assertIn("Manifest", std_dl_tip)
            self.assertIn("AssetBundle", std_dl_tip)
            self.assertNotIn("Stage A", std_dl_tip)

            # CDB category tooltips match CATEGORY_LOGICAL_TABLES and tally/cert warn against supplying both
            from src.cdb_anchor_map import CATEGORY_LOGICAL_TABLES
            from src.ui.download_right_panel import _CDB_CATEGORY_TOOLTIPS

            for table_name in CATEGORY_LOGICAL_TABLES["profile_ui"]:
                self.assertIn(table_name, _CDB_CATEGORY_TOOLTIPS["profile_ui"])
            for bogus in ("title_data", "stamp_data", "profile_data", "tips_data"):
                self.assertNotIn(bogus, _CDB_CATEGORY_TOOLTIPS["profile_ui"])
            for table_name in CATEGORY_LOGICAL_TABLES["equipment"]:
                self.assertIn(table_name, _CDB_CATEGORY_TOOLTIPS["equipment"])
            self.assertNotIn("craft recipes", _CDB_CATEGORY_TOOLTIPS["equipment"])
            for table_name in CATEGORY_LOGICAL_TABLES["caravan"]:
                self.assertIn(table_name, _CDB_CATEGORY_TOOLTIPS["caravan"])
            for table_name in CATEGORY_LOGICAL_TABLES["talent_knight"]:
                self.assertIn(table_name, _CDB_CATEGORY_TOOLTIPS["talent_knight"])
            for table_name in CATEGORY_LOGICAL_TABLES["abyss_deep"]:
                self.assertIn(table_name, _CDB_CATEGORY_TOOLTIPS["abyss_deep"])

            for w in (panel.cdb_tally_entry, panel.cdb_tally_browse_btn):
                t_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, w).casefold()
                self.assertNotIn("paired with", t_tip)
                self.assertIn("not supply both", t_tip)

            # Dynamic wraplength scaling with >= 4px delta threshold
            panel.update_wraplengths(600)
            self.assertEqual(int(panel.cdb_info_banner.cget("wraplength")), 584)
            self.assertEqual(int(panel.quick_flatten_warn_label.cget("wraplength")), 556)
            panel.update_wraplengths(602)  # < 4px delta -> no-op
            self.assertEqual(int(panel.cdb_info_banner.cget("wraplength")), 584)
            panel.update_wraplengths(360)
            self.assertEqual(int(panel.cdb_info_banner.cget("wraplength")), 344)
            self.assertEqual(int(panel.cdb_output_sqlite_hint_label.cget("wraplength")), 316)

            # _explicit_widget_tooltips weak-key hygiene & _bind_tooltip_provider idempotency
            import gc
            import weakref

            weak_app = object.__new__(KyoukaAssetExplorerApp)
            weak_app._explicit_widget_tooltips = weakref.WeakKeyDictionary()
            temp_btn = ttk.Button(root, text="Temp")
            tip1 = KyoukaAssetExplorerApp._bind_tooltip_provider(weak_app, temp_btn, lambda _e: "first")
            tip2 = KyoukaAssetExplorerApp._bind_tooltip_provider(weak_app, temp_btn, lambda _e: "second")
            self.assertIs(tip1, tip2)
            self.assertEqual(KyoukaAssetExplorerApp._tooltip_widget_text(weak_app, temp_btn), "second")
            temp_ref = weakref.ref(temp_btn)
            temp_btn.destroy()
            del temp_btn, tip1, tip2
            gc.collect()
            self.assertIsNone(temp_ref())
            self.assertEqual(len(weak_app._explicit_widget_tooltips), 0)

            # Specific assertions on CDB buttons, Browse buttons, Entries, Combos, and Category checkboxes
            btn_all, btn_none = panel.cdb_category_toggle_buttons
            all_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, btn_all)
            self.assertIn("12", all_tip)
            none_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, btn_none).casefold()
            self.assertIn("checkbox", none_tip)
            self.assertIn("stage a", none_tip)
            self.assertIn("capability", none_tip)

            ex_chk = panel.cdb_category_checks["ex_equipment"]
            caravan_chk = panel.cdb_category_checks["caravan"]
            tk_chk = panel.cdb_category_checks["talent_knight"]
            abyss_chk = panel.cdb_category_checks["abyss_deep"]
            ex_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, ex_chk)
            caravan_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, caravan_chk)
            tk_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, tk_chk)
            abyss_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, abyss_chk)
            self.assertIn("version-gated", ex_tip)
            self.assertIn("optional_missing", ex_tip)
            self.assertIn("version-gated", caravan_tip)
            self.assertIn("optional_missing", caravan_tip)
            self.assertIn("version-gated", tk_tip)
            self.assertIn("optional_missing", tk_tip)
            self.assertIn("version-gated", abyss_tip)
            self.assertIn("optional_missing", abyss_tip)

            # Renaming checkbox label does not break per-widget tooltip lookup
            ex_chk.configure(text="Renamed EX")
            self.assertEqual(KyoukaAssetExplorerApp._tooltip_widget_text(app, ex_chk), ex_tip)

            export_entry_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, panel.cdb_export_dir_entry)
            self.assertIn("run_YYYYMMDD_HHMMSS", export_entry_tip)
            self.assertIn("cdb_text_export_provenance.json", export_entry_tip)
            self.assertIn("fails safely", export_entry_tip)

            # Explicit tooltip coverage & state sync for cdb_export_scope_combo (M-04B)
            self.assertIsNotNone(panel.cdb_export_scope_combo)
            self.assertIn(panel.cdb_export_scope_combo, app._explicit_widget_tooltips)
            scope_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, panel.cdb_export_scope_combo)
            self.assertIn("cdb_jp_coverage.json", scope_tip)

            # Switching into full_jp disables category checkboxes while preserving prior picks
            panel.cdb_export_nonstory_var.set(True)
            panel.cdb_category_vars["homescreen"].set(True)
            panel.cdb_category_vars["skill"].set(False)
            panel.cdb_export_scope_var.set("All JP Text Only (Anchor-Free)")
            panel.sync_cdb_option_states()
            self.assertEqual(str(panel.cdb_export_scope_combo.cget("state")), "readonly")
            self.assertEqual(str(panel.cdb_category_checks["homescreen"].cget("state")), "disabled")
            self.assertTrue(panel.cdb_category_vars["homescreen"].get())
            self.assertFalse(panel.cdb_category_vars["skill"].get())
            panel.cdb_export_scope_var.set("Tier 1 + Unmapped JP (Full Coverage)")
            panel.sync_cdb_option_states()
            self.assertEqual(str(panel.cdb_category_checks["homescreen"].cget("state")), "normal")
            self.assertTrue(panel.cdb_category_vars["homescreen"].get())
            self.assertFalse(panel.cdb_category_vars["skill"].get())

            # Global "Browse..." fallback outside Settings is workspace-neutral
            other_frame = ttk.Frame(root)
            plain_browse = ttk.Button(other_frame, text="Browse...")
            fallback_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, plain_browse)
            self.assertTrue(fallback_tip.strip())
            self.assertNotIn("Save Settings", fallback_tip)
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass


if __name__ == "__main__":
    unittest.main()
