from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image, ImageSequence

from src.config import RuntimeSettings
from src.dataminer import DatamineSummary
from src.gui import KyoukaAssetExplorerApp
from src.ui.completion_dialog import (
    DEFAULT_DONE_GIF_PATH,
    DONE_GIF_PATHS,
    format_total_download_size,
    DownloadCompleteDialog,
    MAX_GIF_FRAMES,
    MAX_GIF_SIZE,
    build_completion_header,
    compute_gif_budget,
    format_elapsed_duration,
    resolve_completion_output_dir,
)
from src.ui.tray_controller import (
    CLOSE_ACTION_CANCEL_AND_EXIT,
    CLOSE_ACTION_EXIT,
    CLOSE_ACTION_MINIMIZE_TO_TRAY,
    CLOSE_ACTION_PROMPT_BUSY,
    TRAY_ACTION_QUIT,
    TRAY_ACTION_RESTORE,
    TrayController,
    flash_window,
    resolve_close_action,
    resolve_completion_attention,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class _FakeVar:
    def __init__(self, value=None) -> None:
        self._value = value

    def get(self):
        return self._value

    def set(self, value) -> None:
        self._value = value


class _FakeWidget:
    def __init__(self, *args, **kwargs) -> None:
        self.args = args
        self.kwargs = dict(kwargs)
        self.configured: dict = {}
        self.bindings: dict[str, list] = {}
        self.protocols: dict[str, object] = {}
        self.destroyed = False
        self.exists = True
        self.grab_released = False
        self.grab_set_called = False
        self._after_counter = 0
        self.active_afters: dict[str, object] = {}
        self.cancelled_afters: list[str] = []
        self.grid_options: dict = {}
        self.inserted_text: list[tuple[str, str]] = []

    def set(self, *_args) -> None:
        pass

    def rowconfigure(self, *_args, **_kwargs) -> None:
        pass

    def insert(self, index: str, text: str) -> None:
        self.inserted_text.append((index, text))

    def yview(self, *_args) -> tuple[float, float]:
        return (0.0, 1.0)

    def grid(self, **kwargs) -> None:
        self.grid_options = kwargs

    def columnconfigure(self, *_args, **_kwargs) -> None:
        pass

    def configure(self, **kwargs) -> None:
        self.configured.update(kwargs)
        self.kwargs.update(kwargs)

    config = configure

    def cget(self, key: str):
        return self.kwargs.get(key)

    def bind(self, seq: str, func, add: str | None = None) -> None:
        self.bindings.setdefault(seq, []).append(func)

    def protocol(self, name: str, func) -> None:
        self.protocols[name] = func

    def title(self, *_args) -> None:
        pass

    def resizable(self, *_args) -> None:
        pass

    def transient(self, *_args) -> None:
        pass

    def update_idletasks(self) -> None:
        pass

    def winfo_screenwidth(self) -> int:
        return 1920

    def winfo_screenheight(self) -> int:
        return 1080

    def winfo_reqwidth(self) -> int:
        return 500

    def winfo_reqheight(self) -> int:
        return 420

    def geometry(self, *_args) -> None:
        pass

    def grab_set(self) -> None:
        self.grab_set_called = True

    def grab_release(self) -> None:
        self.grab_released = True

    def winfo_exists(self) -> bool:
        return self.exists and not self.destroyed

    def after(self, _delay: int, cb) -> str:
        self._after_counter += 1
        token = f"after#{self._after_counter}"
        self.active_afters[token] = cb
        return token

    def after_cancel(self, token: str) -> None:
        self.cancelled_afters.append(token)
        self.active_afters.pop(token, None)

    def destroy(self) -> None:
        self.destroyed = True
        self.exists = False
        for fn in list(self.bindings.get("<Destroy>", [])):
            fn(SimpleNamespace(widget=self))


class CompletionPopupAndTrayTests(unittest.TestCase):
    def test_bundled_gifs_preserve_loop_and_each_fit_the_frame_and_byte_budget(self):
        self.assertEqual(MAX_GIF_SIZE, (420, 200))
        self.assertEqual(len(DONE_GIF_PATHS), 2)
        first, second = DONE_GIF_PATHS
        self.assertNotEqual(first.read_bytes(), second.read_bytes())
        self.assertEqual(hashlib.sha256(second.read_bytes()).hexdigest(),
                         "d17eeb77d2d5fe771ed0f0b844228052955cc8b578a1827d75186f0e9d5dbf16")
        for path in DONE_GIF_PATHS:
            with self.subTest(path=path), Image.open(path) as img:
                self.assertLessEqual(path.stat().st_size, 512_000)
                self.assertGreater(img.n_frames, 1)
                self.assertLessEqual(img.n_frames, MAX_GIF_FRAMES)
                self.assertEqual(img.size, (240, 130))
                self.assertEqual(img.info["loop"], 0)
                self.assertEqual(sum(f.info["duration"] for f in ImageSequence.Iterator(img)), 6240)

    def test_size_threshold_and_summary_merge(self):
        mb = 1024**2
        for size, expected in ((None, "0.00 MB"), (-1, "0.00 MB"), (0, "0.00 MB"),
                               (1000 * mb, "1000.00 MB"), (1000 * mb + 1, "0.98 GB"),
                               (1024 * mb, "1.00 GB")):
            self.assertEqual(format_total_download_size(size), expected)
        both = KyoukaAssetExplorerApp._merge_download_summaries(
            DatamineSummary(downloaded_bytes=1024), DatamineSummary(downloaded_bytes=2048, cancelled=True)
        )
        self.assertEqual(both.downloaded_bytes, 3072)
        self.assertTrue(both.cancelled)

    def test_architecture_isolation_and_no_eager_pystray_import(self) -> None:
        for rel in ("src/ui/completion_dialog.py", "src/ui/tray_controller.py"):
            source = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("import src.gui", source)
            self.assertNotIn("from . import gui", source)
            self.assertNotIn("from src import gui", source)

        code = (
            "import sys; "
            "import src.ui.palette; "
            "import src.ui.tooltips; "
            "import src.ui.spine_tab; "
            "import src.ui.failed_tab; "
            "import src.ui.log_tab; "
            "import src.ui.glossary_tab; "
            "import src.ui.manifests_tab; "
            "import src.ui.manifest_inspect_dialog; "
            "import src.ui.settings_tab; "
            "import src.ui.metadata_tab; "
            "import src.ui.metadata_dialogs; "
            "import src.ui.download_tab; "
            "import src.ui.preview_tab; "
            "import src.ui.delta_review_dialog; "
            "import src.ui.local_converter_tab; "
            "import src.ui.quick_guide_dialog; "
            "assert 'PIL' not in sys.modules; "
            "import src.ui.tray_controller; "
            "import src.ui.completion_dialog; "
            "assert 'pystray' not in sys.modules; "
            "assert 'UnityPy' not in sys.modules; "
            "assert 'src.gui' not in sys.modules"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)

    def test_completion_helpers_formatting_headers_and_output_resolution(self) -> None:
        self.assertEqual(format_elapsed_duration(None), "—")
        self.assertEqual(format_elapsed_duration(4.25), "4.2s")
        self.assertEqual(format_elapsed_duration(59.94), "59.9s")
        self.assertEqual(format_elapsed_duration(59.96), "1m 00s")
        self.assertEqual(format_elapsed_duration(125.0), "2m 05s")
        self.assertEqual(format_elapsed_duration(3665.0), "1h 01m 05s")

        ok_summary = DatamineSummary(downloaded=3, skipped=1, converted=2)
        self.assertEqual(build_completion_header(ok_summary), ("Datamine Complete", "success"))

        warn_summary = DatamineSummary(downloaded=2, failed_downloads=1)
        self.assertEqual(
            build_completion_header(warn_summary),
            ("Datamine Complete (with warnings/failures)", "warn"),
        )

        cdb_warn_summary = DatamineSummary(
            downloaded=1,
            cdb_post_summary={"outcome": "partial"},
        )
        self.assertEqual(
            build_completion_header(cdb_warn_summary),
            ("Datamine Complete (with warnings/failures)", "warn"),
        )

        cancelled_summary = DatamineSummary(downloaded=1, cancelled=True)
        self.assertEqual(
            build_completion_header(cancelled_summary),
            ("Datamine Cancelled", "cancelled"),
        )

        # Output resolution prefers export_dir when non-Story CDB export succeeded
        base_out = Path("D:/Out")
        self.assertEqual(
            resolve_completion_output_dir(
                base_out,
                {"outcome": "complete", "export_nonstory": True, "export_dir": "D:/Out/cdb_export"},
            ),
            Path("D:/Out/cdb_export"),
        )
        self.assertEqual(
            resolve_completion_output_dir(
                base_out,
                {"outcome": "failed", "export_nonstory": True, "export_dir": "D:/Out/cdb_export"},
            ),
            base_out,
        )
        self.assertEqual(
            resolve_completion_output_dir(
                base_out,
                {"outcome": "complete", "export_dir": "D:/Out/cdb_export"},
            ),
            base_out,
        )

    def test_download_complete_dialog_lifecycle_cdb_section_and_actions(self) -> None:
        created_windows: list[_FakeWidget] = []
        created_labels: list[_FakeWidget] = []
        created_buttons: list[_FakeWidget] = []

        def make_toplevel(*args, **kwargs):
            w = _FakeWidget(*args, **kwargs)
            created_windows.append(w)
            return w

        def make_label(*args, **kwargs):
            w = _FakeWidget(*args, **kwargs)
            created_labels.append(w)
            return w

        def make_button(*args, **kwargs):
            w = _FakeWidget(*args, **kwargs)
            created_buttons.append(w)
            return w

        summary = DatamineSummary(
            total_targets=10,
            downloaded=6,
            downloaded_bytes=2097152,
            skipped=2,
            converted=5,
            failed_downloads=1,
            failed_converts=1,
            content_filtered_bundles=3,
            cdb_post_summary={
                "outcome": "partial",
                "first_failed_stage": "signature",
                "export_nonstory": True,
                "total_exported_entries": 42,
                "by_category": {
                    "homescreen": {"exported_entries": 12},
                    "skill": {"exported_entries": 30},
                },
                "reused_identical": True,
                "sqlite_path": "D:/Out/masterdata_master_0003.sqlite",
                "export_dir": "D:/Out/cdb_nonstory_export/run_1",
                "message": "Exported with skip_signature=True.",
            },
        )
        opened_dirs: list[Path | None] = []
        explored: list[str] = []
        close_counts: list[int] = [0]
        captured_image_sizes: list[tuple[int, int]] = []

        def _fake_photo(img, **_kw):
            captured_image_sizes.append(img.size)
            return f"photo:{id(img)}"

        with (
            patch("src.ui.completion_dialog.tk.Toplevel", side_effect=make_toplevel),
            patch("src.ui.completion_dialog.tk.Frame", side_effect=lambda *a, **k: _FakeWidget(*a, **k)),
            patch("src.ui.completion_dialog.tk.Label", side_effect=make_label),
            patch("src.ui.completion_dialog.tk.Text", side_effect=lambda *a, **k: _FakeWidget(*a, **k)),
            patch("src.ui.completion_dialog.ttk.Scrollbar", side_effect=lambda *a, **k: _FakeWidget(*a, **k)),
            patch("src.ui.completion_dialog.ttk.Button", side_effect=make_button),
            patch("PIL.ImageTk.PhotoImage", side_effect=_fake_photo),
        ):
            dlg = DownloadCompleteDialog(
                _FakeWidget(),
                summary,
                elapsed_seconds=75.0,
                output_dir=Path("D:/Out"),
                on_open_output=lambda p: opened_dirs.append(p),
                on_explore_again=lambda: explored.append("again"),
                on_close_callback=lambda: close_counts.__setitem__(0, close_counts[0] + 1),
                gif_path=DEFAULT_DONE_GIF_PATH,
            )

            win = created_windows[0]
            # Native 240x130 Done1.gif must not be upscaled
            gif_sizes = captured_image_sizes[-len(dlg._frames):]
            self.assertEqual(len(gif_sizes), len(dlg._frames))
            self.assertTrue(all(size == (240, 130) for size in gif_sizes), msg=f"Unexpected sizes: {gif_sizes}")
            # Single active after() callback handle at any moment
            self.assertEqual(len(win.active_afters), 1)
            self.assertIsNotNone(dlg._anim_after_id)
            self.assertGreater(len(dlg._frames), 1)
            self.assertLessEqual(len(dlg._frames), MAX_GIF_FRAMES)

            first_token = dlg._anim_after_id
            scheduled_cb = win.active_afters.pop(first_token)
            scheduled_cb()
            self.assertEqual(len(win.active_afters), 1)
            self.assertNotEqual(dlg._anim_after_id, first_token)

            # Verify full run truth + CDB section + counters
            self.assertEqual(dlg.header_text, "Datamine Complete (with warnings/failures)")
            self.assertIn("1m 15s", dlg.duration_label.cget("text"))
            self.assertIn("Downloaded", dlg.stat_labels)
            self.assertEqual(list(dlg.stat_labels), [
                "Downloaded", "Converted", "Total Size", "Skipped", "Failed DL", "Failed Conv"
            ])
            for i, label in enumerate(dlg.stat_labels.values()):
                opts = label.args[0].grid_options
                self.assertEqual((opts["row"], opts["column"]), divmod(i, 3))
            self.assertIn("Content Filtered: 3", dlg.duration_label.cget("text"))
            self.assertEqual(dlg.stat_labels["Downloaded"].cget("text"), "6")
            self.assertEqual(dlg.stat_labels["Skipped"].cget("text"), "2")
            self.assertEqual(dlg.stat_labels["Converted"].cget("text"), "5")
            self.assertEqual(dlg.stat_labels["Failed DL"].cget("text"), "1")
            self.assertEqual(dlg.stat_labels["Failed Conv"].cget("text"), "1")
            self.assertEqual(dlg.stat_labels["Total Size"].cget("text"), "2.00 MB")

            self.assertIn("Outcome: partial", dlg.cdb_section_text)
            self.assertIn("First failed stage: signature", dlg.cdb_section_text)
            self.assertIn("Reused identical SQLite: Yes (identical SHA-256)", dlg.cdb_section_text)
            self.assertIn("homescreen=12, skill=30", dlg.cdb_section_text)
            self.assertIn("D:/Out/masterdata_master_0003.sqlite", dlg.cdb_section_text)
            self.assertIn("D:/Out/cdb_nonstory_export/run_1", dlg.cdb_section_text)

            # Transient animation error stops animation cleanly without marking dialog closed
            with patch.object(dlg.image_label, "configure", side_effect=tk.TclError("transient")):
                next_cb = win.active_afters.pop(dlg._anim_after_id)
                next_cb()
            self.assertTrue(dlg._anim_stopped)
            self.assertFalse(dlg._closed)
            self.assertEqual(close_counts[0], 0)

            # Direct destroy fires on_close_callback exactly once; subsequent close() does not refire
            win.destroy()
            self.assertIsNone(dlg._anim_after_id)
            self.assertEqual(dlg._frames, [])
            self.assertEqual(close_counts[0], 1)
            dlg.close()
            self.assertEqual(close_counts[0], 1)

        # Verify action callbacks
        with (
            patch("src.ui.completion_dialog.tk.Toplevel", side_effect=make_toplevel),
            patch("src.ui.completion_dialog.tk.Frame", side_effect=lambda *a, **k: _FakeWidget(*a, **k)),
            patch("src.ui.completion_dialog.tk.Label", side_effect=make_label),
            patch("src.ui.completion_dialog.tk.Text", side_effect=lambda *a, **k: _FakeWidget(*a, **k)),
            patch("src.ui.completion_dialog.ttk.Scrollbar", side_effect=lambda *a, **k: _FakeWidget(*a, **k)),
            patch("src.ui.completion_dialog.ttk.Button", side_effect=make_button),
            patch("PIL.ImageTk.PhotoImage", side_effect=lambda img, **_kw: f"photo:{id(img)}"),
        ):
            summary.unmeasured_downloads = 1
            dlg2 = DownloadCompleteDialog(
                _FakeWidget(),
                summary,
                output_dir=Path("D:/Out"),
                on_open_output=lambda p: opened_dirs.append(p),
                on_explore_again=lambda: explored.append("again"),
                gif_path=Path("nonexistent_missing.gif"),
            )
            # Missing GIF degrades cleanly to static banner with zero after() handles
            self.assertEqual(dlg2.stat_labels["Total Size"].cget("text"), "2.00 MB (incomplete)")
            self.assertIsNone(dlg2._anim_after_id)
            self.assertEqual(dlg2._frames, [])
            dlg2.btn_open_output.kwargs["command"]()
            self.assertEqual(opened_dirs, [Path("D:/Out/cdb_nonstory_export/run_1")])
            self.assertTrue(dlg2._closed)

            for path in DONE_GIF_PATHS:
                chooser = Mock(return_value=path)
                chosen = DownloadCompleteDialog(_FakeWidget(), summary, gif_chooser=chooser)
                chooser.assert_called_once_with(DONE_GIF_PATHS)
                self.assertEqual(chosen._gif_path, path)
                self.assertTrue(chosen._frames)
                chosen.close()
                self.assertFalse(chosen.window.active_afters)
            with tempfile.TemporaryDirectory() as tmp:
                corrupt = Path(tmp) / "broken.gif"
                corrupt.write_bytes(b"GIF89a")
                for backup in (DEFAULT_DONE_GIF_PATH, Path(tmp) / "missing.gif"):
                    with patch("src.ui.completion_dialog.DONE_GIF_PATHS", (corrupt, backup)):
                        fallback = DownloadCompleteDialog(_FakeWidget(), summary, gif_chooser=lambda paths: paths[0])
                        self.assertEqual(fallback._gif_path, backup)
                        self.assertEqual(bool(fallback._frames), backup.is_file())
                        self.assertEqual(len(fallback.window.active_afters), int(backup.is_file()))
                        fallback.close()

            dlg3 = DownloadCompleteDialog(
                _FakeWidget(),
                DatamineSummary(downloaded=1),
                output_dir=Path("D:/Out"),
                on_open_output=lambda p: opened_dirs.append(p),
                on_explore_again=lambda: explored.append("again"),
                gif_path=Path("nonexistent_missing.gif"),
            )
            dlg3.btn_explore_again.kwargs["command"]()
            self.assertEqual(explored, ["again"])
            self.assertTrue(dlg3._closed)

    def test_header_cleanup_options_menu_and_footer_minimize_button(self) -> None:
        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable in this environment: {exc}")

        try:
            with patch(
                "src.gui.RuntimeSettings.load",
                return_value=RuntimeSettings(version=10071800),
            ):
                app = KyoukaAssetExplorerApp(root)
            root.update_idletasks()

            # Header Open Folder button removed
            self.assertFalse(hasattr(app, "btn_open_output_folder"))

            # Options menu keeps alias entries intact and adds Open Output Folder... & Exit Kyouka
            labels = []
            end_idx = app.options_menu.index("end")
            self.assertIsNotNone(end_idx)
            for i in range(int(end_idx) + 1):
                if app.options_menu.type(i) == "command":
                    labels.append((i, app.options_menu.entrycget(i, "label")))
            self.assertEqual(labels[0], (0, "Edit User Aliases (user_aliases.json)..."))
            self.assertEqual(labels[1], (1, "Open Alias Folder..."))
            self.assertEqual(labels[2], (3, "Reload Aliases"))
            self.assertEqual(labels[3], (5, "Open Output Folder..."))
            self.assertEqual(labels[4], (7, "Exit Kyouka"))
            self.assertEqual(app.options_menu.type(6), "separator")

            # Tooltip lookup covers new Options menu entries
            with patch.object(app.options_menu, "index", return_value=5):
                self.assertIn(
                    "output directory",
                    app._options_menu_tooltip_text(SimpleNamespace(x=5, y=5)).casefold(),
                )
            with patch.object(app.options_menu, "index", return_value=7):
                self.assertIn(
                    "exit",
                    app._options_menu_tooltip_text(SimpleNamespace(x=5, y=5)).casefold(),
                )

            # Footer Minimize to Tray button toggles cleanly with _set_busy
            self.assertEqual(str(app.btn_minimize_tray.cget("text")), "Minimize to Tray")
            self.assertEqual(str(app.btn_minimize_tray.cget("state")), "disabled")
            app._set_busy(True)
            self.assertEqual(str(app.btn_minimize_tray.cget("state")), "normal")
            self.assertEqual(str(app.btn_cancel.cget("state")), "normal")
            app._set_busy(False)
            self.assertEqual(str(app.btn_minimize_tray.cget("state")), "disabled")

            # Settings checkboxes have explicit tooltips
            for widget in (app.set_minimize_tray_check, app.set_bring_front_check):
                self.assertIn(widget, app._explicit_widget_tooltips)
                self.assertTrue(app._tooltip_widget_text(widget).strip())
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass

    def test_tray_controller_pystray_absent_and_active_lifecycle(self) -> None:
        enqueued: list[str] = []

        # 1. Missing pystray -> show() returns False cleanly, app falls back to iconify()
        def _raise_import():
            raise ImportError("No module named 'pystray'")

        ctrl_missing = TrayController(
            on_enqueue_action=enqueued.append,
            pystray_loader=_raise_import,
        )
        self.assertFalse(ctrl_missing.show())
        self.assertFalse(ctrl_missing.is_active)

        app = object.__new__(KyoukaAssetExplorerApp)
        app.root = Mock()
        app._tray_controller = ctrl_missing
        app._in_tray = False
        KyoukaAssetExplorerApp._minimize_to_tray(app)
        app.root.iconify.assert_called_once()
        self.assertFalse(app._in_tray)

        # 2. Active mocked pystray -> exposes Restore Kyouka (default) & Quit / Exit Kyouka
        created_icons: list[object] = []

        class _FakeMenuItem:
            def __init__(self, text, action, default=False) -> None:
                self.text = text
                self.action = action
                self.default = default

        class _FakeMenu:
            def __init__(self, *items) -> None:
                self.items = items

        class _FakeIcon:
            def __init__(self, name, image, title, menu) -> None:
                self.name = name
                self.image = image
                self.title = title
                self.menu = menu
                self.visible = True
                self.started = False
                self.stopped = False
                self.notifications: list[tuple[str, str]] = []
                created_icons.append(self)

            def run_detached(self) -> None:
                self.started = True

            def notify(self, message: str, title: str) -> None:
                self.notifications.append((title, message))

            def stop(self) -> None:
                self.stopped = True

        fake_pystray = SimpleNamespace(
            Menu=_FakeMenu,
            MenuItem=_FakeMenuItem,
            Icon=_FakeIcon,
        )
        ctrl = TrayController(
            on_enqueue_action=enqueued.append,
            pystray_loader=lambda: fake_pystray,
        )
        self.assertTrue(ctrl.show())
        self.assertTrue(ctrl.is_active)
        icon = created_icons[0]
        self.assertTrue(icon.started)
        self.assertEqual(len(icon.menu.items), 2)
        self.assertEqual(icon.menu.items[0].text, "Restore Kyouka")
        self.assertTrue(icon.menu.items[0].default)
        self.assertEqual(icon.menu.items[1].text, "Quit / Exit Kyouka")

        # Tray callbacks run from worker/tray thread -> only enqueue pure tokens
        icon.menu.items[0].action(icon, icon.menu.items[0])
        icon.menu.items[1].action(icon, icon.menu.items[1])
        self.assertEqual(enqueued, [TRAY_ACTION_RESTORE, TRAY_ACTION_QUIT])

        # Notification works while active and stop() clears icon cleanly
        self.assertTrue(ctrl.notify("Kyouka", "Done"))
        self.assertEqual(icon.notifications, [("Kyouka", "Done")])
        ctrl.stop()
        self.assertTrue(icon.stopped)
        self.assertFalse(ctrl.is_active)
        # Idempotent stop
        ctrl.stop()

        # 3. If root.withdraw() raises after tray.show() succeeded -> rolls back tray and iconifies
        app_withdraw_fail = object.__new__(KyoukaAssetExplorerApp)
        app_withdraw_fail.root = Mock()
        app_withdraw_fail.root.withdraw.side_effect = tk.TclError("cannot withdraw")
        app_withdraw_fail._tray_controller = ctrl
        app_withdraw_fail._in_tray = False
        KyoukaAssetExplorerApp._minimize_to_tray(app_withdraw_fail)
        self.assertFalse(app_withdraw_fail._in_tray)
        self.assertFalse(ctrl.is_active)
        app_withdraw_fail.root.iconify.assert_called_once()

    def test_close_state_machine_matrix_and_force_quit_drain(self) -> None:
        # Pure matrix verification: {idle, busy} x {minimize_to_tray_on_close} x {force_quit}
        expected = {
            (False, False, False): CLOSE_ACTION_EXIT,
            (False, True, False): CLOSE_ACTION_MINIMIZE_TO_TRAY,
            (True, False, False): CLOSE_ACTION_PROMPT_BUSY,
            (True, True, False): CLOSE_ACTION_MINIMIZE_TO_TRAY,
            (False, False, True): CLOSE_ACTION_EXIT,
            (False, True, True): CLOSE_ACTION_EXIT,
            (True, False, True): CLOSE_ACTION_CANCEL_AND_EXIT,
            (True, True, True): CLOSE_ACTION_CANCEL_AND_EXIT,
        }
        for (busy, min_on_close, force_quit), want in expected.items():
            with self.subTest(busy=busy, min_on_close=min_on_close, force_quit=force_quit):
                self.assertEqual(
                    resolve_close_action(
                        busy=busy,
                        minimize_to_tray_on_close=min_on_close,
                        force_quit=force_quit,
                    ),
                    want,
                )

        # GUI integration for busy prompt Yes -> minimize to tray
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = True
        app._close_when_idle = False
        app._in_tray = False
        app.settings = RuntimeSettings(minimize_to_tray_on_close=False)
        app.root = Mock()
        app._minimize_to_tray = Mock()
        app._request_cancel = Mock()
        with patch("src.gui.messagebox.askyesnocancel", return_value=True):
            KyoukaAssetExplorerApp._on_close(app)
        app._minimize_to_tray.assert_called_once()
        app._request_cancel.assert_not_called()
        app.root.destroy.assert_not_called()

        # GUI integration for force_quit=True when busy -> stops tray, cancels, drains before destroy
        app2 = object.__new__(KyoukaAssetExplorerApp)
        app2._busy = True
        app2._close_when_idle = False
        app2._in_tray = True
        app2._cancel_event = threading.Event()
        app2.stage_var = _FakeVar("Running")
        app2._append_log = Mock()
        app2._tray_controller = Mock()
        callbacks = []

        class _DrainRoot:
            destroyed = False

            def winfo_exists(self) -> bool:
                return not self.destroyed

            def after(self, _ms: int, fn) -> None:
                callbacks.append(fn)

            def destroy(self) -> None:
                self.destroyed = True

        app2.root = _DrainRoot()
        app2.settings = RuntimeSettings(minimize_to_tray_on_close=True)
        KyoukaAssetExplorerApp._on_close(app2, force_quit=True)
        app2._tray_controller.stop.assert_called()
        self.assertTrue(app2._cancel_event.is_set())
        self.assertFalse(app2.root.destroyed)
        app2._busy = False
        callbacks.pop(0)()
        self.assertTrue(app2.root.destroyed)

    def test_completion_attention_policy_and_tray_restore_queue_handling(self) -> None:
        self.assertEqual(
            resolve_completion_attention(in_tray=False, is_minimized=False, bring_to_front_on_finish=False),
            {"restore_window": False, "send_tray_toast": False, "flash_taskbar": False, "defer_dialog_until_restore": False},
        )
        self.assertEqual(
            resolve_completion_attention(in_tray=True, is_minimized=False, bring_to_front_on_finish=False),
            {"restore_window": False, "send_tray_toast": True, "flash_taskbar": False, "defer_dialog_until_restore": True},
        )
        self.assertEqual(
            resolve_completion_attention(in_tray=False, is_minimized=True, bring_to_front_on_finish=False),
            {"restore_window": False, "send_tray_toast": False, "flash_taskbar": True, "defer_dialog_until_restore": True},
        )
        self.assertEqual(
            resolve_completion_attention(in_tray=True, is_minimized=False, bring_to_front_on_finish=True),
            {"restore_window": True, "send_tray_toast": False, "flash_taskbar": False, "defer_dialog_until_restore": False},
        )

        # In tray + bring_to_front_on_finish=False -> toast only (no flash), no deiconify/lift, defers dialog until tray_restore
        app = object.__new__(KyoukaAssetExplorerApp)
        app.root = Mock()
        app.root.state.return_value = "withdrawn"
        app.settings = RuntimeSettings(bring_to_front_on_finish=False)
        app._in_tray = True
        app._busy = False
        app._close_when_idle = False
        app._run_started_monotonic = 10.0
        app._pending_completion_data = None
        app._tray_controller = Mock()
        app._refresh_failed_table = Mock()
        app._append_log = Mock()
        app._show_completion_dialog = Mock()
        app.stats_var = _FakeVar("")
        app.stage_var = _FakeVar("")
        app.progress_bar = Mock()
        app.progress_pct_var = _FakeVar("")
        app._ui_queue = __import__("queue").Queue()
        app._ui_control_queue = __import__("queue").SimpleQueue()
        app._dropped_ui_events = 0
        app._set_busy = Mock()

        summary = DatamineSummary(downloaded=4, skipped=1, converted=2)
        with (
            patch("src.gui.flash_window") as mock_flash,
            patch("src.gui.time.monotonic", return_value=12.5),
        ):
            KyoukaAssetExplorerApp._on_pipeline_finished(app, summary)

        app._tray_controller.notify.assert_called_once()
        mock_flash.assert_not_called()
        app.root.deiconify.assert_not_called()
        app.root.lift.assert_not_called()
        app._show_completion_dialog.assert_not_called()
        self.assertIsNotNone(app._pending_completion_data)

        # Simulate tray restore token arriving via _ui_control_queue -> restores and surfaces dialog
        KyoukaAssetExplorerApp._queue_ui_event(app, TRAY_ACTION_RESTORE, None)
        KyoukaAssetExplorerApp._drain_queue(app)
        app._tray_controller.stop.assert_called_once()
        app.root.deiconify.assert_called_once()
        app.root.lift.assert_called_once()
        app._show_completion_dialog.assert_called_once()
        self.assertFalse(app._in_tray)
        self.assertIsNone(app._pending_completion_data)

        # Taskbar-minimized (iconic) + in_tray=False + bring_to_front_on_finish=False:
        # flashes taskbar, does NOT create DownloadCompleteDialog / grab_set, defers until <Map> restore
        app._in_tray = False
        app.root.state.return_value = "iconic"
        app._pending_completion_data = None
        app._show_completion_dialog.reset_mock()
        app._tray_controller.notify.reset_mock()
        with (
            patch("src.gui.flash_window") as mock_flash_min,
            patch("src.gui.DownloadCompleteDialog") as mock_dlg_cls,
            patch("src.gui.time.monotonic", return_value=15.0),
        ):
            KyoukaAssetExplorerApp._on_pipeline_finished(app, summary)
        mock_flash_min.assert_called_once_with(app.root)
        mock_dlg_cls.assert_not_called()
        app._tray_controller.notify.assert_not_called()
        app._show_completion_dialog.assert_not_called()
        self.assertIsNotNone(app._pending_completion_data)

        # Child widget <Map> events must be ignored; root <Map> while normal surfaces dialog once
        app.root.state.return_value = "normal"
        KyoukaAssetExplorerApp._on_root_mapped(app, SimpleNamespace(widget=Mock()))
        app._show_completion_dialog.assert_not_called()
        self.assertIsNotNone(app._pending_completion_data)

        KyoukaAssetExplorerApp._on_root_mapped(app, SimpleNamespace(widget=app.root))
        app._show_completion_dialog.assert_called_once()
        self.assertIsNone(app._pending_completion_data)

        # Opt-in bring_to_front_on_finish=True -> clears stale pending data before restore and opens new dialog once
        app._in_tray = True
        app.root.state.return_value = "withdrawn"
        app._pending_completion_data = (DatamineSummary(downloaded=99), 99.0)
        app.settings = RuntimeSettings(bring_to_front_on_finish=True)
        app._show_completion_dialog.reset_mock()
        app.root.deiconify.reset_mock()
        app.root.lift.reset_mock()
        with patch("src.gui.flash_window") as mock_flash2:
            KyoukaAssetExplorerApp._on_pipeline_finished(app, summary)
        mock_flash2.assert_not_called()
        app.root.deiconify.assert_called_once()
        app.root.lift.assert_called_once()
        app._show_completion_dialog.assert_called_once()
        self.assertIs(app._show_completion_dialog.call_args[0][0], summary)
        self.assertIsNone(app._pending_completion_data)

        # Non-Windows flash_window is a safe no-op
        with patch("src.ui.tray_controller.os.name", "posix"):
            self.assertFalse(flash_window(Mock()))

    def test_new_background_run_and_close_when_idle_invalidate_stale_pending_completion_data(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.root = Mock()
        app.root.state.return_value = "normal"
        app.settings = RuntimeSettings(bring_to_front_on_finish=False)
        app._busy = False
        app._in_tray = False
        app._close_when_idle = False
        app._cancel_event = threading.Event()
        app._pipeline_download_progress = None
        app._pending_completion_data = (DatamineSummary(downloaded=7), 3.0)
        app._run_started_monotonic = None
        app._set_busy = Mock()
        app.progress_bar = Mock()
        app.progress_pct_var = _FakeVar("")
        app._ui_queue = __import__("queue").Queue()
        app._ui_control_queue = __import__("queue").SimpleQueue()
        app._dropped_ui_events = 0
        app._refresh_failed_table = Mock()
        app._append_log = Mock()
        app._show_completion_dialog = Mock()
        app.stats_var = _FakeVar("")
        app.stage_var = _FakeVar("")

        gate = threading.Event()

        def _worker_task(_cb, _cancel):
            gate.wait(timeout=1.0)
            return "ok"

        KyoukaAssetExplorerApp._run_in_background(app, _worker_task)
        self.assertIsNone(app._pending_completion_data)
        gate.set()
        if app._worker_thread is not None:
            app._worker_thread.join(timeout=2.0)

        # Even if _on_root_mapped fires later, stale summary cannot surface
        KyoukaAssetExplorerApp._on_root_mapped(app, SimpleNamespace(widget=app.root))
        app._show_completion_dialog.assert_not_called()

        # _close_when_idle early return in _on_pipeline_finished clears pending data
        app._close_when_idle = True
        app._pending_completion_data = (DatamineSummary(downloaded=8), 4.0)
        KyoukaAssetExplorerApp._on_pipeline_finished(app, DatamineSummary(downloaded=1))
        self.assertIsNone(app._pending_completion_data)
        app._show_completion_dialog.assert_not_called()

    def test_runtime_settings_round_trip_and_validation_for_tray_flags(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = Path(td) / "kyouka_config.json"
            s = RuntimeSettings(
                minimize_to_tray_on_close=True,
                bring_to_front_on_finish=True,
            )
            s.save(cfg_path)
            loaded = RuntimeSettings.load(cfg_path)
            self.assertTrue(loaded.minimize_to_tray_on_close)
            self.assertTrue(loaded.bring_to_front_on_finish)

            # Corrupt non-boolean values fall back safely to False
            cfg_path.write_text(
                '{"minimize_to_tray_on_close": "yes", "bring_to_front_on_finish": 123}',
                encoding="utf-8",
            )
            sanitized = RuntimeSettings.load(cfg_path)
            self.assertFalse(sanitized.minimize_to_tray_on_close)
            self.assertFalse(sanitized.bring_to_front_on_finish)

    def test_real_tk_completion_dialog_done1_gif_and_explore_again_tab_switch(self) -> None:
        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable in this environment: {exc}")

        try:
            with patch(
                "src.gui.RuntimeSettings.load",
                return_value=RuntimeSettings(version=10071800),
            ):
                app = KyoukaAssetExplorerApp(root)
            app.notebook.select(app.log_tab)
            self.assertEqual(app.notebook.select(), str(app.log_tab))

            summary = DatamineSummary(
                total_targets=5,
                downloaded=4,
                skipped=1,
                converted=3,
            )
            app._run_started_monotonic = 1.0
            with patch("src.gui.time.monotonic", return_value=6.5):
                app._on_pipeline_finished(summary)

            dlg = app._completion_dialog
            self.assertIsNotNone(dlg)
            self.assertGreater(len(dlg._frames), 1)
            self.assertLessEqual(len(dlg._frames), MAX_GIF_FRAMES)
            self.assertIsNotNone(dlg._anim_after_id)
            root.update_idletasks()

            dlg.btn_explore_again.invoke()
            self.assertIsNone(app._completion_dialog)
            self.assertEqual(dlg._frames, [])
            self.assertIsNone(dlg._anim_after_id)
            self.assertEqual(app.notebook.select(), str(app.download_tab))
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass

    def test_compact_grid_and_mapped_actions_at_150_percent(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.attributes("-alpha", 0.0)
        old_scale = root.tk.call("tk", "scaling")
        try:
            root.geometry("980x680")
            root.tk.call("tk", "scaling", 2.0)
            with (patch.object(tk.Toplevel, "winfo_screenheight", return_value=680),
                  patch.object(tk.Toplevel, "winfo_screenwidth", return_value=980)):
                for path in DONE_GIF_PATHS:
                    for cdb in (None, {"outcome": "success", "message": "long " * 140}):
                        summary = DatamineSummary(downloaded=12000, downloaded_bytes=1490000000,
                                                  content_filtered_bundles=12, cdb_post_summary=cdb)
                        dlg = DownloadCompleteDialog(root, summary, gif_path=path, grab=False)
                        dlg.window.attributes("-alpha", 0.0)
                        dlg.window.update()
                        self.assertTrue(dlg._frames)
                        self.assertLessEqual(dlg.banner_frame.winfo_width(), dlg._frames[0].width() + 18)
                        self.assertGreaterEqual(dlg.banner_frame.winfo_height(), dlg._frames[0].height())
                        self.assertLessEqual(dlg.window.winfo_width(), 940)
                        for widget in (*dlg.stat_labels.values(), dlg.btn_open_output, dlg.btn_explore_again):
                            self.assertTrue(widget.winfo_ismapped())
                            bottom = widget.winfo_rooty() + widget.winfo_height() - dlg.window.winfo_rooty()
                            self.assertLessEqual(bottom, dlg.window.winfo_height())
                            self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth())
                        dlg.close()
        finally:
            root.tk.call("tk", "scaling", old_scale)
            root.destroy()

    def test_completion_dialog_high_dpi_gif_cap_scrollable_cdb_and_bottom_first_actions(self) -> None:
        # 1. Dynamic DPI / screen-height GIF budget matrix (100%, 125%, 150%)
        self.assertEqual(compute_gif_budget(1080, has_cdb=False), (420, 200))
        self.assertEqual(compute_gif_budget(1080, has_cdb=True), (420, 200))
        self.assertEqual(compute_gif_budget(864, has_cdb=False), (420, 200))
        self.assertEqual(compute_gif_budget(864, has_cdb=True), (420, 176))
        self.assertEqual(compute_gif_budget(720, has_cdb=False), (420, 180))
        self.assertEqual(compute_gif_budget(720, has_cdb=True), (420, 140))

        # 2. Synthetic 600x320 GIF + 10-category CDB summary under simulated 150% DPI (720px height)
        with tempfile.TemporaryDirectory() as td:
            synth_gif = Path(td) / "big.gif"
            frames = [
                Image.new("RGBA", (600, 320), (140, 110, 200, 255)),
                Image.new("RGBA", (600, 320), (180, 130, 220, 255)),
            ]
            frames[0].save(
                synth_gif,
                save_all=True,
                append_images=frames[1:],
                duration=120,
                loop=0,
            )

            summary_10_cat = DatamineSummary(
                total_targets=1,
                downloaded=1,
                cdb_post_summary={
                    "outcome": "partial",
                    "first_failed_stage": "signature",
                    "reused_identical": False,
                    "sqlite_path": f"{td}/masterdata_master_0003.sqlite",
                    "export_nonstory": True,
                    "export_dir": f"{td}/cdb_nonstory_export/run_20261208_150000",
                    "total_exported_entries": 1000,
                    "by_category": {
                        cat: {"exported_entries": 100}
                        for cat in (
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
                        )
                    },
                    "category_statuses": {"caravan": "optional_missing"},
                    "warnings": ["Optional table caravan_dish absent."],
                    "message": "Read-only export completed with skip_signature=True.",
                },
            )

            created_frames: list[_FakeWidget] = []
            created_texts: list[_FakeWidget] = []
            captured_sizes: list[tuple[int, int]] = []

            class _FakeWin720(_FakeWidget):
                def winfo_screenheight(self) -> int:
                    return 720

            def _make_frame(*args, **kwargs):
                w = _FakeWidget(*args, **kwargs)
                created_frames.append(w)
                return w

            def _make_text(*args, **kwargs):
                w = _FakeWidget(*args, **kwargs)
                created_texts.append(w)
                return w

            with (
                patch("src.ui.completion_dialog.tk.Toplevel", side_effect=lambda *a, **k: _FakeWin720(*a, **k)),
                patch("src.ui.completion_dialog.tk.Frame", side_effect=_make_frame),
                patch("src.ui.completion_dialog.tk.Label", side_effect=lambda *a, **k: _FakeWidget(*a, **k)),
                patch("src.ui.completion_dialog.tk.Text", side_effect=_make_text),
                patch("src.ui.completion_dialog.ttk.Scrollbar", side_effect=lambda *a, **k: _FakeWidget(*a, **k)),
                patch("src.ui.completion_dialog.ttk.Button", side_effect=lambda *a, **k: _FakeWidget(*a, **k)),
                patch("PIL.ImageTk.PhotoImage", side_effect=lambda img, **_kw: captured_sizes.append(img.size) or f"p:{id(img)}"),
            ):
                dlg = DownloadCompleteDialog(
                    _FakeWidget(),
                    summary_10_cat,
                    elapsed_seconds=12.3,
                    output_dir=Path(td),
                    gif_path=synth_gif,
                )

                # Dynamic height cap (140px at 720px screen + CDB) applied preserving aspect ratio
                gif_sizes = captured_sizes[-len(dlg._frames):]
                self.assertEqual(dlg._gif_budget, (420, 140))
                self.assertEqual(len(gif_sizes), 2)
                for w_px, h_px in gif_sizes:
                    self.assertLessEqual(w_px, 420)
                    self.assertLessEqual(h_px, 140)
                    self.assertGreater(w_px, h_px)

                # Actions have a dedicated bottom row outside the scrollable details.
                self.assertIs(dlg.actions_frame, created_frames[1])
                self.assertEqual(dlg.actions_frame.grid_options["row"], 5)

                # >6 line CDB summary uses bounded height=6 disabled tk.Text
                self.assertIsNone(dlg.cdb_detail_label)
                self.assertIsNotNone(dlg.cdb_detail_text)
                self.assertEqual(dlg.cdb_detail_text.kwargs.get("height"), 6)
                self.assertEqual(dlg.cdb_detail_text.configured.get("state"), "disabled")
                self.assertEqual(len(created_texts), 1)

                dlg.window.destroy()
                self.assertEqual(dlg._frames, [])
                self.assertIsNone(dlg._anim_after_id)

            # DPI-aware GIF budget: 150% DPI reduces height budget vs 100% DPI
            self.assertEqual(compute_gif_budget(1080, has_cdb=True, dpi_scale=1.0), (420, 200))
            self.assertEqual(compute_gif_budget(1080, has_cdb=True, dpi_scale=1.5), (420, 140))

            # Embedded newlines inside cdb_info["message"] trigger bounded height=6 tk.Text
            multiline_summary = DatamineSummary(
                total_targets=1,
                downloaded=1,
                cdb_post_summary={
                    "outcome": "partial",
                    "message": "Line 1\nLine 2\nLine 3\nLine 4\nLine 5\nLine 6",
                },
            )
            short_summary = DatamineSummary(
                total_targets=1,
                downloaded=1,
                cdb_post_summary={
                    "outcome": "complete",
                    "message": "All done.",
                },
            )
            with (
                patch("src.ui.completion_dialog.tk.Toplevel", side_effect=lambda *a, **k: _FakeWin720(*a, **k)),
                patch("src.ui.completion_dialog.tk.Frame", side_effect=_make_frame),
                patch("src.ui.completion_dialog.tk.Label", side_effect=lambda *a, **k: _FakeWidget(*a, **k)),
                patch("src.ui.completion_dialog.tk.Text", side_effect=_make_text),
                patch("src.ui.completion_dialog.ttk.Scrollbar", side_effect=lambda *a, **k: _FakeWidget(*a, **k)),
                patch("src.ui.completion_dialog.ttk.Button", side_effect=lambda *a, **k: _FakeWidget(*a, **k)),
            ):
                dlg_multi = DownloadCompleteDialog(
                    _FakeWidget(),
                    multiline_summary,
                    gif_path=Path("nonexistent_missing.gif"),
                )
                self.assertIsNone(dlg_multi.cdb_detail_label)
                self.assertIsNotNone(dlg_multi.cdb_detail_text)
                dlg_multi.window.destroy()

                dlg_short = DownloadCompleteDialog(
                    _FakeWidget(),
                    short_summary,
                    gif_path=Path("nonexistent_missing.gif"),
                )
                self.assertIsNotNone(dlg_short.cdb_detail_label)
                self.assertIsNone(dlg_short.cdb_detail_text)
                dlg_short.window.destroy()

            # 3. Real-Tk verification for zero-clipping & read-only scrollable CDB text
            try:
                root = tk.Tk()
                try:
                    root.attributes("-alpha", 0.0)
                except tk.TclError:
                    root.withdraw()
            except tk.TclError as exc:
                self.skipTest(f"Real Tk display unavailable: {exc}")
            try:
                with patch.object(tk.Toplevel, "winfo_screenheight", return_value=720):
                    real_dlg = DownloadCompleteDialog(
                        root,
                        summary_10_cat,
                        elapsed_seconds=15.0,
                        output_dir=Path(td),
                        gif_path=synth_gif,
                        grab=False,
                    )
                    try:
                        real_dlg.window.attributes("-alpha", 0.0)
                    except tk.TclError:
                        pass
                    real_dlg.window.update()
                    self.assertIsNotNone(real_dlg.cdb_detail_text)
                    self.assertEqual(int(real_dlg.cdb_detail_text.cget("height")), 6)
                    self.assertEqual(str(real_dlg.cdb_detail_text.cget("state")), "disabled")
                    self.assertEqual(int(real_dlg.actions_frame.grid_info()["row"]), 5)
                    self.assertEqual(real_dlg.btn_open_output.winfo_manager(), "grid")
                    self.assertEqual(real_dlg.btn_explore_again.winfo_manager(), "grid")
                    self.assertGreater(real_dlg.btn_open_output.winfo_reqheight(), 1)
                    self.assertGreater(real_dlg.btn_explore_again.winfo_reqheight(), 1)
                    self.assertLessEqual(real_dlg.window.winfo_reqheight(), 720 - 40)
                    if real_dlg.btn_open_output.winfo_ismapped():
                        dlg_h = real_dlg.window.winfo_height()
                        btn_bottom = (
                            real_dlg.btn_open_output.winfo_rooty()
                            - real_dlg.window.winfo_rooty()
                            + real_dlg.btn_open_output.winfo_height()
                        )
                        self.assertLessEqual(btn_bottom, dlg_h)
                    real_dlg.window.destroy()
                    root.update_idletasks()
                    self.assertEqual(real_dlg._frames, [])
                    self.assertIsNone(real_dlg._anim_after_id)
            finally:
                try:
                    root.destroy()
                except tk.TclError:
                    pass


if __name__ == "__main__":
    unittest.main()
