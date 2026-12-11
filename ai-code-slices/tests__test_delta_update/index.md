# `tests/test_delta_update.py` — 1200L | 50.1 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:00e73444303d
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `DeltaQueueTests` [2-3]

## Context
- **Imports:** `__future__`, `json`, `multiprocessing`, `sqlite3`, `tempfile`, `unittest`, `pathlib`, `src`; 12 deferred
- **Classes (3):**
  - `ManifestDeltaTests(unittest.TestCase)` L77-477 [1]
  - `MasterDatabaseDeltaTests(unittest.TestCase)` L480-649 [2]
  - `DeltaQueueTests(unittest.TestCase)` L652-1196 [2-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-479.py.txt`](01_L1-479.py.txt) | 1-479 | 19.8 | module: `_increment_delta_state_counter`..`test_size_change_is_a_delta_even_when_hash_is_unchanged` (12) |
| 2 | [`02_L480-861.py.txt`](02_L480-861.py.txt) | 480-861 | 16.7 | module: `_create_database`..`test_unmatched_master_db_changes_are_retained_until_a_cdn_candidate_appears` (11) |
| 3 | [`03_L862-1200.py.txt`](03_L862-1200.py.txt) | 862-1200 | 13.6 | DeltaQueueTests: `test_pending_changed_target_keeps_redownload_reason_and_evidence`..`test_failed_download_does_not_clear_pending_delta_targets` (8) |

## Symbols

### `module`
- `_increment_delta_state_counter` 25-52 [1]
- `target` 55-74 [1]

### `class ManifestDeltaTests` (77-477) [1]
- `test_corrupt_delta_state_is_preserved_instead_of_reset` 78-92 [1]
- `test_malformed_delta_queue_structure_is_preserved` 94-119 [1]
- `test_changed_old_master_key_moves_to_recent_retention_tail` 121-187 [1]
  - `create` 127-142 [1]
- `test_missing_master_table_does_not_abort_other_translation_exports` 189-220 [1]
- `test_delta_targets_use_original_sound_and_movie_cdn_paths` 222-259 [1]
  - cls `SoundManifest` 226-238 [1]
  - cls `MovieManifest` 240-252 [1]
- `test_delta_uses_manifest_path_identity_and_hash_size_not_name_only` 261-278 [1]
- `test_changed_master_db_rows_export_exact_japanese_source_cells` 280-387 [1]
  - `create` 286-317 [1]
- `test_rows_without_declared_primary_keys_keep_stable_rowid_delta_identity` 389-430 [1]
  - `create` 395-407 [1]
- `test_export_succeeds_with_zero_japanese_entries_and_skips_deleted_rows` 432-470 [1]
- `test_size_change_is_a_delta_even_when_hash_is_unchanged` 473-477 [1]

### `class MasterDatabaseDeltaTests` (480-649) [2]
- `_create_database` 481-495 [2]
- `test_snapshot_detects_new_and_changed_typed_unit_event_records` 497-529 [2]
- `test_action_ids_and_navigation_comment_ids_are_not_misclassified_as_unit_or_event` 531-575 [2]
- `test_classification_uses_current_typed_master_ids` 577-599 [2]
- `test_story_detail_snapshot_captures_story_id_for_scoped_candidate_check` 601-622 [2]
- `test_changed_record_ids_tag_only_exact_numeric_candidates` 624-649 [2]

### `class DeltaQueueTests` (652-1196) [2-3]
- `_create_database` 653-670 [2]
- `test_delta_state_transactions_are_serialized_across_processes` 672-738 [2]
- `test_initial_run_sets_baseline_without_claiming_everything_is_new` 740-756 [2]
- `test_event_and_unit_filters_keep_unselected_pending_targets` 758-805 [2]
- `test_unmatched_master_db_changes_are_retained_until_a_cdn_candidate_appears` 807-860 [2]
- `test_pending_changed_target_keeps_redownload_reason_and_evidence` 862-883 [3]
- `test_recent_master_db_ids_classify_cdn_assets_arriving_in_a_later_version` 885-934 [3]
- `test_unmatched_master_db_identifier_queue_does_not_drop_large_updates` 936-978 [3]
- `test_master_db_table_truncation_is_reported_and_not_diffed_as_complete` 980-1021 [3]
- `test_master_translation_rows_remain_pending_until_export_is_confirmed` 1023-1080 [3]
- `test_new_cdn_targets_are_tagged_for_existing_unit_and_event_ids` 1082-1119 [3]
- `test_master_translation_queue_waits_for_successful_export_confirmation` 1121-1160 [3]
- `test_failed_download_does_not_clear_pending_delta_targets` 1162-1196 [3]
