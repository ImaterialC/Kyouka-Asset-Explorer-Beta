from __future__ import annotations

import base64
import csv
import json
import os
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
from src.config import ManifestType
from src.files import CdbFile
from src.manifests.manifest import Manifest
from src.coneshell_v3 import ReadLimits, SQLITE_MAGIC, V3_MAGIC
from src.monobehaviour_extractors import (
    MAX_SUBTITLE_RECORDS,
    extract_consttext_records,
    extract_monobehaviour_structures,
    extract_subtitle_records,
)
from src.parser_lab import run_parser_lab
from src.story_deserializer import (
    MAX_STORY_COMMAND_ID_KEYS,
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
    _is_generic_monobehaviour_header_node,
    bounded_field_path,
    decode_text_asset_payload,
    extract_japanese_text_fields_detailed,
    extract_text_asset_fields_detailed,
    has_game_specific_typetree,
)
from src.unity_text_export import (
    CDB_0004_MAGIC,
    V2_MAGIC,
    V4_MAGIC,
    UnityExportLimits,
    _StreamingExportWriters,
    _promote_staged_outputs,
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
    def test_non_unity_manifest_routes_and_load_guards(self) -> None:
        with tempfile.TemporaryDirectory() as td, mock.patch("src.asset_bundle.UnityPy") as unity:
            root = Path(td)
            names = ("other.CdB", "other.cdb.sig", "other.SIG")
            manifest = Manifest("test_assetmanifest", "pool", 1, ManifestType.ASSET, base_dir=root)
            manifest.path.parent.mkdir(parents=True, exist_ok=True)
            manifest.path.write_text(
                "".join(f"a/{name},{'a' * 32},09a0933e0a0055cd,0,4\n" for name in names),
                encoding="utf-8",
            )
            with mock.patch.object(Manifest, "download"):
                self.assertEqual([type(item) for item in manifest._read()], [CdbFile] * 3)
            for name in (*names, "x.db", "x.sqlite", "x.db3", "x.sqlite3"):
                with self.assertRaisesRegex(ValueError, "non-Unity"):
                    AssetBundle.from_local(root / name)
            path = root / "mask.unity3d"
            path.write_bytes(b"fake")
            with self.assertRaisesRegex(ValueError, "non-Unity"):
                AssetBundle("a/x.sig", "tok", local_path=path)._read(auto_download=False)
            bundle = AssetBundle.from_local(path)
            for magic in (SQLITE_MAGIC, *(struct.pack("<I", n) for n in (
                V2_MAGIC, V3_MAGIC, V4_MAGIC, CDB_0004_MAGIC
            ))):
                path.write_bytes(magic)
                with self.assertRaisesRegex(ValueError, "non-Unity"):
                    bundle._read()
                with self.assertRaisesRegex(ValueError, "non-Unity"):
                    bundle.inspect_bundle_details()
                self.assertIn("non-Unity", bundle.extract_matching()[2][0])
            unity.load.assert_not_called()

    def test_deep_json_is_partial_and_extensionless_bundle_keeps_sibling(self) -> None:
        deep = "[" * 10000 + "0" + "]" * 10000
        with mock.patch("src.unity_text.json.loads", side_effect=AssertionError):
            result = extract_text_asset_fields_detailed(deep, include_non_japanese=True)
        self.assertTrue(result.truncated)
        self.assertIn("json_depth_limit", result.truncation_reasons)
        quoted = json.dumps({"t": '"\\' + "[" * 500 + JP_HELLO}, ensure_ascii=False)
        objects = [
            _make_fake_object(
                obj_type="TextAsset", path_id=i, data={"m_Name": "text.json", "m_Script": text}
            )
            for i, text in enumerate((deep, quoted), 1)
        ]
        with tempfile.TemporaryDirectory() as td, mock.patch("src.asset_bundle.UnityPy") as unity:
            path = Path(td) / "extensionless"
            path.write_bytes(b"fake-bundle")
            unity.load.return_value = SimpleNamespace(objects=objects)
            summary, rows = AssetBundle.from_local(path).inspect_bundle_details()
            self.assertEqual(summary.scan_status, "partial")
            self.assertEqual(rows[0].content_parse_status, "partial")
            self.assertIn("json_depth_limit", rows[0].text_truncation_reason)
            self.assertEqual(rows[1].japanese_texts[0].field_path, "m_Script.t")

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
            typetree_generator=SimpleNamespace(
                get_nodes_up=lambda asm, name: [
                    {"m_Name": "m_Script", "m_Level": 1},
                    {"m_Name": "custom", "m_Level": 1},
                ]
            )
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
                self.assertEqual(user_ver, 8)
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
        self.assertEqual(INDEX_FORMAT_VERSION, 6)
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
            lipsync_obj = _make_fake_object(
                obj_type="MonoBehaviour",
                path_id=6,
                data={"m_Name": "lipsync_love_1413", "m_Script": _make_script_ref("LipSyncOthersData", "Elements")},
                typetree={
                    "m_Name": "lipsync_love_1413",
                    "recordList": [
                        {
                            "voice_id": "141300101",
                            "lines": JP_HELLO,
                            "time": "0.5",
                            "is_enable": 1,
                            "face": [{"Time": 0.25, "Skin": "smile"}],
                        },
                        {"voice_id": "141300102", "lines": "English line", "time": "1.0", "is_enable": 0, "face": []},
                    ],
                },
                has_custom_node=True,
            )
            unparsed_mb = _make_fake_object(
                obj_type="MonoBehaviour",
                path_id=5,
                data={"m_Name": "Label", "m_Script": _make_script_ref("UILabel", "")},
                generic_header_only=True,
            )
            fake_env = SimpleNamespace(
                objects=[story_obj, json_obj, ct_obj, sub_obj, lipsync_obj, unparsed_mb],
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
            lipsync_rows = [r for r in json_rows if r["source_table"] == "unity_lipsyncothers"]
            self.assertEqual(len(lipsync_rows), 1)
            self.assertEqual(lipsync_rows[0]["field_path"], "recordList[0].lines")
            self.assertEqual(lipsync_rows[0]["source_text"], JP_HELLO)
            self.assertEqual(lipsync_rows[0]["context"]["voice_id"], "141300101")
            self.assertEqual(lipsync_rows[0]["context"]["time"], "0.5")
            self.assertEqual(lipsync_rows[0]["context"]["is_enable"], 1)
            self.assertEqual(lipsync_rows[0]["context"]["face"], [{"Time": 0.25, "Skin": "smile"}])
            self.assertEqual(report["category_counts"]["lipsyncothers"], 1)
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

    def test_story_deserializer_mid_command_max_fields_unknown_cap_and_arg_size_skip(self) -> None:
        # 1) max_fields hit mid-command after emitting arg[0] still records StoryCommandRecord & counts
        mid_payload = _build_story_payload([
            (CommandId.PRINT.value, [JP_KYOUKA, JP_HELLO]),
            (CommandId.TITLE.value, [JP_TITLE]),
        ])
        mid_res = extract_story_command_texts(mid_payload, max_fields=1)
        self.assertTrue(mid_res.truncated)
        self.assertIn("max_fields", mid_res.truncation_reasons)
        self.assertFalse(mid_res.total_commands_exact)
        self.assertEqual(len(mid_res.text_fields), 1)
        self.assertEqual(mid_res.total_commands, 1)
        self.assertEqual(len(mid_res.commands), 1)
        self.assertEqual(mid_res.commands[0].command_id, CommandId.PRINT.value)
        self.assertEqual(mid_res.commands[0].arguments[0], JP_KYOUKA)
        self.assertIn(f"{CommandId.PRINT.value}:PRINT", mid_res.command_id_counts)

        # 2) unknown_command_counts keys are capped at MAX_STORY_COMMAND_ID_KEYS
        unknown_cmds = [(2000 + i, [JP_HELLO]) for i in range(MAX_STORY_COMMAND_ID_KEYS + 5)]
        unknown_payload = _build_story_payload(unknown_cmds)
        unknown_res = extract_story_command_texts(unknown_payload)
        self.assertEqual(len(unknown_res.unknown_command_counts), MAX_STORY_COMMAND_ID_KEYS)
        self.assertTrue(unknown_res.command_id_counts_truncated)

        # 3) Oversized positive argument is skipped before copying/decoding
        oversized_payload = _build_story_payload([(CommandId.PRINT.value, [JP_HELLO * 20])])
        with mock.patch(
            "src.story_deserializer._decode_story_argument_strict",
            side_effect=AssertionError("Must not copy/decode oversized positive argument"),
        ):
            oversized_res = extract_story_command_texts(oversized_payload, max_text_length=2)
        self.assertTrue(oversized_res.truncated)
        self.assertIn("max_text_length", oversized_res.truncation_reasons)
        self.assertEqual(oversized_res.oversized_text_count, 1)

    def test_unity_text_surrogate_rejection_bom_json_and_generic_typetree_levels(self) -> None:
        # surrogateescape lone surrogate str must fail strict decode cleanly
        bad_str = "valid_prefix_" + ("\udc80" * 4)
        self.assertIsNone(decode_text_asset_payload(bad_str))

        # UTF-8 BOM str JSON flattens cleanly without false Malformed JSON
        bom_json_str = "\ufeff" + json.dumps({"msg": JP_KYOUKA}, ensure_ascii=False)
        decoded_bom = decode_text_asset_payload(bom_json_str)
        self.assertEqual(decoded_bom, json.dumps({"msg": JP_KYOUKA}, ensure_ascii=False))
        bom_res = extract_text_asset_fields_detailed(bom_json_str)
        self.assertEqual(len(bom_res.fields), 1)
        self.assertEqual(bom_res.fields[0].field_path, "m_Script.msg")
        self.assertEqual(bom_res.fields[0].source_text, JP_KYOUKA)

        # Generic MonoBehaviour header detection supports "level" and fails closed on empty/root-only
        self.assertTrue(_is_generic_monobehaviour_header_node([]))
        self.assertTrue(_is_generic_monobehaviour_header_node([{"level": 0, "name": "Base"}]))
        self.assertTrue(_is_generic_monobehaviour_header_node([{"m_Level": 0, "m_Name": "MonoBehaviour"}]))
        self.assertFalse(
            has_game_specific_typetree(
                SimpleNamespace(serialized_type=SimpleNamespace(node=[{"level": 0, "name": "Base"}])),
                SimpleNamespace(),
            )
        )
        # Preserve unnamed test node compatibility
        self.assertFalse(_is_generic_monobehaviour_header_node([{"type": "UnitSkillLabel"}]))

    def test_bundle_content_index_story_sniffer_utf8_and_v5_fail_closed(self) -> None:
        # 1) cmd_id > 1024 and > 8 leading zero-arg commands accepted
        many_zero_args = b"".join(
            struct.pack(">Hi", 2000 + i, 0) for i in range(12)
        ) + _pack_story_command(3000, [_encode_story_arg(JP_KYOUKA)])
        self.assertEqual(sniff_text_asset_payload(many_zero_args), TextAssetPayloadKind.STORY_BINARY)

        # 2) Long first argument (>4096 bytes) requires arg_len % 4 == 0
        bad_mod4_len = 5001
        bad_long_story = struct.pack(">Hi", CommandId.PRINT.value, bad_mod4_len) + (b"A" * bad_mod4_len)
        self.assertNotEqual(sniff_text_asset_payload(bad_long_story), TextAssetPayloadKind.STORY_BINARY)

        # 3) Plain UTF8_TEXT does NOT become STORY_ONLY when "storydata" is only in bundle name
        self.assertEqual(
            classify_text_asset_name(
                "notes.txt",
                "storydata_1001001.unity3d",
                payload=b"plain utf8 notes",
            ),
            BundleContentProfile.TEXT_ONLY.value,
        )
        # Object name containing "storydata" still routes to STORY_ONLY
        self.assertEqual(
            classify_text_asset_name(
                "storydata_1001001",
                "misc.unity3d",
                payload=b"corrupt",
            ),
            BundleContentProfile.STORY_ONLY.value,
        )

        # 4) v5 cache entries missing/empty scan_status fail closed to "partial"
        with tempfile.TemporaryDirectory() as td:
            idx_path = Path(td) / "v5_missing_status.json"
            key = BundleContentIndex._key("tok", "a/b.unity3d", manifest_content_md5="a" * 32)
            idx_path.write_text(
                json.dumps(
                    {
                        "format_version": INDEX_FORMAT_VERSION,
                        "bundles": {
                            key: {
                                "hash": "tok",
                                "size": 100,
                                "path": "a/b.unity3d",
                                "name": "b.unity3d",
                                "manifest_content_md5": "a" * 32,
                                "local_sha256": "",
                                "content": {"image_assets": 1},
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            reloaded = BundleContentIndex(idx_path)
            found = reloaded.lookup("tok", 100, "a/b.unity3d", manifest_content_md5="a" * 32)
            self.assertIsNotNone(found)
            assert found is not None
            self.assertEqual(found.scan_status, "partial")

    def test_asset_bundle_and_inventory_unparsed_typetree_atomic_migration_and_v7_cols(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bundle_path = root / "unparsed.unity3d"
            bundle_path.write_bytes(b"fake-bundle")

            # 1) Unparsed MonoBehaviour TypeTree + read_typetree failure + post-4096 invalid UTF-8
            unparsed_mb = _make_fake_object(
                obj_type="MonoBehaviour",
                path_id=10,
                data={"m_Name": "Label", "m_Script": _make_script_ref("UILabel", "")},
                generic_header_only=True,
            )
            broken_tree_mb = _make_fake_object(
                obj_type="MonoBehaviour",
                path_id=11,
                data={"m_Name": "Broken", "m_Script": _make_script_ref("BrokenCtrl", "Elements")},
                typetree=None,
                has_custom_node=True,
            )
            late_bad_utf8 = _make_fake_object(
                obj_type="TextAsset",
                path_id=12,
                data={"m_Name": "late_bad.txt", "m_Script": ("a" * 4500) + "\udc80"},
            )
            bom_json_str_ta = _make_fake_object(
                obj_type="TextAsset",
                path_id=13,
                data={"m_Name": "bom.json", "m_Script": "\ufeff" + json.dumps({"t": JP_HELLO}, ensure_ascii=False)},
            )
            fake_env = SimpleNamespace(objects=[unparsed_mb, broken_tree_mb, late_bad_utf8, bom_json_str_ta])
            bundle = AssetBundle.from_local(bundle_path)
            with mock.patch("src.asset_bundle.UnityPy", SimpleNamespace(load=lambda _p: fake_env)):
                summary, records = bundle.inspect_bundle_details()

            self.assertEqual(summary.unparsed_script_objects, 2)
            self.assertEqual(summary.scan_status, "partial")
            self.assertEqual(records[0].content_parse_status, "unparsed_typetree")
            self.assertEqual(records[1].content_parse_status, "failed")
            self.assertEqual(records[2].content_parse_status, "partial")
            self.assertEqual(records[3].content_parse_status, "")
            self.assertEqual(records[3].japanese_texts[0].source_text, JP_HELLO)

            # 2) index_bundle refuses explicit text_scan_status="complete" on partial/unparsed rows
            inv = AssetInventory(root / "inv.sqlite3")
            inv.index_bundle(
                truth_version=1,
                manifest_name="m",
                raw_path="a/unparsed.unity3d",
                original_name="unparsed.unity3d",
                pool_token="tok",
                expected_size=len(b"fake-bundle"),
                local_path=bundle_path,
                objects=records,
                text_scan_status="complete",
            )
            self.assertFalse(
                inv.has_current_text_scan(
                    truth_version=1,
                    manifest_name="m",
                    raw_path="a/unparsed.unity3d",
                    pool_token="tok",
                    expected_size=len(b"fake-bundle"),
                )
            )

            # 3) find_object_identifier_matches returns all 5 v7 columns
            matches = inv.find_object_identifier_matches(
                [{"value": "bom.json", "role": "asset", "manifest_names": ["m"]}],
                truth_version=1,
            )
            self.assertEqual(len(matches), 1)
            self.assertTrue(
                {
                    "text_scan_status",
                    "text_bounds_profile",
                    "text_truncated",
                    "text_truncation_reason",
                    "payload_kind",
                }.issubset(matches[0].keys())
            )
            self.assertEqual(matches[0]["text_scan_status"], "partial")
            self.assertEqual(matches[0]["payload_kind"], "json")

            # 4) Atomic v6->v7 migration (object_index already exists): failure rolls back cleanly
            v6_db = root / "v6.sqlite3"
            conn = sqlite3.connect(v6_db)
            try:
                conn.executescript(
                    """
                    CREATE TABLE bundles (
                        bundle_id INTEGER PRIMARY KEY,
                        truth_version INTEGER NOT NULL DEFAULT 0,
                        manifest_name TEXT NOT NULL DEFAULT '',
                        raw_path TEXT NOT NULL,
                        original_name TEXT NOT NULL,
                        pool_token TEXT NOT NULL DEFAULT '',
                        manifest_content_md5 TEXT NOT NULL DEFAULT '',
                        expected_size INTEGER NOT NULL DEFAULT 0,
                        actual_size INTEGER NOT NULL DEFAULT 0,
                        local_md5 TEXT NOT NULL DEFAULT '',
                        local_sha256 TEXT NOT NULL DEFAULT '',
                        local_path TEXT NOT NULL,
                        indexed_at TEXT NOT NULL,
                        text_scan_version INTEGER NOT NULL DEFAULT 1,
                        UNIQUE (truth_version, manifest_name, raw_path, pool_token)
                    );
                    CREATE TABLE unity_objects (
                        object_id INTEGER PRIMARY KEY,
                        bundle_id INTEGER NOT NULL,
                        object_index INTEGER NOT NULL,
                        path_id INTEGER NOT NULL,
                        object_type TEXT NOT NULL,
                        object_name TEXT NOT NULL DEFAULT '',
                        container TEXT NOT NULL DEFAULT '',
                        name_error TEXT NOT NULL DEFAULT '',
                        script_name TEXT NOT NULL DEFAULT '',
                        script_namespace TEXT NOT NULL DEFAULT '',
                        script_assembly TEXT NOT NULL DEFAULT '',
                        content_parser TEXT NOT NULL DEFAULT '',
                        content_parse_status TEXT NOT NULL DEFAULT '',
                        content_parse_error TEXT NOT NULL DEFAULT '',
                        UNIQUE (bundle_id, object_index)
                    );
                    CREATE TABLE unity_object_texts (
                        text_id INTEGER PRIMARY KEY,
                        object_id INTEGER NOT NULL,
                        field_path TEXT NOT NULL,
                        source_text TEXT NOT NULL
                    );
                    PRAGMA user_version = 6;
                    """
                )
                conn.commit()
            finally:
                conn.close()

            orig_iter_batches = __import__("src.asset_inventory", fromlist=["AssetInventory"])
            # Force failure at PRAGMA user_version update via sqlite trigger/monkeypatch isn't needed;
            # simulate SQL error during v6->v7 index creation via bad connection wrapper.
            real_connect = AssetInventory._connect

            class _FailingConn:
                def __init__(self, inner):
                    self._inner = inner
                def __enter__(self):
                    self._inner.__enter__()
                    return self
                def __exit__(self, *args):
                    return self._inner.__exit__(*args)
                def execute(self, sql, *args):
                    if "CREATE INDEX IF NOT EXISTS idx_unity_objects_script" in sql:
                        raise sqlite3.OperationalError("simulated migration failure")
                    return self._inner.execute(sql, *args)
                def executemany(self, *args):
                    return self._inner.executemany(*args)
                def close(self):
                    return self._inner.close()

            with mock.patch.object(
                AssetInventory,
                "_connect",
                side_effect=lambda self_inv: _FailingConn(real_connect(self_inv)),
                autospec=True,
            ):
                with self.assertRaises(sqlite3.OperationalError):
                    AssetInventory(v6_db)

            check_conn = sqlite3.connect(v6_db)
            try:
                ver = check_conn.execute("PRAGMA user_version").fetchone()[0]
                b_cols = {r[1] for r in check_conn.execute("PRAGMA table_info(bundles)")}
                o_cols = {r[1] for r in check_conn.execute("PRAGMA table_info(unity_objects)")}
                self.assertEqual(ver, 6)
                self.assertNotIn("text_scan_status", b_cols)
                self.assertNotIn("payload_kind", o_cols)
            finally:
                check_conn.close()

    def test_unity_text_export_limits_max_files_hardlinks_magic_spine_and_budget(self) -> None:
        # 1) UnityExportLimits rejects bool / 0 / negative
        for bad_kwargs in (
            {"max_files": 0},
            {"max_files": True},
            {"max_total_input_bytes": -1},
            {"max_raw_text_bytes_per_bundle": False},
        ):
            with self.assertRaises(ValueError):
                UnityExportLimits(**bad_kwargs)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with self.assertRaises(ValueError):
                export_unity_bundle_texts(root, root / "out", max_objects=0)
            with self.assertRaises(ValueError):
                export_unity_bundle_texts(root, root / "out", max_objects=True)

            # 2) Magic sniffer rejects retail 0004.cdb and Coneshell V2 without UnityPy.load()
            in_magic = root / "magic_in"
            in_magic.mkdir()
            (in_magic / "disguised_v2.unity3d").write_bytes(struct.pack("<I", V2_MAGIC) + b"\x00" * 16)
            (in_magic / "disguised_0004.asset").write_bytes(struct.pack("<I", CDB_0004_MAGIC) + b"\x00" * 16)
            forbidden_cdb = in_magic / "master.cdb"
            forbidden_cdb.write_bytes(struct.pack("<I", V3_MAGIC) + b"\x00" * 16)
            never_load = SimpleNamespace(
                load=mock.Mock(side_effect=AssertionError("UnityPy.load must NOT be called"))
            )
            with mock.patch("src.unity_text_export._get_unitypy", return_value=never_load):
                m_rep = export_unity_bundle_texts(in_magic, root / "magic_out", export_format="csv")
            self.assertEqual(m_rep["exit_code"], 0)
            self.assertEqual(m_rep["skipped_non_unity_reasons"].get("forbidden_magic:coneshell_v2"), 1)
            self.assertEqual(m_rep["skipped_non_unity_reasons"].get("forbidden_magic:cdb_0004"), 1)

            # 3) --report-json with overwrite=True cannot overwrite skipped .cdb under input tree
            with mock.patch("src.unity_text_export._get_unitypy", return_value=never_load):
                collide_rep = export_unity_bundle_texts(
                    in_magic,
                    root / "collide_out",
                    overwrite=True,
                    report_json_path=forbidden_cdb,
                )
            self.assertEqual(collide_rep["outcome"], "failed")
            self.assertEqual(collide_rep["exit_code"], 1)
            self.assertIn("aliases an input source file", collide_rep["message"])

            # 4) max_files processes first N bundles (not 0), hardlinked inputs allowed,
            #    Spine .skel.bytes/.skel skipped cleanly, non-Spine BINARY_OPAQUE -> partial,
            #    BOM JSON str & large ConstText/Subtitle (>65KB/>20KB) work, JP dir sanitized!
            in_dir = root / "bundles_in"
            in_dir.mkdir()
            b1 = in_dir / "01_a.unity3d"
            b2 = in_dir / "02_b.unity3d"
            b3 = in_dir / "03_c.unity3d"
            b1.write_bytes(b"bundle-one")
            try:
                os.link(b1, b2)
            except OSError:
                b2.write_bytes(b"bundle-two")
            b3.write_bytes(b"bundle-three")

            jp_out_dir = root / f"out_{JP_KYOUKA}"
            jp_rep_path = root / f"rep_{JP_HELLO}.json"

            skel_bin = _make_fake_object(
                obj_type="TextAsset",
                path_id=1,
                data={"m_Name": "hero.skel.bytes", "m_Script": b"\x80\x81\x00\xff"},
            )
            skel_json = _make_fake_object(
                obj_type="TextAsset",
                path_id=2,
                data={"m_Name": "hero.skel", "m_Script": json.dumps({"skeleton": {}, "note": JP_HELLO})},
            )
            bom_json = _make_fake_object(
                obj_type="TextAsset",
                path_id=3,
                data={"m_Name": "ui.json", "m_Script": "\ufeff" + json.dumps({"label": JP_KYOUKA}, ensure_ascii=False)},
            )
            big_ct = _make_fake_object(
                obj_type="MonoBehaviour",
                path_id=4,
                data={"m_Name": "ConstText", "m_Script": _make_script_ref("ConstTextScriptableObject", "Elements")},
                typetree={"m_Name": "ConstText", "dataArray": [{"TextId": 1, "TextString": JP_CONST + ("a" * 70_000)}]},
                has_custom_node=True,
            )
            big_sub = _make_fake_object(
                obj_type="MonoBehaviour",
                path_id=5,
                data={"m_Name": "Sub", "m_Script": _make_script_ref("SubtitleData", "Elements")},
                typetree={"m_Name": "Sub", "recordList": [{"startTime": 0.0, "endTime": 1.0, "text": JP_SUB + ("b" * 25_000)}]},
                has_custom_node=True,
            )

            env1 = SimpleNamespace(objects=[skel_bin, skel_json, bom_json, big_ct, big_sub])
            fake_unitypy = SimpleNamespace(load=lambda _p: env1)
            with mock.patch("src.unity_text_export._get_unitypy", return_value=fake_unitypy):
                rep = export_unity_bundle_texts(
                    in_dir,
                    jp_out_dir,
                    export_format="json",
                    report_json_path=jp_rep_path,
                    limits=UnityExportLimits(max_files=2),
                )
            # Processed first 2 bundles (including hardlink!), skipped 3rd with max_files warning
            self.assertEqual(rep["discovered_unity_files"], 2)
            self.assertEqual(rep["processed_bundles"], 2)
            self.assertEqual(rep["outcome"], "partial")
            self.assertEqual(rep["exit_code"], 2)
            self.assertEqual(rep["text_decode_failures"], 0)
            self.assertEqual(rep["category_counts"]["text_asset"], 2)  # only bom_json x 2, NOT skel_json!
            self.assertEqual(rep["category_counts"]["consttext"], 2)
            self.assertEqual(rep["category_counts"]["subtitle"], 2)
            # Zero raw JP characters anywhere in coverage JSON, report JSON, or returned dict
            self.assertNotIn(JP_KYOUKA, json.dumps(rep, ensure_ascii=False))
            self.assertNotIn(JP_HELLO, json.dumps(rep, ensure_ascii=False))
            cov_text = (jp_out_dir / "unity_jp_coverage.json").read_text(encoding="utf-8")
            self.assertNotIn(JP_KYOUKA, cov_text)
            self.assertNotIn(JP_HELLO, cov_text)

            # 5) Non-Spine BINARY_OPAQUE and late UTF-8 failure set partial + text_decode_failures
            opaque_dir = root / "opaque_in"
            opaque_dir.mkdir()
            (opaque_dir / "opaque.unity3d").write_bytes(b"opaque")
            opaque_obj = _make_fake_object(
                obj_type="TextAsset",
                path_id=1,
                data={"m_Name": "blob.bytes", "m_Script": b"\x80\x81\x00\xff"},
            )
            late_bad = _make_fake_object(
                obj_type="TextAsset",
                path_id=2,
                data={"m_Name": "late.txt", "m_Script": ("x" * 4500) + "\udc80"},
            )
            env_opaque = SimpleNamespace(objects=[opaque_obj, late_bad])
            with mock.patch("src.unity_text_export._get_unitypy", return_value=SimpleNamespace(load=lambda _p: env_opaque)):
                op_rep = export_unity_bundle_texts(opaque_dir, root / "opaque_out")
            self.assertEqual(op_rep["outcome"], "partial")
            self.assertEqual(op_rep["text_decode_failures"], 2)
            self.assertEqual(op_rep["bundles"][0]["status"], "partial")

            # Also verify ParserLab counts UnityPy str surrogateescape failures consistently
            with mock.patch("src.parser_lab._get_unitypy", return_value=SimpleNamespace(load=lambda _p: env_opaque, __version__="1.0")):
                lab_op = run_parser_lab(opaque_dir / "opaque.unity3d")
            self.assertEqual(lab_op.text_decode_failures, 2)

            # 6) max_total_input_bytes stops before reading oversized bundle
            budget_dir = root / "budget_in"
            budget_dir.mkdir()
            (budget_dir / "big.unity3d").write_bytes(b"A" * 4096)
            with mock.patch("src.unity_text_export._get_unitypy", return_value=never_load):
                b_rep = export_unity_bundle_texts(
                    budget_dir,
                    root / "budget_out",
                    limits=UnityExportLimits(max_total_input_bytes=128),
                )
            self.assertEqual(b_rep["processed_bundles"], 0)
            self.assertEqual(b_rep["outcome"], "partial")
            self.assertTrue(any("max_total_input_bytes" in w for w in b_rep["run_limit_warnings"]))

            # 7) per-bundle raw TextAsset byte cap triggers partial
            cap_ta = _make_fake_object(
                obj_type="TextAsset",
                path_id=1,
                data={"m_Name": "big.txt", "m_Script": "x" * 512},
            )
            with mock.patch("src.unity_text_export._get_unitypy", return_value=SimpleNamespace(load=lambda _p: SimpleNamespace(objects=[cap_ta]))):
                cap_rep = export_unity_bundle_texts(
                    opaque_dir,
                    root / "cap_out",
                    limits=UnityExportLimits(max_raw_text_bytes_per_bundle=128),
                )
            self.assertEqual(cap_rep["outcome"], "partial")
            self.assertEqual(cap_rep["bundles"][0]["status"], "partial")

    def test_unity_text_export_100pct_load_failure_writer_abort_and_rollback_errors(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            in_dir = root / "fail_in"
            out_dir = root / "fail_out"
            in_dir.mkdir()
            (in_dir / "bad.unity3d").write_bytes(b"corrupt")

            # 1) 100% bundle load failure -> outcome="failed", exit_code=1, no promoted outputs
            failing_unitypy = SimpleNamespace(
                load=mock.Mock(side_effect=RuntimeError("corrupt bundle header"))
            )
            with mock.patch("src.unity_text_export._get_unitypy", return_value=failing_unitypy):
                fail_rep = export_unity_bundle_texts(in_dir, out_dir, export_format="all")
            self.assertEqual(fail_rep["outcome"], "failed")
            self.assertEqual(fail_rep["exit_code"], 1)
            self.assertEqual(fail_rep["processed_bundles"], 0)
            self.assertEqual(fail_rep["failed_bundles"], 1)
            self.assertEqual(fail_rep["outputs"], {})
            self.assertFalse((out_dir / "unity_jp_text.csv").exists())
            self.assertFalse((out_dir / "unity_jp_coverage.json").exists())

            # 2) Writer serialization error in write_entry does NOT write orphaned ",\n" or get swallowed
            writer_target = root / "w.json"
            writers = _StreamingExportWriters({"json": writer_target})
            writers.open()
            try:
                with mock.patch("src.unity_text_export.json.dumps", side_effect=[ "{}", ValueError("bad json") ]):
                    with self.assertRaises(Exception):
                        writers.write_entry({"entry_id": "1"})
                self.assertTrue(writers._json_first)
            finally:
                writers.abort()

            # finalize_staged error aborts staged files and returns failed report
            good_obj = _make_fake_object(
                obj_type="TextAsset",
                path_id=1,
                data={"m_Name": "ok.txt", "m_Script": JP_HELLO},
            )
            ok_unitypy = SimpleNamespace(load=lambda _p: SimpleNamespace(objects=[good_obj]))
            with (
                mock.patch("src.unity_text_export._get_unitypy", return_value=ok_unitypy),
                mock.patch.object(_StreamingExportWriters, "finalize_staged", side_effect=OSError("disk full")),
            ):
                fin_rep = export_unity_bundle_texts(in_dir, root / "fin_out", export_format="csv")
            self.assertEqual(fin_rep["outcome"], "failed")
            self.assertEqual(fin_rep["exit_code"], 1)
            self.assertEqual(list((root / "fin_out").glob("*.stage")), [])

            # 3) Rollback failure is surfaced explicitly instead of claiming "(rolled back)"
            dest_csv = out_dir / "unity_jp_text.csv"
            dest_cov = out_dir / "unity_jp_coverage.json"
            out_dir.mkdir(parents=True, exist_ok=True)
            dest_csv.write_text("old_csv", encoding="utf-8")
            dest_cov.write_text("old_cov", encoding="utf-8")

            real_replace = os.replace
            replace_calls = {"n": 0}

            def _flaky_replace(src, dst):
                replace_calls["n"] += 1
                # First backup (csv -> .bak) succeeds, second promote fails, rollback restore fails
                if str(dst).endswith("unity_jp_text.csv") and ".bak" in str(src):
                    raise OSError("restore blocked")
                return real_replace(src, dst)

            real_promote = __import__("src.unity_text_export", fromlist=["_atomic_promote"])._atomic_promote
            promote_calls = {"n": 0}

            def _fail_second_promote(*args, **kwargs):
                promote_calls["n"] += 1
                if promote_calls["n"] == 2:
                    raise OSError("promote 2 failed")
                return real_promote(*args, **kwargs)

            with (
                mock.patch("src.unity_text_export._get_unitypy", return_value=ok_unitypy),
                mock.patch("src.unity_text_export._atomic_promote", side_effect=_fail_second_promote),
                mock.patch("src.unity_text_export.os.replace", side_effect=_flaky_replace),
            ):
                rb_rep = export_unity_bundle_texts(in_dir, out_dir, export_format="csv", overwrite=True)
            self.assertEqual(rb_rep["outcome"], "failed")
            self.assertEqual(rb_rep["exit_code"], 1)
            self.assertIn("rollback incomplete", rb_rep["message"])

            # 4) _promote_staged_outputs cleans up .bak if initial backup os.replace fails
            stage_f = root / "s.stage"
            dest_f = root / "dest.txt"
            stage_f.write_text("new", encoding="utf-8")
            dest_f.write_text("old", encoding="utf-8")
            with mock.patch("src.unity_text_export.os.replace", side_effect=OSError("backup replace failed")):
                with self.assertRaises(OSError):
                    _promote_staged_outputs(
                        [("data_csv", stage_f, dest_f)],
                        overwrite=True,
                        read_limits=ReadLimits(),
                    )
            self.assertEqual(list(root.glob("*.bak")), [])


if __name__ == "__main__":
    unittest.main()
