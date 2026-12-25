"""Headless regression tests for Settings persistence and preset hand-off."""
from __future__ import annotations

import queue
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import src.config as config_module
from src.config import RuntimeSettings
from src.dataminer import DatamineSummary
from src.delta_update import ManifestTarget
from src.cli import PRESETS
from src.gui import (
    KyoukaAssetExplorerApp,
    COLORS,
    DANGER_TOOLTIP_COLORS,
    HoverTooltip,
    is_danger_tooltip,
    _preview_display_rows,
    _delta_review_page_indices,
    describe_filter_scope,
)
from src.preset_resolver import PresetResolutionError
from src.ui import palette, tooltips


class FakeValue:
    def __init__(self, value=None) -> None:
        self.value = value

    def get(self):
        return self.value

    def set(self, value) -> None:
        self.value = value


class FakeBusyWidget:
    def __init__(self, widget_class: str, state: str = "normal", children=()) -> None:
        self.widget_class = widget_class
        self.current_state = state
        self.children = list(children)
        self.exists = True
        self.readonly = state == "readonly"

    def winfo_children(self):
        return self.children

    def winfo_class(self):
        return self.widget_class

    def winfo_exists(self):
        return self.exists

    def instate(self, states):
        return all(
            (self.current_state == "disabled") if state == "disabled"
            else self.readonly if state == "readonly"
            else False
            for state in states
        )

    def state(self, states=None):
        if states is None:
            return (self.current_state,)
        for state in states:
            if state == "disabled":
                self.current_state = "disabled"
            elif state == "!disabled" and self.current_state == "disabled":
                self.current_state = "readonly" if self.readonly else "normal"
            elif state == "readonly":
                self.readonly = True
                if self.current_state == "normal":
                    self.current_state = "readonly"

    def cget(self, key):
        if key == "state":
            return self.current_state
        raise KeyError(key)

    def configure(self, **kwargs):
        if "state" in kwargs:
            self.current_state = kwargs["state"]


