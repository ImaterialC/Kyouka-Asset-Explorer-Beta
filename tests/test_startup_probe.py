from __future__ import annotations

import queue
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src import version_finder as vf
from src.config import Config, RuntimeSettings
from src.gui import KyoukaAssetExplorerApp, _StartupProbe


class StartupProbeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "versions.json"
        self.enterContext(patch.object(vf, "runtime_state_path", return_value=self.cache))
        self.enterContext(patch.dict(vf._published, clear=True))
        app = self.app = object.__new__(KyoukaAssetExplorerApp)
        app.settings = RuntimeSettings()
        app.root = Mock()
        self.idle = []
        app.root.after_idle.side_effect = self.idle.append
        app._ui_control_queue = queue.SimpleQueue()
        app._cancel_event = threading.Event()
        app._dm_lock = threading.Lock()
        app._automatic_thread = app._automatic_probe = app._pending_probe = None
        app._startup_truth_version = app._dm = app._delta_review = None
        app._closing = app._busy = app._refresh_requested = app._adoption_scheduled = False
        app._version_generation = app._version_guard_depth = 0
        app._run_token = 42
        app.version_var = Mock()
        app.version_status_var = Mock()
        app.stage_var = Mock()
        app.progress_bar = Mock()
        app._append_log = Mock()
        app._invalidate_download_preview = Mock()
        app._render_download_workspace = Mock()
        app._initialize_version_header()

    def ready(self, version=200):
        app = self.app
        probe = _StartupProbe(app._version_generation, Config.host, vf._issue_sequence(Config.host))
        probe.result = vf._VersionResult(Config.host, probe.sequence, version, "endpoint")
        app._automatic_probe = probe
        return probe

    def drain(self):
        self.app._handle_ui_event(*self.app._ui_control_queue.get(timeout=2))

    def test_cold_takeover_never_joins_stalled_request(self):
        app = self.app
        started = threading.Event()
        release = threading.Event()

        def blocked(*args, **kwargs):
            started.set()
            release.wait(10)
            return 999

        with patch.object(vf, "find_version_fallback", side_effect=blocked):
            app._start_automatic_probe()
            thread = app._automatic_thread
            self.addCleanup(thread.join, 2)
            self.addCleanup(release.set)
            self.assertTrue(started.wait(2))
            self.assertTrue(thread.daemon)
            self.assertFalse(app._busy)
            self.assertEqual(app._run_token, 42)
            app.stage_var.set.assert_not_called()
            app.progress_bar.configure.assert_not_called()
            app._start_automatic_probe()
            self.assertIs(thread, app._automatic_thread)
            app._busy = True
            with (
                patch.object(vf, "find_version_fallback", return_value=200),
                patch.object(vf, "find_version", return_value=200),
                patch("src.gui.Dataminer", return_value=SimpleNamespace(version=200)),
            ):
                self.assertEqual(app._get_dataminer(None, app._cancel_event).version, 200)
            self.assertTrue(app._automatic_probe.cancel.is_set())
            self.assertFalse(app._cancel_event.is_set())
            self.drain()
            self.assertEqual(app._effective_truth_version(), 200)
            release.set()
            thread.join(2)
            self.drain()
            self.assertEqual(vf.get_cached_version(Config.host), 200)

    def test_completed_probe_claimed_once_and_cancelled_result_discarded(self):
        app = self.app
        probe = self.ready()
        app._busy = True
        app._handle_ui_event("startup_probe", probe)
        with patch.object(vf, "_discover_version") as discover, patch("src.gui.Dataminer") as miner:
            app._get_dataminer(None, app._cancel_event)
            self.assertEqual(miner.call_args.kwargs["version"], 200)
            discover.assert_not_called()
        app._cancel_event.set()
        self.drain()
        app._busy = False
        app._try_adopt_probe()
        self.assertIsNone(app._effective_truth_version())
        self.assertFalse(self.cache.exists())

    def test_warm_worker_uses_cache_and_callback_chain_defers_publication(self):
        app = self.app
        app._startup_truth_version = 100
        app._busy = True
        probe = self.ready()
        with patch("src.gui.Dataminer") as miner:
            app._get_dataminer()
            self.assertEqual(miner.call_args.kwargs["version"], 100)
        self.assertFalse(probe.cancel.is_set())
        app._set_busy = lambda busy: setattr(app, "_busy", busy)

        def continuation(_):
            app._handle_ui_event("startup_probe", probe)
            self.assertEqual(app._effective_truth_version(), 100)
            app._busy = True

        app._handle_ui_event("done", (continuation, None))
        self.assertFalse(self.idle)
        self.assertFalse(self.cache.exists())
        with self.assertRaisesRegex(ValueError, "callback"):
            app._handle_ui_event("done", (Mock(side_effect=ValueError("callback")), None))
        app._busy = True
        self.idle.pop()()
        self.assertFalse(self.cache.exists())
        app._handle_ui_event("done", (None, None))
        self.idle.pop()()
        self.assertEqual(app._effective_truth_version(), 200)
        self.assertEqual(vf.get_cached_version(Config.host), 200)
        app._invalidate_download_preview.assert_called_once()

    def test_delta_review_and_nested_confirmation_guard(self):
        app = self.app
        app._startup_truth_version = 100
        win = Mock()
        app._track_delta_review(win)
        release = win.bind.call_args.args[1]
        app._handle_ui_event("startup_probe", self.ready())
        self.assertFalse(self.cache.exists())
        with app._guard_version():
            release(SimpleNamespace(widget=win))
            self.assertFalse(self.idle)
            self.assertEqual(app._effective_truth_version(), 100)
        self.idle.pop()()
        self.assertEqual(app._effective_truth_version(), 200)
        with patch("src.gui.messagebox.showwarning"):
            self.assertFalse(app._review_is_current(100))

    def test_superseded_pin_and_reset_coalesce(self):
        app = self.app
        probe = self.ready()
        for name in ("_sync_settings_to_widgets", "_refresh_tool_badges", "_refresh_master_db_status",
                     "_invalidate_explorer_alias_cache", "_clear_raw_consent"):
            setattr(app, name, Mock())
        with patch("src.gui.Dataminer.reset_database_cache"):
            app._apply_saved_settings(RuntimeSettings(version=123))
            self.assertTrue(probe.cancel.is_set())
            self.assertEqual(app._effective_truth_version(), 123)
            app._apply_saved_settings(RuntimeSettings())
        self.idle.pop()()
        app._start_automatic_probe()
        self.assertTrue(app._refresh_requested)
        with patch.object(app, "_start_automatic_probe") as refresh:
            app._handle_ui_event("startup_probe", probe)
            refresh.assert_called_once()
        self.assertFalse(self.cache.exists())
        self.assertIsNone(app._effective_truth_version())

    def test_cancelled_automatic_result_cannot_be_reclaimed(self):
        app = self.app
        probe = self.ready(999)
        probe.cancel.set()
        fresh = vf._VersionResult(Config.host, 2, 300, "endpoint")
        with patch.object(vf, "_discover_version", return_value=fresh), patch("src.gui.Dataminer") as miner:
            app._get_dataminer(None, app._cancel_event)
            self.assertEqual(miner.call_args.kwargs["version"], 300)

    def test_cold_quick_download_keeps_actual_preview_version(self):
        from src.dataminer import DataminePreview
        app = self.app
        app._validate_filters_live = Mock(return_value=True)
        app._effective_filters = Mock(return_value=("manifest", "", "", False, "a/"))
        app._effective_except_filter = Mock(return_value="")
        app._settings_for_current_target = Mock(return_value=app.settings)
        app._current_preview_key = Mock(return_value=("scope", None))
        app._update_download_action_summary = Mock()
        app._populate_preview_tree = Mock()
        app._run_in_background = Mock()
        app._get_dataminer = Mock()
        app._queue_active = Mock(return_value=False)
        app._active_capability_profile = Mock()
        app.notebook = app.preview_tab = app.preview_summary_var = app.progress_pct_var = Mock()
        app.preview_tree = Mock()
        app.preview_tree.get_children.return_value = ()
        app._start_preview(confirm_download=True)
        preview = DataminePreview(request_key=("miner", 200), bundles=[SimpleNamespace(size=1)])
        app._startup_truth_version = 300
        app._current_preview_key.return_value = ("scope", 300)
        with patch("src.gui.messagebox.askyesno", return_value=True), patch("src.gui._preview_display_rows", return_value=[]):
            app._run_in_background.call_args.kwargs["on_done"](preview)
        self.assertEqual(app._last_preview_key, ("scope", 200))
        app._run_in_background.call_args.args[0](Mock(), threading.Event())
        self.assertEqual(app._get_dataminer.call_args.kwargs["reviewed_version"], 200)
        self.assertIs(app._get_dataminer.return_value.datamine.call_args.kwargs["preview"], preview)

    def test_unconfirmed_resolved_preview_survives_summary(self):
        from src.dataminer import DataminePreview
        from src.preset_capabilities import PresetCapabilityKind, capability_profile_for_kind

        app = self.app
        app._invalidate_download_preview = Mock()
        app._queue_active = Mock(return_value=False)
        app._active_capability_profile = Mock(return_value=capability_profile_for_kind(
            PresetCapabilityKind.ASSET_BUNDLE
        ))
        app._effective_filters = Mock(return_value=("manifest", "", "", False, "a/"))
        app._effective_except_filter = Mock(return_value="")
        app._settings_for_current_target = Mock(return_value=app.settings)
        app._exact_target_requires_all_content = False
        app._run_in_background = Mock()
        app._populate_preview_tree = Mock()
        app.filter_status_label = Mock()
        app.asset_content_profile_var = Mock()
        app.asset_content_profile_var.get.return_value = "all bundle content"
        app.notebook = app.preview_tab = app.preview_summary_var = app.progress_pct_var = Mock()
        app.action_target_summary_var = app.action_preview_summary_var = Mock()
        app.preview_tree = Mock()
        app.preview_tree.get_children.return_value = ()
        preview = DataminePreview(request_key=("miner", 10068510), bundles=[SimpleNamespace(size=1)])

        for handoff in (10068510, None):
            with self.subTest(handoff=handoff):
                app._handoff_version = handoff
                app.preview_tree.reset_mock()
                app.preview_tree.get_children.return_value = ()
                app._effective_filters.return_value = ("manifest", "", "", False, "a/")
                app._startup_truth_version = None
                app._start_preview()
                app.preview_tree.delete.reset_mock()
                app.preview_tree.get_children.return_value = ("row",)
                with patch("src.gui._preview_display_rows", return_value=[("row",)]):
                    app._run_in_background.call_args.kwargs["on_done"](preview)
                self.assertEqual(app._last_preview_key[-1], 10068510)
                app.preview_tree.delete.assert_not_called()
                self.assertIn("Preview: 1 files", app.action_preview_summary_var.set.call_args.args[0])
                self.assertIsNone(app._effective_truth_version())
                self.assertIsNone(app.settings.version)
                self.assertFalse(self.cache.exists())

                app._effective_filters.return_value = ("changed", "", "", False, "a/")
                app._update_download_action_summary()
                app.preview_tree.delete.assert_called_once_with("row")
                app.preview_tree.delete.reset_mock()
                app._effective_filters.return_value = ("manifest", "", "", False, "a/")
                app._startup_truth_version = 10071810
                app._update_download_action_summary()
                app.preview_tree.delete.assert_called_once_with("row")

    def test_manual_pin_and_foreground_cancellation(self):
        app = self.app
        app.settings.version = 123
        app._initialize_version_header()
        app._start_automatic_probe()
        self.assertIsNone(app._automatic_probe)
        app._run_in_background = Mock()
        app._start_version_detection()
        result = vf._VersionResult(Config.host, 1, 300, "endpoint")
        app._run_in_background.call_args.kwargs["on_done"](result)
        app.version_status_var.set.assert_called_with("(Pinned · Latest 300)")
        self.assertEqual(app._effective_truth_version(), 123)
        self.assertFalse(self.cache.exists())
        app.settings.version = None
        app._startup_truth_version = 100
        app._start_version_detection()
        app._cancel_event.set()
        app._run_in_background.call_args.kwargs["on_done"](result)
        self.assertEqual(app._effective_truth_version(), 100)
        self.assertFalse(self.cache.exists())

    def test_start_failure_and_offline_cache_are_non_modal(self):
        app = self.app
        with patch("src.gui.threading.Thread.start", side_effect=RuntimeError("start")):
            app._start_automatic_probe()
        self.assertFalse(vf._AUTOMATIC_SLOT.locked())
        app.version_status_var.set.assert_called_with("(Check failed · Retry)")
        app._startup_truth_version = 100
        app._accept_version(vf._VersionResult(Config.host, 1, 100, "cache"), threading.Event())
        app.version_status_var.set.assert_called_with("(Cached · Check failed)")
        app._invalidate_download_preview.assert_not_called()

    def test_tray_then_committed_exit_ignores_late_result(self):
        app = self.app
        probe = self.ready()
        app.settings.minimize_to_tray_on_close = True
        app._minimize_to_tray = Mock()
        app._on_close()
        app._minimize_to_tray.assert_called_once()
        self.assertFalse(probe.cancel.is_set())
        app._on_close(force_quit=True)
        self.assertTrue(probe.cancel.is_set())
        app._handle_ui_event("startup_probe", probe)
        self.assertFalse(self.cache.exists())
        app.root.destroy.assert_called_once()

    def test_stalled_automatic_manifest_does_not_hold_interpreter(self):
        code = """
import queue, threading
from unittest.mock import Mock
from src import version_finder as vf
from src.config import RuntimeSettings
from src.gui import KyoukaAssetExplorerApp
app = object.__new__(KyoukaAssetExplorerApp)
app._closing = app._busy = False
app.settings = RuntimeSettings()
app._automatic_probe = None
app.root = app.version_status_var = Mock()
app._ui_control_queue = queue.SimpleQueue()
started = threading.Event()
def stall(*args, **kwargs):
    print('STALLED', flush=True)
    started.set()
    threading.Event().wait()
vf.get_cached_version = lambda host: None
vf.find_version_fallback = lambda *a, **kw: 100
vf.requests.Session.head = stall
app._start_automatic_probe()
assert started.wait(2)
app._on_close(force_quit=True)
assert app._automatic_probe.cancel.is_set()
"""
        child = subprocess.run([sys.executable, "-c", code], capture_output=True,
                               cwd=Path(__file__).resolve().parents[1], text=True, timeout=5)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertIn("STALLED", child.stdout)

    def test_foreground_10_workers_blocks_gui_automatic_probe_without_exceeding_budget(self):
        app = self.app
        probe_lock = threading.Lock()
        in_flight = 0
        max_in_flight = 0
        all_ten = threading.Event()
        release_fg = threading.Event()

        def blocking_probe(_session, _url, _timeout=8.0, cancel_event=None):
            nonlocal in_flight, max_in_flight
            with probe_lock:
                in_flight += 1
                max_in_flight = max(max_in_flight, in_flight)
                if in_flight == 10:
                    all_ten.set()
            try:
                release_fg.wait(5)
                return False
            finally:
                with probe_lock:
                    in_flight -= 1

        fg_thread = threading.Thread(
            target=lambda: vf.find_version(Config.host, 100, max_rounds=1),
            daemon=True,
        )
        with patch.object(vf, "_probe_url", side_effect=blocking_probe):
            fg_thread.start()
            self.addCleanup(release_fg.set)
            self.addCleanup(fg_thread.join, 2)
            self.assertTrue(all_ten.wait(2))

            app._start_automatic_probe()
            self.assertIsNone(app._automatic_probe)
            self.assertFalse(vf._AUTOMATIC_SLOT.locked())
            app.version_status_var.set.assert_called_with("(Check failed · Retry)")
            self.assertEqual(max_in_flight, 10)

            release_fg.set()
            fg_thread.join(2)

    def test_manifest_provenance_builtin_fallback_never_promotes_and_blocks_stale_continuations(self):
        import json

        app = self.app
        app._loaded_manifests = []
        app._loaded_manifests_version = None
        app._manifests_tab_ui = Mock()
        app._manifests_tab_ui.get_selected_indices.return_value = ()
        app.progress_pct_var = Mock()
        app._run_in_background = Mock()
        app._set_busy = lambda busy: setattr(app, "_busy", busy)

        fake_manifest = SimpleNamespace(name="storydata_assetmanifest", size=128, version=10068510)
        fake_manifest.get_files = lambda _q="": [
            SimpleNamespace(name="storydata_1001.unity3d", raw_path="a/storydata_1001.unity3d", size=10)
        ]

        class FakeMiner:
            def __init__(self, *, version, **_kwargs):
                self.version = version

            def list_available_manifests(self, **_kwargs):
                return [fake_manifest]

            def get_manifests(self, *_args, **_kwargs):
                return [fake_manifest]

            def datamine(self, **_kwargs):
                return SimpleNamespace()

        with (
            patch.object(vf, "find_version_fallback", side_effect=RuntimeError("offline")),
            patch.object(vf, "find_version", return_value=10068510),
            patch("src.gui.Dataminer", side_effect=lambda **kw: FakeMiner(**kw)),
        ):
            app._start_load_manifests(force_refresh=False)
            task_fn = app._run_in_background.call_args.args[0]
            on_done = app._run_in_background.call_args.kwargs["on_done"]
            resolved_version, manifests = task_fn(Mock(), app._cancel_event)
            self.assertEqual(resolved_version, 10068510)
            self.assertEqual(manifests, [fake_manifest])

        # Drain foreground_version (builtin) then done on Tk.
        self.drain()
        on_done((resolved_version, manifests))

        self.assertEqual(app._loaded_manifests_version, 10068510)
        self.assertIsNone(app._effective_truth_version())
        self.assertIsNone(app.settings.version)
        self.assertFalse(self.cache.exists())

        # Select manifest and bind _inspect_selected_manifest to 10068510 even though header is None.
        # Reset cached _dm to prove _inspect_selected_manifest passes reviewed_version=10068510 directly
        # without re-running discovery or reading the None header.
        app._dm = None
        app._manifests_tab_ui.get_selected_indices.return_value = (0,)
        app._run_in_background.reset_mock()
        with (
            patch.object(vf, "_discover_version", side_effect=AssertionError("must not re-discover")),
            patch("src.gui.Dataminer", side_effect=lambda **kw: FakeMiner(**kw)) as miner_cls,
        ):
            app._inspect_selected_manifest()
            inspect_task = app._run_in_background.call_args.args[0]
            inspect_done = app._run_in_background.call_args.kwargs["on_done"]
            inspect_ver, inspect_files = inspect_task(Mock(), app._cancel_event)
            self.assertEqual(inspect_ver, 10068510)
            self.assertEqual(miner_cls.call_args.kwargs["version"], 10068510)

        # Open Inspect Manifest dialog while header is still unconfirmed (None).
        created_wins: list[Mock] = []
        created_trees: list[Mock] = []

        def fake_toplevel(_root):
            win = Mock()
            created_wins.append(win)
            return win

        def fake_treeview(*_args, **_kwargs):
            tree = Mock()
            tree.get_children.return_value = ()
            tree.identify_row.return_value = "0"
            created_trees.append(tree)
            return tree

        with (
            patch("src.ui.manifest_inspect_dialog.tk.Toplevel", side_effect=fake_toplevel),
            patch("src.ui.manifest_inspect_dialog.tk.StringVar", return_value=Mock(get=lambda: "")),
            patch("src.ui.manifest_inspect_dialog.ttk.Frame", return_value=Mock()),
            patch("src.ui.manifest_inspect_dialog.ttk.Label", return_value=Mock()),
            patch("src.ui.manifest_inspect_dialog.ttk.Entry", return_value=Mock()),
            patch("src.ui.manifest_inspect_dialog.ttk.Button", return_value=Mock()),
            patch("src.ui.manifest_inspect_dialog.ttk.Treeview", side_effect=fake_treeview),
            patch("src.ui.manifest_inspect_dialog.ttk.Scrollbar", return_value=Mock()),
        ):
            inspect_done((inspect_ver, inspect_files))

        # Bind double-click callback on tree and test competing newer cache publication (200).
        double_click_cb = next(
            call.args[1] for call in created_trees[0].bind.call_args_list if call.args[0] == "<Double-1>"
        )
        self.cache.write_text(json.dumps({Config.host.value: 200}), encoding="utf-8")
        app._accept_version(vf._VersionResult(Config.host, vf._issue_sequence(Config.host), 150, "endpoint"), threading.Event())
        self.assertEqual(app._effective_truth_version(), 200)

        with (
            patch("src.gui.messagebox.showwarning") as warn_box,
            patch.object(app, "_apply_exact_download_target") as apply_target,
        ):
            res = double_click_cb(SimpleNamespace(y=5))
            self.assertEqual(res, "break")
            warn_box.assert_called_once()
            self.assertIn("10068510", warn_box.call_args.args[1])
            apply_target.assert_not_called()

    def test_competing_newer_cache_blocks_stale_manifest_continuations_and_keeps_builtin_offline_flow(self):
        import json

        app = self.app
        app._loaded_manifests = []
        app._loaded_manifests_version = None
        app._manifests_tab_ui = Mock()
        app._manifests_tab_ui.get_selected_indices.return_value = ()
        app.progress_pct_var = Mock()
        app._run_in_background = Mock()
        app.literal_search_var = Mock()
        app.manifest_filter_var = Mock()
        app.bundle_filter_var = Mock()
        app.file_filter_var = Mock()
        app.preset_desc_var = Mock()
        app.cdn_path_display_var = Mock(get=lambda: "* — All CDN Paths")
        app.notebook = Mock()
        app.download_tab = object()
        app._render_download_workspace = Mock()
        app._show_download_targets_tab = Mock()
        app._clear_preset_selection = Mock()
        app._set_cdn_path_filter_value = Mock()
        app._clear_raw_consent = Mock()
        app._active_capability_profile = Mock(return_value=SimpleNamespace(kind="asset_bundle", panel_mode="standard", allowed_conversion_fields=()))
        app._validate_filters_live = Mock(return_value=True)
        app._effective_filters = Mock(return_value=("^storydata_assetmanifest$", "", "", False, "a/"))
        app._effective_except_filter = Mock(return_value="")
        app._settings_for_current_target = Mock(return_value=app.settings)
        app._current_preview_key = Mock(return_value=("k", None))
        app._queue_active = Mock(return_value=False)
        app.preview_tree = Mock()
        app.preview_tree.get_children.return_value = ()
        app.preview_tab = object()
        app.preview_summary_var = Mock()
        app._update_download_action_summary = Mock()

        # Case A: Competing newer cache publication (200) beats foreground manifest load (150).
        manifest_150 = SimpleNamespace(name="storydata_assetmanifest", size=128, version=150)

        class FakeMiner150:
            def __init__(self, *, version, **_kwargs):
                self.version = version

            def list_available_manifests(self, **_kwargs):
                return [manifest_150]

        with (
            patch.object(vf, "find_version_fallback", return_value=150),
            patch.object(vf, "find_version", return_value=150),
            patch("src.gui.Dataminer", side_effect=lambda **kw: FakeMiner150(**kw)),
        ):
            app._start_load_manifests(force_refresh=False)
            task_fn = app._run_in_background.call_args.args[0]
            on_done = app._run_in_background.call_args.kwargs["on_done"]
            resolved_version, manifests = task_fn(Mock(), app._cancel_event)
            self.assertEqual(resolved_version, 150)

        # Competing writer publishes 200 to versions.json before Tk drains foreground_version.
        self.cache.write_text(json.dumps({Config.host.value: 200}), encoding="utf-8")
        self.drain()
        self.assertEqual(app._effective_truth_version(), 200)
        on_done((resolved_version, manifests))
        self.assertEqual(app._loaded_manifests_version, 150)
        self.assertEqual(app._effective_truth_version(), 200)

        app._manifests_tab_ui.get_selected_indices.return_value = (0,)
        with patch("src.gui.messagebox.showwarning") as warn_box:
            app._send_manifest_to_download_tab()
            warn_box.assert_called_once()
            self.assertIn("150", warn_box.call_args.args[1])

        with (
            patch("src.gui.messagebox.showwarning") as warn_box,
            patch("src.gui.messagebox.askyesno") as ask_box,
        ):
            app._download_selected_manifests()
            warn_box.assert_called_once()
            self.assertIn("150", warn_box.call_args.args[1])
            ask_box.assert_not_called()

        # Case B: Unverified builtin fallback (10068510) remains unconfirmed/unpinned through handoff & download.
        app._startup_truth_version = None
        app.settings.version = None
        self.cache.unlink(missing_ok=True)
        manifest_builtin = SimpleNamespace(name="storydata_assetmanifest", size=128, version=10068510)
        app._loaded_manifests = [manifest_builtin]
        app._loaded_manifests_version = 10068510
        app._send_manifest_to_download_tab()
        self.assertEqual(app._handoff_version, 10068510)
        self.assertIsNone(app._effective_truth_version())
        self.assertFalse(self.cache.exists())

        app._run_in_background.reset_mock()
        with patch("src.gui.Dataminer") as miner_cls:
            app._start_download()
            dl_task = app._run_in_background.call_args.args[0]
            dl_task(Mock(), app._cancel_event)
            self.assertEqual(miner_cls.call_args.kwargs["version"], 10068510)
        self.assertIsNone(app._effective_truth_version())
        self.assertFalse(self.cache.exists())
