# `tests/test_explorer_tab.py` — 2233L | 103.7 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:946c4e08fbbd
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ExplorerTabHeadlessTests` [1-5]

## Context
- **Imports:** `__future__`, `ast`, `random`, `re`, `threading`, `time`, `tkinter`, `unittest`, `pathlib`, `types`, `src`; 10 deferred
- **Classes (4):**
  - `_FakeVar` L26-34 [1]
  - `_FakeWidget` L37-64 [1]
  - `_FakeTree` L67-183 [1]
  - `ExplorerTabHeadlessTests(unittest.TestCase)` L239-2229 [1-5]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-421.py.txt`](01_L1-421.py.txt) | 1-421 | 15.7 | module: `__init__`..`test_checkbox_interaction_updates_tri_state_markers_and_selection_bar` (31) |
| 2 | [`02_L422-897.py.txt`](02_L422-897.py.txt) | 422-897 | 21.6 | ExplorerTabHeadlessTests: `test_gui_send_selection_handoff_routes_single_multi_cdb_mixed_and_large_batch`..`test_single_standard_unmocked_clears_delta_cdb_locks_and_cdb_fallback` (8) |
| 3 | [`03_L898-1387.py.txt`](03_L898-1387.py.txt) | 898-1387 | 22.8 | ExplorerTabHeadlessTests: `test_set_tree_version_selection_persistence_and_reset_tree`..`test_primary_column_first_click_flip_raw_toggle_and_breadcrumbs` (5) |
| 4 | [`04_L1388-1792.py.txt`](04_L1388-1792.py.txt) | 1388-1792 | 19.2 | ExplorerTabHeadlessTests: `test_zero_auto_download_on_navigation_paging_sort_filter_reload`..`test_real_tk_narrow_980x680_and_150_dpi_geometry` (6) |
| 5 | [`05_L1793-2233.py.txt`](05_L1793-2233.py.txt) | 1793-2233 | 24.3 | ExplorerTabHeadlessTests: `test_wave5a_5c_explorer_tooltips_and_1px_contrast_borders`..`test_polish_real_tk_15_variants_overflow_150_dpi_and_active_chip_style` (5) |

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

### `class ExplorerTabHeadlessTests` (239-2229) [1-5]
- `test_explorer_tab_decoupling_and_gui_safety_guards` 240-286 [1]
- `test_left_folders_only_and_right_fixed_window_pagination` 288-348 [1]
- `test_alias_banner_stays_outside_treeview` 350-382 [1]
- `test_checkbox_interaction_updates_tri_state_markers_and_selection_bar` 384-420 [1]
- `test_gui_send_selection_handoff_routes_single_multi_cdb_mixed_and_large_batch` 422-523 [2]
- `test_gui_explorer_manifest_load_uses_background_worker_and_drops_stale_tokens` 525-581 [2]
  - `_fake_run_in_background` 537-540 [2]
- `test_gui_alias_reload_and_settings_reset_invalidate_explorer_alias_cache` 583-617 [2]
- `test_50k_right_pane_click_stress_is_bounded` 619-684 [2]
- `test_start_load_explorer_manifests_busy_token_guard_show_log_false_and_cancel_error` 686-736 [2]
  - `_fake_run` 700-704 [2]
- `test_busy_lock_prevents_checkbox_re_enabling_and_resyncs_on_unlock` 738-777 [2]
- `test_tree_click_double_click_and_keyboard_gestures` 779-844 [2]
- `test_single_standard_unmocked_clears_delta_cdb_locks_and_cdb_fallback` 846-896 [2]
- `test_set_tree_version_selection_persistence_and_reset_tree` 898-963 [3]
- `test_navigation_back_up_breadcrumb_state_machine` 968-1035 [3]
- `test_global_search_cross_root_and_folder_narrowing_transitions` 1037-1140 [3]
- `test_filtered_navigation_matrix_traces_and_set_tree_hygiene` 1142-1275 [3]
- `test_primary_column_first_click_flip_raw_toggle_and_breadcrumbs` 1277-1386 [3]
- `test_zero_auto_download_on_navigation_paging_sort_filter_reload` 1388-1416 [4]
- `test_checkbox_toggle_updates_in_place_without_reinsert` 1418-1443 [4]
- `test_raw_path_toggle_in_place_preserves_history_page_selection` 1445-1476 [4]
- `test_pure_geometry_helpers_and_icon_specs_wcag_contrast` 1478-1548 [4]
  - `_rel_lum` 1499-1502 [4]
  - `_contrast` 1504-1507 [4]
- `test_real_tk_two_pane_icons_dpi_smoke` 1550-1705 [4]
- `test_real_tk_narrow_980x680_and_150_dpi_geometry` 1707-1791 [4]
- `test_wave5a_5c_explorer_tooltips_and_1px_contrast_borders` 1793-1934 [5]
- `test_stage1_chip_layout_helper_and_state_machine_sync` 1936-2000 [5]
- `test_stage1_real_tk_chips_variants_banner_980x680_and_150_dpi` 2002-2064 [5]
- `test_polish_what_chip_lock_variant_tristate_sync_and_hatsune_event_clear` 2066-2163 [5]
- `test_polish_real_tk_15_variants_overflow_150_dpi_and_active_chip_style` 2165-2229 [5]
