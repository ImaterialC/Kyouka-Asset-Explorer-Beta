# `src/delta_update.py` — 1346L | 53.6 KB | `python_ast` (valid) | Base: `ed9ac07` | sha256-lf:5ea8f6b690e6
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `re`, `sqlite3`, `tempfile`, `threading`, `contextlib`, `dataclasses`, `pathlib`, `typing`, `.config`, `.download_handoff`, `.files`, `.metadata_asset_links`, `.metadata_catalog`, `.path_safety`, `.translation_export`; 3 deferred
- **Classes (4):**
  - `ManifestTarget` L107-178 [1]
  - `ManifestDiff` L181-185 [1]
  - `ChangedMasterRecord` L188-192 [1]
  - `DeltaPlan` L195-234 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-481.py.txt`](01_L1-481.py.txt) | 1-481 | 17.7 | module: `_state_transaction_lock`..`build_master_record_snapshot` (16) |
| 2 | [`02_L482-890.py.txt`](02_L482-890.py.txt) | 482-890 | 16.4 | module: `diff_master_record_snapshots`..`_save_state` (9) |
| 3 | [`03_L891-1346.py.txt`](03_L891-1346.py.txt) | 891-1346 | 19.4 | module: `prepare_delta_plan`..`discover_cached_manifest_versions` (4) |

## Symbols

### `module`
- `_state_transaction_lock` 30-39 [1]
- `_safe_int` 92-96 [1]
- `_safe_string_tuple` 99-104 [1]
- `_relative_path` 237-244 [1]
- `build_manifest_targets` 247-288 [1]
- `_target_state_key` 291-292 [1]
- `diff_manifest_targets` 295-317 [1]
- `_readonly_connection` 320-321 [1]
- `_is_invalid_derived_master_db` 324-382 [1]
- `build_master_record_snapshot` 385-479 [1]
- `diff_master_record_snapshots` 482-505 [2]
- `export_changed_master_translation_entries` 508-646 [2]
- `_merge_translation_export` 649-713 [2]
- `_master_index_records` 716-742 [2]
- `_scope_ids` 745-767 [2]
- `classify_manifest_targets` 770-814 [2]
- `_state_path` 817-818 [2]
- `_load_state` 821-870 [2]
- `_save_state` 873-888 [2]
- `prepare_delta_plan` 891-1242 [3]
- `resolve_master_translation_records` 1245-1279 [3]
- `resolve_delta_targets` 1282-1313 [3]
- `discover_cached_manifest_versions` 1316-1328 [3]

### `class ManifestTarget` (107-178) [1]
- prop `is_cdb_or_sig` 122-127 [1]
- prop `identity` 129-135 [1]
- `to_dict` 137-149 [1]
- `from_dict` 151-164 [1]
- `to_metadata_match` 166-178 [1]

### `class ManifestDiff` (181-185) [1]

### `class ChangedMasterRecord` (188-192) [1]

### `class DeltaPlan` (195-234) [1]
- `select` 215-234 [1]
