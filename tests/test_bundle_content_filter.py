from __future__ import annotations

import base64
import json
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.asset_bundle import AssetBundle, BundleInspectionLimitError
from src.asset_inventory import UnityTextField
from src.bundle_content_index import (
    BundleContentIndex,
    BundleContentProfile,
    BundleContentSummary,
)
from src.config import RuntimeSettings
from src.files.bundle_file import BundleFile
from src.story_deserializer import CommandId, deserialize_story, deserialize_story_raw


class FakeUnityObject:
    def __init__(
        self,
        type_name: str,
        name: str,
        *,
        script: bytes | str = b"",
        path_id: int = 1,
    ) -> None:
        self.type = SimpleNamespace(name=type_name)
        self.path_id = path_id
        self.container = None
        self.read_calls = 0
        self.peek_name_calls = 0
        raw_script = (
            script
            if isinstance(script, bytes)
            else script.encode("utf-8", errors="surrogateescape")
        )
        self._data = SimpleNamespace(
            m_Name=name,
            m_Script=raw_script,
            image=SimpleNamespace(save=lambda *_args, **_kwargs: None),
        )

    def peek_name(self):
        self.peek_name_calls += 1
        return self._data.m_Name

    def read(self, check_read=True):
        self.read_calls += 1
        return self._data


class FakeUnityEnvironment:
    def __init__(self, objects):
        self.objects = objects


class FakeParentBundle:
    def __init__(self, path: Path, name: str = "test_bundle.unity3d") -> None:
        self.path = path
        self.name = name
        self.base_dir = path.parent.parent


