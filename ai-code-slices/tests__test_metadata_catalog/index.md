# `tests/test_metadata_catalog.py` — 1249L | 56.6 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:9cf9165a01bc
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MetadataCatalogTests` [1-3]

## Context
- **Imports:** `__future__`, `json`, `sqlite3`, `tempfile`, `unittest`, `contextlib`, `pathlib`, `src`; 4 deferred
- **Classes (2):**
  - `MetadataCatalogTests(unittest.TestCase)` L283-1231 [1-3]
  - `_database_context` L1234-1245 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-409.py.txt`](01_L1-409.py.txt) | 1-409 | 17.5 | module: `_sqlite_connection`..`test_searches_homescreen_dialogue_by_text_and_returns_full_row` (7) |
| 2 | [`02_L410-816.py.txt`](02_L410-816.py.txt) | 410-816 | 18.4 | MetadataCatalogTests: `test_searches_monster_description_from_comment_column`..`test_discovers_and_searches_comment_fields_outside_curated_groups` (16) |
| 3 | [`03_L817-1249.py.txt`](03_L817-1249.py.txt) | 817-1249 | 20.7 | MetadataCatalogTests: `test_all_japanese_text_search_finds_uncurated_columns_by_content`..`__exit__` (11) |

## Symbols

### `module`
- `_sqlite_connection` 11-19 [1]
- `create_metadata_db` 26-280 [1]

### `class MetadataCatalogTests` (283-1231) [1-3]
- `test_unit_list_is_built_from_current_unit_data_names_and_ids` 284-295 [1]
- `test_specific_unit_category_browses_records_from_verified_unit_links` 297-324 [1]
- `test_specific_unit_text_filter_narrows_only_that_units_linked_records` 326-340 [1]
- `test_empty_query_browses_selected_category_with_limit` 342-355 [1]
- `test_searches_homescreen_dialogue_by_text_and_returns_full_row` 357-408 [1]
- `test_searches_monster_description_from_comment_column` 410-421 [2]
- `test_monster_description_search_includes_enemy_comment_overrides` 423-434 [2]
- `test_searches_skill_action_by_its_action_id` 436-452 [2]
- `test_searches_voice_group_labels_by_name_and_primary_key` 454-473 [2]
- `test_character_story_id_layout_is_verified_and_resolves_hiyori` 475-559 [2]
- `test_unit_skill_search_resolves_character_slots_and_damage_formula` 561-587 [2]
- `test_unit_skill_search_calculates_regular_level_scaled_buff` 589-612 [2]
- `test_unit_skill_search_calculates_start_battle_ex_skill_at_selected_level` 614-631 [2]
- `test_unit_skill_search_applies_rf_skill_override_at_minimum_level` 633-667 [2]
- `test_unsupported_skill_action_types_preserve_raw_values_without_formula_claim` 669-687 [2]
- `test_story_id_prefix_selects_expected_story_source_tables` 689-711 [2]
- `test_searches_guildhouse_caravan_and_event_navigation_comments` 713-735 [2]
- `test_room_unit_comment_singular_alias_is_supported` 737-746 [2]
- `test_audit_reports_complete_required_table_groups_and_inventory` 748-767 [2]
- `test_unified_comments_category_searches_all_comment_families` 769-784 [2]
- `test_discovers_and_searches_comment_fields_outside_curated_groups` 786-815 [2]
- `test_all_japanese_text_search_finds_uncurated_columns_by_content` 817-858 [3]
- `test_database_wide_translation_export_preserves_source_provenance` 860-891 [3]
- `test_database_wide_export_reads_large_tables_in_bounded_batches` 893-957 [3]
  - `_record_batches` 919-934 [3]
- `test_closing_translation_iterator_releases_database_cursor` 959-988 [3]
- `test_rejects_empty_search_and_unknown_category` 990-999 [3]
- `test_alias_search_ranks_literal_first_deduplicates_and_resolves_composite` 1001-1071 [3]
- `test_alias_search_enforces_probe_budget_short_token_guard_and_like_escaping` 1073-1124 [3]
  - `_counting_fetchall` 1115-1119 [3]
- `test_unit_skills_alias_resolution_and_security_hardening` 1126-1231 [3]

### `class _database_context` (1234-1245) [3]
- `__init__` 1235-1237 [3]
- `__enter__` 1239-1241 [3]
- `__exit__` 1243-1245 [3]
