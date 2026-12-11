# `tests/test_preset_capabilities_and_ui.py` — 2464L | 117.0 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:f3a365a2d550
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `PresetCapabilitiesAndUiTests` [1-5]

## Context
- **Imports:** `__future__`, `ast`, `json`, `re`, `sqlite3`, `tempfile`, `threading`, `tkinter`, `unittest`, `dataclasses`, `pathlib`, `types`, `src`; 19 deferred
- **Classes (4):**
  - `FakeValue` L44-52 [1]
  - `FakeGridWidget` L55-79 [1]
  - `FakeTreeview` L82-111 [1]
  - `PresetCapabilitiesAndUiTests(unittest.TestCase)` L114-2460 [1-5]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-483.py.txt`](01_L1-483.py.txt) | 1-483 | 22.6 | module: `__init__`..`test_capability_transitions_switch_panels_and_widget_visibility` (25) |
| 2 | [`02_L484-950.py.txt`](02_L484-950.py.txt) | 484-950 | 22.9 | PresetCapabilitiesAndUiTests: `test_non_leakage_of_hidden_unity_filters_and_cdb_exact_target_rejection`..`test_options_menu_edit_open_and_reload_aliases` (7) |
| 3 | [`03_L951-1444.py.txt`](03_L951-1444.py.txt) | 951-1444 | 24.3 | PresetCapabilitiesAndUiTests: `test_e2e_alias_reload_updates_fresh_metadata_catalog_search`..`test_cdb_c1_only_does_not_surface_deleted_temp_sqlite_path` (4) |
| 4 | [`04_L1445-1927.py.txt`](04_L1445-1927.py.txt) | 1445-1927 | 22.9 | PresetCapabilitiesAndUiTests: `test_flatten_checkbox_auto_suggests_prefix_and_allows_explicit_uncheck`..`test_settings_explicit_tooltips_cover_every_control_and_survive_renames` (5) |
| 5 | [`05_L1928-2464.py.txt`](05_L1928-2464.py.txt) | 1928-2464 | 24.3 | PresetCapabilitiesAndUiTests: `test_stage2_pruned_builtin_presets_contract`..`test_wave5a_cdb_panel_simplification_tooltips_and_neutral_browse_fallback` (4) |

## Symbols

### `class FakeValue` (44-52) [1]
- `__init__` 45-46 [1]
- `get` 48-49 [1]
- `set` 51-52 [1]

### `class FakeGridWidget` (55-79) [1]
- `__init__` 56-61 [1]
- `grid` 63-65 [1]
- `grid_remove` 67-68 [1]
- `configure` 70-73 [1]
- `winfo_ismapped` 75-76 [1]
- `winfo_exists` 78-79 [1]

### `class FakeTreeview` (82-111) [1]
- `__init__` 83-87 [1]
- `selection` 89-90 [1]
- `selection_set` 92-93 [1]
- `selection_remove` 95-97 [1]
- `get_children` 99-100 [1]
- `delete` 102-104 [1]
- `insert` 106-108 [1]
- `focus` 110-111 [1]

### `class PresetCapabilitiesAndUiTests` (114-2460) [1-5]
- `test_resolve_all_six_preset_capabilities_without_label_heuristics` 115-181 [1]
- `_make_fake_panel` 183-222 [1]
- `_make_capability_app` 224-263 [1]
- `test_exact_target_and_manifest_handoff_clear_delta_selection_and_restore_capability` 265-315 [1]
- `test_manual_cdn_path_edit_transitions_from_sound_preset_to_asset_bundle` 317-351 [1]
- `test_cdb_local_action_accepts_complete_outcome_and_forwards_overwrite_opt_in` 353-420 [1]
  - `run_bg` 387-391 [1]
- `test_cdb_manifest_filter_matches_only_masterdata_assetmanifest` 422-426 [1]
- `test_capability_transitions_switch_panels_and_widget_visibility` 428-482 [1]
- `test_non_leakage_of_hidden_unity_filters_and_cdb_exact_target_rejection` 484-594 [2]
- `test_ui_modules_do_not_import_gui_and_no_tuple_pady_on_tk_label` 596-623 [2]
- `test_cdb_local_action_validates_rsa_and_runs_in_background` 625-713 [2]
  - `run_bg` 667-672 [2]
  - `run_bg_track` 694-700 [2]
- `test_cdb_toggle_sync_off_on_off` 715-761 [2]
- `test_metadata_footer_menubutton_state_sync_and_callbacks` 763-792 [2]
- `test_metadata_alias_banner_updates_outside_tree_without_shifting_iids` 794-866 [2]
  - cls `ResultList` 808-809 [2]
  - `run_bg` 839-842 [2]
- `test_options_menu_edit_open_and_reload_aliases` 868-949 [2]
- `test_e2e_alias_reload_updates_fresh_metadata_catalog_search` 951-1021 [3]
- `test_real_tk_panels_switch_and_footer_constructs_cleanly_when_display_available` 1023-1195 [3]
  - `_find_entry_idx` 1133-1140 [3]
- `test_cdb_post_download_reporting_on_skipped_stage_a_and_occupied_explicit_dir` 1197-1372 [3]
  - `run_bg` 1261-1272 [3]
- `test_cdb_c1_only_does_not_surface_deleted_temp_sqlite_path` 1374-1443 [3]
  - `run_bg` 1408-1413 [3]
  - `fake_inspect` 1417-1424 [3]
- `test_flatten_checkbox_auto_suggests_prefix_and_allows_explicit_uncheck` 1445-1484 [4]
- `test_delta_content_filtered_bundles_stay_pending_while_satisfied_targets_resolve` 1486-1658 [4]
  - cls `FakeManifest` 1579-1586 [4]
    - `__init__` 1580-1583 [4]
    - `get_files` 1585-1586 [4]
  - `run_bg` 1610-1614 [4]
  - `fake_inspect_worker` 1618-1622 [4]
- `test_legacy_delta_scope_badge_and_execution_compatibility` 1660-1734 [4]
- `test_settings_codec_auto_detect_matrix_and_non_mutation` 1736-1864 [4]
- `test_settings_explicit_tooltips_cover_every_control_and_survive_renames` 1866-1926 [4]
- `test_stage2_pruned_builtin_presets_contract` 1928-2085 [5]
  - cls `FakeManifest` 2033-2045 [5]
    - `__init__` 2034-2039 [5]
    - `get_files` 2041-2045 [5]
  - cls `FakeMediaManifest` 2066-2077 [5]
    - `__init__` 2067-2071 [5]
    - `get_files` 2073-2077 [5]
- `test_real_tk_cdb_panel_renders_10_categories_toggles_and_legacy_apply` 2087-2194 [5]
- `test_completion_dialog_formats_optional_missing_category_status` 2196-2234 [5]
- `test_wave5a_cdb_panel_simplification_tooltips_and_neutral_browse_fallback` 2236-2460 [5]
