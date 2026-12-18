# `tests/test_unity_text_export.py` — 1427L | 64.8 KB | `python_ast` (valid) | Base: `4235823` | sha256-lf:bf5b19d39e60
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `UnityTextExporterAndParserLabTests` [2-3]

## Context
- **Imports:** `__future__`, `base64`, `csv`, `json`, `os`, `sqlite3`, `struct`, `tempfile`, `unittest`, `pathlib`, `types`, `src`
- **Classes (5):**
  - `StoryDeserializerStreamingTests(unittest.TestCase)` L167-289 [1]
  - `UnityTextBoundsAndTypeTreeTests(unittest.TestCase)` L292-385 [1]
  - `InventoryV7AndIndexV5Tests(unittest.TestCase)` L388-549 [1]
  - `PayloadSnifferAndMonoBehaviourTests(unittest.TestCase)` L552-675 [2]
  - `UnityTextExporterAndParserLabTests(unittest.TestCase)` L678-1423 [2-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-551.py.txt`](01_L1-551.py.txt) | 1-551 | 22.0 | module: `_encode_story_arg`..`test_bundle_content_index_v5_partial_never_excludes` (13) |
| 2 | [`02_L552-970.py.txt`](02_L552-970.py.txt) | 552-970 | 20.1 | module: `test_payload_sniffer_matrix_and_precedence`..`test_bundle_content_index_story_sniffer_utf8_and_v5_fail_closed` (8) |
| 3 | [`03_L971-1427.py.txt`](03_L971-1427.py.txt) | 971-1427 | 22.7 | UnityTextExporterAndParserLabTests: `test_asset_bundle_and_inventory_unparsed_typetree_atomic_migration_and_v7_cols`..`test_unity_text_export_100pct_load_failure_writer_abort_and_rollback_errors` (3) |

## Symbols

### `module`
- `_encode_story_arg` 81-83 [1]
- `_pack_story_command` 86-92 [1]
- `_build_story_payload` 95-99 [1]
- `_make_fake_object` 102-152 [1]
  - cls `_FakeObj` 132-150 [1]
    - `__init__` 133-139 [1]
    - `read` 141-142 [1]
    - `read_typetree` 144-147 [1]
    - `peek_name` 149-150 [1]
- `_make_script_ref` 155-164 [1]

### `class StoryDeserializerStreamingTests` (167-289) [1]
- `test_legacy_golden_master_freeze` 168-195 [1]
- `test_streaming_lossless_emits_all_opcodes_without_clean_text` 197-227 [1]
- `test_streaming_bounds_exact_vs_overflow_and_anomalies` 229-289 [1]

### `class UnityTextBoundsAndTypeTreeTests` (292-385) [1]
- `test_exact_vs_overflow_bounds_and_full_path_identity` 293-340 [1]
- `test_has_game_specific_typetree_rejects_generic_header_and_empty_assembly` 342-385 [1]

### `class InventoryV7AndIndexV5Tests` (388-549) [1]
- `test_legacy_v1_pre_object_index_migrates_to_v7` 389-439 [1]
- `test_preview_vs_corpus_stamping_and_partial_never_current` 441-523 [1]
- `test_bundle_content_index_v5_partial_never_excludes` 525-549 [1]

### `class PayloadSnifferAndMonoBehaviourTests` (552-675) [2]
- `test_payload_sniffer_matrix_and_precedence` 553-594 [2]
- `test_consttext_and_subtitle_honest_extraction` 596-675 [2]

### `class UnityTextExporterAndParserLabTests` (678-1423) [2-3]
- `test_g07_never_calls_unitypy_on_forbidden_files_or_magic` 679-708 [2]
- `test_end_to_end_export_formula_hardening_zero_jp_coverage_and_rollback` 710-826 [2]
  - `_failing_promote` 799-803 [2]
- `test_cli_export_unity_text_argument_parsing` 828-847 [2]
- `test_story_deserializer_mid_command_max_fields_unknown_cap_and_arg_size_skip` 849-882 [2]
- `test_unity_text_surrogate_rejection_bom_json_and_generic_typetree_levels` 884-909 [2]
- `test_bundle_content_index_story_sniffer_utf8_and_v5_fail_closed` 911-969 [2]
- `test_asset_bundle_and_inventory_unparsed_typetree_atomic_migration_and_v7_cols` 971-1148 [3]
  - cls `_FailingConn` 1113-1128 [3]
    - `__init__` 1114-1115 [3]
    - `__enter__` 1116-1118 [3]
    - `__exit__` 1119-1120 [3]
    - `execute` 1121-1124 [3]
    - `executemany` 1125-1126 [3]
    - `close` 1127-1128 [3]
- `test_unity_text_export_limits_max_files_hardlinks_magic_spine_and_budget` 1150-1323 [3]
- `test_unity_text_export_100pct_load_failure_writer_abort_and_rollback_errors` 1325-1423 [3]
  - `_flaky_replace` 1385-1390 [3]
  - `_fail_second_promote` 1395-1399 [3]
