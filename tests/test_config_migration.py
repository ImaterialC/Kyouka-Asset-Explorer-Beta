"""Tests for Kyouka settings migration and compatibility."""
from __future__ import annotations

import json
import multiprocessing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import src.config as config_module


def _save_settings(path, workers):
    settings = config_module.RuntimeSettings(max_workers=workers, output_dir=str(workers))
    for _ in range(5):
        settings.save(path)


class SettingsMigrationTests(unittest.TestCase):
    def test_spawned_saves_publish_one_complete_settings_object(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "kyouka_config.json"
            with multiprocessing.get_context("spawn").Pool(2, maxtasksperchild=1) as pool:
                pool.starmap_async(_save_settings, [(path, 2), (path, 3)]).get(timeout=30)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn(data["max_workers"], (2, 3))
            self.assertEqual(data["output_dir"], str(data["max_workers"]))
            self.assertEqual((path.parent / ".kyouka_config.json.lock").stat().st_size, 0)
            self.assertFalse(list(path.parent.glob("*.tmp")))


    def test_non_object_config_root_falls_back_without_crashing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "kyouka_config.json"
            for payload in ("[]", "null", "true", '"settings"'):
                with self.subTest(payload=payload):
                    path.write_text(payload, encoding="utf-8")
                    loaded = config_module.RuntimeSettings.load(path=path)
                    self.assertEqual(loaded, config_module.RuntimeSettings())

    def test_invalid_config_field_types_are_sanitized_individually(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "kyouka_config.json"
            path.write_text(
                json.dumps(
                    {
                        "output_dir": 5,
                        "vgmstream_path": [],
                        "usmtoolkit_path": {},
                        "enable_convert": "false",
                        "convert_audio": 1,
                        "max_workers": [],
                        "version": [],
                        "master_db_source": [],
                        "convert_text": False,
                        "max_convert_workers": 3,
                    }
                ),
                encoding="utf-8",
            )

            with (
                patch("src.config.available_cpu_count", return_value=8),
                patch.object(config_module.Config, "vgmstream_path", Path(temp_dir) / "missing-vgmstream"),
                patch.object(config_module.Config, "usmtoolkit_path", Path(temp_dir) / "missing-usmtoolkit"),
                patch("src.config.shutil.which", return_value=None),
            ):
                loaded = config_module.RuntimeSettings.load(path=path)
                self.assertIsNone(loaded.resolve_vgmstream_path())
                self.assertIsNone(loaded.resolve_usmtoolkit_path())

            self.assertEqual(loaded.output_dir, ".")
            self.assertEqual(loaded.vgmstream_path, "")
            self.assertEqual(loaded.usmtoolkit_path, "")
            self.assertFalse(loaded.enable_convert)
            self.assertFalse(loaded.convert_audio)
            self.assertEqual(loaded.max_workers, config_module.RuntimeSettings().max_workers)
            self.assertIsNone(loaded.version)
            self.assertEqual(loaded.master_db_source, "official_cdb")
            self.assertFalse(loaded.convert_text)
            self.assertEqual(loaded.max_convert_workers, 3)
            self.assertTrue(loaded.resolve_output_dir().is_absolute())

    def test_relative_output_path_is_anchored_to_application_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            app_root = Path(temp_dir)
            with patch.object(config_module, "APP_ROOT", app_root):
                settings = config_module.RuntimeSettings(output_dir="downloads/assets")
                self.assertEqual(
                    settings.resolve_output_dir(),
                    (app_root / "downloads" / "assets").resolve(),
                )

    def test_default_settings_file_is_absolute_and_independent_of_cwd(self) -> None:
        self.assertTrue(config_module.SETTINGS_PATH.is_absolute())
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings_path = root / "profile" / "kyouka_config.json"
            settings = config_module.RuntimeSettings(
                output_dir=str(root / "assets"), max_workers=9, read_timeout=91
            )
            with patch.object(config_module, "SETTINGS_PATH", settings_path):
                settings.save()
                with patch.object(Path, "cwd", return_value=root / "different-launch-folder"):
                    loaded = config_module.RuntimeSettings.load()
            self.assertEqual(loaded.output_dir, str(root / "assets"))
            self.assertEqual(loaded.max_workers, 9)
            self.assertEqual(loaded.read_timeout, 91)

    def test_runtime_state_file_is_adopted_from_legacy_working_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            app_root = root / "application"
            legacy_root = root / "old_launch_folder"
            legacy_root.mkdir()
            legacy_file = legacy_root / "versions.json"
            payload = '{"prd-priconne-redive.akamaized.net": 123456}'
            legacy_file.write_text(payload, encoding="utf-8")

            with (
                patch.object(config_module, "APP_ROOT", app_root),
                patch.object(Path, "cwd", return_value=legacy_root),
            ):
                resolved = config_module.runtime_state_path("versions.json")

            self.assertEqual(resolved, app_root / "versions.json")
            self.assertEqual(resolved.read_text(encoding="utf-8"), payload)
            # Migration leaves the previous copy intact as a recovery file.
            self.assertEqual(legacy_file.read_text(encoding="utf-8"), payload)

    def test_runtime_state_path_prefers_application_file_and_rejects_nested_names(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            app_root = root / "application"
            legacy_root = root / "legacy"
            app_root.mkdir()
            legacy_root.mkdir()
            canonical = app_root / "failed_tasks.json"
            canonical.write_text("[]", encoding="utf-8")
            (legacy_root / "failed_tasks.json").write_text(
                '[{"error":"old"}]', encoding="utf-8"
            )

            with (
                patch.object(config_module, "APP_ROOT", app_root),
                patch.object(Path, "cwd", return_value=legacy_root),
            ):
                resolved = config_module.runtime_state_path("failed_tasks.json")
                with self.assertRaises(ValueError):
                    config_module.runtime_state_path("../failed_tasks.json")

            self.assertEqual(resolved, canonical)
            self.assertEqual(resolved.read_text(encoding="utf-8"), "[]")

    def test_settings_round_trip_preserves_all_gui_options(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "kyouka_config.json"
            settings = config_module.RuntimeSettings(
                download_mode="redownload",
                enable_convert=True,
                convert_images=False,
                convert_text=False,
                convert_storydata=True,
                convert_audio=True,
                convert_video=True,
                image_format=".webp",
                max_workers=8,
                max_convert_workers=6,
                connect_timeout=33,
                read_timeout=88,
                max_retries=6,
                converter_timeout=260,
                version=123456,
                output_dir=str(Path(temp_dir) / "chosen output"),
                vgmstream_path="C:/tools/vgmstream.exe",
                usmtoolkit_path="C:/tools/UsmToolkit.exe",
                master_db_source="custom",
                master_db_custom_url="https://example.invalid/master.db",
            )
            settings.save(path=path)
            with patch("src.config.available_cpu_count", return_value=8):
                loaded = config_module.RuntimeSettings.load(path=path)
            for field_name in config_module.RuntimeSettings.__dataclass_fields__:
                with self.subTest(field=field_name):
                    self.assertEqual(
                        getattr(loaded, field_name), getattr(settings, field_name)
                    )

    def test_invalid_saved_image_format_does_not_reset_other_settings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "kyouka_config.json"
            path.write_text(
                json.dumps(
                    {
                        "image_format": ".png/../../../outside",
                        "max_workers": 7,
                        "output_dir": str(Path(temp_dir) / "chosen"),
                    }
                ),
                encoding="utf-8",
            )

            loaded = config_module.RuntimeSettings.load(path=path)

            self.assertEqual(loaded.image_format, ".png")
            self.assertEqual(loaded.max_workers, 7)
            self.assertEqual(loaded.output_dir, str(Path(temp_dir) / "chosen"))

    def test_save_rejects_unsupported_image_format(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "kyouka_config.json"
            settings = config_module.RuntimeSettings(
                image_format=".png/../../../outside",
                output_dir=temp_dir,
            )
            with self.assertRaisesRegex(ValueError, "Image format must be one of"):
                settings.save(path=path)
            self.assertFalse(path.exists())

    def test_normalize_image_format_accepts_only_supported_extensions(self) -> None:
        for value, expected in (
            (".png", ".png"),
            ("PNG", ".png"),
            ("webp", ".webp"),
            (".jpg", ".jpg"),
        ):
            with self.subTest(value=value):
                self.assertEqual(config_module.normalize_image_format(value), expected)

        for value in (".png/../../x", "../png", ".exe", ".jpeg", 7, False):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    config_module.normalize_image_format(value)

    def test_conversion_worker_count_is_clamped_when_loading_legacy_values(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "kyouka_config.json"
            path.write_text(json.dumps({"max_convert_workers": 99}), encoding="utf-8")
            with patch("src.config.available_cpu_count", return_value=8):
                loaded = config_module.RuntimeSettings.load(path=path)
            self.assertEqual(loaded.max_convert_workers, 8)

            path.write_text(json.dumps({"max_convert_workers": 0}), encoding="utf-8")
            with patch("src.config.available_cpu_count", return_value=8):
                loaded = config_module.RuntimeSettings.load(path=path)
            self.assertEqual(loaded.max_convert_workers, 1)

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
