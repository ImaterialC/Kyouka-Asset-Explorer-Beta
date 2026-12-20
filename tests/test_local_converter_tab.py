"""Characterization tests for the offline Converter tab (M-09 PR 2)."""
from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch

from src.config import DownloadMode, RuntimeSettings
from src.dataminer import DatamineSummary
from src.gui import KyoukaAssetExplorerApp


def _walk_widgets(root: tk.Misc) -> list[tk.Misc]:
    found: list[tk.Misc] = []
    stack = list(root.winfo_children())
    while stack:
        widget = stack.pop(0)
        found.append(widget)
        try:
            stack.extend(widget.winfo_children())
        except tk.TclError:
            pass
    return found


def _find_converter_controls(tab: tk.Misc) -> dict[str, tk.Misc]:
    widgets = _walk_widgets(tab)
    by_text: dict[str, tk.Misc] = {}
    listbox: tk.Listbox | None = None
    entry: ttk.Entry | None = None
    for widget in widgets:
        if isinstance(widget, tk.Listbox):
            listbox = widget
        elif isinstance(widget, ttk.Entry):
            entry = widget
        elif isinstance(widget, (ttk.Button, ttk.Checkbutton)):
            by_text[str(widget.cget("text"))] = widget
    assert listbox is not None
    assert entry is not None
    return {
        "tab": tab,
        "listbox": listbox,
        "filter_entry": entry,
        "btn_add_files": by_text["Add Files..."],
        "btn_add_folder": by_text["Add Folder..."],
        "btn_clear": by_text["Clear List"],
        "overwrite": by_text["Overwrite existing converted files"],
        "img": by_text["Images (.png/.webp)"],
        "story": by_text["Storydata (.json)"],
        "text": by_text["TextAssets (.txt)"],
        "spine": by_text["Spine (.cysp)"],
        "audio": by_text["Audio (.awb -> .wav)"],
        "video": by_text["Video (.usm -> .mp4)"],
        "btn_run": by_text["Start Offline Conversion"],
    }


def _get_var_value(root: tk.Tk, widget: tk.Misc, option: str) -> object:
    var_name = str(widget.cget(option))
    return root.getvar(var_name)


def _set_var_value(root: tk.Tk, widget: tk.Misc, option: str, value: object) -> None:
    var_name = str(widget.cget(option))
    root.setvar(var_name, value)


def _pump_control_queue(app: KyoukaAssetExplorerApp, timeout: float = 5.0) -> None:
    worker = getattr(app, "_worker_thread", None)
    if worker is not None:
        worker.join(timeout=timeout)
        if worker.is_alive():
            raise AssertionError("Background converter worker did not finish in time")
    while True:
        try:
            kind, payload = app._ui_control_queue.get_nowait()
        except queue.Empty:
            break
        app._handle_ui_event(kind, payload)


