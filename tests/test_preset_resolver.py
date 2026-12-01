"""Tests for live verification of Quick Download presets."""
from __future__ import annotations

import re
import unittest

from src.preset_resolver import (
    PresetResolutionError,
    build_exact_target_filters,
    resolve_preset_targets,
)


class Manifest:
    def __init__(self, name: str, files: list[str]) -> None:
        self.name = name
        self._files = files
        self.last_filter = None

    def get_files(self, pattern: str = "") -> list[str]:
        self.last_filter = pattern
        if not pattern:
            return list(self._files)
        compiled = re.compile(pattern, re.IGNORECASE)
        return [name for name in self._files if compiled.search(name)]


class SoundManifest(Manifest):
    pass


class MovieManifest(Manifest):
    pass


class PresetResolverTests(unittest.TestCase):
    def test_story_and_cg_preset_uses_only_live_manifests_with_still_targets(self) -> None:
        preset = {
            "manifest_filter": "story|bg",
            "assetbundle_filter": "still",
            "file_filter": "",
        }
        manifests = [
            Manifest(
                "storydata2_assetmanifest",
                ["storydata_still_100100201.unity3d", "storydata_script_1001002.unity3d"],
            ),
            Manifest("bg2_assetmanifest", ["bg_adv_001.unity3d"]),
            Manifest("unit2_assetmanifest", ["unit_still_100100201.unity3d"]),
        ]

        result = resolve_preset_targets(preset, manifests)

        self.assertEqual(result.manifest_names, ("storydata2_assetmanifest",))
        self.assertEqual(result.target_counts, (1,))
        self.assertEqual(
            result.manifest_filter,
            "^(?:storydata2_assetmanifest)$",
        )
        self.assertEqual(result.total_targets, 1)

    def test_sound_preset_filters_audio_filenames_not_bundle_names(self) -> None:
        preset = {
            "manifest_filter": "^soundmanifest$",
            "assetbundle_filter": "should-not-be-used",
            "file_filter": "vo_",
        }
        manifests = [
            SoundManifest(
                "soundmanifest",
                ["vo_cmn_100101.awb", "bgm_0001.awb", "se_button.awb"],
            ),
            MovieManifest("movie2manifest", ["vo_unrelated.usm"]),
        ]

        result = resolve_preset_targets(preset, manifests)

        self.assertEqual(result.manifest_names, ("soundmanifest",))
        self.assertEqual(result.target_counts, (1,))
        self.assertEqual(result.manifest_filter, "^(?:soundmanifest)$")
        self.assertEqual(manifests[0].last_filter, "vo_")

    def test_movie_preset_uses_movie_file_filter(self) -> None:
        preset = {
            "manifest_filter": "^movie2manifest$",
            "assetbundle_filter": "ignored",
            "file_filter": "ub_",
        }
        manifests = [
            MovieManifest(
                "movie2manifest",
                ["ub_1001001.usm", "opening_01.usm"],
            )
        ]

        result = resolve_preset_targets(preset, manifests)

        self.assertEqual(result.manifest_names, ("movie2manifest",))
        self.assertEqual(result.target_counts, (1,))
        self.assertEqual(manifests[0].last_filter, "ub_")

    def test_no_manifest_match_explains_the_manifest_pattern(self) -> None:
        preset = {
            "label": "Story / Dialog Visual Novel",
            "manifest_filter": "story",
            "assetbundle_filter": "storydata",
            "file_filter": "",
        }

        with self.assertRaises(PresetResolutionError) as context:
            resolve_preset_targets(preset, [])

        message = str(context.exception)
        self.assertIn("Story / Dialog Visual Novel", message)
        self.assertIn("manifest filter 'story'", message)
        self.assertIn("current manifest naming", message)

    def test_no_target_match_lists_checked_manifest_and_target_pattern(self) -> None:
        preset = {
            "label": "Story / Dialog Visual Novel",
            "manifest_filter": "story",
            "assetbundle_filter": "storydata",
            "file_filter": "",
        }
        manifests = [
            Manifest("storydata2_assetmanifest", ["bg_adv_001.unity3d"]),
            Manifest("storydata3_assetmanifest", ["story_cg_001.unity3d"]),
        ]

        with self.assertRaises(PresetResolutionError) as context:
            resolve_preset_targets(preset, manifests)

        message = str(context.exception)
        self.assertIn("storydata2_assetmanifest", message)
        self.assertIn("storydata3_assetmanifest", message)
        self.assertIn("matched 'storydata'", message)
        self.assertIn("0 target(s)", message)


    def test_no_matching_downloadable_targets_raises_without_a_filter(self) -> None:
        preset = {
            "manifest_filter": "bg",
            "assetbundle_filter": "still",
            "file_filter": "",
        }
        manifests = [
            Manifest("bg2_assetmanifest", ["bg_adv_001.unity3d"]),
        ]

        with self.assertRaisesRegex(ValueError, "No downloadable files matched"):
            resolve_preset_targets(preset, manifests)

    def test_manifest_names_are_escaped_and_filter_is_anchored(self) -> None:
        preset = {
            "manifest_filter": r"^unit\+2",
            "assetbundle_filter": "icon",
            "file_filter": "",
        }
        manifests = [
            Manifest("unit+2_assetmanifest", ["icon_unit_100101.unity3d"]),
            Manifest("unitx2_assetmanifest", ["icon_unit_100102.unity3d"]),
        ]

        result = resolve_preset_targets(preset, manifests)

        self.assertEqual(result.manifest_names, ("unit+2_assetmanifest",))
        self.assertEqual(
            result.manifest_filter,
            "^(?:unit\\+2_assetmanifest)$",
        )
        self.assertIsNotNone(re.search(result.manifest_filter, "unit+2_assetmanifest"))
        self.assertIsNone(re.search(result.manifest_filter, "prefix_unit+2_assetmanifest"))

    def test_exact_unity_bundle_uses_bundle_filter_and_all_content_override(self) -> None:
        # AssetBundle.name is the manifest-exposed filename after its directory prefix.
        filters = build_exact_target_filters(
            "unit2_assetmanifest", "chara_serif_100101.unity3d"
        )

        self.assertEqual(filters.manifest_filter, "^(?:unit2_assetmanifest)$")
        self.assertEqual(
            filters.assetbundle_filter,
            "^(?:chara_serif_100101\\.unity3d)$",
        )
        self.assertEqual(filters.file_filter, "")
        self.assertTrue(filters.requires_all_bundle_content)

    def test_exact_audio_and_video_targets_use_file_filter(self) -> None:
        for manifest, filename in (
            ("soundmanifest", "vo_cmn_100101.awb"),
            ("soundmanifest", "vo_cmn_100101.acb"),
            ("movie2manifest", "ub_1001001.usm"),
        ):
            with self.subTest(filename=filename):
                filters = build_exact_target_filters(manifest, filename)
                self.assertEqual(filters.assetbundle_filter, "")
                self.assertEqual(filters.file_filter, f"^(?:{re.escape(filename)})$")
                self.assertFalse(filters.requires_all_bundle_content)

    def test_exact_filters_escape_regex_metacharacters(self) -> None:
        filters = build_exact_target_filters(
            "custom+manifest", "item (special)+.unity3d"
        )
        self.assertEqual(
            filters.manifest_filter,
            "^(?:custom\\+manifest)$",
        )
        self.assertIsNotNone(re.fullmatch(filters.manifest_filter, "custom+manifest"))
        self.assertIsNone(re.fullmatch(filters.manifest_filter, "customxmanifest"))
        self.assertIsNotNone(
            re.fullmatch(filters.assetbundle_filter, "item (special)+.unity3d")
        )

    def test_exact_filters_reject_unknown_or_missing_target_types(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unsupported manifest target type"):
            build_exact_target_filters("storydata2_assetmanifest", "unexpected.json")
        with self.assertRaisesRegex(ValueError, "no filename"):
            build_exact_target_filters("storydata2_assetmanifest", "")

    def test_custom_preset_is_not_resolved_automatically(self) -> None:
        with self.assertRaisesRegex(ValueError, "entered manually"):
            resolve_preset_targets(
                {
                    "manifest_filter": "__CUSTOM__",
                    "assetbundle_filter": "",
                    "file_filter": "",
                },
                [],
            )


if __name__ == "__main__":
    unittest.main()
