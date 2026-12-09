"""Tests for live verification of Quick Download presets."""
from __future__ import annotations

import re
import unittest
from types import SimpleNamespace

from src.preset_resolver import (
    PresetResolutionError,
    build_exact_target_filters,
    manifest_cdn_path_filter,
    resolve_preset_targets,
)


class Manifest:
    def __init__(self, name: str, files: list[str]) -> None:
        self.name = name
        self._files = files
        self.last_filter = None

    def get_files(self, pattern: str = "") -> list[object]:
        self.last_filter = pattern
        if not pattern:
            matches = list(self._files)
        else:
            compiled = re.compile(pattern, re.IGNORECASE)
            matches = [
                item for item in self._files
                if compiled.search(str(getattr(item, "name", item)))
            ]
        root = {"Manifest": "a/", "SoundManifest": "v/", "MovieManifest": "m/"}.get(
            type(self).__name__, "a/"
        )
        return [
            item if not isinstance(item, str) else SimpleNamespace(name=item, raw_path=root + item)
            for item in matches
        ]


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

    def test_resolver_restricts_matches_to_the_preset_cdn_root(self) -> None:
        manifest = Manifest(
            "storydata2_assetmanifest",
            ["storydata_story_001.unity3d", "storydata_voice_001.unity3d"],
        )
        manifest._files = [
            SimpleNamespace(name="storydata_story_001.unity3d", raw_path="a/storydata_story_001.unity3d"),
            SimpleNamespace(name="storydata_voice_001.unity3d", raw_path="v/storydata_voice_001.unity3d"),
        ]
        preset = {
            "label": "Story Assets",
            "manifest_filter": "story",
            "assetbundle_filter": "storydata",
            "file_filter": "",
            "cdn": "a/",
        }

        result = resolve_preset_targets(preset, [manifest])

        self.assertEqual(result.target_counts, (1,))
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
        for manifest, filename, raw_path in (
            ("soundmanifest", "vo_cmn_100101.awb", "v/vo_cmn_100101.awb"),
            ("soundmanifest", "bgm_0001.acb", "b/bgm_0001.acb"),
            ("movie2manifest", "ub_1001001.usm", "m/ub_1001001.usm"),
        ):
            with self.subTest(filename=filename):
                filters = build_exact_target_filters(manifest, filename, raw_cdn_path=raw_path)
                self.assertEqual(filters.assetbundle_filter, "")
                self.assertEqual(filters.file_filter, f"^(?:{re.escape(filename)})$")
                self.assertFalse(filters.requires_all_bundle_content)
                self.assertEqual(filters.cdn_path_filter, raw_path.split("/", 1)[0] + "/")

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

    def test_cdn_path_filter_selects_only_original_manifest_root(self) -> None:
        from src.files.file_container import filter_files_by_cdn_path

        items = [
            SimpleNamespace(name="a.unity3d", raw_path="a/a.unity3d"),
            SimpleNamespace(name="voice.awb", _path=SimpleNamespace(as_posix=lambda: "v/awb/voice.awb")),
            SimpleNamespace(name="bgm.awb", _path=SimpleNamespace(as_posix=lambda: "b/awb/bgm.awb")),
            SimpleNamespace(name="local.awb", path="v/awb/local.awb"),
        ]
        self.assertEqual([x.name for x in filter_files_by_cdn_path(items, "v/")], ["voice.awb"])
        self.assertEqual(filter_files_by_cdn_path(items, "*"), items)
        self.assertEqual(filter_files_by_cdn_path(items, ""), items)

    def test_cdn_path_filter_accepts_multiple_original_roots(self) -> None:
        from src.files.file_container import filter_files_by_cdn_path

        items = [
            SimpleNamespace(name="voice.awb", raw_path="v/voice.awb"),
            SimpleNamespace(name="bgm.awb", raw_path="b/bgm.awb"),
            SimpleNamespace(name="se.awb", raw_path="s/se.awb"),
            SimpleNamespace(name="video.usm", raw_path="m/video.usm"),
        ]
        selected = filter_files_by_cdn_path(items, "v/|b/|s/")
        self.assertEqual([item.name for item in selected], ["voice.awb", "bgm.awb", "se.awb"])

    def test_manifest_cdn_roots_preserve_sound_manifest_three_root_scope(self) -> None:
        class Manifest:
            name = "storydata_assetmanifest"

        class SoundManifest:
            name = "soundmanifest"

        class MovieManifest:
            name = "movie2manifest"

        self.assertEqual(manifest_cdn_path_filter([Manifest()]), "a/")
        self.assertEqual(manifest_cdn_path_filter([SoundManifest()]), "v/|b/|s/")
        self.assertEqual(manifest_cdn_path_filter([MovieManifest()]), "m/")
        self.assertEqual(manifest_cdn_path_filter([Manifest(), MovieManifest()]), "a/|m/")

    def test_exact_target_uses_original_path_root_instead_of_manifest_wildcard(self) -> None:
        filters = build_exact_target_filters(
            "soundmanifest", "vo_cmn_100101.awb", raw_cdn_path="v/vo_cmn_100101.awb"
        )
        self.assertEqual(filters.cdn_path_filter, "v/")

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

    def test_builtin_presets_catalog_pins_boundaries_and_enforces_filter_box_discipline(self) -> None:
        from src.cli import PRESETS

        self.assertEqual(len(PRESETS), 14)
        self.assertEqual(PRESETS[0].get("target_family"), "cdb")
        self.assertEqual(PRESETS[0]["manifest_filter"], "assetmanifest")
        self.assertEqual(PRESETS[-1]["manifest_filter"], "__CUSTOM__")
        self.assertEqual(PRESETS[-1]["cdn"], "*")

        labels = [preset["label"] for preset in PRESETS]
        self.assertEqual(len(labels), len(set(labels)))

        for preset in PRESETS:
            mf = preset["manifest_filter"]
            af = preset["assetbundle_filter"]
            ff = preset["file_filter"]
            cdn = preset["cdn"]
            for legacy in ("hatsune", "shiori", "mypage"):
                self.assertNotIn(legacy, mf.casefold())
            if mf == "__CUSTOM__":
                self.assertEqual(af, "")
                self.assertEqual(ff, "")
                continue
            re.compile(mf)
            if cdn == "a/":
                self.assertTrue(af, f"a/ preset missing assetbundle_filter: {preset['label']}")
                self.assertEqual(ff, "", f"a/ preset must leave file_filter empty: {preset['label']}")
                self.assertFalse(af.startswith("^a/"), f"a/ preset regex must match basename, not raw_path: {af}")
                re.compile(af)
            else:
                self.assertIn(cdn, ("v/", "b/", "s/", "m/"))
                self.assertTrue(ff, f"A/V preset missing file_filter: {preset['label']}")
                self.assertEqual(af, "", f"A/V preset must leave assetbundle_filter empty: {preset['label']}")
                self.assertFalse(re.match(r"^\^[vbsm]/", ff), f"A/V preset regex must match basename: {ff}")
                re.compile(ff)

        ub_preset = next(p for p in PRESETS if p["file_filter"] == r"^cutin_")
        self.assertIn("UB / Char", ub_preset["desc"])
        self.assertIn("character_*", ub_preset["desc"])
        self.assertIn("3*/6*", ub_preset["desc"])

        for preset in PRESETS:
            for field in ("label", "desc"):
                value = preset[field]
                self.assertNotIn("★", value, f"Non-cp1252 star found in {preset['label']}[{field}]")
                value.encode("cp1252")

    def test_builtin_presets_prevent_cross_family_leakage(self) -> None:
        from src.cli import PRESETS

        by_label = {preset["label"]: preset for preset in PRESETS}

        class CaseSensitiveManifest(Manifest):
            def get_files(self, pattern: str = "") -> list[object]:
                self.last_filter = pattern
                if not pattern:
                    matches = list(self._files)
                else:
                    compiled = re.compile(pattern)
                    matches = [
                        item for item in self._files
                        if compiled.search(str(getattr(item, "name", item)))
                    ]
                return [
                    item if not isinstance(item, str) else SimpleNamespace(name=item, raw_path="a/" + item)
                    for item in matches
                ]

        CaseSensitiveManifest.__name__ = "Manifest"

        class CaseSensitiveSound(CaseSensitiveManifest):
            def get_files(self, pattern: str = "") -> list[object]:
                self.last_filter = pattern
                compiled = re.compile(pattern) if pattern else None
                return [
                    item for item in self._files
                    if compiled is None or compiled.search(item.name)
                ]

        CaseSensitiveSound.__name__ = "SoundManifest"

        class CaseSensitiveMovie(CaseSensitiveSound):
            pass

        CaseSensitiveMovie.__name__ = "MovieManifest"

        story_manifest = CaseSensitiveManifest(
            "storydata2_assetmanifest",
            [
                "storydata_1036001.unity3d",
                "storydata_still_103600701.unity3d",
                "storydata_still_8000000.unity3d",
                "storydata_spine_still_103600701.unity3d",
                "storydata_spine_103601.unity3d",
                "storydata_movie_180100301.unity3d",
                "storydata_icon_1036001.unity3d",
                "storydata_fx_01.unity3d",
            ],
        )
        bg_manifest = CaseSensitiveManifest(
            "bg2_assetmanifest",
            [
                "bg_bg_500001.unity3d",
                "bg_still_unit_103631.unity3d",
                "bg_thumb_001.unity3d",
                "bg_myprofilecard_001.unity3d",
            ],
        )
        consttext_manifest = CaseSensitiveManifest(
            "consttext2_assetmanifest",
            ["consttext_consttext.unity3d", "consttext_extra.unity3d"],
        )
        atlas_manifest = CaseSensitiveManifest(
            "atlasngui2_assetmanifest",
            ["atlasngui_atlasadv.unity3d", "other_atlasngui_x.unity3d"],
        )
        spine_manifest = CaseSensitiveManifest(
            "spine2_assetmanifest",
            ["spine_sdnormal_103601.unity3d", "other_spine_103601.unity3d"],
        )
        sound_manifest = CaseSensitiveSound(
            "soundmanifest",
            [
                SimpleNamespace(name="vo_cmn_103601.awb", raw_path="v/vo_cmn_103601.awb"),
                SimpleNamespace(name="bgm_0001.awb", raw_path="b/bgm_0001.awb"),
                SimpleNamespace(name="se_btl_hit_01.acb", raw_path="s/se_btl_hit_01.acb"),
                SimpleNamespace(name="amb_adv_bugs_noise_01.acb", raw_path="s/amb_adv_bugs_noise_01.acb"),
                SimpleNamespace(name="amb_adv_chophouse_01.awb", raw_path="s/amb_adv_chophouse_01.awb"),
            ],
        )
        movie_manifest = CaseSensitiveMovie(
            "movie2manifest",
            [
                SimpleNamespace(name="cutin_103601.usm", raw_path="m/cutin_103601.usm"),
                SimpleNamespace(name="story_000044201.usm", raw_path="m/story_000044201.usm"),
                SimpleNamespace(name="story_extra_00001.usm", raw_path="m/story_extra_00001.usm"),
                SimpleNamespace(name="character_103631_000001.usm", raw_path="m/character_103631_000001.usm"),
                SimpleNamespace(name="view_gacha_100001.usm", raw_path="m/view_gacha_100001.usm"),
                SimpleNamespace(name="view_story_chapter_2000.usm", raw_path="m/view_story_chapter_2000.usm"),
                SimpleNamespace(name="arcade_1001.usm", raw_path="m/arcade_1001.usm"),
            ],
        )
        all_manifests = [
            story_manifest,
            bg_manifest,
            consttext_manifest,
            atlas_manifest,
            spine_manifest,
            sound_manifest,
            movie_manifest,
        ]
        manifest_by_name = {m.name: m for m in all_manifests}

        def assert_preset_matches(label: str, expected_manifest: str, expected_names: list[str]) -> None:
            preset = by_label[label]
            res = resolve_preset_targets(preset, all_manifests)
            self.assertEqual(res.manifest_names, (expected_manifest,))
            self.assertEqual(res.total_targets, len(expected_names))
            pattern = preset["assetbundle_filter"] if preset["cdn"] == "a/" else preset["file_filter"]
            matched = [
                item.name
                for item in manifest_by_name[expected_manifest].get_files(pattern)
                if item.raw_path.startswith(preset["cdn"])
            ]
            self.assertEqual(matched, expected_names)

        # Story dialogue scripts: only storydata_<digits>.unity3d
        assert_preset_matches(
            "Story Dialogue Scripts (storydata -> .json)",
            "storydata2_assetmanifest",
            ["storydata_1036001.unity3d"],
        )
        # Movie subtitles: only storydata_movie_*
        assert_preset_matches(
            "Movie Subtitles (storydata_movie_)",
            "storydata2_assetmanifest",
            ["storydata_movie_180100301.unity3d"],
        )
        # Constant text: only exact consttext_consttext.unity3d
        assert_preset_matches(
            "UI & System Text (consttext)",
            "consttext2_assetmanifest",
            ["consttext_consttext.unity3d"],
        )
        # NGUI UI atlases: only ^atlasngui_
        assert_preset_matches(
            "NGUI UI Texture Atlases (atlasngui)",
            "atlasngui2_assetmanifest",
            ["atlasngui_atlasadv.unity3d"],
        )
        # Story & Bond CGs: only storydata_still_* (both 9-digit and 7-digit static CGs; never spine_still or bg_still)
        assert_preset_matches(
            "Story & Bond CG Illustrations (storydata_still_*)",
            "storydata2_assetmanifest",
            ["storydata_still_103600701.unity3d", "storydata_still_8000000.unity3d"],
        )
        # Visual Novel Backgrounds: only bg_bg_* (never bg_still/thumb/profilecard)
        assert_preset_matches(
            "Visual Novel Backgrounds (bg_bg_*)",
            "bg2_assetmanifest",
            ["bg_bg_500001.unity3d"],
        )
        # Spine2D Chibi Rigs: only ^spine_
        assert_preset_matches(
            "Spine2D Chibi Rigs (spine)",
            "spine2_assetmanifest",
            ["spine_sdnormal_103601.unity3d"],
        )
        # Voices, BGM, and Sound Effects (never amb_adv_*noise* / chophouse)
        assert_preset_matches(
            "Character Voice Audio (v/ - vo_*)",
            "soundmanifest",
            ["vo_cmn_103601.awb"],
        )
        assert_preset_matches(
            "Background Music / BGM (b/ - bgm_*)",
            "soundmanifest",
            ["bgm_0001.awb"],
        )
        assert_preset_matches(
            "Sound Effects / SE (s/ - se_*)",
            "soundmanifest",
            ["se_btl_hit_01.acb"],
        )
        # Union Burst Cut-Ins: only ^cutin_
        assert_preset_matches(
            "Union Burst Cut-Ins (m/ - cutin_*)",
            "movie2manifest",
            ["cutin_103601.usm"],
        )
        # Story Cutscene Videos: only ^story_ (never view_story_chapter_ or cutin_)
        assert_preset_matches(
            "Story Cutscene Videos (m/ - story_*)",
            "movie2manifest",
            ["story_000044201.usm", "story_extra_00001.usm"],
        )

    def test_compose_preset_extra_filter_preserves_dollar_anchors_and_validates_composed_regex(self) -> None:
        from src.cli import _compose_preset_extra_filter

        composed = _compose_preset_extra_filter(r"^storydata_\d+\.unity3d$", "1036")
        self.assertIsNotNone(re.search(composed, "storydata_1036001.unity3d"))
        self.assertIsNone(re.search(composed, "storydata_still_103600701.unity3d"))
        self.assertIsNone(re.search(composed, "storydata_1001001.unity3d"))

        anchored_extra = _compose_preset_extra_filter(r"^storydata_\d+\.unity3d$", "^storydata_1036")
        self.assertIsNotNone(re.search(anchored_extra, "storydata_1036001.unity3d"))
        self.assertIsNone(re.search(anchored_extra, "storydata_1001001.unity3d"))

        dollar_extra = _compose_preset_extra_filter(r"^storydata_\d+\.unity3d$", r"001\.unity3d$")
        self.assertIsNotNone(re.search(dollar_extra, "storydata_1036001.unity3d"))
        self.assertIsNone(re.search(dollar_extra, "storydata_1036002.unity3d"))

        alt_extra = _compose_preset_extra_filter(r"^storydata_\d+\.unity3d$", r"1036|1058")
        self.assertIsNotNone(re.search(alt_extra, "storydata_1058001.unity3d"))
        self.assertIsNone(re.search(alt_extra, "storydata_1001001.unity3d"))

        # Top-level | in base_filter stays isolated inside (?:...)
        alt_base = _compose_preset_extra_filter(r"^foo|^bar", "1036")
        self.assertIsNotNone(re.search(alt_base, "foo_1036"))
        self.assertIsNotNone(re.search(alt_base, "bar_1036"))
        self.assertIsNone(re.search(alt_base, "bar_9999"))

        # Unanchored base_filter works regardless of whether extra precedes or follows base
        unanchored = _compose_preset_extra_filter(r"storydata", "1036")
        self.assertIsNotNone(re.search(unanchored, "x_1036_storydata.unity3d"))
        self.assertIsNotNone(re.search(unanchored, "storydata_1036.unity3d"))
        self.assertIsNone(re.search(unanchored, "storydata_9999.unity3d"))

        unanchored_caret = _compose_preset_extra_filter(r"storydata", "^1036")
        self.assertIsNotNone(re.search(unanchored_caret, "1036_storydata.unity3d"))
        self.assertIsNone(re.search(unanchored_caret, "storydata_1036.unity3d"))

        self.assertEqual(_compose_preset_extra_filter(r"^cutin_", ""), r"^cutin_")
        self.assertEqual(_compose_preset_extra_filter("", "1036"), "1036")

        with self.assertRaises(ValueError):
            _compose_preset_extra_filter(r"^storydata_\d+\.unity3d$", "[unclosed")
        with self.assertRaises(ValueError):
            _compose_preset_extra_filter(r"[unclosed_base", "1036")
        # Inline global flag is valid standalone, but invalid inside non-initial lookahead group;
        # final composed regex validation must catch it cleanly.
        with self.assertRaises(ValueError):
            _compose_preset_extra_filter(r"^storydata_\d+\.unity3d$", "(?i)1036")

    def test_cli_preset_menu_uses_dynamic_bounds_locks_cdb_and_narrows_presets(self) -> None:
        import contextlib
        import io
        from unittest.mock import Mock, patch
        from src.cli import PRESETS, _preset_download_menu
        from src.config import RuntimeSettings
        from src.preset_resolver import PresetResolution

        # 1. CDB preset skips both extra and except_filter prompts and shows dynamic [0-N] bounds
        prompts: list[str] = []
        answers = iter(["1"])

        def fake_input(prompt: str) -> str:
            prompts.append(prompt)
            return next(answers)

        dm = Mock()
        dm.get_manifests.return_value = []
        fake_resolution = PresetResolution(
            manifest_filter="^(?:masterdata_assetmanifest)$",
            manifest_names=("masterdata_assetmanifest",),
            target_counts=(3,),
        )
        buf = io.StringIO()
        with (
            contextlib.redirect_stdout(buf),
            patch("builtins.input", side_effect=fake_input),
            patch("src.cli.resolve_preset_targets", return_value=fake_resolution),
            patch("src.cli._confirm_and_run") as confirm_mock,
        ):
            _preset_download_menu(dm, RuntimeSettings())

        self.assertTrue(any(f"[0-{len(PRESETS)}]" in p for p in prompts))
        self.assertFalse(any("additional name pattern" in p for p in prompts))
        self.assertFalse(any("Except keywords" in p for p in prompts))
        confirm_mock.assert_called_once()
        self.assertEqual(
            confirm_mock.call_args.kwargs["assetbundle_filter"],
            PRESETS[0]["assetbundle_filter"],
        )
        self.assertEqual(confirm_mock.call_args.kwargs["except_filter"], "")

        # 2. Happy path (a/ $-anchored preset): Story Dialogue Scripts narrowed with "1036" + except "002"
        story_idx = next(
            i for i, p in enumerate(PRESETS, start=1)
            if p["assetbundle_filter"] == r"^storydata_\d+\.unity3d$"
        )
        story_answers = iter([str(story_idx), "1036", "002"])
        with (
            contextlib.redirect_stdout(io.StringIO()),
            patch("builtins.input", side_effect=lambda _p: next(story_answers)),
            patch(
                "src.cli.resolve_preset_targets",
                return_value=PresetResolution(
                    manifest_filter="^(?:storydata2_assetmanifest)$",
                    manifest_names=("storydata2_assetmanifest",),
                    target_counts=(9541,),
                ),
            ),
            patch("src.cli._confirm_and_run") as story_confirm_mock,
        ):
            _preset_download_menu(dm, RuntimeSettings())

        story_confirm_mock.assert_called_once()
        story_kwargs = story_confirm_mock.call_args.kwargs
        self.assertEqual(story_kwargs["cdn_path_filter"], "a/")
        self.assertEqual(story_kwargs["file_filter"], "")
        self.assertEqual(story_kwargs["except_filter"], "002")
        story_rx = re.compile(story_kwargs["assetbundle_filter"])
        self.assertIsNotNone(story_rx.search("storydata_1036001.unity3d"))
        self.assertIsNone(story_rx.search("storydata_still_103600701.unity3d"))
        self.assertIsNone(story_rx.search("storydata_1001001.unity3d"))

        # 3. Happy path (m/ video preset): Union Burst Cut-Ins narrowed with "1036"
        ub_idx = next(
            i for i, p in enumerate(PRESETS, start=1)
            if p["file_filter"] == r"^cutin_"
        )
        ub_answers = iter([str(ub_idx), "1036", ""])
        with (
            contextlib.redirect_stdout(io.StringIO()),
            patch("builtins.input", side_effect=lambda _p: next(ub_answers)),
            patch(
                "src.cli.resolve_preset_targets",
                return_value=PresetResolution(
                    manifest_filter="^(?:movie2manifest)$",
                    manifest_names=("movie2manifest",),
                    target_counts=(375,),
                ),
            ),
            patch("src.cli._confirm_and_run") as ub_confirm_mock,
        ):
            _preset_download_menu(dm, RuntimeSettings())

        ub_confirm_mock.assert_called_once()
        ub_kwargs = ub_confirm_mock.call_args.kwargs
        self.assertEqual(ub_kwargs["cdn_path_filter"], "m/")
        self.assertEqual(ub_kwargs["assetbundle_filter"], "")
        ub_rx = re.compile(ub_kwargs["file_filter"])
        self.assertIsNotNone(ub_rx.search("cutin_103601.usm"))
        self.assertIsNone(ub_rx.search("character_103631_000001.usm"))
        self.assertIsNone(ub_rx.search("cutin_100101.usm"))

        # 4. Non-CDB preset aborts cleanly when extra pattern is invalid
        bad_answers = iter([str(story_idx), "(?i)1036"])
        err_buf = io.StringIO()
        with (
            contextlib.redirect_stdout(err_buf),
            patch("builtins.input", side_effect=lambda _p: next(bad_answers)),
            patch(
                "src.cli.resolve_preset_targets",
                return_value=PresetResolution(
                    manifest_filter="^(?:storydata2_assetmanifest)$",
                    manifest_names=("storydata2_assetmanifest",),
                    target_counts=(9541,),
                ),
            ),
            patch("src.cli._confirm_and_run") as bad_confirm_mock,
        ):
            _preset_download_menu(dm, RuntimeSettings())

        bad_confirm_mock.assert_not_called()
        self.assertIn("Invalid additional name pattern", err_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
