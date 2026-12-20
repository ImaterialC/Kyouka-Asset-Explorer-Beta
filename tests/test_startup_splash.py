from __future__ import annotations

import re
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import assets.splash as splash_mod
from src import __version__
from src.cli import _build_arg_parser
from src.gui import KyoukaAssetExplorerApp, launch_gui

REPO_ROOT = Path(__file__).resolve().parent.parent


class FakeValue:
    def __init__(self, value="") -> None:
        self.value = value

    def get(self):
        return self.value

    def set(self, value) -> None:
        self.value = value


class _FakeTk:
    def dooneevent(self, _flags: int) -> int:
        return 0


class _FakeToplevel:
    def __init__(self, _parent) -> None:
        self.tk = _FakeTk()
        self.destroyed = False
        self.geometry_value = ""

    def overrideredirect(self, _flag: bool) -> None:
        pass

    def attributes(self, *_args) -> None:
        pass

    def winfo_screenwidth(self) -> int:
        return 1920

    def winfo_screenheight(self) -> int:
        return 1080

    def geometry(self, value: str) -> None:
        self.geometry_value = value

    def winfo_exists(self) -> bool:
        return not self.destroyed

    def update_idletasks(self) -> None:
        pass

    def destroy(self) -> None:
        self.destroyed = True


class _FakeCanvas:
    def __init__(self, _master, **kwargs) -> None:
        self.kwargs = kwargs
        self.texts: list[tuple[tuple[float, float], dict]] = []
        self.rectangles: list[tuple[tuple[float, float, float, float], dict]] = []
        self.lines: list[tuple[tuple[float, float, float, float], dict]] = []
        self.items: dict[int, dict] = {}
        self._next_id = 1

    def pack(self, **_kwargs) -> None:
        pass

    def create_image(self, *_args, **_kwargs) -> int:
        item_id = self._next_id
        self._next_id += 1
        return item_id

    def create_rectangle(self, x0, y0, x1, y1, **kwargs) -> int:
        item_id = self._next_id
        self._next_id += 1
        self.rectangles.append(((x0, y0, x1, y1), kwargs))
        self.items[item_id] = {"coords": (x0, y0, x1, y1), **kwargs}
        return item_id

    def create_line(self, x0, y0, x1, y1, **kwargs) -> int:
        item_id = self._next_id
        self._next_id += 1
        self.lines.append(((x0, y0, x1, y1), kwargs))
        return item_id

    def create_text(self, x, y, **kwargs) -> int:
        item_id = self._next_id
        self._next_id += 1
        self.texts.append(((x, y), kwargs))
        self.items[item_id] = dict(kwargs)
        return item_id

    def itemconfigure(self, item_id: int, **kwargs) -> None:
        self.items.setdefault(item_id, {}).update(kwargs)

    def coords(self, item_id: int, *coords) -> None:
        self.items.setdefault(item_id, {})["coords"] = coords


