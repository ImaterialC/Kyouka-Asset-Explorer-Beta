# `src/ui/metadata_dialogs.py` — 907L | 37.1 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:8334258c5b52
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `json`, `os`, `sys`, `tkinter`, `collections`, `pathlib`, `typing`, `.palette`, `.tooltips`
- **Classes (2):**
  - `MetadataUnityCrossRefDialog` L134-498 [1]
  - `MetadataAssetMatchesDialog` L501-907 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-500.py.txt`](01_L1-500.py.txt) | 1-500 | 20.8 | module: `_format_cross_ref_detail`..`close` (13) |
| 2 | [`02_L501-907.py.txt`](02_L501-907.py.txt) | 501-907 | 16.2 | MetadataAssetMatchesDialog: `__init__`..`close` (10) |

## Symbols

### `module`
- `_format_cross_ref_detail` 23-131 [1]

### `class MetadataUnityCrossRefDialog` (134-498) [1]
- `__init__` 137-389 [1]
- `_set_detail` 391-395 [1]
- `_show_link_detail` 397-401 [1]
- `_on_selection_changed` 403-405 [1]
- `_handle_inspect_click` 407-418 [1]
- `get_selected_link` 420-429 [1]
- `set_status` 431-433 [1]
- `set_inspect_enabled` 435-437 [1]
- `update_inspect_button` 439-457 [1]
- `export_report` 459-487 [1]
- `is_open` 489-494 [1]
- `close` 496-498 [1]

### `class MetadataAssetMatchesDialog` (501-907) [2]
- `__init__` 504-791 [2]
- `_selected_match_indices` 793-802 [2]
- `_on_candidate_select` 804-820 [2]
- `_handle_use_selected_target` 822-832 [2]
- `_on_candidate_double_click` 834-846 [2]
- `_handle_queue_selected` 848-858 [2]
- `_handle_download_selected` 860-870 [2]
- `_copy_selected_local_path` 872-899 [2]
- `set_status` 901-903 [2]
- `close` 905-907 [2]
