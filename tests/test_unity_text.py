from __future__ import annotations

import unittest
from types import SimpleNamespace

from src.unity_text import (
    TypeTreeAlignmentError,
    decode_text_asset_payload,
    extract_japanese_text_fields,
    extract_text_asset_fields,
    has_game_specific_typetree,
    read_monobehaviour_header_safe,
    read_monobehaviour_typetree_checked,
    read_monoscript_metadata,
)


class UnityTextExtractionTests(unittest.TestCase):
    def test_extracts_nested_japanese_strings_with_stable_field_paths(self) -> None:
        tree = {
            "m_Name": "labels",
            "m_Data": {
                "entries": [
                    {"text": "こんにちは", "english": "Hello"},
                    {"text": "物理ダメージ"},
                ],
                "description": "ヒヨリのスキル",
                "numbers": [1, 2, 3],
                "binary": b"not text",
            },
        }

        fields = extract_japanese_text_fields(tree)

        self.assertEqual(
            [(item.field_path, item.source_text) for item in fields],
            [
                ("m_Data.entries[0].text", "こんにちは"),
                ("m_Data.entries[1].text", "物理ダメージ"),
                ("m_Data.description", "ヒヨリのスキル"),
            ],
        )

    def test_extracts_textasset_payload_without_guessing_binary_encodings(self) -> None:
        self.assertEqual(
            decode_text_asset_payload("タイトル"),
            "タイトル",
        )
        self.assertEqual(
            decode_text_asset_payload("タイトル".encode("utf-8")),
            "タイトル",
        )
        self.assertEqual(decode_text_asset_payload(b"\xff\xfe\x00"), None)
        self.assertIsNone(decode_text_asset_payload({"script": "こんにちは"}))

    def test_json_textasset_payload_is_flattened_to_individual_field_paths(self) -> None:
        payload = (
            '{"labels":[{"text":"\\u30d2\\u30e8\\u30ea"},{"text":"物理ダメージ"}],'
            '"description":"こんにちは"}'
        ).encode("utf-8")

        fields = extract_text_asset_fields(payload)

        self.assertEqual(
            [(item.field_path, item.source_text) for item in fields],
            [
                ("m_Script.labels[0].text", "ヒヨリ"),
                ("m_Script.labels[1].text", "物理ダメージ"),
                ("m_Script.description", "こんにちは"),
            ],
        )

    def test_non_json_textasset_payload_remains_a_single_source_field(self) -> None:
        fields = extract_text_asset_fields("ボタンを押してください".encode("utf-8"))
        self.assertEqual(
            [(item.field_path, item.source_text) for item in fields],
            [("m_Script", "ボタンを押してください")],
        )

    def test_extraction_limits_depth_nodes_fields_and_text_length(self) -> None:
        tree = {
            "first": "一番",
            "second": "二番",
            "deep": {"level": {"too_deep": "深い"}},
            "long": "長い" * 100,
        }

        fields = extract_japanese_text_fields(
            tree,
            max_depth=1,
            max_fields=1,
            max_text_length=20,
        )

        self.assertEqual(len(fields), 1)
        self.assertEqual(fields[0].source_text, "一番")

    def test_reads_monoscript_class_namespace_and_assembly(self) -> None:
        script = SimpleNamespace(
            m_ClassName="UnitSkillLabel",
            m_Namespace="Game.Localization",
            m_AssemblyName="Assembly-CSharp",
        )
        pointer = SimpleNamespace(read=lambda: script)
        data = SimpleNamespace(m_Script=pointer)

        self.assertEqual(
            read_monoscript_metadata(data),
            ("UnitSkillLabel", "Game.Localization", "Assembly-CSharp"),
        )

    def test_game_specific_typetree_detection_rejects_generic_headers(self) -> None:
        generic = SimpleNamespace(serialized_type=SimpleNamespace(node=None))
        self.assertFalse(
            has_game_specific_typetree(
                generic,
                SimpleNamespace(typetree_generator=None),
                script_name="UnitSkillLabel",
                script_assembly="Assembly-CSharp",
            )
        )

        serialized = SimpleNamespace(
            serialized_type=SimpleNamespace(node=[{"type": "UnitSkillLabel"}])
        )
        self.assertTrue(
            has_game_specific_typetree(
                serialized,
                SimpleNamespace(),
                script_name="UnitSkillLabel",
                script_assembly="Assembly-CSharp",
            )
        )

        class Generator:
            def get_nodes_up(self, assembly: str, full_name: str):
                return (
                    [
                        {"type": full_name, "m_Name": "Base", "m_Level": 0},
                        {"m_Name": "m_Script", "m_Level": 1},
                        {"m_Name": "mText", "m_Level": 1},
                    ]
                    if assembly == "Assembly-CSharp"
                    else None
                )

        generated = SimpleNamespace(serialized_type=SimpleNamespace(node=None))
        self.assertTrue(
            has_game_specific_typetree(
                generated,
                SimpleNamespace(typetree_generator=Generator()),
                script_name="UnitSkillLabel",
                script_namespace="Game.Localization",
                script_assembly="Assembly-CSharp",
            )
        )

    def test_missing_or_unresolvable_script_reference_is_non_fatal(self) -> None:
        self.assertEqual(read_monoscript_metadata(SimpleNamespace()), ("", "", ""))

        def fail():
            raise RuntimeError("script pointer is unavailable")

        self.assertEqual(
            read_monoscript_metadata(SimpleNamespace(m_Script=SimpleNamespace(read=fail))),
            ("", "", ""),
        )

    def test_read_monobehaviour_header_safe_prefers_parse_monobehaviour_head_with_truthy_generic_nodes(self) -> None:
        calls: list[str] = []
        head_data = SimpleNamespace(m_Name="HeadOnly")
        obj = SimpleNamespace(
            serialized_type=SimpleNamespace(
                node=[
                    {"m_Level": 0, "m_Type": "MonoBehaviour", "m_Name": "Base"},
                    {"m_Level": 1, "m_Type": "PPtr<MonoScript>", "m_Name": "m_Script"},
                ]
            ),
            parse_monobehaviour_head=lambda: (calls.append("head") or head_data),
            read=lambda check_read=False: (calls.append("read") or SimpleNamespace(m_Name="FullRead")),
        )
        self.assertIs(read_monobehaviour_header_safe(obj), head_data)
        self.assertEqual(calls, ["head"])

        # Legacy fallback without parse_monobehaviour_head clears env.typetree_generator temporarily
        fake_env = SimpleNamespace(typetree_generator="active-gen")
        observed_during_read: list[object] = []

        def legacy_read(check_read: bool = False):
            observed_during_read.append((check_read, fake_env.typetree_generator))
            return head_data

        legacy_obj = SimpleNamespace(
            assets_file=SimpleNamespace(environment=fake_env),
            serialized_type=SimpleNamespace(node=None),
            read=legacy_read,
        )
        self.assertIs(read_monobehaviour_header_safe(legacy_obj), head_data)
        self.assertEqual(observed_during_read, [(False, None)])
        self.assertEqual(fake_env.typetree_generator, "active-gen")

    def test_parse_as_dict_uses_node_kwarg_and_fails_closed_without_silent_retry(self) -> None:
        nodes = [
            {"m_Level": 0, "m_Type": "MonoBehaviour", "m_Name": "Base"},
            {"m_Level": 1, "m_Type": "PPtr<GameObject>", "m_Name": "m_GameObject"},
            {"m_Level": 1, "m_Type": "UInt8", "m_Name": "m_Enabled"},
            {"m_Level": 1, "m_Type": "PPtr<MonoScript>", "m_Name": "m_Script"},
            {"m_Level": 1, "m_Type": "string", "m_Name": "m_Name"},
            {"m_Level": 1, "m_Type": "string", "m_Name": "mText"},
        ]
        env = SimpleNamespace(
            typetree_generator=SimpleNamespace(get_nodes_up=lambda _a, _f: nodes)
        )
        base_data = SimpleNamespace(
            m_GameObject=SimpleNamespace(m_FileID=0, m_PathID=10),
            m_Script=SimpleNamespace(m_FileID=0, m_PathID=99),
            m_Name="Lbl",
        )
        seen_calls: list[tuple[object, bool]] = []

        class DictOnlyReader:
            serialized_type = SimpleNamespace(node=None)

            def parse_as_dict(self, node=None, check_read: bool = True):
                seen_calls.append((node, check_read))
                return {
                    "m_GameObject": {"m_FileID": 0, "m_PathID": 10},
                    "m_Enabled": 1,
                    "m_Script": {"m_FileID": 0, "m_PathID": 99},
                    "m_Name": "Lbl",
                    "mText": "\u30c6\u30b9\u30c8",
                }

        tree = read_monobehaviour_typetree_checked(
            DictOnlyReader(),
            env,
            base_data=base_data,
            script_name="UILabel",
            script_assembly="Assembly-CSharp.dll",
        )
        self.assertEqual(tree["mText"], "\u30c6\u30b9\u30c8")
        self.assertEqual(seen_calls, [(nodes, True)])

        # A broken reader without check_read/node must fail closed instead of dropping args
        broken_calls: list[str] = []

        class NoCheckReadReader:
            serialized_type = SimpleNamespace(node=None)

            def read_typetree(self):
                broken_calls.append("called")
                return {}

        with self.assertRaises(TypeError):
            read_monobehaviour_typetree_checked(
                NoCheckReadReader(),
                env,
                base_data=base_data,
                script_name="UILabel",
                script_assembly="Assembly-CSharp.dll",
            )
        self.assertEqual(broken_calls, [])

    def test_unitypy_binary_typetree_roundtrip_and_misaligned_header_rejection(self) -> None:
        from UnityPy.helpers import TypeTreeHelper
        from UnityPy.helpers.TypeTreeNode import TypeTreeNode
        from UnityPy.streams import EndianBinaryReader, EndianBinaryWriter

        from src.typetree_provider import JsonTypeTreeGenerator

        raw_defs = {
            ("assembly-csharp.dll", "Elements.CustomUILabel"): (
                {"m_Level": 0, "m_Type": "MonoBehaviour", "m_Name": "Base", "m_ByteSize": 0, "m_Version": 0},
                {"m_Level": 1, "m_Type": "PPtr<GameObject>", "m_Name": "m_GameObject", "m_ByteSize": 0, "m_Version": 0},
                {"m_Level": 2, "m_Type": "int", "m_Name": "m_FileID", "m_ByteSize": 4, "m_Version": 0},
                {"m_Level": 2, "m_Type": "SInt64", "m_Name": "m_PathID", "m_ByteSize": 8, "m_Version": 0},
                {"m_Level": 1, "m_Type": "UInt8", "m_Name": "m_Enabled", "m_ByteSize": 1, "m_Version": 0, "m_MetaFlag": 0x4000},
                {"m_Level": 1, "m_Type": "PPtr<MonoScript>", "m_Name": "m_Script", "m_ByteSize": 0, "m_Version": 0},
                {"m_Level": 2, "m_Type": "int", "m_Name": "m_FileID", "m_ByteSize": 4, "m_Version": 0},
                {"m_Level": 2, "m_Type": "SInt64", "m_Name": "m_PathID", "m_ByteSize": 8, "m_Version": 0},
                {"m_Level": 1, "m_Type": "string", "m_Name": "m_Name", "m_ByteSize": 0, "m_Version": 0, "m_MetaFlag": 0x4000},
                {"m_Level": 2, "m_Type": "Array", "m_Name": "Array", "m_ByteSize": 0, "m_Version": 0, "m_MetaFlag": 0x4000},
                {"m_Level": 3, "m_Type": "int", "m_Name": "size", "m_ByteSize": 4, "m_Version": 0},
                {"m_Level": 3, "m_Type": "char", "m_Name": "data", "m_ByteSize": 1, "m_Version": 0},
                {"m_Level": 1, "m_Type": "string", "m_Name": "mText", "m_ByteSize": 0, "m_Version": 0, "m_MetaFlag": 0x4000},
                {"m_Level": 2, "m_Type": "Array", "m_Name": "Array", "m_ByteSize": 0, "m_Version": 0, "m_MetaFlag": 0x4000},
                {"m_Level": 3, "m_Type": "int", "m_Name": "size", "m_ByteSize": 4, "m_Version": 0},
                {"m_Level": 3, "m_Type": "char", "m_Name": "data", "m_ByteSize": 1, "m_Version": 0},
            )
        }
        gen = JsonTypeTreeGenerator(raw_defs)
        node_tree = gen.get_nodes_up("Assembly-CSharp.dll", "Elements.CustomUILabel")
        self.assertIsInstance(node_tree, TypeTreeNode)

        writer = EndianBinaryWriter()
        payload = {
            "m_GameObject": {"m_FileID": 0, "m_PathID": 10},
            "m_Enabled": 1,
            "m_Script": {"m_FileID": 0, "m_PathID": 99},
            "m_Name": "Lbl",
            "mText": "\u30c6\u30b9\u30c8",
        }
        TypeTreeHelper.write_typetree(payload, node_tree, writer)
        raw_bytes = writer.bytes

        class BinaryObj:
            serialized_type = SimpleNamespace(node=None)

            def read_typetree(self, nodes=None, wrap: bool = False, check_read: bool = True):
                reader = EndianBinaryReader(raw_bytes)
                return TypeTreeHelper.read_typetree(
                    nodes,
                    reader,
                    as_dict=not wrap,
                    byte_size=len(raw_bytes),
                    check_read=check_read,
                )

        env = SimpleNamespace(typetree_generator=gen)
        good_base = SimpleNamespace(
            m_GameObject=SimpleNamespace(m_FileID=0, m_PathID=10),
            m_Script=SimpleNamespace(m_FileID=0, m_PathID=99),
            m_Name="Lbl",
        )
        parsed = read_monobehaviour_typetree_checked(
            BinaryObj(),
            env,
            base_data=good_base,
            script_name="CustomUILabel",
            script_namespace="Elements",
            script_assembly="Assembly-CSharp.dll",
        )
        self.assertEqual(parsed["mText"], "\u30c6\u30b9\u30c8")

        bad_name_base = SimpleNamespace(
            m_GameObject=SimpleNamespace(m_FileID=0, m_PathID=10),
            m_Script=SimpleNamespace(m_FileID=0, m_PathID=99),
            m_Name="WrongName",
        )
        with self.assertRaises(TypeTreeAlignmentError):
            read_monobehaviour_typetree_checked(
                BinaryObj(),
                env,
                base_data=bad_name_base,
                script_name="CustomUILabel",
                script_namespace="Elements",
                script_assembly="Assembly-CSharp.dll",
            )


if __name__ == "__main__":
    unittest.main()
