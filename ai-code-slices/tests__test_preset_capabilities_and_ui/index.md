# `tests/test_preset_capabilities_and_ui.py` — 3142L | 152.8 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:968d051e2159
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `PresetCapabilitiesAndUiTests` [1-7]

## Context
- **Imports:** `__future__`, `ast`, `json`, `re`, `sqlite3`, `tempfile`, `threading`, `tkinter`, `unittest`, `dataclasses`, `pathlib`, `types`, `src`; 19 deferred
- **Classes (4):**
  - `FakeValue` L53-61 [1]
  - `FakeGridWidget` L64-88 [1]
  - `FakeTreeview` L91-120 [1]
  - `PresetCapabilitiesAndUiTests(unittest.TestCase)` L123-3138 [1-7]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-443.py.txt`](01_L1-443.py.txt) | 1-443 | 20.5 | module: `__init__`..`test_cdb_local_action_accepts_complete_outcome_and_forwards_overwrite_opt_in` (23) |
| 2 | [`02_L444-866.py.txt`](02_L444-866.py.txt) | 444-866 | 21.1 | PresetCapabilitiesAndUiTests: `test_cdb_manifest_filter_matches_only_masterdata_assetmanifest`..`test_metadata_footer_menubutton_state_sync_and_callbacks` (8) |
| 3 | [`03_L867-1275.py.txt`](03_L867-1275.py.txt) | 867-1275 | 19.7 | PresetCapabilitiesAndUiTests: `test_metadata_alias_banner_updates_outside_tree_without_shifting_iids`..`test_real_tk_panels_switch_and_footer_constructs_cleanly_when_display_available` (4) |
| 4 | [`04_L1276-1739.py.txt`](04_L1276-1739.py.txt) | 1276-1739 | 21.9 | PresetCapabilitiesAndUiTests: `test_cdb_post_download_reporting_on_skipped_stage_a_and_occupied_explicit_dir`..`test_delta_content_filtered_bundles_stay_pending_while_satisfied_targets_resolve` (4) |
| 5 | [`05_L1740-2212.py.txt`](05_L1740-2212.py.txt) | 1740-2212 | 24.6 | PresetCapabilitiesAndUiTests: `test_legacy_delta_scope_badge_and_execution_compatibility`..`test_orphaned_roboninon_mirror_tooltip_and_helper_removed` (6) |
| 6 | [`06_L2213-2690.py.txt`](06_L2213-2690.py.txt) | 2213-2690 | 21.3 | PresetCapabilitiesAndUiTests: `test_visible_ui_hides_robo_ninon_while_preserving_internal_key`..`test_empty_selection_restores_applied_filters_and_preserves_parked_queue` (6) |
| 7 | [`07_L2691-3142.py.txt`](07_L2691-3142.py.txt) | 2691-3142 | 23.6 | PresetCapabilitiesAndUiTests: `test_busy_version_event_preserves_cdb_lock_and_rejects_deselection`..`test_wave5a_cdb_panel_simplification_tooltips_and_neutral_browse_fallback` (4) |

## Symbols

### `class FakeValue` (53-61) [1]
- `__init__` 54-55 [1]
- `get` 57-58 [1]
- `set` 60-61 [1]

### `class FakeGridWidget` (64-88) [1]
- `__init__` 65-70 [1]
- `grid` 72-74 [1]
- `grid_remove` 76-77 [1]
- `configure` 79-82 [1]
- `winfo_ismapped` 84-85 [1]
- `winfo_exists` 87-88 [1]

### `class FakeTreeview` (91-120) [1]
- `__init__` 92-96 [1]
- `selection` 98-99 [1]
- `selection_set` 101-102 [1]
- `selection_remove` 104-106 [1]
- `get_children` 108-109 [1]
- `delete` 111-113 [1]
- `insert` 115-117 [1]
- `focus` 119-120 [1]

### `class PresetCapabilitiesAndUiTests` (123-3138) [1-7]
- `test_resolve_all_six_preset_capabilities_without_label_heuristics` 124-190 [1]
- `_make_fake_panel` 192-240 [1]
- `_make_capability_app` 242-280 [1]
- `test_exact_target_and_manifest_handoff_clear_delta_selection_and_restore_capability` 282-332 [1]
- `test_manual_cdn_path_edit_transitions_from_sound_preset_to_asset_bundle` 334-373 [1]
- `test_cdb_local_action_accepts_complete_outcome_and_forwards_overwrite_opt_in` 375-442 [1]
  - `run_bg` 409-413 [1]
- `test_cdb_manifest_filter_matches_only_masterdata_assetmanifest` 444-448 [2]
- `test_capability_transitions_switch_panels_and_widget_visibility` 450-504 [2]
- `test_non_leakage_of_hidden_unity_filters_and_cdb_exact_target_rejection` 506-621 [2]
- `test_tooltip_modules_stay_light_and_localized` 623-667 [2]
- `test_ui_modules_do_not_import_gui_and_no_tuple_pady_on_tk_label` 669-696 [2]
- `test_cdb_local_action_validates_rsa_and_runs_in_background` 698-786 [2]
  - `run_bg` 740-745 [2]
  - `run_bg_track` 767-773 [2]
- `test_cdb_toggle_sync_off_on_off` 788-834 [2]
- `test_metadata_footer_menubutton_state_sync_and_callbacks` 836-865 [2]
- `test_metadata_alias_banner_updates_outside_tree_without_shifting_iids` 867-939 [3]
  - cls `ResultList` 881-882 [3]
  - `run_bg` 912-915 [3]
- `test_options_menu_edit_open_and_reload_aliases` 941-1022 [3]
- `test_e2e_alias_reload_updates_fresh_metadata_catalog_search` 1024-1094 [3]
- `test_real_tk_panels_switch_and_footer_constructs_cleanly_when_display_available` 1096-1274 [3]
  - `_find_entry_idx` 1206-1213 [3]
- `test_cdb_post_download_reporting_on_skipped_stage_a_and_occupied_explicit_dir` 1276-1452 [4]
  - `run_bg` 1341-1352 [4]
- `test_cdb_c1_only_does_not_surface_deleted_temp_sqlite_path` 1454-1523 [4]
  - `run_bg` 1488-1493 [4]
  - `fake_inspect` 1497-1504 [4]
- `test_flatten_checkbox_auto_suggests_prefix_and_allows_explicit_uncheck` 1525-1564 [4]
- `test_delta_content_filtered_bundles_stay_pending_while_satisfied_targets_resolve` 1566-1738 [4]
  - cls `FakeManifest` 1659-1666 [4]
    - `__init__` 1660-1663 [4]
    - `get_files` 1665-1666 [4]
  - `run_bg` 1690-1694 [4]
  - `fake_inspect_worker` 1698-1702 [4]
- `test_legacy_delta_scope_badge_and_execution_compatibility` 1740-1814 [5]
- `test_settings_codec_auto_detect_matrix_and_non_mutation` 1816-1949 [5]
- `test_unrelated_settings_save_does_not_pin_auto_detected_codec_paths` 1951-2038 [5]
- `test_settings_explicit_tooltips_cover_every_control_and_survive_renames` 2040-2099 [5]
- `test_header_video_codec_badge_warns_when_vgmstream_test_exe_missing` 2101-2188 [5]
  - `_rel_lum` 2167-2170 [5]
  - `_contrast` 2172-2174 [5]
- `test_orphaned_roboninon_mirror_tooltip_and_helper_removed` 2190-2211 [5]
  - cls `TooltipWidget` 2195-2205 [5]
    - `__init__` 2198-2199 [5]
    - `cget` 2201-2202 [5]
    - `winfo_class` 2204-2205 [5]
- `test_visible_ui_hides_robo_ninon_while_preserving_internal_key` 2213-2250 [6]
- `test_stage2_pruned_builtin_presets_contract` 2252-2409 [6]
  - cls `FakeManifest` 2357-2369 [6]
    - `__init__` 2358-2363 [6]
    - `get_files` 2365-2369 [6]
  - cls `FakeMediaManifest` 2390-2401 [6]
    - `__init__` 2391-2395 [6]
    - `get_files` 2397-2401 [6]
- `test_real_tk_cdb_panel_renders_12_categories_toggles_and_legacy_apply` 2411-2567 [6]
- `test_completion_dialog_formats_optional_missing_category_status` 2569-2607 [6]
- `test_story_capability_survives_movie_highlight_and_failed_verification` 2609-2656 [6]
- `test_empty_selection_restores_applied_filters_and_preserves_parked_queue` 2658-2689 [6]
- `test_busy_version_event_preserves_cdb_lock_and_rejects_deselection` 2691-2720 [7]
- `test_stage3_focus_rescue_checks_unmapped_ancestor` 2722-2734 [7]
- `test_stage3_tk_inner_viewport_and_busy_transitions` 2736-2874 [7]
  - `fits` 2766-2775 [7]
  - `footer` 2777-2779 [7]
- `test_wave5a_cdb_panel_simplification_tooltips_and_neutral_browse_fallback` 2876-3138 [7]
