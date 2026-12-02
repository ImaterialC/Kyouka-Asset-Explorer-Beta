from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.preset_store import delete_user_preset, load_user_presets, save_user_preset


class UserPresetStoreTests(unittest.TestCase):
    def test_save_and_reload_preserves_filters_and_download_choices(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "presets.json"
            saved = save_user_preset(
                "My Story Translation",
                {
                    "manifest_filter": "story|hatsune",
                    "assetbundle_filter": "storydata",
                    "file_filter": "",
                    "except_filter": "test,old",
                    "literal": False,
                    "asset_content_profile": "text_story",
                    "skip_unindexed_content_bundles": False,
                    "download_mode": "skip",
                    "enable_convert": True,
                    "convert_images": False,
                    "convert_text": True,
                    "convert_storydata": True,
                    "convert_spine": False,
                    "convert_audio": False,
                    "convert_video": False,
                },
                path,
            )

            loaded = load_user_presets(path)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["id"], saved["id"])
            self.assertEqual(loaded[0]["manifest_filter"], "story|hatsune")
            self.assertEqual(loaded[0]["except_filter"], "test,old")
            self.assertTrue(loaded[0]["enable_convert"])
            self.assertFalse(loaded[0]["convert_images"])
            self.assertTrue(loaded[0]["convert_storydata"])

    def test_saved_delta_recipe_preserves_scope_and_media_choice(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "presets.json"
            saved = save_user_preset(
                "Events only delta",
                {
                    "preset_kind": "delta",
                    "delta_scope": "event",
                    "delta_include_media": True,
                },
                path,
            )
            loaded = load_user_presets(path)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(saved["preset_kind"], "delta")
            self.assertEqual(loaded[0]["preset_kind"], "delta")
            self.assertEqual(loaded[0]["delta_scope"], "event")
            self.assertTrue(loaded[0]["delta_include_media"])

    def test_duplicate_names_are_rejected_case_insensitively(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "presets.json"
            save_user_preset("Story", {"manifest_filter": "story"}, path)
            with self.assertRaisesRegex(ValueError, "already exists"):
                save_user_preset("story", {"manifest_filter": "other"}, path)

    def test_invalid_regex_and_overlong_filters_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "presets.json"
            with self.assertRaises(ValueError):
                save_user_preset("Broken", {"manifest_filter": "["}, path)
            with self.assertRaises(ValueError):
                save_user_preset("Too Long", {"manifest_filter": "x" * 513}, path)
            self.assertEqual(load_user_presets(path), [])

    def test_delete_removes_only_selected_saved_recipe(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "presets.json"
            first = save_user_preset("One", {"manifest_filter": "story"}, path)
            second = save_user_preset("Two", {"manifest_filter": "bg"}, path)
            self.assertTrue(delete_user_preset(first["id"], path))
            self.assertFalse(delete_user_preset("missing-id", path))
            remaining = load_user_presets(path)
            self.assertEqual([item["name"] for item in remaining], ["Two"])
            self.assertEqual(remaining[0]["id"], second["id"])


if __name__ == "__main__":
    unittest.main()
