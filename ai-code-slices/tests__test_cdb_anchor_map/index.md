# `tests/test_cdb_anchor_map.py` — 2727L | 128.8 KB | `python_ast` (valid) | Base: `ed9ac07` | sha256-lf:7302259e8c08
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `CdbAnchorMapTests` [2-6]

## Context
- **Imports:** `__future__`, `csv`, `hashlib`, `io`, `json`, `re`, `sqlite3`, `tempfile`, `unittest`, `contextlib`, `dataclasses`, `pathlib`, `cryptography`, `src`, `tests`; 2 deferred
- **Classes:** `CdbAnchorMapTests(unittest.TestCase)` L387-2723 [2-6]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-386.py.txt`](01_L1-386.py.txt) | 1-386 | 15.0 | module: `_obfuscate_name`..`_build_synthetic_obfuscated_sqlite` (2) |
| 2 | [`02_L387-733.py.txt`](02_L387-733.py.txt) | 387-733 | 18.2 | CdbAnchorMapTests: `test_anchor_declaration_compatibility_and_validation`..`test_unresolved_or_ambiguous_table_fails_cleanly_without_guessing` (7) |
| 3 | [`03_L734-1184.py.txt`](03_L734-1184.py.txt) | 734-1184 | 22.6 | CdbAnchorMapTests: `test_cli_export_cdb_text_end_to_end_exit_codes_and_isolation`..`test_resolve_default_cdb_export_dir_uses_timestamped_run_subfolder_when_occupied` (6) |
| 4 | [`04_L1185-1678.py.txt`](04_L1185-1678.py.txt) | 1185-1678 | 24.5 | CdbAnchorMapTests: `_build_synthetic_all_10_categories_db` |
| 5 | [`05_L1679-2241.py.txt`](05_L1679-2241.py.txt) | 1679-2241 | 26.5 | CdbAnchorMapTests: `test_synthetic_all_10_categories_20_tables_and_room_item_detail_composite_pk`..`test_composite_pk_canonical_ordering_ignores_swapped_physical_pk_order` (12) |
| 6 | [`06_L2242-2727.py.txt`](06_L2242-2727.py.txt) | 2242-2727 | 21.9 | CdbAnchorMapTests: `test_export_groups_active_specs_dynamically_for_custom_category_specs`..`test_string_key_anchor_digest_collision_safety_and_resolution` (9) |

## Symbols

### `module`
- `_obfuscate_name` 33-34 [1]
- `_build_synthetic_obfuscated_sqlite` 37-384 [1]
  - `create_pair` 251-273 [1]
  - `uc_rows` 281-288 [1]
  - `rc_rows` 298-305 [1]
  - `sd_rows` 314-320 [1]
  - `sa_rows` 330-336 [1]
  - `ue_rows` 345-351 [1]
  - `ec_rows` 357-358 [1]
  - `ud_rows` 368-377 [1]

### `class CdbAnchorMapTests` (387-2723) [2-6]
- `test_anchor_declaration_compatibility_and_validation` 388-419 [2]
- `test_adapter_registry_ownership_and_overlap` 421-462 [2]
- `test_shape_index_exact_and_legacy_candidates` 464-473 [2]
- `test_default_anchor_specs_contain_zero_japanese_dialogue` 475-589 [2]
- `test_synthetic_twin_dedup_multi_text_mapping_and_formula_hardening` 591-663 [2]
- `test_diverging_twin_row_counts_fails_closed_without_guessing` 665-691 [2]
- `test_unresolved_or_ambiguous_table_fails_cleanly_without_guessing` 693-732 [2]
- `test_cli_export_cdb_text_end_to_end_exit_codes_and_isolation` 734-834 [3]
- `test_overwrite_protection_and_sqlite_identity_mismatch` 836-875 [3]
- `test_cli_export_argument_validation` 877-892 [3]
- `test_real_0003_cdb_nonstory_extraction_and_hash_preservation` 894-1046 [3]
- `test_composite_pk_entry_id_record_key_uniqueness_and_deterministic_ordering` 1048-1140 [3]
- `test_resolve_default_cdb_export_dir_uses_timestamped_run_subfolder_when_occupied` 1142-1183 [3]
- `_build_synthetic_all_10_categories_db` 1185-1677 [4]
  - `add_pair` 1528-1542 [4]
- `test_synthetic_all_10_categories_20_tables_and_room_item_detail_composite_pk` 1679-1734 [5]
- `test_optional_missing_and_zero_row_tables_do_not_fail_export_and_record_status` 1736-1768 [5]
- `test_ambiguous_optional_table_fails_closed` 1770-1789 [5]
- `test_category_scoped_resolution_ignores_missing_unrelated_tables` 1791-1808 [5]
- `test_cli_export_categories_all_and_c3_subset` 1810-1842 [5]
- `test_resolve_cdb_anchor_map_honors_explicit_required_tables_for_optional_spec` 1844-1859 [5]
- `test_optional_table_secondary_anchor_miss_downgrades_with_warning_while_required_fails_closed` 1861-1901 [5]
- `test_mixed_optional_category_coverage_reports_partial_status` 1903-1969 [5]
- `test_secondary_composite_column_anchors_resolve_and_export_deterministically` 1971-2066 [5]
- `test_duplicate_logical_name_specs_fail_closed` 2068-2086 [5]
- `test_cross_spec_physical_table_collision_fails_closed` 2088-2158 [5]
- `test_composite_pk_canonical_ordering_ignores_swapped_physical_pk_order` 2160-2240 [5]
- `test_export_groups_active_specs_dynamically_for_custom_category_specs` 2242-2296 [6]
- `test_explicit_required_table_absent_from_scoped_specs_fails_closed` 2298-2329 [6]
- `test_unconfigured_requested_category_fails_closed_in_export_and_sqlite_helper` 2331-2383 [6]
- `test_canonical_pk_columns_rejects_duplicates_and_arity_mismatch` 2385-2429 [6]
- `test_optional_table_failure_message_does_not_hardcode_required` 2431-2446 [6]
- `test_value_column_anchors_and_master_adapter_spec_digests_are_valid` 2448-2527 [6]
- `test_cli_export_categories_talent_knight_and_abyss_deep` 2529-2601 [6]
- `test_cli_export_scope_validation_report_distinctness_and_default_dir_collisions` 2603-2656 [6]
- `test_string_key_anchor_digest_collision_safety_and_resolution` 2659-2723 [6]
