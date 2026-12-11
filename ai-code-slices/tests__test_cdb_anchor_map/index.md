# `tests/test_cdb_anchor_map.py` — 1856L | 87.5 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:5940d0fcc3a6
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `CdbAnchorMapTests` [1-4]

## Context
- **Imports:** `__future__`, `csv`, `hashlib`, `io`, `json`, `re`, `sqlite3`, `tempfile`, `unittest`, `contextlib`, `pathlib`, `cryptography`, `src`, `tests`
- **Classes:** `CdbAnchorMapTests(unittest.TestCase)` L382-1852 [1-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-517.py.txt`](01_L1-517.py.txt) | 1-517 | 21.9 | module: `_obfuscate_name`..`test_synthetic_twin_dedup_multi_text_mapping_and_formula_hardening` (4) |
| 2 | [`02_L518-995.py.txt`](02_L518-995.py.txt) | 518-995 | 23.2 | CdbAnchorMapTests: `test_diverging_twin_row_counts_fails_closed_without_guessing`..`test_resolve_default_cdb_export_dir_uses_timestamped_run_subfolder_when_occupied` (8) |
| 3 | [`03_L996-1489.py.txt`](03_L996-1489.py.txt) | 996-1489 | 24.5 | CdbAnchorMapTests: `_build_synthetic_all_10_categories_db` |
| 4 | [`04_L1490-1856.py.txt`](04_L1490-1856.py.txt) | 1490-1856 | 18.0 | CdbAnchorMapTests: `test_synthetic_all_10_categories_20_tables_and_room_item_detail_composite_pk`..`test_secondary_composite_column_anchors_resolve_and_export_deterministically` (9) |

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

### `class CdbAnchorMapTests` (382-1852) [1-4]
- `test_default_anchor_specs_contain_zero_japanese_dialogue` 383-443 [1]
- `test_synthetic_twin_dedup_multi_text_mapping_and_formula_hardening` 445-516 [1]
- `test_diverging_twin_row_counts_fails_closed_without_guessing` 518-544 [2]
- `test_unresolved_or_ambiguous_table_fails_cleanly_without_guessing` 546-584 [2]
- `test_cli_export_cdb_text_end_to_end_exit_codes_and_isolation` 586-683 [2]
- `test_overwrite_protection_and_sqlite_identity_mismatch` 685-724 [2]
- `test_cli_export_argument_validation` 726-741 [2]
- `test_real_0003_cdb_nonstory_extraction_and_hash_preservation` 743-857 [2]
- `test_composite_pk_entry_id_record_key_uniqueness_and_deterministic_ordering` 859-951 [2]
- `test_resolve_default_cdb_export_dir_uses_timestamped_run_subfolder_when_occupied` 953-994 [2]
- `_build_synthetic_all_10_categories_db` 996-1488 [3]
  - `add_pair` 1339-1353 [3]
- `test_synthetic_all_10_categories_20_tables_and_room_item_detail_composite_pk` 1490-1540 [4]
- `test_optional_missing_and_zero_row_tables_do_not_fail_export_and_record_status` 1542-1573 [4]
- `test_ambiguous_optional_table_fails_closed` 1575-1594 [4]
- `test_category_scoped_resolution_ignores_missing_unrelated_tables` 1596-1613 [4]
- `test_cli_export_categories_all_and_c3_subset` 1615-1645 [4]
- `test_resolve_cdb_anchor_map_honors_explicit_required_tables_for_optional_spec` 1647-1662 [4]
- `test_optional_table_secondary_anchor_miss_downgrades_with_warning_while_required_fails_closed` 1664-1704 [4]
- `test_mixed_optional_category_coverage_reports_partial_status` 1706-1755 [4]
- `test_secondary_composite_column_anchors_resolve_and_export_deterministically` 1757-1852 [4]
