# `src/ui/completion_dialog.py` — 687L | 26.2 KB | `python_ast` (valid) | Base: `4235823` | sha256-lf:3cd564b4c09d
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `DownloadCompleteDialog` [1-2]

## Context
- **Imports:** `__future__`, `random`, `tkinter`, `pathlib`, `typing`; 2 deferred
- **Classes:** `DownloadCompleteDialog` L104-687 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-411.py.txt`](01_L1-411.py.txt) | 1-411 | 14.9 | module: `compute_gif_budget`..`_build_contents` (7) |
| 2 | [`02_L412-687.py.txt`](02_L412-687.py.txt) | 412-687 | 11.3 | DownloadCompleteDialog: `_dpi_scale`..`close` (14) |

## Symbols

### `module`
- `compute_gif_budget` 16-34 [1]
- `format_total_download_size` 37-39 [1]
- `format_elapsed_duration` 42-57 [1]
- `resolve_completion_output_dir` 60-79 [1]
- `build_completion_header` 82-101 [1]

### `class DownloadCompleteDialog` (104-687) [1-2]
- `__init__` 119-181 [1]
- `_build_contents` 183-410 [1]
- `_dpi_scale` 412-416 [2]
- `_format_cdb_lines` 418-470 [2]
- `_show_static_banner` 472-485 [2]
- `_load_gif` 487-493 [2]
- `_try_gif` 495-561 [2]
- `_schedule_next_frame` 563-580 [2]
- `_step_animation` 582-601 [2]
- `_cleanup_animation` 603-616 [2]
- `_notify_closed_once` 618-624 [2]
- `_on_destroy` 626-633 [2]
- `_position_window` 635-658 [2]
- `_handle_open_output` 660-665 [2]
- `_handle_explore_again` 667-671 [2]
- `close` 673-687 [2]
