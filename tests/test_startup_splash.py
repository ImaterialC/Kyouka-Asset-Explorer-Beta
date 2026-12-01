from __future__ import annotations

import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.gui import (
    KyoukaAssetExplorerApp,
    SPLASH_STARTUP_TIMEOUT_SECONDS,
    _should_dismiss_startup_splash,
)
from src import __version__


class FakeValue:
    def __init__(self, value="") -> None:
        self.value = value

    def get(self):
        return self.value

    def set(self, value) -> None:
        self.value = value


class StartupSplashTests(unittest.TestCase):
    def test_splash_waits_for_truth_version_or_timeout(self) -> None:
        self.assertFalse(
            _should_dismiss_startup_splash(False, SPLASH_STARTUP_TIMEOUT_SECONDS - 0.1)
        )
        self.assertTrue(
            _should_dismiss_startup_splash(False, SPLASH_STARTUP_TIMEOUT_SECONDS)
        )
        self.assertTrue(_should_dismiss_startup_splash(True, 0.0))

    def test_version_detection_marks_startup_ready_after_truth_version_arrives(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._startup_ready = False
        app._startup_truth_version = None
        app._startup_status = "Detecting..."
        app._busy = False
        app._dm_lock = threading.Lock()
        app._dm = object()
        app.version_var = FakeValue()
        app.stage_var = FakeValue()
        app.progress_pct_var = FakeValue()
        app.progress_bar = Mock()

        def run_task(task_fn, *, on_done=None, on_error=None):
            callbacks = SimpleNamespace(on_stage=Mock(), on_log=Mock())
            try:
                result = task_fn(callbacks, threading.Event())
            except Exception as exc:
                if on_error is not None:
                    on_error(exc)
            else:
                if on_done is not None:
                    on_done(result)

        app._run_in_background = run_task

        with patch(
            "src.gui.version_finder.get_latest_version",
            return_value=10071810,
        ):
            KyoukaAssetExplorerApp._start_version_detection(
                app,
                silent_if_cached=True,
            )

        self.assertTrue(app._startup_ready)
        self.assertEqual(app._startup_truth_version, 10071810)
        self.assertEqual(app.version_var.get(), "10071810")
        self.assertEqual(app.stage_var.get(), "Ready (TruthVersion 10071810).")
        self.assertIn("Ready", app._startup_status)

    def test_pinned_application_version_is_displayed_by_splash_caller(self) -> None:
        self.assertRegex(__version__, r"^1\.0\.\d+$")


if __name__ == "__main__":
    unittest.main()
