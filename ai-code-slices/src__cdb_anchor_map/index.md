# `src/cdb_anchor_map.py` — 4003L | 183.7 KB | `python_ast` (valid) | Base: `4235823` | sha256-lf:0887585cec27
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `_build_master_adapter_anchor_specs` [8-9]

## Context
- **Imports:** `__future__`, `csv`, `hashlib`, `itertools`, `json`, `os`, `sqlite3`, `stat`, `tempfile`, `collections`, `contextlib`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.`, `.cdb_full_extract`, `.coneshell_v3`, `.translation_export`
- **Classes (4):**
  - `AnchorDigestPair` L143-148 [1]
  - `CompositeAnchorDigestPair` L151-156 [1]
  - `TableAnchorSpec` L159-183 [1]
  - `_TableSchema` L1356-1364 [4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-385.py.txt`](01_L1-385.py.txt) | 1-385 | 14.0 | module: `_normalize_anchor_scalar`..`anchor_digest_composite` (4) |
| 2 | [`02_L386-808.py.txt`](02_L386-808.py.txt) | 386-808 | 20.3 | module |
| 3 | [`03_L809-1313.py.txt`](03_L809-1313.py.txt) | 809-1313 | 20.8 | module: `_validate_unique_anchor_specs`..`_canonical_pk_columns` (3) |
| 4 | [`04_L1314-1782.py.txt`](04_L1314-1782.py.txt) | 1314-1782 | 20.8 | module: `_quote_ident`..`_match_table_candidate` (8) |
| 5 | [`05_L1783-2217.py.txt`](05_L1783-2217.py.txt) | 1783-2217 | 17.8 | module: `_hash_mapped_table_content`..`resolve_default_cdb_export_dir` (7) |
| 6 | [`06_L2218-2657.py.txt`](06_L2218-2657.py.txt) | 2218-2657 | 19.2 | module: `_load_unit_names`..`_export_categories_from_sqlite` (4) |
| 7 | [`07_L2658-3100.py.txt`](07_L2658-3100.py.txt) | 2658-3100 | 20.5 | module: `export_cdb_nonstory_texts` |
| 8 | [`08_L3101-3444.py.txt`](08_L3101-3444.py.txt) | 3101-3444 | 21.4 | module: `format_cdb_export_summary`..`_build_master_adapter_anchor_specs` (3) |
| 9 | [`09_L3445-3975.py.txt`](09_L3445-3975.py.txt) | 3445-3975 | 28.2 | cont: `_build_master_adapter_anchor_specs` |
| 10 | [`10_L3976-4003.py.txt`](10_L3976-4003.py.txt) | 3976-4003 | 0.7 | module |

## Symbols

### `module`
- `_normalize_anchor_scalar` 186-193 [1]
- `anchor_digest_value` 196-199 [1]
- `anchor_digest` 202-205 [1]
- `anchor_digest_composite` 208-212 [1]
- `_validate_unique_anchor_specs` 1244-1262 [3]
- `_group_logical_tables_by_category` 1271-1280 [3]
- `_canonical_pk_columns` 1283-1311 [3]
- `_quote_ident` 1314-1315 [4]
- `_is_int_type` 1318-1319 [4]
- `_is_text_type` 1322-1324 [4]
- `_open_readonly_sqlite` 1327-1353 [4]
  - `_bounded_progress` 1342-1344 [4]
- `_load_v1_schemas` 1367-1396 [4]
- `_match_composite_text_winners` 1399-1439 [4]
- `_match_composite_primary` 1442-1480 [4]
- `_match_table_candidate` 1483-1780 [4]
- `_hash_mapped_table_content` 1783-1835 [5]
- `resolve_cdb_anchor_map` 1838-2116 [5]
- `_normalize_categories` 2119-2142 [5]
- `_normalize_export_format` 2145-2152 [5]
- `_formats_for_mode` 2155-2158 [5]
- `_validate_export_dir` 2161-2167 [5]
- `resolve_default_cdb_export_dir` 2170-2215 [5]
- `_load_unit_names` 2218-2243 [6]
- `_promote_staged_outputs` 2246-2333 [6]
- `_stage_categories_from_sqlite` 2336-2628 [6]
- `_export_categories_from_sqlite` 2631-2655 [6]
- `export_cdb_nonstory_texts` 2658-3098 [7]
- `format_cdb_export_summary` 3101-3170 [8]
- `_pairs` 3173-3174 [8]
- `_build_master_adapter_anchor_specs` 3177-3973 [8-9]

### `class AnchorDigestPair` (143-148) [1]

### `class CompositeAnchorDigestPair` (151-156) [1]

### `class TableAnchorSpec` (159-183) [1]

### `class _TableSchema` (1356-1364) [4]
