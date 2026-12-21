"""Characterization, standalone, and integration tests for the Log tab."""
from __future__ import annotations

import queue
import re
import tempfile
import threading
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import Mock, patch

from src import gui
from src.ui.log_tab import (
    CLEAR_LOG_TOOLTIP,
    LOG_TAGS,
    MAX_LOG_LINES,
    SAVE_LOG_TOOLTIP,
    LogTab,
)


def descendants(parent: tk.Misc):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


def make_tk_root(testcase: unittest.TestCase) -> tk.Tk:
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        testcase.skipTest(str(exc))
    root.withdraw()
    testcase.addCleanup(root.destroy)
    return root


class LogTabViewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = make_tk_root(self)
        self.notebook = ttk.Notebook(self.root)
        self.on_clear = Mock()
        self.on_save = Mock()
        self.view = LogTab(
            self.notebook,
            on_clear=self.on_clear,
            on_save=self.on_save,
        )

    def test_widgets_tags_tooltips_and_no_self_registration(self) -> None:
        self.assertEqual(self.notebook.tabs(), ())
        self.assertEqual(str(self.view.text.cget("state")), "disabled")
        self.assertEqual(str(self.view.btn_clear.cget("text")), "⌫")
        self.assertEqual(str(self.view.btn_save.cget("text")), "⇩")

        for tag in LOG_TAGS:
            self.assertIn(tag, self.view.text.tag_names())

        clear_tip = getattr(self.view.btn_clear, "_kyouka_tooltip_instance", None)
        save_tip = getattr(self.view.btn_save, "_kyouka_tooltip_instance", None)
        self.assertIsNotNone(clear_tip)
        self.assertIsNotNone(save_tip)
        self.assertEqual(clear_tip.delay_ms, 90)
        self.assertEqual(save_tip.delay_ms, 90)
        clear_text = clear_tip.text_provider(None)
        save_text = save_tip.text_provider(None)
        self.assertEqual(clear_text, CLEAR_LOG_TOOLTIP)
        self.assertEqual(save_text, SAVE_LOG_TOOLTIP)
        self.assertTrue(clear_text.startswith("⚠️"))

        self.view.btn_clear.invoke()
        self.view.btn_save.invoke()
        self.on_clear.assert_called_once_with()
        self.on_save.assert_called_once_with()

    def test_append_tags_timestamp_fallback_and_clear_restore_disabled(self) -> None:
        for level in (*LOG_TAGS, "unknown_level"):
            self.view.append(level, f"msg-{level}")

        self.assertEqual(str(self.view.text.cget("state")), "disabled")
        raw_text = self.view.get_text()
        self.assertTrue(raw_text.endswith("\n\n"))
        lines = raw_text[:-1].splitlines()
        self.assertEqual(len(lines), len(LOG_TAGS) + 1)
        for line, level in zip(lines, (*LOG_TAGS, "unknown_level")):
            self.assertRegex(line, rf"^\[\d\d:\d\d:\d\d\] msg-{re.escape(level)}$")

        for idx, expected_tag in enumerate((*LOG_TAGS, "info"), start=1):
            self.assertIn(expected_tag, self.view.text.tag_names(f"{idx}.0"))

        with patch.object(self.view.text, "see") as see:
            self.view.append("info", "tail")
            see.assert_called_once_with("end")
        self.assertEqual(str(self.view.text.cget("state")), "disabled")

        self.view.clear()
        self.assertEqual(str(self.view.text.cget("state")), "disabled")
        self.assertEqual(self.view.get_text(), "\n")

    def test_trimming_boundary_single_and_multiline(self) -> None:
        # Just below, at, and above MAX_LOG_LINES with single-line appends.
        self.view.text.configure(state="normal")
        self.view.text.insert("end", "\n".join(f"L{i}" for i in range(1, MAX_LOG_LINES - 1)) + "\n")
        self.view.text.configure(state="disabled")

        # Line count including implicit trailing newline becomes MAX_LOG_LINES - 1 (no trim).
        self.view.append("info", "at-minus-1")
        line_count = int(self.view.text.index("end-1c").split(".")[0])
        self.assertEqual(line_count, MAX_LOG_LINES)
        self.assertTrue(self.view.get_text().startswith("L1\n"))

        # One more line pushes end-1c to MAX_LOG_LINES + 1 -> trims 1 line (L1 removed).
        self.view.append("info", "overflow-1")
        line_count = int(self.view.text.index("end-1c").split(".")[0])
        self.assertEqual(line_count, MAX_LOG_LINES)
        text = self.view.get_text()
        self.assertFalse(text.startswith("L1\n"))
        self.assertTrue(text.startswith("L2\n"))
        self.assertIn("overflow-1\n", text)

        # Multiline append pushes past MAX_LOG_LINES by 3 lines -> trims L2, L3, L4.
        self.view.append("warn", "m1\nm2\nm3")
        line_count = int(self.view.text.index("end-1c").split(".")[0])
        self.assertEqual(line_count, MAX_LOG_LINES)
        text = self.view.get_text()
        self.assertTrue(text.startswith("L5\n"))
        self.assertTrue(text.endswith("m1\nm2\nm3\n\n"))
        self.assertEqual(str(self.view.text.cget("state")), "disabled")


class LogTabAppIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = make_tk_root(self)
        app = self.app = object.__new__(gui.KyoukaAssetExplorerApp)
        app.root = self.root
        app.notebook = ttk.Notebook(self.root)
        app._busy = False
        app._busy_widget_states = []
        app._closing = False
        app._close_when_idle = True
        app._cancel_event = threading.Event()
        app._ui_queue = queue.Queue(maxsize=5000)
        app._ui_control_queue = queue.Queue()
        app._dropped_ui_events = 0
        app._explicit_widget_tooltips = {}
        app._register_widget_tooltip = Mock()
        app._get_dataminer = Mock()
        app.settings = gui.RuntimeSettings()
        app.stage_var = tk.StringVar(master=self.root, value="Idle")
        app.stats_var = tk.StringVar(master=self.root, value="")
        app.progress_pct_var = tk.StringVar(master=self.root, value="0%")
        app.progress_bar = Mock()
        app.btn_cancel = ttk.Button(self.root, text="Cancel", state="disabled")
        app.btn_minimize_tray = ttk.Button(self.root, text="Tray", state="disabled")

        app._build_tab_retry()
        app._build_tab_spine()
        app._build_tab_log()
        self.widgets = list(descendants(app.notebook))

    def click(self, caption: str) -> None:
        next(
            w for w in self.widgets
            if isinstance(w, ttk.Button) and w.cget("text").startswith(caption)
        ).invoke()

    def test_identities_tooltips_idempotent_and_notebook_order(self) -> None:
        app = self.app
        self.assertEqual(
            [app.notebook.tab(tab, "text") for tab in app.notebook.tabs()],
            ["Failed", "Spine", "Log"],
        )
        self.assertIs(app.log_tab, app._log_tab_ui.frame)
        self.assertIs(app.btn_clear_log, app._log_tab_ui.btn_clear)
        self.assertIs(app.btn_save_log, app._log_tab_ui.btn_save)
        self.assertIs(app.log_text, app._log_tab_ui.text)

        clear_tip = getattr(app.btn_clear_log, "_kyouka_tooltip_instance")
        save_tip = getattr(app.btn_save_log, "_kyouka_tooltip_instance")
        app._install_control_tooltips(app.log_tab)
        self.assertIs(getattr(app.btn_clear_log, "_kyouka_tooltip_instance"), clear_tip)
        self.assertIs(getattr(app.btn_save_log, "_kyouka_tooltip_instance"), save_tip)

    def test_busy_policy_save_snapshot_cancel_and_write_error(self) -> None:
        app = self.app
        app._append_log("info", "hello world")
        expected_snapshot = app.log_text.get("1.0", "end")
        self.assertTrue(expected_snapshot.endswith("\n\n"))

        app._set_busy(True)
        self.assertTrue(app.btn_clear_log.instate(["disabled"]))
        self.assertFalse(app.btn_save_log.instate(["disabled"]))
        # Direct call while busy must be a no-op.
        app._clear_log()
        self.assertEqual(app.log_text.get("1.0", "end"), expected_snapshot)

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "saved_log.txt"

            # Save while busy writes exact UTF-8 pre-success snapshot, then logs success.
            with patch.object(gui.filedialog, "asksaveasfilename", return_value=str(dest)):
                app.btn_save_log.invoke()
            self.assertEqual(dest.read_text(encoding="utf-8"), expected_snapshot)
            self.assertIn(f"Log saved to {dest}", app.log_text.get("1.0", "end"))

            # Cancel writes nothing.
            cancel_dest = Path(tmp) / "cancelled.txt"
            before_cancel = app.log_text.get("1.0", "end")
            with patch.object(gui.filedialog, "asksaveasfilename", return_value=""):
                app._save_log()
            self.assertFalse(cancel_dest.exists())
            self.assertEqual(app.log_text.get("1.0", "end"), before_cancel)

            # Write OSError must not append "Log saved to ...".
            err_dest = Path(tmp) / "error.txt"
            before_err = app.log_text.get("1.0", "end")
            with (
                patch.object(gui.filedialog, "asksaveasfilename", return_value=str(err_dest)),
                patch.object(Path, "write_text", side_effect=OSError("disk full")),
            ):
                with self.assertRaises(OSError):
                    app._save_log()
            self.assertNotIn(f"Log saved to {err_dest}", app.log_text.get("1.0", "end"))
            self.assertEqual(app.log_text.get("1.0", "end"), before_err)

        # Restoring idle re-enables Clear and keeps Save enabled.
        app._set_busy(False)
        self.assertFalse(app.btn_clear_log.instate(["disabled"]))
        self.assertFalse(app.btn_save_log.instate(["disabled"]))

    def test_log_and_failed_clear_isolation(self) -> None:
        app = self.app
        tree = next(w for w in self.widgets if isinstance(w, ttk.Treeview))
        with (
            patch.object(gui.Dataminer, "load_failed_records", return_value=[{"name": "item.unity3d"}]),
            patch.object(gui.Dataminer, "clear_failed_records") as clear_failed,
        ):
            app._refresh_failed_table()
            app._append_log("info", "session line")
            app.btn_clear_log.invoke()
            self.assertEqual(app.log_text.get("1.0", "end"), "\n")
            self.assertEqual([tree.set(i, "name") for i in tree.get_children()], ["item.unity3d"])
            clear_failed.assert_not_called()

            app._append_log("info", "keep me")
            self.click("Clear Failed List")
            clear_failed.assert_called_once()
            log_after = app.log_text.get("1.0", "end")
            self.assertIn("keep me", log_after)
            self.assertIn("cleared", log_after)

    def test_show_log_selection_flag(self) -> None:
        app = self.app
        app.notebook.select(0)
        fake_thread = Mock()
        with patch("src.gui.threading.Thread", return_value=fake_thread):
            app._run_in_background(lambda _cb, _ev: None, show_log=False)
        self.assertEqual(app.notebook.select(), str(app._failed_tab_ui.frame))

        app._set_busy(False)
        with (
            patch("src.gui.threading.Thread", return_value=fake_thread),
            patch.object(app.log_text, "see") as see,
        ):
            app._run_in_background(lambda _cb, _ev: None, show_log=True)
        self.assertEqual(app.notebook.select(), str(app.log_tab))
        see.assert_called_once_with("end")

    def test_polling_81_logs_plus_completion_and_control_cap(self) -> None:
        app = self.app
        seen_order: list[str] = []
        app._busy = True

        for i in range(81):
            app._queue_ui_event("log", ("info", f"line-{i}"))

        def on_done(_result) -> None:
            self.assertFalse(app._busy)
            seen_order.append("done")

        app._queue_ui_event("done", (on_done, "ok"))

        with patch.object(app.root, "after") as after_mock:
            app._drain_queue()

        text_after_first = app.log_text.get("1.0", "end")
        self.assertIn("line-79", text_after_first)
        self.assertNotIn("line-80", text_after_first)
        self.assertEqual(seen_order, ["done"])
        after_mock.assert_called_once_with(60, app._drain_queue)

        with patch.object(app.root, "after") as after_mock:
            app._drain_queue()
        self.assertIn("line-80", app.log_text.get("1.0", "end"))
        after_mock.assert_called_once_with(60, app._drain_queue)

        # Control queue drains at most 20 events per poll.
        applied_controls: list[int] = []
        for idx in range(22):
            app._queue_ui_event(
                "done",
                (lambda _r, i=idx: applied_controls.append(i), None),
            )
        with patch.object(app.root, "after"):
            app._drain_queue()
        self.assertEqual(len(applied_controls), 20)
        with patch.object(app.root, "after"):
            app._drain_queue()
        self.assertEqual(len(applied_controls), 22)

    def test_purge_preserves_logs_overflow_defers_and_handler_error_reschedules(self) -> None:
        app = self.app
        app._queue_ui_event("stage", "old stage")
        app._queue_ui_event("progress", ("dl", 1, 2, "file", None))
        app._queue_ui_event("log", ("warn", "keep log"))
        app._purge_stale_ui_progress_events()

        remaining = []
        while not app._ui_queue.empty():
            remaining.append(app._ui_queue.get_nowait())
        self.assertEqual(remaining, [("log", ("warn", "keep log"))])

        # Overflow warning defers until _ui_queue is empty.
        app._dropped_ui_events = 3
        app._queue_ui_event("log", ("info", "first"))
        for _ in range(80):
            app._queue_ui_event("log", ("info", "filler"))
        with patch.object(app.root, "after"):
            app._drain_queue()
        self.assertEqual(app._dropped_ui_events, 3)
        self.assertNotIn("were discarded", app.log_text.get("1.0", "end"))
        with patch.object(app.root, "after"):
            app._drain_queue()
        self.assertEqual(app._dropped_ui_events, 0)
        self.assertIn("3 stale UI update(s) were discarded", app.log_text.get("1.0", "end"))

        # Handler error still reschedules after(60, _drain_queue) even if Log is destroyed.
        app._queue_ui_event("log", ("info", "boom"))
        app.log_text.destroy()
        with (
            patch.object(app, "_handle_ui_event", side_effect=RuntimeError("handler crash")),
            patch.object(app.root, "after") as after_mock,
        ):
            app._drain_queue()
        after_mock.assert_called_once_with(60, app._drain_queue)

    def test_busy_releases_before_completion_refreshes_failed(self) -> None:
        app = self.app
        observed_busy_during_refresh: list[bool] = []
        original_refresh = app._refresh_failed_table

        def spy_refresh() -> None:
            observed_busy_during_refresh.append(bool(app._busy))
            original_refresh()

        app._busy = True
        with (
            patch.object(app, "_refresh_failed_table", side_effect=spy_refresh),
            patch.object(app.root, "after"),
        ):
            app._queue_ui_event(
                "done",
                (app._on_pipeline_finished, gui.DatamineSummary(failed_downloads=1)),
            )
            app._drain_queue()

        self.assertEqual(observed_busy_during_refresh, [False])
        self.assertFalse(app._busy)


if __name__ == "__main__":
    unittest.main()