class GuiSettingsAndPresetTests(unittest.TestCase):
    def test_gui_reexports_shared_tooltip_and_palette(self):
        self.assertIs(COLORS, palette.COLORS)
        self.assertIs(DANGER_TOOLTIP_COLORS, palette.DANGER_TOOLTIP_COLORS)
        self.assertIs(is_danger_tooltip, palette.is_danger_tooltip)
        self.assertIs(HoverTooltip, tooltips.HoverTooltip)
        self.assertIs(HoverTooltip._active_tooltips, tooltips.HoverTooltip._active_tooltips)

    def test_cancelled_tooltip_callback_cannot_open_popup(self):
        for reason, factory, cancel in (
            ("hide via gui", tooltips.HoverTooltip, HoverTooltip.hide_all),
            ("hide via ui", HoverTooltip, tooltips.HoverTooltip.hide_all),
            ("destroy", HoverTooltip, None),
        ):
            with self.subTest(reason=reason), patch("src.ui.tooltips.tk.Toplevel") as popup:
                widget = Mock()
                widget.after.return_value = "timer"
                tip = factory(widget, lambda event: "Pending")
                tip._on_motion(None)
                stale_callback = widget.after.call_args.args[1]
                self.assertIn(tip, HoverTooltip._active_tooltips)
                if cancel is None:
                    destroy = next(call.args[1] for call in widget.bind.call_args_list
                                   if call.args[0] == "<Destroy>")
                    destroy(None)
                else:
                    cancel()
                widget.after_cancel.assert_called_once_with("timer")
                self.assertNotIn(tip, HoverTooltip._active_tooltips)
                stale_callback()
                popup.assert_not_called()

    def test_rebinding_provider_reuses_attached_tooltip(self):
        app = object.__new__(KyoukaAssetExplorerApp)
        widget = Mock(spec=["bind"])
        tip = app._bind_tooltip_provider(widget, Mock(return_value="First"))
        bindings = widget.bind.call_count
        replacement = Mock(return_value="Second")
        self.assertIs(app._bind_tooltip_provider(widget, replacement), tip)
        self.assertIs(widget._kyouka_tooltip_instance, tip)
        self.assertIs(tip.text_provider, replacement)
        self.assertIs(app._explicit_widget_tooltips[widget], replacement)
        self.assertEqual(widget.bind.call_count, bindings)

    def test_danger_motion_reuses_visible_popup(self):
        from unittest.mock import MagicMock

        for content, danger in (("⚠ Delete", False), ("Delete", True)):
            with patch("src.ui.tooltips.tk.Toplevel") as popup, patch("src.ui.tooltips.tk.Label") as label:
                widget = MagicMock()
                tip = HoverTooltip(widget, lambda event: content, danger=danger)
                tip._on_motion(None)
                widget.after.call_args.args[1]()
                self.assertEqual(label.call_args.kwargs["text"], "⚠️ Delete")
                tip._on_motion(None)
                widget.after.assert_called_once()
                popup.return_value.destroy.assert_not_called()
                tip._hide()

    def test_danger_tooltip_marker_and_wcag_contrast(self):
        for text in ("⚠ Single", "  ⚠️ Emoji"):
            self.assertTrue(is_danger_tooltip(text))
        self.assertFalse(is_danger_tooltip("Preview"))
        self.assertTrue(is_danger_tooltip("Overwrite", danger=True))

        def luminance(color):
            rgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            channels = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in rgb]
            return sum(x * w for x, w in zip(channels, (.2126, .7152, .0722)))

        bg, fg, _ = DANGER_TOOLTIP_COLORS
        self.assertGreaterEqual((luminance(bg) + .05) / (luminance(fg) + .05), 4.5)

    def test_raw_consent_is_consumed_before_dispatch_and_never_saved(self):
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = False
        app._last_preview = None
        app._validate_filters_live = Mock(return_value=True)
        app._effective_filters = Mock(return_value=("demo", "", "", False, "*"))
        app._effective_except_filter = Mock(return_value="")
        app._current_preview_key = Mock(return_value=())
        app.settings = RuntimeSettings(enable_convert=True, convert_audio=True)
        app.quick_delete_raw_var = FakeValue(True)
        miner = Mock()
        miner.datamine.return_value = DatamineSummary()
        app._get_dataminer = Mock(return_value=miner)

        def dispatch(task, **kwargs):
            self.assertFalse(app.quick_delete_raw_var.get())
            task(Mock(), threading.Event())

        app._run_in_background = dispatch
        app._start_download()
        app._start_download()
        self.assertEqual([call.kwargs["delete_raw_after_convert"]
                          for call in miner.datamine.call_args_list], [True, False])
        self.assertFalse(hasattr(app.settings, "delete_raw_after_convert"))
        app.quick_delete_raw_var.set(True)
        app._run_in_background = Mock(side_effect=RuntimeError("start failed"))
        with self.assertRaises(RuntimeError):
            app._start_download()
        self.assertFalse(app.quick_delete_raw_var.get())

    def test_aborted_download_and_unrelated_background_run_disarm_cleanup(self):
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = False
        app.settings = RuntimeSettings()
        app.quick_delete_raw_var = FakeValue(True)
        app._dispatch_download_event = Mock()
        app.filter_status_label = Mock()
        app._validate_filters_live = Mock(return_value=False)
        with patch("src.gui.messagebox.showwarning"):
            app._start_download()
        self.assertFalse(app.quick_delete_raw_var.get())
        app.quick_delete_raw_var.set(True)
        app._validate_filters_live.return_value = True
        app._effective_filters = Mock(return_value=("", "", "", False, "*"))
        app._effective_except_filter = Mock(return_value="")
        app._current_preview_key = Mock(return_value=())
        with patch("src.gui.messagebox.askyesno", return_value=False) as confirm:
            app._start_download()
            confirm.assert_called_once()
        self.assertFalse(app.quick_delete_raw_var.get())
        app.quick_delete_raw_var.set(True)
        app._purge_stale_ui_progress_events = Mock(side_effect=RuntimeError("startup"))
        with self.assertRaisesRegex(RuntimeError, "startup"):
            app._run_in_background(Mock())
        self.assertFalse(app.quick_delete_raw_var.get())

    def test_control_events_survive_a_full_activity_queue(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._ui_queue = queue.Queue(maxsize=1)
        app._ui_control_queue = queue.SimpleQueue()
        app._dropped_ui_events = 0

        app._queue_ui_event("log", ("info", "activity backlog"))
        app._queue_ui_event("done", (None, "completed"))

        self.assertEqual(app._ui_queue.qsize(), 1)
        self.assertEqual(app._ui_queue.get_nowait(), ("log", ("info", "activity backlog")))
        self.assertEqual(
            app._ui_control_queue.get_nowait(),
            ("done", (None, "completed")),
        )
        self.assertEqual(app._dropped_ui_events, 0)

    def test_control_event_is_processed_after_stale_activity_updates(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._ui_queue = queue.Queue(maxsize=4)
        app._ui_control_queue = queue.SimpleQueue()
        app._dropped_ui_events = 0
        app.root = SimpleNamespace(after=Mock())
        app.progress_bar = Mock()
        app._set_busy = Mock()
        app._append_log = Mock()
        app.stage_var = FakeValue("downloading")

        app._queue_ui_event("stage", "stale progress state")
        app._queue_ui_event("done", (lambda _result: app.stage_var.set("Complete"), "result"))
        app._drain_queue()

        self.assertEqual(app.stage_var.get(), "Complete")
        app._set_busy.assert_called_once_with(False)
        app.root.after.assert_called_once_with(60, app._drain_queue)

    def test_queue_poll_reschedules_when_a_control_callback_raises(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._ui_queue = queue.Queue(maxsize=4)
        app._ui_control_queue = queue.SimpleQueue()
        app._dropped_ui_events = 0
        app.root = SimpleNamespace(after=Mock())
        app.progress_bar = Mock()
        app._set_busy = Mock()
        app._append_log = Mock()

        def broken_callback(_result) -> None:
            raise RuntimeError("simulated completion callback failure")

        app._queue_ui_event("done", (broken_callback, object()))
        app._drain_queue()

        app._set_busy.assert_called_once_with(False)
        app._append_log.assert_called_once()
        self.assertIn("simulated completion callback failure", app._append_log.call_args.args[1])
        app.root.after.assert_called_once_with(60, app._drain_queue)

    def test_busy_state_locks_actions_but_preserves_cancel_and_save_log(self) -> None:
        action = FakeBusyWidget("TButton")
        clear_log = FakeBusyWidget("TButton")
        save_log = FakeBusyWidget("TButton")
        cancel = FakeBusyWidget("TButton", state="disabled")
        readonly_combo = FakeBusyWidget("TCombobox", state="readonly")
        classic_entry = FakeBusyWidget("Entry")
        root = FakeBusyWidget("Tk", children=[
            action, clear_log, save_log, cancel, readonly_combo, classic_entry
        ])

        app = object.__new__(KyoukaAssetExplorerApp)
        app.root = root
        app.btn_cancel = cancel
        app.btn_save_log = save_log
        app._busy_widget_states = []
        app.preset_tree = Mock()
        app.preset_tree.selection.return_value = ("1",)
        app._on_preset_selected = Mock()
        app._render_download_workspace = Mock()

        KyoukaAssetExplorerApp._set_busy(app, True)
        self.assertEqual(action.current_state, "disabled")
        self.assertEqual(clear_log.current_state, "disabled")
        self.assertEqual(readonly_combo.current_state, "disabled")
        self.assertEqual(classic_entry.current_state, "disabled")
        self.assertEqual(save_log.current_state, "normal")
        self.assertEqual(cancel.current_state, "normal")

        KyoukaAssetExplorerApp._set_busy(app, False)
        self.assertEqual(action.current_state, "normal")
        self.assertEqual(clear_log.current_state, "normal")
        self.assertEqual(readonly_combo.current_state, "readonly")
        self.assertEqual(classic_entry.current_state, "normal")
        self.assertEqual(save_log.current_state, "normal")
        self.assertEqual(cancel.current_state, "disabled")
        app._on_preset_selected.assert_not_called()
        app._render_download_workspace.assert_called_once()

    def test_background_task_can_switch_to_activity_log_before_start(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = False
        app._cancel_event = threading.Event()
        app.notebook = Mock()
        app.log_tab = object()
        app.log_text = Mock()
        app._set_busy = Mock()
        app.progress_bar = Mock()
        app.progress_pct_var = FakeValue("0%")
        fake_thread = Mock()

        with patch("src.gui.threading.Thread", return_value=fake_thread):
            KyoukaAssetExplorerApp._run_in_background(
                app, lambda _callbacks, _cancel: None, show_log=True
            )

        app.notebook.select.assert_called_once_with(app.log_tab)
        app.log_text.see.assert_called_once_with("end")
        fake_thread.start.assert_called_once()

    def test_log_tab_has_a_specific_hover_explanation(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        notebook = Mock()
        notebook.index.return_value = 0
        notebook.tabs.return_value = ("log-tab",)
        notebook.tab.return_value = "Log"
        tooltip = KyoukaAssetExplorerApp._notebook_tooltip_text(
            app, notebook, SimpleNamespace(x=2, y=3)
        )
        self.assertIn("activity history", tooltip)
        self.assertIn("automatically", tooltip)

    def test_busy_state_blocks_direct_queue_filter_preset_and_log_mutations(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = True

        self.assertEqual(KyoukaAssetExplorerApp._queue_metadata_targets(app, []), 0)
        self.assertFalse(
            KyoukaAssetExplorerApp._apply_exact_download_target(
                app, "assetmanifest", "sample.unity3d"
            )
        )
        app.preset_tree = Mock()
        self.assertEqual(
            KyoukaAssetExplorerApp._on_preset_double_click(app, SimpleNamespace(y=4)),
            "break",
        )
        self.assertIsNone(KyoukaAssetExplorerApp._apply_selected_quick_preset(app))
        self.assertIsNone(KyoukaAssetExplorerApp._apply_saved_preset(app, {}))
        self.assertIsNone(KyoukaAssetExplorerApp._send_manifest_to_download_tab(app))
        self.assertIsNone(KyoukaAssetExplorerApp._clear_metadata_queue(app))
        self.assertIsNone(KyoukaAssetExplorerApp._on_preset_selected(app))

        app.log_text = Mock()
        KyoukaAssetExplorerApp._clear_log(app)
        app.log_text.configure.assert_not_called()
        app.log_text.delete.assert_not_called()

    def test_save_settings_persists_and_applies_selected_output_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            output_dir = root / "custom output"
            config_path = root / "config" / "kyouka_config.json"

            app = object.__new__(KyoukaAssetExplorerApp)
            app.settings = RuntimeSettings()
            app.set_output_dir = FakeValue(str(output_dir))
            app.set_vgm_path = FakeValue("C:/tools/vgmstream.exe")
            app.set_usm_path = FakeValue("C:/tools/UsmToolkit.exe")
            app.set_workers = FakeValue(8)
            app.set_convert_workers = FakeValue(4)
            app.set_conn_timeout = FakeValue(31)
            app.set_read_timeout = FakeValue(92)
            app.set_retries = FakeValue(5)
            app.set_conv_timeout = FakeValue(240)
            app.set_version = FakeValue("123456")
            app.set_master_db_source = FakeValue("Third-Party Mirror")
            app.set_master_db_custom_url = FakeValue("")
            app.set_mode = FakeValue("redownload")
            app.set_img_fmt = FakeValue(".webp")
            app.set_enable_conv = FakeValue(True)
            app.set_conv_img = FakeValue(False)
            app.set_conv_story = FakeValue(True)
            app.set_conv_text = FakeValue(False)
            app.set_conv_spine = FakeValue(False)
            app.set_conv_audio = FakeValue(True)
            app.set_conv_video = FakeValue(True)
            app._last_queue_preview_sig = (1, "old output")
            app._preview_render_generation = 1
            app.preview_tree = Mock()
            app.preview_tree.get_children.return_value = ("old",)
            app._dm_lock = threading.Lock()
            app._dm = object()
            app._sync_settings_to_widgets = Mock()
            app._refresh_tool_badges = Mock()
            app._refresh_master_db_status = Mock()
            app._append_log = Mock()

            with (
                patch.object(config_module, "SETTINGS_PATH", config_path),
                patch("src.gui.SETTINGS_PATH", config_path),
                patch("src.gui.messagebox.showinfo"),
                patch("src.gui.messagebox.showerror") as showerror,
                patch.object(config_module.Config, "image_format", ".png"),
            ):
                app._save_settings_from_tab()
                showerror.assert_not_called()
                loaded = RuntimeSettings.load(path=config_path)

            self.assertIsNone(app._last_queue_preview_sig)
            self.assertGreater(app._preview_render_generation, 1)
            app.preview_tree.delete.assert_called_once_with("old")
            self.assertTrue(output_dir.is_dir())
            self.assertEqual(app.settings.resolve_output_dir(), output_dir.resolve())
            self.assertEqual(loaded.resolve_output_dir(), output_dir.resolve())
            self.assertEqual(loaded.max_workers, 8)
            self.assertEqual(loaded.max_convert_workers, 4)
            self.assertEqual(loaded.connect_timeout, 31)
            self.assertEqual(loaded.read_timeout, 92)
            self.assertEqual(loaded.max_retries, 5)
            self.assertEqual(loaded.converter_timeout, 240)
            self.assertEqual(loaded.version, 123456)
            self.assertEqual(loaded.master_db_source, "robo_ninon")
            self.assertEqual(app._effective_truth_version(), 123456)
            self.assertEqual(loaded.download_mode, "redownload")
            self.assertEqual(loaded.image_format, ".webp")
            self.assertTrue(loaded.enable_convert)
            self.assertFalse(loaded.convert_images)
            self.assertTrue(loaded.convert_storydata)
            self.assertFalse(loaded.convert_text)
            self.assertFalse(loaded.convert_spine)
            self.assertTrue(loaded.convert_audio)
            self.assertTrue(loaded.convert_video)
            self.assertIsNone(app._dm)
            app._sync_settings_to_widgets.assert_called_once()

    def test_exact_bundle_target_uses_all_content_without_mutating_saved_settings(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.settings = RuntimeSettings(
            asset_content_profile="story",
            skip_unindexed_content_bundles=True,
        )
        app._exact_target_requires_all_content = True

        run_settings = KyoukaAssetExplorerApp._settings_for_current_target(app)

        self.assertIsNot(run_settings, app.settings)
        self.assertEqual(run_settings.asset_content_profile, "all")
        self.assertFalse(run_settings.skip_unindexed_content_bundles)
        self.assertEqual(app.settings.asset_content_profile, "story")
        self.assertTrue(app.settings.skip_unindexed_content_bundles)

    def test_audio_and_video_exact_targets_keep_user_bundle_content_profile(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.settings = RuntimeSettings(
            asset_content_profile="text_story",
            skip_unindexed_content_bundles=True,
        )
        app._exact_target_requires_all_content = False

        run_settings = KyoukaAssetExplorerApp._settings_for_current_target(app)

        self.assertIsNot(run_settings, app.settings)
        self.assertEqual(run_settings.asset_content_profile, "text_story")
        self.assertTrue(run_settings.skip_unindexed_content_bundles)
        self.assertEqual(app.settings.asset_content_profile, "text_story")
        self.assertTrue(app.settings.skip_unindexed_content_bundles)

    def test_master_db_update_closes_cached_connection_before_replacing_database(self) -> None:
        from src.dataminer import DatamineCallbacks

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            database_path = root / "master.db"
            database_path.write_bytes(b"validated database placeholder")
            events: list[str] = []
            updater = Mock()
            updater.source_name = "Test provider"
            updater.ensure_latest.side_effect = lambda **_kwargs: (
                events.append("ensure_latest") or database_path
            )
            updater.validate_database_file.return_value = SimpleNamespace(
                valid=True, table_count=50, message="ok"
            )
            updater.get_local_metadata.return_value = {"version": "test"}
            app = object.__new__(KyoukaAssetExplorerApp)
            app._busy = False
            app.settings = RuntimeSettings(output_dir=str(root))
            app._set_master_db_status = Mock()
            captured = []
            app._run_in_background = lambda task, **_kwargs: captured.append(task)

            callbacks = DatamineCallbacks(
                on_log=lambda *_args: None,
                on_stage=lambda *_args: None,
            )
            with (
                patch("src.gui.DatabaseUpdater.for_settings", return_value=updater),
                patch(
                    "src.gui.Dataminer.reset_database_cache",
                    side_effect=lambda: events.append("reset_database_cache"),
                ),
            ):
                KyoukaAssetExplorerApp._start_master_db_update(app)
                self.assertEqual(len(captured), 1)
                captured[0](callbacks, threading.Event())

            self.assertEqual(events, ["reset_database_cache", "ensure_latest"])

    def test_master_db_status_reports_bundled_snapshot_when_active_file_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = root / "PriconneMasterDatabase_10071800.db"
            snapshot.touch()
            app = object.__new__(KyoukaAssetExplorerApp)
            app.master_db_status_var = FakeValue("")
            app.master_db_info_label = Mock()
            app.settings = RuntimeSettings(master_db_source="robo_ninon")
            app._set_metadata_availability = Mock()

            with (
                patch("src.gui.MASTER_DB_PATH", root / "master.db"),
                patch("src.gui.bundled_database_candidates", return_value=(snapshot,)),
            ):
                KyoukaAssetExplorerApp._refresh_master_db_status(app)

            self.assertIn(snapshot.name, app.master_db_status_var.get())
            self.assertIn("not been adopted or validated", app.master_db_status_var.get())
            app._set_metadata_availability.assert_called_once_with(False)

    def test_exact_target_handoff_returns_to_download_workspace(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.notebook = Mock()
        app.download_tab = object()

        KyoukaAssetExplorerApp._show_download_targets_tab(app)

        app.notebook.select.assert_called_once_with(app.download_tab)

    def test_sending_manifest_to_download_clears_old_preset_selection(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._get_selected_manifests = Mock(
            return_value=[SimpleNamespace(name="storydata_assetmanifest")]
        )
        app.preset_tree = Mock()
        app.preset_tree.selection.return_value = ("0",)
        app.literal_search_var = FakeValue(True)
        app.manifest_filter_var = FakeValue("story")
        app.bundle_filter_var = FakeValue("storydata")
        app.file_filter_var = FakeValue("vo_")
        app.cdn_path_display_var = FakeValue("* — All CDN Paths")
        app.preset_desc_var = FakeValue("")
        app.notebook = Mock()
        app.download_tab = object()
        app._last_preview = object()
        app._last_preview_key = object()
        app._append_log = Mock()

        KyoukaAssetExplorerApp._send_manifest_to_download_tab(app)

        app.preset_tree.selection_remove.assert_called_once_with("0")
        self.assertFalse(app.literal_search_var.get())
        self.assertEqual(app.manifest_filter_var.get(), "^storydata_assetmanifest$")
        self.assertEqual(app.bundle_filter_var.get(), "")
        self.assertEqual(app.file_filter_var.get(), "")
        self.assertEqual(app.cdn_path_display_var.get(), "a/ — Unity AssetBundles")
        self.assertIsNone(app._last_preview)
        self.assertIsNone(app._last_preview_key)
        self.assertIn("Manual CDN manifest", app.preset_desc_var.get())
        self.assertIn("a/", app.preset_desc_var.get())
        app.notebook.select.assert_called_once_with(app.download_tab)

    def test_video_preset_requires_live_verification_before_changing_filters(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.preset_tree = Mock()
        app.preset_tree.selection.return_value = (str(
            next(i for i, preset in enumerate(PRESETS)
                 if preset["cdn"] == "m/")
        ),)
        app.preset_desc_var = FakeValue("")
        app.btn_delete_preset = Mock()
        app.btn_run_delta = Mock()
        app.delta_legacy_scope_var = FakeValue("")
        app.delta_legacy_scope_label = Mock()
        app.delta_include_media_check = Mock()
        app.manifest_filter_var = FakeValue("manual_manifest")
        app.bundle_filter_var = FakeValue("manual_bundle")
        app.file_filter_var = FakeValue("manual_file")
        app._last_preview = object()
        app._last_preview_key = object()

        KyoukaAssetExplorerApp._on_preset_selected(app)

        self.assertEqual(app.manifest_filter_var.get(), "manual_manifest")
        self.assertEqual(app.bundle_filter_var.get(), "manual_bundle")
        self.assertEqual(app.file_filter_var.get(), "manual_file")
        self.assertIn("Double-click", app.preset_desc_var.get())
        self.assertNotIn("Run Preset", app.preset_desc_var.get())
        app.preset_tree.identify_row.return_value = app.preset_tree.selection.return_value[0]
        tooltip = KyoukaAssetExplorerApp._preset_tooltip_text(
            app, SimpleNamespace(y=1)
        )
        self.assertIn("Use Preview Targets", tooltip)
        self.assertIn("movie2manifest", describe_filter_scope("movie2manifest"))
        self.assertIsNotNone(app._last_preview)
        self.assertIsNotNone(app._last_preview_key)

    def test_filter_validation_accepts_the_new_cdn_path_field(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.manifest_filter_var = FakeValue("story")
        app.bundle_filter_var = FakeValue("storydata")
        app.file_filter_var = FakeValue("")
        app.literal_search_var = FakeValue(False)
        app.cdn_path_display_var = FakeValue("a/ — Unity AssetBundles")
        app.except_filter_var = FakeValue("")
        app.filter_status_label = Mock()
        app._update_download_action_summary = Mock()

        self.assertTrue(KyoukaAssetExplorerApp._validate_filters_live(app))
        app.filter_status_label.configure.assert_called_once()
        app._update_download_action_summary.assert_not_called()

    def test_filter_fields_keep_explicit_scopes_without_hidden_extra_join(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.manifest_filter_var = FakeValue("movie2manifest")
        app.bundle_filter_var = FakeValue("should-not-be-joined")
        app.file_filter_var = FakeValue("cutscene_1001")
        app.literal_search_var = FakeValue(False)
        app.cdn_path_display_var = FakeValue("m/ — Video")

        self.assertEqual(
            KyoukaAssetExplorerApp._effective_filters(app),
            ("movie2manifest", "", "cutscene_1001", False, "m/"),
        )
        app.literal_search_var.set(True)
        self.assertEqual(
            KyoukaAssetExplorerApp._effective_filters(app),
            ("movie2manifest", "", "cutscene_1001", True, "m/"),
        )

    def test_video_scope_explains_raw_download_vs_mp4_conversion(self) -> None:
        help_text = describe_filter_scope("movie2manifest")
        self.assertIn(".usm", help_text)
        self.assertIn("BEFORE download", help_text)
        self.assertIn("UsmToolkit", help_text)
        self.assertIn(".mp4", help_text)

    def test_describe_filter_scope_handles_mixed_manifests_audio_acb_and_cdn_roots(self) -> None:
        audio_text = describe_filter_scope("^soundmanifest$", "v/")
        self.assertIn("AUDIO MODE", audio_text)
        self.assertIn(".acb/.awb", audio_text)

        # Multi-manifest combinations (e.g. Explorer Send to Download) must not claim VIDEO MODE
        mixed_asset_movie = describe_filter_scope("^(?:storydata2_assetmanifest|movie2manifest)$")
        self.assertIn("MIXED / ALL CDN MODE", mixed_asset_movie)
        self.assertNotIn("AssetBundle Filter is not used here", mixed_asset_movie)

        mixed_sound_movie = describe_filter_scope("^(?:soundmanifest|movie2manifest)$")
        self.assertIn("MIXED / ALL CDN MODE", mixed_sound_movie)

        # Mistyped storydata_movie_ is an asset bundle prefix, not movie2manifest
        self.assertIn("ASSET MODE", describe_filter_scope("storydata_movie_"))

        # Empty manifest filter respects CDN root selector
        self.assertIn("MIXED / ALL CDN MODE", describe_filter_scope("", "*"))
        self.assertIn("MIXED / ALL CDN MODE", describe_filter_scope(""))
        self.assertIn("VIDEO MODE", describe_filter_scope("", "m/"))
        self.assertIn("AUDIO MODE", describe_filter_scope("", "v/"))
        self.assertIn("ASSET MODE", describe_filter_scope("", "a/"))

    def test_all_cdn_paths_preset_clears_target_filters_and_bundle_content_limits(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = False
        app.cdn_path_display_var = FakeValue("a/ — Unity AssetBundles")
        app.manifest_filter_var = FakeValue("story")
        app.bundle_filter_var = FakeValue("storydata")
        app.file_filter_var = FakeValue("voice_")
        app.except_filter_var = FakeValue("texture")
        app.literal_search_var = FakeValue(True)
        app.asset_content_profile_var = FakeValue("Text and Story")
        app.skip_unindexed_content_var = FakeValue(True)
        app._exact_target_requires_all_content = True
        app._on_asset_content_profile_changed = Mock()
        app._validate_filters_live = Mock(return_value=True)
        app._update_download_action_summary = Mock()
        app._show_download_targets_tab = Mock()
        app._append_log = Mock()
        app.preset_desc_var = FakeValue("")
        app.stage_var = FakeValue("")

        KyoukaAssetExplorerApp._apply_all_target_fallback(app)

        self.assertEqual(KyoukaAssetExplorerApp._cdn_path_filter_value(app), "*")
        self.assertEqual(app.manifest_filter_var.get(), "")
        self.assertEqual(app.bundle_filter_var.get(), "")
        self.assertEqual(app.file_filter_var.get(), "")
        self.assertEqual(app.except_filter_var.get(), "")
        self.assertFalse(app.literal_search_var.get())
        self.assertFalse(app.skip_unindexed_content_var.get())
        self.assertFalse(app._exact_target_requires_all_content)
        app._on_asset_content_profile_changed.assert_called_once()
        self.assertTrue(app._download_state.advanced_expanded)
        app._update_download_action_summary.assert_called_once()
        app._show_download_targets_tab.assert_called_once()

    def test_manual_filter_edit_clears_stale_preset_selection(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.preset_tree = Mock()
        app.preset_tree.selection.return_value = ("0",)
        app.preset_desc_var = FakeValue("")
        app._preset_status_by_index = {0: "Verified"}
        app._validate_filters_live = Mock()

        KyoukaAssetExplorerApp._on_manual_filter_edit(app)

        self.assertTrue(app._download_state.applied_manual_modified)
        app.preset_tree.selection_remove.assert_called_once_with("0")
        self.assertIn("Manual filters are active", app.preset_desc_var.get())
        self.assertIn("Manual filters modified", app._preset_status_by_index[0])

    def test_manual_edit_during_preset_application_keeps_verified_selection(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.preset_tree = Mock()
        app.preset_tree.selection.return_value = ("0",)
        app.preset_desc_var = FakeValue("")
        app._applying_preset = True
        app._validate_filters_live = Mock()

        KyoukaAssetExplorerApp._on_manual_filter_edit(app)

        app._validate_filters_live.assert_not_called()
        app.preset_tree.selection_remove.assert_not_called()


    def test_expected_preset_no_match_clears_selection_and_preserves_filters(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._preset_status_by_index = {}
        app.preset_tree = Mock()
        app.preset_tree.selection.return_value = ("0",)
        app.preset_desc_var = FakeValue("")
        app.stage_var = FakeValue("")
        app.manifest_filter_var = FakeValue("^(?:soundmanifest)$")
        app.bundle_filter_var = FakeValue("")
        app.file_filter_var = FakeValue("bgm_")
        app._append_log = Mock()
        preset = dict(PRESETS[0])
        error = PresetResolutionError(
            preset_label=preset["label"],
            manifest_pattern="story",
            checked_manifests=[("storydata2_assetmanifest", "storydata", 0)],
        )

        with patch("src.gui.messagebox.showwarning") as warning:
            KyoukaAssetExplorerApp._handle_preset_no_match(app, 0, preset, error)

        app.preset_tree.selection_remove.assert_called_once_with("0")
        self.assertEqual(app.manifest_filter_var.get(), "^(?:soundmanifest)$")
        self.assertEqual(app.file_filter_var.get(), "bgm_")
        self.assertIn("Not applied", app._preset_status_by_index[0])
        self.assertIn("Existing Download filters were preserved", app.stage_var.get())
        app._append_log.assert_called_once()
        warning.assert_called_once()
        self.assertIn("No filter was changed", warning.call_args.args[1])

    def test_preset_tooltip_shows_last_verification_status(self) -> None:
        bgm_idx = next(i for i, preset in enumerate(PRESETS) if preset.get("cdn") == "b/")
        app = object.__new__(KyoukaAssetExplorerApp)
        app.preset_tree = Mock()
        app.preset_tree.identify_row.return_value = str(bgm_idx)
        app._preset_status_by_index = {bgm_idx: "Verified · 2,504 target(s)"}

        tooltip = KyoukaAssetExplorerApp._preset_tooltip_text(
            app, SimpleNamespace(y=12)
        )

        self.assertIn("Verified · 2,504 target(s)", tooltip)


    def test_double_clicking_preset_triggers_verification_and_application(self) -> None:
        std_idx = next(
            i
            for i, preset in enumerate(PRESETS)
            if preset.get("cdn") == "a/" and preset.get("target_family") != "cdb"
        )
        app = object.__new__(KyoukaAssetExplorerApp)
        app.preset_tree = Mock()
        app.preset_tree.identify_row.return_value = str(std_idx)
        app._busy = False
        app._preset_entries = PRESETS
        app._on_preset_selected = Mock()
        app._apply_selected_quick_preset = Mock()

        result = KyoukaAssetExplorerApp._on_preset_double_click(
            app, SimpleNamespace(y=12)
        )

        self.assertEqual(result, "break")
        app.preset_tree.selection_set.assert_called_once_with(str(std_idx))
        app._on_preset_selected.assert_called_once()
        app._apply_selected_quick_preset.assert_called_once()

    def test_delta_review_paginates_large_target_lists_without_truncating_counts(self) -> None:
        targets = [
            SimpleNamespace(
                asset_name=f"asset_{index}.unity3d",
                manifest_name="assetmanifest",
                kind="asset_bundle",
                cdn_path=f"a/asset_{index}.unity3d",
                reason="added",
                tags=(),
                evidence=(),
            )
            for index in range(602)
        ]

        page, page_index, page_count, total = _delta_review_page_indices(
            targets, page=1, page_size=250
        )

        self.assertEqual(page, list(range(250, 500)))
        self.assertEqual(page_index, 1)
        self.assertEqual(page_count, 3)
        self.assertEqual(total, 602)

    def test_manifest_inspect_paging_searches_original_cdn_path(self) -> None:
        entries = [
            SimpleNamespace(name=f"voice_{index}.awb", raw_path=f"v/awb/voice_{index}.awb")
            for index in range(502)
        ]
        page, page_index, page_count, total = _delta_review_page_indices(
            entries, query="v/awb/voice_501", page=0, page_size=250
        )
        self.assertEqual(page, [501])
        self.assertEqual(page_index, 0)
        self.assertEqual(page_count, 1)
        self.assertEqual(total, 1)

    def test_delta_review_search_with_no_matches_returns_an_empty_page(self) -> None:
        targets = [
            SimpleNamespace(
                asset_name="storydata_001.unity3d",
                manifest_name="storymanifest",
                kind="asset_bundle",
                cdn_path="a/storydata_001.unity3d",
                reason="added",
                tags=(),
                evidence=(),
            )
        ]
        self.assertEqual(
            _delta_review_page_indices(targets, query="not-present"),
            ([], 0, 0, 0),
        )

    def test_delta_review_search_and_page_clamping_are_consistent(self) -> None:
        targets = [
            SimpleNamespace(
                asset_name="voice_100101.awb",
                manifest_name="soundmanifest",
                kind="sound",
                cdn_path="v/voice_100101.awb",
                reason="added",
                tags=("unit",),
                evidence=("unit_id:100101",),
            ),
            SimpleNamespace(
                asset_name="bgm_001.awb",
                manifest_name="soundmanifest",
                kind="sound",
                cdn_path="b/bgm_001.awb",
                reason="changed",
                tags=(),
                evidence=(),
            ),
        ]

        page, page_index, page_count, total = _delta_review_page_indices(
            targets, query="unit_id:100101", page=99, page_size=1
        )

        self.assertEqual(page, [0])
        self.assertEqual(page_index, 0)
        self.assertEqual(page_count, 1)
        self.assertEqual(total, 1)

    def test_help_menu_commands_have_beginner_tooltips(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        menu = Mock()
        menu.index.return_value = 0
        menu.type.return_value = "command"
        menu.entrycget.return_value = "Quick Guide"
        app.help_menu = menu

        tooltip = KyoukaAssetExplorerApp._help_menu_tooltip_text(
            app, SimpleNamespace(x=10, y=12)
        )

        self.assertIn("beginner guide", tooltip)
        menu.index.assert_called_once_with("@10,12")

    def test_preview_display_rows_include_every_real_target(self) -> None:
        bundles = [
            SimpleNamespace(
                name=f"bundle_{index}.unity3d",
                path=Path("downloads") / f"bundle_{index}.unity3d",
                size=100 + index,
            )
            for index in range(15)
        ]
        sounds = [
            SimpleNamespace(
                name="voice.awb",
                path=Path("downloads/audio/voice.awb"),
                size=250,
            )
        ]
        movies = [
            SimpleNamespace(
                name="movie.usm",
                path=Path("downloads/movie.usm"),
                size=500,
            )
        ]
        preview = SimpleNamespace(
            bundles=bundles,
            sounds=sounds,
            movies=movies,
        )

        rows = _preview_display_rows(preview)

        self.assertEqual(len(rows), 17)
        self.assertEqual(rows[0][1], "bundle_0.unity3d")
        self.assertEqual(rows[14][1], "bundle_14.unity3d")
        self.assertEqual(rows[15][0], "Audio (.awb)")
        self.assertEqual(rows[16][0], "Video (.usm)")
        self.assertTrue(rows[0][2].endswith("bundle_0.unity3d"))

    def test_start_preview_switches_to_main_preview_tab_before_running(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._validate_filters_live = Mock(return_value=True)
        app._effective_filters = Mock(return_value=("assetmanifest", "", "", False, "a/"))
        app.except_filter_var = FakeValue("")
        app._current_preview_key = Mock(return_value=("preview-key",))
        app._settings_for_current_target = Mock(return_value=RuntimeSettings())
        app.notebook = Mock()
        app.preview_tab = object()
        app.preview_tree = Mock()
        app.preview_tree.get_children.return_value = ()
        app.preview_summary_var = FakeValue("")
        app._last_preview = object()
        app._last_preview_key = object()
        app._update_download_action_summary = Mock()
        app._run_in_background = Mock()

        KyoukaAssetExplorerApp._start_preview(app)

        app.notebook.select.assert_called_once_with(app.preview_tab)
        app._run_in_background.assert_called_once()

    def test_master_db_status_has_compact_visible_state_and_tooltip_details(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.master_db_status_var = FakeValue("")
        app.master_db_info_label = Mock()

        KyoukaAssetExplorerApp._set_master_db_status(
            app,
            "Ready · 10071800",
            "Validated database version 10071800 with 1,000 tables.",
        )

        self.assertEqual(
            app.master_db_info_label.configure.call_args.kwargs["text"],
            "Master DB: Ready · 10071800 ⓘ",
        )
        self.assertEqual(
            app.master_db_status_var.get(),
            "Validated database version 10071800 with 1,000 tables.",
        )


    def test_missing_master_db_disables_metadata_actions_but_shows_install_guidance(self) -> None:
        controls = [Mock(), Mock(), Mock()]
        app = object.__new__(KyoukaAssetExplorerApp)
        app._metadata_db_controls = controls
        app.metadata_db_notice_label = Mock()
        app.metadata_db_notice_var = FakeValue("")
        app.metadata_category_combo = Mock()
        app.metadata_query_entry = Mock()
        app.metadata_unit_combo = Mock()
        app.metadata_unit_var = FakeValue("Unit")
        app.metadata_count_var = FakeValue("")
        app.metadata_detail_text = Mock()

        KyoukaAssetExplorerApp._set_metadata_availability(app, False)

        for control in controls:
            control.configure.assert_called_with(state="disabled")
        app.metadata_category_combo.configure.assert_called_with(state="disabled")
        app.metadata_query_entry.configure.assert_called_with(state="disabled")
        app.metadata_unit_combo.configure.assert_called_with(state="disabled", values=())
        app.metadata_db_notice_label.grid.assert_called_once()
        self.assertIn("Master DB is not installed", app.metadata_db_notice_var.get())
        self.assertIn("indicator in the header", app.metadata_db_notice_var.get())
        self.assertIn("local Unity tools remain available", app.metadata_db_notice_var.get())

    def test_installed_master_db_hides_missing_notice_and_reenables_metadata(self) -> None:
        controls = [Mock(), Mock()]
        app = object.__new__(KyoukaAssetExplorerApp)
        app._metadata_db_controls = controls
        app.metadata_db_notice_label = Mock()
        app.metadata_db_notice_var = FakeValue("")
        app.metadata_category_combo = Mock()
        app.metadata_query_entry = Mock()

        KyoukaAssetExplorerApp._set_metadata_availability(app, True)

        for control in controls:
            control.configure.assert_called_with(state="normal")
        app.metadata_category_combo.configure.assert_called_with(state="readonly")
        app.metadata_query_entry.configure.assert_called_with(state="normal")
        app.metadata_db_notice_label.grid_remove.assert_called_once()

    def test_metadata_category_only_shows_skill_level_for_unit_skills(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.metadata_category_var = FakeValue("All metadata categories")
        app.metadata_skill_level_bar = Mock()

        KyoukaAssetExplorerApp._on_metadata_category_changed(app)
        app.metadata_skill_level_bar.grid_remove.assert_called_once()

        app.metadata_category_var.set("Unit skills")
        KyoukaAssetExplorerApp._on_metadata_category_changed(app)
        app.metadata_skill_level_bar.grid.assert_called_once()


    def test_specific_unit_category_shows_dynamic_unit_picker(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.metadata_category_var = FakeValue("Specific Unit (ID)")
        app.metadata_skill_level_bar = Mock()
        app.metadata_unit_combo = Mock()
        app.metadata_unit_label = Mock()
        app.metadata_query_label = Mock()
        app._refresh_metadata_unit_choices = Mock()

        KyoukaAssetExplorerApp._on_metadata_category_changed(app)

        app.metadata_unit_label.grid.assert_called_once()
        app.metadata_unit_combo.grid.assert_called_once()
        app.metadata_skill_level_bar.grid_remove.assert_called_once()
        app.metadata_query_label.configure.assert_called_once_with(
            text="Optional Japanese / English filter:"
        )
        app._refresh_metadata_unit_choices.assert_called_once_with()

    def test_empty_metadata_query_prompts_to_browse_selected_category(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.metadata_query_var = FakeValue("")
        app.metadata_category_var = FakeValue("Homescreen dialogue")
        app._require_master_db = Mock(return_value=True)
        app._run_in_background = Mock()

        with patch("src.gui.messagebox.askyesno", return_value=True) as ask:
            KyoukaAssetExplorerApp._start_metadata_search(app)

        ask.assert_called_once()
        self.assertIn("first 250", ask.call_args.args[1])
        app._run_in_background.assert_called_once()

    def test_cancelled_empty_metadata_browse_does_not_start_search(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.metadata_query_var = FakeValue("")
        app.metadata_category_var = FakeValue("All metadata categories")
        app._require_master_db = Mock(return_value=True)
        app._run_in_background = Mock()

        with patch("src.gui.messagebox.askyesno", return_value=False) as ask:
            KyoukaAssetExplorerApp._start_metadata_search(app)

        ask.assert_called_once()
        app._run_in_background.assert_not_called()

    def test_specific_unit_search_passes_selected_database_unit_id(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.metadata_query_var = FakeValue("")
        app.metadata_category_var = FakeValue("Specific Unit (ID)")
        app._require_master_db = Mock(return_value=True)
        app.metadata_unit_var = FakeValue("\u30d2\u30e8\u30ea / Hiyori  [100101]")
        app._metadata_units_by_label = {"\u30d2\u30e8\u30ea / Hiyori  [100101]": 100101}
        app._metadata_units_loading = False
        app._run_in_background = Mock()
        catalog = Mock()
        dm = SimpleNamespace(get_metadata_catalog=lambda: catalog)
        app._get_dataminer = Mock(return_value=dm)

        with patch("src.gui.messagebox.askyesno") as ask:
            KyoukaAssetExplorerApp._start_metadata_search(app)

        ask.assert_not_called()
        task = app._run_in_background.call_args.args[0]
        callbacks = SimpleNamespace(on_stage=Mock())
        task(callbacks, threading.Event())
        catalog.search.assert_called_once_with(
            "",
            category="Specific Unit (ID)",
            limit=250,
            skill_level=1,
            unit_id=100101,
            browse=False,
        )

    def test_metadata_queue_keeps_exact_path_and_hash_targets(self) -> None:
        from src.metadata_asset_links import MetadataAssetMatch

        first = MetadataAssetMatch(
            "assetmanifest", "same.unity3d", "asset_bundle", 100, "a/same.unity3d", "hash-a"
        )
        duplicate = MetadataAssetMatch(
            "assetmanifest", "same.unity3d", "asset_bundle", 100, "a/same.unity3d", "hash-a"
        )
        different_path = MetadataAssetMatch(
            "assetmanifest", "same.unity3d", "asset_bundle", 120, "b/same.unity3d", "hash-b"
        )
        app = object.__new__(KyoukaAssetExplorerApp)
        app._metadata_download_queue = []
        app.btn_download = Mock()
        app.btn_preview = Mock()
        app.notebook = Mock()
        app.download_tab = object()
        app.stage_var = FakeValue("")
        app._append_log = Mock()

        added = KyoukaAssetExplorerApp._queue_metadata_targets(
            app, [first, duplicate, different_path]
        )

        self.assertEqual(added, 2)
        self.assertEqual(len(app._metadata_download_queue), 2)
        self.assertEqual(
            {item.path for item in app._metadata_download_queue},
            {"a/same.unity3d", "b/same.unity3d"},
        )
        app.notebook.select.assert_called_once_with(app.download_tab)
        app.btn_download.configure.assert_called_with(text="Download Queue (2)")
        app.btn_preview.configure.assert_called_with(text="Preview Queue")
        self.assertEqual(app._queue_summary().source_badge, "From Metadata")

    def test_metadata_results_retain_truth_version_when_settings_change(self):
        app = object.__new__(KyoukaAssetExplorerApp)
        app._require_master_db = Mock(return_value=True)
        app.settings = RuntimeSettings(version=100)
        app.metadata_tree = Mock()
        app.metadata_tree.selection.return_value = ("0",)
        app._metadata_results = [object()]
        app._set_metadata_detail = Mock()
        app._run_in_background = Mock()
        app._get_dataminer = Mock()
        miner = app._get_dataminer.return_value
        miner.version = 100
        miner.find_cdn_asset_queries.return_value = []
        miner.find_indexed_unity_objects.return_value = []
        app._show_metadata_asset_matches = Mock()
        with patch("src.gui.build_metadata_search_plan") as plan:
            app._start_metadata_asset_search()
            run = app._run_in_background.call_args
            results = run.args[0](Mock(), threading.Event())
            app.settings.version = 101
            run.kwargs["on_done"](results)
            app._show_metadata_asset_matches.assert_called_once_with([], plan.return_value, [], 100)

    def test_queue_preview_version_warning_retry_and_cancel(self):
        from src.download_handoff import DownloadTabEvent, queue_target_key
        from src.metadata_asset_links import MetadataAssetMatch

        app = object.__new__(KyoukaAssetExplorerApp)
        app.settings = RuntimeSettings()
        app._busy = False
        app.notebook = Mock()
        app.preview_tab = object()
        app.download_tab = object()
        app.stage_var = FakeValue("")
        app.root = Mock()
        app.version_var = FakeValue("100")
        app.btn_preview = Mock()
        app.btn_download = Mock()
        app.preview_tree = Mock()
        app.preview_tree.get_children.return_value = ()
        app.preview_summary_var = FakeValue("")
        app.action_target_summary_var = FakeValue("")
        app.action_preview_summary_var = FakeValue("")
        app._append_log = Mock()
        app._run_in_background = Mock()
        app._on_pipeline_finished = Mock()
        app._get_dataminer = Mock()
        matches = [MetadataAssetMatch("manifest", f"file{i}", "asset_bundle", 10, f"a/file{i}")
                   for i in range(5)]
        app._queue_metadata_targets(matches[:1], source_truth_version=100)
        app._queue_metadata_targets(matches[1:], origin="explorer", source_truth_version=100)
        self.assertEqual(app._queue_summary().source_badge, "From Explorer & Metadata")
        app._dispatch_download_event(DownloadTabEvent("preset_highlighted", preset_kind="delta"))
        self.assertFalse(app._queue_active())
        self.assertEqual(app._queue_metadata_targets(matches, source_truth_version=100), 0)
        self.assertTrue(app._queue_active())
        app._start_preview()
        self.assertEqual(app.preview_tree.insert.call_count, 5)
        app.notebook.select.assert_called_with(app.preview_tab)
        app._render_download_workspace()
        self.assertIn("current", app.action_preview_summary_var.get())
        generation = app._preview_render_generation
        app._set_detected_truth_version(101)
        self.assertGreater(app._preview_render_generation, generation)
        self.assertIsNone(app._last_queue_preview_sig)
        self.assertTrue(app._queue_summary().truth_version_mismatch)
        with patch("src.gui.messagebox.showinfo"), patch("src.gui.simpledialog.askstring") as ask:
            app._save_current_preset()
            ask.assert_not_called()
        with patch("src.gui.messagebox.askyesno", return_value=False) as confirm:
            app._start_download()
            self.assertIn("TruthVersion 100", confirm.call_args.args[1])
            app._run_in_background.assert_not_called()
        with patch("src.gui.messagebox.askyesno", return_value=True):
            app._start_download()
            launch = app._run_in_background.call_args
            launch.args[0](Mock(), threading.Event())
            worker = app._get_dataminer.return_value.download_cdn_assets
            self.assertEqual(worker.call_args.args[0], matches)
            self.assertEqual(worker.call_args.kwargs["settings"].asset_content_profile, "all")
            launch.kwargs["on_done"](DatamineSummary(
                failed_converts=2, satisfied_target_keys=list(map(queue_target_key, matches[:3]))
            ))
            self.assertEqual(app._metadata_download_queue, matches[3:])
            app.btn_download.configure.assert_called_with(text="Download Queue (2)")
            app._start_download()
            app._run_in_background.call_args.kwargs["on_done"](DatamineSummary(cancelled=True))
            self.assertTrue(app._queue_active())
            self.assertEqual(app._metadata_download_queue, matches[3:])
            app.manifest_filter_var = FakeValue("story")
            app.bundle_filter_var = FakeValue("storydata")
            app.file_filter_var = app.except_filter_var = FakeValue("")
            app.literal_search_var = FakeValue(False)
            app.cdn_path_display_var = FakeValue("a/ — Unity AssetBundles")
            app.asset_content_profile_var = FakeValue("All")
            app._exact_target_requires_all_content = False
            app._start_download()
            app._run_in_background.call_args.kwargs["on_done"](DatamineSummary(downloaded=2))
            self.assertFalse(app._queue_active())
            self.assertEqual(app._metadata_download_queue, [])
            app.btn_download.configure.assert_called_with(text="Start Download")

    def test_invalid_filter_expands_on_action_only(self):
        for action in ("_start_preview", "_start_download"):
            app = object.__new__(KyoukaAssetExplorerApp)
            app.manifest_filter_var = FakeValue("[")
            app.bundle_filter_var = app.file_filter_var = app.except_filter_var = FakeValue("")
            app.literal_search_var = FakeValue(False)
            app.cdn_path_display_var = FakeValue("a/ — Unity AssetBundles")
            app.filter_status_label = Mock()
            app._run_in_background = Mock()
            self.assertFalse(app._validate_filters_live())
            self.assertFalse(hasattr(app, "_download_state"))
            with patch("src.gui.messagebox.showwarning"):
                getattr(app, action)()
            self.assertTrue(app._download_state.advanced_expanded)
            app._run_in_background.assert_not_called()

    def test_metadata_queue_identity_includes_hash(self) -> None:
        from src.metadata_asset_links import MetadataAssetMatch

        left = MetadataAssetMatch("m", "same.awb", "sound", 10, "audio/same.awb", "aaa")
        right = MetadataAssetMatch("m", "same.awb", "sound", 10, "audio/same.awb", "bbb")
        self.assertNotEqual(
            KyoukaAssetExplorerApp._metadata_match_identity(left),
            KyoukaAssetExplorerApp._metadata_match_identity(right),
        )


    def _delta_handoff(self):
        app = object.__new__(KyoukaAssetExplorerApp)
        app.settings = RuntimeSettings(
            download_mode="skip",
            asset_content_profile="images",
            skip_unindexed_content_bundles=False,
            enable_convert=True,
            convert_images=True,
            convert_text=False,
            convert_storydata=True,
            convert_spine=True,
            convert_audio=True,
            convert_video=True,
        )
        app.delta_include_media_var = FakeValue(True)
        dataminer = Mock()
        dataminer.download_cdn_assets.return_value = DatamineSummary()
        app._get_dataminer = Mock(return_value=dataminer)
        app._merge_download_summaries = KyoukaAssetExplorerApp._merge_download_summaries
        app._on_pipeline_finished = Mock()
        app._append_log = Mock()

        callbacks = SimpleNamespace(on_log=Mock())
        captured = {"log": callbacks.on_log}

        def run_task(task_fn, **kwargs):
            captured["initial_plan"] = kwargs["initial_plan"]
            captured["summary"] = task_fn(callbacks, threading.Event())
            captured["on_done"] = kwargs["on_done"]
            captured["show_log"] = kwargs["show_log"]

        app._run_in_background = run_task
        added_target = ManifestTarget(
            manifest_name="still2_assetmanifest",
            kind="asset_bundle",
            asset_name="still_100101.unity3d",
            cdn_path="a/still_100101.unity3d",
            local_path="a/still_100101.unity3d",
            content_hash="still-hash",
            size=128,
            reason="added",
        )
        changed_target = ManifestTarget(
            manifest_name="storydata2_assetmanifest",
            kind="asset_bundle",
            asset_name="storydata_1001001.unity3d",
            cdn_path="a/storydata_1001001.unity3d",
            local_path="a/storydata_1001001.unity3d",
            content_hash="story-hash",
            size=256,
            reason="changed",
        )
        return app, dataminer, added_target, changed_target, captured

    def test_delta_download_handoff_forwards_user_profile_conversions_and_authoritative_refresh(
        self,
    ) -> None:
        app, dataminer, added_target, changed_target, captured = self._delta_handoff()

        with patch("src.gui.resolve_delta_targets", return_value=2) as resolve_mock:
            app._download_delta_selection(SimpleNamespace(current_truth_version=123), [added_target, changed_target])

        resolve_mock.assert_called_once()
        self.assertEqual(dataminer.download_cdn_assets.call_count, 2)
        added_call_kwargs = dataminer.download_cdn_assets.call_args_list[0].kwargs
        changed_call_kwargs = dataminer.download_cdn_assets.call_args_list[1].kwargs

        # Added target uses user's chosen skip mode; changed target forces authoritative redownload.
        self.assertEqual(added_call_kwargs["settings"].download_mode, "skip")
        self.assertEqual(changed_call_kwargs["settings"].download_mode, "redownload")
        for call_kw in (added_call_kwargs, changed_call_kwargs):
            self.assertEqual(call_kw["content_profile"], "images")
            self.assertEqual(call_kw["settings"].asset_content_profile, "images")
            self.assertTrue(call_kw["settings"].enable_convert)
            self.assertTrue(call_kw["settings"].convert_images)
            self.assertFalse(call_kw["settings"].convert_text)
            self.assertTrue(call_kw["settings"].convert_storydata)
            self.assertTrue(call_kw["settings"].convert_spine)
            self.assertTrue(call_kw["settings"].convert_audio)
            self.assertTrue(call_kw["settings"].convert_video)
            self.assertFalse(call_kw["settings"].flatten_extracted_output)
            self.assertFalse(call_kw["settings"].prefix_extracted_filenames)

        # When Include A/V is unchecked, convert_audio / convert_video are gated off.
        dataminer.download_cdn_assets.reset_mock()
        app.delta_include_media_var.set(False)
        with patch("src.gui.resolve_delta_targets", return_value=1):
            app._download_delta_selection(SimpleNamespace(current_truth_version=123), [added_target])
        gated_kw = dataminer.download_cdn_assets.call_args.kwargs
        self.assertFalse(gated_kw["settings"].convert_audio)
        self.assertFalse(gated_kw["settings"].convert_video)
        self.assertEqual(captured["on_done"], app._on_pipeline_finished)
        self.assertTrue(captured["show_log"])

    def test_delta_omits_master_data_before_dispatch_and_telemetry(self) -> None:
        app, miner, added, changed, captured = self._delta_handoff()
        plan = SimpleNamespace(current_truth_version=123)
        stale = [
            replace(added, cdn_path="a/masterdata_master_0003.CDB"),
            replace(changed, local_path="a/masterdata_master_0004.cdb.sig"),
        ]
        app._download_delta_selection(plan, stale)
        app._append_log.assert_called_once()
        self.assertNotIn("initial_plan", captured)
        app._get_dataminer.assert_not_called()
        with patch("src.gui.resolve_delta_targets", return_value=2) as resolve:
            app._download_delta_selection(plan, [added, *stale, changed])
        resolve.assert_called_once_with(plan, [added, changed], successful=True)
        self.assertEqual(
            [call.args[0] for call in miner.download_cdn_assets.call_args_list],
            [[added.to_metadata_match()], [changed.to_metadata_match()]],
        )
        downloads, processing = captured["initial_plan"]
        self.assertEqual([size for _, size in downloads], [added.size, changed.size])
        self.assertEqual(processing, [key for key, _ in downloads])

    def test_delta_batch_two_failure_saves_only_proven_batch_one_progress(self) -> None:
        app, miner, added, changed, captured = self._delta_handoff()
        plan = SimpleNamespace(current_truth_version=123)
        filtered = replace(added, cdn_path="a/filtered.unity3d")
        unconfirmed = replace(added, cdn_path="a/unconfirmed.unity3d")
        selected = [added, filtered, unconfirmed, changed]
        first = DatamineSummary(
            satisfied_target_keys=[added.identity, filtered.identity],
            excluded_target_keys=[filtered.identity], content_filtered_bundles=1,
        )
        miner.download_cdn_assets.side_effect = [first, ValueError("manifest drift")]
        with patch("src.gui.resolve_delta_targets", return_value=1) as resolve:
            with self.assertRaisesRegex(ValueError, "manifest drift"):
                app._download_delta_selection(plan, selected)
        resolve.assert_called_once_with(plan, [added], successful=True)
        self.assertIn("Resolved 1", captured["log"].call_args.args[1])

        miner.download_cdn_assets.side_effect = [first, DatamineSummary(failed_downloads=1)]
        with patch("src.gui.resolve_delta_targets", return_value=1) as resolve:
            app._download_delta_selection(plan, selected)
        resolve.assert_called_once_with(plan, [added], successful=True)

        miner.download_cdn_assets.side_effect = [first, ValueError("manifest drift")]
        with patch("src.gui.resolve_delta_targets", side_effect=OSError("state locked")):
            with self.assertRaisesRegex(ValueError, "manifest drift"):
                app._download_delta_selection(plan, selected)

    def test_delta_incomplete_first_batch_stays_pending(self) -> None:
        for field in (
            "cancelled", "failed_downloads", "failed_converts",
            "content_scan_failures", "asset_inventory_failures",
        ):
            with self.subTest(field=field), patch("src.gui.resolve_delta_targets") as resolve:
                app, miner, added, changed, _ = self._delta_handoff()
                failure = {field: True if field == "cancelled" else 1}
                first = DatamineSummary(satisfied_target_keys=[added.identity], **failure)
                miner.download_cdn_assets.side_effect = [first, ValueError("manifest drift")]
                plan = SimpleNamespace(current_truth_version=123)
                if first.cancelled:
                    app._download_delta_selection(plan, [added, changed])
                    self.assertEqual(miner.download_cdn_assets.call_count, 1)
                else:
                    with self.assertRaisesRegex(ValueError, "manifest drift"):
                        app._download_delta_selection(plan, [added, changed])
                resolve.assert_not_called()

    def test_master_db_update_routes_failure_through_custom_error_handler(self) -> None:
        from src.dataminer import DatamineCallbacks

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            updater = Mock()
            updater.source_name = "Test provider"
            updater.ensure_latest.side_effect = RuntimeError("forced update failure")

            app = object.__new__(KyoukaAssetExplorerApp)
            app._busy = False
            app.settings = RuntimeSettings(output_dir=str(root))
            app._set_master_db_status = Mock()
            app._refresh_master_db_status = Mock()
            app._dm_lock = threading.Lock()
            app._dm = object()
            app._cancel_event = threading.Event()
            captured = {}

            callbacks = DatamineCallbacks(
                on_log=lambda *_args: None,
                on_stage=lambda *_args: None,
            )

            def run_task(task, **kwargs):
                captured.update(kwargs)
                try:
                    task(callbacks, app._cancel_event)
                except Exception as exc:
                    handler = kwargs.get("on_error")
                    if handler is None:
                        raise
                    handler(exc)

            app._run_in_background = run_task

            with (
                patch("src.gui.DatabaseUpdater.for_settings", return_value=updater),
                patch("src.gui.Dataminer.reset_database_cache") as reset_cache,
                patch("src.gui.messagebox.showerror") as show_error,
            ):
                KyoukaAssetExplorerApp._start_master_db_update(app)

            self.assertTrue(callable(captured.get("on_error")))
            updater.ensure_latest.assert_called_once()
            self.assertIsNone(app._dm)
            app._refresh_master_db_status.assert_called_once()
            self.assertEqual(reset_cache.call_count, 2)
            show_error.assert_called_once_with(
                "Master DB Check / Download Failed",
                "forced update failure",
            )

    def test_saved_preset_round_trip_restores_selected_cdn_path_in_gui(self) -> None:
        from src.preset_store import load_user_presets

        with tempfile.TemporaryDirectory() as temp_dir:
            preset_path = Path(temp_dir) / "presets.json"
            save_app = object.__new__(KyoukaAssetExplorerApp)
            save_app.root = object()
            save_app.settings = RuntimeSettings()
            save_app.asset_content_profile_options = {"All supported": "all"}
            save_app.asset_content_profile_var = FakeValue("All supported")
            save_app._cdn_path_filter_value = Mock(return_value="a/")
            save_app.manifest_filter_var = FakeValue("story")
            save_app.bundle_filter_var = FakeValue("storydata")
            save_app.file_filter_var = FakeValue("label_")
            save_app.except_filter_var = FakeValue("")
            save_app.literal_search_var = FakeValue(False)
            save_app.skip_unindexed_content_var = FakeValue(True)
            save_app.quick_mode_combo = Mock()
            save_app.quick_mode_combo.get.return_value = "skip — Skip existing"
            save_app.quick_enable_conv_var = FakeValue(True)
            save_app.quick_conv_img = FakeValue(False)
            save_app.quick_conv_text = FakeValue(True)
            save_app.quick_conv_story = FakeValue(True)
            save_app.quick_conv_spine = FakeValue(False)
            save_app.quick_conv_audio = FakeValue(False)
            save_app.quick_conv_video = FakeValue(False)
            save_app.delta_scope_var = FakeValue("All new / changed")
            save_app.delta_include_media_var = FakeValue(False)
            save_app.preset_tree = Mock()
            save_app.preset_tree.selection.return_value = ()
            save_app._preset_entries = []
            save_app._refresh_preset_entries = Mock()
            save_app._on_preset_selected = Mock()
            save_app._append_log = Mock()

            with (
                patch("src.gui.simpledialog.askstring", return_value="Asset text only"),
                patch("src.gui.messagebox.showinfo"),
                patch("src.preset_store.runtime_state_path", return_value=preset_path),
            ):
                KyoukaAssetExplorerApp._save_current_preset(save_app)

            loaded = load_user_presets(preset_path)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["cdn_path_filter"], "a/")

            apply_app = object.__new__(KyoukaAssetExplorerApp)
            apply_app._busy = False
            apply_app.settings = RuntimeSettings()
            apply_app.asset_content_profile_options = {}
            apply_app.asset_content_profile_var = FakeValue("All supported")
            apply_app.cdn_path_display_var = FakeValue("* — All CDN Paths")
            apply_app.manifest_filter_var = FakeValue("")
            apply_app.bundle_filter_var = FakeValue("")
            apply_app.file_filter_var = FakeValue("")
            apply_app.except_filter_var = FakeValue("")
            apply_app.literal_search_var = FakeValue(False)
            apply_app.skip_unindexed_content_var = FakeValue(False)
            apply_app.delta_scope_var = FakeValue("All new / changed")
            apply_app.delta_include_media_var = FakeValue(False)
            apply_app.quick_mode_combo = Mock()
            apply_app.quick_mode_combo.cget.return_value = ("skip — Skip existing",)
            apply_app.quick_enable_conv_var = FakeValue(False)
            apply_app.quick_conv_img = FakeValue(True)
            apply_app.quick_conv_text = FakeValue(True)
            apply_app.quick_conv_story = FakeValue(True)
            apply_app.quick_conv_spine = FakeValue(False)
            apply_app.quick_conv_audio = FakeValue(False)
            apply_app.quick_conv_video = FakeValue(False)
            apply_app.preset_desc_var = FakeValue("")
            apply_app.stage_var = FakeValue("")
            apply_app.preset_tree = Mock()
            apply_app._on_asset_content_profile_changed = Mock()
            apply_app._on_quick_mode_changed = Mock()
            apply_app._on_quick_conv_toggled = Mock()
            apply_app._validate_filters_live = Mock()
            apply_app._update_download_action_summary = Mock()
            apply_app._show_download_targets_tab = Mock()
            apply_app._append_log = Mock()

            KyoukaAssetExplorerApp._apply_saved_preset(apply_app, loaded[0])

            self.assertEqual(
                apply_app.cdn_path_display_var.get(),
                "a/ — Unity AssetBundles",
            )
            self.assertEqual(KyoukaAssetExplorerApp._cdn_path_filter_value(apply_app), "a/")


    def test_failed_queue_refresh_reports_recovery_error_without_crashing(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        from src.ui.failed_tab import FailedTab

        app._failed_tab_ui = object.__new__(FailedTab)
        app._failed_tab_ui.tree = Mock()
        app._failed_tab_ui.tree.get_children.return_value = ("old-row",)
        app._failed_tab_ui.count_var = FakeValue("")
        app._append_log = Mock()
        error = RuntimeError("Failed-task queue is unreadable; refusing to overwrite")

        with patch("src.gui.Dataminer.load_failed_records", side_effect=error):
            KyoukaAssetExplorerApp._refresh_failed_table(app)

        app._failed_tab_ui.tree.delete.assert_called_once_with("old-row")
        app._failed_tab_ui.tree.insert.assert_not_called()
        self.assertIn("recovery", app._failed_tab_ui.count_var.get().casefold())
        app._append_log.assert_called_once()
        self.assertEqual(app._append_log.call_args.args[0], "error")

    def test_retry_button_reports_corrupt_queue_and_does_not_start_worker(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._append_log = Mock()
        app._run_in_background = Mock()
        error = RuntimeError("Failed-task queue is unreadable; refusing to overwrite")

        with (
            patch("src.gui.Dataminer.load_failed_records", side_effect=error),
            patch("src.gui.messagebox.showerror") as showerror,
            patch("src.gui.messagebox.showinfo") as showinfo,
        ):
            KyoukaAssetExplorerApp._start_retry_failed(app)

        showerror.assert_called_once()
        showinfo.assert_not_called()
        app._append_log.assert_called_once()
        app._run_in_background.assert_not_called()



    def test_auto_version_event_replaces_miner_on_next_lookup_without_touching_worker(self):
        app = object.__new__(KyoukaAssetExplorerApp)
        app.settings = RuntimeSettings()
        app._dm_lock = threading.Lock()
        app._queue_ui_event = Mock()
        app._busy = True
        app._dm = active = SimpleNamespace(version=100, settings=object())
        app._startup_truth_version = 100
        app._last_preview = object()
        app._set_detected_truth_version(101)
        self.assertIsNone(app.settings.version)
        self.assertIsNone(app._last_preview)
        self.assertEqual(app._resolve_active_truth_version_int(), 101)
        self.assertEqual(active.version, 100)
        self.assertIsNot(active.settings, app.settings)
        app._busy = False
        app.version_var = Mock()
        with patch("src.gui.Dataminer", return_value=SimpleNamespace(version=101)) as constructor:
            fresh = app._get_dataminer()
            self.assertIsNot(fresh, active)
            self.assertIs(app._get_dataminer(), fresh)
            constructor.assert_called_once()
            self.assertEqual(constructor.call_args.kwargs["version"], 101)
            app.version_var.get.assert_not_called()
            app._queue_ui_event.assert_not_called()

    def test_version_event_respects_pinned_settings_and_preview(self):
        app = object.__new__(KyoukaAssetExplorerApp)
        app.settings = RuntimeSettings(version=100)
        app.version_var = FakeValue("100")
        app._dm_lock = threading.Lock()
        app._dm = pinned = SimpleNamespace(version=100)
        app._last_preview = preview = object()
        app._set_detected_truth_version(101)
        self.assertEqual(app.version_var.get(), "100")
        self.assertEqual(app.settings.version, 100)
        self.assertIs(app._get_dataminer(), pinned)
        self.assertIs(app._last_preview, preview)

    def test_legacy_user_presets_coexist_nondestructively_with_stage2_builtins(self) -> None:
        import json
        from src.preset_store import load_user_presets

        with tempfile.TemporaryDirectory() as temp_dir:
            preset_file = Path(temp_dir) / "user_presets.json"
            legacy_recipes = [
                {
                    "id": "legacy-icon-recipe",
                    "name": "My Icon Hunt",
                    "manifest_filter": r"^icon2_assetmanifest$",
                    "assetbundle_filter": r"^icon_unit_plate_1036",
                    "file_filter": "",
                    "cdn_path_filter": "a/",
                },
                {
                    "id": "legacy-room-recipe",
                    "name": "My Guildhouse",
                    "manifest_filter": r"^room2_assetmanifest$",
                    "assetbundle_filter": r"^roomitem_",
                    "file_filter": "",
                    "cdn_path_filter": "a/",
                },
            ]
            preset_file.write_text(json.dumps(legacy_recipes), encoding="utf-8")

            loaded = load_user_presets(preset_file)
            self.assertEqual([item["id"] for item in loaded], ["legacy-icon-recipe", "legacy-room-recipe"])

            app = object.__new__(KyoukaAssetExplorerApp)
            with patch("src.gui.load_user_presets", return_value=loaded):
                KyoukaAssetExplorerApp._refresh_preset_entries(app)

            self.assertEqual(len(app._preset_entries), 1 + len(PRESETS) + len(loaded))
            self.assertEqual(app._preset_entries[0]["preset_type"], "delta")
            self.assertEqual(app._preset_entries[1].get("target_family"), "cdb")
            self.assertEqual(app._preset_entries[len(PRESETS)]["manifest_filter"], "__CUSTOM__")
            saved_tail = app._preset_entries[-2:]
            self.assertEqual([entry["name"] for entry in saved_tail], ["My Icon Hunt", "My Guildhouse"])
            self.assertTrue(all(entry["preset_type"] == "custom" for entry in saved_tail))


if __name__ == "__main__":
    unittest.main()
