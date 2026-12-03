from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.asset_bundle import AssetBundle
from src.asset_inventory import AssetInventory, UnityObjectRecord, UnityTextField, INVENTORY_FILENAME
from src.config import RuntimeSettings
from src.dataminer import DatamineSummary, Dataminer
from src.metadata_asset_links import MetadataAssetMatch, iter_manifest_asset_matches
from src.metadata_unity_links import (
    MetadataJapaneseTextReference,
    build_metadata_unity_link_rows,
    build_unity_inspection_target,
    collect_metadata_japanese_texts,
)


class MetadataUnityLinkTests(unittest.TestCase):
    def test_builds_exact_inspection_target_and_rejects_non_candidates(self) -> None:
        link = {
            "evidence_level": "identifier_candidate",
            "kind": "asset_bundle",
            "manifest_name": "unit2_assetmanifest",
            "asset_name": "unit_100101.unity3d",
            "path": r"a\unit\assetbundle\unit_100101.unity3d",
            "hash": "bundle-hash",
            "cdn_size": 4096,
            "matched_queries": ["100101", "500040"],
            "match_roles": ["unit_id", "bg_id"],
            "match_evidence": ["unit row", "linked background row"],
        }

        target = build_unity_inspection_target(link)

        self.assertEqual(target.manifest_name, "unit2_assetmanifest")
        self.assertEqual(target.asset_name, "unit_100101.unity3d")
        self.assertEqual(target.kind, "asset_bundle")
        self.assertEqual(target.path, "a/unit/assetbundle/unit_100101.unity3d")
        self.assertEqual(target.hash, "bundle-hash")
        self.assertEqual(target.size, 4096)
        self.assertEqual(target.matched_queries, ("100101", "500040"))

        audio_link = {**link, "kind": "sound"}
        with self.assertRaisesRegex(ValueError, "Only Unity AssetBundle"):
            build_unity_inspection_target(audio_link)

        combined_link = {**link, "evidence_level": "combined"}
        with self.assertRaisesRegex(ValueError, "Only an uninspected"):
            build_unity_inspection_target(combined_link)

        incomplete_link = {**link, "path": ""}
        with self.assertRaisesRegex(ValueError, "missing its exact manifest"):
            build_unity_inspection_target(incomplete_link)

    def test_collects_only_japanese_source_fields_with_record_provenance(self) -> None:
        result = SimpleNamespace(
            table_name="unit_comments",
            key="id=11",
            title="ホーム会話",
            values={
                "unit_id": 100101,
                "description": "こんにちは。",
                "english_note": "English only",
                "other": ["まだだよ", 12, None],
            },
            derived={"Generated explanation": "説明文はここでは対象外"},
        )

        references = collect_metadata_japanese_texts(result)

        self.assertEqual(
            [(item.source_table, item.record_key, item.field_path, item.source_text)
             for item in references],
            [
                ("unit_comments", "id=11", "values.description", "こんにちは。"),
                ("unit_comments", "id=11", "values.other[0]", "まだだよ"),
            ],
        )

    def test_skill_result_keeps_related_source_table_and_action_key(self) -> None:
        result = SimpleNamespace(
            table_name="unit_skill_data → skill_data → skill_action",
            key="unit_id=100101; slot=1; skill_id=123456",
            title="Skill",
            values={
                "unit_data": {"unit_id": 100101, "unit_name": "ヒヨリ"},
                "base_skill_data": {"skill_id": 123456, "description": "敵に物理ダメージ"},
                "skill_action_records": [
                    {"action_id": 7788, "description": "防御力を下げる"}
                ],
            },
        )

        references = collect_metadata_japanese_texts(result)

        self.assertEqual(
            [(item.source_table, item.record_key, item.source_text)
             for item in references],
            [
                ("unit_data", "unit_id=100101", "ヒヨリ"),
                ("skill_data", "skill_id=123456", "敵に物理ダメージ"),
                ("skill_action", "action_id=7788", "防御力を下げる"),
            ],
        )
        self.assertIn("skill_action_records[0].description", references[2].field_path)

    def test_skill_override_list_keeps_each_override_record_key(self) -> None:
        result = SimpleNamespace(
            table_name="unit_skill_data → skill_data → skill_action",
            key="unit_id=100101; slot=1; skill_id=123456",
            title="Skill",
            values={
                "unit_skill_data_rf": [
                    {"skill_id": 123456, "min_lv": 2, "max_lv": 10, "description": "強化スキル"},
                    {"skill_id": 123457, "min_lv": 11, "max_lv": 99, "description": "上位スキル"},
                ],
            },
        )

        references = collect_metadata_japanese_texts(result)

        self.assertEqual(
            [(item.source_table, item.record_key, item.source_text) for item in references],
            [
                ("unit_skill_data_rf", "skill_id=123456; min_lv=2; max_lv=10", "強化スキル"),
                ("unit_skill_data_rf", "skill_id=123457; min_lv=11; max_lv=99", "上位スキル"),
            ],
        )

    def test_text_only_db_record_can_match_local_unity_without_an_identifier(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / INVENTORY_FILENAME)
            inventory.index_bundle(
                truth_version=779,
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata/assetbundle/storydata_text_only.unity3d",
                original_name="storydata_text_only.unity3d",
                content_hash="story-hash",
                expected_size=100,
                local_path=root / "storydata_text_only.unity3d",
                objects=[
                    UnityObjectRecord(
                        41,
                        "TextAsset",
                        "dialogue_label",
                        japanese_texts=(UnityTextField("m_Script", "識別子のない台詞"),),
                    )
                ],
            )
            miner = Dataminer.__new__(Dataminer)
            miner._settings = RuntimeSettings(output_dir=str(root), version=779)
            miner._version = 779
            result = SimpleNamespace(
                table_name="future_dialogue_table",
                key="",
                title="Text-only dialogue row",
                values={"description": "識別子のない台詞"},
                derived={},
            )

            with patch.object(Dataminer, "find_cdn_asset_queries") as find_cdn:
                report = miner.cross_reference_metadata_with_indexed_unity_text(result)

            find_cdn.assert_not_called()
            self.assertTrue(report["cdn_lookup_skipped"])
            self.assertEqual(report["cdn_candidate_count"], 0)
            self.assertEqual(report["exact_text_match_count"], 1)
            self.assertEqual(report["links"][0]["evidence_level"], "exact_text_match")
            self.assertEqual(report["links"][0]["unity_text_matches"][0]["path_id"], 41)

    def test_unity_object_identifier_tokens_are_reported_without_semantic_claims(self) -> None:
        object_hits = [
            {
                "manifest_name": "storydata2_assetmanifest",
                "original_name": "storydata_1209003.unity3d",
                "raw_path": "a/storydata/assetbundle/storydata_1209003.unity3d",
                "content_hash": "bundle-hash",
                "truth_version": 777,
                "local_path": "C:/assets/storydata_1209003.unity3d",
                "matched_query": "1209003",
                "match_role": "story_id",
                "match_evidence": "story_detail.story_id",
                "matched_field": "object_name",
                "matched_value": "storydata_1209003",
                "path_id": 1001,
                "object_type": "TextAsset",
                "object_name": "storydata_1209003",
                "container": "assets/story/storydata_1209003",
            },
            {
                "manifest_name": "storydata2_assetmanifest",
                "original_name": "storydata_1209003.unity3d",
                "raw_path": "a/storydata/assetbundle/storydata_1209003.unity3d",
                "content_hash": "bundle-hash",
                "truth_version": 777,
                "local_path": "C:/assets/storydata_1209003.unity3d",
                "matched_query": "1209003",
                "match_role": "skill_id",
                "match_evidence": "skill_data.skill_id",
                "matched_field": "container",
                "matched_value": "assets/story/storydata_1209003",
                "path_id": 1001,
                "object_type": "TextAsset",
                "object_name": "storydata_1209003",
                "container": "assets/story/storydata_1209003",
            },
        ]

        links = build_metadata_unity_link_rows((), (), (), object_hits)

        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["evidence_level"], "unity_object_identifier")
        self.assertEqual(links[0]["matched_identifier_count"], 2)
        self.assertEqual(
            {item["match_role"] for item in links[0]["unity_identifier_matches"]},
            {"story_id", "skill_id"},
        )
        self.assertIn("not proof", links[0]["evidence_note"].casefold())
        self.assertIn("namespaces may overlap", links[0]["evidence_note"].casefold())

    def test_cdn_candidate_and_object_token_combine_only_with_matching_nonempty_hash(self) -> None:
        hit = {
            "manifest_name": "storydata2_assetmanifest",
            "original_name": "storydata_1209003.unity3d",
            "raw_path": "a/storydata/assetbundle/storydata_1209003.unity3d",
            "content_hash": "bundle-hash",
            "truth_version": 777,
            "local_path": "C:/assets/storydata_1209003.unity3d",
            "matched_query": "1209003",
            "match_role": "skill_id",
            "match_evidence": "skill_data.skill_id",
            "matched_field": "object_name",
            "matched_value": "storydata_1209003",
            "path_id": 1001,
            "object_type": "TextAsset",
            "object_name": "storydata_1209003",
            "container": "assets/story/storydata_1209003",
        }
        candidate = MetadataAssetMatch(
            "storydata2_assetmanifest",
            "storydata_1209003.unity3d",
            "asset_bundle",
            100,
            "a/storydata/assetbundle/storydata_1209003.unity3d",
            "bundle-hash",
            ("1209003",),
            ("story_id",),
            ("DB story_id",),
        )

        matched = build_metadata_unity_link_rows((), (), [candidate], [hit])
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["evidence_level"], "identifier_and_object_match")
        self.assertEqual(
            matched[0]["evidence_label"],
            "CDN identifier + Unity object ID token",
        )

        mismatch_candidate = MetadataAssetMatch(
            "storydata2_assetmanifest",
            "storydata_1209003.unity3d",
            "asset_bundle",
            100,
            "a/storydata/assetbundle/storydata_1209003.unity3d",
            "different-hash",
            ("1209003",),
            ("story_id",),
            ("DB story_id",),
        )
        separated = build_metadata_unity_link_rows(
            (), (), [mismatch_candidate], [hit]
        )
        self.assertEqual(len(separated), 2)
        self.assertEqual(
            {item["evidence_level"] for item in separated},
            {"unity_object_identifier", "identifier_candidate"},
        )

    def test_story_identifier_link_keeps_parser_status_and_parsed_source_fields(self) -> None:
        hit = {
            "manifest_name": "storydata2_assetmanifest",
            "original_name": "storydata_1209003.unity3d",
            "raw_path": "a/storydata/assetbundle/storydata_1209003.unity3d",
            "pool_token": "story-pool",
            "truth_version": 777,
            "path_id": 501,
            "object_type": "TextAsset",
            "object_name": "script_1209003",
            "container": "assets/resources/story/script_1209003",
            "matched_query": "1209003",
            "match_role": "story_id",
            "match_evidence": "story_detail.story_id",
            "matched_field": "object_name",
            "matched_value": "script_1209003",
            "content_parser": "story_deserializer_raw_v1",
            "content_parse_status": "parsed",
            "content_parse_error": "",
            "japanese_text_fields": [
                {
                    "field_path": "story.commands[0].arguments[1]",
                    "source_text": "これはStoryの原文です。",
                }
            ],
        }

        links = build_metadata_unity_link_rows((), (), (), [hit])

        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["evidence_level"], "unity_object_identifier")
        identifier = links[0]["unity_identifier_matches"][0]
        self.assertEqual(identifier["content_parser"], "story_deserializer_raw_v1")
        self.assertEqual(identifier["content_parse_status"], "parsed")
        self.assertEqual(identifier["content_parse_error"], "")
        self.assertEqual(
            identifier["japanese_text_fields"],
            [
                {
                    "field_path": "story.commands[0].arguments[1]",
                    "source_text": "これはStoryの原文です。",
                }
            ],
        )

    def test_builds_combined_exact_text_and_identifier_evidence_without_overclaiming(self) -> None:
        references = (
            MetadataJapaneseTextReference(
                "unit_comments", "id=11", "values.description", "こんにちは。"
            ),
        )
        indexed = [
            {
                "manifest_name": "unit2_assetmanifest",
                "original_name": "unit_100101.unity3d",
                "raw_path": "a/unit/assetbundle/unit_100101.unity3d",
                "content_hash": "hash-a",
                "truth_version": 777,
                "local_path": "C:/assets/unit_100101.unity3d",
                "source_text": "こんにちは。",
                "field_path": "m_Text",
                "path_id": 1001,
                "object_type": "TextAsset",
                "object_name": "unit_label",
            },
            {
                "manifest_name": "unit2_assetmanifest",
                "original_name": "unit_100102.unity3d",
                "raw_path": "a/unit/assetbundle/unit_100102.unity3d",
                "content_hash": "hash-b",
                "truth_version": 777,
                "local_path": "C:/assets/unit_100102.unity3d",
                "source_text": "こんにちは。",
                "field_path": "m_Text",
                "path_id": 1002,
                "object_type": "TextAsset",
                "object_name": "shared_label",
            },
        ]
        candidates = [
            MetadataAssetMatch(
                "unit2_assetmanifest",
                "unit_100101.unity3d",
                "asset_bundle",
                100,
                "a/unit/assetbundle/unit_100101.unity3d",
                "hash-a",
                ("100101",),
                ("unit_id",),
                ("unit_data link",),
            ),
            MetadataAssetMatch(
                "unit2_assetmanifest",
                "unit_100103.unity3d",
                "asset_bundle",
                100,
                "a/unit/assetbundle/unit_100103.unity3d",
                "hash-c",
                ("100101",),
                ("unit_id",),
                ("Filename hit only",),
            ),
        ]

        links = build_metadata_unity_link_rows(references, indexed, candidates)

        self.assertEqual(
            [row["evidence_level"] for row in links],
            ["combined", "exact_text_match", "identifier_candidate"],
        )
        self.assertEqual(links[0]["matched_text_count"], 1)
        self.assertEqual(links[0]["matched_queries"], ["100101"])
        self.assertEqual(links[1]["matched_text_count"], 1)
        self.assertEqual(links[2]["matched_text_count"], 0)
        self.assertIn("not proof", links[0]["evidence_note"].casefold())

    def test_hash_mismatch_keeps_exact_text_and_cdn_candidate_separate(self) -> None:
        references = (
            MetadataJapaneseTextReference(
                "unit_comments", "id=11", "values.description", "こんにちは。"
            ),
        )
        indexed = [{
            "manifest_name": "unit2_assetmanifest",
            "original_name": "unit_100101.unity3d",
            "raw_path": "a/unit/assetbundle/unit_100101.unity3d",
            "content_hash": "local-hash",
            "truth_version": 777,
            "source_text": "こんにちは。",
            "field_path": "m_Text",
            "path_id": 1001,
            "object_type": "TextAsset",
        }]
        candidate = MetadataAssetMatch(
            "unit2_assetmanifest",
            "unit_100101.unity3d",
            "asset_bundle",
            100,
            "a/unit/assetbundle/unit_100101.unity3d",
            "different-cdn-hash",
            ("100101",),
            ("unit_id",),
            ("DB unit_id",),
        )

        links = build_metadata_unity_link_rows(references, indexed, [candidate])

        self.assertEqual(
            {row["evidence_level"] for row in links},
            {"exact_text_match", "identifier_candidate"},
        )
        self.assertEqual(len(links), 2)
        self.assertFalse(any(row["evidence_level"] == "combined" for row in links))

    def test_dataminer_cross_reference_filters_to_current_version_and_merges_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / INVENTORY_FILENAME)
            inventory.index_bundle(
                truth_version=777,
                manifest_name="unit2_assetmanifest",
                raw_path="a/unit/assetbundle/unit_100101.unity3d",
                original_name="unit_100101.unity3d",
                content_hash="hash-a",
                expected_size=100,
                local_path=root / "unit_100101.unity3d",
                objects=[
                    UnityObjectRecord(
                        1001,
                        "TextAsset",
                        "unit_100101_unit_label",
                        japanese_texts=(UnityTextField("m_Text", "こんにちは。"),),
                    )
                ],
            )
            miner = Dataminer.__new__(Dataminer)
            miner._settings = RuntimeSettings(output_dir=str(root), version=777)
            miner._version = 777
            result = SimpleNamespace(
                table_name="unit_comments",
                key="id=11",
                title="ホーム会話",
                values={"unit_id": 100101, "description": "こんにちは。"},
                derived={},
            )
            candidate = MetadataAssetMatch(
                "unit2_assetmanifest",
                "unit_100101.unity3d",
                "asset_bundle",
                100,
                "a/unit/assetbundle/unit_100101.unity3d",
                "hash-a",
                ("100101",),
                ("unit_id",),
                ("DB unit_id",),
            )

            with patch.object(
                Dataminer,
                "find_cdn_asset_queries",
                return_value=[candidate],
            ) as find_cdn:
                report = miner.cross_reference_metadata_with_indexed_unity_text(result)

            find_cdn.assert_called_once()
            self.assertTrue(report["inventory_available"])
            self.assertEqual(report["truth_version"], 777)
            self.assertEqual(report["metadata_text_reference_count"], 1)
            self.assertEqual(report["exact_text_match_count"], 1)
            self.assertEqual(report["cdn_candidate_count"], 1)
            self.assertEqual(report["link_count"], 1)
            self.assertEqual(report["links"][0]["evidence_level"], "combined")
            self.assertEqual(report["links"][0]["unity_text_matches"][0]["path_id"], 1001)
            self.assertEqual(report["object_identifier_match_count"], 1)
            self.assertEqual(report["links"][0]["matched_identifier_count"], 1)
            self.assertEqual(
                report["links"][0]["unity_identifier_matches"][0]["match_role"],
                "unit_id",
            )


    def test_db_record_without_japanese_text_can_match_typed_unity_object_id(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / INVENTORY_FILENAME)
            inventory.index_bundle(
                truth_version=780,
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata/assetbundle/storydata_1209003.unity3d",
                original_name="storydata_1209003.unity3d",
                content_hash="story-hash",
                expected_size=100,
                local_path=root / "storydata_1209003.unity3d",
                objects=[
                    UnityObjectRecord(
                        1209,
                        "TextAsset",
                        "storydata_1209003",
                        "assets/story/storydata_1209003",
                    )
                ],
            )
            miner = Dataminer.__new__(Dataminer)
            miner._settings = RuntimeSettings(output_dir=str(root), version=780)
            miner._version = 780
            result = SimpleNamespace(
                table_name="story_detail",
                key="story_id=1209003",
                title="Story 1209003",
                values={"story_id": 1209003},
                derived={},
            )

            with patch.object(
                Dataminer,
                "find_cdn_asset_queries",
                return_value=[],
            ) as find_cdn:
                report = miner.cross_reference_metadata_with_indexed_unity_text(result)

            find_cdn.assert_called_once()
            self.assertEqual(report["metadata_text_reference_count"], 0)
            self.assertEqual(report["exact_text_match_count"], 0)
            self.assertEqual(report["object_identifier_match_count"], 2)
            self.assertEqual(report["link_count"], 1)
            self.assertEqual(
                report["links"][0]["evidence_level"],
                "unity_object_identifier",
            )
            self.assertEqual(
                report["links"][0]["unity_identifier_matches"][0]["match_role"],
                "story_id",
            )

    def test_cdn_and_unity_cross_evidence_uses_raw_path_but_download_uses_local_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw_path = "a/unit_100101.unity3d"
            bundle = AssetBundle(
                raw_path,
                "pool-token-a",
                100,
                base_dir=root,
                manifest_name="unit2_assetmanifest",
                truth_version=777,
                content_md5="content-md5-a",
            )
            local_relative = "a/unit/assetbundle/unit_100101.unity3d"
            self.assertEqual(bundle.path.relative_to(root).as_posix(), local_relative)

            class Manifest:
                name = "unit2_assetmanifest"
                _base_dir = root

                def get_files(self, _query: str = "", *, literal: bool = False):
                    return [bundle]

            manifest = Manifest()
            candidates = iter_manifest_asset_matches(
                [manifest],
                "100101",
                query_role="unit_id",
                query_evidence="DB unit_id",
            )
            self.assertEqual(len(candidates), 1)
            candidate = candidates[0]
            self.assertEqual(candidate.path, local_relative)
            self.assertEqual(candidate.raw_path, raw_path)
            self.assertEqual(candidate.pool_token, "pool-token-a")
            self.assertEqual(candidate.content_md5, "content-md5-a")

            references = (
                MetadataJapaneseTextReference(
                    "unit_comments",
                    "id=11",
                    "values.description",
                    "こんにちは。",
                ),
            )
            indexed = [
                {
                    "manifest_name": "unit2_assetmanifest",
                    "original_name": "unit_100101.unity3d",
                    "raw_path": raw_path,
                    "content_hash": "pool-token-a",
                    "truth_version": 777,
                    "local_path": str(bundle.path),
                    "source_text": "こんにちは。",
                    "field_path": "m_Text",
                    "path_id": 1001,
                    "object_type": "TextAsset",
                    "object_name": "unit_label",
                }
            ]

            combined = build_metadata_unity_link_rows(references, indexed, candidates)
            self.assertEqual(len(combined), 1)
            self.assertEqual(combined[0]["evidence_level"], "combined")
            self.assertEqual(combined[0]["raw_path"], raw_path)

            # A different raw CDN identity must not merge merely because the
            # transformed local output path and filename look equivalent.
            wrong_path_candidate = MetadataAssetMatch(
                candidate.manifest_name,
                candidate.asset_name,
                candidate.kind,
                candidate.size,
                candidate.path,
                candidate.hash,
                candidate.matched_queries,
                candidate.match_roles,
                candidate.match_evidence,
                "a/another_100101.unity3d",
            )
            separated = build_metadata_unity_link_rows(
                references,
                indexed,
                [wrong_path_candidate],
            )
            self.assertEqual(
                {row["evidence_level"] for row in separated},
                {"exact_text_match", "identifier_candidate"},
            )

            candidate_only = build_metadata_unity_link_rows((), (), candidates)[0]
            target = build_unity_inspection_target(candidate_only)
            self.assertEqual(target.path, local_relative)
            self.assertEqual(target.raw_path, raw_path)

            # The explicit-download resolver must continue using the local
            # output-relative path while retaining raw_path as evidence metadata.
            miner = Dataminer.__new__(Dataminer)
            settings = RuntimeSettings(output_dir=str(root), version=777)
            expected_summary = DatamineSummary(total_targets=1)
            with (
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                patch.object(Dataminer, "_run_pipeline", return_value=expected_summary) as pipeline,
                patch("src.dataminer.RobustDownloader") as downloader,
            ):
                result = miner.download_cdn_assets([target], settings=settings)

            self.assertIs(result, expected_summary)
            downloader.return_value.close.assert_called_once()
            pipeline.assert_called_once()
            self.assertEqual(pipeline.call_args.kwargs["bundles"], [bundle])

    def test_same_pool_token_with_conflicting_manifest_md5_stays_separate(self) -> None:
        references = (
            MetadataJapaneseTextReference(
                "story_detail", "story_id=1001001", "values.title", "こんにちは。"
            ),
        )
        indexed = [
            {
                "manifest_name": "storydata2_assetmanifest",
                "original_name": "storydata_1001001.unity3d",
                "raw_path": "a/storydata_1001001.unity3d",
                "pool_token": "same-pool-token",
                "manifest_content_md5": "a" * 32,
                "truth_version": 777,
                "local_path": "C:/assets/storydata_1001001.unity3d",
                "source_text": "こんにちは。",
                "field_path": "m_Script",
                "path_id": 1001,
                "object_type": "TextAsset",
                "object_name": "storydata_1001001",
            }
        ]
        candidate = MetadataAssetMatch(
            "storydata2_assetmanifest",
            "storydata_1001001.unity3d",
            "asset_bundle",
            128,
            "a/storydata/assetbundle/storydata_1001001.unity3d",
            "same-pool-token",
            ("1001001",),
            ("story_id",),
            ("story_detail.story_id",),
            "a/storydata_1001001.unity3d",
            "b" * 32,
        )

        links = build_metadata_unity_link_rows(references, indexed, [candidate])

        self.assertEqual(
            {link["evidence_level"] for link in links},
            {"exact_text_match", "identifier_candidate"},
        )
        self.assertNotIn(
            "combined",
            {link["evidence_level"] for link in links},
            "A shared pool token cannot override contradictory manifest content digests.",
        )

    def test_same_pool_token_and_manifest_md5_can_combine(self) -> None:
        references = (
            MetadataJapaneseTextReference(
                "story_detail", "story_id=1001001", "values.title", "こんにちは。"
            ),
        )
        digest = "c" * 32
        indexed = [
            {
                "manifest_name": "storydata2_assetmanifest",
                "original_name": "storydata_1001001.unity3d",
                "raw_path": "a/storydata_1001001.unity3d",
                "pool_token": "same-pool-token",
                "manifest_content_md5": digest,
                "truth_version": 777,
                "local_path": "C:/assets/storydata_1001001.unity3d",
                "source_text": "こんにちは。",
                "field_path": "m_Script",
                "path_id": 1001,
                "object_type": "TextAsset",
                "object_name": "storydata_1001001",
            }
        ]
        candidate = MetadataAssetMatch(
            "storydata2_assetmanifest",
            "storydata_1001001.unity3d",
            "asset_bundle",
            128,
            "a/storydata/assetbundle/storydata_1001001.unity3d",
            "same-pool-token",
            ("1001001",),
            ("story_id",),
            ("story_detail.story_id",),
            "a/storydata_1001001.unity3d",
            digest,
        )

        links = build_metadata_unity_link_rows(references, indexed, [candidate])

        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["evidence_level"], "combined")
        self.assertEqual(links[0]["pool_token"], "same-pool-token")
        self.assertEqual(links[0]["manifest_content_md5"], digest)

    def test_keeps_exact_text_evidence_when_cdn_lookup_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / INVENTORY_FILENAME)
            inventory.index_bundle(
                truth_version=778,
                manifest_name="unit2_assetmanifest",
                raw_path="a/unit/assetbundle/unit_100101.unity3d",
                original_name="unit_100101.unity3d",
                content_hash="hash-a",
                expected_size=100,
                local_path=root / "unit_100101.unity3d",
                objects=[
                    UnityObjectRecord(
                        1001,
                        "TextAsset",
                        "unit_label",
                        japanese_texts=(UnityTextField("m_Text", "こんにちは。"),),
                    )
                ],
            )
            miner = Dataminer.__new__(Dataminer)
            miner._settings = RuntimeSettings(output_dir=str(root), version=778)
            miner._version = 778
            result = SimpleNamespace(
                table_name="unit_comments",
                key="id=11",
                title="ホーム会話",
                values={"unit_id": 100101, "description": "こんにちは。"},
                derived={},
            )

            with patch.object(
                Dataminer,
                "find_cdn_asset_queries",
                side_effect=RuntimeError("manifest unavailable"),
            ):
                report = miner.cross_reference_metadata_with_indexed_unity_text(result)

            self.assertIn("manifest unavailable", report["cdn_error"])
            self.assertEqual(report["exact_text_match_count"], 1)
            self.assertEqual(report["link_count"], 1)
            self.assertEqual(report["links"][0]["evidence_level"], "exact_text_match")



if __name__ == "__main__":
    unittest.main()
