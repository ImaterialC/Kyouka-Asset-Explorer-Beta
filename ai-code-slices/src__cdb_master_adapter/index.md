# `src/cdb_master_adapter.py` — 753L | 27.5 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:05012c340d5e
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `re`, `shutil`, `sqlite3`, `stat`, `tempfile`, `collections`, `dataclasses`, `datetime`, `pathlib`, `typing`, `urllib`, `.`, `.cdb_anchor_map`, `.coneshell_v3`; 1 deferred
- **Classes (2):**
  - `CdbMasterAdapterError(RuntimeError)` L74-80 [1]
  - `DerivedMasterDbResult` L83-112 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-341.py.txt`](01_L1-341.py.txt) | 1-341 | 11.1 | module: `__init__`..`_can_reuse_existing` (13) |
| 2 | [`02_L342-753.py.txt`](02_L342-753.py.txt) | 342-753 | 16.4 | module: `_copy_resolved_tables_to_derived`..`build_derived_master_db` (2) |

## Symbols

### `module`
- `_quote_ident` 115-116 [1]
- `_normalize_sqlite_type_affinity` 119-147 [1]
- `_is_valid_hex_digest` 150-151 [1]
- `_sha256_file` 154-159 [1]
- `_md5_file` 162-167 [1]
- `_detect_input_kind` 170-202 [1]
- `_create_unique_temp` 205-217 [1]
- `_open_readonly_source` 220-242 [1]
  - `_progress` 231-233 [1]
- `_read_existing_provenance` 245-252 [1]
- `_validate_derived_database` 255-277 [1]
- `_can_reuse_existing` 280-339 [1]
- `_copy_resolved_tables_to_derived` 342-432 [2]
- `build_derived_master_db` 435-745 [2]

### `class CdbMasterAdapterError` (74-80) [1]
- `__init__` 77-80 [1]

### `class DerivedMasterDbResult` (83-112) [1]
- `to_dict` 99-112 [1]