class LocalConverterTabCharacterizationTests(unittest.TestCase):
    def _make_app(self) -> tuple[tk.Tk, KyoukaAssetExplorerApp, dict[str, tk.Misc]]:
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable: {exc}")
        root.withdraw()
        self.addCleanup(root.destroy)

        app = object.__new__(KyoukaAssetExplorerApp)
        app.root = root
        app.settings = RuntimeSettings(enable_convert=False, download_mode=DownloadMode.SKIP.value)
        app._busy = False
        app._closing = False
        app._close_when_idle = False
        app._in_tray = False
        app._cancel_event = threading.Event()
        app._ui_queue = queue.Queue(maxsize=100)
        app._ui_control_queue = queue.SimpleQueue()
        app._run_token = 0
        app._dropped_ui_events = 0
        app._busy_widget_states = []
        app._explicit_widget_tooltips = {}
        app._telemetry_footer = None
        app._worker_thread = None

        app.notebook = ttk.Notebook(root)
        app.notebook.pack(fill="both", expand=True)
        app.log_tab = ttk.Frame(app.notebook)
        app.log_text = tk.Text(app.log_tab)
        app.log_text.pack()
        app.notebook.add(app.log_tab, text="Log")
        app.btn_cancel = ttk.Button(root, text="Cancel", state="disabled")
        app.btn_cancel.pack()
        app.progress_bar = ttk.Progressbar(root)
        app.progress_pct_var = tk.StringVar(value="")
        app.stats_var = tk.StringVar(value="")
        app.stage_var = tk.StringVar(value="")

        app._clear_raw_consent = Mock()
        app._refresh_failed_table = Mock()
        app._show_completion_dialog = Mock()
        app._append_log = Mock()
        app._is_window_minimized = lambda: False
        app._guard_version = nullcontext

        app._build_tab_local_converter()
        converter_tab = None
        for tab_id in app.notebook.tabs():
            if app.notebook.tab(tab_id, "text") == "Converter":
                converter_tab = root.nametowidget(tab_id)
                break
        self.assertIsNotNone(converter_tab)
        controls = _find_converter_controls(converter_tab)
        return root, app, controls

    def test_defaults_and_empty_submit_shows_info_without_dispatch(self) -> None:
        root, app, c = self._make_app()
        self.assertEqual(str(_get_var_value(root, c["filter_entry"], "textvariable")), "")
        self.assertFalse(bool(root.tk.getboolean(_get_var_value(root, c["overwrite"], "variable"))))
        self.assertTrue(bool(root.tk.getboolean(_get_var_value(root, c["img"], "variable"))))
        self.assertTrue(bool(root.tk.getboolean(_get_var_value(root, c["story"], "variable"))))
        self.assertTrue(bool(root.tk.getboolean(_get_var_value(root, c["text"], "variable"))))
        self.assertFalse(bool(root.tk.getboolean(_get_var_value(root, c["spine"], "variable"))))
        self.assertTrue(bool(root.tk.getboolean(_get_var_value(root, c["audio"], "variable"))))
        self.assertFalse(bool(root.tk.getboolean(_get_var_value(root, c["video"], "variable"))))

        with (
            patch("tkinter.messagebox.showinfo") as info,
            patch("src.gui.Dataminer.convert_local_files") as convert,
        ):
            c["btn_run"].invoke()
        info.assert_called_once_with("Empty List", "Add at least one file or folder first.")
        convert.assert_not_called()
        self.assertFalse(app._busy)

    def test_add_files_folder_deduplication_cancel_and_clear(self) -> None:
        root, _app, c = self._make_app()
        f1 = str(Path("C:/tmp/a.unity3d"))
        f2 = str(Path("C:/tmp/b.awb"))
        d1 = str(Path("C:/tmp/folder_one"))

        with patch("tkinter.filedialog.askopenfilenames", return_value=(f1, f2, f1)):
            c["btn_add_files"].invoke()
        with patch("tkinter.filedialog.askopenfilenames", return_value=()):
            c["btn_add_files"].invoke()
        with patch("tkinter.filedialog.askdirectory", return_value=""):
            c["btn_add_folder"].invoke()
        with patch("tkinter.filedialog.askdirectory", return_value=d1):
            c["btn_add_folder"].invoke()
        with patch("tkinter.filedialog.askdirectory", return_value=d1):
            c["btn_add_folder"].invoke()
        with patch("tkinter.filedialog.askopenfilenames", return_value=(d1,)):
            c["btn_add_files"].invoke()

        items = c["listbox"].get(0, "end")
        self.assertEqual(items, (str(Path(f1)), str(Path(f2)), f"[FOLDER] {Path(d1)}"))

        c["btn_clear"].invoke()
        self.assertEqual(c["listbox"].get(0, "end"), ())

        with patch("tkinter.messagebox.showinfo") as info:
            c["btn_run"].invoke()
        info.assert_called_once_with("Empty List", "Add at least one file or folder first.")

    def test_danger_tooltips_registered_and_skipped_by_auto_install(self) -> None:
        _root, app, c = self._make_app()
        clear_btn = c["btn_clear"]
        overwrite_chk = c["overwrite"]

        self.assertEqual(
            app._tooltip_widget_text(clear_btn),
            "⚠️ Remove the selected local conversion queue. This does not delete source files.",
        )
        self.assertEqual(
            app._tooltip_widget_text(overwrite_chk),
            "⚠️ Replace existing converted files. Local source files are always kept.",
        )
        self.assertTrue(getattr(clear_btn, "_kyouka_tooltip_attached", False))
        self.assertTrue(getattr(overwrite_chk, "_kyouka_tooltip_attached", False))
        clear_tip = getattr(clear_btn, "_kyouka_tooltip_instance")
        overwrite_tip = getattr(overwrite_chk, "_kyouka_tooltip_instance")

        app._install_control_tooltips(c["tab"])
        self.assertIs(getattr(clear_btn, "_kyouka_tooltip_instance"), clear_tip)
        self.assertIs(getattr(overwrite_chk, "_kyouka_tooltip_instance"), overwrite_tip)
        self.assertEqual(
            app._tooltip_widget_text(clear_btn),
            "⚠️ Remove the selected local conversion queue. This does not delete source files.",
        )
        self.assertEqual(
            app._tooltip_widget_text(overwrite_chk),
            "⚠️ Replace existing converted files. Local source files are always kept.",
        )

    def test_dispatch_snapshots_inputs_locks_widgets_keeps_queue_and_isolates_clear(self) -> None:
        root, app, c = self._make_app()
        f1 = Path("C:/tmp/one.unity3d")
        d1 = Path("C:/tmp/dir_one")
        with patch("tkinter.filedialog.askopenfilenames", return_value=(str(f1),)):
            c["btn_add_files"].invoke()
        with patch("tkinter.filedialog.askdirectory", return_value=str(d1)):
            c["btn_add_folder"].invoke()

        _set_var_value(root, c["filter_entry"], "textvariable", "  bundle_  ")
        _set_var_value(root, c["overwrite"], "variable", 1)
        _set_var_value(root, c["img"], "variable", 0)
        _set_var_value(root, c["story"], "variable", 1)
        _set_var_value(root, c["text"], "variable", 0)
        _set_var_value(root, c["spine"], "variable", 1)
        _set_var_value(root, c["audio"], "variable", 0)
        _set_var_value(root, c["video"], "variable", 1)

        entered = threading.Event()
        release = threading.Event()
        captured: dict[str, object] = {}

        def _fake_convert(targets, *, file_filter, literal, settings, callbacks, cancel_event):
            captured["targets"] = targets
            captured["file_filter"] = file_filter
            captured["literal"] = literal
            captured["settings"] = settings
            entered.set()
            release.wait(timeout=5.0)
            return DatamineSummary(total_targets=len(targets), converted=len(targets))

        with patch("src.gui.Dataminer.convert_local_files", side_effect=_fake_convert):
            c["btn_run"].invoke()
            self.assertTrue(entered.wait(timeout=5.0))
            self.assertTrue(app._busy)

            # Log tab is selected on dispatch; queue is NOT auto-cleared.
            selected_text = app.notebook.tab(app.notebook.select(), "text")
            self.assertEqual(selected_text, "Log")
            self.assertEqual(c["listbox"].get(0, "end"), (str(f1), f"[FOLDER] {d1}"))

            # Every interactive control in Converter is disabled; Listbox stays readable.
            for key in (
                "btn_add_files",
                "btn_add_folder",
                "btn_clear",
                "filter_entry",
                "overwrite",
                "img",
                "story",
                "text",
                "spine",
                "audio",
                "video",
                "btn_run",
            ):
                with self.subTest(control=key):
                    self.assertTrue(c[key].instate(["disabled"]))
            self.assertEqual(str(c["listbox"].cget("state")), "normal")

            # Disabled ttk.Button.invoke() is a no-op under busy lockout.
            c["btn_clear"].invoke()
            self.assertEqual(c["listbox"].get(0, "end"), (str(f1), f"[FOLDER] {d1}"))

            # Even if cleared/mutated programmatically while the worker is active,
            # the in-flight job retains its captured snapshot.
            root.tk.call(c["btn_clear"].cget("command"))
            _set_var_value(root, c["filter_entry"], "textvariable", "mutated")
            _set_var_value(root, c["overwrite"], "variable", 0)
            _set_var_value(root, c["img"], "variable", 1)
            self.assertEqual(c["listbox"].get(0, "end"), ())

            release.set()
            _pump_control_queue(app)

        self.assertFalse(app._busy)
        for key in (
            "btn_add_files",
            "btn_add_folder",
            "btn_clear",
            "filter_entry",
            "overwrite",
            "img",
            "story",
            "text",
            "spine",
            "audio",
            "video",
            "btn_run",
        ):
            with self.subTest(restored=key):
                self.assertFalse(c[key].instate(["disabled"]))

        # App's base settings object was never mutated.
        self.assertFalse(app.settings.enable_convert)
        self.assertEqual(app.settings.download_mode, DownloadMode.SKIP.value)

        # In-flight snapshot kept original targets, trimmed filter, and flags.
        self.assertEqual(captured["targets"], [f1, d1])
        self.assertEqual(captured["file_filter"], "bundle_")
        self.assertFalse(captured["literal"])
        snap = captured["settings"]
        self.assertIsInstance(snap, RuntimeSettings)
        self.assertTrue(snap.enable_convert)
        self.assertEqual(snap.download_mode, DownloadMode.REDOWNLOAD.value)
        self.assertFalse(snap.convert_images)
        self.assertTrue(snap.convert_storydata)
        self.assertFalse(snap.convert_text)
        self.assertTrue(snap.convert_spine)
        self.assertFalse(snap.convert_audio)
        self.assertTrue(snap.convert_video)
        self.assertIn("CONV: 2", app.stats_var.get())
        self.assertIn("Complete", app.stage_var.get())
        app._show_completion_dialog.assert_called_once()

    def test_overwrite_false_maps_to_skip_and_runner_outcomes(self) -> None:
        cases = (
            ("skip", DatamineSummary(total_targets=1, skipped=1), "Complete", "SKIP: 1"),
            ("failure", DatamineSummary(total_targets=1, failed_converts=1), "Complete", "FAIL CONV: 1"),
            ("cancelled", DatamineSummary(total_targets=1, cancelled=True), "Cancelled", "CONV: 0"),
            ("complete", DatamineSummary(total_targets=1, converted=1), "Complete", "CONV: 1"),
        )
        for label, summary, expected_stage, expected_stat in cases:
            with self.subTest(outcome=label):
                _root, app, c = self._make_app()
                with patch("tkinter.filedialog.askopenfilenames", return_value=("C:/tmp/x.awb",)):
                    c["btn_add_files"].invoke()
                seen_modes: list[str] = []

                def _fake_convert(targets, *, file_filter, literal, settings, callbacks, cancel_event):
                    del targets, file_filter, literal, callbacks, cancel_event
                    seen_modes.append(settings.download_mode)
                    return summary

                with patch("src.gui.Dataminer.convert_local_files", side_effect=_fake_convert):
                    c["btn_run"].invoke()
                    _pump_control_queue(app)

                self.assertEqual(seen_modes, [DownloadMode.SKIP.value])
                self.assertIn(expected_stage, app.stage_var.get())
                self.assertIn(expected_stat, app.stats_var.get())
                # Queue remains intact after completion.
                self.assertEqual(c["listbox"].get(0, "end"), (str(Path("C:/tmp/x.awb")),))
                self.assertFalse(app._busy)

    def test_worker_exception_restores_busy_and_shows_error(self) -> None:
        _root, app, c = self._make_app()
        with patch("tkinter.filedialog.askopenfilenames", return_value=("C:/tmp/err.awb",)):
            c["btn_add_files"].invoke()

        with (
            patch("src.gui.Dataminer.convert_local_files", side_effect=RuntimeError("boom")),
            patch("tkinter.messagebox.showerror") as showerr,
        ):
            c["btn_run"].invoke()
            _pump_control_queue(app)

        self.assertFalse(app._busy)
        self.assertEqual(app.stage_var.get(), "An error occurred.")
        showerr.assert_called_once_with("Error", "boom")

    def test_closing_and_busy_guards_in_run_in_background(self) -> None:
        root, app, c = self._make_app()
        with patch("tkinter.filedialog.askopenfilenames", return_value=("C:/tmp/g.awb",)):
            c["btn_add_files"].invoke()

        app._closing = True
        with (
            patch("src.gui.Dataminer.convert_local_files") as convert,
            patch("tkinter.messagebox.showinfo") as info,
        ):
            root.tk.call(c["btn_run"].cget("command"))
        convert.assert_not_called()
        info.assert_not_called()

        app._closing = False
        app._busy = True
        with (
            patch("src.gui.Dataminer.convert_local_files") as convert,
            patch("tkinter.messagebox.showinfo") as info,
        ):
            root.tk.call(c["btn_run"].cget("command"))
        convert.assert_not_called()
        info.assert_called_once_with(
            "Task in Progress", "Wait for the current task to finish or click Cancel."
        )


