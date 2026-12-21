import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import Mock, patch

from src import gui


def descendants(parent):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


class SpineTests(unittest.TestCase):
    def setUp(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        self.addCleanup(root.destroy)
        app = self.app = object.__new__(gui.KyoukaAssetExplorerApp)
        app.root = root
        app.notebook = ttk.Notebook(root)
        app._register_widget_tooltip = Mock()
        app._run_in_background = Mock()
        app._get_dataminer = Mock()
        app.settings = gui.RuntimeSettings()
        app._build_tab_retry()
        app._build_tab_spine()
        app._build_tab_log()
        self.widgets = list(descendants(app.notebook))

    def click(self, caption):
        next(w for w in self.widgets if isinstance(w, ttk.Button)
             and w.cget("text").startswith(caption)).invoke()

    def test_dispatch(self):
        app = self.app
        entry = next(w for w in self.widgets if isinstance(w, ttk.Entry))
        self.assertEqual(entry.get(), "100111")
        def enter(value):
            entry.delete(0, "end")
            entry.insert(0, value)

        with patch.object(gui.messagebox, "showwarning") as warning:
            for value in ("123", "abcdef"):
                enter(value)
                self.click("Step 1")
                self.click("Step 2")
            self.assertEqual(warning.call_count, 4)
        app._run_in_background.assert_not_called()
        enter(" 000000 ")
        self.click("Step 1")
        enter("100111")
        job, options = app._run_in_background.call_args
        self.assertEqual(options, dict(show_log=True, pipeline_mode=True, on_done=app._on_pipeline_finished))
        cb, cancel = Mock(), Mock()
        job[0](cb, cancel)
        dm = app._get_dataminer.return_value
        dm.download_spine_dependencies.assert_called_once_with(
            0, settings=app.settings, callbacks=cb, cancel_event=cancel)
        self.assertIsNot(dm.download_spine_dependencies.call_args.kwargs["settings"], app.settings)
        self.click("Step 2")
        job, options = app._run_in_background.call_args
        self.assertTrue(options["show_log"])
        self.assertFalse(options.get("pipeline_mode", False))
        job[0](cb, cancel)
        dm.get_skel.assert_called_once_with(100111, on_log=cb.on_log)
        app.progress_bar = app.stage_var = Mock()
        with patch.object(gui.messagebox, "showinfo") as info, patch.object(gui.messagebox, "showwarning") as warn:
            options["on_done"](Path("example.skel"))
            options["on_done"](None)
            info.assert_called_once()
            warn.assert_called_once()

    def test_view_callbacks(self):
        from src.ui.spine_tab import SpineTab

        deps, build, warning = Mock(), Mock(), Mock()
        view = SpineTab(self.app.notebook, on_download_dependencies=deps,
                        on_build_skeleton=build, warn_invalid=warning)
        self.assertTrue(view.hint_var.get().startswith("Unit Info:"))
        view.unit_var.set("")
        self.assertIn("6-digit", view.hint_var.get())
        view.btn_build_skeleton.invoke()
        warning.assert_called_once()
        build.assert_not_called()
        view.unit_var.set(" 000000 ")
        view.btn_download_dependencies.invoke()
        deps.assert_called_once_with(0)
