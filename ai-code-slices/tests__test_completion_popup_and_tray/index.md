# `tests/test_completion_popup_and_tray.py` — 1086L | 45.5 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:776bd819a8ed
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `CompletionPopupAndTrayTests` [1-2]

## Context
- **Imports:** `__future__`, `os`, `subprocess`, `sys`, `tempfile`, `threading`, `tkinter`, `unittest`, `pathlib`, `types`, `PIL`, `src`
- **Classes (3):**
  - `_FakeVar` L45-53 [1]
  - `_FakeWidget` L56-156 [1]
  - `CompletionPopupAndTrayTests(unittest.TestCase)` L159-1082 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-572.py.txt`](01_L1-572.py.txt) | 1-572 | 22.0 | module: `__init__`..`test_tray_controller_pystray_absent_and_active_lifecycle` (35) |
| 2 | [`02_L573-1086.py.txt`](02_L573-1086.py.txt) | 573-1086 | 23.5 | CompletionPopupAndTrayTests: `test_close_state_machine_matrix_and_force_quit_drain`..`test_completion_dialog_high_dpi_gif_cap_scrollable_cdb_and_bottom_first_actions` (6) |

## Symbols

### `class _FakeVar` (45-53) [1]
- `__init__` 46-47 [1]
- `get` 49-50 [1]
- `set` 52-53 [1]

### `class _FakeWidget` (56-156) [1]
- `__init__` 57-71 [1]
- `set` 73-74 [1]
- `pack` 76-77 [1]
- `insert` 79-80 [1]
- `yview` 82-83 [1]
- `grid` 85-86 [1]
- `columnconfigure` 88-89 [1]
- `configure` 91-93 [1]
- `cget` 97-98 [1]
- `bind` 100-101 [1]
- `protocol` 103-104 [1]
- `title` 106-107 [1]
- `resizable` 109-110 [1]
- `transient` 112-113 [1]
- `update_idletasks` 115-116 [1]
- `winfo_screenwidth` 118-119 [1]
- `winfo_screenheight` 121-122 [1]
- `winfo_reqwidth` 124-125 [1]
- `winfo_reqheight` 127-128 [1]
- `geometry` 130-131 [1]
- `grab_set` 133-134 [1]
- `grab_release` 136-137 [1]
- `winfo_exists` 139-140 [1]
- `after` 142-146 [1]
- `after_cancel` 148-150 [1]
- `destroy` 152-156 [1]

### `class CompletionPopupAndTrayTests` (159-1082) [1-2]
- `test_done1_gif_exists_and_under_500kb_budget` 160-169 [1]
- `test_architecture_isolation_and_no_eager_pystray_import` 171-192 [1]
- `test_completion_helpers_formatting_headers_and_output_resolution` 194-248 [1]
- `test_download_complete_dialog_lifecycle_cdb_section_and_actions` 250-409 [1]
  - `make_toplevel` 255-258 [1]
  - `make_label` 260-263 [1]
  - `make_button` 265-268 [1]
  - `_fake_photo` 298-300 [1]
- `test_header_cleanup_options_menu_and_footer_minimize_button` 411-472 [1]
- `test_tray_controller_pystray_absent_and_active_lifecycle` 474-571 [1]
  - `_raise_import` 478-479 [1]
  - cls `_FakeMenuItem` 499-503 [1]
    - `__init__` 500-503 [1]
  - cls `_FakeMenu` 505-507 [1]
    - `__init__` 506-507 [1]
  - cls `_FakeIcon` 509-528 [1]
    - `__init__` 510-519 [1]
    - `run_detached` 521-522 [1]
    - `notify` 524-525 [1]
    - `stop` 527-528 [1]
- `test_close_state_machine_matrix_and_force_quit_drain` 573-642 [2]
  - cls `_DrainRoot` 622-632 [2]
    - `winfo_exists` 625-626 [2]
    - `after` 628-629 [2]
    - `destroy` 631-632 [2]
- `test_completion_attention_policy_and_tray_restore_queue_handling` 644-757 [2]
- `test_new_background_run_and_close_when_idle_invalidate_stale_pending_completion_data` 759-804 [2]
  - `_worker_task` 785-787 [2]
- `test_runtime_settings_round_trip_and_validation_for_tray_flags` 806-825 [2]
- `test_real_tk_completion_dialog_done1_gif_and_explore_again_tab_switch` 827-869 [2]
- `test_completion_dialog_high_dpi_gif_cap_scrollable_cdb_and_bottom_first_actions` 871-1082 [2]
  - cls `_FakeWin720` 931-933 [2]
    - `winfo_screenheight` 932-933 [2]
  - `_make_frame` 935-938 [2]
  - `_make_text` 940-943 [2]
