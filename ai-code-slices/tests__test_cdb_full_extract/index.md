# `tests/test_cdb_full_extract.py` — 902L | 43.4 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:c396d9623a04
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestCdbFullExtractIntegration` [1-2]

## Context
- **Imports:** `__future__`, `csv`, `hashlib`, `json`, `os`, `sqlite3`, `tempfile`, `unittest`, `pathlib`, `src`; 1 deferred
- **Classes (2):**
  - `TestCdbFullExtractUnit(unittest.TestCase)` L44-128 [1]
  - `TestCdbFullExtractIntegration(unittest.TestCase)` L131-898 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-502.py.txt`](01_L1-502.py.txt) | 1-502 | 24.1 | module: `_obf`..`test_tier1_plus_residual_subtraction_unit_data_semantics_and_unified_staging_rollback` (9) |
| 2 | [`02_L503-902.py.txt`](02_L503-902.py.txt) | 503-902 | 19.3 | TestCdbFullExtractIntegration: `test_full_jp_rejects_categories_and_empty_db_emits_valid_empty_outputs`..`test_tier1_subtraction_symmetry_with_distinct_twin_column_names` (10) |

## Symbols

### `module`
- `_obf` 25-26 [1]
- `_assert_decoded_json_has_zero_jp` 29-41 [1]

### `class TestCdbFullExtractUnit` (44-128) [1]
- `test_open_readonly_sqlite_operational_error_closes_connection_without_name_error` 47-98 [1]
  - cls `FailingConnection` 48-59 [1]
    - `set_progress_handler` 51-52 [1]
    - `execute` 54-56 [1]
    - `close` 58-59 [1]
- `test_sqlite_five_rule_affinity_and_type_exact_canonical_cells` 100-115 [1]
- `test_collision_free_pk_tokens_for_blob_float_null_and_delimiters` 117-128 [1]

### `class TestCdbFullExtractIntegration` (131-898) [1-2]
- `test_per_clique_classification_multi_clique_bucket_quad_singleton_divergent_unexpected` 134-240 [1]
- `test_stage3_swapped_composite_pk_null_pk_pkless_aliases_and_permutation_cap` 242-323 [1]
- `test_embedded_nul_non_text_affinity_blob_exclusion_and_glob_false_positive_filtering` 325-378 [1]
- `test_tier1_plus_residual_subtraction_unit_data_semantics_and_unified_staging_rollback` 380-501 [1]
- `test_full_jp_rejects_categories_and_empty_db_emits_valid_empty_outputs` 503-541 [2]
- `test_real_0003_cdb_m04b_census_parity_when_local_fixture_present` 543-578 [2]
- `test_japanese_text_glob_boundary_matrix_and_u3040_export` 580-628 [2]
- `test_duplicate_null_pks_and_colon_identifiers_produce_unique_entry_ids` 630-662 [2]
- `test_mid_loop_promotion_failure_rollback_overwrite_false_and_true` 664-717 [2]
  - `_fail_on_second` 678-682 [2]
- `test_permutation_cap_24_direct_stage3_pk_check_and_non_int_pk_twins` 719-766 [2]
- `test_shadowed_rowid_external_merge_sort_spill` 768-791 [2]
- `test_virtual_and_shadow_tables_skipped_while_check_ddl_table_exported` 793-827 [2]
- `test_unique_string_cap_saturation_and_at_least_metric` 829-871 [2]
- `test_tier1_subtraction_symmetry_with_distinct_twin_column_names` 873-898 [2]
