# `tests/test_cdb_master_adapter.py` — 1769L | 76.8 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:1ad09708dd2a
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `CdbMasterAdapterTests` [2-4]

## Context
- **Imports:** `__future__`, `hashlib`, `io`, `json`, `os`, `re`, `shutil`, `sqlite3`, `tempfile`, `unittest`, `argparse`, `contextlib`, `pathlib`, `types`, `src`, `tests`
- **Classes:** `CdbMasterAdapterTests(unittest.TestCase)` L543-1765 [2-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-542.py.txt`](01_L1-542.py.txt) | 1-542 | 19.6 | module: `_sha256_file`..`_build_synthetic_obfuscated_db` (3) |
| 2 | [`02_L543-965.py.txt`](02_L543-965.py.txt) | 543-965 | 20.1 | CdbMasterAdapterTests: `test_sources_and_adapter_contain_zero_japanese_dialogue`..`test_database_updater_official_cdb_reuses_verified_local_cdb_and_inspects_manifest` (6) |
| 3 | [`03_L966-1402.py.txt`](03_L966-1402.py.txt) | 966-1402 | 20.1 | CdbMasterAdapterTests: `test_real_0003_cdb_full_parity`..`test_divergent_twin_tables_fail_closed_for_row_count_and_content_mismatch` (6) |
| 4 | [`04_L1403-1769.py.txt`](04_L1403-1769.py.txt) | 1403-1769 | 17.0 | CdbMasterAdapterTests: `test_badge_status_fallback_never_fabricates_authenticated_or_rsa`..`test_cli_resolve_alias_uses_active_provider_master_db` (5) |

## Symbols

### `module`
- `_sha256_file` 65-70 [1]
- `_make_pairs` 73-74 [1]
- `_build_synthetic_obfuscated_db` 77-540 [1]
  - `create_twins` 98-116 [1]

### `class CdbMasterAdapterTests` (543-1765) [2-4]
- `test_sources_and_adapter_contain_zero_japanese_dialogue` 544-581 [2]
- `test_derived_real_tables_declared_pks_immutability_and_reuse` 583-660 [2]
- `test_delta_snapshot_stability_and_failure_degradation` 662-734 [2]
- `test_metadata_catalog_alias_catalog_and_cysp2skel_parity` 736-780 [2]
- `test_provider_allowlist_non_destructive_migration_and_cache_reset` 782-901 [2]
- `test_database_updater_official_cdb_reuses_verified_local_cdb_and_inspects_manifest` 903-964 [2]
  - `fake_build_derived` 941-948 [2]
- `test_real_0003_cdb_full_parity` 966-1061 [3]
- `test_stale_or_corrupt_cdb_provenance_does_not_invalidate_non_cdb_master_db` 1063-1144 [3]
- `test_symlink_rejection_runs_before_resolve_on_target_and_provenance` 1146-1200 [3]
  - `_record_reject` 1156-1158 [3]
- `test_input_output_and_provenance_path_aliasing_rejected_without_mutation` 1202-1246 [3]
- `test_create_table_ddl_sanitizes_column_types_to_canonical_sqlite_affinities` 1248-1328 [3]
  - `_inject_hostile_column_types` 1284-1291 [3]
- `test_divergent_twin_tables_fail_closed_for_row_count_and_content_mismatch` 1330-1401 [3]
- `test_badge_status_fallback_never_fabricates_authenticated_or_rsa` 1403-1465 [4]
- `test_adapter_reuse_checks_expected_size_md5_truth_version_and_provenance_completeness` 1467-1546 [4]
- `test_database_updater_official_cdb_rebuilds_on_missing_provenance_and_rolls_back_on_meta_failure` 1548-1649 [4]
  - `fake_build_derived` 1585-1592 [4]
  - `_fail_meta_replace` 1632-1635 [4]
- `test_reset_settings_and_dataminer_provider_switch_invalidate_cached_mdb` 1651-1725 [4]
  - `_fake_for_settings` 1699-1701 [4]
- `test_cli_resolve_alias_uses_active_provider_master_db` 1727-1765 [4]
