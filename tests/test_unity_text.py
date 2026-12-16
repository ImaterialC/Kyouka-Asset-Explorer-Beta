from __future__ import annotations

import unittest
from types import SimpleNamespace

from src.unity_text import (
    decode_text_asset_payload,
    extract_japanese_text_fields,
    extract_text_asset_fields,
    has_game_specific_typetree,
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
                        {"type": full_name, "m_Name": full_name, "m_Level": 1},
                        {"m_Name": "m_Script", "m_Level": 1},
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


if __name__ == "__main__":
    unittest.main()
