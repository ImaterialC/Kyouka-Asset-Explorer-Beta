import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import Mock, patch

from src import gui


def descendants(parent):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


class FailedTests(unittest.TestCase):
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

    @patch.object(gui.Dataminer, "clear_failed_records")
    @patch.object(gui.Dataminer, "load_failed_records")
    def test_queue(self, load, clear):
        app = self.app
        tree = next(w for w in self.widgets if isinstance(w, ttk.Treeview))
        load.return_value = [{"name": "a", "size": "1024"}]
        self.click("Reload List")
        self.assertEqual(tree.item(tree.get_children()[0], "values"),
                         ("a", "cdn", "", "download", gui._format_bytes(1024), ""))
        load.side_effect = RuntimeError("broken")
        self.click("Reload List")
        self.assertFalse(tree.get_children())
        self.assertIn("broken", app.log_text.get("1.0", "end"))
        with patch.object(gui.messagebox, "showerror") as error:
            self.click("Retry All")
            error.assert_called_once()
        load.side_effect = None
        load.return_value = []
        with patch.object(gui.messagebox, "showinfo") as info:
            self.click("Retry All")
            info.assert_called_once()
        app._run_in_background.assert_not_called()
        clear.assert_not_called()
        load.return_value = [{"name": "new"}]
        self.click("Retry All")
        job, opts = app._run_in_background.call_args
        self.assertEqual(opts, dict(show_log=True, pipeline_mode=True, on_done=app._on_pipeline_finished))
        cb, cancel = Mock(), Mock()
        job[0](cb, cancel)
        retry = app._get_dataminer.return_value.retry_failed
        retry.assert_called_once_with(settings=app.settings, callbacks=cb, cancel_event=cancel)
        self.assertIsNot(retry.call_args.kwargs["settings"], app.settings)
        self.click("Clear Failed List")
        clear.assert_called_once()
        self.assertIn("cleared", app.log_text.get("1.0", "end"))
