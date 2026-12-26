# `tests/test_cli_update_master_db.py` — 972L | 40.7 KB | `python_ast` (valid) | Base: `ed9ac07` | sha256-lf:e50315010d89
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `UpdaterEnsureLatestDetailedTests` [1-2]

## Context
- **Imports:** `__future__`, `contextlib`, `hashlib`, `io`, `json`, `multiprocessing`, `re`, `sqlite3`, `subprocess`, `sys`, `tempfile`, `threading`, `time`, `unittest`, `argparse`, `pathlib`, `priconne_asset_extractor`, `src`
- **Classes (3):**
  - `UpdaterEnsureLatestDetailedTests(unittest.TestCase)` L211-634 [1-2]
  - `LockTimeoutTests(unittest.TestCase)` L637-696 [2]
  - `CliUpdateMasterDbTests(unittest.TestCase)` L699-968 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-490.py.txt`](01_L1-490.py.txt) | 1-490 | 19.4 | module: `_create_valid_master_db`..`test_offline_fallback_when_contract_current` (9) |
| 2 | [`02_L491-972.py.txt`](02_L491-972.py.txt) | 491-972 | 21.4 | UpdaterEnsureLatestDetailedTests: `test_check_only_update_available_leaves_files_byte_identical`..`test_zero_raw_japanese_characters_in_touched_files` (12) |

## Symbols

### `module`
- `_create_valid_master_db` 75-148 [1]
- `_write_official_cdb_sidecars` 151-197 [1]
- `_hold_master_db_lock_process` 200-208 [1]

### `class UpdaterEnsureLatestDetailedTests` (211-634) [1-2]
- `_make_official_updater` 212-218 [1]
- `_fake_build_derived` 220-259 [1]
  - `_builder` 226-257 [1]
- `test_up_to_date_and_check_only_when_current` 261-313 [1]
- `test_updated_via_cdn_download_path` 315-365 [1]
  - `_fake_download` 344-346 [1]
- `test_rebuilt_local_on_contract_drift_force_and_offline` 367-463 [1]
- `test_offline_fallback_when_contract_current` 465-489 [1]
- `test_check_only_update_available_leaves_files_byte_identical` 491-582 [2]
- `test_non_cdb_provider_leaves_cdb_fields_null` 584-625 [2]
- `test_validation_guards_on_ensure_latest_detailed` 627-634 [2]

### `class LockTimeoutTests` (637-696) [2]
- `test_bounded_lock_timeout_across_processes_and_cli_json` 638-696 [2]

### `class CliUpdateMasterDbTests` (699-968) [2]
- `test_cli_exit_codes_for_all_runtime_statuses` 700-740 [2]
- `test_cli_error_and_cancelled_exit_codes_with_best_effort_prestate` 742-785 [2]
- `test_cli_argparse_validation_errors_exit_2` 787-808 [2]
- `test_json_stdout_purity_and_readonly_config` 810-857 [2]
  - `_noisy_ensure_latest_detailed` 814-826 [2]
- `test_backward_compat_run_noninteractive_namespace_without_new_attrs` 859-882 [2]
- `test_missing_requests_emits_valid_json_error_in_entrypoint` 884-901 [2]
- `test_subprocess_import_isolation_never_loads_gui_or_heavy_libs` 903-952 [2]
- `test_zero_raw_japanese_characters_in_touched_files` 954-968 [2]
