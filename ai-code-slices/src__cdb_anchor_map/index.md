# `src/cdb_anchor_map.py` — 2324L | 100.3 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:3abab2ec6e60
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `csv`, `hashlib`, `itertools`, `json`, `os`, `sqlite3`, `stat`, `tempfile`, `collections`, `contextlib`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.`, `.cdb_adapter_anchors`, `.cdb_anchor_specs`, `.cdb_base_anchors`, `.cdb_export_anchors`, `.cdb_full_extract`, `.cdb_skill_anchors`, `.coneshell_v3`, `.translation_export`
- **Classes (2):**
  - `_TableSchema` L283-291 [1]
  - `_SchemaIndex` L326-352 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-438.py.txt`](01_L1-438.py.txt) | 1-438 | 15.1 | module: `_normalize_anchor_scalar`..`_match_composite_primary` (16) |
| 2 | [`02_L439-877.py.txt`](02_L439-877.py.txt) | 439-877 | 21.3 | module: `_match_table_candidate`..`_unmapped_column_census` (2) |
| 3 | [`03_L878-1342.py.txt`](03_L878-1342.py.txt) | 878-1342 | 19.6 | module: `_hash_mapped_table_content`..`resolve_default_cdb_export_dir` (7) |
| 4 | [`04_L1343-1782.py.txt`](04_L1343-1782.py.txt) | 1343-1782 | 19.2 | module: `_load_unit_names`..`_export_categories_from_sqlite` (4) |
| 5 | [`05_L1783-2324.py.txt`](05_L1783-2324.py.txt) | 1783-2324 | 25.1 | module: `export_cdb_nonstory_texts`..`format_cdb_export_summary` (2) |

## Symbols

### `module`
- `_normalize_anchor_scalar` 152-159 [1]
- `anchor_digest_value` 162-165 [1]
- `anchor_digest` 168-171 [1]
- `anchor_digest_composite` 174-178 [1]
- `anchor_digest_str_key` 181-195 [1]
- `_group_logical_tables_by_category` 198-207 [1]
- `_canonical_pk_columns` 210-238 [1]
- `_quote_ident` 241-242 [1]
- `_is_int_type` 245-246 [1]
- `_is_text_type` 249-251 [1]
- `_open_readonly_sqlite` 254-280 [1]
  - `_bounded_progress` 269-271 [1]
- `_load_v1_schemas` 294-323 [1]
- `_match_composite_text_winners` 355-395 [1]
- `_match_composite_primary` 398-436 [1]
- `_match_table_candidate` 439-861 [2]
- `_unmapped_column_census` 864-875 [2]
- `_hash_mapped_table_content` 878-930 [3]
- `resolve_cdb_anchor_map` 933-1241 [3]
- `_normalize_categories` 1244-1267 [3]
- `_normalize_export_format` 1270-1277 [3]
- `_formats_for_mode` 1280-1283 [3]
- `_validate_export_dir` 1286-1292 [3]
- `resolve_default_cdb_export_dir` 1295-1340 [3]
- `_load_unit_names` 1343-1368 [4]
- `_promote_staged_outputs` 1371-1458 [4]
- `_stage_categories_from_sqlite` 1461-1753 [4]
- `_export_categories_from_sqlite` 1756-1780 [4]
- `export_cdb_nonstory_texts` 1783-2223 [5]
- `format_cdb_export_summary` 2226-2295 [5]

### `class _TableSchema` (283-291) [1]

### `class _SchemaIndex` (326-352) [1]
- `__init__` 329-336 [1]
- `candidates` 338-352 [1]
