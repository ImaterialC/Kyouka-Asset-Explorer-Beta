from __future__ import annotations

import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from src.process_control import ExternalProcessCancelledError, run_external_process


class ExternalProcessCancellationTests(unittest.TestCase):
    def test_cancel_event_stops_an_already_running_process(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            marker = Path(temp_dir) / "converter-started.txt"
            marker_literal = repr(str(marker))
            script = (
                "from pathlib import Path; import time; "
                f"Path({marker_literal}).write_text('started', encoding='utf-8'); "
                "time.sleep(30)"
            )
            cancel_event = threading.Event()
            marker_deadline = time.monotonic() + 6.0

            def request_cancel_after_child_starts() -> None:
                while time.monotonic() < marker_deadline:
                    if marker.is_file():
                        cancel_event.set()
                        return
                    time.sleep(0.02)
                cancel_event.set()

            monitor = threading.Thread(target=request_cancel_after_child_starts, daemon=True)
            monitor.start()
            started_at = time.monotonic()
            with self.assertRaisesRegex(ExternalProcessCancelledError, "process tree"):
                run_external_process(
                    [sys.executable, "-c", script],
                    timeout=60,
                    cancel_event=cancel_event,
                )
            monitor.join(timeout=1.0)

            self.assertTrue(marker.is_file(), "The test child did not reach its running state.")
            self.assertTrue(cancel_event.is_set())
            self.assertLess(
                time.monotonic() - started_at,
                8.0,
                "The active converter should stop well before its 60-second timeout.",
            )

    def test_pre_cancelled_process_is_not_started(self) -> None:
        cancel_event = threading.Event()
        cancel_event.set()
        with (
            patch("src.process_control.subprocess.Popen") as popen,
            self.assertRaises(ExternalProcessCancelledError),
        ):
            run_external_process(
                [sys.executable, "-c", "pass"],
                timeout=10,
                cancel_event=cancel_event,
            )
        popen.assert_not_called()

    def test_converter_timeout_stops_process_and_preserves_timeout_error(self) -> None:
        started_at = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            run_external_process(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                timeout=0.3,
                cancel_event=threading.Event(),
            )
        self.assertLess(time.monotonic() - started_at, 4.0)


if __name__ == "__main__":
    unittest.main()
