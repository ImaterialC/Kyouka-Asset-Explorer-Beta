# `tests/test_preset_capabilities_and_ui.py` — 3096L | 150.6 KB | `python_ast` (valid) | Base: `4235823` | sha256-lf:c2ba340a8320
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `PresetCapabilitiesAndUiTests` [1-6]

## Context
- **Imports:** `__future__`, `ast`, `json`, `re`, `sqlite3`, `tempfile`, `threading`, `tkinter`, `unittest`, `dataclasses`, `pathlib`, `types`, `src`; 19 deferred
- **Classes (4):**
  - `FakeValue` L53-61 [1]
  - `FakeGridWidget` L64-88 [1]
  - `FakeTreeview` L91-120 [1]
  - `PresetCapabilitiesAndUiTests(unittest.TestCase)` L123-3092 [1-6]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-505.py.txt`](01_L1-505.py.txt) | 1-505 | 23.7 | module: `__init__`..`test_capability_transitions_switch_panels_and_widget_visibility` (25) |
| 2 | [`02_L506-977.py.txt`](02_L506-977.py.txt) | 506-977 | 23.3 | PresetCapabilitiesAndUiTests: `test_non_leakage_of_hidden_unity_filters_and_cdb_exact_target_rejection`..`test_options_menu_edit_open_and_reload_aliases` (7) |
| 3 | [`03_L978-1519.py.txt`](03_L978-1519.py.txt) | 978-1519 | 26.9 | PresetCapabilitiesAndUiTests: `test_e2e_alias_reload_updates_fresh_metadata_catalog_search`..`test_flatten_checkbox_auto_suggests_prefix_and_allows_explicit_uncheck` (5) |
| 4 | [`04_L1520-2054.py.txt`](04_L1520-2054.py.txt) | 1520-2054 | 26.4 | PresetCapabilitiesAndUiTests: `test_delta_content_filtered_bundles_stay_pending_while_satisfied_targets_resolve`..`test_settings_explicit_tooltips_cover_every_control_and_survive_renames` (5) |
| 5 | [`05_L2055-2611.py.txt`](05_L2055-2611.py.txt) | 2055-2611 | 24.8 | PresetCapabilitiesAndUiTests: `test_header_video_codec_badge_warns_when_vgmstream_test_exe_missing`..`test_story_capability_survives_movie_highlight_and_failed_verification` (7) |
| 6 | [`06_L2612-3096.py.txt`](06_L2612-3096.py.txt) | 2612-3096 | 25.6 | PresetCapabilitiesAndUiTests: `test_empty_selection_restores_applied_filters_and_preserves_parked_queue`..`test_wave5a_cdb_panel_simplification_tooltips_and_neutral_browse_fallback` (5) |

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

### `class PresetCapabilitiesAndUiTests` (123-3092) [1-6]
- `test_resolve_all_six_preset_capabilities_without_label_heuristics` 124-190 [1]
- `_make_fake_panel` 192-240 [1]
- `_make_capability_app` 242-280 [1]
- `test_exact_target_and_manifest_handoff_clear_delta_selection_and_restore_capability` 282-332 [1]
- `test_manual_cdn_path_edit_transitions_from_sound_preset_to_asset_bundle` 334-373 [1]
- `test_cdb_local_action_accepts_complete_outcome_and_forwards_overwrite_opt_in` 375-442 [1]
  - `run_bg` 409-413 [1]
- `test_cdb_manifest_filter_matches_only_masterdata_assetmanifest` 444-448 [1]
- `test_capability_transitions_switch_panels_and_widget_visibility` 450-504 [1]
- `test_non_leakage_of_hidden_unity_filters_and_cdb_exact_target_rejection` 506-621 [2]
- `test_ui_modules_do_not_import_gui_and_no_tuple_pady_on_tk_label` 623-650 [2]
- `test_cdb_local_action_validates_rsa_and_runs_in_background` 652-740 [2]
  - `run_bg` 694-699 [2]
  - `run_bg_track` 721-727 [2]
- `test_cdb_toggle_sync_off_on_off` 742-788 [2]
- `test_metadata_footer_menubutton_state_sync_and_callbacks` 790-819 [2]
- `test_metadata_alias_banner_updates_outside_tree_without_shifting_iids` 821-893 [2]
  - cls `ResultList` 835-836 [2]
  - `run_bg` 866-869 [2]
- `test_options_menu_edit_open_and_reload_aliases` 895-976 [2]
- `test_e2e_alias_reload_updates_fresh_metadata_catalog_search` 978-1048 [3]
- `test_real_tk_panels_switch_and_footer_constructs_cleanly_when_display_available` 1050-1228 [3]
  - `_find_entry_idx` 1160-1167 [3]
- `test_cdb_post_download_reporting_on_skipped_stage_a_and_occupied_explicit_dir` 1230-1406 [3]
  - `run_bg` 1295-1306 [3]
- `test_cdb_c1_only_does_not_surface_deleted_temp_sqlite_path` 1408-1477 [3]
  - `run_bg` 1442-1447 [3]
  - `fake_inspect` 1451-1458 [3]
- `test_flatten_checkbox_auto_suggests_prefix_and_allows_explicit_uncheck` 1479-1518 [3]
- `test_delta_content_filtered_bundles_stay_pending_while_satisfied_targets_resolve` 1520-1692 [4]
  - cls `FakeManifest` 1613-1620 [4]
    - `__init__` 1614-1617 [4]
    - `get_files` 1619-1620 [4]
  - `run_bg` 1644-1648 [4]
  - `fake_inspect_worker` 1652-1656 [4]
- `test_legacy_delta_scope_badge_and_execution_compatibility` 1694-1768 [4]
- `test_settings_codec_auto_detect_matrix_and_non_mutation` 1770-1903 [4]
- `test_unrelated_settings_save_does_not_pin_auto_detected_codec_paths` 1905-1992 [4]
- `test_settings_explicit_tooltips_cover_every_control_and_survive_renames` 1994-2053 [4]
- `test_header_video_codec_badge_warns_when_vgmstream_test_exe_missing` 2055-2142 [5]
  - `_rel_lum` 2121-2124 [5]
  - `_contrast` 2126-2128 [5]
- `test_orphaned_roboninon_mirror_tooltip_and_helper_removed` 2144-2165 [5]
  - cls `TooltipWidget` 2149-2159 [5]
    - `__init__` 2152-2153 [5]
    - `cget` 2155-2156 [5]
    - `winfo_class` 2158-2159 [5]
- `test_visible_ui_hides_robo_ninon_while_preserving_internal_key` 2167-2204 [5]
- `test_stage2_pruned_builtin_presets_contract` 2206-2363 [5]
  - cls `FakeManifest` 2311-2323 [5]
    - `__init__` 2312-2317 [5]
    - `get_files` 2319-2323 [5]
  - cls `FakeMediaManifest` 2344-2355 [5]
    - `__init__` 2345-2349 [5]
    - `get_files` 2351-2355 [5]
- `test_real_tk_cdb_panel_renders_12_categories_toggles_and_legacy_apply` 2365-2521 [5]
- `test_completion_dialog_formats_optional_missing_category_status` 2523-2561 [5]
- `test_story_capability_survives_movie_highlight_and_failed_verification` 2563-2610 [5]
- `test_empty_selection_restores_applied_filters_and_preserves_parked_queue` 2612-2643 [6]
- `test_busy_version_event_preserves_cdb_lock_and_rejects_deselection` 2645-2674 [6]
- `test_stage3_focus_rescue_checks_unmapped_ancestor` 2676-2688 [6]
- `test_stage3_tk_inner_viewport_and_busy_transitions` 2690-2828 [6]
  - `fits` 2720-2729 [6]
  - `footer` 2731-2733 [6]
- `test_wave5a_cdb_panel_simplification_tooltips_and_neutral_browse_fallback` 2830-3092 [6]
