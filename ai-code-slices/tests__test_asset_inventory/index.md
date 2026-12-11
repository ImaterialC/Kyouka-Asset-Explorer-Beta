# `tests/test_asset_inventory.py` — 1373L | 62.4 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:dfa3785d78a3
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AssetInventoryTests` [1-3]

## Context
- **Imports:** `__future__`, `hashlib`, `sqlite3`, `tempfile`, `unittest`, `contextlib`, `pathlib`, `src`
- **Classes:** `AssetInventoryTests(unittest.TestCase)` L33-1369 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-451.py.txt`](01_L1-451.py.txt) | 1-451 | 21.1 | module: `_sqlite_connection`..`test_v1_inventory_migrates_without_losing_existing_bundle_objects` (9) |
| 2 | [`02_L452-911.py.txt`](02_L452-911.py.txt) | 452-911 | 21.5 | AssetInventoryTests: `test_v3_inventory_migration_preserves_existing_japanese_text_rows`..`test_reindexing_replaces_stale_object_rows_atomically` (5) |
| 3 | [`03_L912-1373.py.txt`](03_L912-1373.py.txt) | 912-1373 | 19.8 | AssetInventoryTests: `test_same_bundle_basename_in_different_paths_remains_distinct`..`test_rejects_a_database_created_with_a_newer_schema` (7) |

## Symbols

### `module`
- `_sqlite_connection` 21-30 [1]

### `class AssetInventoryTests` (33-1369) [1-3]
- `test_indexes_and_searches_object_metadata_with_cdn_identity` 34-97 [1]
- `test_stores_pool_token_manifest_md5_and_actual_local_hashes_separately` 99-156 [1]
- `test_same_size_local_bundle_mutation_invalidates_inventory_and_text_scan` 158-181 [1]
- `test_inventory_local_digest_mismatch_invalidates_even_with_manifest_md5` 183-200 [1]
- `test_manifest_digest_requires_local_file_bytes` 202-219 [1]
- `test_manifest_md5_mismatch_does_not_replace_existing_inventory_rows` 221-263 [1]
- `test_indexes_and_exports_japanese_fields_with_exact_unity_provenance` 265-332 [1]
- `test_v1_inventory_migrates_without_losing_existing_bundle_objects` 334-450 [1]
- `test_v3_inventory_migration_preserves_existing_japanese_text_rows` 452-532 [2]
- `test_v3_migration_streams_object_and_text_rows_in_bounded_batches` 534-719 [2]
  - `observe_batches` 644-647 [2]
- `test_v3_migration_rolls_back_temporary_schema_on_copy_failure` 721-824 [2]
- `test_duplicate_path_ids_and_object_types_are_indexed_as_distinct_objects` 826-876 [2]
- `test_reindexing_replaces_stale_object_rows_atomically` 878-910 [2]
- `test_same_bundle_basename_in_different_paths_remains_distinct` 912-940 [3]
- `test_search_treats_sql_wildcards_as_literal_characters` 942-967 [3]
- `test_exact_japanese_text_lookup_uses_equality_and_truth_version` 969-1032 [3]
- `test_typed_identifier_tokens_match_object_names_and_containers_only` 1034-1142 [3]
- `test_v5_inventory_migration_adds_story_parser_columns_and_preserves_existing_rows` 1144-1255 [3]
- `test_story_id_identifier_matches_are_scoped_to_story_manifest_and_include_parsed_fields` 1257-1356 [3]
- `test_rejects_a_database_created_with_a_newer_schema` 1358-1369 [3]
