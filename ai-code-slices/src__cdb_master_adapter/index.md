# `src/cdb_master_adapter.py` — 985L | 37.3 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:1849ede55742
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `re`, `shutil`, `sqlite3`, `stat`, `tempfile`, `collections`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.`, `.cdb_anchor_map`, `.coneshell_v3`, `.path_safety`; 1 deferred
- **Classes (3):**
  - `CdbMasterAdapterError(RuntimeError)` L77-83 [1]
  - `DerivedMasterDbResult` L86-115 [1]
  - `_ProjectionMismatch(CdbMasterAdapterError)` L486-487 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-489.py.txt`](01_L1-489.py.txt) | 1-489 | 17.5 | module: `__init__`..`_apply_adapter_policy` (18) |
| 2 | [`02_L490-985.py.txt`](02_L490-985.py.txt) | 490-985 | 19.9 | module: `_copy_projection`..`build_derived_master_db` (3) |

## Symbols

### `module`
- `_quote_ident` 118-119 [1]
- `_normalize_sqlite_type_affinity` 122-150 [1]
- `_is_valid_hex_digest` 153-154 [1]
- `compute_adapter_contract_sha256` 157-215 [1]
- `current_master_adapter_contract_sha256` 218-220 [1]
- `is_matching_adapter_contract` 223-242 [1]
- `_sha256_file` 245-250 [1]
- `_md5_file` 253-258 [1]
- `_detect_input_kind` 261-293 [1]
- `_create_unique_temp` 296-308 [1]
- `_open_readonly_source` 311-333 [1]
  - `_progress` 322-324 [1]
- `_read_existing_provenance` 336-343 [1]
- `_validate_derived_database` 346-368 [1]
- `_can_reuse_existing` 371-436 [1]
- `_skip_projection` 445-449 [1]
- `_apply_adapter_policy` 452-483 [1]
- `_copy_projection` 490-589 [2]
- `_copy_resolved_tables_to_derived` 592-645 [2]
- `build_derived_master_db` 648-973 [2]

### `class CdbMasterAdapterError` (77-83) [1]
- `__init__` 80-83 [1]

### `class DerivedMasterDbResult` (86-115) [1]
- `to_dict` 102-115 [1]

### `class _ProjectionMismatch` (486-487) [1]
