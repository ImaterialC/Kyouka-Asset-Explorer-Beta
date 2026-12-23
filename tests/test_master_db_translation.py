from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.master_db_translation import iter_category_translation_entries
from src.mdb import MDB
from src.metadata_catalog import MetadataCatalog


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
                ((index, 100101, f"\u30db\u30fc\u30e0\u753b\u9762\u306e\u53f0\u8a5e {index}") for index in range(1, 276)),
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
        self.assertEqual(entries[-1]["source_text"], "\u30db\u30fc\u30e0\u753b\u9762\u306e\u53f0\u8a5e 275")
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
                INSERT INTO unit_data VALUES (100101, 'Hiyori', '\u30d2\u30e8\u30ea');
                INSERT INTO unit_skill_data VALUES (100101, 1001001, 1001002);
                INSERT INTO skill_data VALUES
                    (1001001, 'Hiyori Rush', '\u30d2\u30e8\u30ea\u30e9\u30c3\u30b7\u30e5', '\u6575\u306b\u5927\u30c0\u30e1\u30fc\u30b8', 100100101, 0),
                    (1001002, 'Hiyori Strike', '\u30d2\u30e8\u30ea\u30b9\u30c8\u30e9\u30a4\u30af', '\u6575\u3092\u653b\u6483\u3059\u308b', 100100201, 0);
                INSERT INTO skill_action VALUES
                    (100100101, '\u6575\u5358\u4f53\u306b\u7269\u7406\u30c0\u30e1\u30fc\u30b8', '\u7269\u7406\u30c0\u30e1\u30fc\u30b8\u4e0a\u6607'),
                    (100100201, '\u6575\u5168\u4f53\u306b\u7269\u7406\u30c0\u30e1\u30fc\u30b8', '\u5168\u4f53\u30c0\u30e1\u30fc\u30b8\u4e0a\u6607');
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
                INSERT INTO unit_enemy_data VALUES (300606, 'Needle Creeper', '\u91dd\u306e\u9b54\u7269');
                INSERT INTO enemy_comment_override VALUES
                    (105790401, '\u7279\u5225\u306a\u8aac\u660e\u6587'),
                    (105790402, '\u5225\u306e\u8aac\u660e\u6587');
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
                INSERT INTO enemy_comment_override VALUES (105790499, '\u5bfe\u5fdc\u5148\u304c\u898b\u3064\u304b\u3089\u306a\u3044\u8aac\u660e');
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

    def test_monster_override_context_aliases_enemy_parameter_name_jp_when_name_absent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "master_derived.db"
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
                    enemy_id INTEGER PRIMARY KEY, name_jp TEXT
                );
                """
            )
            connection.execute(
                "INSERT INTO enemy_comment_override VALUES (?, ?)",
                (105790401, "\u7279\u5225\u306a\u8aac\u660e\u6587"),
            )
            connection.execute(
                "INSERT INTO enemy_parameter VALUES (?, ?)",
                (105790401, "\u91dd\u306e\u9b54\u7269"),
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
            item for item in entries if item["source_table"] == "enemy_comment_override"
        )
        rel = override["context"]["enemy_parameter_relationship"]
        self.assertEqual(rel["status"], "matched")
        self.assertEqual(rel["matches"], [{"enemy_id": 105790401, "name": "\u91dd\u306e\u9b54\u7269"}])

    def test_monster_override_context_prefers_legacy_name_when_both_name_and_name_jp_exist(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "master_legacy.db"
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
                    enemy_id INTEGER PRIMARY KEY, unit_id INTEGER, name TEXT, name_jp TEXT, level INTEGER
                );
                """
            )
            connection.execute(
                "INSERT INTO enemy_comment_override VALUES (?, ?)",
                (105790401, "\u7279\u5225\u306a\u8aac\u660e\u6587"),
            )
            connection.execute(
                "INSERT INTO enemy_parameter VALUES (?, ?, ?, ?, ?)",
                (105790401, 300606, "Needle Creeper", "\u91dd\u306e\u9b54\u7269", 42),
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
            item for item in entries if item["source_table"] == "enemy_comment_override"
        )
        rel = override["context"]["enemy_parameter_relationship"]
        self.assertEqual(rel["status"], "matched")
        self.assertEqual(
            rel["matches"],
            [{"enemy_id": 105790401, "unit_id": 300606, "name": "Needle Creeper", "level": 42}],
        )

    def test_singular_guildhouse_table_alias_is_supported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "master.db"
            connection = sqlite3.connect(path)
            connection.execute(
                "CREATE TABLE room_unit_comment "
                "(voice_id INTEGER, time INTEGER, trigger INTEGER, unit_id INTEGER, description TEXT)"
            )
            connection.execute(
                "INSERT INTO room_unit_comment VALUES (1, 1, 1, 100101, '\u304a\u304b\u3048\u308a\u306a\u3055\u3044')"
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
        self.assertEqual(entries[0]["source_text"], "\u304a\u304b\u3048\u308a\u306a\u3055\u3044")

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
