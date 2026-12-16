from __future__ import annotations

import base64
import csv
import json
import sqlite3
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src import cli as cli_mod
from src.asset_bundle import AssetBundle
from src.asset_inventory import (
    INVENTORY_SCHEMA_VERSION,
    UNITY_TEXT_SCAN_VERSION,
    AssetInventory,
    UnityObjectRecord,
    UnityTextField,
)
from src.bundle_content_index import (
    INDEX_FORMAT_VERSION,
    BundleContentIndex,
    BundleContentProfile,
    BundleContentSummary,
    TextAssetPayloadKind,
    classify_text_asset_name,
    sniff_text_asset_payload,
)
from src.coneshell_v3 import SQLITE_MAGIC, V3_MAGIC
from src.monobehaviour_extractors import (
    MAX_SUBTITLE_RECORDS,
    extract_consttext_records,
    extract_monobehaviour_structures,
    extract_subtitle_records,
)
from src.parser_lab import run_parser_lab
from src.story_deserializer import (
    CommandId,
    deserialize_command,
    deserialize_story,
    deserialize_story_raw,
    extract_story_command_texts,
    serialize_story_commands_lossless,
)
from src.unity_text import (
    CORPUS_EXTRACTION_BOUNDS,
    PREVIEW_EXTRACTION_BOUNDS,
    TextExtractionBounds,
    bounded_field_path,
    extract_japanese_text_fields_detailed,
    extract_text_asset_fields_detailed,
    has_game_specific_typetree,
)
from src.unity_text_export import (
    V4_MAGIC,
    UnityExportLimits,
    export_unity_bundle_texts,
)

# Synthetic Japanese test strings via Unicode escapes only (zero raw JP bytes in source).
JP_KYOUKA = "\u30ad\u30e7\u30a6\u30ab"
JP_HELLO = "\u3053\u3093\u306b\u3061\u306f"
JP_WORLD = "\u4e16\u754c"
JP_PLACE = "\u30e9\u30f3\u30c9\u30bd\u30eb\u5e83\u5834"
JP_TITLE = "\u7b2c\u4e00\u8a71"
JP_SUB = "\u5b57\u5e55\u30c6\u30b9\u30c8"
JP_CONST = "\u30b7\u30b9\u30c6\u30e0\u6587\u8a00"


def _encode_story_arg(text: str) -> bytes:
    raw_b64 = base64.b64encode(text.encode("utf-8"))
    return bytes(255 - b if b > 127 else b for b in raw_b64)


def _pack_story_command(cmd_id: int, args: list[bytes]) -> bytes:
    out = bytearray(struct.pack(">H", cmd_id))
    for arg in args:
        out.extend(struct.pack(">i", len(arg)))
        out.extend(arg)
    out.extend(struct.pack(">i", 0))
    return bytes(out)


def _build_story_payload(records: list[tuple[int, list[str]]]) -> bytes:
    buf = bytearray()
    for cmd_id, str_args in records:
        buf.extend(_pack_story_command(cmd_id, [_encode_story_arg(a) for a in str_args]))
    return bytes(buf)


def _make_fake_object(
    *,
    obj_type: str,
    path_id: int,
    data: dict,
    typetree: dict | None = None,
    has_custom_node: bool = False,
    generic_header_only: bool = False,
    sf_name: str = "CAB-test",
    container: str = "",
):
    if generic_header_only:
        node = [
            {"m_Level": 0, "m_Name": "Base"},
            {"m_Level": 1, "m_Name": "m_GameObject"},
            {"m_Level": 2, "m_Name": "m_FileID"},
            {"m_Level": 2, "m_Name": "m_PathID"},
            {"m_Level": 1, "m_Name": "m_Enabled"},
            {"m_Level": 1, "m_Name": "m_Script"},
            {"m_Level": 1, "m_Name": "m_Name"},
        ]
    elif has_custom_node:
        node = [
            {"m_Level": 0, "m_Name": "Base"},
            {"m_Level": 1, "m_Name": "m_Name"},
            {"m_Level": 1, "m_Name": "customField"},
        ]
    else:
        node = None

    class _FakeObj:
        def __init__(self) -> None:
            self.type = SimpleNamespace(name=obj_type)
            self.path_id = path_id
            self.assets_file = SimpleNamespace(name=sf_name)
            self.container = container
            self.serialized_type = SimpleNamespace(node=node)
            self.byte_size = 128

        def read(self, check_read: bool = True):
            return data

        def read_typetree(self):
            if typetree is None:
                raise RuntimeError("No typetree")
            return typetree

        def peek_name(self):
            return data.get("m_Name", "")

    return _FakeObj()