class BundleFileLazyReadTests(unittest.TestCase):
    def test_name_and_container_path_use_peek_without_reading_full_object(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bundle_path = root / "a" / "assetbundle" / "mixed.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"bundle")
            parent = FakeParentBundle(bundle_path)
            obj = FakeUnityObject(
                "TextAsset",
                "storydata_1001001",
                script=b"story bytes",
                path_id=101,
            )
            obj.container = "assets/_elementsresources/resources/a/story/storydata_1001001"

            file = BundleFile(parent, obj)

            self.assertEqual(obj.read_calls, 0)
            self.assertEqual(file.name, "storydata_1001001.json")
            self.assertEqual(file.path.name, "storydata_1001001.json")
            self.assertGreater(obj.peek_name_calls, 0)
            self.assertEqual(obj.read_calls, 0)

            file.process_data()

            self.assertEqual(obj.read_calls, 1)
            self.assertEqual(file.script, b"story bytes")

    def test_peek_name_failure_uses_lazy_read_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bundle_path = root / "a" / "assetbundle" / "mixed.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"bundle")
            obj = FakeUnityObject(
                "TextAsset",
                "fallback_labels",
                script=b"labels",
                path_id=203,
            )

            def broken_peek_name():
                obj.peek_name_calls += 1
                raise ValueError("peek node unavailable")

            obj.peek_name = broken_peek_name
            file = BundleFile(FakeParentBundle(bundle_path), obj)

            self.assertEqual(file.name, "fallback_labels.txt")
            self.assertEqual(obj.peek_name_calls, 1)
            self.assertEqual(obj.read_calls, 1)

    def test_assetbundle_wrapper_creation_does_not_parse_every_object(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bundle_path = root / "a" / "assetbundle" / "mixed.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake Unity bundle")
            obj = FakeUnityObject(
                "Texture2D",
                "large_background",
                path_id=304,
            )
            env = FakeUnityEnvironment([obj])
            bundle = AssetBundle.from_local(bundle_path)

            with patch(
                "src.asset_bundle.UnityPy",
                SimpleNamespace(load=lambda _path: env),
            ):
                files = bundle.files

            self.assertEqual(len(files), 1)
            self.assertEqual(obj.read_calls, 0)
            self.assertEqual(files[0].name, "large_background.png")
            self.assertEqual(obj.read_calls, 0)

            files[0].process_data()

            self.assertEqual(obj.read_calls, 1)
            self.assertIsNotNone(files[0].image)

    def test_legacy_object_without_peek_name_uses_lazy_read_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bundle_path = root / "a" / "assetbundle" / "mixed.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"bundle")
            obj = FakeUnityObject(
                "TextAsset",
                "labels_ui",
                script=b"labels",
                path_id=202,
            )
            obj.peek_name = None

            file = BundleFile(FakeParentBundle(bundle_path), obj)

            self.assertEqual(obj.read_calls, 0)
            self.assertEqual(file.name, "labels_ui.txt")
            self.assertEqual(obj.read_calls, 1)

    def test_existing_output_is_skipped_without_reading_full_image_payload(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bundle_path = root / "a" / "assetbundle" / "mixed.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"bundle")
            parent = FakeParentBundle(bundle_path)
            obj = FakeUnityObject(
                "Texture2D",
                "existing_background",
                path_id=303,
            )
            obj.container = "assets/_elementsresources/resources/a/images/existing_background"
            file = BundleFile(parent, obj)
            target_path = file.path
            target_path.parent.mkdir(parents=True)
            target_path.write_bytes(b"already extracted")

            self.assertEqual(file.extract(), "skipped")
            self.assertEqual(obj.read_calls, 0)

    def test_unreadable_selected_object_is_warned_and_skipped_without_output_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bundle_path = root / "a" / "assetbundle" / "broken.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"bundle")

            class BrokenObject(FakeUnityObject):
                def read(self, check_read=True):
                    self.read_calls += 1
                    raise ValueError("broken serialized payload")

            obj = BrokenObject("Texture2D", "broken_texture", path_id=404)
            obj.container = "assets/_elementsresources/resources/a/invalid_container/broken"
            messages: list[tuple[str, str]] = []
            file = BundleFile(FakeParentBundle(bundle_path), obj)

            result = file.extract(on_log=lambda level, message: messages.append((level, message)))

            self.assertEqual(result, "skipped")
            self.assertEqual(obj.read_calls, 1)
            self.assertEqual(len(messages), 1)
            self.assertEqual(messages[0][0], "warn")
            self.assertIn("broken serialized payload", messages[0][1])
            self.assertFalse((root / "a" / "invalid_container" / "broken_texture.png").exists())


    def test_mixed_bundle_only_vetoes_cleanup_for_selected_corruption(self):
        from src.dataminer import _convert_target_worker
        from src.raw_cleanup import RawCleanup, RunCancellation

        class BrokenObject(FakeUnityObject):
            def read(self, check_read=True):
                raise ValueError("bad payload")

        for pattern in ("", "good"):
            with self.subTest(pattern=pattern), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                bundle = AssetBundle("a/mixed.unity3d", "token", 3, base_dir=root)
                bundle.path.parent.mkdir(parents=True)
                bundle.path.write_bytes(b"raw")
                cleanup = RawCleanup(root, [("asset_bundle", bundle)])
                cleanup.downloaded(bundle)
                env = FakeUnityEnvironment([
                    FakeUnityObject("TextAsset", "good", script=b"data"),
                    BrokenObject("TextAsset", "broken", path_id=2),
                ])
                settings = RuntimeSettings(output_dir=td, enable_convert=True, convert_text=True)
                payload = ("asset_bundle", str(bundle.path), td, settings, pattern,
                           False, BundleContentProfile.ALL.value, True)
                with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda p: env)):
                    result = _convert_target_worker(payload)
                self.assertEqual(result["errors"], [])
                self.assertEqual((result["converted"], result["skipped"]), (1, int(not pattern)))
                self.assertEqual(bool(result["written_outputs"]), bool(pattern))
                cleanup.converted(bundle, result)
                cleanup.remove_verified([], self.fail, RunCancellation())
                self.assertEqual(bundle.path.exists(), not pattern)

    def test_image_format_is_allowlisted_before_bundle_output_path_creation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bundle_path = root / "a" / "assetbundle" / "image_bundle.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"bundle")
            obj = FakeUnityObject("Texture2D", "background", path_id=505)
            obj.container = (
                "assets/_elementsresources/resources/a/images/background"
            )
            file = BundleFile(FakeParentBundle(bundle_path), obj)

            for value, expected in (("WEBP", "background.webp"), (".jpg", "background.jpg")):
                file._image_format = value
                with self.subTest(format=value):
                    self.assertEqual(file.name, expected)

            file._image_format = ".png/../../../outside"
            with self.assertRaisesRegex(ValueError, "Image format must be one of"):
                _ = file.path
            self.assertFalse((root / "outside.png").exists())


    def test_normal_extraction_rejects_bundle_above_object_budget_before_wrapping(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_path = Path(temp_dir) / "a" / "assetbundle" / "too_many_objects.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake Unity bundle")
            objects = [
                FakeUnityObject("TextAsset", "label_one", path_id=1),
                FakeUnityObject("Texture2D", "image_two", path_id=2),
            ]
            bundle = AssetBundle.from_local(bundle_path)

            with (
                patch(
                    "src.asset_bundle.UnityPy",
                    SimpleNamespace(load=lambda _path: FakeUnityEnvironment(objects)),
                ),
                patch("src.asset_bundle.BundleFile") as bundle_file,
            ):
                with self.assertRaisesRegex(
                    BundleInspectionLimitError,
                    r"contains 2 Unity object.*extraction limit is 1.*before creating BundleFile wrappers",
                ):
                    bundle._read(auto_download=False, max_objects=1)
            bundle_file.assert_not_called()

