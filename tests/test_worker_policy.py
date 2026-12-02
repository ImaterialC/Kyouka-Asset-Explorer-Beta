from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.config import MAX_CONVERSION_WORKERS, RuntimeSettings, available_cpu_count


class WorkerPolicyTests(unittest.TestCase):
    def test_legacy_two_process_default_migrates_once_to_cpu_aware_value(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "kyouka_config.json"
            path.write_text(
                json.dumps({"max_workers": 4, "max_convert_workers": 2}),
                encoding="utf-8",
            )
            with patch("src.config.default_conversion_workers", return_value=5), patch(
                "src.config.available_cpu_count", return_value=8
            ):
                settings = RuntimeSettings.load(path)
            self.assertEqual(settings.max_convert_workers, 5)
            self.assertEqual(settings.worker_policy_version, 1)

            settings.save(path)
            with patch("src.config.default_conversion_workers", return_value=7), patch(
                "src.config.available_cpu_count", return_value=8
            ):
                reloaded = RuntimeSettings.load(path)
            self.assertEqual(reloaded.max_convert_workers, 5)
            self.assertEqual(reloaded.worker_policy_version, 1)

    def test_custom_legacy_conversion_worker_count_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "kyouka_config.json"
            path.write_text(
                json.dumps({"max_workers": 4, "max_convert_workers": 5}),
                encoding="utf-8",
            )
            with patch("src.config.default_conversion_workers", return_value=7), patch(
                "src.config.available_cpu_count", return_value=8
            ):
                settings = RuntimeSettings.load(path)
            self.assertEqual(settings.max_convert_workers, 5)
            self.assertEqual(settings.worker_policy_version, 1)

    def test_conversion_setting_is_clamped_to_cpu_affinity_and_safety_cap(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "kyouka_config.json"
            path.write_text(
                json.dumps({
                    "max_workers": 12,
                    "max_convert_workers": 99,
                    "worker_policy_version": 1,
                }),
                encoding="utf-8",
            )
            with patch("src.config.available_cpu_count", return_value=4):
                settings = RuntimeSettings.load(path)
            self.assertEqual(settings.max_workers, 12)
            self.assertEqual(settings.max_convert_workers, 4)
            self.assertEqual(MAX_CONVERSION_WORKERS, 8)

    def test_available_cpu_count_never_returns_zero(self) -> None:
        with patch("src.config.os.cpu_count", return_value=None), patch.object(
            __import__("src.config", fromlist=["os"]).os,
            "sched_getaffinity",
            None,
            create=True,
        ), patch("ctypes.WinDLL", side_effect=OSError("affinity unavailable"), create=True):
            self.assertEqual(available_cpu_count(), 1)


if __name__ == "__main__":
    unittest.main()
