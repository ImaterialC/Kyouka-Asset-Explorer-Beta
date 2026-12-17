# `src/asset_inventory.py` — 1404L | 61.4 KB | `python_ast` (valid) | Base: `7f87084` | sha256-lf:f359928a2594
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AssetInventory` [1-3]

## Context
- **Imports:** `__future__`, `hashlib`, `re`, `sqlite3`, `contextlib`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.translation_export`
- **Classes (4):**
  - `UnityTextField` L51-56 [1]
  - `UnityObjectRecord` L59-77 [1]
  - `AssetInventoryStats` L80-84 [1]
  - `AssetInventory` L138-1393 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-470.py.txt`](01_L1-470.py.txt) | 1-470 | 20.3 | module: `_bounded_inventory_field_path`..`_initialize` (7) |
| 2 | [`02_L471-956.py.txt`](02_L471-956.py.txt) | 471-956 | 20.1 | AssetInventory: `_record_values`..`search_objects` (7) |
| 3 | [`03_L957-1404.py.txt`](03_L957-1404.py.txt) | 957-1404 | 20.9 | AssetInventory: `list_bundle_objects`..`stats` (6) |

## Symbols

### `module`
- `_bounded_inventory_field_path` 25-34 [1]
- `_iter_cursor_batches` 37-48 [1]
- `_local_file_integrity` 87-135 [1]

### `class UnityTextField` (51-56) [1]

### `class UnityObjectRecord` (59-77) [1]

### `class AssetInventoryStats` (80-84) [1]

### `class AssetInventory` (138-1393) [1-3]
- `__init__` 146-149 [1]
- `_connect` 151-156 [1]
- `_connection` 158-165 [1]
- `_initialize` 167-469 [1]
- `_record_values` 471-532 [2]
- `_record_texts` 534-569 [2]
- `_derive_bundle_scan_status` 571-590 [2]
- `index_bundle` 592-776 [2]
- `contains_bundle` 778-820 [2]
- `has_current_text_scan` 822-886 [2]
- `search_objects` 888-955 [2]
- `list_bundle_objects` 957-993 [3]
- `search_japanese_text` 995-1029 [3]
- `iter_japanese_text_entries` 1031-1122 [3]
- `find_object_identifier_matches` 1124-1316 [3]
- `find_exact_japanese_texts` 1318-1380 [3]
- `stats` 1382-1393 [3]
