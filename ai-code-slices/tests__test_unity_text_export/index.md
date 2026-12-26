# `tests/test_unity_text_export.py` — 1512L | 69.5 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:74554092ba7f
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `UnityTextExporterAndParserLabTests` [2-3]

## Context
- **Imports:** `__future__`, `base64`, `csv`, `json`, `os`, `sqlite3`, `struct`, `tempfile`, `unittest`, `pathlib`, `types`, `src`
- **Classes (5):**
  - `StoryDeserializerStreamingTests(unittest.TestCase)` L170-292 [1]
  - `UnityTextBoundsAndTypeTreeTests(unittest.TestCase)` L295-442 [1]
  - `InventoryV7AndIndexV5Tests(unittest.TestCase)` L445-606 [2]
  - `PayloadSnifferAndMonoBehaviourTests(unittest.TestCase)` L609-732 [2]
  - `UnityTextExporterAndParserLabTests(unittest.TestCase)` L735-1508 [2-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-444.py.txt`](01_L1-444.py.txt) | 1-444 | 18.1 | module: `_encode_story_arg`..`test_has_game_specific_typetree_rejects_generic_header_and_empty_assembly` (12) |
| 2 | [`02_L445-968.py.txt`](02_L445-968.py.txt) | 445-968 | 24.5 | module: `test_legacy_v1_pre_object_index_migrates_to_v7`..`test_story_deserializer_mid_command_max_fields_unknown_cap_and_arg_size_skip` (9) |
| 3 | [`03_L969-1512.py.txt`](03_L969-1512.py.txt) | 969-1512 | 26.9 | UnityTextExporterAndParserLabTests: `test_unity_text_surrogate_rejection_bom_json_and_generic_typetree_levels`..`test_unity_text_export_100pct_load_failure_writer_abort_and_rollback_errors` (5) |

## Symbols

### `module`
- `_encode_story_arg` 84-86 [1]
- `_pack_story_command` 89-95 [1]
- `_build_story_payload` 98-102 [1]
- `_make_fake_object` 105-155 [1]
  - cls `_FakeObj` 135-153 [1]
    - `__init__` 136-142 [1]
    - `read` 144-145 [1]
    - `read_typetree` 147-150 [1]
    - `peek_name` 152-153 [1]
- `_make_script_ref` 158-167 [1]

### `class StoryDeserializerStreamingTests` (170-292) [1]
- `test_legacy_golden_master_freeze` 171-198 [1]
- `test_streaming_lossless_emits_all_opcodes_without_clean_text` 200-230 [1]
- `test_streaming_bounds_exact_vs_overflow_and_anomalies` 232-292 [1]

### `class UnityTextBoundsAndTypeTreeTests` (295-442) [1]
- `test_non_unity_manifest_routes_and_load_guards` 296-325 [1]
- `test_deep_json_is_partial_and_extensionless_bundle_keeps_sibling` 327-348 [1]
- `test_exact_vs_overflow_bounds_and_full_path_identity` 350-397 [1]
- `test_has_game_specific_typetree_rejects_generic_header_and_empty_assembly` 399-442 [1]

### `class InventoryV7AndIndexV5Tests` (445-606) [2]
- `test_legacy_v1_pre_object_index_migrates_to_v7` 446-496 [2]
- `test_preview_vs_corpus_stamping_and_partial_never_current` 498-580 [2]
- `test_bundle_content_index_v5_partial_never_excludes` 582-606 [2]

### `class PayloadSnifferAndMonoBehaviourTests` (609-732) [2]
- `test_payload_sniffer_matrix_and_precedence` 610-651 [2]
- `test_consttext_and_subtitle_honest_extraction` 653-732 [2]

### `class UnityTextExporterAndParserLabTests` (735-1508) [2-3]
- `test_g07_never_calls_unitypy_on_forbidden_files_or_magic` 736-765 [2]
- `test_end_to_end_export_formula_hardening_zero_jp_coverage_and_rollback` 767-911 [2]
  - `_failing_promote` 884-888 [2]
- `test_cli_export_unity_text_argument_parsing` 913-932 [2]
- `test_story_deserializer_mid_command_max_fields_unknown_cap_and_arg_size_skip` 934-967 [2]
- `test_unity_text_surrogate_rejection_bom_json_and_generic_typetree_levels` 969-994 [3]
- `test_bundle_content_index_story_sniffer_utf8_and_v5_fail_closed` 996-1054 [3]
- `test_asset_bundle_and_inventory_unparsed_typetree_atomic_migration_and_v7_cols` 1056-1233 [3]
  - cls `_FailingConn` 1198-1213 [3]
    - `__init__` 1199-1200 [3]
    - `__enter__` 1201-1203 [3]
    - `__exit__` 1204-1205 [3]
    - `execute` 1206-1209 [3]
    - `executemany` 1210-1211 [3]
    - `close` 1212-1213 [3]
- `test_unity_text_export_limits_max_files_hardlinks_magic_spine_and_budget` 1235-1408 [3]
- `test_unity_text_export_100pct_load_failure_writer_abort_and_rollback_errors` 1410-1508 [3]
  - `_flaky_replace` 1470-1475 [3]
  - `_fail_second_promote` 1480-1484 [3]
