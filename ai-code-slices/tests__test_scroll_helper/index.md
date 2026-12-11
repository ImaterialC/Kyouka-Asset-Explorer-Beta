# `tests/test_scroll_helper.py` — 665L | 27.4 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:a61edc31cc8d
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ScrollHelperTests` [1-2]

## Context
- **Imports:** `__future__`, `ast`, `re`, `tkinter`, `unittest`, `pathlib`, `types`, `src`; 5 deferred
- **Classes (3):**
  - `_FakeWidget` L25-52 [1]
  - `_FakeCanvas(_FakeWidget)` L55-95 [1]
  - `ScrollHelperTests(unittest.TestCase)` L98-661 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-305.py.txt`](01_L1-305.py.txt) | 1-305 | 12.7 | module: `__init__`..`test_widget_passthrough_closed_combobox_and_boundary_behavior` (19) |
| 2 | [`02_L306-665.py.txt`](02_L306-665.py.txt) | 306-665 | 14.6 | ScrollHelperTests: `test_real_tk_scroll_entry_focus_closed_combobox_and_tooltip_hide`..`test_real_tk_no_bind_all_independent_toplevel_treeview_and_kind_reset` (4) |

## Symbols

### `class _FakeWidget` (25-52) [1]
- `__init__` 26-34 [1]
- `winfo_class` 36-37 [1]
- `winfo_children` 39-40 [1]
- `winfo_exists` 42-43 [1]
- `bindtags` 45-49 [1]
- `bind` 51-52 [1]

### `class _FakeCanvas` (55-95) [1]
- `__init__` 56-63 [1]
- `configure` 65-66 [1]
- `bind_class` 68-69 [1]
- `unbind_class` 71-72 [1]
- `yview` 74-75 [1]
- `xview` 77-78 [1]
- `yview_scroll` 80-84 [1]
- `xview_scroll` 86-90 [1]
- `destroy` 92-95 [1]

### `class ScrollHelperTests` (98-661) [1-2]
- `test_ast_hygiene_no_gui_import_and_no_japanese` 99-113 [1]
- `test_bindtag_placement_dynamic_tagging_and_destroy_cleanup` 115-162 [1]
- `test_fractional_precision_touchpad_direction_flip_idle_reset_and_platforms` 164-245 [1]
- `test_widget_passthrough_closed_combobox_and_boundary_behavior` 247-304 [1]
- `test_real_tk_scroll_entry_focus_closed_combobox_and_tooltip_hide` 306-390 [2]
- `test_gui_panel_switch_and_not_needs_scroll_reset_yview_to_top` 392-462 [2]
- `test_out_of_subtree_pointer_open_combobox_popdown_and_route_external_wheel` 464-562 [2]
  - cls `_FakeTk` 475-481 [2]
    - `call` 476-481 [2]
- `test_real_tk_no_bind_all_independent_toplevel_treeview_and_kind_reset` 564-661 [2]
