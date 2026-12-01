from __future__ import annotations

import unittest
from types import SimpleNamespace

from src.translation_export import (
    build_translation_context,
    build_translation_entry,
    contains_japanese_text,
    extract_translation_entries,
)


class TranslationExportTests(unittest.TestCase):
    def test_japanese_text_detection_covers_kana_kanji_and_half_width_katakana(self) -> None:
        self.assertTrue(contains_japanese_text("ヒヨリのスキル"))
        self.assertTrue(contains_japanese_text("物理ダメージ"))
        self.assertTrue(contains_japanese_text("ｶﾀｶﾅ"))
        self.assertFalse(contains_japanese_text("Physical damage"))
        self.assertFalse(contains_japanese_text(""))

    def test_translation_entry_id_is_stable_for_the_same_source_cell(self) -> None:
        first = build_translation_entry(
            source_table="unit_comments",
            record_key="id=1001001",
            field_path="description",
            source_text="こんにちは",
        )
        second = build_translation_entry(
            source_table="unit_comments",
            record_key="id=1001001",
            field_path="description",
            source_text="こんにちは",
        )

        self.assertEqual(first["entry_id"], second["entry_id"])
        self.assertEqual(first["translation"], "")
        self.assertEqual(first["source_language"], "ja")

    def test_translation_context_keeps_ids_and_english_labels_only(self) -> None:
        context = build_translation_context(
            {
                "unit_id": 100101,
                "skill_id": 1001001,
                "description": "Deals physical damage",
                "description_jp": "物理ダメージ",
                "internal_cache_index": 42,
                "name_jp": "ヒヨリ",
                "quest_name_en": "Start Quest",
            },
            excluded_fields={"description_jp", "name_jp"},
        )

        self.assertEqual(
            context,
            {
                "unit_id": 100101,
                "skill_id": 1001001,
                "description": "Deals physical damage",
                "quest_name_en": "Start Quest",
            },
        )

    def test_search_results_are_flattened_to_original_japanese_fields(self) -> None:
        result = SimpleNamespace(
            table_name="unit_skill_data → skill_data → skill_action",
            key="unit_id=100101; slot=union_burst; skill_id=1001001",
            title="Hiyori · Union Burst",
            values={
                "unit_data": {
                    "unit_id": 100101,
                    "unit_name": "Hiyori",
                    "unit_name_jp": "ヒヨリ",
                },
                "active_skill_data": {
                    "skill_id": 1001001,
                    "name": "Hiyori Rush",
                    "name_jp": "ヒヨリラッシュ",
                    "description_jp": "目の前の敵に物理大ダメージを与える。",
                },
                "skill_action_records": [
                    {
                        "action_id": 100100101,
                        "description": "敵単体に{0}の物理ダメージ",
                    }
                ],
            },
            derived={
                "Skill description (JP)": "目の前の敵に物理大ダメージを与える。",
            },
        )

        entries = extract_translation_entries([result])

        self.assertEqual(
            {item["field_path"] for item in entries},
            {"unit_name_jp", "name_jp", "description_jp", "description"},
        )
        source_tables = {
            item["field_path"]: item["source_table"] for item in entries
        }
        self.assertEqual(
            source_tables,
            {
                "unit_name_jp": "unit_data",
                "name_jp": "skill_data",
                "description_jp": "skill_data",
                "description": "skill_action",
            },
        )
        source_keys = {
            item["field_path"]: item["record_key"] for item in entries
        }
        self.assertEqual(
            source_keys,
            {
                "unit_name_jp": "unit_id=100101",
                "name_jp": "skill_id=1001001",
                "description_jp": "skill_id=1001001",
                "description": "action_id=100100101",
            },
        )
        self.assertTrue(
            all(
                item["context"]["metadata_search_table"] == result.table_name
                for item in entries
            )
        )
        action = next(
            item for item in entries if item["source_table"] == "skill_action"
        )
        self.assertEqual(
            action["context"]["metadata_search_field_path"],
            "skill_action_records[0].description",
        )
        self.assertEqual(
            action["context"]["metadata_search_record_key"], result.key
        )
        self.assertTrue(
            all(item["record_key"] == result.key for item in entries)
        )
        self.assertTrue(
            all(item["translation"] == "" for item in entries)
        )
        self.assertFalse(
            any(item["field_path"] == "derived.Skill description (JP)" for item in entries)
        )
        action = next(
            item for item in entries
            if item["field_path"] == "skill_action_records[0].description"
        )
        self.assertEqual(action["context"]["action_id"], 100100101)
        self.assertEqual(action["source_text"], "敵単体に{0}の物理ダメージ")


if __name__ == "__main__":
    unittest.main()
