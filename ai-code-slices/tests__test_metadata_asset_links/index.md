# `tests/test_metadata_asset_links.py` — 1252L | 50.8 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:33a85d4d7d8d
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MetadataAssetLinkTests` [1-3]

## Context
- **Imports:** `__future__`, `re`, `tempfile`, `unittest`, `pathlib`, `types`, `src`
- **Classes (8):**
  - `_File` L24-37 [1]
  - `AssetBundle(_File)` L40-41 [1]
  - `SoundFile(_File)` L44-45 [1]
  - `MovieFile(_File)` L48-49 [1]
  - `Manifest` L52-67 [1]
  - `SoundManifest` L70-85 [1]
  - `MovieManifest` L88-101 [1]
  - `MetadataAssetLinkTests(unittest.TestCase)` L104-1248 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-426.py.txt`](01_L1-426.py.txt) | 1-426 | 16.4 | module: `__init__`..`test_voice_group_metadata_uses_its_actual_primary_key_columns` (20) |
| 2 | [`02_L427-839.py.txt`](02_L427-839.py.txt) | 427-839 | 17.4 | MetadataAssetLinkTests: `test_story_metadata_uses_story_id`..`test_manifest_search_returns_candidate_types_and_sizes` (10) |
| 3 | [`03_L840-1252.py.txt`](03_L840-1252.py.txt) | 840-1252 | 16.9 | MetadataAssetLinkTests: `test_manifest_search_preserves_same_filename_from_different_paths`..`test_missing_identifier_is_rejected` (13) |

## Symbols

### `class _File` (24-37) [1]
- `__init__` 25-37 [1]

### `class AssetBundle` (40-41) [1]

### `class SoundFile` (44-45) [1]

### `class MovieFile` (48-49) [1]

### `class Manifest` (52-67) [1]
- `__init__` 55-57 [1]
- `get_files` 59-67 [1]

### `class SoundManifest` (70-85) [1]
- `__init__` 73-75 [1]
- `get_files` 77-85 [1]

### `class MovieManifest` (88-101) [1]
- `__init__` 91-93 [1]
- `get_files` 95-101 [1]

### `class MetadataAssetLinkTests` (104-1248) [1-3]
- `test_homescreen_dialogue_uses_unit_id_and_voice_pattern` 105-113 [1]
- `test_homescreen_voice_lookup_is_scoped_to_sound_manifest` 115-139 [1]
- `test_homescreen_dialogue_also_searches_related_prefab_id` 141-153 [1]
- `test_homescreen_plan_includes_database_linked_background_and_my_page_stills` 155-175 [1]
- `test_unit_data_search_uses_prefab_aliases` 177-183 [1]
- `test_guildhouse_dialogue_uses_room_voice_convention` 185-199 [1]
- `test_character_story_search_includes_requirement_and_linked_character_assets` 201-230 [1]
- `test_non_character_story_does_not_treat_requirement_as_unit_id` 232-243 [1]
- `test_skill_id_collision_is_explicitly_unverified_not_a_story_link` 245-272 [1]
- `test_monster_description_search_includes_db_linked_prefab_id` 274-287 [1]
- `test_unit_skill_results_use_nested_unit_skill_and_action_ids` 289-323 [1]
- `test_skill_icon_lookup_is_scoped_to_the_icon_manifest` 325-408 [1]
- `test_voice_group_metadata_uses_its_actual_primary_key_columns` 410-425 [1]
- `test_story_metadata_uses_story_id` 427-431 [2]
- `test_movie_row_emits_scoped_subtitle_supporting_video_and_story_queries` 433-568 [2]
- `test_movie_row_without_positive_story_id_omits_story_query` 570-583 [2]
- `test_non_story_tables_with_explicit_story_columns_emit_scoped_storydata_candidates` 585-611 [2]
- `test_still_and_space_top_data_preserve_visual_queries_alongside_story_id` 613-649 [2]
- `test_batched_cdn_queries_load_manifests_once_and_merge_match_provenance` 651-693 [2]
- `test_batched_cdn_lookup_reserves_results_for_specific_related_ids` 695-749 [2]
- `test_dataminer_cdn_lookup_honors_manifest_scope_and_keeps_query_evidence` 751-776 [2]
- `test_story_cdn_candidate_search_is_scoped_to_story_manifest` 778-824 [2]
- `test_manifest_search_returns_candidate_types_and_sizes` 826-838 [2]
- `test_manifest_search_preserves_same_filename_from_different_paths` 840-859 [3]
- `test_manifest_match_keeps_local_and_raw_cdn_paths_separate` 861-888 [3]
- `test_download_api_routes_exact_objects_and_bypasses_unrelated_profile` 890-968 [3]
  - `fake_pipeline` 943-948 [3]
- `test_download_api_preserves_explicit_content_profile_for_exact_targets` 970-1030 [3]
  - `fake_pipeline` 998-1000 [3]
- `test_download_api_rejects_unknown_content_profile_before_network_access` 1032-1043 [3]
- `test_metadata_selected_bundle_is_indexed_even_when_content_profile_is_all` 1045-1127 [3]
  - cls `FakeDownloader` 1046-1053 [3]
    - `__init__` 1049-1050 [3]
    - `close` 1052-1053 [3]
  - `fake_worker_results` 1084-1094 [3]
- `test_download_api_rejects_stale_or_ambiguous_manifest_candidates_before_queueing` 1129-1157 [3]
- `test_download_api_rejects_empty_selection` 1159-1162 [3]
- `test_exact_regex_rejects_partial_filename` 1164-1167 [3]
- `test_uncurated_text_rows_use_their_real_sqlite_primary_key` 1169-1179 [3]
- `test_indexed_unity_object_search_returns_none_before_inventory_exists` 1181-1188 [3]
- `test_indexed_unity_object_search_deduplicates_ids_and_preserves_bundle_identity` 1190-1240 [3]
- `test_missing_identifier_is_rejected` 1242-1248 [3]
