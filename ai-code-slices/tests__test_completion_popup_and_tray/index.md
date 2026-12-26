# `tests/test_completion_popup_and_tray.py` — 1185L | 50.9 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:f7ca00d90447
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `CompletionPopupAndTrayTests` [1-3]

## Context
- **Imports:** `__future__`, `hashlib`, `os`, `subprocess`, `sys`, `tempfile`, `threading`, `tkinter`, `unittest`, `pathlib`, `types`, `PIL`, `src`
- **Classes (3):**
  - `_FakeVar` L48-56 [1]
  - `_FakeWidget` L59-159 [1]
  - `CompletionPopupAndTrayTests(unittest.TestCase)` L162-1181 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-476.py.txt`](01_L1-476.py.txt) | 1-476 | 18.8 | module: `__init__`..`test_download_complete_dialog_lifecycle_cdb_section_and_actions` (34) |
| 2 | [`02_L477-824.py.txt`](02_L477-824.py.txt) | 477-824 | 15.3 | CompletionPopupAndTrayTests: `test_header_cleanup_options_menu_and_footer_minimize_button`..`test_completion_attention_policy_and_tray_restore_queue_handling` (4) |
| 3 | [`03_L825-1185.py.txt`](03_L825-1185.py.txt) | 825-1185 | 16.7 | CompletionPopupAndTrayTests: `test_new_background_run_and_close_when_idle_invalidate_stale_pending_completion_data`..`test_completion_dialog_high_dpi_gif_cap_scrollable_cdb_and_bottom_first_actions` (5) |

## Symbols

### `class _FakeVar` (48-56) [1]
- `__init__` 49-50 [1]
- `get` 52-53 [1]
- `set` 55-56 [1]

### `class _FakeWidget` (59-159) [1]
- `__init__` 60-74 [1]
- `set` 76-77 [1]
- `rowconfigure` 79-80 [1]
- `insert` 82-83 [1]
- `yview` 85-86 [1]
- `grid` 88-89 [1]
- `columnconfigure` 91-92 [1]
- `configure` 94-96 [1]
- `cget` 100-101 [1]
- `bind` 103-104 [1]
- `protocol` 106-107 [1]
- `title` 109-110 [1]
- `resizable` 112-113 [1]
- `transient` 115-116 [1]
- `update_idletasks` 118-119 [1]
- `winfo_screenwidth` 121-122 [1]
- `winfo_screenheight` 124-125 [1]
- `winfo_reqwidth` 127-128 [1]
- `winfo_reqheight` 130-131 [1]
- `geometry` 133-134 [1]
- `grab_set` 136-137 [1]
- `grab_release` 139-140 [1]
- `winfo_exists` 142-143 [1]
- `after` 145-149 [1]
- `after_cancel` 151-153 [1]
- `destroy` 155-159 [1]

### `class CompletionPopupAndTrayTests` (162-1181) [1-3]
- `test_bundled_gifs_preserve_loop_and_each_fit_the_frame_and_byte_budget` 163-177 [1]
- `test_size_threshold_and_summary_merge` 179-189 [1]
- `test_architecture_isolation_and_no_eager_pystray_import` 191-230 [1]
- `test_completion_helpers_formatting_headers_and_output_resolution` 232-286 [1]
- `test_download_complete_dialog_lifecycle_cdb_section_and_actions` 288-475 [1]
  - `make_toplevel` 293-296 [1]
  - `make_label` 298-301 [1]
  - `make_button` 303-306 [1]
  - `_fake_photo` 337-339 [1]
- `test_header_cleanup_options_menu_and_footer_minimize_button` 477-538 [2]
- `test_tray_controller_pystray_absent_and_active_lifecycle` 540-637 [2]
  - `_raise_import` 544-545 [2]
  - cls `_FakeMenuItem` 565-569 [2]
    - `__init__` 566-569 [2]
  - cls `_FakeMenu` 571-573 [2]
    - `__init__` 572-573 [2]
  - cls `_FakeIcon` 575-594 [2]
    - `__init__` 576-585 [2]
    - `run_detached` 587-588 [2]
    - `notify` 590-591 [2]
    - `stop` 593-594 [2]
- `test_close_state_machine_matrix_and_force_quit_drain` 639-708 [2]
  - cls `_DrainRoot` 688-698 [2]
    - `winfo_exists` 691-692 [2]
    - `after` 694-695 [2]
    - `destroy` 697-698 [2]
- `test_completion_attention_policy_and_tray_restore_queue_handling` 710-823 [2]
- `test_new_background_run_and_close_when_idle_invalidate_stale_pending_completion_data` 825-870 [3]
  - `_worker_task` 851-853 [3]
- `test_runtime_settings_round_trip_and_validation_for_tray_flags` 872-891 [3]
- `test_real_tk_completion_dialog_done1_gif_and_explore_again_tab_switch` 893-935 [3]
- `test_compact_grid_and_mapped_actions_at_150_percent` 937-968 [3]
- `test_completion_dialog_high_dpi_gif_cap_scrollable_cdb_and_bottom_first_actions` 970-1181 [3]
  - cls `_FakeWin720` 1030-1032 [3]
    - `winfo_screenheight` 1031-1032 [3]
  - `_make_frame` 1034-1037 [3]
  - `_make_text` 1039-1042 [3]
