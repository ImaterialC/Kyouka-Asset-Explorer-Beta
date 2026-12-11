# `src/db_updater.py` — 1462L | 59.0 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:35181c267f15
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `DatabaseUpdater` [2-3]

## Context
- **Imports:** `__future__`, `errno`, `hashlib`, `ipaddress`, `json`, `os`, `re`, `shutil`, `socket`, `sqlite3`, `tempfile`, `threading`, `time`, `contextlib`, `dataclasses`, `http`, `pathlib`, `typing`, `urllib`, `.config`, `.metadata_catalog`; 11 deferred
- **Classes (7):**
  - `_PinnedHTTPSHandler(HTTPSHandler)` L170-190 [1]
  - `_HTTPSOnlyRedirectHandler(HTTPRedirectHandler)` L193-205 [1]
  - `DatabaseUpdateError(RuntimeError)` L283-284 [1]
  - `DatabaseUpdateCancelledError(DatabaseUpdateError)` L287-288 [1]
  - `RemoteDatabaseInfo` L383-394 [1]
  - `DatabaseValidation` L397-401 [1]
  - `DatabaseUpdater` L454-1462 [2-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-453.py.txt`](01_L1-453.py.txt) | 1-453 | 15.7 | module: `_validate_https_endpoint`..`parse_remote_database_info` (14) |
| 2 | [`02_L454-961.py.txt`](02_L454-961.py.txt) | 454-961 | 21.1 | DatabaseUpdater: `__init__`..`ensure_latest` (17) |
| 3 | [`03_L962-1462.py.txt`](03_L962-1462.py.txt) | 962-1462 | 22.2 | DatabaseUpdater: `_ensure_latest_locked`..`_download_and_install_locked` (4) |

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

### `class DatabaseUpdater` (454-1462) [2-3]
- `__init__` 457-490 [2]
- `set_telemetry` 492-494 [2]
- `_tracked_https_open` 496-507 [2]
- `for_settings` 509-535 [2]
- `_log` 537-546 [2]
- `validate_database_file` 548-621 [2]
- `get_local_metadata` 623-630 [2]
- `_record_adopted_database` 632-672 [2]
- `_downloader_settings` 674-680 [2]
- `_cdb_cache_dir` 682-683 [2]
- `_resolve_official_cdb_target` 685-756 [2]
- `_file_md5` 758-764 [2]
- `_find_verified_local_cdb` 766-802 [2]
- `inspect_remote` 804-841 [2]
- `check_for_update` 843-849 [2]
- `_needs_update` 851-943 [2]
- `ensure_latest` 945-960 [2]
- `_ensure_latest_locked` 962-1086 [3]
- `_download_and_install_official_cdb_locked` 1088-1290 [3]
  - `_rollback_official_cdb_state` 1201-1224 [3]
- `download_and_install` 1292-1311 [3]
- `_download_and_install_locked` 1313-1462 [3]
