# `src/db_updater.py` — 2122L | 86.9 KB | `python_ast` (valid) | Base: `ed9ac07` | sha256-lf:6a55d6813e74
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `DatabaseUpdater` [2-4]

## Context
- **Imports:** `__future__`, `errno`, `hashlib`, `ipaddress`, `json`, `math`, `os`, `re`, `shutil`, `socket`, `sqlite3`, `tempfile`, `threading`, `time`, `contextlib`, `dataclasses`, `http`, `pathlib`, `typing`, `urllib`, `.config`, `.metadata_catalog`, `.path_safety`; 11 deferred
- **Classes (8):**
  - `_PinnedHTTPSHandler(HTTPSHandler)` L172-192 [1]
  - `_HTTPSOnlyRedirectHandler(HTTPRedirectHandler)` L195-207 [1]
  - `DatabaseUpdateError(RuntimeError)` L285-286 [1]
  - `DatabaseUpdateCancelledError(DatabaseUpdateError)` L289-290 [1]
  - `MasterDbUpdateResult` L325-364 [1]
  - `RemoteDatabaseInfo` L511-522 [1]
  - `DatabaseValidation` L525-529 [1]
  - `DatabaseUpdater` L582-2122 [2-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-539.py.txt`](01_L1-539.py.txt) | 1-539 | 19.7 | module: `_validate_https_endpoint`..`_header` (17) |
| 2 | [`02_L540-1110.py.txt`](02_L540-1110.py.txt) | 540-1110 | 23.0 | module: `parse_remote_database_info`..`inspect_remote` (21) |
| 3 | [`03_L1111-1678.py.txt`](03_L1111-1678.py.txt) | 1111-1678 | 24.9 | DatabaseUpdater: `check_for_update`..`_ensure_latest_detailed_locked` (7) |
| 4 | [`04_L1679-2122.py.txt`](04_L1679-2122.py.txt) | 1679-2122 | 19.2 | DatabaseUpdater: `_download_and_install_official_cdb_locked`..`_download_and_install_locked` (6) |

## Symbols

### `module`
- `_validate_https_endpoint` 55-72 [1]
- `_resolve_public_addresses` 75-140 [1]
- `_pinned_https_connection_class` 143-169 [1]
  - cls `PinnedHTTPSConnection` 147-167 [1]
    - `__init__` 148-152 [1]
    - `_connect_to_validated_ip` 154-167 [1]
- `_open_https_url` 210-232 [1]
- `master_db_source_details` 235-249 [1]
- `bundled_database_candidates` 266-277 [1]
- `_raise_if_cancelled` 293-295 [1]
- `_validate_lock_timeout` 303-311 [1]
- `_dedupe_warnings` 314-322 [1]
- `_master_db_update_lock` 367-466 [1]
- `_write_atomic_backup` 469-484 [1]
- `_create_unique_staging_path` 487-499 [1]
- `_enforce_master_db_download_limit` 502-508 [1]
- `_header` 532-537 [1]
- `parse_remote_database_info` 540-579 [2]

### `class _PinnedHTTPSHandler` (172-192) [1]
- `https_open` 175-192 [1]

### `class _HTTPSOnlyRedirectHandler` (195-207) [1]
- `redirect_request` 198-207 [1]

### `class DatabaseUpdateError` (285-286) [1]

### `class DatabaseUpdateCancelledError` (289-290) [1]

### `class MasterDbUpdateResult` (325-364) [1]
- `to_json_dict` 345-364 [1]

### `class RemoteDatabaseInfo` (511-522) [1]

### `class DatabaseValidation` (525-529) [1]

### `class DatabaseUpdater` (582-2122) [2-4]
- `__init__` 585-621 [2]
- `set_telemetry` 623-625 [2]
- `_tracked_https_open` 627-638 [2]
- `for_settings` 640-666 [2]
- `_log` 668-677 [2]
- `validate_database_file` 679-751 [2]
- `get_local_metadata` 753-760 [2]
- `_record_adopted_database` 762-802 [2]
- `_downloader_settings` 804-810 [2]
- `_cdb_cache_dir` 812-813 [2]
- `_resolve_official_cdb_target` 815-886 [2]
- `_file_md5` 888-894 [2]
- `_file_sha256` 896-902 [2]
- `_is_valid_hex` 904-906 [2]
- `_read_official_cdb_provenance` 908-918 [2]
- `_is_local_official_cdb_contract_current` 920-960 [2]
- `_local_cdb_candidates` 962-973 [2]
- `_find_verified_local_cdb_for_offline_rebuild` 975-1032 [2]
- `_find_verified_local_cdb` 1034-1070 [2]
- `inspect_remote` 1072-1109 [2]
- `check_for_update` 1111-1117 [3]
- `_needs_update` 1119-1176 [3]
- `_snapshot_local_db_state` 1178-1264 [3]
- `ensure_latest_detailed` 1266-1306 [3]
- `ensure_latest` 1308-1323 [3]
- `_ensure_latest_locked` 1325-1340 [3]
- `_ensure_latest_detailed_locked` 1342-1677 [3]
- `_download_and_install_official_cdb_locked` 1679-1693 [4]
- `_download_and_install_official_cdb_with_outcome_locked` 1695-1769 [4]
- `_install_official_cdb_from_local_locked` 1771-1789 [4]
- `_install_official_cdb_from_local_with_outcome_locked` 1791-1950 [4]
  - `_rollback_official_cdb_state` 1859-1882 [4]
- `download_and_install` 1952-1971 [4]
- `_download_and_install_locked` 1973-2122 [4]
