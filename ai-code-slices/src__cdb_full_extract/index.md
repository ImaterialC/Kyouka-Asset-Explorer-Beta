# `src/cdb_full_extract.py` — 1829L | 73.7 KB | `python_ast` (valid) | Base: `4235823` | sha256-lf:39b6d1e4bf08
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `csv`, `hashlib`, `heapq`, `itertools`, `json`, `math`, `os`, `sqlite3`, `stat`, `struct`, `tempfile`, `time`, `collections`, `contextlib`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.`, `.coneshell_v3`, `.translation_export`
- **Classes (5):**
  - `DiscoveredTable` L330-363 [1]
  - `DiscoveryResult` L366-386 [1]
  - `CanonicalTableGroup` L389-396 [1]
  - `DedupResult` L399-423 [1]
  - `_TableStage2Profile` L654-662 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-452.py.txt`](01_L1-452.py.txt) | 1-452 | 15.0 | module: `normalize_export_scope`..`_confirm_column_has_jp` (18) |
| 2 | [`02_L453-919.py.txt`](02_L453-919.py.txt) | 453-919 | 17.8 | module: `discover_jp_tables`..`_sorted_tables_equal` (6) |
| 3 | [`03_L920-1389.py.txt`](03_L920-1389.py.txt) | 920-1389 | 20.9 | module: `_class_is_uniform_per_row`..`_iter_table_export_rows` (4) |
| 4 | [`04_L1390-1829.py.txt`](04_L1390-1829.py.txt) | 1390-1829 | 20.0 | module: `stage_cdb_jp_texts` |

## Symbols

### `module`
- `normalize_export_scope` 97-109 [1]
- `export_stem_for_scope` 112-119 [1]
- `_quote_ident` 122-123 [1]
- `_normalize_sqlite_affinity` 126-137 [1]
- `_canonical_cell` 140-158 [1]
- `_encode_canonical_cell` 161-181 [1]
- `_encode_canonical_row` 184-185 [1]
- `_decode_canonical_row` 188-221 [1]
- `_escape_entry_id_part` 224-226 [1]
- `_canonical_pk_scalar_json` 229-243 [1]
- `_format_pk_tokens` 246-263 [1]
- `_resolve_rowid_alias` 266-272 [1]
- `_sanitize_no_jp` 275-291 [1]
- `_open_readonly_sqlite` 294-327 [1]
  - `_bounded_progress` 311-313 [1]
- `_confirm_column_has_jp` 426-450 [1]
- `discover_jp_tables` 453-651 [2]
- `_compute_stage2_profile` 665-726 [2]
- `_pk_ordered_col_order` 729-772 [2]
- `_streaming_pk_tables_equal` 775-823 [2]
- `_iter_sorted_canonical_rows` 826-897 [2]
  - `_spill_chunk` 843-859 [2]
  - `_read_run` 884-891 [2]
- `_sorted_tables_equal` 900-917 [2]
- `_class_is_uniform_per_row` 920-943 [3]
- `_build_non_pk_column_permutations` 946-978 [3]
- `deduplicate_jp_tables` 981-1300 [3]
- `_iter_table_export_rows` 1303-1387 [3]
  - `_flush_pk_group` 1322-1335 [3]
- `stage_cdb_jp_texts` 1390-1806 [4]

### `class DiscoveredTable` (330-363) [1]
- prop `col_count` 347-349 [1]
- prop `pk_arity` 351-353 [1]
- prop `structural_bucket_key` 355-363 [1]

### `class DiscoveryResult` (366-386) [1]

### `class CanonicalTableGroup` (389-396) [1]

### `class DedupResult` (399-423) [1]

### `class _TableStage2Profile` (654-662) [2]
