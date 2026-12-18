# `src/ui/progress_telemetry.py` — 883L | 31.0 KB | `python_ast` (valid) | Base: `4235823` | sha256-lf:92ebeb1cdf9d
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `math`, `tkinter`, `typing`, `..progress_telemetry`
- **Classes (4):**
  - `GradientProgressBar(ttk.Frame)` L78-262 [1]
  - `ConnectionSignalCanvas(tk.Canvas)` L265-339 [1]
  - `ProgressBarFacade` L342-434 [1]
  - `ProgressTelemetryFooter` L437-702 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-436.py.txt`](01_L1-436.py.txt) | 1-436 | 14.8 | module: `_hex_to_rgb`..`stop` (26) |
| 2 | [`02_L437-883.py.txt`](02_L437-883.py.txt) | 437-883 | 16.2 | module: `__init__`..`build_progress_telemetry_footer` (15) |

## Symbols

### `module`
- `_hex_to_rgb` 27-29 [1]
- `_rgb_to_hex` 32-34 [1]
- `build_gradient_palette` 37-61 [1]
- `format_compact_bytes` 64-75 [1]
- `build_progress_telemetry_footer` 705-883 [2]
  - `add_subbar` 799-812 [2]

### `class GradientProgressBar` (78-262) [1]
- `__init__` 81-138 [1]
- prop `canvas` 140-142 [1]
- `_on_configure` 144-162 [1]
- `_flush_relayout` 164-175 [1]
- `_on_destroy` 177-186 [1]
- `_inner_bounds` 188-193 [1]
- `_relayout` 195-217 [1]
- `_apply_masks` 219-234 [1]
- `set_fraction` 236-250 [1]
- `step_indeterminate` 252-262 [1]

### `class ConnectionSignalCanvas` (265-339) [1]
- `__init__` 268-305 [1]
- `set_idle` 307-316 [1]
- `step` 318-339 [1]

### `class ProgressBarFacade` (342-434) [1]
- `__init__` 345-352 [1]
- `set_single_bar_observer` 354-357 [1]
- `reset` 359-371 [1]
- `_notify_observer` 373-380 [1]
- `configure` 382-412 [1]
- `cget` 416-419 [1]
- `__getitem__` 421-422 [1]
- `start` 424-428 [1]
- `stop` 430-434 [1]

### `class ProgressTelemetryFooter` (437-702) [2]
- `__init__` 440-491 [2]
- `compat_progress_facade` 493-494 [2]
- `set_subbars_visible` 496-510 [2]
- `set_indeterminate` 512-527 [2]
- `set_activity` 529-542 [2]
- `set_paused` 544-557 [2]
- `reset_for_run` 559-584 [2]
- `apply_snapshot` 586-640 [2]
- `_cancel_anim_timer` 642-648 [2]
- `_sync_animation_timer` 650-665 [2]
- `_on_anim_tick` 667-684 [2]
- `_on_container_unmap` 686-689 [2]
- `_on_container_map` 691-696 [2]
- `_on_container_destroy` 698-702 [2]
