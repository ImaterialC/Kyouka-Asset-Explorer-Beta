from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.asset_bundle import AssetBundle as RealAssetBundle
from src.asset_inventory import AssetInventory, INVENTORY_FILENAME, UnityObjectRecord
from src.bundle_content_index import BundleContentProfile, BundleContentSummary
from src.config import RuntimeSettings
from src.dataminer import DatamineSummary, Dataminer
from src.metadata_asset_links import (
    MetadataAssetMatch,
    MetadataAssetQuery,
    build_exact_regex,
    build_metadata_search_plan,
    iter_manifest_asset_matches,
)


class _File:
    def __init__(
        self,
        name: str,
        size: int = 128,
        path: Path | str | None = None,
        hash_: str = "",
        raw_path: str = "",
    ) -> None:
        self.name = name
        self.size = size
        self.path = Path(path if path is not None else name)
        self.hash = hash_
        self.raw_path = raw_path


class AssetBundle(_File):
    pass


class SoundFile(_File):
    pass


class MovieFile(_File):
    pass


class Manifest:
    name = 'unit2_assetmanifest'

    def __init__(self, files=None, base_dir: Path | None = None) -> None:
        self._files = list(files or [AssetBundle('unit_chara_serif_100101.unity3d', 2048)])
        self._base_dir = base_dir or Path(".")

    def get_files(self, query: str = "", *, literal: bool = False):
        self.last_query = query
        self.last_literal = literal
        if not query:
            return list(self._files)
        if literal:
            return [item for item in self._files if query in item.name]
        pattern = re.compile(query)
        return [item for item in self._files if pattern.search(item.name)]


class SoundManifest:
    name = 'soundmanifest'

    def __init__(self, files=None, base_dir: Path | None = None) -> None:
        self._files = list(files or [SoundFile('vo_cmn_100101.awb', 4096)])
        self._base_dir = base_dir or Path(".")

    def get_files(self, query: str = "", *, literal: bool = False):
        self.last_query = query
        self.last_literal = literal
        if not query:
            return list(self._files)
        if literal:
            return [item for item in self._files if query in item.name]
        pattern = re.compile(query)
        return [item for item in self._files if pattern.search(item.name)]


class MovieManifest:
    name = 'movie2manifest'

    def __init__(self, files=None, base_dir: Path | None = None) -> None:
        self._files = list(files or [MovieFile('movie_100101.usm', 8192)])
        self._base_dir = base_dir or Path(".")

    def get_files(self, query: str = "", *, literal: bool = False):
        if not query:
            return list(self._files)
        if literal:
            return [item for item in self._files if query in item.name]
        pattern = re.compile(query)
        return [item for item in self._files if pattern.search(item.name)]


