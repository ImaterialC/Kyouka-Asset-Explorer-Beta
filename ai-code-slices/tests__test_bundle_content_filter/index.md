# `tests/test_bundle_content_filter.py` — 1108L | 45.3 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:cd0a350ced20
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AssetBundleInspectionTests` [1-2]

## Context
- **Imports:** `__future__`, `base64`, `json`, `struct`, `tempfile`, `unittest`, `pathlib`, `types`, `src`
- **Classes (7):**
  - `FakeUnityObject` L24-55 [1]
  - `FakeUnityEnvironment` L58-60 [1]
  - `FakeParentBundle` L63-67 [1]
  - `BundleFileLazyReadTests(unittest.TestCase)` L70-267 [1]
  - `BundleContentIndexTests(unittest.TestCase)` L269-386 [1]
  - `AssetBundleInspectionTests(unittest.TestCase)` L389-1035 [1-2]
  - `StoryDeserializerTests(unittest.TestCase)` L1038-1104 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-541.py.txt`](01_L1-541.py.txt) | 1-541 | 21.1 | module: `__init__`..`test_inspection_extracts_japanese_textasset_and_monobehaviour_typetree` (22) |
| 2 | [`02_L542-1108.py.txt`](02_L542-1108.py.txt) | 542-1108 | 24.2 | AssetBundleInspectionTests: `test_inspection_parses_story_payload_into_raw_japanese_source_fields`..`test_empty_story_is_accepted_but_truncated_positive_argument_is_rejected` (18) |

## Symbols

### `class FakeUnityObject` (24-55) [1]
- `__init__` 25-47 [1]
- `peek_name` 49-51 [1]
- `read` 53-55 [1]

### `class FakeUnityEnvironment` (58-60) [1]
- `__init__` 59-60 [1]

### `class FakeParentBundle` (63-67) [1]
- `__init__` 64-67 [1]

### `class BundleFileLazyReadTests` (70-267) [1]
- `test_name_and_container_path_use_peek_without_reading_full_object` 71-97 [1]
- `test_peek_name_failure_uses_lazy_read_fallback` 99-121 [1]
  - `broken_peek_name` 112-114 [1]
- `test_assetbundle_wrapper_creation_does_not_parse_every_object` 123-151 [1]
- `test_legacy_object_without_peek_name_uses_lazy_read_fallback` 153-171 [1]
- `test_existing_output_is_skipped_without_reading_full_image_payload` 173-192 [1]
- `test_unreadable_selected_object_is_warned_and_skipped_without_output_directory` 194-218 [1]
  - cls `BrokenObject` 201-204 [1]
    - `read` 202-204 [1]
- `test_image_format_is_allowlisted_before_bundle_output_path_creation` 221-241 [1]
- `test_normal_extraction_rejects_bundle_above_object_budget_before_wrapping` 244-267 [1]

### `class BundleContentIndexTests` (269-386) [1]
- `test_content_profiles_match_only_the_requested_object_families` 270-297 [1]
- `test_index_round_trips_by_hash_and_checks_manifest_size` 299-333 [1]
- `test_same_hash_on_different_bundle_paths_has_separate_classification` 335-376 [1]
- `test_corrupt_index_falls_back_to_unknown_without_crashing` 378-386 [1]

### `class AssetBundleInspectionTests` (389-1035) [1-2]
- `test_inspection_rejects_oversized_raw_textasset_payload_before_json_parse` 390-411 [1]
- `test_manifest_bundle_preserves_original_cdn_filename_in_storage_path` 413-429 [1]
- `test_local_bundle_keeps_its_existing_filename_and_path` 431-447 [1]
- `test_inspection_returns_searchable_metadata_for_unity_objects` 449-482 [1]
- `test_inspection_extracts_japanese_textasset_and_monobehaviour_typetree` 484-540 [1]
  - cls `FakeMonoScript` 497-500 [1]
  - cls `FakeScriptPointer` 502-504 [1]
    - `read` 503-504 [1]
- `test_inspection_parses_story_payload_into_raw_japanese_source_fields` 542-595 [2]
  - `encode_argument` 555-557 [2]
- `test_inspection_restores_unitypy_surrogateescaped_story_textasset_bytes` 597-662 [2]
  - `encode_argument` 610-615 [2]
- `test_story_payload_parse_failure_is_recorded_without_dropping_raw_bundle` 664-701 [2]
- `test_inspection_rejects_bundle_above_object_count_budget_before_reading_objects` 703-724 [2]
- `test_inspection_rejects_aggregate_japanese_text_field_budget` 726-745 [2]
- `test_inspection_rejects_aggregate_japanese_text_byte_budget` 747-769 [2]
  - cls `FakeTypetreeObject` 752-756 [2]
    - `read_typetree` 755-756 [2]
- `test_inspection_counts_images_text_story_and_spine_separately` 771-798 [2]
- `test_story_bundle_name_is_used_when_textasset_name_is_ambiguous` 800-810 [2]
- `test_storydata_extracts_without_a_prior_filename_filter_read` 812-842 [2]
- `test_storydata_truncated_positive_argument_is_preserved_as_raw` 844-877 [2]
- `test_storydata_parse_failure_preserves_raw_bytes_without_overwriting_old_backup` 879-916 [2]
- `test_storydata_parse_failure_obeys_explicit_overwrite_for_raw_backup` 918-951 [2]
- `test_spine_cysp_requires_its_own_setting` 953-992 [2]
- `test_extract_matching_profile_ignores_images_and_spine` 994-1035 [2]

### `class StoryDeserializerTests` (1038-1104) [2]
- `_encode_command` 1039-1047 [2]
- `test_deserializes_title_and_print_text_from_story_bytes` 1049-1065 [2]
- `test_deserializes_game_encoded_japanese_story_text` 1067-1096 [2]
  - `encode_game_argument` 1068-1070 [2]
  - `encode_game_command` 1072-1079 [2]
- `test_empty_story_is_accepted_but_truncated_positive_argument_is_rejected` 1098-1104 [2]