class StartupSplashTests(unittest.TestCase):
    def test_reveal_precedes_idle_probe_without_timer(self) -> None:
        calls = []
        root = Mock()
        root.deiconify.side_effect = lambda: calls.append("reveal")
        root.after_idle.side_effect = lambda fn: calls.append(fn)
        splash = Mock()
        splash.close.side_effect = lambda: calls.append("close")
        app = Mock()
        with (
            patch("src.gui.tk.Tk", return_value=root),
            patch("src.gui.apply_window_icon"),
            patch("src.gui.KyoukaSplashScreen", return_value=splash),
            patch("src.gui.KyoukaAssetExplorerApp", return_value=app),
        ):
            launch_gui()
        self.assertEqual(calls, ["close", "reveal", app._start_automatic_probe])
        root.after.assert_not_called()
        root.mainloop.assert_called_once()

    def test_widget_failure_closes_splash_and_root(self) -> None:
        with (
            patch("src.gui.tk.Tk") as tk,
            patch("src.gui.apply_window_icon"),
            patch("src.gui.KyoukaSplashScreen") as splash,
            patch("src.gui.KyoukaAssetExplorerApp", side_effect=RuntimeError("widgets")),
        ):
            with self.assertRaisesRegex(RuntimeError, "widgets"):
                launch_gui()
        splash.return_value.close.assert_called_once()
        tk.return_value.destroy.assert_called_once()

    def test_pinned_application_version_is_displayed_by_splash_caller(self) -> None:
        self.assertRegex(__version__, r"^1\.0\.\d+$")
        self.assertEqual(splash_mod._load_app_version(), __version__)

    def test_splash_layout_matches_misora_compact_branding_and_creator_credit(self) -> None:
        self.assertEqual(splash_mod.BAR_HEIGHT, 96)
        with (
            patch.object(splash_mod.tk, "Toplevel", _FakeToplevel),
            patch.object(splash_mod.tk, "Canvas", _FakeCanvas),
            patch.object(splash_mod.KyoukaSplashScreen, "_load_artwork", lambda self: None),
        ):
            splash = splash_mod.KyoukaSplashScreen(parent=object())
            try:
                canvas = splash._canvas
                bar_coords, _bar_kw = canvas.rectangles[0]
                self.assertEqual(bar_coords, (0, splash_mod.HEIGHT - 96, splash_mod.WIDTH, splash_mod.HEIGHT))

                rendered_texts = [kw.get("text", "") for _pos, kw in canvas.texts]
                joined = "\n".join(rendered_texts)
                self.assertIn("PriconneRe:TL", joined)
                self.assertIn("Kyouka: Asset Explorer", joined)
                self.assertIn(f"Created by Cornelia · v{__version__}", joined)
                self.assertNotIn("vunknown", joined)

                splash.set_status("Checking TruthVersion...", 0.5)
                self.assertEqual(
                    canvas.items[splash._status_id]["text"],
                    "Checking TruthVersion...",
                )
            finally:
                splash.close()

    def test_cli_arg_parser_reports_live_version_not_stale_hardcoded_string(self) -> None:
        parser = _build_arg_parser()
        self.assertIn(f"v{__version__}", parser.description or "")
        self.assertIn("PriconneRe:TL", parser.description or "")
        self.assertIsNone(re.search(r"(?<![\d.])1\.0\.7(?!\d)", parser.description or ""))

    def test_launchers_avoid_stale_versions_and_eager_unitypy_import_probes(self) -> None:
        for name in ("run_gui.bat", "run_cli.bat", "run_gui.sh"):
            content = (REPO_ROOT / name).read_text(encoding="utf-8")
            with self.subTest(launcher=name):
                self.assertIsNone(re.search(r"(?<![\d.])1\.0\.7(?!\d)", content))
                self.assertIn("find_spec", content)
                self.assertNotIn('import requests, UnityPy', content)

    def test_startup_imports_do_not_eagerly_load_unitypy(self) -> None:
        code = (
            "import sys; "
            "import src.config; "
            "import src.asset_bundle; "
            "assert 'UnityPy' not in sys.modules, 'UnityPy was imported eagerly at startup'"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)


    def test_close_while_busy_waits_for_cancelled_worker_to_finish(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = True
        app._close_when_idle = False
        app._cancel_event = threading.Event()
        app.stage_var = FakeValue("Converting...")
        app._append_log = Mock()
        callbacks = []

        class FakeRoot:
            destroyed = False

            def winfo_exists(self) -> bool:
                return not self.destroyed

            def after(self, delay: int, callback) -> None:
                self.asserted_delay = delay
                callbacks.append(callback)

            def destroy(self) -> None:
                self.destroyed = True

        root = FakeRoot()
        app.root = root

        with patch("src.gui.messagebox.askyesnocancel", return_value=False):
            KyoukaAssetExplorerApp._on_close(app)

        self.assertTrue(app._cancel_event.is_set())
        self.assertTrue(app._close_when_idle)
        self.assertFalse(root.destroyed)
        self.assertEqual(len(callbacks), 1)

        app._busy = False
        callbacks.pop(0)()

        self.assertTrue(root.destroyed)

    def test_close_while_busy_can_be_declined_without_cancelling(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = True
        app._close_when_idle = False
        app._cancel_event = threading.Event()
        app.root = Mock()

        with patch("src.gui.messagebox.askyesnocancel", return_value=None):
            KyoukaAssetExplorerApp._on_close(app)

        self.assertFalse(app._cancel_event.is_set())
        self.assertFalse(app._close_when_idle)
        app.root.destroy.assert_not_called()


if __name__ == "__main__":
    unittest.main()
