# `src/asset_inventory.py` — 1259L | 53.7 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:5055f7b1503b
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AssetInventory` [1-3]

## Context
- **Imports:** `__future__`, `hashlib`, `re`, `sqlite3`, `contextlib`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.translation_export`
- **Classes (4):**
  - `UnityTextField` L35-40 [1]
  - `UnityObjectRecord` L43-58 [1]
  - `AssetInventoryStats` L61-65 [1]
  - `AssetInventory` L119-1248 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-423.py.txt`](01_L1-423.py.txt) | 1-423 | 17.9 | module: `_iter_cursor_batches`..`_initialize` (6) |
| 2 | [`02_L424-826.py.txt`](02_L424-826.py.txt) | 424-826 | 15.9 | AssetInventory: `_record_values`..`search_objects` (6) |
| 3 | [`03_L827-1259.py.txt`](03_L827-1259.py.txt) | 827-1259 | 19.9 | AssetInventory: `list_bundle_objects`..`stats` (6) |

## Symbols

### `module`
- `_iter_cursor_batches` 21-32 [1]
- `_local_file_integrity` 68-116 [1]

### `class UnityTextField` (35-40) [1]

### `class UnityObjectRecord` (43-58) [1]

### `class AssetInventoryStats` (61-65) [1]

### `class AssetInventory` (119-1248) [1-3]
- `__init__` 127-130 [1]
- `_connect` 132-137 [1]
- `_connection` 139-146 [1]
- `_initialize` 148-422 [1]
- `_record_values` 424-476 [2]
- `_record_texts` 478-512 [2]
- `index_bundle` 514-668 [2]
- `contains_bundle` 670-712 [2]
- `has_current_text_scan` 714-759 [2]
- `search_objects` 761-825 [2]
- `list_bundle_objects` 827-861 [3]
- `search_japanese_text` 863-895 [3]
- `iter_japanese_text_entries` 897-981 [3]
- `find_object_identifier_matches` 983-1173 [3]
- `find_exact_japanese_texts` 1175-1235 [3]
- `stats` 1237-1248 [3]
