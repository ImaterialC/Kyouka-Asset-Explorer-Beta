from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.asset_bundle import AssetBundle
from src.asset_inventory import AssetInventory
from src.parser_lab import run_parser_lab
from src.story_deserializer import CommandId, deserialize_story_raw
from src.unity_text import CORPUS_EXTRACTION_BOUNDS


# Exact rows from PriconneAssetExtractor/manifest/storydata2_assetmanifest
# at commit 122eda14a390d1f7b911c2c408dd71df7ac2d64f.
# The DB TruthVersion is intentionally not asserted by this sample-only test.
STORY_SAMPLES = (
    {
        "local_name": "1001012.unity3d",
        "raw_path": "a/storydata_1001012.unity3d",
        "object_name": "storydata_1001012",
        "size": 21354,
        "md5": "12feafa5793939ebd679dc9d85968964",
        "pool_token": "189ed01f9f9a9035",
    },
    {
        "local_name": "1209003.unity3d",
        "raw_path": "a/storydata_1209003.unity3d",
        "object_name": "storydata_1209003",
        "size": 24482,
        "md5": "f6513c0822d16f6c9768f24bf8d64edb",
        "pool_token": "391d0622e8e226ba",
    },
    {
        "local_name": "1236001.unity3d",
        "raw_path": "a/storydata_1236001.unity3d",
        "object_name": "storydata_1236001",
        "size": 19623,
        "md5": "4eae5c720b427b775882fadfd55a3b59",
        "pool_token": "ac567b92b639e3c4",
        "sha256": "25904609e52a037e1306dc36154223b9466950827c4f9cbaa1853b19fe1ae05c",
    },
)

MOVIE_SUBTITLE_SAMPLE = {
    "local_name": "movie_210800901.unity3d",
    "raw_path": "a/storydata_movie_210800901.unity3d",
    "object_name": "movie_210800901",
    "size": 3005,
    "md5": "19592f26611f2a1bd6a3d25bcbcb3623",
    "sha256": "5a9c8dfb6540f84286dcbbb233dff592224b0c638f7c1ee2aba73b5876845b06",
    "japanese_text_field_count": 28,
}

ADDITIONAL_STORY_SAMPLES = (
    {
        "local_name": "0000011.unity3d",
        "object_name": "storydata_0000011",
        "size": 3148,
        "md5": "5e15c9685c0e9bbc1b97759d352d6488",
        "sha256": "4c6e682d9f09b996e769ce533e7443c1aef06c42fcf999f5cf0e2f1b63523494",
    },
    {
        "local_name": "2103004.unity3d",
        "object_name": "storydata_2103004",
        "size": 12664,
        "md5": "6e81183e2ae31bf1b6592c5a4eb3f57b",
        "sha256": "6d36d20acd950a16ef31ed980b78553c079ac8408873db3b1e78d3e2cf5f992a",
    },
    {
        "local_name": "3006001.unity3d",
        "object_name": "storydata_3006001",
        "size": 12550,
        "md5": "64438273bc07885ce94553baf9c6b3d4",
        "sha256": "5e7c0dd2b3184ca53ffde2505cc5ea265bb28a82975986eea6d7f2ed4d9c28a5",
    },
    {
        "local_name": "4007003.unity3d",
        "object_name": "storydata_4007003",
        "size": 9529,
        "md5": "11ab5eb6cb761a8e0af59c31b26c4db9",
        "sha256": "2dbaf7009c82e07826e6a98d55fa6bdae9ece3b06ed4c6655c618c5b1a093157",
    },
    {
        "local_name": "5004408.unity3d",
        "object_name": "storydata_5004408",
        "size": 2666,
        "md5": "e491765c6f581fbc0a84b2a6ddaa5604",
        "sha256": "7bd65c0984b5984ccfd43ca5ddc80b8c199683488dd6f175a33c73ea1ffd19bd",
    },
    {
        "local_name": "6052110.unity3d",
        "object_name": "storydata_6052110",
        "size": 4177,
        "md5": "f4a0b1a78de7b8693c021370dc772634",
        "sha256": "03aa480e9cc3dee83008b44aac918dcff241717429b04395cacb3164c8c95a8c",
    },
    {
        "local_name": "7025000.unity3d",
        "object_name": "storydata_7025000",
        "size": 7001,
        "md5": "3d3f850384101ceb3c6efd4a3d428c28",
        "sha256": "4dfb64054ae3599d903d79b3c1237e40c0306deee8a707cc47729443b7e15aa3",
    },
    {
        "local_name": "9100312.unity3d",
        "object_name": "storydata_9100312",
        "size": 6892,
        "md5": "6b04b5d05f84d6ac661194aec58ad561",
        "sha256": "0c3db69b204e22ee00f05076f5c59eb57a45fd49131f5fa8b7f830e92d450316",
        "expected_unknowns": {"112:UNKNOWN_112": 3, "122:UNKNOWN_122": 23},
    },
    {
        "local_name": "9500017.unity3d",
        "object_name": "storydata_9500017",
        "size": 5039,
        "md5": "e44e794c09f22e579827179ce0eb0fbc",
        "sha256": "095d91f1d623d83c31cadfcd34a3b6c46b69fa25188d5cf6132dc9dc7fc72aa1",
        "expected_unknowns": {"122:UNKNOWN_122": 11},
    },
)

