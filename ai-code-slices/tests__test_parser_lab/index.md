# `tests/test_parser_lab.py` — 1055L | 47.3 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:5fcf65a41d04
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ParserLabTests` [1-2]

## Context
- **Imports:** `__future__`, `base64`, `hashlib`, `struct`, `io`, `json`, `tempfile`, `unittest`, `contextlib`, `pathlib`, `types`, `cryptography`, `src`, `tests`
- **Classes (3):**
  - `FakeUnityObject` L39-63 [1]
  - `FakeEnvironment` L66-70 [1]
  - `ParserLabTests(unittest.TestCase)` L73-1051 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-529.py.txt`](01_L1-529.py.txt) | 1-529 | 22.2 | module: `_md5`..`test_story_command_id_telemetry_is_bounded` (20) |
| 2 | [`02_L530-1055.py.txt`](02_L530-1055.py.txt) | 530-1055 | 25.1 | ParserLabTests: `test_cli_validation_does_not_load_or_write_application_settings`..`test_real_cdb_and_sig_parser_lab_acceptance` (23) |

## Symbols

### `module`
- `_md5` 35-36 [1]

### `class FakeUnityObject` (39-63) [1]
- `__init__` 40-53 [1]
- `peek_name` 55-56 [1]
- `read` 58-63 [1]

### `class FakeEnvironment` (66-70) [1]
- `__init__` 67-70 [1]

### `class ParserLabTests` (73-1051) [1-2]
- `test_cli_exposes_local_sample_validation_and_optional_manifest_identity` 74-96 [1]
- `_sample` 98-102 [1]
- `_fake_unity` 104-111 [1]
- `test_unity_sample_reports_stages_hashes_and_japanese_text` 113-160 [1]
- `test_story_textasset_reports_payload_bytes_commands_and_path_id` 162-225 [1]
- `test_story_payload_byte_budget_skips_oversized_payload_and_reports_partial` 227-258 [1]
- `test_story_payload_byte_budget_checks_encoded_utf8_size` 260-281 [1]
- `test_story_payload_byte_budget_uses_memoryview_nbytes` 283-302 [1]
- `test_single_oversized_story_object_is_skipped_before_unitypy_read` 304-329 [1]
- `test_oversized_textasset_without_name_peek_is_skipped_conservatively` 331-358 [1]
- `test_oversized_non_story_textasset_is_not_counted_against_story_budget` 360-382 [1]
- `test_story_payload_byte_budget_applies_across_assets` 384-407 [1]
- `test_story_payload_budget_avoids_reading_remaining_story_textassets` 409-460 [1]
- `test_story_payload_budget_does_not_fall_back_when_name_peek_fails` 462-502 [1]
- `test_story_command_id_telemetry_is_bounded` 504-528 [1]
- `test_cli_validation_does_not_load_or_write_application_settings` 530-556 [2]
- `test_cli_runs_lab_and_saves_json_for_unsupported_cdb` 558-579 [2]
- `test_cdb_and_signature_extensions_are_explicitly_unsupported_without_unitypy` 582-599 [2]
- `test_manifest_size_mismatch_stops_before_unitypy` 601-611 [2]
- `test_manifest_md5_mismatch_stops_before_unitypy` 613-627 [2]
- `test_manifest_md5_must_be_a_full_32_character_hex_digest` 629-633 [2]
- `test_cdb_is_reported_unsupported_without_claiming_to_decrypt` 635-646 [2]
- `test_unknown_extension_is_not_assumed_to_be_a_unity_bundle` 648-657 [2]
- `test_unitypy_load_failure_records_the_first_failed_stage` 659-672 [2]
- `test_missing_unitypy_is_a_clear_failure_not_a_successful_empty_scan` 674-682 [2]
- `test_object_read_error_produces_partial_result_and_keeps_other_objects` 684-712 [2]
- `test_unavailable_game_typetree_is_partial_not_a_false_parse_success` 714-732 [2]
- `test_invalid_utf8_textasset_payload_is_reported_as_partial` 734-754 [2]
- `test_image_only_bundle_does_not_claim_text_payload_read_success` 756-774 [2]
- `test_object_enumeration_error_is_the_first_failed_stage` 776-803 [2]
  - cls `BrokenEnvironment` 780-786 [2]
    - prop `objects` 784-786 [2]
- `test_object_limit_produces_bounded_partial_scan` 805-823 [2]
- `test_missing_sample_is_reported_without_attempting_parser` 825-833 [2]
- `test_json_report_is_saved_atomically_and_never_overwrites_sample` 835-854 [2]
- `test_summary_shows_first_failed_stage_and_stage_results` 856-864 [2]
- `test_parser_lab_dispatches_v3_cdb_complete_partial_and_failed_without_unitypy` 866-927 [2]
- `test_parser_lab_reports_0004_cdb_and_sig_unsupported_without_unitypy` 929-949 [2]
- `test_cli_inspect_cdb_flags_exit_codes_and_settings_isolation` 951-1015 [2]
- `test_real_cdb_and_sig_parser_lab_acceptance` 1017-1051 [2]