class MetadataAssetLinkTests(unittest.TestCase):
    def test_homescreen_dialogue_uses_unit_id_and_voice_pattern(self) -> None:
        result = SimpleNamespace(
            table_name='unit_comments',
            values={'unit_id': 100101, 'voice_id': 1, 'id': 1001001},
        )
        plan = build_metadata_search_plan(result)
        self.assertEqual(plan.query, '100101')
        self.assertIn('vo_cmn_100101', plan.explanation)
        self.assertIn('already stored in master.db', plan.explanation)

    def test_homescreen_voice_lookup_is_scoped_to_sound_manifest(self) -> None:
        plan = build_metadata_search_plan(
            SimpleNamespace(
                table_name="unit_comments",
                values={"unit_id": 100101},
            )
        )
        voice = next(
            item for item in plan.typed_queries
            if item.role == "homescreen_voice_filename"
        )
        self.assertEqual(voice.value, "vo_cmn_100101")
        self.assertEqual(voice.manifest_kinds, ("sound",))
        matches = iter_manifest_asset_matches(
            [Manifest(), SoundManifest(), MovieManifest()],
            voice.value,
            query_role=voice.role,
            query_evidence=voice.evidence,
            allowed_kinds=voice.manifest_kinds,
        )
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].kind, "sound")
        self.assertEqual(matches[0].matched_queries, ("vo_cmn_100101",))
        self.assertEqual(matches[0].match_roles, ("homescreen_voice_filename",))
        self.assertIn("Known homescreen voice filename convention", matches[0].match_evidence[0])

    def test_homescreen_dialogue_also_searches_related_prefab_id(self) -> None:
        result = SimpleNamespace(
            table_name='unit_comments',
            values={'unit_id': 905801, 'voice_id': 1},
            derived={
                'Related unit data for CDN search': {
                    'unit_id': 905801, 'prefab_id': 105801, 'prefab_id_battle': 0
                }
            },
        )
        plan = build_metadata_search_plan(result)
        self.assertEqual(plan.search_queries, ('905801', '105801'))
        self.assertIn('105801', plan.explanation)

    def test_homescreen_plan_includes_database_linked_background_and_my_page_stills(self) -> None:
        result = SimpleNamespace(
            table_name='unit_comments',
            values={'unit_id': 100101},
            derived={
                'Related unit data for CDN search': {
                    'unit_id': 100101, 'prefab_id': 100101, 'prefab_id_battle': 0
                },
                'Related homepage background for CDN search': {
                    'unit_id': 100101, 'bg_name': 'Guildhouse', 'bg_id': 500040
                },
                'My Page still assets for CDN search': [
                    {'story_id': 1001001, 'still_id': 100100101, 'my_page_flag': 1, 'unit_id_1': 100111}
                ],
            },
        )
        plan = build_metadata_search_plan(result)
        self.assertEqual(plan.search_queries, ('100101', '500040', '100100101', '100111'))
        self.assertIn('homepage background bg_id=500040', plan.explanation)
        self.assertIn('My Page still ID(s): 100100101', plan.explanation)
        self.assertIn('My Page still character ID(s): 100111', plan.explanation)

    def test_unit_data_search_uses_prefab_aliases(self) -> None:
        result = SimpleNamespace(
            table_name='unit_data',
            values={'unit_id': 115801, 'prefab_id': 115801, 'prefab_id_battle': 116101},
        )
        plan = build_metadata_search_plan(result)
        self.assertEqual(plan.search_queries, ('115801', '116101'))

    def test_guildhouse_dialogue_uses_room_voice_convention(self) -> None:
        result = SimpleNamespace(
            table_name='room_unit_comments', values={'unit_id': 100101, 'voice_id': 2}
        )
        plan = build_metadata_search_plan(result)
        self.assertEqual(plan.query, '100101')
        self.assertIn('vo_room_100101', plan.explanation)
        self.assertIn('chirp text itself is already stored in master.db', plan.explanation)
        self.assertIn('supporting audio, not the text source', plan.explanation)
        voice_query = next(
            item for item in plan.typed_queries
            if item.role == "guildhouse_voice_filename"
        )
        self.assertEqual(voice_query.manifest_kinds, ("sound",))
        self.assertIn("not the DB chirp text", voice_query.evidence)

    def test_character_story_search_includes_requirement_and_linked_character_assets(self) -> None:
        result = SimpleNamespace(
            table_name="story_detail",
            values={"story_id": 1001012, "requirement_id": 100101},
            derived={
                "Related unit data for CDN search": {
                    "unit_id": 100101,
                    "prefab_id": 100101,
                    "prefab_id_battle": 100111,
                },
                "Related homepage background for CDN search": {"bg_id": 500040},
                "My Page still assets for CDN search": [
                    {"still_id": 100101201, "unit_id_1": 100111}
                ],
            },
        )

        plan = build_metadata_search_plan(result)

        self.assertEqual(
            plan.search_queries,
            ("1001012", "100101", "100111", "500040", "100101201"),
        )
        self.assertIn("character-story requirement Unit ID", plan.explanation)
        story_query = next(query for query in plan.typed_queries if query.role == "story_id")
        requirement_query = next(
            query for query in plan.typed_queries if query.role == "requirement_unit_id"
        )
        self.assertEqual(story_query.manifest_names, ("storydata2_assetmanifest",))
        self.assertEqual(requirement_query.manifest_names, ())

    def test_non_character_story_does_not_treat_requirement_as_unit_id(self) -> None:
        result = SimpleNamespace(
            table_name="story_detail",
            values={"story_id": 2001001, "requirement_id": 100101},
            derived={},
        )

        plan = build_metadata_search_plan(result)

        self.assertEqual(plan.query, "2001001")
        self.assertEqual(plan.alternate_queries, ())
        self.assertEqual(plan.typed_queries[0].manifest_names, ("storydata2_assetmanifest",))

    def test_skill_id_collision_is_explicitly_unverified_not_a_story_link(self) -> None:
        plan = build_metadata_search_plan(
            SimpleNamespace(
                table_name="unit_skill_data → skill_data → skill_action",
                title="New Year Illya skill",
                values={
                    "unit_data": {"unit_id": 120901, "prefab_id": 120901},
                    "active_skill_data": {"skill_id": 1209003},
                    "base_skill_data": {"skill_id": 1209003},
                    "skill_action_records": [{"action_id": 120900301}],
                },
            )
        )
        skill_query = next(
            item for item in plan.typed_queries if item.role == "skill_id"
        )
        self.assertEqual(skill_query.value, "1209003")
        self.assertEqual(skill_query.manifest_kinds, ("asset_bundle",))
        self.assertIn("also a story_id", skill_query.evidence)
        story_plan = build_metadata_search_plan(
            SimpleNamespace(
                table_name="story_detail",
                values={"story_id": 1209003},
            )
        )
        self.assertEqual(story_plan.typed_queries[0].role, "story_id")
        self.assertEqual(story_plan.typed_queries[0].manifest_kinds, ("asset_bundle",))
        self.assertIn("story_id", story_plan.typed_queries[0].evidence)

    def test_monster_description_search_includes_db_linked_prefab_id(self) -> None:
        plan = build_metadata_search_plan(
            SimpleNamespace(
                table_name="unit_enemy_data",
                values={"unit_id": 200100, "prefab_id": 200500, "comment": "怪物の説明"},
            )
        )
        self.assertEqual(plan.query, "200100")
        self.assertEqual(plan.search_queries, ("200100", "200500"))
        self.assertEqual(
            [(item.value, item.role) for item in plan.typed_queries],
            [("200100", "enemy_unit_id"), ("200500", "enemy_prefab_id")],
        )
        self.assertIn("already in master.db", plan.typed_queries[0].evidence)

    def test_unit_skill_results_use_nested_unit_skill_and_action_ids(self) -> None:
        result = SimpleNamespace(
            table_name="unit_skill_data → skill_data → skill_action",
            title="Hiyori Rush",
            values={
                "unit_data": {
                    "unit_id": 100101,
                    "prefab_id": 100101,
                    "prefab_id_battle": 100111,
                },
                "active_skill_data": {"skill_id": 1001001, "icon_type": 1001},
                "base_skill_data": {"skill_id": 1001001, "icon_type": 1001},
                "skill_action_records": [
                    {"action_id": 100100101},
                    {"action_id": 100100102},
                ],
            },
        )

        plan = build_metadata_search_plan(result)

        self.assertEqual(
            plan.search_queries,
            ("100101", "100111", "1001001", "100100101", "100100102"),
        )
        self.assertIn("Hiyori Rush", plan.entity_label)
        self.assertIn("owning Unit ID", plan.explanation)
        icon_queries = [
            item for item in plan.typed_queries
            if item.role == "skill_icon_filename"
        ]
        self.assertEqual(len(icon_queries), 1)
        self.assertEqual(icon_queries[0].value, "icon_skill_1001")
        self.assertEqual(icon_queries[0].manifest_names, ("icon2_assetmanifest",))
        self.assertIn("supporting icon asset", icon_queries[0].evidence)

    def test_skill_icon_lookup_is_scoped_to_the_icon_manifest(self) -> None:
        result = SimpleNamespace(
            table_name="unit_skill_data → skill_data → skill_action",
            title="Hiyori Rush",
            values={
                "unit_data": {"unit_id": 100101},
                "active_skill_data": {"skill_id": 1001002, "icon_type": 1002},
                "base_skill_data": {"skill_id": 1001001, "icon_type": 1001},
                "skill_action_records": [],
            },
        )
        plan = build_metadata_search_plan(result)
        icon_queries = [
            item for item in plan.typed_queries
            if item.role == "skill_icon_filename"
        ]
        self.assertEqual(
            [item.value for item in icon_queries],
            ["icon_skill_1002", "icon_skill_1001"],
        )
        self.assertTrue(
            all(item.manifest_names == ("icon2_assetmanifest",) for item in icon_queries)
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            icon_manifest = Manifest(
                [
                    AssetBundle(
                        "icon_icon_skill_1001.unity3d",
                        2048,
                        root / "a/icon/assetbundle/icon_icon_skill_1001.unity3d",
                        "icon-pool-1001",
                    ),
                    AssetBundle(
                        "icon_icon_skill_1002.unity3d",
                        2048,
                        root / "a/icon/assetbundle/icon_icon_skill_1002.unity3d",
                        "icon-pool-1002",
                    ),
                ],
                root,
            )
            icon_manifest.name = "icon2_assetmanifest"
            unrelated_manifest = Manifest(
                [
                    AssetBundle(
                        "unit_icon_skill_1001.unity3d",
                        2048,
                        root / "a/unit/assetbundle/unit_icon_skill_1001.unity3d",
                        "unrelated-pool",
                    )
                ],
                root,
            )
            unrelated_manifest.name = "unit2_assetmanifest"

            miner = Dataminer.__new__(Dataminer)
            with (
                patch.object(
                    Dataminer,
                    "get_manifests",
                    return_value=[unrelated_manifest, icon_manifest],
                ),
                patch("src.dataminer.RobustDownloader") as downloader_cls,
            ):
                matches = miner.find_cdn_asset_queries(
                    icon_queries,
                    limit=20,
                    settings=RuntimeSettings(output_dir=str(root)),
                )

            downloader_cls.return_value.close.assert_called_once()
            self.assertEqual(
                {item.asset_name for item in matches},
                {"icon_icon_skill_1001.unity3d", "icon_icon_skill_1002.unity3d"},
            )
            self.assertEqual(
                {item.manifest_name for item in matches},
                {"icon2_assetmanifest"},
            )
            self.assertTrue(
                all(item.match_roles == ("skill_icon_filename",) for item in matches)
            )

    def test_voice_group_metadata_uses_its_actual_primary_key_columns(self) -> None:
        group = build_metadata_search_plan(
            SimpleNamespace(
                table_name="voice_group",
                values={"group_id": 100101001, "group_id_comment": "Twinkle Wish"},
            )
        )
        character = build_metadata_search_plan(
            SimpleNamespace(
                table_name="voice_group_chara",
                values={"group_unit_id": 100101001, "group_unit_id_comment": "Hiyori"},
            )
        )

        self.assertEqual(group.query, "100101001")
        self.assertEqual(character.query, "100101001")

    def test_story_metadata_uses_story_id(self) -> None:
        result = SimpleNamespace(table_name='story_detail', values={'story_id': 9080155})
        plan = build_metadata_search_plan(result)
        self.assertEqual(plan.query, '9080155')
        self.assertEqual(plan.typed_queries[0].manifest_names, ('storydata2_assetmanifest',))

    def test_movie_row_emits_scoped_subtitle_supporting_video_and_story_queries(self) -> None:
        plan = build_metadata_search_plan(
            SimpleNamespace(
                table_name="movie",
                values={"movie_id": 210800901, "story_id": 2108009},
            )
        )
        self.assertEqual(
            plan.search_queries,
            ("storydata_movie_210800901", "210800901", "storydata_2108009"),
        )
        by_role = {item.role: item for item in plan.typed_queries}
        self.assertEqual(
            set(by_role),
            {"movie_subtitle_filename", "supporting_movie_filename", "story_id"},
        )

        subtitle = by_role["movie_subtitle_filename"]
        self.assertEqual(subtitle.value, "storydata_movie_210800901")
        self.assertEqual(subtitle.manifest_kinds, ("asset_bundle",))
        self.assertEqual(subtitle.manifest_names, ("storydata2_assetmanifest",))
        self.assertIn("Elements.SubtitleData", subtitle.evidence)

        video = by_role["supporting_movie_filename"]
        self.assertEqual(video.value, "210800901")
        self.assertEqual(video.manifest_kinds, ("movie",))
        self.assertEqual(video.manifest_names, ("movie2manifest",))
        self.assertIn("not text or subtitle source", video.evidence)

        story = by_role["story_id"]
        self.assertEqual(story.value, "storydata_2108009")
        self.assertEqual(story.manifest_kinds, ("asset_bundle",))
        self.assertEqual(story.manifest_names, ("storydata2_assetmanifest",))

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            story_manifest = Manifest(
                [
                    AssetBundle(
                        "storydata_movie_210800901.unity3d",
                        3005,
                        root / "a/storydata/assetbundle/storydata_movie_210800901.unity3d",
                        "subtitle-pool",
                        raw_path="a/storydata_movie_210800901.unity3d",
                    ),
                    AssetBundle(
                        "storydata_2108009.unity3d",
                        4096,
                        root / "a/storydata/assetbundle/storydata_2108009.unity3d",
                        "story-pool",
                        raw_path="a/storydata_2108009.unity3d",
                    ),
                ],
                root,
            )
            story_manifest.name = "storydata2_assetmanifest"
            unrelated_bundle_manifest = Manifest(
                [
                    AssetBundle(
                        "storydata_movie_210800901.unity3d",
                        3005,
                        root / "a/unit/assetbundle/storydata_movie_210800901.unity3d",
                        "unrelated-subtitle-pool",
                        raw_path="a/unit/storydata_movie_210800901.unity3d",
                    ),
                    AssetBundle(
                        "storydata_2108009.unity3d",
                        4096,
                        root / "a/unit/assetbundle/storydata_2108009.unity3d",
                        "unrelated-story-pool",
                        raw_path="a/unit/storydata_2108009.unity3d",
                    ),
                ],
                root,
            )
            unrelated_bundle_manifest.name = "unit2_assetmanifest"
            movie_manifest = MovieManifest(
                [
                    MovieFile(
                        "movie_210800901.usm",
                        8192,
                        root / "m/movie/usm/movie_210800901.usm",
                        "movie-pool",
                        raw_path="m/movie_210800901.usm",
                    )
                ],
                root,
            )
            unrelated_movie_manifest = MovieManifest(
                [
                    MovieFile(
                        "movie_210800901.usm",
                        8192,
                        root / "m/other/usm/movie_210800901.usm",
                        "other-movie-pool",
                        raw_path="m/other_210800901.usm",
                    )
                ],
                root,
            )
            unrelated_movie_manifest.name = "other_moviemanifest"
            sound_manifest = SoundManifest(
                [SoundFile("vo_210800901.awb", 1024, root / "v/vo_210800901.awb", "sound-pool")],
                root,
            )

            miner = Dataminer.__new__(Dataminer)
            with (
                patch.object(
                    Dataminer,
                    "get_manifests",
                    return_value=[
                        unrelated_bundle_manifest,
                        story_manifest,
                        unrelated_movie_manifest,
                        movie_manifest,
                        sound_manifest,
                    ],
                ),
                patch("src.dataminer.RobustDownloader") as downloader_cls,
            ):
                matches = miner.find_cdn_asset_queries(
                    plan.typed_queries,
                    limit=20,
                    settings=RuntimeSettings(output_dir=str(root)),
                )

            downloader_cls.return_value.close.assert_called_once()
            self.assertEqual(
                {(item.manifest_name, item.asset_name, item.match_roles) for item in matches},
                {
                    ("storydata2_assetmanifest", "storydata_movie_210800901.unity3d", ("movie_subtitle_filename",)),
                    ("movie2manifest", "movie_210800901.usm", ("supporting_movie_filename",)),
                    ("storydata2_assetmanifest", "storydata_2108009.unity3d", ("story_id",)),
                },
            )

    def test_movie_row_without_positive_story_id_omits_story_query(self) -> None:
        plan = build_metadata_search_plan(
            SimpleNamespace(
                table_name="movie",
                values={"movie_id": 210800901, "story_id": 0},
            )
        )
        self.assertEqual(
            [(item.value, item.role, item.manifest_names) for item in plan.typed_queries],
            [
                ("storydata_movie_210800901", "movie_subtitle_filename", ("storydata2_assetmanifest",)),
                ("210800901", "supporting_movie_filename", ("movie2manifest",)),
            ],
        )

    def test_non_story_tables_with_explicit_story_columns_emit_scoped_storydata_candidates(self) -> None:
        cases = (
            ("event_top_adv", {"id": 1, "story_id": 5004408}, "storydata_5004408"),
            (
                "empress_sfc_special_adv",
                {"id": 1, "princess_select_story_id": 9500017},
                "storydata_9500017",
            ),
            ("tower_schedule", {"id": 25, "opening_story_id": 7025000}, "storydata_7025000"),
            ("space_top_data", {"id": 3, "story_id": 4007003}, "storydata_4007003"),
            ("still", {"story_id": 4007003}, "storydata_4007003"),
        )
        for table_name, values, expected_story_query in cases:
            with self.subTest(table=table_name):
                plan = build_metadata_search_plan(
                    SimpleNamespace(table_name=table_name, values=values)
                )
                story_queries = [
                    item for item in plan.typed_queries if item.role == "story_id"
                ]
                self.assertEqual(len(story_queries), 1)
                self.assertEqual(story_queries[0].value, expected_story_query)
                self.assertEqual(story_queries[0].manifest_kinds, ("asset_bundle",))
                self.assertEqual(
                    story_queries[0].manifest_names,
                    ("storydata2_assetmanifest",),
                )

    def test_still_and_space_top_data_preserve_visual_queries_alongside_story_id(self) -> None:
        still_plan = build_metadata_search_plan(
            SimpleNamespace(
                table_name="still",
                values={"still_id": 400700301, "story_id": 4007003, "unit_id_1": 100111},
            )
        )
        self.assertEqual(
            [(item.value, item.role, item.manifest_names) for item in still_plan.typed_queries],
            [
                ("400700301", "still_id", ()),
                ("100111", "still_unit_id", ()),
                ("storydata_4007003", "story_id", ("storydata2_assetmanifest",)),
            ],
        )

        still_image_only = build_metadata_search_plan(
            SimpleNamespace(table_name="still", values={"still_id": 100101201, "story_id": 0})
        )
        self.assertEqual(
            [(item.value, item.role) for item in still_image_only.typed_queries],
            [("100101201", "still_id")],
        )

        space_plan = build_metadata_search_plan(
            SimpleNamespace(
                table_name="space_top_data",
                values={"bg_id": 500400, "story_id": 4007003},
            )
        )
        self.assertEqual(
            [(item.value, item.role, item.manifest_names) for item in space_plan.typed_queries],
            [
                ("storydata_4007003", "story_id", ("storydata2_assetmanifest",)),
                ("500400", "bg_id", ()),
            ],
        )

    def test_batched_cdn_queries_load_manifests_once_and_merge_match_provenance(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with tempfile.TemporaryDirectory() as temp_dir:
            settings = RuntimeSettings(output_dir=temp_dir)
            shared = AssetBundle(
                "unit_asset_100101_100111.unity3d",
                2048,
                Path(temp_dir) / "a/unit/assetbundle/unit_asset_100101_100111.unity3d",
                "shared-hash",
            )
            manifest = Manifest([shared], Path(temp_dir))
            queries = (
                MetadataAssetQuery(
                    "100101",
                    "unit_id",
                    ("asset_bundle",),
                    "unit_data relation",
                ),
                MetadataAssetQuery(
                    "100111",
                    "prefab_id_battle",
                    ("asset_bundle",),
                    "prefab relation",
                ),
            )
            with (
                patch.object(Dataminer, "get_manifests", return_value=[manifest]) as get_manifests,
                patch("src.dataminer.RobustDownloader") as downloader_cls,
            ):
                matches = miner.find_cdn_asset_queries(
                    queries,
                    settings=settings,
                )

            get_manifests.assert_called_once()
            downloader_cls.return_value.close.assert_called_once()
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0].matched_queries, ("100101", "100111"))
            self.assertEqual(matches[0].match_roles, ("unit_id", "prefab_id_battle"))
            self.assertEqual(
                matches[0].match_evidence,
                ("unit_data relation", "prefab relation"),
            )

    def test_batched_cdn_lookup_reserves_results_for_specific_related_ids(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            assets = [
                AssetBundle(
                    f"unit_asset_100101_{index}.unity3d",
                    2048,
                    root / f"a/unit/assetbundle/unit_asset_100101_{index}.unity3d",
                    f"unit-hash-{index}",
                )
                for index in range(55)
            ]
            assets.append(
                AssetBundle(
                    "unit_prefab_100111.unity3d",
                    2048,
                    root / "a/unit/assetbundle/unit_prefab_100111.unity3d",
                    "prefab-hash",
                )
            )
            manifest = Manifest(assets, root)
            queries = (
                MetadataAssetQuery(
                    "100101",
                    "unit_id",
                    ("asset_bundle",),
                    "Owning unit ID",
                ),
                MetadataAssetQuery(
                    "100111",
                    "prefab_id_battle",
                    ("asset_bundle",),
                    "Related battle prefab ID",
                ),
            )
            with (
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                patch("src.dataminer.RobustDownloader") as downloader_cls,
            ):
                matches = miner.find_cdn_asset_queries(
                    queries,
                    limit=50,
                    settings=RuntimeSettings(output_dir=str(root)),
                )

            downloader_cls.return_value.close.assert_called_once()
            self.assertEqual(len(matches), 26)
            prefab_matches = [
                item for item in matches
                if item.asset_name == "unit_prefab_100111.unity3d"
            ]
            self.assertEqual(len(prefab_matches), 1)
            self.assertEqual(prefab_matches[0].matched_queries, ("100111",))
            self.assertEqual(prefab_matches[0].match_roles, ("prefab_id_battle",))

    def test_dataminer_cdn_lookup_honors_manifest_scope_and_keeps_query_evidence(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with tempfile.TemporaryDirectory() as temp_dir:
            settings = RuntimeSettings(output_dir=temp_dir)
            manifests = [Manifest(), SoundManifest(), MovieManifest()]
            with (
                patch.object(Dataminer, "get_manifests", return_value=manifests),
                patch("src.dataminer.RobustDownloader") as downloader_cls,
            ):
                matches = miner.find_cdn_assets(
                    "vo_cmn_100101",
                    settings=settings,
                    query_role="homescreen_voice_filename",
                    query_evidence="Homescreen voice filename convention.",
                    allowed_kinds=("sound",),
                )

            downloader_cls.return_value.close.assert_called_once()
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0].kind, "sound")
            self.assertEqual(matches[0].matched_queries, ("vo_cmn_100101",))
            self.assertEqual(matches[0].match_roles, ("homescreen_voice_filename",))
            self.assertEqual(
                matches[0].match_evidence,
                ("Homescreen voice filename convention.",),
            )

    def test_story_cdn_candidate_search_is_scoped_to_story_manifest(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            story_file = AssetBundle(
                "storydata_9080155.unity3d",
                2048,
                root / "a/storydata/assetbundle/storydata_9080155.unity3d",
                "story-pool-token",
                raw_path="a/storydata_9080155.unity3d",
            )
            unrelated_file = AssetBundle(
                "storydata_9080155.unity3d",
                2048,
                root / "a/unit/assetbundle/storydata_9080155.unity3d",
                "unrelated-pool-token",
                raw_path="a/unit/storydata_9080155.unity3d",
            )
            story_manifest = Manifest([story_file], root)
            story_manifest.name = "storydata2_assetmanifest"
            unrelated_manifest = Manifest([unrelated_file], root)
            unrelated_manifest.name = "unit2_assetmanifest"
            plan = build_metadata_search_plan(
                SimpleNamespace(table_name="story_detail", values={"story_id": 9080155})
            )
            story_query = next(query for query in plan.typed_queries if query.role == "story_id")

            with (
                patch.object(
                    Dataminer,
                    "get_manifests",
                    return_value=[unrelated_manifest, story_manifest],
                ),
                patch("src.dataminer.RobustDownloader") as downloader_cls,
            ):
                matches = miner.find_cdn_asset_queries(
                    (story_query,),
                    limit=10,
                    settings=RuntimeSettings(output_dir=str(root)),
                )

            downloader_cls.return_value.close.assert_called_once()
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0].asset_name, "storydata_9080155.unity3d")
            self.assertEqual(matches[0].manifest_name, "storydata2_assetmanifest")
            self.assertEqual(matches[0].raw_path, "a/storydata_9080155.unity3d")
            self.assertEqual(matches[0].match_roles, ("story_id",))

    def test_manifest_search_returns_candidate_types_and_sizes(self) -> None:
        matches = iter_manifest_asset_matches(
            [Manifest(), SoundManifest(), MovieManifest()], '100101', limit=10
        )
        self.assertEqual(
            [(m.manifest_name, m.asset_name, m.kind, m.size) for m in matches],
            [
                ('unit2_assetmanifest', 'unit_chara_serif_100101.unity3d', 'asset_bundle', 2048),
                ('soundmanifest', 'vo_cmn_100101.awb', 'sound', 4096),
                ('movie2manifest', 'movie_100101.usm', 'movie', 8192),
            ],
        )
        self.assertTrue(all(match.path for match in matches))

    def test_manifest_search_preserves_same_filename_from_different_paths(self) -> None:
        first = AssetBundle(
            "same_name.unity3d", 2048, "a/one/assetbundle/same_name.unity3d", "hash-one"
        )
        second = AssetBundle(
            "same_name.unity3d", 2048, "a/two/assetbundle/same_name.unity3d", "hash-two"
        )
        manifest = Manifest([first, second], Path("."))

        matches = iter_manifest_asset_matches([manifest], "same_name", limit=10)

        self.assertEqual(len(matches), 2)
        self.assertEqual(
            {match.path for match in matches},
            {
                "a/one/assetbundle/same_name.unity3d",
                "a/two/assetbundle/same_name.unity3d",
            },
        )
        self.assertEqual({match.hash for match in matches}, {"hash-one", "hash-two"})

    def test_manifest_match_keeps_local_and_raw_cdn_paths_separate(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw_path = "a/unit_100101.unity3d"
            local_path = root / "a/unit/assetbundle/unit_100101.unity3d"
            item = AssetBundle(
                "unit_100101.unity3d",
                2048,
                local_path,
                "content-pool-token",
                raw_path=raw_path,
            )
            manifest = Manifest([item], base_dir=root)

            matches = iter_manifest_asset_matches(
                [manifest],
                "100101",
                query_role="unit_id",
                query_evidence="DB unit_id",
            )

            self.assertEqual(len(matches), 1)
            self.assertEqual(
                matches[0].path,
                "a/unit/assetbundle/unit_100101.unity3d",
            )
            self.assertEqual(matches[0].raw_path, raw_path)
            self.assertEqual(matches[0].hash, "content-pool-token")

    def test_download_api_routes_exact_objects_and_bypasses_unrelated_profile(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        calls = []
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            chosen_bundle = AssetBundle(
                'unit_chara_serif_100101.unity3d',
                2048,
                root / 'a/unit/assetbundle/unit_chara_serif_100101.unity3d',
                'bundle-hash-chosen',
            )
            # Same exposed filename, different CDN path/hash: only the chosen one
            # may enter the download pipeline.
            duplicate_bundle = AssetBundle(
                'unit_chara_serif_100101.unity3d',
                2048,
                root / 'a/legacy/assetbundle/unit_chara_serif_100101.unity3d',
                'bundle-hash-duplicate',
            )
            chosen_sound = SoundFile(
                'vo_cmn_100101.awb',
                4096,
                root / 'v/sound/awb/vo_cmn_100101.awb',
                'sound-hash',
            )
            manifests = [
                Manifest([chosen_bundle, duplicate_bundle], root),
                SoundManifest([chosen_sound], root),
            ]
            selected = [
                MetadataAssetMatch(
                    'unit2_assetmanifest',
                    'unit_chara_serif_100101.unity3d',
                    'asset_bundle',
                    2048,
                    'a/unit/assetbundle/unit_chara_serif_100101.unity3d',
                    'bundle-hash-chosen',
                ),
                MetadataAssetMatch(
                    'soundmanifest',
                    'vo_cmn_100101.awb',
                    'sound',
                    4096,
                    'v/sound/awb/vo_cmn_100101.awb',
                    'sound-hash',
                ),
            ]
            settings = RuntimeSettings(
                asset_content_profile='text_story',
                skip_unindexed_content_bundles=True,
                output_dir=str(root),
            )

            def fake_pipeline(_self, **kwargs):
                calls.append(kwargs)
                return DatamineSummary(
                    total_targets=len(kwargs["bundles"]) + len(kwargs["sounds"]) + len(kwargs["movies"]),
                    downloaded=len(kwargs["bundles"]) + len(kwargs["sounds"]) + len(kwargs["movies"]),
                )

            with (
                patch.object(Dataminer, "get_manifests", return_value=manifests),
                patch.object(Dataminer, "_run_pipeline", new=fake_pipeline),
                patch("src.dataminer.RobustDownloader") as downloader_cls,
            ):
                summary = miner.download_cdn_assets(selected, settings=settings)

            downloader_cls.return_value.close.assert_called_once()
            self.assertEqual(summary.downloaded, 2)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["bundles"], [chosen_bundle])
            self.assertEqual(calls[0]["sounds"], [chosen_sound])
            self.assertEqual(calls[0]["movies"], [])
            self.assertEqual(calls[0]["content_profile"], "all")
            self.assertTrue(calls[0]["index_asset_inventory"])
            self.assertEqual(calls[0]["settings"].asset_content_profile, "all")
            self.assertFalse(calls[0]["settings"].skip_unindexed_content_bundles)
            self.assertEqual(settings.asset_content_profile, "text_story")
            self.assertTrue(settings.skip_unindexed_content_bundles)

    def test_download_api_preserves_explicit_content_profile_for_exact_targets(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        calls = []
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bundle = AssetBundle(
                "unit_chara_serif_100101.unity3d",
                2048,
                root / "a/unit/assetbundle/unit_chara_serif_100101.unity3d",
                "bundle-hash",
            )
            manifest = Manifest([bundle], root)
            selected = [
                MetadataAssetMatch(
                    "unit2_assetmanifest",
                    bundle.name,
                    "asset_bundle",
                    bundle.size,
                    "a/unit/assetbundle/unit_chara_serif_100101.unity3d",
                    bundle.hash,
                )
            ]
            settings = RuntimeSettings(
                asset_content_profile=BundleContentProfile.ALL.value,
                skip_unindexed_content_bundles=True,
                output_dir=str(root),
            )

            def fake_pipeline(_self, **kwargs):
                calls.append(kwargs)
                return DatamineSummary(total_targets=1, downloaded=1)

            with (
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                patch.object(Dataminer, "_run_pipeline", new=fake_pipeline),
                patch("src.dataminer.RobustDownloader") as downloader_cls,
            ):
                summary = miner.download_cdn_assets(
                    selected,
                    settings=settings,
                    content_profile=BundleContentProfile.TEXT_AND_STORY,
                )

            downloader_cls.return_value.close.assert_called_once()
            self.assertEqual(summary.downloaded, 1)
            self.assertEqual(len(calls), 1)
            self.assertEqual(
                calls[0]["content_profile"],
                BundleContentProfile.TEXT_AND_STORY.value,
            )
            self.assertEqual(
                calls[0]["settings"].asset_content_profile,
                BundleContentProfile.TEXT_AND_STORY.value,
            )
            self.assertFalse(calls[0]["settings"].skip_unindexed_content_bundles)
            # A one-shot Delta/target profile must not mutate saved user settings.
            self.assertEqual(
                settings.asset_content_profile,
                BundleContentProfile.ALL.value,
            )
            self.assertTrue(settings.skip_unindexed_content_bundles)

    def test_download_api_rejects_unknown_content_profile_before_network_access(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        match = MetadataAssetMatch(
            "unit2_assetmanifest",
            "target.unity3d",
            "asset_bundle",
            10,
            "a/target.unity3d",
            "hash",
        )
        with self.assertRaisesRegex(ValueError, "Unknown AssetBundle content profile"):
            miner.download_cdn_assets([match], content_profile="not-a-profile")

    def test_metadata_selected_bundle_is_indexed_even_when_content_profile_is_all(self) -> None:
        class FakeDownloader:
            is_cancelled = False

            def __init__(self, *_args, **_kwargs) -> None:
                self.closed = False

            def close(self) -> None:
                self.closed = True

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bundle = RealAssetBundle(
                "a/storydata_1001012.unity3d",
                "story-hash",
                4,
                base_dir=root,
                manifest_name="storydata2_assetmanifest",
                truth_version=123456,
            )
            bundle.path.parent.mkdir(parents=True)
            bundle.path.write_bytes(b"data")
            miner = Dataminer.__new__(Dataminer)
            miner._version = 123456
            settings = RuntimeSettings(
                enable_convert=False,
                output_dir=str(root),
                max_convert_workers=1,
            )
            object_records = [
                {
                    "path_id": 101,
                    "object_type": "TextAsset",
                    "object_name": "storydata_1001012",
                    "container": "assets/resources/story/storydata_1001012",
                    "name_error": "",
                }
            ]

            def fake_worker_results(_worker, jobs, **_kwargs):
                self.assertEqual(len(jobs), 1)
                return iter(
                    [
                        (
                            0,
                            (BundleContentSummary(story_assets=1), object_records),
                            None,
                        )
                    ]
                )

            with (
                patch("src.dataminer.RobustDownloader", FakeDownloader),
                patch.object(RealAssetBundle, "download", return_value="skipped"),
                patch("src.dataminer._iter_worker_results", side_effect=fake_worker_results),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = miner._run_pipeline(
                    bundles=[bundle],
                    sounds=[],
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=1,
                    content_profile="all",
                    index_asset_inventory=True,
                )

            self.assertEqual(summary.skipped, 1)
            self.assertEqual(summary.asset_inventory_indexed_bundles, 1)
            self.assertEqual(summary.asset_inventory_indexed_objects, 1)
            self.assertEqual(summary.asset_inventory_failures, 0)

            inventory = AssetInventory(root / INVENTORY_FILENAME)
            indexed = inventory.list_bundle_objects(
                raw_path="a/storydata_1001012.unity3d",
                manifest_name="storydata2_assetmanifest",
                truth_version=123456,
            )
            self.assertEqual(len(indexed), 1)
            self.assertEqual(indexed[0]["path_id"], 101)
            self.assertEqual(indexed[0]["object_name"], "storydata_1001012")

    def test_download_api_rejects_stale_or_ambiguous_manifest_candidates_before_queueing(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            item_a = AssetBundle(
                "same.unity3d", 100, root / "a/one/assetbundle/same.unity3d", "hash-a"
            )
            item_b = AssetBundle(
                "same.unity3d", 100, root / "a/two/assetbundle/same.unity3d", "hash-b"
            )
            manifest = Manifest([item_a, item_b], root)
            settings = RuntimeSettings(output_dir=str(root))
            match = MetadataAssetMatch(
                "unit2_assetmanifest",
                "same.unity3d",
                "asset_bundle",
                100,
                "a/missing/assetbundle/same.unity3d",
                "missing-hash",
            )
            pipeline = patch.object(Dataminer, "_run_pipeline")
            with (
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                pipeline as pipeline_mock,
                patch("src.dataminer.RobustDownloader"),
            ):
                with self.assertRaisesRegex(ValueError, "not found"):
                    miner.download_cdn_assets([match], settings=settings)
            pipeline_mock.assert_not_called()

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_uncurated_text_rows_use_their_real_sqlite_primary_key(self) -> None:
        result = SimpleNamespace(
            table_name="future_numeric_line_table",
            key="line_id=7001001",
            values={"comment_text": "A newly discovered dialogue line"},
        )

        plan = build_metadata_search_plan(result)

        self.assertEqual(plan.query, "7001001")
        self.assertIn("line_id=7001001", plan.entity_label)

    def test_indexed_unity_object_search_returns_none_before_inventory_exists(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            miner = Dataminer.__new__(Dataminer)
            miner._settings = RuntimeSettings(output_dir=temp_dir)

            self.assertIsNone(
                miner.find_indexed_unity_objects(("100101",), settings=miner.settings)
            )

    def test_indexed_unity_object_search_deduplicates_ids_and_preserves_bundle_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            miner = Dataminer.__new__(Dataminer)
            miner._settings = RuntimeSettings(output_dir=str(root))
            inventory = AssetInventory(root / INVENTORY_FILENAME)

            inventory.index_bundle(
                truth_version=123456,
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata_1001012.unity3d",
                original_name="storydata_1001012.unity3d",
                content_hash="story-hash",
                expected_size=2048,
                local_path=root / "a/storydata/assetbundle/storydata_1001012.unity3d",
                objects=[
                    UnityObjectRecord(101, "TextAsset", "storydata_1001012"),
                    UnityObjectRecord(102, "MonoBehaviour", "story_reference_100101"),
                ],
            )
            inventory.index_bundle(
                truth_version=123456,
                manifest_name="unit2_assetmanifest",
                raw_path="a/unit_chara_100101.unity3d",
                original_name="unit_chara_100101.unity3d",
                content_hash="unit-hash",
                expected_size=4096,
                local_path=root / "a/unit/assetbundle/unit_chara_100101.unity3d",
                objects=[
                    UnityObjectRecord(201, "TextAsset", "unit_chara_100101"),
                ],
            )

            results = miner.find_indexed_unity_objects(
                ("1001012", "100101", "1001012"),
                settings=miner.settings,
            )

            self.assertIsNotNone(results)
            assert results is not None
            story_record = next(
                row for row in results if row["path_id"] == 101
            )
            self.assertEqual(
                story_record["matched_queries"], ["1001012", "100101"]
            )
            self.assertEqual(story_record["original_name"], "storydata_1001012.unity3d")
            self.assertEqual(story_record["manifest_name"], "storydata2_assetmanifest")
            self.assertEqual(story_record["raw_path"], "a/storydata_1001012.unity3d")
            self.assertEqual(story_record["object_type"], "TextAsset")
            self.assertEqual(len(results), 3)

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
