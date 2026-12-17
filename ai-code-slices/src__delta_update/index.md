# `src/delta_update.py` — 1348L | 53.5 KB | `python_ast` (valid) | Base: `7f87084` | sha256-lf:b40d1dde616b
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
| 1 | [`01_L1-406.py.txt`](01_L1-406.py.txt) | 1-406 | 14.4 | module: `_state_transaction_lock`..`_is_invalid_derived_master_db` (14) |
| 2 | [`02_L407-889.py.txt`](02_L407-889.py.txt) | 407-889 | 19.8 | module: `build_master_record_snapshot`..`_load_state` (8) |
| 3 | [`03_L890-1348.py.txt`](03_L890-1348.py.txt) | 890-1348 | 19.4 | module: `_save_state`..`discover_cached_manifest_versions` (5) |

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
- `_is_invalid_derived_master_db` 346-404 [1]
- `build_master_record_snapshot` 407-501 [2]
- `diff_master_record_snapshots` 504-527 [2]
- `export_changed_master_translation_entries` 530-730 [2]
- `_master_index_records` 733-759 [2]
- `_scope_ids` 762-784 [2]
- `classify_manifest_targets` 787-831 [2]
- `_state_path` 834-835 [2]
- `_load_state` 838-887 [2]
- `_save_state` 890-905 [3]
- `prepare_delta_plan` 908-1244 [3]
- `resolve_master_translation_records` 1247-1281 [3]
- `resolve_delta_targets` 1284-1315 [3]
- `discover_cached_manifest_versions` 1318-1330 [3]

### `class ManifestTarget` (136-200) [1]
- prop `identity` 151-157 [1]
- `to_dict` 159-171 [1]
- `from_dict` 173-186 [1]
- `to_metadata_match` 188-200 [1]

### `class ManifestDiff` (203-207) [1]

### `class ChangedMasterRecord` (210-214) [1]

### `class DeltaPlan` (217-255) [1]
- `select` 237-255 [1]
