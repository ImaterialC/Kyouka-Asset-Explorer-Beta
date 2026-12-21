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

    @patch.object(gui.Dataminer, "load_failed_records")
    def test_dependency_completion_refreshes_unresolved_rows(self, load):
        app = self.app
        app.stats_var = Mock()
        app.stage_var = Mock()
        app._close_when_idle = True  # suppress completion popup
        load.return_value = [{"name": "resolved"}, {"name": "unrelated"}]
        app._refresh_failed_table()
        self.click("Step 1")
        load.return_value = [{"name": "unrelated"}, {"name": "failed"}]
        done = app._run_in_background.call_args.kwargs["on_done"]
        done(gui.DatamineSummary(failed_downloads=1))
        tree = next(w for w in self.widgets if isinstance(w, ttk.Treeview))
        self.assertEqual([tree.set(i, "name") for i in tree.get_children()], ["unrelated", "failed"])

    def test_view(self):
        from src.ui.failed_tab import FailedTab

        retry, reload_list, clear = Mock(), Mock(), Mock()
        view = FailedTab(self.app.notebook, on_retry_all=retry, on_reload=reload_list,
                         on_clear=clear, register_tooltip=Mock())
        self.assertEqual(view.count_var.get(), "0 failed files")
        for widget in descendants(view.frame):
            if isinstance(widget, ttk.Button):
                widget.invoke()
        for callback in (retry, reload_list, clear):
            callback.assert_called_once_with()
        view.show_records([{"name": "a"}, {"name": "b"}], str)
        self.assertEqual(view.count_var.get(), "2 failed tasks")
        self.assertEqual([view.tree.set(i, "name") for i in view.tree.get_children()], ["a", "b"])
        view.clear_rows()
        self.assertFalse(view.tree.get_children())


class RetryScopeTests(unittest.TestCase):
    def test_worker_reads_current_scopes(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            settings = gui.RuntimeSettings(output_dir=tmp, enable_convert=True)
            dm = gui.Dataminer(version=10071800, settings=settings)
            scopes = [("a[1]", True, "story"), ("b.*", False, "images")]
            records = []
            for idx, (pattern, literal, profile) in enumerate(scopes):
                path = Path(tmp) / f"{idx}.unity3d"
                path.write_bytes(b"UnityFS")
                records.append(dict(source="local", failure_stage="conversion", kind="asset_bundle",
                                    name=path.name, raw_path=str(path), local_path=str(path),
                                    file_filter=pattern, literal=literal, asset_content_profile=profile))
            with (
                patch.object(gui.Dataminer, "load_failed_records", return_value=records),
                patch.object(gui.Dataminer, "_save_failed_records"),
                patch.object(gui.Dataminer, "convert_local_files", return_value=gui.DatamineSummary()) as convert,
            ):
                dm.retry_failed(settings=settings)
            self.assertCountEqual([
                (c.kwargs["file_filter"], c.kwargs["literal"], c.kwargs["settings"].asset_content_profile)
                for c in convert.call_args_list
            ], scopes)
