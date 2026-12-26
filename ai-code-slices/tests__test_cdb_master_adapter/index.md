# `tests/test_cdb_master_adapter.py` — 2716L | 125.0 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:c67994035cdb
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `CdbMasterAdapterTests` [2-5]

## Context
- **Imports:** `__future__`, `hashlib`, `io`, `json`, `os`, `re`, `shutil`, `sqlite3`, `tempfile`, `threading`, `unittest`, `argparse`, `contextlib`, `dataclasses`, `pathlib`, `types`, `cryptography`, `src`, `tests`; 1 deferred
- **Classes:** `CdbMasterAdapterTests(unittest.TestCase)` L559-2712 [2-5]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-558.py.txt`](01_L1-558.py.txt) | 1-558 | 20.1 | module: `_sha256_file`..`_build_synthetic_obfuscated_db` (3) |
| 2 | [`02_L559-1137.py.txt`](02_L559-1137.py.txt) | 559-1137 | 29.9 | CdbMasterAdapterTests: `test_literal_v1_prefix_and_untyped_projection_preserve_integer`..`test_provider_allowlist_non_destructive_migration_and_cache_reset` (11) |
| 3 | [`03_L1138-1680.py.txt`](03_L1138-1680.py.txt) | 1138-1680 | 25.6 | CdbMasterAdapterTests: `test_database_updater_official_cdb_reuses_verified_local_cdb_and_inspects_manifest`..`test_divergent_twin_tables_fail_closed_for_row_count_and_content_mismatch` (7) |
| 4 | [`04_L1681-2177.py.txt`](04_L1681-2177.py.txt) | 1681-2177 | 23.3 | CdbMasterAdapterTests: `test_badge_status_fallback_never_fabricates_authenticated_or_rsa`..`test_adapter_contract_fingerprint_invalidates_cache_on_spec_change_and_legacy_missing` (6) |
| 5 | [`05_L2178-2716.py.txt`](05_L2178-2716.py.txt) | 2178-2716 | 26.2 | CdbMasterAdapterTests: `test_adapter_canonicalizes_composite_pk_ddl_and_rejects_duplicate_specs`..`test_delta_rejects_stale_adapter_schema_and_contract_without_affecting_non_cdb` (5) |

## Symbols

### `module`
- `_sha256_file` 81-86 [1]
- `_make_pairs` 89-90 [1]
- `_build_synthetic_obfuscated_db` 93-556 [1]
  - `create_twins` 114-132 [1]

### `class CdbMasterAdapterTests` (559-2712) [2-5]
- `test_literal_v1_prefix_and_untyped_projection_preserve_integer` 560-576 [2]
- `test_rejects_replaced_then_restored_cdb_without_manifest` 578-599 [2]
  - `swapped` 587-594 [2]
- `test_sources_and_adapter_contain_zero_japanese_dialogue` 601-657 [2]
- `test_derived_real_tables_declared_pks_immutability_and_reuse` 659-736 [2]
- `test_skill_extension_contract` 738-747 [2]
- `test_baseline_content_and_secondary_drift` 749-785 [2]
- `test_skill_cache_upgrade_sparse_drift_and_required_failure` 787-865 [2]
  - `build` 800-813 [2]
  - `drift` 830-833 [2]
- `test_unit_skill_unmapped_zero_census_requires_review_on_drift` 867-894 [2]
- `test_delta_snapshot_stability_and_failure_degradation` 896-969 [2]
- `test_metadata_catalog_alias_catalog_and_cysp2skel_parity` 971-1015 [2]
- `test_provider_allowlist_non_destructive_migration_and_cache_reset` 1017-1136 [2]
- `test_database_updater_official_cdb_reuses_verified_local_cdb_and_inspects_manifest` 1138-1199 [3]
  - `fake_build_derived` 1176-1183 [3]
- `test_real_0003_cdb_full_parity` 1201-1338 [3]
- `test_stale_or_corrupt_cdb_provenance_does_not_invalidate_non_cdb_master_db` 1340-1422 [3]
- `test_symlink_rejection_runs_before_resolve_on_target_and_provenance` 1424-1478 [3]
  - `_record_reject` 1434-1436 [3]
- `test_input_output_and_provenance_path_aliasing_rejected_without_mutation` 1480-1524 [3]
- `test_create_table_ddl_sanitizes_column_types_to_canonical_sqlite_affinities` 1526-1606 [3]
  - `_inject_hostile_column_types` 1562-1569 [3]
- `test_divergent_twin_tables_fail_closed_for_row_count_and_content_mismatch` 1608-1679 [3]
- `test_badge_status_fallback_never_fabricates_authenticated_or_rsa` 1681-1743 [4]
- `test_adapter_reuse_checks_expected_size_md5_truth_version_and_provenance_completeness` 1745-1824 [4]
- `test_database_updater_official_cdb_rebuilds_on_missing_provenance_and_rolls_back_on_meta_failure` 1826-1979 [4]
  - `fake_build_derived` 1863-1870 [4]
  - `_fail_meta_replace` 1962-1965 [4]
- `test_reset_settings_and_dataminer_provider_switch_invalidate_cached_mdb` 1981-2062 [4]
  - `_fake_for_settings` 2036-2038 [4]
- `test_cli_resolve_alias_uses_active_provider_master_db` 2064-2102 [4]
- `test_adapter_contract_fingerprint_invalidates_cache_on_spec_change_and_legacy_missing` 2104-2176 [4]
- `test_adapter_canonicalizes_composite_pk_ddl_and_rejects_duplicate_specs` 2178-2265 [5]
- `test_adapter_dynamic_default_specs_schema_version_reuse_and_optional_error_wording` 2267-2398 [5]
- `test_wave2_string_pk_and_value_anchored_exact_projections` 2400-2513 [5]
- `test_updater_contract_drift_local_rebuild_and_offline_contract_enforcement` 2515-2677 [5]
  - `fake_build_derived` 2552-2558 [5]
- `test_delta_rejects_stale_adapter_schema_and_contract_without_affecting_non_cdb` 2679-2712 [5]
