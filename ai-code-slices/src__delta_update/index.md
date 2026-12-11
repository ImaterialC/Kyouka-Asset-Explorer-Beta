# `src/delta_update.py` — 1343L | 53.4 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:7388189ec998
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `re`, `sqlite3`, `tempfile`, `threading`, `time`, `contextlib`, `dataclasses`, `pathlib`, `typing`, `urllib`, `.metadata_asset_links`, `.metadata_catalog`, `.translation_export`; 5 deferred
- **Classes (4):**
  - `ManifestTarget` L136-200 [1]
  - `ManifestDiff` L203-207 [1]
  - `ChangedMasterRecord` L210-214 [1]
  - `DeltaPlan` L217-255 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-401.py.txt`](01_L1-401.py.txt) | 1-401 | 14.3 | module: `_state_transaction_lock`..`_is_invalid_derived_master_db` (14) |
| 2 | [`02_L402-884.py.txt`](02_L402-884.py.txt) | 402-884 | 19.8 | module: `build_master_record_snapshot`..`_load_state` (8) |
| 3 | [`03_L885-1343.py.txt`](03_L885-1343.py.txt) | 885-1343 | 19.4 | module: `_save_state`..`discover_cached_manifest_versions` (5) |

## Symbols

### `module`
- `_state_transaction_lock` 28-68 [1]
- `_safe_int` 121-125 [1]
- `_safe_string_tuple` 128-133 [1]
- `_relative_path` 258-265 [1]
- `build_manifest_targets` 268-309 [1]
- `_target_state_key` 312-313 [1]
- `diff_manifest_targets` 316-338 [1]
- `_readonly_connection` 341-343 [1]
- `_is_invalid_derived_master_db` 346-399 [1]
- `build_master_record_snapshot` 402-496 [2]
- `diff_master_record_snapshots` 499-522 [2]
- `export_changed_master_translation_entries` 525-725 [2]
- `_master_index_records` 728-754 [2]
- `_scope_ids` 757-779 [2]
- `classify_manifest_targets` 782-826 [2]
- `_state_path` 829-830 [2]
- `_load_state` 833-882 [2]
- `_save_state` 885-900 [3]
- `prepare_delta_plan` 903-1239 [3]
- `resolve_master_translation_records` 1242-1276 [3]
- `resolve_delta_targets` 1279-1310 [3]
- `discover_cached_manifest_versions` 1313-1325 [3]

### `class ManifestTarget` (136-200) [1]
- prop `identity` 151-157 [1]
- `to_dict` 159-171 [1]
- `from_dict` 173-186 [1]
- `to_metadata_match` 188-200 [1]

### `class ManifestDiff` (203-207) [1]

### `class ChangedMasterRecord` (210-214) [1]

### `class DeltaPlan` (217-255) [1]
- `select` 237-255 [1]
