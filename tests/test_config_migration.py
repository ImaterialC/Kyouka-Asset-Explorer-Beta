"""Tests for Kyouka settings migration and compatibility."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import src.config as config_module


class SettingsMigrationTests(unittest.TestCase):
    def test_legacy_pae_settings_are_read_and_saved_as_kyouka(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            new_settings = root / "kyouka_config.json"
            legacy_settings = root / "pae_config.json"
            legacy_payload = {
                "output_dir": str(root / "existing_downloads"),
                "max_workers": 7,
                "enable_convert": False,
            }
            legacy_bytes = json.dumps(legacy_payload).encode("utf-8")
            legacy_settings.write_bytes(legacy_bytes)

            with (
                patch.object(config_module, "SETTINGS_PATH", new_settings),
                patch.object(config_module, "LEGACY_SETTINGS_PATH", legacy_settings),
            ):
                settings = config_module.RuntimeSettings.load(path=new_settings)
                self.assertEqual(settings.output_dir, legacy_payload["output_dir"])
                self.assertEqual(settings.max_workers, 7)
                self.assertFalse(settings.enable_convert)
                self.assertFalse(new_settings.exists())

                settings.save(path=new_settings)

            self.assertTrue(new_settings.is_file())
            self.assertEqual(legacy_settings.read_bytes(), legacy_bytes)
            saved = json.loads(new_settings.read_text(encoding="utf-8"))
            self.assertEqual(saved["output_dir"], legacy_payload["output_dir"])


if __name__ == "__main__":
    unittest.main()