def _make_script_ref(class_name: str, namespace: str, assembly: str = "Assembly-CSharp.dll"):
    script_obj = SimpleNamespace(
        m_ClassName=class_name,
        m_Namespace=namespace,
        m_AssemblyName=assembly,
    )
    return SimpleNamespace(
        deref_parse_as_object=lambda: script_obj,
        read=lambda: script_obj,
    )


class StoryDeserializerStreamingTests(unittest.TestCase):
    def test_legacy_golden_master_freeze(self) -> None:
        # CommandId pseudo-member identity caching
        u1 = CommandId(65001)
        u2 = CommandId(65001)
        self.assertIs(u1, u2)
        self.assertEqual(u1.name, "UNKNOWN_65001")

        # Truncated positive-length still raises ValueError in legacy deserialize_story_raw
        truncated_bytes = struct.pack(">Hi", CommandId.PRINT.value, 100) + b"short"
        with self.assertRaises(ValueError):
            deserialize_story_raw(truncated_bytes)

        # deserialize_command legacy tuple return
        cmd_id, args = deserialize_command([CommandId.PRINT.value, _encode_story_arg(JP_KYOUKA)])
        self.assertIs(cmd_id, CommandId.PRINT)
        self.assertEqual(args, [JP_KYOUKA])

        # Legacy deserialize_story preserves classic shape and clean_text mutation
        payload = _build_story_payload([
            (CommandId.PRINT.value, [JP_KYOUKA, f"{JP_HELLO}{{0}}\\n"]),
            (CommandId.PLACE.value, [JP_PLACE]),
            (65001, [JP_WORLD]),
        ])
        legacy = deserialize_story(payload)
        self.assertIn(0, legacy)
        self.assertEqual(legacy[0]["print"]["name"], JP_KYOUKA)
        self.assertEqual(legacy[0]["print"]["text"], f"{JP_HELLO}{{player_name}}\n")
        self.assertNotIn("place", legacy[0])

    def test_streaming_lossless_emits_all_opcodes_without_clean_text(self) -> None:
        raw_line = f"{JP_HELLO}{{0}}\\n\\\"{JP_WORLD}\\\""
        payload = _build_story_payload([
            (CommandId.TITLE_TELOP.value, [JP_TITLE]),
            (CommandId.PLACE.value, [JP_PLACE]),
            (CommandId.LOG.value, [JP_HELLO]),
            (CommandId.NAME_EDIT.value, [JP_KYOUKA]),
            (CommandId.PRINT.value, [JP_KYOUKA, raw_line]),
            (CommandId.PRINT.value, [JP_WORLD, JP_SUB]),
            (112, [JP_CONST]),
        ])
        res = extract_story_command_texts(payload)
        self.assertFalse(res.truncated)
        self.assertTrue(res.total_commands_exact)
        self.assertEqual(res.total_commands, 7)
        self.assertEqual(res.decode_warning_count, 0)
        self.assertEqual(res.unknown_command_counts, {"UNKNOWN_112": 1})

        paths = {f.field_path: f.source_text for f in res.text_fields}
        self.assertEqual(paths["story[0].arguments[0]"], JP_TITLE)
        self.assertEqual(paths["story[1].arguments[0]"], JP_PLACE)
        self.assertEqual(paths["story[2].arguments[0]"], JP_HELLO)
        self.assertEqual(paths["story[3].arguments[0]"], JP_KYOUKA)
        self.assertEqual(paths["story[4].arguments[1]"], raw_line)
        self.assertEqual(paths["story[5].arguments[0]"], JP_WORLD)
        self.assertEqual(paths["story[6].arguments[0]"], JP_CONST)

        serialized = serialize_story_commands_lossless(payload)
        self.assertEqual(serialized["schema_version"], 1)
        self.assertEqual(serialized["format"], "story_commands_raw_v1")
        self.assertEqual(len(serialized["commands"]), 7)

    def test_streaming_bounds_exact_vs_overflow_and_anomalies(self) -> None:
        payload = _build_story_payload([
            (CommandId.PLACE.value, [JP_PLACE]),
            (CommandId.TITLE.value, [JP_TITLE]),
        ])
        # Exact count == limit -> truncated False, total_commands_exact True
        exact_cmd = extract_story_command_texts(payload, max_commands=2, max_fields=2)
        self.assertFalse(exact_cmd.truncated)
        self.assertTrue(exact_cmd.total_commands_exact)
        self.assertEqual(exact_cmd.total_commands, 2)

        # Limit + 1 -> truncated True, total_commands_exact False
        over_cmd = extract_story_command_texts(payload, max_commands=1)
        self.assertTrue(over_cmd.truncated)
        self.assertFalse(over_cmd.total_commands_exact)
        self.assertIn("max_commands", over_cmd.truncation_reasons)

        over_field = extract_story_command_texts(payload, max_fields=1)
        self.assertTrue(over_field.truncated)
        self.assertFalse(over_field.total_commands_exact)
        self.assertIn("max_fields", over_field.truncation_reasons)

        # Overlong text triggers max_text_length without slicing
        over_len = extract_story_command_texts(payload, max_text_length=2)
        self.assertTrue(over_len.truncated)
        self.assertEqual(over_len.oversized_text_count, 2)
        self.assertIn("max_text_length", over_len.truncation_reasons)

        # Negative >i length -> structural warning (not silent terminator)
        neg_payload = struct.pack(">Hi", CommandId.PRINT.value, -5)
        neg_res = extract_story_command_texts(neg_payload)
        self.assertGreater(neg_res.decode_warning_count, 0)
        self.assertTrue(any("negative_arg_length" in w for w in neg_res.structural_warnings))

        # 1-3 trailing bytes at EOF
        trailing_payload = payload + b"\x01"
        trail_res = extract_story_command_texts(trailing_payload)
        self.assertGreater(trail_res.decode_warning_count, 0)
        self.assertTrue(any("trailing_bytes_eof" in w for w in trail_res.structural_warnings))

        # EOF mid-record preserves raw bytes hex
        eof_mid = struct.pack(">Hi", CommandId.PRINT.value, 20) + b"\xaa\xbb"
        eof_res = extract_story_command_texts(eof_mid)
        self.assertGreater(eof_res.decode_warning_count, 0)
        self.assertTrue(any("eof_mid_record" in w for w in eof_res.structural_warnings))
        self.assertEqual(eof_res.commands[0].raw_argument_bytes_hex[0][1], "aabb")

        # Strict Base64 fallback + strict UTF-8 decode failure
        bad_b64_arg = b"not!valid!b64"
        bad_utf8_raw = base64.b64encode(b"\xff\xfe")
        anom_payload = _pack_story_command(CommandId.LOG.value, [bad_b64_arg, bad_utf8_raw])
        anom_res = extract_story_command_texts(anom_payload, include_non_japanese=True)
        self.assertGreaterEqual(anom_res.decode_warning_count, 2)
        self.assertIn("arg[0]:base64_fallback_raw_utf8", anom_res.commands[0].decode_warnings)
        self.assertIn("arg[1]:utf8_decode_error", anom_res.commands[0].decode_warnings)
        self.assertEqual(len(anom_res.commands[0].raw_argument_bytes_hex), 2)

        # Literal U+FFFD in valid UTF-8 must NOT false-positive as utf8_decode_error
        valid_fffd = _build_story_payload([(CommandId.LOG.value, ["\ufffd" + JP_HELLO])])
        fffd_res = extract_story_command_texts(valid_fffd)
        self.assertEqual(fffd_res.decode_warning_count, 0)


