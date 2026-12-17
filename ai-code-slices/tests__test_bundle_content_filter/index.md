# `tests/test_bundle_content_filter.py` — 1140L | 47.1 KB | `python_ast` (valid) | Base: `9a9b0fa` | sha256-lf:a3a23df9a898
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AssetBundleInspectionTests` [1-2]

## Context
- **Imports:** `__future__`, `base64`, `json`, `struct`, `tempfile`, `unittest`, `pathlib`, `types`, `src`; 2 deferred
- **Classes (7):**
  - `FakeUnityObject` L24-55 [1]
  - `FakeUnityEnvironment` L58-60 [1]
  - `FakeParentBundle` L63-67 [1]
  - `BundleFileLazyReadTests(unittest.TestCase)` L70-299 [1]
  - `BundleContentIndexTests(unittest.TestCase)` L301-418 [1]
  - `AssetBundleInspectionTests(unittest.TestCase)` L421-1067 [1-2]
  - `StoryDeserializerTests(unittest.TestCase)` L1070-1136 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-573.py.txt`](01_L1-573.py.txt) | 1-573 | 22.9 | module: `__init__`..`test_inspection_extracts_japanese_textasset_and_monobehaviour_typetree` (23) |
| 2 | [`02_L574-1140.py.txt`](02_L574-1140.py.txt) | 574-1140 | 24.2 | AssetBundleInspectionTests: `test_inspection_parses_story_payload_into_raw_japanese_source_fields`..`test_empty_story_is_accepted_but_truncated_positive_argument_is_rejected` (18) |

## Symbols

### `class FakeUnityObject` (24-55) [1]
- `__init__` 25-47 [1]
- `peek_name` 49-51 [1]
- `read` 53-55 [1]

### `class FakeUnityEnvironment` (58-60) [1]
- `__init__` 59-60 [1]

### `class FakeParentBundle` (63-67) [1]
- `__init__` 64-67 [1]

### `class BundleFileLazyReadTests` (70-299) [1]
- `test_name_and_container_path_use_peek_without_reading_full_object` 71-97 [1]
- `test_peek_name_failure_uses_lazy_read_fallback` 99-121 [1]
  - `broken_peek_name` 112-114 [1]
- `test_assetbundle_wrapper_creation_does_not_parse_every_object` 123-151 [1]
- `test_legacy_object_without_peek_name_uses_lazy_read_fallback` 153-171 [1]
- `test_existing_output_is_skipped_without_reading_full_image_payload` 173-192 [1]
- `test_unreadable_selected_object_is_warned_and_skipped_without_output_directory` 194-218 [1]
  - cls `BrokenObject` 201-204 [1]
    - `read` 202-204 [1]
- `test_mixed_bundle_only_vetoes_cleanup_for_selected_corruption` 221-251 [1]
  - cls `BrokenObject` 225-227 [1]
    - `read` 226-227 [1]
- `test_image_format_is_allowlisted_before_bundle_output_path_creation` 253-273 [1]
- `test_normal_extraction_rejects_bundle_above_object_budget_before_wrapping` 276-299 [1]

### `class BundleContentIndexTests` (301-418) [1]
- `test_content_profiles_match_only_the_requested_object_families` 302-329 [1]
- `test_index_round_trips_by_hash_and_checks_manifest_size` 331-365 [1]
- `test_same_hash_on_different_bundle_paths_has_separate_classification` 367-408 [1]
- `test_corrupt_index_falls_back_to_unknown_without_crashing` 410-418 [1]

### `class AssetBundleInspectionTests` (421-1067) [1-2]
- `test_inspection_rejects_oversized_raw_textasset_payload_before_json_parse` 422-443 [1]
- `test_manifest_bundle_preserves_original_cdn_filename_in_storage_path` 445-461 [1]
- `test_local_bundle_keeps_its_existing_filename_and_path` 463-479 [1]
- `test_inspection_returns_searchable_metadata_for_unity_objects` 481-514 [1]
- `test_inspection_extracts_japanese_textasset_and_monobehaviour_typetree` 516-572 [1]
  - cls `FakeMonoScript` 529-532 [1]
  - cls `FakeScriptPointer` 534-536 [1]
    - `read` 535-536 [1]
- `test_inspection_parses_story_payload_into_raw_japanese_source_fields` 574-627 [2]
  - `encode_argument` 587-589 [2]
- `test_inspection_restores_unitypy_surrogateescaped_story_textasset_bytes` 629-694 [2]
  - `encode_argument` 642-647 [2]
- `test_story_payload_parse_failure_is_recorded_without_dropping_raw_bundle` 696-733 [2]
- `test_inspection_rejects_bundle_above_object_count_budget_before_reading_objects` 735-756 [2]
- `test_inspection_rejects_aggregate_japanese_text_field_budget` 758-777 [2]
- `test_inspection_rejects_aggregate_japanese_text_byte_budget` 779-801 [2]
  - cls `FakeTypetreeObject` 784-788 [2]
    - `read_typetree` 787-788 [2]
- `test_inspection_counts_images_text_story_and_spine_separately` 803-830 [2]
- `test_story_bundle_name_is_used_when_textasset_name_is_ambiguous` 832-842 [2]
- `test_storydata_extracts_without_a_prior_filename_filter_read` 844-874 [2]
- `test_storydata_truncated_positive_argument_is_preserved_as_raw` 876-909 [2]
- `test_storydata_parse_failure_preserves_raw_bytes_without_overwriting_old_backup` 911-948 [2]
- `test_storydata_parse_failure_obeys_explicit_overwrite_for_raw_backup` 950-983 [2]
- `test_spine_cysp_requires_its_own_setting` 985-1024 [2]
- `test_extract_matching_profile_ignores_images_and_spine` 1026-1067 [2]

### `class StoryDeserializerTests` (1070-1136) [2]
- `_encode_command` 1071-1079 [2]
- `test_deserializes_title_and_print_text_from_story_bytes` 1081-1097 [2]
- `test_deserializes_game_encoded_japanese_story_text` 1099-1128 [2]
  - `encode_game_argument` 1100-1102 [2]
  - `encode_game_command` 1104-1111 [2]
- `test_empty_story_is_accepted_but_truncated_positive_argument_is_rejected` 1130-1136 [2]