class LocalConverterTabStandaloneTests(unittest.TestCase):
    """Exercise LocalConverterTab purely via callbacks with no app instance."""

    def _make_tab(
        self,
        *,
        on_submit=None,
        register_tooltip=None,
        pick_files=None,
        pick_folder=None,
        notify_empty=None,
    ):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable: {exc}")
        root.withdraw()
        self.addCleanup(root.destroy)

        from src.ui.local_converter_tab import LocalConverterTab

        submitted = []
        tooltips = []
        notices = []
        tab = LocalConverterTab(
            root,
            on_submit=on_submit if on_submit is not None else submitted.append,
            register_tooltip=(
                register_tooltip
                if register_tooltip is not None
                else lambda widget, text: tooltips.append((widget, text))
            ),
            pick_files=pick_files,
            pick_folder=pick_folder,
            notify_empty=(
                notify_empty
                if notify_empty is not None
                else lambda title, msg: notices.append((title, msg))
            ),
        )
        return root, tab, submitted, tooltips, notices

    def test_callback_lifecycle_immutable_snapshot_and_tooltips(self) -> None:
        from dataclasses import FrozenInstanceError
        from src.ui.local_converter_tab import CLEAR_LIST_TOOLTIP, OVERWRITE_TOOLTIP

        f1 = Path("C:/tmp/sample_1.unity3d")
        d1 = Path("C:/tmp/sample_dir")
        _root, tab, submitted, tooltips, notices = self._make_tab(
            pick_files=lambda: (str(f1), str(f1)),
            pick_folder=lambda: str(d1),
        )

        # Danger tooltips are registered on the exact controls via callback.
        self.assertEqual(
            tooltips,
            [(tab.btn_clear, CLEAR_LIST_TOOLTIP), (tab.overwrite_check, OVERWRITE_TOOLTIP)],
        )

        # Empty submit calls notify_empty, returns False, and does not emit.
        self.assertFalse(tab.submit())
        self.assertEqual(submitted, [])
        self.assertEqual(notices, [("Empty List", "Add at least one file or folder first.")])

        # Add, deduplicate, and configure options.
        tab.add_files()
        tab.add_folder()
        self.assertEqual(tab.paths, (f1, d1))
        self.assertEqual(tab.listbox.get(0, "end"), (str(f1), f"[FOLDER] {d1}"))

        tab.filter_var.set("  chara_  ")
        tab.overwrite_var.set(True)
        tab.conversion_vars["convert_images"].set(False)
        tab.conversion_vars["convert_spine"].set(True)
        tab.conversion_vars["convert_video"].set(True)

        self.assertTrue(tab.submit())
        self.assertEqual(len(submitted), 1)
        req = submitted[0]
        self.assertIsInstance(req.paths, tuple)
        self.assertEqual(req.paths, (f1, d1))
        self.assertEqual(req.file_filter, "chara_")
        self.assertTrue(req.overwrite)
        self.assertFalse(req.convert_images)
        self.assertTrue(req.convert_storydata)
        self.assertTrue(req.convert_text)
        self.assertTrue(req.convert_spine)
        self.assertTrue(req.convert_audio)
        self.assertTrue(req.convert_video)

        with self.assertRaises(FrozenInstanceError):
            req.file_filter = "changed"  # type: ignore[misc]

        # Post-submit clear and option changes leave emitted request untouched.
        self.assertEqual(tab.paths, (f1, d1))
        tab.clear_files()
        tab.filter_var.set("other")
        tab.overwrite_var.set(False)
        tab.conversion_vars["convert_images"].set(True)
        self.assertEqual(tab.paths, ())
        self.assertEqual(tab.listbox.get(0, "end"), ())
        self.assertEqual(req.paths, (f1, d1))
        self.assertEqual(req.file_filter, "chara_")
        self.assertTrue(req.overwrite)
        self.assertFalse(req.convert_images)

    def test_empty_folder_cancel_does_not_add_dot_path(self) -> None:
        _root, tab, _submitted, _tooltips, _notices = self._make_tab(
            pick_files=lambda: (),
            pick_folder=lambda: "",
        )
        tab.add_files()
        tab.add_folder()
        self.assertEqual(tab.paths, ())
        self.assertEqual(tab.listbox.get(0, "end"), ())

    def test_module_stays_decoupled_light_and_localized(self) -> None:
        import ast

        module_path = Path(__file__).resolve().parents[1] / "src" / "ui" / "local_converter_tab.py"
        source = module_path.read_text(encoding="utf-8")
        self.assertNotRegex(
            source,
            r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f\uff66-\uff9d]",
        )
        forbidden = {"PIL", "pystray", "gui", "config", "dataminer"}
        for node in ast.walk(ast.parse(source, filename=str(module_path))):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertTrue(
                        forbidden.isdisjoint(alias.name.split(".")),
                        f"Forbidden import {alias.name!r}",
                    )
            elif isinstance(node, ast.ImportFrom):
                parts = (node.module or "").split(".")
                self.assertTrue(
                    forbidden.isdisjoint(parts),
                    f"Forbidden from-import {node.module!r}",
                )
                if node.level > 0:
                    for alias in node.names:
                        self.assertNotIn(alias.name, forbidden)

    def test_app_holds_no_legacy_local_converter_state_attributes(self) -> None:
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable: {exc}")
        root.withdraw()
        self.addCleanup(root.destroy)
        app = object.__new__(KyoukaAssetExplorerApp)
        app.root = root
        app.settings = RuntimeSettings()
        app._explicit_widget_tooltips = {}
        app.notebook = ttk.Notebook(root)
        app._build_tab_local_converter()
        for legacy in (
            "_local_paths",
            "local_listbox",
            "local_filter_var",
            "local_overwrite_var",
            "local_img_var",
            "local_story_var",
            "local_text_var",
            "local_spine_var",
            "local_audio_var",
            "local_video_var",
            "btn_run_local_convert",
        ):
            self.assertFalse(hasattr(app, legacy), f"Legacy attribute {legacy} leaked onto app")
        self.assertIsNotNone(app._local_converter_tab)


if __name__ == "__main__":
    unittest.main()
