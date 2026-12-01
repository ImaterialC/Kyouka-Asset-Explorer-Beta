from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.mdb import MDB
from src.metadata_catalog import MetadataCatalog
from src.master_db_translation import iter_category_translation_entries


class CategoryTranslationExportTests(unittest.TestCase):
    def _open(self, path: Path) -> tuple[MDB, MetadataCatalog]:
        database = MDB(path)
        return database, MetadataCatalog(database)

    def test_category_export_is_not_limited_to_the_250_row_search_window(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "master.db"
            connection = sqlite3.connect(path)
            connection.execute(
                "CREATE TABLE unit_comments "
                "(id INTEGER PRIMARY KEY, unit_id INTEGER, description TEXT)"
            )
            connection.executemany(
                "INSERT INTO unit_comments VALUES (?, ?, ?)",
                ((index, 100101, f"ホーム画面の台詞 {index}") for index in range(1, 276)),
            )
            connection.commit()
            connection.close()
            database, catalog = self._open(path)
            try:
                entries = list(
                    iter_category_translation_entries(
                        catalog, "Homescreen dialogue", batch_size=17
                    )
                )
            finally:
                database.close()

        self.assertEqual(len(entries), 275)
        self.assertTrue(all(item["source_table"] == "unit_comments" for item in entries))
        self.assertEqual(entries[0]["record_key"], "id=1")
        self.assertEqual(entries[-1]["source_text"], "ホーム画面の台詞 275")
        self.assertTrue(all(item["translation"] == "" for item in entries))

    def test_unit_skill_corpus_preserves_unit_slot_and_action_relationships(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "master.db"
            connection = sqlite3.connect(path)
            connection.executescript(
                """
                CREATE TABLE unit_data (
                    unit_id INTEGER PRIMARY KEY, unit_name TEXT, unit_name_jp TEXT
                );
                CREATE TABLE unit_skill_data (
                    unit_id INTEGER PRIMARY KEY, union_burst INTEGER, main_skill_1 INTEGER
                );
                CREATE TABLE skill_data (
                    skill_id INTEGER PRIMARY KEY, name TEXT, name_jp TEXT,
                    description_jp TEXT, action_1 INTEGER, depend_action_1 INTEGER
                );
                CREATE TABLE skill_action (
                    action_id INTEGER PRIMARY KEY, description TEXT, level_up_disp TEXT
                );
                CREATE TABLE unit_skill_data_rf (
                    id INTEGER PRIMARY KEY, skill_id INTEGER, rf_skill_id INTEGER,
                    min_lv INTEGER, max_lv INTEGER
                );
                INSERT INTO unit_data VALUES (100101, 'Hiyori', 'ヒヨリ');
                INSERT INTO unit_skill_data VALUES (100101, 1001001, 1001002);
                INSERT INTO skill_data VALUES
                    (1001001, 'Hiyori Rush', 'ヒヨリラッシュ', '敵に大ダメージ', 100100101, 0),
                    (1001002, 'Hiyori Strike', 'ヒヨリストライク', '敵を攻撃する', 100100201, 0);
                INSERT INTO skill_action VALUES
                    (100100101, '敵単体に物理ダメージ', '物理ダメージ上昇'),
                    (100100201, '敵全体に物理ダメージ', '全体ダメージ上昇');
                """
            )
            connection.commit()
            connection.close()
            database, catalog = self._open(path)
            try:
                entries = list(iter_category_translation_entries(catalog, "Unit skills"))
            finally:
                database.close()

        skill = next(
            item for item in entries
            if item["source_table"] == "skill_data"
            and item["record_key"] == "skill_id=1001001"
            and item["field_path"] == "name_jp"
        )
        self.assertEqual(skill["context"]["linked_unit_slots"][0]["unit_id"], 100101)
        self.assertEqual(skill["context"]["linked_unit_slots"][0]["skill_slot"], "union_burst")
        self.assertIn(100100101, skill["context"]["referenced_action_ids"])

        action = next(
            item for item in entries
            if item["source_table"] == "skill_action"
            and item["record_key"] == "action_id=100100101"
            and item["field_path"] == "description"
        )
        self.assertEqual(action["context"]["linked_skill_ids"], [1001001])
        self.assertEqual(action["context"]["linked_unit_slots"][0]["unit_id"], 100101)
        self.assertEqual(action["context"]["linked_skills"][0]["name"], "Hiyori Rush")

    def test_monster_override_context_requires_an_exact_enemy_parameter_match(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "master.db"
            connection = sqlite3.connect(path)
            connection.executescript(
                """
                CREATE TABLE unit_enemy_data (
                    unit_id INTEGER PRIMARY KEY, unit_name TEXT, comment TEXT
                );
                CREATE TABLE enemy_comment_override (
                    enemy_id INTEGER PRIMARY KEY, comment TEXT
                );
                CREATE TABLE enemy_parameter (
                    enemy_id INTEGER PRIMARY KEY, unit_id INTEGER, name TEXT, level INTEGER
                );
                INSERT INTO unit_enemy_data VALUES (300606, 'Needle Creeper', '針の魔物');
                INSERT INTO enemy_comment_override VALUES
                    (105790401, '特別な説明文'),
                    (105790402, '別の説明文');
                INSERT INTO enemy_parameter VALUES
                    (105790401, 300606, 'Needle Creeper', 42);
                """
            )
            connection.commit()
            connection.close()
            database, catalog = self._open(path)
            try:
                entries = list(
                    iter_category_translation_entries(catalog, "Monster descriptions")
                )
            finally:
                database.close()

        overrides = {
            item["record_key"]: item for item in entries
            if item["source_table"] == "enemy_comment_override"
        }
        matched = overrides["enemy_id=105790401"]["context"]["enemy_parameter_relationship"]
        unmatched = overrides["enemy_id=105790402"]["context"]["enemy_parameter_relationship"]
        self.assertEqual(matched["status"], "matched")
        self.assertEqual(matched["matches"][0]["unit_id"], 300606)
        self.assertEqual(
            matched["join"],
            "enemy_comment_override.enemy_id = enemy_parameter.enemy_id",
        )
        self.assertEqual(unmatched["status"], "no_exact_match")
        self.assertEqual(unmatched["matches"], [])

    def test_monster_overrides_report_no_exact_match_when_lookup_table_exists(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "master.db"
            connection = sqlite3.connect(path)
            connection.executescript(
                """
                CREATE TABLE unit_enemy_data (
                    unit_id INTEGER PRIMARY KEY, unit_name TEXT, comment TEXT
                );
                CREATE TABLE enemy_comment_override (
                    enemy_id INTEGER PRIMARY KEY, comment TEXT
                );
                CREATE TABLE enemy_parameter (
                    enemy_id INTEGER PRIMARY KEY, unit_id INTEGER, name TEXT, level INTEGER
                );
                INSERT INTO enemy_comment_override VALUES (105790499, '対応先が見つからない説明');
                INSERT INTO enemy_parameter VALUES (105790400, 300606, 'Needle Creeper', 42);
                """
            )
            connection.commit()
            connection.close()
            database, catalog = self._open(path)
            try:
                entries = list(
                    iter_category_translation_entries(catalog, "Monster descriptions")
                )
            finally:
                database.close()

        override = next(
            item for item in entries
            if item["source_table"] == "enemy_comment_override"
        )
        relationship = override["context"]["enemy_parameter_relationship"]
        self.assertEqual(relationship["status"], "no_exact_match")
        self.assertEqual(relationship["matches"], [])

    def test_singular_guildhouse_table_alias_is_supported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "master.db"
            connection = sqlite3.connect(path)
            connection.execute(
                "CREATE TABLE room_unit_comment "
                "(voice_id INTEGER, time INTEGER, trigger INTEGER, unit_id INTEGER, description TEXT)"
            )
            connection.execute(
                "INSERT INTO room_unit_comment VALUES (1, 1, 1, 100101, 'おかえりなさい')"
            )
            connection.commit()
            connection.close()
            database, catalog = self._open(path)
            try:
                entries = list(
                    iter_category_translation_entries(catalog, "Guildhouse chibi chirps")
                )
            finally:
                database.close()

        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["source_table"], "room_unit_comment")
        self.assertEqual(entries[0]["source_text"], "おかえりなさい")

    def test_specific_unit_export_explains_the_selection_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "master.db"
            connection = sqlite3.connect(path)
            connection.execute(
                "CREATE TABLE unit_comments "
                "(id INTEGER PRIMARY KEY, unit_id INTEGER, description TEXT)"
            )
            connection.commit()
            connection.close()
            database, catalog = self._open(path)
            try:
                with self.assertRaisesRegex(ValueError, "Choose a Unit"):
                    list(iter_category_translation_entries(catalog, "Specific Unit (ID)"))
            finally:
                database.close()


if __name__ == "__main__":
    unittest.main()
