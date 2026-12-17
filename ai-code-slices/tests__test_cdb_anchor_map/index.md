# `tests/test_cdb_anchor_map.py` — 2558L | 120.5 KB | `python_ast` (valid) | Base: `7f87084` | sha256-lf:8eeff26432a2
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `CdbAnchorMapTests` [1-5]

## Context
- **Imports:** `__future__`, `csv`, `hashlib`, `io`, `json`, `re`, `sqlite3`, `tempfile`, `unittest`, `contextlib`, `pathlib`, `cryptography`, `src`, `tests`; 1 deferred
- **Classes:** `CdbAnchorMapTests(unittest.TestCase)` L382-2554 [1-5]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-562.py.txt`](01_L1-562.py.txt) | 1-562 | 24.5 | module: `_obfuscate_name`..`test_synthetic_twin_dedup_multi_text_mapping_and_formula_hardening` (4) |
| 2 | [`02_L563-1082.py.txt`](02_L563-1082.py.txt) | 563-1082 | 25.9 | CdbAnchorMapTests: `test_diverging_twin_row_counts_fails_closed_without_guessing`..`test_resolve_default_cdb_export_dir_uses_timestamped_run_subfolder_when_occupied` (8) |
| 3 | [`03_L1083-1576.py.txt`](03_L1083-1576.py.txt) | 1083-1576 | 24.5 | CdbAnchorMapTests: `_build_synthetic_all_10_categories_db` |
| 4 | [`04_L1577-2057.py.txt`](04_L1577-2057.py.txt) | 1577-2057 | 23.1 | CdbAnchorMapTests: `test_synthetic_all_10_categories_20_tables_and_room_item_detail_composite_pk`..`test_cross_spec_physical_table_collision_fails_closed` (11) |
| 5 | [`05_L2058-2558.py.txt`](05_L2058-2558.py.txt) | 2058-2558 | 22.5 | CdbAnchorMapTests: `test_composite_pk_canonical_ordering_ignores_swapped_physical_pk_order`..`test_cli_export_scope_validation_report_distinctness_and_default_dir_collisions` (9) |

## Symbols

### `module`
- `_obfuscate_name` 28-29 [1]
- `_build_synthetic_obfuscated_sqlite` 32-379 [1]
  - `create_pair` 246-268 [1]
  - `uc_rows` 276-283 [1]
  - `rc_rows` 293-300 [1]
  - `sd_rows` 309-315 [1]
  - `sa_rows` 325-331 [1]
  - `ue_rows` 340-346 [1]
  - `ec_rows` 352-353 [1]
  - `ud_rows` 363-372 [1]

### `class CdbAnchorMapTests` (382-2554) [1-5]
- `test_default_anchor_specs_contain_zero_japanese_dialogue` 383-487 [1]
- `test_synthetic_twin_dedup_multi_text_mapping_and_formula_hardening` 489-561 [1]
- `test_diverging_twin_row_counts_fails_closed_without_guessing` 563-589 [2]
- `test_unresolved_or_ambiguous_table_fails_cleanly_without_guessing` 591-630 [2]
- `test_cli_export_cdb_text_end_to_end_exit_codes_and_isolation` 632-732 [2]
- `test_overwrite_protection_and_sqlite_identity_mismatch` 734-773 [2]
- `test_cli_export_argument_validation` 775-790 [2]
- `test_real_0003_cdb_nonstory_extraction_and_hash_preservation` 792-944 [2]
- `test_composite_pk_entry_id_record_key_uniqueness_and_deterministic_ordering` 946-1038 [2]
- `test_resolve_default_cdb_export_dir_uses_timestamped_run_subfolder_when_occupied` 1040-1081 [2]
- `_build_synthetic_all_10_categories_db` 1083-1575 [3]
  - `add_pair` 1426-1440 [3]
- `test_synthetic_all_10_categories_20_tables_and_room_item_detail_composite_pk` 1577-1632 [4]
- `test_optional_missing_and_zero_row_tables_do_not_fail_export_and_record_status` 1634-1666 [4]
- `test_ambiguous_optional_table_fails_closed` 1668-1687 [4]
- `test_category_scoped_resolution_ignores_missing_unrelated_tables` 1689-1706 [4]
- `test_cli_export_categories_all_and_c3_subset` 1708-1740 [4]
- `test_resolve_cdb_anchor_map_honors_explicit_required_tables_for_optional_spec` 1742-1757 [4]
- `test_optional_table_secondary_anchor_miss_downgrades_with_warning_while_required_fails_closed` 1759-1799 [4]
- `test_mixed_optional_category_coverage_reports_partial_status` 1801-1867 [4]
- `test_secondary_composite_column_anchors_resolve_and_export_deterministically` 1869-1964 [4]
- `test_duplicate_logical_name_specs_fail_closed` 1966-1984 [4]
- `test_cross_spec_physical_table_collision_fails_closed` 1986-2056 [4]
- `test_composite_pk_canonical_ordering_ignores_swapped_physical_pk_order` 2058-2138 [5]
- `test_export_groups_active_specs_dynamically_for_custom_category_specs` 2140-2194 [5]
- `test_explicit_required_table_absent_from_scoped_specs_fails_closed` 2196-2227 [5]
- `test_unconfigured_requested_category_fails_closed_in_export_and_sqlite_helper` 2229-2281 [5]
- `test_canonical_pk_columns_rejects_duplicates_and_arity_mismatch` 2283-2327 [5]
- `test_optional_table_failure_message_does_not_hardcode_required` 2329-2344 [5]
- `test_value_column_anchors_and_master_adapter_spec_digests_are_valid` 2346-2425 [5]
- `test_cli_export_categories_talent_knight_and_abyss_deep` 2427-2499 [5]
- `test_cli_export_scope_validation_report_distinctness_and_default_dir_collisions` 2501-2554 [5]
