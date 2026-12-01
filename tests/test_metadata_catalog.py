from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.mdb import MDB
from src.metadata_catalog import MetadataCatalog


def create_metadata_db(path: Path, *, singular_room_table: bool = False) -> None:
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE unit_comments "
            "(id INTEGER PRIMARY KEY, unit_id INTEGER, description TEXT)"
        )
        conn.execute(
            "CREATE TABLE skill_data "
            "(skill_id INTEGER PRIMARY KEY, name TEXT, description TEXT)"
        )
        conn.execute(
            "CREATE TABLE skill_action (action_id INTEGER PRIMARY KEY, description TEXT)"
        )
        room_table = "room_unit_comment" if singular_room_table else "room_unit_comments"
        conn.execute(
            f'CREATE TABLE "{room_table}" '
            "(voice_id INTEGER, time INTEGER, trigger INTEGER, unit_id INTEGER, "
            "description TEXT, PRIMARY KEY (voice_id, time, trigger, unit_id))"
        )
        conn.execute(
            "CREATE TABLE unit_enemy_data "
            "(unit_id INTEGER PRIMARY KEY, unit_name TEXT, prefab_id INTEGER, motion_type INTEGER, comment TEXT)"
        )
        for table_name in (
            "story_detail",
            "event_story_detail",
            "seven_story_data",
            "dear_story_detail",
            "tower_story_detail",
        ):
            conn.execute(
                f'CREATE TABLE "{table_name}" '
                "(story_id INTEGER PRIMARY KEY, title TEXT, sub_title TEXT, start_time TEXT, end_time TEXT)"
            )
        conn.execute(
            "CREATE TABLE caravan_navi_comment "
            "(comment_id INTEGER PRIMARY KEY, character_name TEXT, description TEXT)"
        )
        conn.execute(
            "CREATE TABLE event_navi_comment "
            "(comment_id INTEGER PRIMARY KEY, event_id INTEGER, character_name TEXT, description TEXT)"
        )
        conn.execute(
            "CREATE TABLE seven_navi_comment "
            "(comment_id INTEGER PRIMARY KEY, event_id INTEGER, character_name TEXT, description TEXT)"
        )
        conn.execute(
            "CREATE TABLE enemy_comment_override (enemy_id INTEGER PRIMARY KEY, comment TEXT)"
        )
        conn.execute(
            "CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, unit_name TEXT, comment TEXT)"
        )
        conn.execute(
            "CREATE TABLE login_bonus_message_data (id INTEGER PRIMARY KEY, message TEXT)"
        )
        conn.execute(
            "CREATE TABLE hatsune_diary_script (id INTEGER PRIMARY KEY, diary_text TEXT)"
        )
        conn.execute(
            "CREATE TABLE navi_comment (comment_id INTEGER PRIMARY KEY, description TEXT)"
        )
        conn.execute(
            "CREATE TABLE voice_group "
            "(group_id INTEGER PRIMARY KEY, group_id_comment TEXT)"
        )
        conn.execute(
            "CREATE TABLE voice_group_chara "
            "(group_unit_id INTEGER PRIMARY KEY, group_unit_id_comment TEXT)"
        )
        conn.execute(
            "CREATE TABLE future_numeric_line_table (line_id INTEGER, comment_id INTEGER)"
        )
        conn.execute(
            "INSERT INTO unit_comments VALUES "
            "(1001001, 100101, 'Homescreen greeting: welcome back')"
        )
        conn.execute(
            "INSERT INTO skill_data VALUES "
            "(100101, 'Princess Strike', 'A focused physical attack')"
        )
        conn.execute(
            "INSERT INTO skill_action VALUES (900001, 'Physical damage increase')"
        )
        conn.execute(
            f'INSERT INTO "{room_table}" VALUES '
            "(1, 1, 1, 100101, 'Guildhouse chibi chirp sample')"
        )
        conn.execute(
            "INSERT INTO unit_enemy_data VALUES "
            "(200100, 'Monkey King', 200100, 0, '[Physical] A fiendish monkey attacks from afar')"
        )
        conn.execute(
            "INSERT INTO story_detail VALUES "
            "(1058001, 'Pecorine Episode 1', 'A character story', '', '')"
        )
        conn.execute(
            "INSERT INTO event_story_detail VALUES "
            "(5001001, 'Old event episode', 'Before seven-alpha', '', '')"
        )
        conn.execute(
            "INSERT INTO seven_story_data VALUES "
            "(5203052, 'Seven-year event episode', 'After seven-alpha', '', '')"
        )
        conn.execute(
            "INSERT INTO dear_story_detail VALUES "
            "(6001001, 'Dear story episode', 'Intimacy', '', '')"
        )
        conn.execute(
            "INSERT INTO tower_story_detail VALUES "
            "(7001001, 'Luna Tower episode', 'Chapter one', '', '')"
        )
        conn.execute(
            "INSERT INTO caravan_navi_comment VALUES "
            "(10001, 'Croce', 'Caravan shop greeting')"
        )
        conn.execute(
            "INSERT INTO event_navi_comment VALUES "
            "(10002, 10038, 'Karin', 'Event mission comment')"
        )
        conn.execute(
            "INSERT INTO seven_navi_comment VALUES "
            "(10003, 10039, 'Karin', 'Seven-year event mission comment')"
        )
        conn.execute(
            "INSERT INTO enemy_comment_override VALUES "
            "(200101, 'Override monster comment')"
        )
        conn.execute(
            "INSERT INTO unit_data VALUES "
            "(100101, 'Hiyori', 'Unit flavor comment')"
        )
        conn.execute(
            "INSERT INTO login_bonus_message_data VALUES "
            "(1, 'Daily login message sample')"
        )
        conn.execute(
            "INSERT INTO hatsune_diary_script VALUES "
            "(1, 'Diary script sample')"
        )
        conn.execute(
            "INSERT INTO navi_comment VALUES "
            "(10004, 'Generic navigation comment')"
        )
        conn.execute("INSERT INTO voice_group VALUES (20001, 'Twinkle Wish')")
        conn.execute(
            "INSERT INTO voice_group_chara VALUES "
            "(100101001, 'Twinkle Wish (Hiyori)')"
        )
        conn.execute("CREATE TABLE arbitrary_extra_table (id INTEGER, payload TEXT)")
        conn.execute(
            "CREATE TABLE future_dialogue_source "
            "(id INTEGER PRIMARY KEY, comment_text TEXT, locale TEXT)"
        )
        conn.execute(
            "INSERT INTO future_dialogue_source VALUES "
            "(1, 'Unlisted narrative phrase', 'ja-JP')"
        )
        conn.execute(
            "INSERT INTO future_dialogue_source VALUES (2, '   ', 'en-US')"
        )
        conn.commit()


