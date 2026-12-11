# `tests/test_db_updater.py` — 1091L | 44.0 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:f6d0cd2a09ee
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `DatabaseUpdaterTests` [1-2]

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `multiprocessing`, `os`, `socket`, `sqlite3`, `threading`, `tempfile`, `time`, `unittest`, `contextlib`, `pathlib`, `urllib`, `src`; 1 deferred
- **Classes (3):**
  - `FakeResponse` L207-226 [1]
  - `CancelAfterFirstReadResponse(FakeResponse)` L229-238 [1]
  - `DatabaseUpdaterTests(unittest.TestCase)` L241-1087 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-534.py.txt`](01_L1-534.py.txt) | 1-534 | 19.4 | module: `_sqlite_connection`..`test_same_size_master_db_modification_is_detected_by_sidecar_sha256` (25) |
| 2 | [`02_L535-1091.py.txt`](02_L535-1091.py.txt) | 535-1091 | 24.6 | DatabaseUpdaterTests: `test_legacy_sidecar_without_sha256_keeps_existing_update_compatibility`..`test_missing_local_database_and_offline_source_raises_clear_error` (21) |

## Symbols

### `module`
- `_sqlite_connection` 19-27 [1]
- `create_full_master_db` 45-113 [1]
- `_master_db_download_process` 116-181 [1]
  - cls `ActiveResponse` 137-156 [1]
    - `__init__` 138-140 [1]
    - `__enter__` 142-143 [1]
    - `__exit__` 145-148 [1]
    - `read` 150-156 [1]
  - `fake_open` 158-162 [1]
- `_master_db_lock_process` 184-204 [1]

### `class FakeResponse` (207-226) [1]
- `__init__` 208-211 [1]
- `__enter__` 213-214 [1]
- `__exit__` 216-217 [1]
- `read` 219-226 [1]

### `class CancelAfterFirstReadResponse` (229-238) [1]
- `__init__` 230-232 [1]
- `read` 234-238 [1]

### `class DatabaseUpdaterTests` (241-1087) [1-2]
- `test_database_updater_rejects_direct_http_and_embedded_credentials` 242-252 [1]
- `test_master_db_redirect_handler_rejects_http_downgrade` 254-265 [1]
- `test_master_db_redirect_handler_allows_cross_host_https_redirect` 267-279 [1]
- `test_master_db_dns_rejects_private_loopback_and_mixed_answers` 281-326 [1]
- `test_pinned_https_handler_rejects_private_destination_before_connect` 328-333 [1]
- `test_pinned_https_handler_rejects_mixed_public_and_private_dns_before_connect` 335-357 [1]
- `test_master_db_dns_pins_validated_ip_and_keeps_tls_hostname` 359-408 [1]
  - `capture_open` 373-375 [1]
  - cls `FakeTLSContext` 386-391 [1]
    - `wrap_socket` 389-391 [1]
- `test_master_db_secure_opener_rejects_configured_proxies` 410-418 [1]
- `test_download_rejects_an_insecure_remote_info_url` 420-429 [1]
- `test_database_updater_uses_official_cdb_as_the_default_provider` 431-435 [1]
- `test_database_updater_supports_explicit_roboninon_provider` 437-444 [1]
- `test_database_updater_accepts_a_custom_https_provider` 446-456 [1]
- `test_custom_master_db_provider_requires_an_https_url` 458-466 [1]
- `test_changing_master_db_provider_marks_a_valid_local_copy_outdated` 468-492 [1]
- `test_same_size_master_db_modification_is_detected_by_sidecar_sha256` 494-533 [1]
- `test_legacy_sidecar_without_sha256_keeps_existing_update_compatibility` 535-556 [2]
- `test_parses_roboninon_versioned_filename_and_headers` 558-572 [2]
- `test_bundled_database_candidates_are_version_sorted` 574-587 [2]
- `test_offline_adopts_bundled_versioned_snapshot_and_records_version` 589-613 [2]
- `test_accepts_rfc5987_filename` 615-619 [2]
- `test_validates_full_database_and_required_spine_columns` 621-631 [2]
- `test_requires_skill_action_and_seven_year_navigation_tables` 633-646 [2]
- `test_rejects_incomplete_schema` 648-663 [2]
- `test_rejects_database_with_spine_tables_but_missing_comment_metadata` 665-685 [2]
- `test_database_download_stops_when_body_exceeds_declared_size` 687-717 [2]
- `test_database_download_rejects_oversized_remote_metadata_before_get` 720-747 [2]
- `test_database_download_rejects_oversized_get_content_length_before_staging` 749-777 [2]
- `test_database_download_caps_stream_when_content_length_is_missing` 779-804 [2]
- `test_master_db_update_lock_serializes_independent_processes` 806-832 [2]
- `test_download_and_install_serializes_processes_and_keeps_db_metadata_paired` 834-903 [2]
- `test_metadata_activation_failure_restores_previous_database_and_sidecar` 905-962 [2]
  - `fail_sidecar_replace` 936-939 [2]
- `test_downloads_and_atomically_installs_roboninon_database` 964-1003 [2]
  - `fake_urlopen` 982-987 [2]
- `test_cancelled_master_database_download_removes_partial_file` 1005-1038 [2]
- `test_valid_local_database_is_used_when_remote_is_unreachable` 1040-1053 [2]
- `test_offline_replaces_corrupt_active_database_with_valid_snapshot` 1055-1076 [2]
- `test_missing_local_database_and_offline_source_raises_clear_error` 1078-1087 [2]
