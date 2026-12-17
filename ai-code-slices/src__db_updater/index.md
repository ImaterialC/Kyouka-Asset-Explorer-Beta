# `src/db_updater.py` — 1630L | 65.7 KB | `python_ast` (valid) | Base: `9a9b0fa` | sha256-lf:3ce57b8ab8ce
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `DatabaseUpdater` [1-3]

## Context
- **Imports:** `__future__`, `errno`, `hashlib`, `ipaddress`, `json`, `os`, `re`, `shutil`, `socket`, `sqlite3`, `tempfile`, `threading`, `time`, `contextlib`, `dataclasses`, `http`, `pathlib`, `typing`, `urllib`, `.config`, `.metadata_catalog`; 11 deferred
- **Classes (7):**
  - `_PinnedHTTPSHandler(HTTPSHandler)` L170-190 [1]
  - `_HTTPSOnlyRedirectHandler(HTTPRedirectHandler)` L193-205 [1]
  - `DatabaseUpdateError(RuntimeError)` L283-284 [1]
  - `DatabaseUpdateCancelledError(DatabaseUpdateError)` L287-288 [1]
  - `RemoteDatabaseInfo` L383-394 [1]
  - `DatabaseValidation` L397-401 [1]
  - `DatabaseUpdater` L454-1630 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-539.py.txt`](01_L1-539.py.txt) | 1-539 | 19.1 | module: `_validate_https_endpoint`..`for_settings` (18) |
| 2 | [`02_L540-1067.py.txt`](02_L540-1067.py.txt) | 540-1067 | 21.8 | DatabaseUpdater: `_log`..`ensure_latest` (19) |
| 3 | [`03_L1068-1630.py.txt`](03_L1068-1630.py.txt) | 1068-1630 | 24.8 | DatabaseUpdater: `_ensure_latest_locked`..`_download_and_install_locked` (5) |

## Symbols

### `module`
- `_validate_https_endpoint` 53-70 [1]
- `_resolve_public_addresses` 73-138 [1]
- `_pinned_https_connection_class` 141-167 [1]
  - cls `PinnedHTTPSConnection` 145-165 [1]
    - `__init__` 146-150 [1]
    - `_connect_to_validated_ip` 152-165 [1]
- `_open_https_url` 208-230 [1]
- `master_db_source_details` 233-247 [1]
- `bundled_database_candidates` 264-275 [1]
- `_raise_if_cancelled` 291-293 [1]
- `_master_db_update_lock` 299-356 [1]
- `_create_unique_staging_path` 359-371 [1]
- `_enforce_master_db_download_limit` 374-380 [1]
- `_header` 404-409 [1]
- `parse_remote_database_info` 412-451 [1]

### `class _PinnedHTTPSHandler` (170-190) [1]
- `https_open` 173-190 [1]

### `class _HTTPSOnlyRedirectHandler` (193-205) [1]
- `redirect_request` 196-205 [1]

### `class DatabaseUpdateError` (283-284) [1]

### `class DatabaseUpdateCancelledError` (287-288) [1]

### `class RemoteDatabaseInfo` (383-394) [1]

### `class DatabaseValidation` (397-401) [1]

### `class DatabaseUpdater` (454-1630) [1-3]
- `__init__` 457-493 [1]
- `set_telemetry` 495-497 [1]
- `_tracked_https_open` 499-510 [1]
- `for_settings` 512-538 [1]
- `_log` 540-549 [2]
- `validate_database_file` 551-624 [2]
- `get_local_metadata` 626-633 [2]
- `_record_adopted_database` 635-675 [2]
- `_downloader_settings` 677-683 [2]
- `_cdb_cache_dir` 685-686 [2]
- `_resolve_official_cdb_target` 688-759 [2]
- `_file_md5` 761-767 [2]
- `_file_sha256` 769-775 [2]
- `_is_valid_hex` 777-779 [2]
- `_read_official_cdb_provenance` 781-791 [2]
- `_is_local_official_cdb_contract_current` 793-833 [2]
- `_local_cdb_candidates` 835-846 [2]
- `_find_verified_local_cdb_for_offline_rebuild` 848-905 [2]
- `_find_verified_local_cdb` 907-943 [2]
- `inspect_remote` 945-982 [2]
- `check_for_update` 984-990 [2]
- `_needs_update` 992-1049 [2]
- `ensure_latest` 1051-1066 [2]
- `_ensure_latest_locked` 1068-1224 [3]
- `_download_and_install_official_cdb_locked` 1226-1297 [3]
- `_install_official_cdb_from_local_locked` 1299-1458 [3]
  - `_rollback_official_cdb_state` 1367-1390 [3]
- `download_and_install` 1460-1479 [3]
- `_download_and_install_locked` 1481-1630 [3]
