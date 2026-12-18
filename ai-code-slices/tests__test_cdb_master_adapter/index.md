# `tests/test_cdb_master_adapter.py` — 2290L | 102.6 KB | `python_ast` (valid) | Base: `4235823` | sha256-lf:632560afdb68
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `CdbMasterAdapterTests` [2-5]

## Context
- **Imports:** `__future__`, `hashlib`, `io`, `json`, `os`, `re`, `shutil`, `sqlite3`, `tempfile`, `threading`, `unittest`, `argparse`, `contextlib`, `pathlib`, `types`, `src`, `tests`; 1 deferred
- **Classes:** `CdbMasterAdapterTests(unittest.TestCase)` L544-2286 [2-5]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-543.py.txt`](01_L1-543.py.txt) | 1-543 | 19.6 | module: `_sha256_file`..`_build_synthetic_obfuscated_db` (3) |
| 2 | [`02_L544-979.py.txt`](02_L544-979.py.txt) | 544-979 | 21.0 | CdbMasterAdapterTests: `test_sources_and_adapter_contain_zero_japanese_dialogue`..`test_database_updater_official_cdb_reuses_verified_local_cdb_and_inspects_manifest` (6) |
| 3 | [`03_L980-1421.py.txt`](03_L980-1421.py.txt) | 980-1421 | 20.5 | CdbMasterAdapterTests: `test_real_0003_cdb_full_parity`..`test_divergent_twin_tables_fail_closed_for_row_count_and_content_mismatch` (6) |
| 4 | [`04_L1422-1828.py.txt`](04_L1422-1828.py.txt) | 1422-1828 | 19.4 | CdbMasterAdapterTests: `test_badge_status_fallback_never_fabricates_authenticated_or_rsa`..`test_cli_resolve_alias_uses_active_provider_master_db` (5) |
| 5 | [`05_L1829-2290.py.txt`](05_L1829-2290.py.txt) | 1829-2290 | 22.0 | CdbMasterAdapterTests: `test_adapter_contract_fingerprint_invalidates_cache_on_spec_change_and_legacy_missing`..`test_delta_rejects_stale_adapter_schema_and_contract_without_affecting_non_cdb` (5) |

## Symbols

### `module`
- `_sha256_file` 66-71 [1]
- `_make_pairs` 74-75 [1]
- `_build_synthetic_obfuscated_db` 78-541 [1]
  - `create_twins` 99-117 [1]

### `class CdbMasterAdapterTests` (544-2286) [2-5]
- `test_sources_and_adapter_contain_zero_japanese_dialogue` 545-594 [2]
- `test_derived_real_tables_declared_pks_immutability_and_reuse` 596-673 [2]
- `test_delta_snapshot_stability_and_failure_degradation` 675-748 [2]
- `test_metadata_catalog_alias_catalog_and_cysp2skel_parity` 750-794 [2]
- `test_provider_allowlist_non_destructive_migration_and_cache_reset` 796-915 [2]
- `test_database_updater_official_cdb_reuses_verified_local_cdb_and_inspects_manifest` 917-978 [2]
  - `fake_build_derived` 955-962 [2]
- `test_real_0003_cdb_full_parity` 980-1079 [3]
- `test_stale_or_corrupt_cdb_provenance_does_not_invalidate_non_cdb_master_db` 1081-1163 [3]
- `test_symlink_rejection_runs_before_resolve_on_target_and_provenance` 1165-1219 [3]
  - `_record_reject` 1175-1177 [3]
- `test_input_output_and_provenance_path_aliasing_rejected_without_mutation` 1221-1265 [3]
- `test_create_table_ddl_sanitizes_column_types_to_canonical_sqlite_affinities` 1267-1347 [3]
  - `_inject_hostile_column_types` 1303-1310 [3]
- `test_divergent_twin_tables_fail_closed_for_row_count_and_content_mismatch` 1349-1420 [3]
- `test_badge_status_fallback_never_fabricates_authenticated_or_rsa` 1422-1484 [4]
- `test_adapter_reuse_checks_expected_size_md5_truth_version_and_provenance_completeness` 1486-1565 [4]
- `test_database_updater_official_cdb_rebuilds_on_missing_provenance_and_rolls_back_on_meta_failure` 1567-1704 [4]
  - `fake_build_derived` 1604-1611 [4]
  - `_fail_meta_replace` 1687-1690 [4]
- `test_reset_settings_and_dataminer_provider_switch_invalidate_cached_mdb` 1706-1787 [4]
  - `_fake_for_settings` 1761-1763 [4]
- `test_cli_resolve_alias_uses_active_provider_master_db` 1789-1827 [4]
- `test_adapter_contract_fingerprint_invalidates_cache_on_spec_change_and_legacy_missing` 1829-1895 [5]
- `test_adapter_canonicalizes_composite_pk_ddl_and_rejects_duplicate_specs` 1897-1984 [5]
- `test_adapter_dynamic_default_specs_schema_version_reuse_and_optional_error_wording` 1986-2087 [5]
- `test_updater_contract_drift_local_rebuild_and_offline_contract_enforcement` 2089-2251 [5]
  - `fake_build_derived` 2126-2132 [5]
- `test_delta_rejects_stale_adapter_schema_and_contract_without_affecting_non_cdb` 2253-2286 [5]