# Frozen row values from a read-only query of the exact DB identity below.
# CI intentionally does not vendor or open the database file.
STORY_1236001_DB_ROW_REFERENCE = {
    "database_filename": "PriconneMasterDatabase_10071800.db",
    "database_size": 52_756_480,
    "database_sha256": "63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e",
    "quick_check": "ok",
    "user_version": 0,
    "application_id": 0,
    "table": "story_detail",
    "key": "story_id",
    "story_id": 1236001,
    "requirement_id": 123601,
    "story_group_id": 1236,
    "title": "トモ（ハロウィン） 第1話",
    "sub_title": "仮装少女の人助け",
}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_story_sample_path(
    local_name: str,
    *,
    repository_root: Path | None = None,
) -> Path | None:
    """Resolve an external Story sample without silently bypassing explicit overrides."""
    env_dir = os.environ.get("KYOUKA_STORY_SAMPLE_DIR", "").strip()
    if env_dir:
        candidate = Path(env_dir) / local_name
        return candidate if candidate.is_file() else None

    repo_root = repository_root or Path(__file__).resolve().parents[1]
    candidates = (
        repo_root.parent / "Kyouka-Reference" / "sample" / local_name,
        repo_root / "sample" / "story" / local_name,
        repo_root / local_name,
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


class RealStorySampleAcceptanceTests(unittest.TestCase):
    """Run the real Story fixture files through UnityPy, Story parser, and inventory."""

    def test_story_sample_resolver_returns_none_for_empty_override_or_missing_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as empty_override_dir:
            with patch.dict(os.environ, {"KYOUKA_STORY_SAMPLE_DIR": empty_override_dir}):
                self.assertIsNone(_resolve_story_sample_path("1001012.unity3d"))

        with tempfile.TemporaryDirectory() as isolated_parent:
            fake_repo_root = Path(isolated_parent) / "Kyouka-Asset-Explorer-Beta"
            fake_repo_root.mkdir()
            env_without_override = {
                key: value
                for key, value in os.environ.items()
                if key != "KYOUKA_STORY_SAMPLE_DIR"
            }
            with patch.dict(os.environ, env_without_override, clear=True):
                self.assertIsNone(
                    _resolve_story_sample_path(
                        "1001012.unity3d",
                        repository_root=fake_repo_root,
                    )
                )

    def test_three_manifest_pinned_story_samples_parse_and_index_without_modification(self) -> None:
        repository_root = Path(__file__).resolve().parents[1]
        for sample in STORY_SAMPLES:
            local_name = sample["local_name"]
            with self.subTest(sample=local_name):
                sample_path = _resolve_story_sample_path(local_name)
                if sample_path is None:
                    self.skipTest(
                        f"External Story sample not present locally: {local_name}. "
                        "Set KYOUKA_STORY_SAMPLE_DIR or place sibling Kyouka-Reference/sample."
                    )
                self.assertTrue(sample_path.is_file(), f"Missing Story sample: {sample_path}")
                before_sha256 = _sha256_file(sample_path)

                report = run_parser_lab(
                    sample_path,
                    expected_size=sample["size"],
                    expected_md5=sample["md5"],
                    max_objects=100_000,
                    max_text_samples=5,
                )

                self.assertEqual(report.byte_size, sample["size"])
                self.assertEqual(report.actual_md5, sample["md5"])
                self.assertEqual(report.sha256, before_sha256)
                self.assertTrue(report.unitypy_version)
                self.assertGreater(report.serialized_file_count or 0, 0)
                self.assertGreater(report.object_count, 0)
                self.assertGreater(report.object_type_counts.get("TextAsset", 0), 0)
                for stage_name in (
                    "input_read",
                    "manifest_integrity",
                    "format_dispatch",
                    "unitypy_load",
                    "serialized_file_open",
                    "object_enumeration",
                    "story_command_decode",
                ):
                    stage = next(item for item in report.stages if item.name == stage_name)
                    self.assertEqual(
                        stage.status,
                        "passed",
                        f"{sample['local_name']} stage {stage_name}: {stage.message} {stage.errors}",
                    )

                story_records = [
                    item for item in report.story_text_assets
                    if item["object_name"] == sample["object_name"]
                ]
                self.assertTrue(
                    story_records,
                    f"{sample['local_name']} did not expose {sample['object_name']}",
                )
                story_record = story_records[0]
                self.assertNotEqual(int(story_record["path_id"]), 0)
                self.assertGreater(int(story_record["payload_bytes"]), 0)
                self.assertGreater(int(story_record["command_count"]), 0)
                self.assertGreater(int(story_record["japanese_command_count"]), 0)
                self.assertEqual(story_record["parser_status"], "parsed")

                bundle = AssetBundle(
                    sample["raw_path"],
                    sample["pool_token"],
                    sample["size"],
                    base_dir=repository_root,
                    local_path=sample_path,
                    manifest_name="storydata2_assetmanifest",
                    truth_version=None,
                    content_md5=sample["md5"],
                )
                preview_summary, preview_records = bundle.inspect_bundle_details()
                self.assertEqual(preview_summary.scan_status, "partial")
                preview_story_records = [
                    record
                    for record in preview_records
                    if record.object_type == "TextAsset"
                    and record.object_name == sample["object_name"]
                ]
                self.assertTrue(preview_story_records)
                preview_story = preview_story_records[0]
                self.assertEqual(preview_story.content_parser, "story_deserializer_raw_v1")
                self.assertEqual(preview_story.content_parse_status, "partial")
                self.assertTrue(preview_story.text_truncated)
                self.assertEqual(preview_story.text_truncation_reason, "max_fields")
                self.assertEqual(len(preview_story.japanese_texts), 200)

                summary, object_records = bundle.inspect_bundle_details(
                    extraction_bounds=CORPUS_EXTRACTION_BOUNDS,
                )
                self.assertGreater(summary.story_assets, 0)
                self.assertEqual(summary.scan_status, "complete")
                inventory_story_records = [
                    record
                    for record in object_records
                    if record.object_type == "TextAsset"
                    and record.object_name == sample["object_name"]
                ]
                self.assertTrue(inventory_story_records)
                inventory_story = inventory_story_records[0]
                self.assertEqual(inventory_story.content_parser, "story_deserializer_raw_v1")
                self.assertEqual(inventory_story.content_parse_status, "parsed")
                self.assertFalse(inventory_story.text_truncated)
                self.assertEqual(inventory_story.text_truncation_reason, "")
                self.assertGreater(len(inventory_story.japanese_texts), 200)

                with tempfile.TemporaryDirectory() as temp_dir:
                    inventory = AssetInventory(Path(temp_dir) / "story-inventory.sqlite3")
                    indexed_objects = inventory.index_bundle(
                        truth_version=None,
                        manifest_name="storydata2_assetmanifest",
                        raw_path=sample["raw_path"],
                        original_name=Path(sample["raw_path"]).name,
                        pool_token=sample["pool_token"],
                        manifest_content_md5=sample["md5"],
                        expected_size=sample["size"],
                        local_path=sample_path,
                        objects=object_records,
                        text_scan_status=summary.scan_status,
                        text_bounds_profile="corpus",
                    )
                    self.assertEqual(indexed_objects, len(object_records))
                    self.assertTrue(
                        inventory.contains_bundle(
                            truth_version=None,
                            manifest_name="storydata2_assetmanifest",
                            raw_path=sample["raw_path"],
                            pool_token=sample["pool_token"],
                            manifest_content_md5=sample["md5"],
                            expected_size=sample["size"],
                        )
                    )
                    self.assertTrue(
                        inventory.has_current_text_scan(
                            truth_version=None,
                            manifest_name="storydata2_assetmanifest",
                            raw_path=sample["raw_path"],
                            pool_token=sample["pool_token"],
                            manifest_content_md5=sample["md5"],
                            expected_size=sample["size"],
                        )
                    )
                    inventory_rows = inventory.search_objects(
                        sample["object_name"],
                        object_type="TextAsset",
                    )
                    exact_rows = [
                        row for row in inventory_rows
                        if row["raw_path"] == sample["raw_path"]
                        and row["object_name"] == sample["object_name"]
                        and row["manifest_content_md5"] == sample["md5"]
                    ]
                    self.assertEqual(len(exact_rows), 1)
                    self.assertEqual(exact_rows[0]["path_id"], inventory_story.path_id)
                    self.assertEqual(exact_rows[0]["content_parse_status"], "parsed")
                    self.assertGreater(exact_rows[0]["japanese_text_count"], 0)
                    self.assertEqual(exact_rows[0]["local_sha256"], before_sha256)

                after_sha256 = _sha256_file(sample_path)
                self.assertEqual(after_sha256, before_sha256, "Raw Story sample was modified.")

                print(
                    "[REAL_STORY_SAMPLE_ACCEPTANCE] "
                    + json.dumps(
                        {
                            "file": sample["local_name"],
                            "cdn_raw_path": sample["raw_path"],
                            "pool_token": sample["pool_token"],
                            "manifest_md5": report.actual_md5,
                            "local_sha256": report.sha256,
                            "byte_size": report.byte_size,
                            "unitypy_version": report.unitypy_version,
                            "serialized_file_count": report.serialized_file_count,
                            "object_count": report.object_count,
                            "text_asset_count": report.object_type_counts.get("TextAsset", 0),
                            "story_text_asset": story_record,
                            "story_command_count": report.story_command_count,
                            "story_japanese_command_count": report.story_japanese_command_count,
                            "inventory_object_count": len(object_records),
                            "indexed_path_id": inventory_story.path_id,
                            "inventory_parse_status": inventory_story.content_parse_status,
                            "raw_preserved": before_sha256 == after_sha256,
                        },
                        ensure_ascii=False,
                        sort_keys=True,
                    )
                )



    def test_story_1236001_payload_matches_pinned_master_db_row_values(self) -> None:
        """Compare decoded text to a row-value oracle sourced from a hashed DB copy.

        The database itself is not checked into the repository or queried by CI.
        Its source identity and read-only query result are frozen above; this test
        validates the exact committed Story payload against those pinned values.
        """
        import UnityPy

        sample = next(item for item in STORY_SAMPLES if item["local_name"] == "1236001.unity3d")
        local_name = sample["local_name"]
        sample_path = _resolve_story_sample_path(local_name)
        if sample_path is None:
            self.skipTest(
                f"External Story sample not present locally: {local_name}. "
                "Set KYOUKA_STORY_SAMPLE_DIR or place sibling Kyouka-Reference/sample."
            )
        self.assertEqual(sample_path.stat().st_size, sample["size"])
        self.assertEqual(
            hashlib.md5(sample_path.read_bytes(), usedforsecurity=False).hexdigest(),
            sample["md5"],
        )
        before_sha256 = _sha256_file(sample_path)
        self.assertEqual(before_sha256, sample["sha256"])

        db_row = STORY_1236001_DB_ROW_REFERENCE
        self.assertEqual(db_row["table"], "story_detail")
        self.assertEqual(db_row["key"], "story_id")
        self.assertEqual(db_row["story_id"], 1236001)
        self.assertEqual(
            db_row["database_sha256"],
            "63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e",
        )

        environment = UnityPy.load(str(sample_path))
        story_objects = [
            obj for obj in environment.objects
            if obj.type.name == "TextAsset"
            and str(obj.peek_name() or "") == sample["object_name"]
        ]
        self.assertEqual(len(story_objects), 1)
        raw_payload = story_objects[0].read().m_Script
        if isinstance(raw_payload, str):
            story_bytes = raw_payload.encode("utf-8", errors="surrogateescape")
        else:
            story_bytes = bytes(raw_payload)

        commands = deserialize_story_raw(story_bytes)
        title = next(
            args[0] for command_id, args in commands
            if command_id is CommandId.TITLE and args
        )
        situation = next(
            args[0] for command_id, args in commands
            if command_id is CommandId.SITUATION and args
        )
        self.assertEqual(title, db_row["title"])
        self.assertEqual(situation, db_row["sub_title"])
        self.assertEqual(_sha256_file(sample_path), before_sha256, "Raw Story sample was modified.")

    def test_budget_uses_real_unitypy_peek_name_without_reading_story_payload(self) -> None:
        """Exercise UnityPy's real name-only path, not only the synthetic object double."""
        from UnityPy.files.ObjectReader import ObjectReader

        if not callable(getattr(ObjectReader, "peek_name", None)):
            self.skipTest("This UnityPy version has no ObjectReader.peek_name(); conservative fallback is covered by synthetic tests.")

        sample = STORY_SAMPLES[0]
        local_name = sample["local_name"]
        sample_path = _resolve_story_sample_path(local_name)
        if sample_path is None:
            self.skipTest(
                f"External Story sample not present locally: {local_name}. "
                "Set KYOUKA_STORY_SAMPLE_DIR or place sibling Kyouka-Reference/sample."
            )
        before_sha256 = _sha256_file(sample_path)
        original_peek_name = ObjectReader.peek_name
        original_read = ObjectReader.read
        peeked_story_names: list[str] = []

        def tracked_peek_name(obj):
            name = original_peek_name(obj)
            if obj.type.name == "TextAsset" and str(name or "").casefold().startswith("storydata_"):
                peeked_story_names.append(str(name))
            return name

        def reject_story_full_read(obj, *args, **kwargs):
            if obj.type.name == "TextAsset":
                name = original_peek_name(obj)
                if str(name or "").casefold().startswith("storydata_"):
                    raise AssertionError(
                        "Parser Lab must not call ObjectReader.read() for a Story TextAsset after its budget is exhausted."
                    )
            return original_read(obj, *args, **kwargs)

        with (
            patch.object(ObjectReader, "peek_name", tracked_peek_name),
            patch.object(ObjectReader, "read", reject_story_full_read),
            patch("src.parser_lab.MAX_PARSER_LAB_STORY_PAYLOAD_BYTES", 1),
        ):
            report = run_parser_lab(
                sample_path,
                expected_size=sample["size"],
                expected_md5=sample["md5"],
                max_objects=100_000,
                max_text_samples=1,
            )

        self.assertTrue(peeked_story_names, "The real UnityPy TextAsset name-only path was not exercised.")
        self.assertTrue(report.story_payload_limit_exceeded)
        self.assertGreater(report.story_text_asset_count, 0)
        self.assertTrue(
            all(item["parser_status"] == "skipped_limit" for item in report.story_text_assets)
        )
        self.assertEqual(report.story_command_count, 0)
        payload_stage = next(item for item in report.stages if item.name == "object_payload_read")
        story_stage = next(item for item in report.stages if item.name == "story_command_decode")
        self.assertEqual(payload_stage.status, "partial")
        self.assertEqual(story_stage.status, "partial")
        self.assertEqual(_sha256_file(sample_path), before_sha256, "Raw Story sample was modified.")

    def test_movie_subtitle_sample_parses_and_indexes_without_modification(self) -> None:
        sample = MOVIE_SUBTITLE_SAMPLE
        local_name = sample["local_name"]
        sample_path = _resolve_story_sample_path(local_name)
        if sample_path is None:
            self.skipTest(
                f"External movie subtitle sample not present locally: {local_name}. "
                "Set KYOUKA_STORY_SAMPLE_DIR or place sibling Kyouka-Reference/sample."
            )
        before_sha256 = _sha256_file(sample_path)
        self.assertEqual(before_sha256, sample["sha256"])

        report = run_parser_lab(
            sample_path,
            expected_size=sample["size"],
            expected_md5=sample["md5"],
            max_objects=100_000,
            max_text_samples=30,
        )
        self.assertEqual(report.byte_size, sample["size"])
        self.assertEqual(report.actual_md5, sample["md5"])
        self.assertEqual(report.sha256, sample["sha256"])
        self.assertEqual(report.japanese_text_field_count, sample["japanese_text_field_count"])
        self.assertEqual(report.story_text_asset_count, 0)
        text_stage = next(item for item in report.stages if item.name == "text_decode_extraction")
        self.assertEqual(text_stage.status, "passed")

        repository_root = Path(__file__).resolve().parents[1]
        bundle = AssetBundle(
            sample["raw_path"],
            "movie-subtitle-pool",
            sample["size"],
            base_dir=repository_root,
            local_path=sample_path,
            manifest_name="storydata2_assetmanifest",
            truth_version=None,
            content_md5=sample["md5"],
        )
        summary, object_records = bundle.inspect_bundle_details()
        self.assertEqual(summary.story_assets, 0)
        self.assertEqual(summary.parsed_script_objects, 1)
        self.assertEqual(summary.text_assets, 1)

        subtitle_records = [
            record
            for record in object_records
            if record.object_type == "MonoBehaviour"
            and record.script_namespace == "Elements"
            and record.script_name == "SubtitleData"
        ]
        self.assertEqual(len(subtitle_records), 1)
        subtitle_record = subtitle_records[0]
        self.assertEqual(subtitle_record.object_name, sample["object_name"])
        self.assertEqual(len(subtitle_record.japanese_texts), sample["japanese_text_field_count"])

        with tempfile.TemporaryDirectory() as temp_dir:
            inventory = AssetInventory(Path(temp_dir) / "movie-subtitle-inventory.sqlite3")
            indexed_objects = inventory.index_bundle(
                truth_version=None,
                manifest_name="storydata2_assetmanifest",
                raw_path=sample["raw_path"],
                original_name=Path(sample["raw_path"]).name,
                pool_token="movie-subtitle-pool",
                manifest_content_md5=sample["md5"],
                expected_size=sample["size"],
                local_path=sample_path,
                objects=object_records,
            )
            self.assertEqual(indexed_objects, len(object_records))
            rows = inventory.search_objects(
                sample["object_name"],
                object_type="MonoBehaviour",
            )
            exact_rows = [
                row
                for row in rows
                if row["raw_path"] == sample["raw_path"]
                and row["script_namespace"] == "Elements"
                and row["script_name"] == "SubtitleData"
            ]
            self.assertEqual(len(exact_rows), 1)
            self.assertEqual(exact_rows[0]["path_id"], subtitle_record.path_id)
            self.assertEqual(
                exact_rows[0]["japanese_text_count"],
                sample["japanese_text_field_count"],
            )
            self.assertEqual(exact_rows[0]["local_sha256"], before_sha256)

        self.assertEqual(
            _sha256_file(sample_path),
            before_sha256,
            "Raw movie subtitle sample was modified.",
        )

    def test_nine_additional_story_prefix_samples_parse_without_modification(self) -> None:
        for sample in ADDITIONAL_STORY_SAMPLES:
            local_name = sample["local_name"]
            with self.subTest(sample=local_name):
                sample_path = _resolve_story_sample_path(local_name)
                if sample_path is None:
                    self.skipTest(
                        f"External Story sample not present locally: {local_name}. "
                        "Set KYOUKA_STORY_SAMPLE_DIR or place sibling Kyouka-Reference/sample."
                    )
                before_sha256 = _sha256_file(sample_path)
                self.assertEqual(before_sha256, sample["sha256"])

                report = run_parser_lab(
                    sample_path,
                    expected_size=sample["size"],
                    expected_md5=sample["md5"],
                    max_objects=100_000,
                    max_text_samples=5,
                )

                self.assertEqual(report.byte_size, sample["size"])
                self.assertEqual(report.actual_md5, sample["md5"])
                self.assertEqual(report.sha256, sample["sha256"])
                self.assertEqual(report.story_parse_failures, 0)
                self.assertGreater(report.story_command_count, 0)
                self.assertGreater(report.story_japanese_command_count, 0)

                story_stage = next(
                    item for item in report.stages if item.name == "story_command_decode"
                )
                self.assertEqual(story_stage.status, "passed")
                story_records = [
                    item
                    for item in report.story_text_assets
                    if item["object_name"] == sample["object_name"]
                ]
                self.assertEqual(len(story_records), 1)
                self.assertEqual(story_records[0]["parser_status"], "parsed")

                expected_unknowns = sample.get("expected_unknowns", {})
                for key, expected_count in expected_unknowns.items():
                    self.assertEqual(report.story_command_id_counts.get(key), expected_count)

                self.assertEqual(
                    _sha256_file(sample_path),
                    before_sha256,
                    f"Raw Story sample {local_name} was modified.",
                )

if __name__ == "__main__":
    unittest.main()
