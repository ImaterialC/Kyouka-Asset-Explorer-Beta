# `tests/test_explorer_tab.py` — 2254L | 104.8 KB | `python_ast` (valid) | Base: `ed9ac07` | sha256-lf:d82a3d24c9ec
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ExplorerTabHeadlessTests` [1-5]

## Context
- **Imports:** `__future__`, `ast`, `random`, `re`, `threading`, `time`, `tkinter`, `unittest`, `pathlib`, `types`, `src`; 10 deferred
- **Classes (4):**
  - `_FakeVar` L26-34 [1]
  - `_FakeWidget` L37-64 [1]
  - `_FakeTree` L67-183 [1]
  - `ExplorerTabHeadlessTests(unittest.TestCase)` L239-2250 [1-5]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-421.py.txt`](01_L1-421.py.txt) | 1-421 | 15.7 | module: `__init__`..`test_checkbox_interaction_updates_tri_state_markers_and_selection_bar` (31) |
| 2 | [`02_L422-844.py.txt`](02_L422-844.py.txt) | 422-844 | 19.1 | ExplorerTabHeadlessTests: `test_gui_send_selection_handoff_routes_single_multi_cdb_mixed_and_large_batch`..`test_tree_click_double_click_and_keyboard_gestures` (7) |
| 3 | [`03_L845-1297.py.txt`](03_L845-1297.py.txt) | 845-1297 | 21.5 | ExplorerTabHeadlessTests: `test_single_standard_unmocked_clears_delta_cdb_locks_and_cdb_fallback`..`test_filtered_navigation_matrix_traces_and_set_tree_hygiene` (6) |
| 4 | [`04_L1298-1813.py.txt`](04_L1298-1813.py.txt) | 1298-1813 | 24.1 | ExplorerTabHeadlessTests: `test_primary_column_first_click_flip_raw_toggle_and_breadcrumbs`..`test_real_tk_narrow_980x680_and_150_dpi_geometry` (7) |
| 5 | [`05_L1814-2254.py.txt`](05_L1814-2254.py.txt) | 1814-2254 | 24.3 | ExplorerTabHeadlessTests: `test_wave5a_5c_explorer_tooltips_and_1px_contrast_borders`..`test_polish_real_tk_15_variants_overflow_150_dpi_and_active_chip_style` (5) |

## Symbols

### `module`
- `_make_headless_explorer_widgets` 186-236 [1]

### `class _FakeVar` (26-34) [1]
- `__init__` 27-28 [1]
- `get` 30-31 [1]
- `set` 33-34 [1]

### `class _FakeWidget` (37-64) [1]
- `__init__` 38-44 [1]
- `grid` 46-47 [1]
- `grid_remove` 49-50 [1]
- `configure` 52-55 [1]
- `after` 57-61 [1]
- `after_cancel` 63-64 [1]

### `class _FakeTree` (67-183) [1]
- `__init__` 70-84 [1]
- `reset_call_counts` 86-90 [1]
- `exists` 92-94 [1]
- `insert` 96-122 [1]
- `delete` 124-135 [1]
- `get_children` 137-138 [1]
- `item` 140-146 [1]
- `focus` 148-151 [1]
- `focus_set` 153-154 [1]
- `selection_set` 156-160 [1]
- `selection` 162-163 [1]
- `see` 165-166 [1]
- `heading` 168-171 [1]
- `column` 173-174 [1]
- `configure` 176-177 [1]
- `cget` 179-180 [1]
- `yview_moveto` 182-183 [1]

### `class ExplorerTabHeadlessTests` (239-2250) [1-5]
- `test_explorer_tab_decoupling_and_gui_safety_guards` 240-286 [1]
- `test_left_folders_only_and_right_fixed_window_pagination` 288-348 [1]
- `test_alias_banner_stays_outside_treeview` 350-382 [1]
- `test_checkbox_interaction_updates_tri_state_markers_and_selection_bar` 384-420 [1]
- `test_gui_send_selection_handoff_routes_single_multi_cdb_mixed_and_large_batch` 422-522 [2]
- `test_gui_explorer_manifest_load_uses_background_worker_and_drops_stale_tokens` 524-580 [2]
  - `_fake_run_in_background` 536-539 [2]
- `test_gui_alias_reload_and_settings_reset_invalidate_explorer_alias_cache` 582-616 [2]
- `test_50k_right_pane_click_stress_is_bounded` 618-683 [2]
- `test_start_load_explorer_manifests_busy_token_guard_show_log_false_and_cancel_error` 685-735 [2]
  - `_fake_run` 699-703 [2]
- `test_busy_lock_prevents_checkbox_re_enabling_and_resyncs_on_unlock` 737-776 [2]
- `test_tree_click_double_click_and_keyboard_gestures` 778-843 [2]
- `test_single_standard_unmocked_clears_delta_cdb_locks_and_cdb_fallback` 845-897 [3]
- `test_browse_explorer_focus_is_deferred_and_respects_tab_changes` 899-917 [3]
- `test_set_tree_version_selection_persistence_and_reset_tree` 919-984 [3]
- `test_navigation_back_up_breadcrumb_state_machine` 989-1056 [3]
- `test_global_search_cross_root_and_folder_narrowing_transitions` 1058-1161 [3]
- `test_filtered_navigation_matrix_traces_and_set_tree_hygiene` 1163-1296 [3]
- `test_primary_column_first_click_flip_raw_toggle_and_breadcrumbs` 1298-1407 [4]
- `test_zero_auto_download_on_navigation_paging_sort_filter_reload` 1409-1437 [4]
- `test_checkbox_toggle_updates_in_place_without_reinsert` 1439-1464 [4]
- `test_raw_path_toggle_in_place_preserves_history_page_selection` 1466-1497 [4]
- `test_pure_geometry_helpers_and_icon_specs_wcag_contrast` 1499-1569 [4]
  - `_rel_lum` 1520-1523 [4]
  - `_contrast` 1525-1528 [4]
- `test_real_tk_two_pane_icons_dpi_smoke` 1571-1726 [4]
- `test_real_tk_narrow_980x680_and_150_dpi_geometry` 1728-1812 [4]
- `test_wave5a_5c_explorer_tooltips_and_1px_contrast_borders` 1814-1955 [5]
- `test_stage1_chip_layout_helper_and_state_machine_sync` 1957-2021 [5]
- `test_stage1_real_tk_chips_variants_banner_980x680_and_150_dpi` 2023-2085 [5]
- `test_polish_what_chip_lock_variant_tristate_sync_and_hatsune_event_clear` 2087-2184 [5]
- `test_polish_real_tk_15_variants_overflow_150_dpi_and_active_chip_style` 2186-2250 [5]
