# `tests/test_delta_update.py` — 1286L | 54.7 KB | `python_ast` (valid) | Base: `ed9ac07` | sha256-lf:ec4105e752d7
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ManifestDeltaTests` [1-2], `DeltaQueueTests` [2-3]

## Context
- **Imports:** `__future__`, `json`, `multiprocessing`, `sqlite3`, `tempfile`, `unittest`, `pathlib`, `types`, `src`; 12 deferred
- **Classes (3):**
  - `ManifestDeltaTests(unittest.TestCase)` L80-563 [1-2]
  - `MasterDatabaseDeltaTests(unittest.TestCase)` L566-735 [2]
  - `DeltaQueueTests(unittest.TestCase)` L738-1282 [2-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-463.py.txt`](01_L1-463.py.txt) | 1-463 | 19.8 | module: `_increment_delta_state_counter`..`test_changed_master_db_rows_export_exact_japanese_source_cells` (11) |
| 2 | [`02_L464-892.py.txt`](02_L464-892.py.txt) | 464-892 | 19.0 | ManifestDeltaTests: `test_rows_without_declared_primary_keys_keep_stable_rowid_delta_identity`..`test_event_and_unit_filters_keep_unselected_pending_targets` (13) |
| 3 | [`03_L893-1286.py.txt`](03_L893-1286.py.txt) | 893-1286 | 15.9 | DeltaQueueTests: `test_unmatched_master_db_changes_are_retained_until_a_cdn_candidate_appears`..`test_failed_download_does_not_clear_pending_delta_targets` (9) |

## Symbols

### `module`
- `_increment_delta_state_counter` 28-55 [1]
- `target` 58-77 [1]

### `class ManifestDeltaTests` (80-563) [1-2]
- `test_corrupt_delta_state_is_preserved_instead_of_reset` 81-95 [1]
- `test_malformed_delta_queue_structure_is_preserved` 97-122 [1]
- `test_changed_old_master_key_moves_to_recent_retention_tail` 124-190 [1]
  - `create` 130-145 [1]
- `test_missing_master_table_does_not_abort_other_translation_exports` 192-223 [1]
- `test_delta_discovery_omits_master_data_and_keeps_original_media_paths` 225-279 [1]
  - cls `Manifest` 229-242 [1]
  - cls `SoundManifest` 244-256 [1]
  - cls `MovieManifest` 258-270 [1]
- `test_legacy_master_data_is_purged_without_removals_or_queue_loss` 281-314 [1]
- `test_delta_filters_direct_inputs_and_cached_baseline_before_diff` 316-328 [1]
- `test_delta_uses_manifest_path_identity_and_hash_size_not_name_only` 330-347 [1]
- `test_changed_master_db_rows_export_exact_japanese_source_cells` 349-462 [1]
  - `create` 355-386 [1]
- `test_rows_without_declared_primary_keys_keep_stable_rowid_delta_identity` 464-505 [2]
  - `create` 470-482 [2]
- `test_export_succeeds_with_zero_japanese_entries_and_skips_deleted_rows` 507-556 [2]
- `test_size_change_is_a_delta_even_when_hash_is_unchanged` 559-563 [2]

### `class MasterDatabaseDeltaTests` (566-735) [2]
- `_create_database` 567-581 [2]
- `test_snapshot_detects_new_and_changed_typed_unit_event_records` 583-615 [2]
- `test_action_ids_and_navigation_comment_ids_are_not_misclassified_as_unit_or_event` 617-661 [2]
- `test_classification_uses_current_typed_master_ids` 663-685 [2]
- `test_story_detail_snapshot_captures_story_id_for_scoped_candidate_check` 687-708 [2]
- `test_changed_record_ids_tag_only_exact_numeric_candidates` 710-735 [2]

### `class DeltaQueueTests` (738-1282) [2-3]
- `_create_database` 739-756 [2]
- `test_delta_state_transactions_are_serialized_across_processes` 758-824 [2]
- `test_initial_run_sets_baseline_without_claiming_everything_is_new` 826-842 [2]
- `test_event_and_unit_filters_keep_unselected_pending_targets` 844-891 [2]
- `test_unmatched_master_db_changes_are_retained_until_a_cdn_candidate_appears` 893-946 [3]
- `test_pending_changed_target_keeps_redownload_reason_and_evidence` 948-969 [3]
- `test_recent_master_db_ids_classify_cdn_assets_arriving_in_a_later_version` 971-1020 [3]
- `test_unmatched_master_db_identifier_queue_does_not_drop_large_updates` 1022-1064 [3]
- `test_master_db_table_truncation_is_reported_and_not_diffed_as_complete` 1066-1107 [3]
- `test_master_translation_rows_remain_pending_until_export_is_confirmed` 1109-1166 [3]
- `test_new_cdn_targets_are_tagged_for_existing_unit_and_event_ids` 1168-1205 [3]
- `test_master_translation_queue_waits_for_successful_export_confirmation` 1207-1246 [3]
- `test_failed_download_does_not_clear_pending_delta_targets` 1248-1282 [3]
