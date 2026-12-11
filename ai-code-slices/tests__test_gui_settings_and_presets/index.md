# `tests/test_gui_settings_and_presets.py` — 1398L | 60.1 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:002cc21a6e14
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `GuiSettingsAndPresetTests` [1-3]

## Context
- **Imports:** `__future__`, `queue`, `tempfile`, `threading`, `unittest`, `pathlib`, `types`, `src`; 7 deferred
- **Classes (3):**
  - `FakeValue` L26-34 [1]
  - `FakeBusyWidget` L37-82 [1]
  - `GuiSettingsAndPresetTests(unittest.TestCase)` L85-1394 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-479.py.txt`](01_L1-479.py.txt) | 1-479 | 20.2 | module: `__init__`..`test_video_preset_requires_live_verification_before_changing_filters` (26) |
| 2 | [`02_L480-941.py.txt`](02_L480-941.py.txt) | 480-941 | 19.5 | GuiSettingsAndPresetTests: `test_filter_validation_accepts_the_new_cdn_path_field`..`test_empty_metadata_query_prompts_to_browse_selected_category` (23) |
| 3 | [`03_L942-1398.py.txt`](03_L942-1398.py.txt) | 942-1398 | 20.3 | GuiSettingsAndPresetTests: `test_cancelled_empty_metadata_browse_does_not_start_search`..`test_legacy_user_presets_coexist_nondestructively_with_stage2_builtins` (12) |

## Symbols

### `class FakeValue` (26-34) [1]
- `__init__` 27-28 [1]
- `get` 30-31 [1]
- `set` 33-34 [1]

### `class FakeBusyWidget` (37-82) [1]
- `__init__` 38-43 [1]
- `winfo_children` 45-46 [1]
- `winfo_class` 48-49 [1]
- `winfo_exists` 51-52 [1]
- `instate` 54-60 [1]
- `state` 62-73 [1]
- `cget` 75-78 [1]
- `configure` 80-82 [1]

### `class GuiSettingsAndPresetTests` (85-1394) [1-3]
- `test_control_events_survive_a_full_activity_queue` 86-101 [1]
- `test_control_event_is_processed_after_stale_activity_updates` 103-120 [1]
- `test_queue_poll_reschedules_when_a_control_callback_raises` 122-141 [1]
  - `broken_callback` 132-133 [1]
- `test_busy_state_locks_actions_but_preserves_cancel_and_save_log` 143-178 [1]
- `test_background_task_can_switch_to_activity_log_before_start` 180-199 [1]
- `test_log_tab_has_a_specific_hover_explanation` 201-211 [1]
- `test_busy_state_blocks_direct_queue_filter_preset_and_log_mutations` 213-237 [1]
- `test_save_settings_persists_and_applies_selected_output_directory` 239-307 [1]
- `test_exact_bundle_target_uses_all_content_without_mutating_saved_settings` 309-323 [1]
- `test_audio_and_video_exact_targets_keep_user_bundle_content_profile` 325-339 [1]
- `test_master_db_update_closes_cached_connection_before_replacing_database` 341-380 [1]
- `test_master_db_status_reports_bundled_snapshot_when_active_file_is_missing` 382-401 [1]
- `test_exact_target_handoff_returns_to_download_workspace` 403-410 [1]
- `test_sending_manifest_to_download_clears_old_preset_selection` 412-443 [1]
- `test_video_preset_requires_live_verification_before_changing_filters` 445-478 [1]
- `test_filter_validation_accepts_the_new_cdn_path_field` 480-493 [2]
- `test_filter_fields_keep_explicit_scopes_without_hidden_extra_join` 495-511 [2]
- `test_video_scope_explains_raw_download_vs_mp4_conversion` 513-518 [2]
- `test_describe_filter_scope_handles_mixed_manifests_audio_acb_and_cdn_roots` 520-541 [2]
- `test_all_cdn_paths_preset_clears_target_filters_and_bundle_content_limits` 543-576 [2]
- `test_manual_filter_edit_clears_stale_preset_selection` 578-591 [2]
- `test_manual_edit_during_preset_application_keeps_verified_selection` 593-604 [2]
- `test_expected_preset_no_match_clears_selection_and_preserves_filters` 607-635 [2]
- `test_preset_tooltip_shows_last_verification_status` 637-648 [2]
- `test_double_clicking_preset_triggers_verification_and_application` 651-672 [2]
- `test_delta_review_paginates_large_target_lists_without_truncating_counts` 674-695 [2]
- `test_manifest_inspect_paging_searches_original_cdn_path` 697-708 [2]
- `test_delta_review_search_with_no_matches_returns_an_empty_page` 710-725 [2]
- `test_delta_review_search_and_page_clamping_are_consistent` 727-756 [2]
- `test_help_menu_commands_have_beginner_tooltips` 758-771 [2]
- `test_preview_display_rows_include_every_real_target` 773-809 [2]
- `test_start_preview_switches_to_main_preview_tab_before_running` 811-831 [2]
- `test_master_db_status_has_compact_visible_state_and_tooltip_details` 833-851 [2]
- `test_missing_master_db_disables_metadata_actions_but_shows_install_guidance` 854-877 [2]
- `test_installed_master_db_hides_missing_notice_and_reenables_metadata` 879-894 [2]
- `test_metadata_category_only_shows_skill_level_for_unit_skills` 896-906 [2]
- `test_specific_unit_category_shows_dynamic_unit_picker` 909-926 [2]
- `test_empty_metadata_query_prompts_to_browse_selected_category` 928-940 [2]
- `test_cancelled_empty_metadata_browse_does_not_start_search` 942-953 [3]
- `test_specific_unit_search_passes_selected_database_unit_id` 955-982 [3]
- `test_metadata_queue_keeps_exact_path_and_hash_targets` 984-1018 [3]
- `test_metadata_queue_identity_includes_hash` 1020-1028 [3]
- `test_delta_download_handoff_forwards_user_profile_conversions_and_authoritative_refresh` 1031-1117 [3]
  - `run_task` 1057-1060 [3]
- `test_master_db_update_routes_failure_through_custom_error_handler` 1119-1170 [3]
  - `run_task` 1143-1151 [3]
- `test_saved_preset_round_trip_restores_selected_cdn_path_in_gui` 1172-1258 [3]
- `test_failed_queue_refresh_reports_recovery_error_without_crashing` 1261-1276 [3]
- `test_retry_button_reports_corrupt_queue_and_does_not_start_worker` 1278-1294 [3]
- `test_cancelled_version_detection_does_not_mark_unverified_result_ready` 1298-1325 [3]
  - `capture_worker` 1311-1313 [3]
- `test_cancelled_version_detection_keeps_an_existing_cached_version` 1327-1353 [3]
  - `capture_worker` 1340-1341 [3]
- `test_legacy_user_presets_coexist_nondestructively_with_stage2_builtins` 1355-1394 [3]