class UnityTextBoundsAndTypeTreeTests(unittest.TestCase):
    def test_exact_vs_overflow_bounds_and_full_path_identity(self) -> None:
        # Exact field limit == 2 -> truncated False
        exact = extract_japanese_text_fields_detailed(
            {"a": JP_KYOUKA, "b": JP_HELLO},
            bounds=TextExtractionBounds(max_depth=4, max_nodes=20, max_fields=2, max_text_length=100),
        )
        self.assertFalse(exact.truncated)
        self.assertEqual(len(exact.fields), 2)

        # Limit + 1 -> truncated True with max_fields
        over = extract_japanese_text_fields_detailed(
            {"a": JP_KYOUKA, "b": JP_HELLO, "c": JP_WORLD},
            bounds=TextExtractionBounds(max_depth=4, max_nodes=20, max_fields=2, max_text_length=100),
        )
        self.assertTrue(over.truncated)
        self.assertEqual(over.truncation_reasons, ("max_fields",))

        # Overlong string triggers max_text_length and oversized_text_count
        overlong = extract_japanese_text_fields_detailed(
            {"a": JP_KYOUKA * 10},
            bounds=TextExtractionBounds(max_depth=4, max_nodes=20, max_fields=10, max_text_length=5),
        )
        self.assertTrue(overlong.truncated)
        self.assertEqual(overlong.oversized_text_count, 1)
        self.assertIn("max_text_length", overlong.truncation_reasons)
        self.assertEqual(len(overlong.fields), 0)

        # Distinct deep paths (>600 chars) do not collide in dedup or bounded_field_path
        prefix = "a" * 620
        deep_res = extract_japanese_text_fields_detailed(
            {prefix + "_1": JP_KYOUKA, prefix + "_2": JP_KYOUKA},
            bounds=CORPUS_EXTRACTION_BOUNDS,
        )
        self.assertEqual(len(deep_res.fields), 2)
        b1 = bounded_field_path(deep_res.fields[0].field_path, 600)
        b2 = bounded_field_path(deep_res.fields[1].field_path, 600)
        self.assertLessEqual(len(b1), 600)
        self.assertLessEqual(len(b2), 600)
        self.assertNotEqual(b1, b2)

        # Large >20KB UTF-8 TextAsset succeeds under CORPUS_EXTRACTION_BOUNDS
        large_text = (JP_HELLO + " ") * 6000  # > 30,000 chars
        ta_preview = extract_text_asset_fields_detailed(large_text, bounds=PREVIEW_EXTRACTION_BOUNDS)
        self.assertTrue(ta_preview.truncated)
        self.assertIn("max_text_length", ta_preview.truncation_reasons)
        ta_corpus = extract_text_asset_fields_detailed(large_text, bounds=CORPUS_EXTRACTION_BOUNDS)
        self.assertFalse(ta_corpus.truncated)
        self.assertEqual(len(ta_corpus.fields), 1)

    def test_has_game_specific_typetree_rejects_generic_header_and_empty_assembly(self) -> None:
        env = SimpleNamespace(
            typetree_generator=SimpleNamespace(get_nodes_up=lambda asm, name: [{"m_Name": "custom"}])
        )
        header_only = _make_fake_object(
            obj_type="MonoBehaviour",
            path_id=1,
            data={},
            generic_header_only=True,
        )
        self.assertFalse(has_game_specific_typetree(header_only, env))
        # Empty assembly remains fail-closed even when script_name is present
        self.assertFalse(
            has_game_specific_typetree(
                header_only,
                env,
                script_name="ConstTextScriptableObject",
                script_namespace="Elements",
                script_assembly="",
            )
        )
        # Non-empty assembly resolves via generator
        self.assertTrue(
            has_game_specific_typetree(
                header_only,
                env,
                script_name="ConstTextScriptableObject",
                script_namespace="Elements",
                script_assembly="Assembly-CSharp.dll",
            )
        )
        # Custom embedded node succeeds
        custom = _make_fake_object(
            obj_type="MonoBehaviour",
            path_id=2,
            data={},
            has_custom_node=True,
        )
        self.assertTrue(has_game_specific_typetree(custom, SimpleNamespace()))


