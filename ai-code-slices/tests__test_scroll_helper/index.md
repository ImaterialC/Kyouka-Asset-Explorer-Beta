# `tests/test_scroll_helper.py` — 668L | 27.7 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:ccbda1d71305
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ScrollHelperTests` [1-2]

## Context
- **Imports:** `__future__`, `ast`, `re`, `tkinter`, `unittest`, `pathlib`, `types`, `src`; 5 deferred
- **Classes (3):**
  - `_FakeWidget` L26-53 [1]
  - `_FakeCanvas(_FakeWidget)` L56-96 [1]
  - `ScrollHelperTests(unittest.TestCase)` L99-664 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-306.py.txt`](01_L1-306.py.txt) | 1-306 | 12.8 | module: `__init__`..`test_widget_passthrough_closed_combobox_and_boundary_behavior` (19) |
| 2 | [`02_L307-668.py.txt`](02_L307-668.py.txt) | 307-668 | 15.0 | ScrollHelperTests: `test_real_tk_scroll_entry_focus_closed_combobox_and_tooltip_hide`..`test_real_tk_no_bind_all_independent_toplevel_treeview_and_kind_reset` (4) |

## Symbols

### `class _FakeWidget` (26-53) [1]
- `__init__` 27-35 [1]
- `winfo_class` 37-38 [1]
- `winfo_children` 40-41 [1]
- `winfo_exists` 43-44 [1]
- `bindtags` 46-50 [1]
- `bind` 52-53 [1]

### `class _FakeCanvas` (56-96) [1]
- `__init__` 57-64 [1]
- `configure` 66-67 [1]
- `bind_class` 69-70 [1]
- `unbind_class` 72-73 [1]
- `yview` 75-76 [1]
- `xview` 78-79 [1]
- `yview_scroll` 81-85 [1]
- `xview_scroll` 87-91 [1]
- `destroy` 93-96 [1]

### `class ScrollHelperTests` (99-664) [1-2]
- `test_ast_hygiene_no_gui_import_and_no_japanese` 100-114 [1]
- `test_bindtag_placement_dynamic_tagging_and_destroy_cleanup` 116-163 [1]
- `test_fractional_precision_touchpad_direction_flip_idle_reset_and_platforms` 165-246 [1]
- `test_widget_passthrough_closed_combobox_and_boundary_behavior` 248-305 [1]
- `test_real_tk_scroll_entry_focus_closed_combobox_and_tooltip_hide` 307-391 [2]
- `test_gui_panel_switch_and_not_needs_scroll_reset_yview_to_top` 393-464 [2]
- `test_out_of_subtree_pointer_open_combobox_popdown_and_route_external_wheel` 466-564 [2]
  - cls `_FakeTk` 477-483 [2]
    - `call` 478-483 [2]
- `test_real_tk_no_bind_all_independent_toplevel_treeview_and_kind_reset` 566-664 [2]
