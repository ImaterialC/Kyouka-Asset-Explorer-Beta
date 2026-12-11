# `src/cdb_anchor_map.py` — 3142L | 147.6 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:539e9b1a4f48
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `_build_master_adapter_anchor_specs` [6-7]

## Context
- **Imports:** `__future__`, `csv`, `hashlib`, `itertools`, `json`, `os`, `sqlite3`, `stat`, `tempfile`, `collections`, `contextlib`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.`, `.coneshell_v3`, `.translation_export`
- **Classes (4):**
  - `AnchorDigestPair` L106-111 [1]
  - `CompositeAnchorDigestPair` L114-119 [1]
  - `TableAnchorSpec` L122-146 [1]
  - `_TableSchema` L815-823 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-348.py.txt`](01_L1-348.py.txt) | 1-348 | 13.1 | module: `_normalize_anchor_scalar`..`anchor_digest_composite` (4) |
| 2 | [`02_L349-780.py.txt`](02_L349-780.py.txt) | 349-780 | 20.4 | module: `_quote_ident`..`_is_int_type` (2) |
| 3 | [`03_L781-1241.py.txt`](03_L781-1241.py.txt) | 781-1241 | 20.6 | module: `_is_text_type`..`_match_table_candidate` (6) |
| 4 | [`04_L1242-1645.py.txt`](04_L1242-1645.py.txt) | 1242-1645 | 16.2 | module: `_hash_mapped_table_content`..`_load_unit_names` (8) |
| 5 | [`05_L1646-2270.py.txt`](05_L1646-2270.py.txt) | 1646-2270 | 28.6 | module: `_export_categories_from_sqlite`..`export_cdb_nonstory_texts` (2) |
| 6 | [`06_L2271-2672.py.txt`](06_L2271-2672.py.txt) | 2271-2672 | 25.0 | module: `format_cdb_export_summary`..`_build_master_adapter_anchor_specs` (3) |
| 7 | [`07_L2673-3142.py.txt`](07_L2673-3142.py.txt) | 2673-3142 | 23.6 | cont: `_build_master_adapter_anchor_specs` |

## Symbols

### `module`
- `_normalize_anchor_scalar` 149-156 [1]
- `anchor_digest_value` 159-162 [1]
- `anchor_digest` 165-168 [1]
- `anchor_digest_composite` 171-175 [1]
- `_quote_ident` 773-774 [2]
- `_is_int_type` 777-778 [2]
- `_is_text_type` 781-783 [3]
- `_open_readonly_sqlite` 786-812 [3]
  - `_bounded_progress` 801-803 [3]
- `_load_v1_schemas` 826-855 [3]
- `_match_composite_text_winners` 858-898 [3]
- `_match_composite_primary` 901-939 [3]
- `_match_table_candidate` 942-1239 [3]
- `_hash_mapped_table_content` 1242-1294 [4]
- `resolve_cdb_anchor_map` 1297-1524 [4]
- `_normalize_categories` 1527-1550 [4]
- `_normalize_export_format` 1553-1560 [4]
- `_formats_for_mode` 1563-1566 [4]
- `_validate_export_dir` 1569-1575 [4]
- `resolve_default_cdb_export_dir` 1578-1615 [4]
- `_load_unit_names` 1618-1643 [4]
- `_export_categories_from_sqlite` 1646-1958 [5]
- `export_cdb_nonstory_texts` 1961-2268 [5]
- `format_cdb_export_summary` 2271-2316 [6]
- `_pairs` 2319-2320 [6]
- `_build_master_adapter_anchor_specs` 2323-3117 [6-7]

### `class AnchorDigestPair` (106-111) [1]

### `class CompositeAnchorDigestPair` (114-119) [1]

### `class TableAnchorSpec` (122-146) [1]

### `class _TableSchema` (815-823) [3]

## Warnings
- Part 5 keeps a complete structural span at 625 lines (25 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
- Part 6 uses a forced fallback cut; treat it as a source fragment, not a standalone compilation unit.
- Part 7 uses a forced fallback cut; treat it as a source fragment, not a standalone compilation unit.