class InventoryV7AndIndexV5Tests(unittest.TestCase):
    def test_legacy_v1_pre_object_index_migrates_to_v7(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "legacy.sqlite3"
            conn = sqlite3.connect(db_path)
            try:
                conn.executescript(
                    """
                    CREATE TABLE bundles (
                        bundle_id INTEGER PRIMARY KEY,
                        truth_version INTEGER NOT NULL DEFAULT 0,
                        manifest_name TEXT NOT NULL DEFAULT '',
                        raw_path TEXT NOT NULL,
                        original_name TEXT NOT NULL,
                        content_hash TEXT NOT NULL DEFAULT '',
                        expected_size INTEGER NOT NULL DEFAULT 0,
                        local_path TEXT NOT NULL,
                        indexed_at TEXT NOT NULL
                    );
                    CREATE TABLE unity_objects (
                        object_id INTEGER PRIMARY KEY,
                        bundle_id INTEGER NOT NULL,
                        path_id INTEGER NOT NULL,
                        object_type TEXT NOT NULL,
                        object_name TEXT NOT NULL DEFAULT '',
                        container TEXT NOT NULL DEFAULT '',
                        name_error TEXT NOT NULL DEFAULT ''
                    );
                    INSERT INTO bundles VALUES (1, 100, 'm', 'a/b.unity3d', 'b.unity3d', 'tok', 10, '/tmp/b.unity3d', '2026-01-01T00:00:00+00:00');
                    INSERT INTO unity_objects VALUES (10, 1, 99, 'TextAsset', 'obj', '', '');
                    PRAGMA user_version = 1;
                    """
                )
                conn.commit()
            finally:
                conn.close()

            inv = AssetInventory(db_path)
            self.assertEqual(inv.stats().bundle_count, 1)
            self.assertEqual(inv.stats().object_count, 1)

            verify_conn = sqlite3.connect(db_path)
            try:
                user_ver = verify_conn.execute("PRAGMA user_version").fetchone()[0]
                self.assertEqual(user_ver, INVENTORY_SCHEMA_VERSION)
                self.assertEqual(user_ver, 7)
                b_cols = {r[1] for r in verify_conn.execute("PRAGMA table_info(bundles)")}
                o_cols = {r[1] for r in verify_conn.execute("PRAGMA table_info(unity_objects)")}
                self.assertTrue({"text_scan_status", "text_bounds_profile"}.issubset(b_cols))
                self.assertTrue({"object_index", "text_truncated", "text_truncation_reason", "payload_kind"}.issubset(o_cols))
            finally:
                verify_conn.close()

    def test_preview_vs_corpus_stamping_and_partial_never_current(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "inv.sqlite3"
            bundle_file = Path(td) / "sample.unity3d"
            bundle_file.write_bytes(b"bundle-bytes")
            inv = AssetInventory(db_path)

            # 1) Preview-bound complete scan satisfies preview, NOT corpus
            inv.index_bundle(
                truth_version=1,
                manifest_name="m",
                raw_path="a/sample.unity3d",
                original_name="sample.unity3d",
                pool_token="tok",
                expected_size=12,
                local_path=bundle_file,
                objects=[
                    UnityObjectRecord(
                        path_id=1,
                        object_type="TextAsset",
                        object_name="t",
                        japanese_texts=tuple(
                            UnityTextField(f"k[{i}]", f"{JP_HELLO}{i}") for i in range(600)
                        ),
                        payload_kind="json",
                    )
                ],
                text_scan_status="complete",
                text_bounds_profile="preview",
            )
            # Removed silent [:500] cap: all 600 texts stored!
            self.assertEqual(inv.stats().japanese_text_count, 600)
            self.assertTrue(
                inv.has_current_text_scan(
                    truth_version=1,
                    manifest_name="m",
                    raw_path="a/sample.unity3d",
                    pool_token="tok",
                    expected_size=12,
                    required_bounds_profile="preview",
                )
            )
            self.assertFalse(
                inv.has_current_text_scan(
                    truth_version=1,
                    manifest_name="m",
                    raw_path="a/sample.unity3d",
                    pool_token="tok",
                    expected_size=12,
                    required_bounds_profile="corpus",
                )
            )

            # 2) Partial scan is NEVER treated as current
            inv.index_bundle(
                truth_version=1,
                manifest_name="m",
                raw_path="a/sample.unity3d",
                original_name="sample.unity3d",
                pool_token="tok",
                expected_size=12,
                local_path=bundle_file,
                objects=[
                    UnityObjectRecord(
                        path_id=1,
                        object_type="TextAsset",
                        object_name="t",
                        text_truncated=True,
                        text_truncation_reason="max_fields",
                        payload_kind="utf8_text",
                    )
                ],
                text_bounds_profile="corpus",
            )
            self.assertFalse(
                inv.has_current_text_scan(
                    truth_version=1,
                    manifest_name="m",
                    raw_path="a/sample.unity3d",
                    pool_token="tok",
                    expected_size=12,
                )
            )

    def test_bundle_content_index_v5_partial_never_excludes(self) -> None:
        self.assertEqual(INDEX_FORMAT_VERSION, 5)
        partial_summary = BundleContentSummary(image_assets=1, scan_status="partial")
        # Even though story_assets==0, partial summary MUST conservatively retain bundle
        self.assertTrue(partial_summary.matches(BundleContentProfile.STORY_ONLY.value))
        failed_summary = BundleContentSummary(scan_status="failed")
        self.assertTrue(failed_summary.matches(BundleContentProfile.TEXT_ONLY.value))

        with tempfile.TemporaryDirectory() as td:
            idx_path = Path(td) / "idx.json"
            idx = BundleContentIndex(idx_path)
            idx.store(
                "pool",
                100,
                "a/x.unity3d",
                "x.unity3d",
                partial_summary,
                manifest_content_md5="a" * 32,
            )
            reloaded = BundleContentIndex(idx_path)
            found = reloaded.lookup("pool", 100, "a/x.unity3d", manifest_content_md5="a" * 32)
            self.assertIsNotNone(found)
            assert found is not None
            self.assertEqual(found.scan_status, "partial")
            self.assertTrue(found.matches(BundleContentProfile.STORY_ONLY.value))


class PayloadSnifferAndMonoBehaviourTests(unittest.TestCase):
    def test_payload_sniffer_matrix_and_precedence(self) -> None:
        self.assertEqual(sniff_text_asset_payload(b""), TextAssetPayloadKind.EMPTY)
        self.assertEqual(sniff_text_asset_payload(b"CYSP\x00\x01"), TextAssetPayloadKind.SPINE_CYSP)
        self.assertEqual(
            sniff_text_asset_payload(b"\xef\xbb\xbf{\"k\": \"v\"}"),
            TextAssetPayloadKind.JSON,
        )
        self.assertEqual(
            sniff_text_asset_payload(b"plain utf8 text"),
            TextAssetPayloadKind.UTF8_TEXT,
        )
        self.assertEqual(
            sniff_text_asset_payload(b"\xff\xfeA\x00B\x00"),
            TextAssetPayloadKind.UTF16_UNSUPPORTED,
        )
        self.assertEqual(
            sniff_text_asset_payload(b"\xfe\xff\x00A\x00B"),
            TextAssetPayloadKind.UTF16_UNSUPPORTED,
        )
        self.assertEqual(
            sniff_text_asset_payload(b"\x80\x81\x00\xff"),
            TextAssetPayloadKind.BINARY_OPAQUE,
        )

        # Story binary with first argument > 4096 bytes must NOT false-negative!
        long_story = _build_story_payload([(CommandId.PRINT.value, [JP_HELLO * 2000])])
        self.assertGreater(len(long_story), 5000)
        self.assertEqual(sniff_text_asset_payload(long_story), TextAssetPayloadKind.STORY_BINARY)

        # Conflict precedence: payload wins over filename
        self.assertEqual(
            classify_text_asset_name("storydata_fake.txt", payload=b"{\"a\": 1}"),
            BundleContentProfile.TEXT_ONLY.value,
        )
        self.assertEqual(
            classify_text_asset_name("notes.bytes", payload=long_story),
            BundleContentProfile.STORY_ONLY.value,
        )
        self.assertEqual(
            classify_text_asset_name("readme.txt", payload=b"CYSP1234"),
            BundleContentProfile.SPINE_ONLY.value,
        )

    def test_consttext_and_subtitle_honest_extraction(self) -> None:
        # Pure extract_consttext_records
        ct_tree = {
            "m_Name": "ConstText",
            "dataArray": [
                {"TextId": 10, "TextString": JP_CONST},
                {"TextId": 10, "TextString": JP_HELLO},
                "malformed_row",
                {"TextId": 20},
                {"TextId": 30, "TextString": JP_WORLD * 50},
            ],
        }
        ct_res = extract_consttext_records(ct_tree, max_records=100, max_text_length=20)
        self.assertTrue(ct_res.valid_shape)
        self.assertEqual(ct_res.record_count, 2)
        self.assertEqual(ct_res.duplicate_text_id_count, 1)
        self.assertEqual(ct_res.invalid_row_count, 2)
        self.assertEqual(ct_res.missing_field_row_count, 1)
        self.assertEqual(ct_res.oversized_text_count, 1)
        self.assertTrue(ct_res.truncated)
        self.assertEqual(ct_res.truncation_reasons, ("max_text_length",))

        # SubtitleData honest partial & skipped_bounds
        sub_tree = {
            "m_Name": "SubTest",
            "recordList": [
                {"startTime": 0.0, "endTime": 1.0, "text": JP_SUB},
                "not_a_mapping",
                {"startTime": 2.0, "endTime": 3.0, "text": JP_SUB * 10},
            ],
        }
        sub_res = extract_subtitle_records(sub_tree, max_records=10, max_text_length=10)
        self.assertEqual(sub_res.status, "partial")
        self.assertTrue(sub_res.truncated)
        self.assertEqual(sub_res.clipped_text_count, 1)
        self.assertEqual(sub_res.invalid_row_count, 1)

        over_sub = extract_subtitle_records(
            {"recordList": [{"startTime": 0, "endTime": 1, "text": "a"}] * 5},
            max_records=2,
        )
        self.assertTrue(over_sub.skipped_bounds)
        self.assertEqual(over_sub.status, "skipped_bounds")

        # extract_monobehaviour_structures writes .consttext.json and reports max_objects truncation
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            ct_obj = _make_fake_object(
                obj_type="MonoBehaviour",
                path_id=101,
                data={"m_Name": "ConstText", "m_Script": _make_script_ref("ConstTextScriptableObject", "Elements")},
                typetree={"m_Name": "ConstText", "dataArray": [{"TextId": 1, "TextString": JP_CONST}]},
                has_custom_node=True,
            )
            env = SimpleNamespace(objects=[ct_obj])
            ex, sk, errs = extract_monobehaviour_structures(
                env=env,
                bundle_name="consttext_consttext.unity3d",
                bundle_path=out_dir / "consttext_consttext.unity3d",
                bundle_raw_path="a/consttext_consttext.unity3d",
                base_dir=out_dir,
            )
            self.assertEqual(ex, 1)
            self.assertEqual(errs, [])
            emitted = list(out_dir.rglob("*.consttext.json"))
            self.assertEqual(len(emitted), 1)
            payload = json.loads(emitted[0].read_text(encoding="utf-8"))
            self.assertEqual(payload["source_type"], "Elements.ConstTextScriptableObject")
            self.assertEqual(payload["records"][0]["text"], JP_CONST)

            # max_objects truncation is explicitly reported
            ex2, sk2, errs2 = extract_monobehaviour_structures(
                env=SimpleNamespace(objects=[ct_obj, ct_obj]),
                bundle_name="big.unity3d",
                bundle_path=out_dir / "big.unity3d",
                bundle_raw_path="a/big.unity3d",
                base_dir=out_dir,
                max_objects=1,
            )
            self.assertTrue(any("max_objects=1" in e for e in errs2))


class UnityTextExporterAndParserLabTests(unittest.TestCase):
    def test_g07_never_calls_unitypy_on_forbidden_files_or_magic(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "inputs"
            out_dir = Path(td) / "out"
            in_dir.mkdir()
            (in_dir / "master.cdb").write_bytes(struct.pack("<I", V3_MAGIC) + b"\x00" * 16)
            (in_dir / "master.cdb.sig").write_bytes(b"sigbytes")
            (in_dir / "data.sqlite").write_bytes(SQLITE_MAGIC + b"\x00" * 16)
            (in_dir / "disguised_sqlite.unity3d").write_bytes(SQLITE_MAGIC + b"\x00" * 16)
            (in_dir / "disguised_v4.asset").write_bytes(struct.pack("<I", V4_MAGIC) + b"\x00" * 16)

            fake_unitypy = SimpleNamespace(
                load=mock.Mock(side_effect=AssertionError("UnityPy.load must NOT be called!"))
            )
            with mock.patch("src.unity_text_export._get_unitypy", return_value=fake_unitypy):
                report = export_unity_bundle_texts(in_dir, out_dir, export_format="csv")
                self.assertEqual(report["exit_code"], 0)
                self.assertEqual(report["processed_bundles"], 0)
                self.assertEqual(report["skipped_non_unity_files"], 5)
                fake_unitypy.load.assert_not_called()

                # Direct unsupported file fails cleanly with exit_code 1
                direct = export_unity_bundle_texts(
                    in_dir / "master.cdb",
                    Path(td) / "out_direct",
                    export_format="csv",
                )
                self.assertEqual(direct["exit_code"], 1)
                self.assertEqual(direct["outcome"], "failed")
                fake_unitypy.load.assert_not_called()

    def test_end_to_end_export_formula_hardening_zero_jp_coverage_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "bundles"
            out_dir = Path(td) / "export"
            report_path = Path(td) / "report.json"
            in_dir.mkdir()
            bundle_path = in_dir / "mixed.unity3d"
            bundle_path.write_bytes(b"UnityFS-fake-header")

            story_bytes = _build_story_payload([
                (CommandId.PRINT.value, [JP_KYOUKA, f"={JP_HELLO}"]),
                (CommandId.PLACE.value, [JP_PLACE]),
            ])
            story_obj = _make_fake_object(
                obj_type="TextAsset",
                path_id=1,
                data={"m_Name": "storydata_1001", "m_Script": story_bytes},
            )
            json_obj = _make_fake_object(
                obj_type="TextAsset",
                path_id=2,
                data={"m_Name": "config.json", "m_Script": json.dumps({"msg": f"+{JP_WORLD}"}).encode("utf-8")},
            )
            ct_obj = _make_fake_object(
                obj_type="MonoBehaviour",
                path_id=3,
                data={"m_Name": "ConstText", "m_Script": _make_script_ref("ConstTextScriptableObject", "Elements")},
                typetree={"m_Name": "ConstText", "dataArray": [{"TextId": 42, "TextString": JP_CONST}]},
                has_custom_node=True,
            )
            sub_obj = _make_fake_object(
                obj_type="MonoBehaviour",
                path_id=4,
                data={"m_Name": "MovieSub", "m_Script": _make_script_ref("SubtitleData", "Elements")},
                typetree={"m_Name": "MovieSub", "recordList": [{"startTime": 0.0, "endTime": 1.0, "text": JP_SUB}]},
                has_custom_node=True,
            )
            unparsed_mb = _make_fake_object(
                obj_type="MonoBehaviour",
                path_id=5,
                data={"m_Name": "Label", "m_Script": _make_script_ref("UILabel", "")},
                generic_header_only=True,
            )
            fake_env = SimpleNamespace(
                objects=[story_obj, json_obj, ct_obj, sub_obj, unparsed_mb],
                files={"CAB-test": object()},
                version="2021.3.0f1",
            )
            fake_unitypy = SimpleNamespace(load=lambda _p: fake_env, __version__="1.25.0-fake")

            with mock.patch("src.unity_text_export._get_unitypy", return_value=fake_unitypy):
                report = export_unity_bundle_texts(
                    in_dir,
                    out_dir,
                    export_format="all",
                    report_json_path=report_path,
                )

            # Unparsed MonoBehaviour makes outcome honestly partial (exit_code 2)
            self.assertEqual(report["outcome"], "partial")
            self.assertEqual(report["exit_code"], 2)
            self.assertEqual(report["unparsed_monobehaviour_count"], 1)
            self.assertIn("Assembly-CSharp.dll::UILabel", report["unparsed_monobehaviour_classes"])
            self.assertEqual(Path(report["export_dir"]).resolve(), out_dir.resolve())

            # CSV formula hardening vs raw JSON preservation
            with (out_dir / "unity_jp_text.csv").open("r", encoding="utf-8", newline="") as fh:
                csv_rows = list(csv.DictReader(fh))
            json_rows = json.loads((out_dir / "unity_jp_text.json").read_text(encoding="utf-8"))
            self.assertEqual(len(csv_rows), len(json_rows))
            csv_texts = {r["source_text"] for r in csv_rows}
            json_texts = {r["source_text"] for r in json_rows}
            self.assertIn(f"'={JP_HELLO}", csv_texts)
            self.assertIn(f"={JP_HELLO}", json_texts)
            self.assertIn(f"'+{JP_WORLD}", csv_texts)
            self.assertIn(f"+{JP_WORLD}", json_texts)

            # Coverage JSON & report JSON contain zero raw JP characters
            cov_raw = (out_dir / "unity_jp_coverage.json").read_text(encoding="utf-8")
            self.assertNotIn(JP_KYOUKA, cov_raw)
            self.assertNotIn(JP_HELLO, cov_raw)
            self.assertTrue(report_path.is_file())

            # Rollback fault injection (overwrite=True restores original files byte-identically)
            orig_csv = (out_dir / "unity_jp_text.csv").read_bytes()
            orig_cov = (out_dir / "unity_jp_coverage.json").read_bytes()
            real_promote = __import__("src.unity_text_export", fromlist=["_atomic_promote"])._atomic_promote
            call_count = {"n": 0}

            def _failing_promote(*args, **kwargs):
                call_count["n"] += 1
                if call_count["n"] == 2:
                    raise OSError("Simulated promotion failure on second output")
                return real_promote(*args, **kwargs)

            with (
                mock.patch("src.unity_text_export._get_unitypy", return_value=fake_unitypy),
                mock.patch("src.unity_text_export._atomic_promote", side_effect=_failing_promote),
            ):
                failed_rep = export_unity_bundle_texts(
                    in_dir,
                    out_dir,
                    export_format="csv",
                    overwrite=True,
                )
            self.assertEqual(failed_rep["outcome"], "failed")
            self.assertEqual(failed_rep["exit_code"], 1)
            self.assertEqual((out_dir / "unity_jp_text.csv").read_bytes(), orig_csv)
            self.assertEqual((out_dir / "unity_jp_coverage.json").read_bytes(), orig_cov)

            # ParserLab honest partial reporting
            with mock.patch("src.parser_lab._get_unitypy", return_value=fake_unitypy):
                lab_rep = run_parser_lab(bundle_path)
            self.assertEqual(lab_rep.outcome, "partial")
            self.assertIn("Assembly-CSharp.dll::UILabel", lab_rep.unparsed_monobehaviour_classes)
            self.assertEqual(lab_rep.text_asset_payload_kinds.get("story_binary"), 1)
            self.assertEqual(lab_rep.text_asset_payload_kinds.get("json"), 1)

    def test_cli_export_unity_text_argument_parsing(self) -> None:
        parser = cli_mod._build_arg_parser()
        args = parser.parse_args([
            "--export-unity-text",
            "in_dir",
            "--export-dir",
            "out_dir",
            "--export-format",
            "all",
            "--unity-overwrite",
            "--include-non-japanese",
            "--report-json",
            "rep.json",
        ])
        self.assertEqual(args.export_unity_text, "in_dir")
        self.assertEqual(args.export_dir, "out_dir")
        self.assertEqual(args.export_format, "all")
        self.assertTrue(args.unity_overwrite)
        self.assertTrue(args.include_non_japanese)
        self.assertEqual(args.report_json, "rep.json")


if __name__ == "__main__":
    unittest.main()
