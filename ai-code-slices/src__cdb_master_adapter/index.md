# `src/cdb_master_adapter.py` — 853L | 31.8 KB | `python_ast` (valid) | Base: `4235823` | sha256-lf:80553fb89f5b
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `re`, `shutil`, `sqlite3`, `stat`, `tempfile`, `collections`, `dataclasses`, `datetime`, `pathlib`, `typing`, `urllib`, `.`, `.cdb_anchor_map`, `.coneshell_v3`; 1 deferred
- **Classes (2):**
  - `CdbMasterAdapterError(RuntimeError)` L77-83 [1]
  - `DerivedMasterDbResult` L86-115 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-422.py.txt`](01_L1-422.py.txt) | 1-422 | 14.5 | module: `__init__`..`_can_reuse_existing` (16) |
| 2 | [`02_L423-853.py.txt`](02_L423-853.py.txt) | 423-853 | 17.3 | module: `_copy_resolved_tables_to_derived`..`build_derived_master_db` (2) |

## Symbols

### `module`
- `_quote_ident` 118-119 [1]
- `_normalize_sqlite_type_affinity` 122-150 [1]
- `_is_valid_hex_digest` 153-154 [1]
- `compute_adapter_contract_sha256` 157-199 [1]
- `current_master_adapter_contract_sha256` 202-204 [1]
- `is_matching_adapter_contract` 207-226 [1]
- `_sha256_file` 229-234 [1]
- `_md5_file` 237-242 [1]
- `_detect_input_kind` 245-277 [1]
- `_create_unique_temp` 280-292 [1]
- `_open_readonly_source` 295-317 [1]
  - `_progress` 306-308 [1]
- `_read_existing_provenance` 320-327 [1]
- `_validate_derived_database` 330-352 [1]
- `_can_reuse_existing` 355-420 [1]
- `_copy_resolved_tables_to_derived` 423-517 [2]
- `build_derived_master_db` 520-841 [2]

### `class CdbMasterAdapterError` (77-83) [1]
- `__init__` 80-83 [1]

### `class DerivedMasterDbResult` (86-115) [1]
- `to_dict` 102-115 [1]
