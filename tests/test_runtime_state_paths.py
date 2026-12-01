from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import version_finder
from src.config import PricoHost
from src.dataminer import Dataminer


class RuntimeStatePathTests(unittest.TestCase):
    def test_truthversion_cache_reads_legacy_cwd_and_migrates_to_app_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            app_root = root / "application"
            legacy_root = root / "previous_launcher_folder"
            legacy_root.mkdir()
            legacy = legacy_root / "versions.json"
            payload = {PricoHost.JP.value: 10071800}
            legacy.write_text(json.dumps(payload), encoding="utf-8")

            with (
                patch("src.config.APP_ROOT", app_root),
                patch.object(Path, "cwd", return_value=legacy_root),
            ):
                cached = version_finder.get_cached_version(PricoHost.JP)

            self.assertEqual(cached, 10071800)
            self.assertEqual(
                json.loads((app_root / "versions.json").read_text(encoding="utf-8")),
                payload,
            )
            self.assertTrue(legacy.is_file())

    def test_truthversion_updates_are_saved_under_app_root_not_launch_folder(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            app_root = root / "application"
            launch_root = root / "different_working_directory"
            launch_root.mkdir()

            with (
                patch("src.config.APP_ROOT", app_root),
                patch.object(Path, "cwd", return_value=launch_root),
                patch(
                    "src.version_finder.find_version_fallback",
                    return_value=10071800,
                ),
                patch("src.version_finder.find_version", return_value=10071810),
            ):
                detected = version_finder.get_latest_version(PricoHost.JP)

            self.assertEqual(detected, 10071810)
            self.assertTrue((app_root / "versions.json").is_file())
            self.assertFalse((launch_root / "versions.json").exists())
            self.assertEqual(
                json.loads((app_root / "versions.json").read_text(encoding="utf-8"))[
                    PricoHost.JP.value
                ],
                10071810,
            )

    def test_failed_download_records_migrate_merge_and_clear_in_app_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            app_root = root / "application"
            legacy_root = root / "previous_launcher_folder"
            legacy_root.mkdir()
            legacy = legacy_root / "failed_tasks.json"
            legacy_payload = [{"kind": "asset_bundle", "name": "old.unity3d"}]
            legacy.write_text(json.dumps(legacy_payload), encoding="utf-8")

            with (
                patch("src.config.APP_ROOT", app_root),
                patch.object(Path, "cwd", return_value=legacy_root),
            ):
                self.assertEqual(Dataminer.load_failed_records(), legacy_payload)
                canonical = app_root / "failed_tasks.json"
                self.assertTrue(canonical.is_file())

                replacement = [{"kind": "sound", "name": "voice.awb"}]
                Dataminer._save_failed_records(replacement)
                self.assertEqual(
                    json.loads(canonical.read_text(encoding="utf-8")),
                    [*legacy_payload, *replacement],
                    "Saving a new failure must not erase an unrelated unresolved task.",
                )

                Dataminer.clear_failed_records()
                self.assertFalse(canonical.exists())

            # The old copy is intentionally retained for manual recovery.
            self.assertTrue(legacy.is_file())
            self.assertEqual(
                json.loads(legacy.read_text(encoding="utf-8")),
                legacy_payload,
            )


if __name__ == "__main__":
    unittest.main()