class MetadataCatalogTests(unittest.TestCase):
    def test_searches_homescreen_dialogue_by_text_and_returns_full_row(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                catalog = MetadataCatalog(db)
                results = catalog.search("welcome back", category="Homescreen dialogue")

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].table_name, "unit_comments")
            self.assertEqual(results[0].values["unit_id"], 100101)
            self.assertIn("Homescreen greeting", results[0].values["description"])
            self.assertEqual(results[0].key, "id=1001001")

    def test_searches_monster_description_from_comment_column(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                results = MetadataCatalog(db).search(
                    "fiendish monkey", category="Monster descriptions"
                )

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].table_name, "unit_enemy_data")
            self.assertIn("[Physical]", results[0].preview)

    def test_monster_description_search_includes_enemy_comment_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                results = MetadataCatalog(db).search(
                    "Override monster comment", category="Monster descriptions"
                )

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].table_name, "enemy_comment_override")
            self.assertEqual(results[0].values["enemy_id"], 200101)

    def test_searches_skill_action_by_its_action_id(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                results = MetadataCatalog(db).search(
                    "900001", category="Unit skills"
                )

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].table_name, "skill_action")
            self.assertEqual(results[0].key, "action_id=900001")

    def test_searches_voice_group_labels_by_name_and_primary_key(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                results = MetadataCatalog(db).search(
                    "Twinkle Wish", category="Voice group labels"
                )

            self.assertEqual(len(results), 2)
            self.assertEqual(
                {result.table_name for result in results},
                {"voice_group", "voice_group_chara"},
            )
            character = next(
                result for result in results
                if result.table_name == "voice_group_chara"
            )
            self.assertEqual(character.key, "group_unit_id=100101001")
            self.assertEqual(character.title, "Twinkle Wish (Hiyori)")

    def test_character_story_id_layout_is_verified_and_resolves_hiyori(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with sqlite3.connect(path) as conn:
                conn.execute(
                    "ALTER TABLE story_detail ADD COLUMN story_group_id INTEGER DEFAULT 0"
                )
                conn.execute(
                    "ALTER TABLE story_detail ADD COLUMN love_level INTEGER DEFAULT 0"
                )
                conn.execute(
                    "ALTER TABLE story_detail ADD COLUMN requirement_id INTEGER DEFAULT 0"
                )
                conn.execute(
                    "ALTER TABLE story_detail ADD COLUMN pre_story_id INTEGER DEFAULT 0"
                )
                conn.execute(
                    "UPDATE story_detail SET story_id=1001012, title='ヒヨリ 第12話', "
                    "sub_title='ドキドキがくれるパワー', story_group_id=1001, "
                    "love_level=12, requirement_id=100101, pre_story_id=1001011"
                )
                conn.execute(
                    "ALTER TABLE unit_data ADD COLUMN unit_name_jp TEXT"
                )
                conn.execute(
                    "UPDATE unit_data SET unit_name_jp='ヒヨリ' WHERE unit_id=100101"
                )
                conn.execute(
                    "CREATE TABLE chara_story_status "
                    "(story_id INTEGER PRIMARY KEY, chara_id_1 INTEGER, unlock_story_name TEXT)"
                )
                conn.execute(
                    "INSERT INTO chara_story_status VALUES "
                    "(1001012, 1001, 'ヒヨリのエピソード第12話')"
                )
                conn.commit()

            with _database_context(path) as db:
                results = MetadataCatalog(db).search(
                    "1001012", category="Story metadata"
                )

            self.assertEqual(len(results), 1)
            result = results[0]
            self.assertEqual(result.values["story_group_id"], 1001)
            self.assertEqual(result.values["love_level"], 12)
            self.assertEqual(
                result.derived["Story category"], "Character story"
            )
            self.assertEqual(
                result.derived["Verified ID layout"], "1 | 001 | 012"
            )
            self.assertEqual(
                result.derived["Requirement / character Unit ID"], 100101
            )
            self.assertEqual(
                result.derived["Character resolved from unit_data"],
                "Hiyori / ヒヨリ",
            )
            self.assertEqual(
                result.derived["Character group ID (chara_id_1)"], 1001
            )
            self.assertEqual(
                result.derived["Unlock story name"], "ヒヨリのエピソード第12話"
            )
            self.assertEqual(result.derived["Previous Story ID"], 1001011)

    def test_story_id_prefix_selects_expected_story_source_tables(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                catalog = MetadataCatalog(db)
                character = catalog.search("1058001", category="Story metadata")
                event = catalog.search("5203052", category="Story metadata")

            self.assertEqual(character[0].table_name, "story_detail")
            self.assertEqual(event[0].table_name, "seven_story_data")
            self.assertEqual(
                MetadataCatalog.story_id_type("1058001"), "Character story"
            )
            self.assertEqual(
                MetadataCatalog.story_id_type("5203052"), "Event story"
            )
            self.assertEqual(
                MetadataCatalog.story_id_type("6001001"), "Dear / intimacy story"
            )
            self.assertEqual(
                MetadataCatalog.story_id_type("7001001"), "Luna Tower story"
            )

    def test_searches_guildhouse_caravan_and_event_navigation_comments(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                catalog = MetadataCatalog(db)
                guildhouse = catalog.search(
                    "chibi chirp", category="Guildhouse chibi chirps"
                )
                caravan = catalog.search(
                    "Caravan shop", category="Caravan / event navigation comments"
                )
                event = catalog.search(
                    "Event mission", category="Caravan / event navigation comments"
                )

            self.assertEqual(guildhouse[0].table_name, "room_unit_comments")
            self.assertEqual(
                guildhouse[0].key,
                "voice_id=1, time=1, trigger=1, unit_id=100101",
            )
            self.assertEqual(caravan[0].table_name, "caravan_navi_comment")
            self.assertEqual(event[0].table_name, "event_navi_comment")

    def test_room_unit_comment_singular_alias_is_supported(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path, singular_room_table=True)
            with _database_context(path) as db:
                audit = MetadataCatalog(db).audit()

            room_entry = next(entry for entry in audit.entries if entry.group == "guildhouse")
            self.assertEqual(room_entry.table_name, "room_unit_comment")
            self.assertEqual(room_entry.status, "OK")

    def test_audit_reports_complete_required_table_groups_and_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                catalog = MetadataCatalog(db)
                audit = catalog.audit()
                inventory = catalog.table_inventory("arbitrary_extra")

            self.assertTrue(audit.is_complete)
            self.assertFalse(audit.warnings)
            self.assertEqual(
                next(e for e in audit.entries if e.group == "skill_actions").row_count,
                1,
            )
            self.assertEqual(
                next(e for e in audit.entries if e.group == "seven_event_comments").row_count,
                1,
            )
            self.assertEqual(inventory[0]["table_name"], "arbitrary_extra_table")

    def test_unified_comments_category_searches_all_comment_families(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                catalog = MetadataCatalog(db)
                results = catalog.search(
                    "greeting",
                    category="Comments & dialogues",
                )

            self.assertEqual(len(results), 2)
            self.assertEqual(
                {result.table_name for result in results},
                {"unit_comments", "caravan_navi_comment"},
            )

    def test_discovers_and_searches_comment_fields_outside_curated_groups(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                catalog = MetadataCatalog(db)
                inventory = catalog.comment_field_inventory()
                results = catalog.search(
                    "Unlisted narrative phrase",
                    category="Detected comment/text fields",
                )

            candidate = next(
                field
                for field in inventory
                if field["table_name"] == "future_dialogue_source"
                and field["column_name"] == "comment_text"
            )
            self.assertEqual(candidate["non_empty_rows"], 1)
            self.assertTrue(
                all("TEXT" in field["declared_type"].upper() for field in inventory)
            )
            self.assertFalse(
                any(field["column_name"] == "comment_id" for field in inventory)
            )
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].table_name, "future_dialogue_source")
            self.assertEqual(
                results[0].values["comment_text"], "Unlisted narrative phrase"
            )

    def test_rejects_empty_search_and_unknown_category(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                catalog = MetadataCatalog(db)
                with self.assertRaises(ValueError):
                    catalog.search("")
                with self.assertRaises(ValueError):
                    catalog.search("test", category="not a real category")


class _database_context:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.database: MDB | None = None

    def __enter__(self) -> MDB:
        self.database = MDB(self.path)
        return self.database

    def __exit__(self, *_args) -> None:
        if self.database is not None:
            self.database.close()


if __name__ == "__main__":
    unittest.main()
