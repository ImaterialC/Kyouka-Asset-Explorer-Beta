"""Regression coverage for actual process-based local conversion."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from src.config import Config, RuntimeSettings
from src.dataminer import Dataminer, _iter_worker_results


def _worker_pid_after_delay(delay: float) -> int:
    time.sleep(delay)
    return os.getpid()


class ProcessPoolSpawnTests(unittest.TestCase):
    def test_spawn_workers_run_tasks_in_separate_processes(self) -> None:
        results = list(
            _iter_worker_results(
                _worker_pid_after_delay,
                [0.35, 0.35],
                max_workers=2,
            )
        )
        self.assertEqual({index for index, _result, _error in results}, {0, 1})
        self.assertTrue(all(error is None for _index, _result, error in results))
        self.assertGreaterEqual(
            len({result for _index, result, _error in results}),
            2,
            "The spawn-based pool should run simultaneous tasks in separate processes.",
        )


@unittest.skipIf(sys.platform == "win32", "the executable Python stub is POSIX-specific")
class ConversionParallelismTests(unittest.TestCase):
    def test_local_video_conversion_uses_multiple_worker_processes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_dir = root / "raw"
            source_dir.mkdir()
            for name in ("movie_a.usm", "movie_b.usm"):
                (source_dir / name).write_bytes(b"fixture")

            pid_log = root / "worker-pids.txt"
            converter = root / "UsmToolkit"
            converter.write_text(
                """#!/usr/bin/env python3
import os
import sys
import time
from pathlib import Path

args = sys.argv
source = Path(args[args.index("-c") + 1])
output_dir = Path(args[args.index("-o") + 1])
output_dir.mkdir(parents=True, exist_ok=True)
with Path(os.environ["KYOUKA_TEST_WORKER_PID_LOG"]).open("a", encoding="utf-8") as log:
    log.write(str(os.getppid()) + "\\n")
time.sleep(0.7)
(output_dir / (source.stem + ".mp4")).write_bytes(b"converted")
""",
                encoding="utf-8",
            )
            converter.chmod(0o755)

            previous_log = os.environ.get("KYOUKA_TEST_WORKER_PID_LOG")
            os.environ["KYOUKA_TEST_WORKER_PID_LOG"] = str(pid_log)
            settings = RuntimeSettings(
                enable_convert=True,
                convert_video=True,
                max_convert_workers=2,
                usmtoolkit_path=str(converter),
                output_dir=str(root / "output"),
            )
            try:
                with patch.object(Config, "disable_multiprocessing", False):
                    summary = Dataminer.convert_local_files(
                        [source_dir],
                        settings=settings,
                    )
            finally:
                if previous_log is None:
                    os.environ.pop("KYOUKA_TEST_WORKER_PID_LOG", None)
                else:
                    os.environ["KYOUKA_TEST_WORKER_PID_LOG"] = previous_log

            self.assertFalse(summary.cancelled)
            self.assertEqual(summary.converted, 2)
            self.assertEqual(summary.failed_converts, 0)
            parent_pids = set(pid_log.read_text(encoding="utf-8").splitlines())
            self.assertGreaterEqual(
                len(parent_pids),
                2,
                "The two conversion tasks should run under separate worker processes.",
            )
            self.assertTrue((source_dir / "movie_a.mp4").is_file())
            self.assertTrue((source_dir / "movie_b.mp4").is_file())


if __name__ == "__main__":
    unittest.main()
