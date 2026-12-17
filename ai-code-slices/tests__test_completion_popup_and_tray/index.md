# `tests/test_completion_popup_and_tray.py` — 1167L | 50.1 KB | `python_ast` (valid) | Base: `7f87084` | sha256-lf:13ce3a83d09f
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `CompletionPopupAndTrayTests` [1-2]

## Context
- **Imports:** `__future__`, `hashlib`, `os`, `subprocess`, `sys`, `tempfile`, `threading`, `tkinter`, `unittest`, `pathlib`, `types`, `PIL`, `src`
- **Classes (3):**
  - `_FakeVar` L48-56 [1]
  - `_FakeWidget` L59-159 [1]
  - `CompletionPopupAndTrayTests(unittest.TestCase)` L162-1163 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-620.py.txt`](01_L1-620.py.txt) | 1-620 | 24.8 | module: `__init__`..`test_tray_controller_pystray_absent_and_active_lifecycle` (36) |
| 2 | [`02_L621-1167.py.txt`](02_L621-1167.py.txt) | 621-1167 | 25.4 | CompletionPopupAndTrayTests: `test_close_state_machine_matrix_and_force_quit_drain`..`test_completion_dialog_high_dpi_gif_cap_scrollable_cdb_and_bottom_first_actions` (7) |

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

### `class CompletionPopupAndTrayTests` (162-1163) [1-2]
- `test_bundled_gifs_preserve_loop_and_each_fit_the_frame_and_byte_budget` 163-177 [1]
- `test_size_threshold_and_summary_merge` 179-189 [1]
- `test_architecture_isolation_and_no_eager_pystray_import` 191-212 [1]
- `test_completion_helpers_formatting_headers_and_output_resolution` 214-268 [1]
- `test_download_complete_dialog_lifecycle_cdb_section_and_actions` 270-457 [1]
  - `make_toplevel` 275-278 [1]
  - `make_label` 280-283 [1]
  - `make_button` 285-288 [1]
  - `_fake_photo` 319-321 [1]
- `test_header_cleanup_options_menu_and_footer_minimize_button` 459-520 [1]
- `test_tray_controller_pystray_absent_and_active_lifecycle` 522-619 [1]
  - `_raise_import` 526-527 [1]
  - cls `_FakeMenuItem` 547-551 [1]
    - `__init__` 548-551 [1]
  - cls `_FakeMenu` 553-555 [1]
    - `__init__` 554-555 [1]
  - cls `_FakeIcon` 557-576 [1]
    - `__init__` 558-567 [1]
    - `run_detached` 569-570 [1]
    - `notify` 572-573 [1]
    - `stop` 575-576 [1]
- `test_close_state_machine_matrix_and_force_quit_drain` 621-690 [2]
  - cls `_DrainRoot` 670-680 [2]
    - `winfo_exists` 673-674 [2]
    - `after` 676-677 [2]
    - `destroy` 679-680 [2]
- `test_completion_attention_policy_and_tray_restore_queue_handling` 692-805 [2]
- `test_new_background_run_and_close_when_idle_invalidate_stale_pending_completion_data` 807-852 [2]
  - `_worker_task` 833-835 [2]
- `test_runtime_settings_round_trip_and_validation_for_tray_flags` 854-873 [2]
- `test_real_tk_completion_dialog_done1_gif_and_explore_again_tab_switch` 875-917 [2]
- `test_compact_grid_and_mapped_actions_at_150_percent` 919-950 [2]
- `test_completion_dialog_high_dpi_gif_cap_scrollable_cdb_and_bottom_first_actions` 952-1163 [2]
  - cls `_FakeWin720` 1012-1014 [2]
    - `winfo_screenheight` 1013-1014 [2]
  - `_make_frame` 1016-1019 [2]
  - `_make_text` 1021-1024 [2]

## Warnings
- Part 1 keeps a complete structural span at 620 lines (20 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
