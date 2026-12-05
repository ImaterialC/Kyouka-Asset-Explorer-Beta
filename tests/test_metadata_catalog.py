from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from pathlib import Path

@contextmanager
def _sqlite_connection(path: Path):
    """Commit test fixture writes and always release the file handle (Windows-safe)."""
    connection = sqlite3.connect(path)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


from src.mdb import MDB
from src.metadata_catalog import MetadataCatalog


def create_metadata_db(path: Path, *, singular_room_table: bool = False) -> None:
    with _sqlite_connection(path) as conn:
        conn.execute(
            "CREATE TABLE unit_comments "
            "(id INTEGER PRIMARY KEY, unit_id INTEGER, description TEXT)"
        )
        conn.execute(
            "CREATE TABLE unit_skill_data "
            "(unit_id INTEGER PRIMARY KEY, union_burst INTEGER, main_skill_1 INTEGER, ex_skill_1 INTEGER)"
        )
        conn.execute(
            "CREATE TABLE skill_data "
            "(skill_id INTEGER PRIMARY KEY, name TEXT, description TEXT, name_jp TEXT, "
            "description_jp TEXT, action_1 INTEGER, action_2 INTEGER, "
            "depend_action_2 INTEGER, skill_cast_time REAL)"
        )
        conn.execute(
            "CREATE TABLE skill_action "
            "(action_id INTEGER PRIMARY KEY, action_type INTEGER, class_id INTEGER, "
            "action_detail_1 INTEGER, action_detail_2 INTEGER, action_detail_3 INTEGER, "
            "action_value_1 REAL, action_value_2 REAL, action_value_3 REAL, "
            "action_value_4 REAL, action_value_5 REAL, action_value_6 REAL, "
            "action_value_7 REAL, description TEXT, level_up_disp TEXT, "
            "target_assignment INTEGER, target_area INTEGER, target_type INTEGER, "
            "target_number INTEGER, target_range INTEGER, target_count INTEGER)"
        )
        conn.execute(
            "CREATE TABLE unit_skill_data_rf "
            "(id INTEGER PRIMARY KEY, skill_id INTEGER, rf_skill_id INTEGER, "
            "min_lv INTEGER, max_lv INTEGER)"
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
            requirement_column = ", requirement_id INTEGER" if table_name == "story_detail" else ""
            conn.execute(
                f'CREATE TABLE "{table_name}" '
                "(story_id INTEGER PRIMARY KEY, title TEXT, sub_title TEXT, "
                "start_time TEXT, end_time TEXT"
                + requirement_column
                + ")"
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
            "CREATE TABLE unit_data "
            "(unit_id INTEGER PRIMARY KEY, unit_name TEXT, unit_name_jp TEXT, comment TEXT)"
        )
        conn.execute(
            "CREATE TABLE unit_profile "
            "(unit_id INTEGER PRIMARY KEY, unit_name TEXT, unit_name_jp TEXT, self_text TEXT)"
        )
        conn.execute(
            "CREATE TABLE unit_background "
            "(unit_id INTEGER PRIMARY KEY, unit_name TEXT, bg_name TEXT, bg_id INTEGER)"
        )
        conn.execute(
            "CREATE TABLE still "
            "(story_id INTEGER, still_id INTEGER, my_page_flag INTEGER, unit_id_1 INTEGER)"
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
            "INSERT INTO skill_data "
            "(skill_id, name, description, name_jp, description_jp, action_1, action_2, depend_action_2, skill_cast_time) "
            "VALUES (1001001, 'Hiyori Rush', 'Deals large P.DMG to an enemy directly in front.', "
            "'ヒヨリラッシュ', '目の前の敵１キャラに物理大ダメージを与える。', "
            "100100101, 0, 0, 0.0)"
        )
        conn.execute(
            "INSERT INTO skill_action "
            "(action_id, action_type, class_id, action_detail_1, action_value_1, "
            "action_value_2, action_value_3, action_value_4, description, level_up_disp) "
            "VALUES (100100101, 1, 1, 1, 30, 30, 2.4, 0, "
            "'敵単体に{0}の物理ダメージ', '物理ダメージ+{0}')"
        )
        conn.execute(
            "INSERT INTO skill_action "
            "(action_id, action_type, class_id, action_detail_1, action_value_1, "
            "action_value_2, action_value_3, action_value_4, description, level_up_disp, "
            "target_assignment, target_area, target_type, target_number, target_range, target_count) "
            "VALUES (100100302, 1, 1, 1, 22.5, 22.5, 1.8, 0, "
            "'敵単体に{0}の物理ダメージ', '物理ダメージ+{0}', 1, 1, 3, 0, -1, 1)"
        )
        conn.execute(
            "INSERT INTO skill_action "
            "(action_id, action_type, class_id, action_detail_1, action_value_1, "
            "action_value_2, action_value_3, action_value_4, description, level_up_disp, "
            "target_assignment, target_area, target_type, target_number, target_range, target_count) "
            "VALUES (100100301, 10, 1, 10, 1, 30, 30, 180, "
            "'自分の物理攻撃力を{0}アップ', '物理攻撃力アップ+{0}', 2, 1, 7, 0, 0, 1)"
        )
        conn.execute(
            "INSERT INTO skill_action "
            "(action_id, action_type, class_id, action_detail_1, action_value_1, "
            "action_value_2, action_value_3, action_value_4, description, level_up_disp, "
            "target_assignment, target_area, target_type, target_number, target_range, target_count) "
            "VALUES (100150101, 90, 1, 2, 1, 15, 15, 1, "
            "'自分の物理攻撃力を{0}アップ', '物理攻撃力アップ+{0}', 0, 0, 0, 0, 0, 0)"
        )
        conn.execute(
            "INSERT INTO skill_data "
            "(skill_id, name, description, action_1) VALUES "
            "(1001003, 'Kitty Combo', 'Deals small P.DMG to an enemy directly in front. Boosts own P.ATK.', 100100301)"
        )
        conn.execute(
            "INSERT INTO skill_data "
            "(skill_id, name, description, action_1) VALUES "
            "(1001501, 'Paw Power', 'Moderate boost to own physical attack.', 100150101)"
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
            "(1058001, 'Pecorine Episode 1', 'A character story', '', '', 100101)"
        )
        conn.execute(
            "INSERT INTO still VALUES (1058001, 110001, 1, 100101)"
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
            "(100101, 'Hiyori', 'ヒヨリ', 'Unit flavor comment')"
        )
        conn.execute(
            "INSERT INTO unit_profile VALUES "
            "(100101, 'Hiyori', 'ヒヨリ', '元気いっぱいの剣士')"
        )
        conn.execute(
            "INSERT INTO unit_background VALUES "
            "(100101, 'Hiyori', 'home_hiyori', 500040)"
        )
        conn.execute(
            "INSERT INTO unit_skill_data VALUES (100101, 1001001, 1001003, 1001501)"
        )
        conn.execute(
            "INSERT INTO unit_skill_data_rf VALUES "
            "(1001001, 1001001, 1001002, 261, -1)"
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
    def test_unit_list_is_built_from_current_unit_data_names_and_ids(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "master.db"
            create_metadata_db(database_path)
            with _database_context(database_path) as db:
                units = MetadataCatalog(db).list_units()

            self.assertEqual(len(units), 1)
            self.assertEqual(units[0]["unit_id"], 100101)
            self.assertEqual(units[0]["unit_name"], "Hiyori")
            self.assertEqual(units[0]["unit_name_jp"], "ヒヨリ")
            self.assertEqual(units[0]["label"], "ヒヨリ / Hiyori  [100101]")

    def test_specific_unit_category_browses_records_from_verified_unit_links(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "master.db"
            create_metadata_db(database_path)
            with _database_context(database_path) as db:
                results = MetadataCatalog(db).search(
                    "",
                    category="Specific Unit (ID)",
                    unit_id=100101,
                    limit=100,
                )

            tables = {item.table_name for item in results}
            self.assertIn("unit_data", tables)
            self.assertIn("unit_comments", tables)
            self.assertIn("room_unit_comments", tables)
            self.assertIn("unit_profile", tables)
            self.assertIn("unit_background", tables)
            self.assertIn("story_detail", tables)
            self.assertIn("still", tables)
            self.assertIn("unit_skill_data → skill_data → skill_action", tables)
            self.assertTrue(
                all(
                    item.derived.get("Selected Unit ID") == 100101
                    for item in results
                    if item.table_name not in {"still"}
                )
            )

    def test_specific_unit_text_filter_narrows_only_that_units_linked_records(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "master.db"
            create_metadata_db(database_path)
            with _database_context(database_path) as db:
                results = MetadataCatalog(db).search(
                    "Homescreen greeting",
                    category="Specific Unit (ID)",
                    unit_id=100101,
                    limit=100,
                )

            self.assertTrue(results)
            self.assertTrue(all(item.table_name == "unit_comments" for item in results))
            self.assertIn("Homescreen greeting", results[0].preview)

    def test_empty_query_browses_selected_category_with_limit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "master.db"
            create_metadata_db(database_path)
            with _database_context(database_path) as db:
                results = MetadataCatalog(db).search(
                    "",
                    category="Homescreen dialogue",
                    limit=50,
                    browse=True,
                )

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].table_name, "unit_comments")

    def test_searches_homescreen_dialogue_by_text_and_returns_full_row(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _sqlite_connection(path) as conn:
                conn.execute("ALTER TABLE unit_data ADD COLUMN prefab_id INTEGER")
                conn.execute("ALTER TABLE unit_data ADD COLUMN prefab_id_battle INTEGER")
                conn.execute(
                    "UPDATE unit_data SET prefab_id=101001, prefab_id_battle=0 "
                    "WHERE unit_id=100101"
                )
                conn.execute(
                    "UPDATE unit_background SET bg_name='Guildhouse' WHERE unit_id=100101"
                )
                conn.execute(
                    "INSERT INTO story_detail "
                    "(story_id, title, sub_title, requirement_id) "
                    "VALUES (1001001, 'Hiyori Episode 1', 'Sample', 100101)"
                )
                # More than the old 250-row pre-filter cap: the My Page still must
                # still be found even though earlier rows are not My Page assets.
                conn.executemany(
                    "INSERT INTO still VALUES (1001001, ?, 0, 100111)",
                    ((100200000 + index,) for index in range(260)),
                )
                conn.execute(
                    "INSERT INTO still VALUES (1001001, 100100101, 1, 100111)"
                )
            with _database_context(path) as db:
                catalog = MetadataCatalog(db)
                results = catalog.search("welcome back", category="Homescreen dialogue")

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].table_name, "unit_comments")
            self.assertEqual(results[0].values["unit_id"], 100101)
            self.assertIn("Homescreen greeting", results[0].values["description"])
            self.assertEqual(results[0].key, "id=1001001")
            self.assertEqual(
                results[0].derived["Related unit data for CDN search"]["prefab_id"],
                101001,
            )
            self.assertEqual(
                results[0].derived["Related homepage background for CDN search"]["bg_id"],
                500040,
            )
            still = next(
                item
                for item in results[0].derived["My Page still assets for CDN search"]
                if item.get("story_id") == 1001001
            )
            self.assertEqual(still["still_id"], 100100101)
            self.assertEqual(still["unit_id_1"], 100111)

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
                    "100100101", category="Unit skills"
                )

            self.assertEqual(len(results), 1)
            self.assertEqual(
                results[0].table_name,
                "unit_skill_data → skill_data → skill_action",
            )
            action = results[0].derived["Resolved skill actions"][0]
            self.assertEqual(action["action_id"], 100100101)
            self.assertEqual(results[0].key, "unit_id=100101; slot=union_burst; skill_id=1001001")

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
            with _sqlite_connection(path) as conn:
                conn.execute(
                    "ALTER TABLE story_detail ADD COLUMN story_group_id INTEGER DEFAULT 0"
                )
                conn.execute(
                    "ALTER TABLE story_detail ADD COLUMN love_level INTEGER DEFAULT 0"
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
                    "UPDATE unit_data SET unit_name_jp='ヒヨリ' WHERE unit_id=100101"
                )
                conn.execute(
                    "CREATE TABLE chara_story_status "
                    "(story_id INTEGER PRIMARY KEY, chara_id_1 INTEGER, unlock_story_name TEXT)"
                )
                conn.execute("ALTER TABLE unit_data ADD COLUMN prefab_id INTEGER")
                conn.execute("ALTER TABLE unit_data ADD COLUMN prefab_id_battle INTEGER")
                conn.execute(
                    "UPDATE unit_data SET prefab_id=100101, prefab_id_battle=100111 "
                    "WHERE unit_id=100101"
                )
                conn.execute(
                    "UPDATE unit_background SET bg_name='Guildhouse' WHERE unit_id=100101"
                )
                conn.execute(
                    "INSERT INTO still VALUES (1001012, 100101201, 1, 100111)"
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
            self.assertEqual(
                result.derived["Related unit data for CDN search"]["prefab_id"],
                100101,
            )
            self.assertEqual(
                result.derived["Related homepage background for CDN search"]["bg_id"],
                500040,
            )
            self.assertEqual(
                result.derived["My Page still assets for CDN search"][0]["still_id"],
                100101201,
            )

    def test_unit_skill_search_resolves_character_slots_and_damage_formula(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                results = MetadataCatalog(db).search(
                    "1001001", category="Unit skills", skill_level=10
                )

            self.assertEqual(len(results), 1)
            union_burst = next(
                result for result in results if "Union Burst" in result.title
            )
            action = union_burst.derived["Resolved skill actions"][0]
            analysis = action["level_analysis"]
            self.assertEqual(action["action_id"], 100100101)
            self.assertEqual(analysis["formula_status"], "verified_pattern")
            self.assertEqual(
                analysis["formula"],
                "30 + 30 × Skill Lv + 2.4 × Physical ATK",
            )
            self.assertEqual(analysis["level_component"], 330)
            self.assertIn("330 + 2.4 × Physical ATK", analysis["resolved_description"])
            self.assertEqual(
                union_burst.values["active_skill_data"]["description_jp"],
                "目の前の敵１キャラに物理大ダメージを与える。",
            )

    def test_unit_skill_search_calculates_regular_level_scaled_buff(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                results = MetadataCatalog(db).search(
                    "1001003", category="Unit skills", skill_level=10
                )

            self.assertEqual(len(results), 1)
            action = results[0].derived["Resolved skill actions"][0]
            analysis = action["level_analysis"]
            self.assertEqual(action["action_id"], 100100301)
            self.assertEqual(action["action_type"], 10)
            self.assertEqual(analysis["formula_status"], "verified_pattern")
            self.assertEqual(analysis["formula"], "30 + 30 × Skill Lv")
            self.assertEqual(analysis["calculated_amount"], 330)
            self.assertEqual(
                analysis["resolved_description"],
                "自分の物理攻撃力を330アップ",
            )
            self.assertEqual(action["target_assignment"], 2)
            self.assertEqual(action["target_area"], 1)
            self.assertEqual(action["target_number"], 0)

    def test_unit_skill_search_calculates_start_battle_ex_skill_at_selected_level(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _database_context(path) as db:
                results = MetadataCatalog(db).search(
                    "1001501", category="Unit skills", skill_level=10
                )

            self.assertEqual(len(results), 1)
            action = results[0].derived["Resolved skill actions"][0]
            analysis = action["level_analysis"]
            self.assertEqual(analysis["formula_status"], "verified_pattern")
            self.assertEqual(analysis["formula"], "15 + 15 × Skill Lv")
            self.assertEqual(analysis["calculated_amount"], 165)
            self.assertEqual(
                analysis["resolved_description"], "自分の物理攻撃力を165アップ"
            )

    def test_unit_skill_search_applies_rf_skill_override_at_minimum_level(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _sqlite_connection(path) as conn:
                conn.execute(
                    "UPDATE unit_skill_data SET union_burst=1001001 WHERE unit_id=100101"
                )
                conn.execute(
                    "INSERT INTO skill_data (skill_id, name, description, action_1) "
                    "VALUES (1001002, 'Hiyori Rush RF', 'RF replacement skill', 100100101)"
                )
                conn.execute(
                    "UPDATE unit_skill_data_rf SET skill_id=1001001, rf_skill_id=1001002 "
                    "WHERE id=1001001"
                )
                conn.commit()
            with _database_context(path) as db:
                before = MetadataCatalog(db).search(
                    "Hiyori", category="Unit skills", skill_level=260
                )
                after = MetadataCatalog(db).search(
                    "Hiyori", category="Unit skills", skill_level=261
                )

            before_ub = next(item for item in before if "Union Burst" in item.title)
            after_ub = next(item for item in after if "Union Burst" in item.title)
            self.assertEqual(
                before_ub.derived["Active skill ID at selected level"], 1001001
            )
            self.assertEqual(
                after_ub.derived["Active skill ID at selected level"], 1001002
            )
            rules = after_ub.derived["Level-based replacement rules"]
            self.assertTrue(rules[0]["active_at_selected_level"])

    def test_unsupported_skill_action_types_preserve_raw_values_without_formula_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _sqlite_connection(path) as conn:
                conn.execute(
                    "UPDATE skill_action SET action_type=42, action_value_1=1, "
                    "action_value_2=30, action_value_3=30 WHERE action_id=100100101"
                )
                conn.commit()
            with _database_context(path) as db:
                results = MetadataCatalog(db).search(
                    "Hiyori", category="Unit skills", skill_level=99
                )

            action = results[0].derived["Resolved skill actions"][0]
            self.assertEqual(action["level_analysis"]["formula_status"], "raw_only")
            self.assertEqual(action["raw_action_values"]["action_value_2"], 30)
            self.assertIn("No verified level formula", action["level_analysis"]["note"])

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
                4,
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

    def test_all_japanese_text_search_finds_uncurated_columns_by_content(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _sqlite_connection(path) as conn:
                conn.execute(
                    "CREATE TABLE uncurated_locale_data "
                    "(id INTEGER PRIMARY KEY, quest_name TEXT, english_label TEXT)"
                )
                conn.execute(
                    "INSERT INTO uncurated_locale_data VALUES "
                    "(1, 'クエスト開始', 'Start Quest'), "
                    "(2, 'Quest complete', 'Quest complete')"
                )

            with _database_context(path) as db:
                catalog = MetadataCatalog(db)
                results = catalog.search(
                    "クエスト", category="All Japanese text"
                )
                inventory = catalog.japanese_text_field_inventory()

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].table_name, "uncurated_locale_data")
            self.assertEqual(results[0].key, "id=1")
            self.assertIn("クエスト開始", results[0].preview)
            self.assertIn(
                {
                    "table_name": "uncurated_locale_data",
                    "column_name": "quest_name",
                    "declared_type": "TEXT",
                    "japanese_rows": 1,
                },
                inventory,
            )
            self.assertFalse(
                any(
                    item["table_name"] == "uncurated_locale_data"
                    and item["column_name"] == "english_label"
                    for item in inventory
                )
            )

    def test_database_wide_translation_export_preserves_source_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _sqlite_connection(path) as conn:
                conn.execute(
                    "CREATE TABLE uncurated_locale_data "
                    "(id INTEGER PRIMARY KEY, quest_name TEXT, quest_name_en TEXT)"
                )
                conn.execute(
                    "INSERT INTO uncurated_locale_data VALUES "
                    "(42, 'クエスト開始', 'Start Quest')"
                )

            with _database_context(path) as db:
                catalog = MetadataCatalog(db)
                entries = list(catalog.iter_japanese_text_entries())
                matching = [
                    item for item in entries
                    if item["source_table"] == "uncurated_locale_data"
                ]

            self.assertEqual(len(matching), 1)
            entry = matching[0]
            self.assertEqual(entry["source_language"], "ja")
            self.assertEqual(entry["target_language"], "")
            self.assertEqual(entry["record_key"], "id=42")
            self.assertEqual(entry["field_path"], "quest_name")
            self.assertEqual(entry["source_text"], "クエスト開始")
            self.assertEqual(entry["translation"], "")
            self.assertEqual(entry["context"]["quest_name_en"], "Start Quest")
            self.assertTrue(entry["entry_id"])

    def test_database_wide_export_reads_large_tables_in_bounded_batches(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _sqlite_connection(path) as conn:
                conn.execute(
                    "CREATE TABLE bulk_japanese_text "
                    "(id INTEGER PRIMARY KEY, message TEXT, message_en TEXT, raw_payload BLOB)"
                )
                conn.executemany(
                    "INSERT INTO bulk_japanese_text VALUES (?, ?, ?, ?)",
                    (
                        (
                            index,
                            f"テスト文章 {index}",
                            f"Test entry {index}",
                            b"x" * 1000000 if index == 1 else None,
                        )
                        for index in range(1, 1104)
                    ),
                )

            batch_sizes: list[int] = []
            executed_queries: list[str] = []
            original_iter_batches = MDB.iter_batches

            def _record_batches(
                database: MDB,
                query: str,
                parameters=(),
                *,
                batch_size: int = 500,
            ):
                executed_queries.append(query)
                for batch in original_iter_batches(
                    database,
                    query,
                    parameters,
                    batch_size=batch_size,
                ):
                    batch_sizes.append(len(batch))
                    yield batch

            with _database_context(path) as db:
                catalog = MetadataCatalog(db)
                with patch.object(MDB, "iter_batches", new=_record_batches):
                    entries = [
                        item for item in catalog.iter_japanese_text_entries(batch_size=100)
                        if item["source_table"] == "bulk_japanese_text"
                    ]

                self.assertEqual(
                    db.fetchall("SELECT COUNT(*) FROM bulk_japanese_text")[0][0],
                    1103,
                )

            self.assertEqual(len(entries), 1103)
            self.assertTrue(batch_sizes)
            self.assertLessEqual(max(batch_sizes), 100)
            self.assertGreaterEqual(sum(batch_sizes), 1103)
            bulk_query = next(
                query for query in executed_queries
                if "bulk_japanese_text" in query
            )
            self.assertNotIn("raw_payload", bulk_query)

    def test_closing_translation_iterator_releases_database_cursor(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _sqlite_connection(path) as conn:
                conn.execute(
                    "CREATE TABLE bulk_japanese_text "
                    "(id INTEGER PRIMARY KEY, message TEXT)"
                )
                conn.executemany(
                    "INSERT INTO bulk_japanese_text VALUES (?, ?)",
                    ((index, "テスト文章") for index in range(1, 1001)),
                )

            with _database_context(path) as db:
                catalog = MetadataCatalog(db)
                iterator = catalog.iter_japanese_text_entries(batch_size=25)
                first_bulk_entry = next(
                    item for item in iterator
                    if item["source_table"] == "bulk_japanese_text"
                )
                self.assertEqual(
                    first_bulk_entry["source_table"], "bulk_japanese_text"
                )
                iterator.close()
                # An early-cancelled export must release the active read cursor.
                self.assertGreater(
                    db.fetchall("SELECT COUNT(*) FROM bulk_japanese_text")[0][0],
                    0,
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

    def test_alias_search_ranks_literal_first_deduplicates_and_resolves_composite(self) -> None:
        from src.alias_catalog import AliasCatalog

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _sqlite_connection(path) as conn:
                conn.execute("ALTER TABLE unit_data ADD COLUMN kana TEXT")
                conn.execute(
                    "INSERT INTO unit_data (unit_id, unit_name, unit_name_jp, comment, kana) "
                    "VALUES (122701, 'Kyouka (Summer)', 'キョウカ（サマー）', '水着キョウカ', 'きょうか')"
                )
                conn.execute(
                    "INSERT INTO unit_data (unit_id, unit_name, unit_name_jp, comment, kana) "
                    "VALUES (106001, 'Kyaru', 'キャル', 'ネコ系魔法少女', 'きゃる')"
                )
                conn.execute(
                    "INSERT INTO unit_comments VALUES (1227001, 122701, '夏の砂浜メッセージ')"
                )
                conn.execute(
                    "INSERT INTO unit_comments VALUES (1060001, 106001, 'キャルのお気に入りセリフ')"
                )
                conn.execute(
                    "INSERT INTO unit_comments VALUES (9999001, 999901, 'Literal karyl mention in comment')"
                )
                conn.execute(
                    "INSERT INTO story_detail VALUES (1060001, 'karyl literal story', 'キャルも登場', '', '', 106001)"
                )

            with _database_context(path) as db:
                alias_catalog = AliasCatalog.from_mdb(
                    db, user_path=Path(temp_dir) / "user_aliases.json"
                )
                catalog = MetadataCatalog(db, alias_catalog=alias_catalog)

                # Composite query resolves Kyouka (Summer) including unit_comments by resolved unit_id
                summer_results = catalog.search("s.kyouka", category="All metadata categories")
                self.assertTrue(summer_results)
                self.assertEqual(summer_results[0].table_name, "unit_comments")
                self.assertEqual(summer_results[0].values["unit_id"], 122701)
                self.assertIsNotNone(summer_results.alias_resolution)
                self.assertEqual(summer_results.alias_resolution.resolved_unit_ids, (122701,))

                # Literal hit ranks strictly before alias-expanded hits, and overlapping row is not duplicated
                karyl_results = catalog.search("karyl", category="All metadata categories")
                keys = [(r.table_name, r.key) for r in karyl_results]
                self.assertEqual(len(keys), len(set(keys)))
                literal_idx = keys.index(("unit_comments", "id=9999001"))
                story_idx = keys.index(("story_detail", "story_id=1060001"))
                alias_idx = keys.index(("unit_comments", "id=1060001"))
                self.assertLess(literal_idx, alias_idx)
                self.assertLess(story_idx, alias_idx)
                self.assertNotIn("Matched via alias", karyl_results[literal_idx].derived)
                self.assertIn("Matched via alias", karyl_results[alias_idx].derived)

                # Zero-hit search still preserves structured alias_resolution
                zero_results = catalog.search("s.kyouka", category="Caravan / event navigation comments")
                self.assertEqual(len(zero_results), 0)
                self.assertIsNotNone(zero_results.alias_resolution)
                self.assertIn("キョウカ（サマー）", zero_results.alias_resolution.expanded_terms)
                self.assertEqual(catalog.last_alias_resolution, zero_results.alias_resolution)

                # Nonexistent variant on a loaded DB must not synthesize JP strings (N-01)
                missing_variant = catalog.search("ny peco", category="Caravan / event navigation comments")
                self.assertEqual(len(missing_variant), 0)
                self.assertIsNotNone(missing_variant.alias_resolution)
                self.assertFalse(missing_variant.alias_resolution.has_expansion)
                self.assertEqual(
                    missing_variant.alias_resolution.blocked_reason,
                    "no_matching_variant_in_db",
                )

    def test_alias_search_enforces_probe_budget_short_token_guard_and_like_escaping(self) -> None:
        from src.alias_catalog import AliasCatalog
        from src.metadata_catalog import MAX_ALIAS_TABLE_PROBES

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _sqlite_connection(path) as conn:
                conn.execute("ALTER TABLE unit_data ADD COLUMN kana TEXT")
                conn.execute(
                    "INSERT INTO unit_data (unit_id, unit_name, unit_name_jp, comment, kana) "
                    "VALUES (122701, 'Kyouka (Summer)', 'キョウカ（サマー）', '100%_test''\\', 'きょうか')"
                )
                conn.execute(
                    "INSERT INTO unit_data (unit_id, unit_name, unit_name_jp, comment, kana) "
                    "VALUES (107801, 'Kyaru (Summer)', 'キャル（サマー）', '夏休み', 'きゃる')"
                )

            with _database_context(path) as db:
                alias_catalog = AliasCatalog.from_mdb(
                    db, user_path=Path(temp_dir) / "user_aliases.json"
                )
                catalog = MetadataCatalog(db, alias_catalog=alias_catalog)

                # Standalone 's' must not expand to summer units
                s_results = catalog.search("s", category="Unit descriptions")
                self.assertIsNotNone(s_results.alias_resolution)
                self.assertFalse(s_results.alias_resolution.has_expansion)

                # LIKE special characters must match literally without wildcard expansion
                special = catalog.search("100%_test'\\", category="Unit descriptions")
                self.assertEqual(len(special), 1)
                self.assertEqual(special[0].values["unit_id"], 122701)

                # Feature synonym 'guildhouse' surfaces room_unit_comments rows
                guild_results = catalog.search("guildhouse", category="All metadata categories")
                self.assertTrue(any(r.table_name == "room_unit_comments" for r in guild_results))

                # Total SQL probes during alias expansion must remain bounded <= MAX_ALIAS_TABLE_PROBES
                select_calls = 0
                original_fetchall = MDB.fetchall

                def _counting_fetchall(self_mdb, sql: str, params=()):
                    nonlocal select_calls
                    if "SELECT *" in sql:
                        select_calls += 1
                    return original_fetchall(self_mdb, sql, params)

                with patch.object(MDB, "fetchall", autospec=True, side_effect=_counting_fetchall):
                    catalog.search("karyl", category="Comments & dialogues")
                # Literal pass runs once per table (~24), alias expansion adds <= MAX_ALIAS_TABLE_PROBES
                self.assertLessEqual(select_calls, 25 + MAX_ALIAS_TABLE_PROBES)

    def test_unit_skills_alias_resolution_and_security_hardening(self) -> None:
        from src.alias_catalog import SCHEMA_VERSION, AliasCatalog

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.db"
            create_metadata_db(path)
            with _sqlite_connection(path) as conn:
                conn.execute("ALTER TABLE unit_data ADD COLUMN kana TEXT")
                conn.execute(
                    "INSERT INTO unit_data (unit_id, unit_name, unit_name_jp, comment, kana) "
                    "VALUES (122701, 'Kyouka (Summer)', 'キョウカ（サマー）', '水着キョウカ', 'きょうか')"
                )
                conn.execute(
                    "INSERT INTO unit_data (unit_id, unit_name, unit_name_jp, comment, kana) "
                    "VALUES (106001, 'Kyaru', 'キャル', 'ネコ系魔法少女', 'きゃる')"
                )
                conn.execute(
                    "INSERT INTO skill_data "
                    "(skill_id, name, description, name_jp, description_jp, action_1, skill_cast_time) "
                    "VALUES (1227001, 'Summer Ice Lance', 'Summer Kyouka magic burst.', "
                    "'サマーアイスランス', '敵単体に魔法中ダメージ', 100100101, 0.5)"
                )
                conn.execute(
                    "INSERT INTO skill_data "
                    "(skill_id, name, description, name_jp, description_jp, action_1, skill_cast_time) "
                    "VALUES (1060001, 'Grim Burst', 'Dark magic attack.', "
                    "'グリムバースト', '敵単体に魔法特大ダメージ', 100100101, 0.5)"
                )
                conn.execute(
                    "INSERT INTO skill_data "
                    "(skill_id, name, description, name_jp, description_jp, action_1, skill_cast_time) "
                    "VALUES (9999001, 'Karyl Tribute', 'Literal karyl skill mention.', "
                    "'キャルトリビュート', 'テスト用スキル', 100100101, 0.5)"
                )
                conn.execute(
                    "INSERT INTO unit_skill_data (unit_id, union_burst) VALUES (122701, 1227001)"
                )
                conn.execute(
                    "INSERT INTO unit_skill_data (unit_id, union_burst) VALUES (106001, 1060001)"
                )

            user_path = Path(temp_dir) / "user_aliases.json"
            user_path.write_text(
                json.dumps(
                    {
                        "schema_version": SCHEMA_VERSION,
                        "characters": {},
                        "variants": {},
                        "features": {
                            "evil_table": {
                                "aliases": ["evilfeat"],
                                "terms": ["evil_term"],
                                "tables": ["nonexistent_evil_table; DROP TABLE unit_data;--"],
                                "categories": [],
                                "cdn_prefixes": [],
                                "glossary_codes": [],
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )

            with _database_context(path) as db:
                alias_catalog = AliasCatalog.from_mdb(db, user_path=user_path)
                catalog = MetadataCatalog(db, alias_catalog=alias_catalog)

                # S-04: Unit skills search resolves composite alias without literal recheck dropping hits
                skill_res = catalog.search("s.kyouka", category="Unit skills")
                self.assertTrue(skill_res)
                self.assertIsNotNone(skill_res.alias_resolution)
                self.assertEqual(skill_res.alias_resolution.resolved_unit_ids, (122701,))
                self.assertTrue(
                    any(
                        item.derived.get("Unit ID") == 122701
                        and item.derived.get("Base skill ID") == 1227001
                        for item in skill_res
                    )
                )
                self.assertIn("Matched via alias", skill_res[0].derived)

                # Literal skill hit ranks strictly before alias-expanded unit skills
                karyl_skills = catalog.search("karyl", category="Unit skills")
                skill_ids = [item.derived.get("Base skill ID") for item in karyl_skills]
                self.assertIn(9999001, skill_ids)
                self.assertIn(1060001, skill_ids)
                lit_idx = skill_ids.index(9999001)
                alias_idx = skill_ids.index(1060001)
                self.assertLess(lit_idx, alias_idx)
                self.assertNotIn("Matched via alias", karyl_skills[lit_idx].derived)
                self.assertIn("Matched via alias", karyl_skills[alias_idx].derived)

                # S-06: Unicode superscript / circled digits never raise ValueError
                for unicode_digit in ("²", "①"):
                    for cat in ("All metadata categories", "Unit skills", "Story metadata"):
                        res = catalog.search(unicode_digit, category=cat)
                        self.assertIsInstance(res, list)
                self.assertIsInstance(
                    catalog.search("²", category="Specific Unit (ID)", unit_id=122701),
                    list,
                )

                # S-08: Unknown/malicious table name in user_aliases.json cannot crash search()
                evil_res = catalog.search("evilfeat", category="All metadata categories")
                self.assertIsInstance(evil_res, list)
                self.assertTrue(catalog.list_units())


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