class BundleContentIndexTests(unittest.TestCase):
    def test_content_profiles_match_only_the_requested_object_families(self) -> None:
        summary = BundleContentSummary(
            story_assets=2,
            text_assets=3,
            spine_assets=4,
            image_assets=5,
            unparsed_script_objects=2,
        )

        self.assertTrue(summary.matches(BundleContentProfile.ALL))
        self.assertTrue(summary.matches(BundleContentProfile.TEXT_AND_STORY))
        self.assertTrue(summary.matches(BundleContentProfile.STORY_ONLY))
        self.assertTrue(summary.matches(BundleContentProfile.TEXT_ONLY))
        self.assertTrue(summary.matches(BundleContentProfile.IMAGES_ONLY))
        self.assertTrue(summary.matches(BundleContentProfile.SPINE_ONLY))
        self.assertTrue(summary.matches(BundleContentProfile.TEXT_AND_STORY))
        self.assertTrue(summary.matches(BundleContentProfile.STORY_ONLY))
        self.assertTrue(summary.matches(BundleContentProfile.TEXT_ONLY))
        self.assertFalse(
            BundleContentSummary(image_assets=2).matches(
                BundleContentProfile.TEXT_AND_STORY
            )
        )
        self.assertFalse(
            BundleContentSummary(spine_assets=2).matches(
                BundleContentProfile.TEXT_AND_STORY
            )
        )

    def test_index_round_trips_by_hash_and_checks_manifest_size(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / ".kyouka_bundle_index.json"
            summary = BundleContentSummary(
                story_assets=1, text_assets=2, image_assets=3
            )
            index = BundleContentIndex(path)
            index.store(
                "ABCDEF",
                1234,
                "a/sample_bundle.unity3d",
                "sample_bundle.unity3d",
                summary,
                manifest_content_md5="a" * 32,
            )

            reloaded = BundleContentIndex(path)
            self.assertEqual(reloaded.indexed_bundles, 1)
            self.assertEqual(
                reloaded.lookup(
                    "abcdef",
                    1234,
                    "a/sample_bundle.unity3d",
                    manifest_content_md5="a" * 32,
                ),
                summary,
            )
            self.assertIsNone(
                reloaded.lookup(
                    "abcdef",
                    1235,
                    "a/sample_bundle.unity3d",
                    manifest_content_md5="a" * 32,
                )
            )

    def test_same_hash_on_different_bundle_paths_has_separate_classification(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / ".kyouka_bundle_index.json"
            index = BundleContentIndex(path)
            story = BundleContentSummary(story_assets=1)
            plain_text = BundleContentSummary(text_assets=1)

            index.store(
                "same-hash",
                100,
                "a/storydata_5001001.unity3d",
                "storydata_5001001.unity3d",
                story,
                manifest_content_md5="b" * 32,
            )
            index.store(
                "same-hash",
                100,
                "a/other_assets.unity3d",
                "other_assets.unity3d",
                plain_text,
                manifest_content_md5="c" * 32,
            )

            self.assertEqual(
                index.lookup(
                    "same-hash",
                    100,
                    "a/storydata_5001001.unity3d",
                    manifest_content_md5="b" * 32,
                ),
                story,
            )
            self.assertEqual(
                index.lookup(
                    "same-hash",
                    100,
                    "a/other_assets.unity3d",
                    manifest_content_md5="c" * 32,
                ),
                plain_text,
            )

    def test_corrupt_index_falls_back_to_unknown_without_crashing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / ".kyouka_bundle_index.json"
            path.write_text("{not valid json", encoding="utf-8")

            index = BundleContentIndex(path)

            self.assertEqual(index.indexed_bundles, 0)
            self.assertIsNone(index.lookup("hash", 100, "a/bundle.unity3d"))


class AssetBundleInspectionTests(unittest.TestCase):
    def test_inspection_rejects_oversized_raw_textasset_payload_before_json_parse(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_path = Path(temp_dir) / "a" / "assetbundle" / "large_text_asset.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake Unity bundle")
            obj = FakeUnityObject(
                "TextAsset",
                "large_labels",
                script='{"labels": "' + ("日本語" * 20) + '"}',
                path_id=40,
            )
            bundle = AssetBundle.from_local(bundle_path)

            with patch(
                "src.asset_bundle.UnityPy",
                SimpleNamespace(load=lambda _path: FakeUnityEnvironment([obj])),
            ):
                with self.assertRaisesRegex(
                    BundleInspectionLimitError,
                    r"raw TextAsset payload budget",
                ):
                    bundle.inspect_bundle_details(max_japanese_text_bytes=24)

    def test_manifest_bundle_preserves_original_cdn_filename_in_storage_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bundle = AssetBundle(
                "a/storydata_0000011.unity3d",
                "story-bundle-hash",
                1234,
                base_dir=root,
            )

            self.assertEqual(bundle.original_name, "storydata_0000011.unity3d")
            self.assertEqual(bundle.name, "storydata_0000011.unity3d")
            self.assertEqual(
                bundle.path,
                root / "a" / "storydata" / "assetbundle" / "storydata_0000011.unity3d",
            )
            self.assertEqual(bundle.raw_path, "a/storydata_0000011.unity3d")

    def test_local_bundle_keeps_its_existing_filename_and_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            local_path = (
                Path(temp_dir)
                / "a"
                / "storydata"
                / "assetbundle"
                / "storydata_0000011.unity3d"
            )
            local_path.parent.mkdir(parents=True)
            local_path.write_bytes(b"local bundle")

            bundle = AssetBundle.from_local(local_path)

            self.assertEqual(bundle.original_name, "storydata_0000011.unity3d")
            self.assertEqual(bundle.name, "storydata_0000011.unity3d")
            self.assertEqual(bundle.path, local_path)

    def test_inspection_returns_searchable_metadata_for_unity_objects(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_path = Path(temp_dir) / "a" / "assetbundle" / "mixed.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake Unity bundle")
            text_asset = FakeUnityObject(
                "TextAsset", "storydata_1001001", script=b"story", path_id=101
            )
            text_asset.container = "assets/_elementsresources/resources/a/story/storydata_1001001"
            image = FakeUnityObject("Texture2D", "bg_adv_001", path_id=202)
            script_object = FakeUnityObject(
                "MonoBehaviour", "label_component", path_id=303
            )
            env = FakeUnityEnvironment([text_asset, image, script_object])
            bundle = AssetBundle.from_local(bundle_path)

            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _path: env)):
                summary, records = bundle.inspect_bundle_details()

            self.assertEqual(summary.story_assets, 1)
            self.assertEqual(summary.image_assets, 1)
            self.assertEqual(summary.unparsed_script_objects, 1)
            self.assertEqual(
                [(row.path_id, row.object_type, row.object_name) for row in records],
                [
                    (101, "TextAsset", "storydata_1001001"),
                    (202, "Texture2D", "bg_adv_001"),
                    (303, "MonoBehaviour", "label_component"),
                ],
            )
            self.assertEqual(
                records[0].container,
                "assets/_elementsresources/resources/a/story/storydata_1001001",
            )

    def test_inspection_extracts_japanese_textasset_and_monobehaviour_typetree(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_path = Path(temp_dir) / "a" / "assetbundle" / "localized.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake Unity bundle")

            text_asset = FakeUnityObject(
                "TextAsset",
                "labels_ui",
                script="ボタンを押してください",
                path_id=100,
            )

            class FakeMonoScript:
                m_ClassName = "UnitSkillLabel"
                m_Namespace = "Game.Localization"
                m_AssemblyName = "Assembly-CSharp"

            class FakeScriptPointer:
                def read(self):
                    return FakeMonoScript()

            mono = FakeUnityObject("MonoBehaviour", "skill_label", path_id=200)
            mono._data.m_Script = FakeScriptPointer()
            mono.serialized_type = SimpleNamespace(
                node=[{"type": "UnitSkillLabel"}]
            )
            mono.container = "assets/resources/skill/skill_label"
            mono.read_typetree = lambda: {
                "m_Name": "skill_label",
                "m_Data": {
                    "labels": [
                        {"text": "ヒヨリのスキル", "english": "Hiyori Skill"},
                        {"text": "物理ダメージ"},
                    ]
                },
            }

            env = FakeUnityEnvironment([text_asset, mono])
            bundle = AssetBundle.from_local(bundle_path)
            with patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _path: env)):
                summary, records = bundle.inspect_bundle_details()

            self.assertEqual(summary.unparsed_script_objects, 0)
            self.assertEqual(summary.parsed_script_objects, 1)
            self.assertEqual(summary.text_assets, 2)
            self.assertEqual(
                [(item.field_path, item.source_text) for item in records[0].japanese_texts],
                [("m_Script", "ボタンを押してください")],
            )
            self.assertEqual(records[1].script_name, "UnitSkillLabel")
            self.assertEqual(records[1].script_namespace, "Game.Localization")
            self.assertEqual(records[1].script_assembly, "Assembly-CSharp")
            self.assertEqual(
                {item.source_text for item in records[1].japanese_texts},
                {"ヒヨリのスキル", "物理ダメージ"},
            )

    def test_inspection_parses_story_payload_into_raw_japanese_source_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_path = (
                Path(temp_dir)
                / "a"
                / "storydata"
                / "assetbundle"
                / "storydata_5001001.unity3d"
            )
            bundle_path.parent.mkdir(parents=True)
            original_bundle_bytes = b"original raw bundle bytes"
            bundle_path.write_bytes(original_bundle_bytes)

            def encode_argument(value: str) -> bytes:
                encoded = base64.b64encode(value.encode("utf-8"))
                return struct.pack(">l", len(encoded)) + encoded

            story_payload = b"".join(
                (
                    struct.pack(">H", CommandId.PRINT.value),
                    encode_argument("Narrator"),
                    encode_argument("これは{0}の物語です。"),
                    struct.pack(">l", 0),
                )
            )
            story_asset = FakeUnityObject(
                "TextAsset",
                "script_5001001",
                script=story_payload,
                path_id=501,
            )
            story_asset.container = "assets/resources/story/script_5001001"
            bundle = AssetBundle.from_local(bundle_path)

            with patch(
                "src.asset_bundle.UnityPy",
                SimpleNamespace(load=lambda _path: FakeUnityEnvironment([story_asset])),
            ):
                summary, records = bundle.inspect_bundle_details()

            self.assertEqual(summary.story_assets, 1)
            self.assertEqual(len(records), 1)
            record = records[0]
            self.assertEqual(record.content_parser, "story_deserializer_raw_v1")
            self.assertEqual(record.content_parse_status, "parsed")
            self.assertEqual(record.content_parse_error, "")
            self.assertIn(
                "これは{0}の物語です。",
                {item.source_text for item in record.japanese_texts},
            )
            self.assertTrue(
                all(item.field_path.startswith("story") for item in record.japanese_texts)
            )
            self.assertEqual(bundle_path.read_bytes(), original_bundle_bytes)

    def test_inspection_restores_unitypy_surrogateescaped_story_textasset_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_path = (
                Path(temp_dir)
                / "a"
                / "storydata"
                / "assetbundle"
                / "storydata_5001003.unity3d"
            )
            bundle_path.parent.mkdir(parents=True)
            original_bundle_bytes = b"original raw bundle bytes"
            bundle_path.write_bytes(original_bundle_bytes)

            def encode_argument(value: str) -> bytes:
                encoded = base64.b64encode(value.encode("utf-8"))
                # This is the same high-byte complement used by the real Story
                # command payloads before deserialize_command() restores Base64.
                encoded = bytes(255 - byte for byte in encoded)
                return struct.pack(">l", len(encoded)) + encoded

            story_payload = b"".join(
                (
                    struct.pack(">H", CommandId.TITLE.value),
                    encode_argument("サロゲートエスケープ検証"),
                    struct.pack(">l", 0),
                    struct.pack(">H", CommandId.PRINT.value),
                    encode_argument("Narrator"),
                    encode_argument("元のバイト列を{0}のまま復元します。"),
                    struct.pack(">l", 0),
                )
            )
            unitypy_string = story_payload.decode("utf-8", errors="surrogateescape")
            self.assertEqual(
                unitypy_string.encode("utf-8", errors="surrogateescape"),
                story_payload,
            )

            story_asset = FakeUnityObject(
                "TextAsset",
                "storydata_5001003",
                script=story_payload,
                path_id=503,
            )
            # UnityPy's EndianBinaryReader.read_aligned_string() returns str
            # decoded with UTF-8/surrogateescape for TextAsset.m_Script.
            story_asset._data.m_Script = unitypy_string
            bundle = AssetBundle.from_local(bundle_path)

            with patch(
                "src.asset_bundle.UnityPy",
                SimpleNamespace(load=lambda _path: FakeUnityEnvironment([story_asset])),
            ):
                summary, records = bundle.inspect_bundle_details(
                    max_japanese_text_bytes=len(story_payload)
                )

            self.assertEqual(summary.story_assets, 1)
            self.assertEqual(len(records), 1)
            record = records[0]
            self.assertEqual(record.content_parser, "story_deserializer_raw_v1")
            self.assertEqual(record.content_parse_status, "parsed")
            self.assertEqual(record.content_parse_error, "")
            source_texts = {item.source_text for item in record.japanese_texts}
            self.assertIn("サロゲートエスケープ検証", source_texts)
            self.assertIn("元のバイト列を{0}のまま復元します。", source_texts)
            self.assertEqual(bundle_path.read_bytes(), original_bundle_bytes)

    def test_story_payload_parse_failure_is_recorded_without_dropping_raw_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_path = (
                Path(temp_dir)
                / "a"
                / "storydata"
                / "assetbundle"
                / "storydata_5001002.unity3d"
            )
            bundle_path.parent.mkdir(parents=True)
            original_bundle_bytes = b"malformed story bundle bytes"
            bundle_path.write_bytes(original_bundle_bytes)
            malformed_payload = (
                struct.pack(">H", CommandId.PRINT.value)
                + struct.pack(">l", 5)
                + b"hi"
            )
            story_asset = FakeUnityObject(
                "TextAsset",
                "script_5001002",
                script=malformed_payload,
                path_id=502,
            )
            bundle = AssetBundle.from_local(bundle_path)

            with patch(
                "src.asset_bundle.UnityPy",
                SimpleNamespace(load=lambda _path: FakeUnityEnvironment([story_asset])),
            ):
                summary, records = bundle.inspect_bundle_details()

            self.assertEqual(summary.story_assets, 1)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0].content_parser, "story_deserializer_raw_v1")
            self.assertEqual(records[0].content_parse_status, "failed")
            self.assertIn("Truncated Story command", records[0].content_parse_error)
            self.assertEqual(records[0].japanese_texts, ())
            self.assertEqual(bundle_path.read_bytes(), original_bundle_bytes)

    def test_inspection_rejects_bundle_above_object_count_budget_before_reading_objects(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_path = Path(temp_dir) / "a" / "assetbundle" / "oversized.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake Unity bundle")
            objects = [
                FakeUnityObject("Texture2D", "image_one", path_id=1),
                FakeUnityObject("Texture2D", "image_two", path_id=2),
            ]
            bundle = AssetBundle.from_local(bundle_path)

            with patch(
                "src.asset_bundle.UnityPy",
                SimpleNamespace(load=lambda _path: FakeUnityEnvironment(objects)),
            ):
                with self.assertRaisesRegex(
                    BundleInspectionLimitError,
                    r"contains 2 Unity object.*limit is 1.*not indexed or content-classified",
                ):
                    bundle.inspect_bundle_details(max_objects=1)

            self.assertEqual([obj.read_calls for obj in objects], [0, 0])

    def test_inspection_rejects_aggregate_japanese_text_field_budget(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_path = Path(temp_dir) / "a" / "assetbundle" / "text_heavy.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake Unity bundle")
            objects = [
                FakeUnityObject("TextAsset", "labels_one", script="日本語の文字列", path_id=10),
                FakeUnityObject("TextAsset", "labels_two", script="別の日本語", path_id=20),
            ]
            bundle = AssetBundle.from_local(bundle_path)

            with patch(
                "src.asset_bundle.UnityPy",
                SimpleNamespace(load=lambda _path: FakeUnityEnvironment(objects)),
            ):
                with self.assertRaisesRegex(
                    BundleInspectionLimitError,
                    r"limit of 1 Japanese text field.*not indexed or content-classified",
                ):
                    bundle.inspect_bundle_details(max_japanese_text_fields=1)

    def test_inspection_rejects_aggregate_japanese_text_byte_budget(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_path = Path(temp_dir) / "a" / "assetbundle" / "text_bytes.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake Unity bundle")
            class FakeTypetreeObject(FakeUnityObject):
                serialized_type = SimpleNamespace(node=[object()])

                def read_typetree(self):
                    return {"m_Name": "labels_ui", "m_Text": "日本語" * 10}

            obj = FakeTypetreeObject("MonoBehaviour", "labels_ui", path_id=30)
            bundle = AssetBundle.from_local(bundle_path)

            with patch(
                "src.asset_bundle.UnityPy",
                SimpleNamespace(load=lambda _path: FakeUnityEnvironment([obj])),
            ):
                with self.assertRaisesRegex(
                    BundleInspectionLimitError,
                    r"aggregate Japanese-text budget of 0.0 MiB.*not indexed or content-classified",
                ):
                    bundle.inspect_bundle_details(max_japanese_text_bytes=1)

    def test_inspection_counts_images_text_story_and_spine_separately(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_path = Path(temp_dir) / "a" / "assetbundle" / "mixed.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake Unity bundle")

            env = FakeUnityEnvironment(
                [
                    FakeUnityObject("Texture2D", "background"),
                    FakeUnityObject("Sprite", "unit_icon"),
                    FakeUnityObject("TextAsset", "storydata_1001001", script=b"story"),
                    FakeUnityObject("TextAsset", "label_character_name", script=b"label"),
                    FakeUnityObject("TextAsset", "sdnormal_100101.cysp", script=b"spine"),
                    FakeUnityObject("MonoBehaviour", "unit_label_component"),
                    FakeUnityObject("ScriptableObject", "story_text_asset"),
                ]
            )
            fake_unitypy = SimpleNamespace(load=lambda _path: env)
            bundle = AssetBundle.from_local(bundle_path)

            with patch("src.asset_bundle.UnityPy", fake_unitypy):
                counts = bundle.inspect_content()

            self.assertEqual(counts.story_assets, 1)
            self.assertEqual(counts.text_assets, 1)
            self.assertEqual(counts.spine_assets, 1)
            self.assertEqual(counts.image_assets, 2)
            self.assertEqual(counts.unparsed_script_objects, 2)

    def test_story_bundle_name_is_used_when_textasset_name_is_ambiguous(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            parent = FakeParentBundle(
                Path(temp_dir) / "a" / "assetbundle" / "storydata_5001001.unity3d",
                "storydata_5001001.unity3d",
            )
            obj = FakeUnityObject("TextAsset", "script_5001001", script=b"story bytes")
            item = BundleFile(parent, obj)

            self.assertTrue(item.is_storydata)
            self.assertEqual(item.name, "script_5001001.json")

    def test_storydata_extracts_without_a_prior_filename_filter_read(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            parent = FakeParentBundle(
                Path(temp_dir) / "a" / "assetbundle" / "storydata_5001001.unity3d",
                "storydata_5001001.unity3d",
            )
            obj = FakeUnityObject(
                "TextAsset", "script_5001001", script=b"binary story payload"
            )
            item = BundleFile(parent, obj)
            settings = RuntimeSettings(
                enable_convert=True,
                convert_images=False,
                convert_storydata=True,
                convert_text=False,
                convert_spine=False,
            )

            with patch(
                "src.files.bundle_file.deserialize_story",
                return_value={0: {"title": "Synthetic Story"}},
            ):
                status = item.extract(settings=settings, overwrite=True)

            output = Path(temp_dir) / "a" / "script_5001001.json"
            self.assertEqual(status, "extracted")
            self.assertTrue(output.is_file())
            self.assertEqual(
                json.loads(output.read_text(encoding="utf-8"))[ "0" ]["title"],
                "Synthetic Story",
            )

    def test_storydata_truncated_positive_argument_is_preserved_as_raw(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            parent = FakeParentBundle(
                Path(temp_dir) / "a" / "assetbundle" / "storydata_5001001.unity3d",
                "storydata_5001001.unity3d",
            )
            malformed_story = (
                struct.pack(">H", CommandId.PRINT.value)
                + struct.pack(">l", 5)
                + b"hi"
            )
            item = BundleFile(
                parent,
                FakeUnityObject("TextAsset", "script_5001001", script=malformed_story),
            )
            settings = RuntimeSettings(
                enable_convert=True,
                convert_images=False,
                convert_storydata=True,
                convert_text=False,
                convert_spine=False,
            )

            with self.assertRaisesRegex(
                RuntimeError,
                r"original bytes were preserved.*Truncated Story command 6 argument",
            ):
                item.extract(settings=settings, overwrite=False)

            output_dir = Path(temp_dir) / "a"
            raw_path = output_dir / "script_5001001.raw"
            self.assertTrue(raw_path.is_file())
            self.assertEqual(raw_path.read_bytes(), malformed_story)
            self.assertFalse((output_dir / "script_5001001.json").exists())

    def test_storydata_parse_failure_preserves_raw_bytes_without_overwriting_old_backup(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            parent = FakeParentBundle(
                Path(temp_dir) / "a" / "assetbundle" / "storydata_5001001.unity3d",
                "storydata_5001001.unity3d",
            )
            obj = FakeUnityObject(
                "TextAsset", "script_5001001", script=b"new unparsed story bytes"
            )
            item = BundleFile(parent, obj)
            settings = RuntimeSettings(
                enable_convert=True,
                convert_images=False,
                convert_storydata=True,
                convert_text=False,
                convert_spine=False,
            )
            output_dir = Path(temp_dir) / "a"
            output_dir.mkdir(parents=True, exist_ok=True)
            existing_raw = output_dir / "script_5001001.raw"
            existing_raw.write_bytes(b"older recovery copy")

            with (
                patch(
                    "src.files.bundle_file.deserialize_story",
                    side_effect=ValueError("synthetic malformed story"),
                ),
                self.assertRaisesRegex(RuntimeError, "original bytes were preserved"),
            ):
                item.extract(settings=settings, overwrite=False)

            self.assertEqual(existing_raw.read_bytes(), b"older recovery copy")
            alternatives = list(output_dir.glob("script_5001001_1_*.raw"))
            self.assertEqual(len(alternatives), 1)
            self.assertEqual(
                alternatives[0].read_bytes(), b"new unparsed story bytes"
            )
            self.assertFalse((output_dir / "script_5001001.json").exists())

    def test_storydata_parse_failure_obeys_explicit_overwrite_for_raw_backup(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            parent = FakeParentBundle(
                Path(temp_dir) / "a" / "assetbundle" / "storydata_5001001.unity3d",
                "storydata_5001001.unity3d",
            )
            item = BundleFile(
                parent,
                FakeUnityObject(
                    "TextAsset", "script_5001001", script=b"replacement raw bytes"
                ),
            )
            settings = RuntimeSettings(
                enable_convert=True,
                convert_images=False,
                convert_storydata=True,
                convert_text=False,
                convert_spine=False,
            )
            output_dir = Path(temp_dir) / "a"
            output_dir.mkdir(parents=True, exist_ok=True)
            existing_raw = output_dir / "script_5001001.raw"
            existing_raw.write_bytes(b"older recovery copy")

            with (
                patch(
                    "src.files.bundle_file.deserialize_story",
                    side_effect=ValueError("synthetic malformed story"),
                ),
                self.assertRaisesRegex(RuntimeError, "original bytes were preserved"),
            ):
                item.extract(settings=settings, overwrite=True)

            self.assertEqual(existing_raw.read_bytes(), b"replacement raw bytes")

    def test_spine_cysp_requires_its_own_setting(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "a" / "assetbundle" / "spine_bundle.unity3d"
            parent = FakeParentBundle(path, "spine_bundle.unity3d")

            ordinary_text_settings = RuntimeSettings(
                enable_convert=True,
                convert_images=False,
                convert_storydata=False,
                convert_text=True,
                convert_spine=False,
            )
            not_enabled = BundleFile(
                parent,
                FakeUnityObject("TextAsset", "sdnormal_100101.cysp", script=b"cysp"),
            )
            self.assertEqual(
                not_enabled.extract(settings=ordinary_text_settings, overwrite=True),
                "skipped",
            )

            spine_settings = RuntimeSettings(
                enable_convert=True,
                convert_images=False,
                convert_storydata=False,
                convert_text=False,
                convert_spine=True,
            )
            enabled = BundleFile(
                parent,
                FakeUnityObject("TextAsset", "sdnormal_100101.cysp", script=b"cysp"),
            )
            self.assertEqual(
                enabled.extract(settings=spine_settings, overwrite=True),
                "extracted",
            )
            self.assertEqual(
                (Path(temp_dir) / "a" / "sdnormal_100101.cysp").read_bytes(),
                b"cysp",
            )

    def test_extract_matching_profile_ignores_images_and_spine(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_path = Path(temp_dir) / "a" / "assetbundle" / "mixed_bundle.unity3d"
            bundle_path.parent.mkdir(parents=True)
            bundle_path.write_bytes(b"fake Unity bundle")
            env = FakeUnityEnvironment(
                [
                    FakeUnityObject("Texture2D", "background"),
                    FakeUnityObject("TextAsset", "storydata_1001001", script=b"story"),
                    FakeUnityObject("TextAsset", "label_text", script=b"plain text"),
                    FakeUnityObject("TextAsset", "sdnormal_100101.cysp", script=b"spine"),
                ]
            )
            fake_unitypy = SimpleNamespace(load=lambda _path: env)
            bundle = AssetBundle.from_local(bundle_path)
            settings = RuntimeSettings(
                enable_convert=True,
                convert_images=True,
                convert_storydata=True,
                convert_text=True,
                convert_spine=True,
            )

            with (
                patch("src.asset_bundle.UnityPy", fake_unitypy),
                patch(
                    "src.files.bundle_file.deserialize_story",
                    return_value={0: {"title": "Synthetic Story"}},
                ),
            ):
                extracted, skipped, errors = bundle.extract_matching(
                    settings=settings,
                    content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                )

            self.assertEqual(errors, [])
            self.assertEqual(extracted, 2)
            self.assertEqual(skipped, 2)
            self.assertTrue((Path(temp_dir) / "a" / "storydata_1001001.json").is_file())
            self.assertTrue((Path(temp_dir) / "a" / "label_text.txt").is_file())
            self.assertFalse((Path(temp_dir) / "a" / "background.png").exists())
            self.assertFalse((Path(temp_dir) / "a" / "sdnormal_100101.cysp").exists())


class StoryDeserializerTests(unittest.TestCase):
    @staticmethod
    def _encode_command(command_id: CommandId, *args: str) -> bytes:
        encoded = bytearray(struct.pack(">H", command_id.value))
        for arg in args:
            payload = base64.b64encode(arg.encode("utf-8"))
            encoded.extend(struct.pack(">l", len(payload)))
            encoded.extend(payload)
        encoded.extend(struct.pack(">l", 0))
        return bytes(encoded)

    def test_deserializes_title_and_print_text_from_story_bytes(self) -> None:
        raw = b"".join(
            (
                self._encode_command(CommandId.TITLE, "Synthetic Story"),
                self._encode_command(
                    CommandId.PRINT, "Karyl", r"Hello\n{0}"
                ),
            )
        )

        story = deserialize_story(raw)

        self.assertEqual(story[0]["title"], "Synthetic Story")
        self.assertEqual(story[0]["print"]["name"], "Karyl")
        self.assertEqual(
            story[0]["print"]["text"], "Hello\n{player_name}"
        )

    def test_deserializes_game_encoded_japanese_story_text(self) -> None:
        def encode_game_argument(text: str) -> bytes:
            encoded = base64.b64encode(text.encode("utf-8"))
            return bytes(255 - byte if byte > 127 else byte for byte in encoded)

        def encode_game_command(command_id: CommandId, *args: str) -> bytes:
            payload = bytearray(struct.pack(">H", command_id.value))
            for arg in args:
                encoded = encode_game_argument(arg)
                payload.extend(struct.pack(">l", len(encoded)))
                payload.extend(encoded)
            payload.extend(struct.pack(">l", 0))
            return bytes(payload)

        raw = b"".join(
            (
                encode_game_command(CommandId.TITLE, "ヒヨリ 第12話"),
                encode_game_command(
                    CommandId.PRINT, "ヒヨリ", "こんにちは{0}！"
                ),
            )
        )

        story = deserialize_story(raw)

        self.assertEqual(story[0]["title"], "ヒヨリ 第12話")
        self.assertEqual(story[0]["print"]["name"], "ヒヨリ")
        self.assertEqual(
            story[0]["print"]["text"], "こんにちは{player_name}！"
        )

    def test_empty_story_is_accepted_but_truncated_positive_argument_is_rejected(self) -> None:
        self.assertEqual(deserialize_story_raw(b""), [])
        with self.assertRaisesRegex(
            ValueError,
            r"Truncated Story command 6 argument.*declared 255 byte\(s\), only 0 remain",
        ):
            deserialize_story_raw(b"\x00\x06\x00\x00\x00\xff")


if __name__ == "__main__":
    unittest.main()
