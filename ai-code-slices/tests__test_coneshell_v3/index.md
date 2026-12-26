# `tests/test_coneshell_v3.py` — 977L | 45.9 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:4efd60fcf18f
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ConeshellV3ReaderTests` [1-2]

## Context
- **Imports:** `__future__`, `hashlib`, `io`, `json`, `os`, `sqlite3`, `struct`, `tempfile`, `unittest`, `contextlib`, `pathlib`, `cryptography`, `src`
- **Classes:** `ConeshellV3ReaderTests(unittest.TestCase)` L172-973 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-490.py.txt`](01_L1-490.py.txt) | 1-490 | 22.2 | module: `_rotr32`..`test_unicode_and_uri_metacharacter_output_path` (33) |
| 2 | [`02_L491-977.py.txt`](02_L491-977.py.txt) | 491-977 | 23.7 | ConeshellV3ReaderTests: `test_overwrite_is_only_after_validation_and_output_has_expected_hash`..`test_real_0004_sig_is_unsupported_and_preserved` (22) |

## Symbols

### `module`
- `_rotr32` 37-42 [1]
- `_sha256_file` 45-50 [1]
- `_resolve_cdb_sample_path` 53-74 [1]
- `make_certificate` 77-103 [1]
- `make_sqlite_bytes` 106-117 [1]
- `encode_lz4_literals` 120-131 [1]
- `make_v3_cdb` 134-169 [1]

### `class ConeshellV3ReaderTests` (172-973) [1-2]
- `setUpClass` 173-176 [1]
- `test_source_v3_header_and_aes_key_vector_matches_qwen_report` 178-191 [1]
- `test_qwen_g4_01_exact_le_magic_constant` 193-195 [1]
- `test_qwen_g4_04_dead_certificate_path_helper_removed` 197-198 [1]
- `test_certificate_transform_matches_source_and_signature_verifies` 200-210 [1]
- `test_exact_tally_length_and_first_472_bytes_only` 212-220 [1]
- `test_lz4_bounded_literal_block_and_bad_offsets` 222-229 [1]
- `test_signed_prefix_negative_and_short_payload_rejected` 231-236 [1]
- `test_max_output_and_expansion_ratio_are_enforced_before_decompression` 238-243 [1]
- `test_lz4_match_overlap_and_output_overrun` 245-248 [1]
- `test_success_complete_verifies_rsa_gcm_sqlite_and_atomic_output` 250-278 [1]
- `test_valid_certificate_signature_completes_run` 280-302 [1]
- `test_missing_certificate_fails_but_gcm_is_reported_independently` 304-315 [1]
- `test_invalid_rsa_fails_even_if_gcm_authenticates` 317-332 [1]
- `test_qwen_g4_03_non_2048_rsa_key_rejected_fail_closed` 334-343 [1]
- `test_invalid_tag_fails_and_output_is_not_promoted` 345-359 [1]
- `test_expected_input_hash_mismatch_is_hard_failure_and_stops_crypto` 361-371 [1]
- `test_expected_output_hash_mismatch_blocks_promotion` 373-385 [1]
- `test_non_sqlite_payload_is_rejected_and_not_promoted` 387-398 [1]
- `test_existing_output_is_preserved_on_failure_and_needs_explicit_overwrite` 400-414 [1]
- `test_report_input_output_path_collisions_are_rejected` 416-423 [1]
- `test_symlink_input_is_rejected` 425-437 [1]
- `test_wrong_magic_is_unsupported_not_success` 439-446 [1]
- `test_short_header_and_ciphertext_boundary_rejected` 448-456 [1]
- `test_certificate_wrong_length_is_failure` 458-467 [1]
- `test_unicode_and_uri_metacharacter_output_path` 469-489 [1]
- `test_overwrite_is_only_after_validation_and_output_has_expected_hash` 491-513 [2]
- `test_existing_identical_sqlite_is_reused_and_different_sqlite_refused_without_overwrite` 515-570 [2]
- `test_sqlite_inventory_includes_internal_and_named_tables` 572-583 [2]
- `test_atomic_promotion_does_not_clobber_concurrent_destination` 585-600 [2]
- `test_qwen_g4_02_atomic_promote_rechecks_staged_identity_before_promotion` 602-614 [2]
- `test_qwen_g4_02_post_link_unlink_failure_warns_without_failing_promotion` 616-650 [2]
  - `failing_stage_unlink` 628-631 [2]
- `test_read_limits_reject_invalid_or_unbounded_values` 652-663 [2]
- `test_schema_inventory_limits_fail_without_truncation` 665-672 [2]
- `test_qwen_g4_05_schema_name_bytes_and_progress_bounds_enforced` 674-697 [2]
- `test_qwen_g4_05_ancillary_report_write_error_preserved_on_complete_and_partial` 699-742 [2]
- `test_cli_exit_codes_fail_closed_for_hash_and_default_rsa` 744-778 [2]
- `test_report_and_output_alias_is_rejected_without_touching_input` 780-793 [2]
- `test_output_workspace_limit_preflights_before_lz4_expansion` 795-799 [2]
- `test_cli_usage_errors_return_64` 801-805 [2]
- `test_same_bytes_staged_file_replacement_blocks_promotion` 807-824 [2]
  - `swap` 815-819 [2]
- `test_staged_output_is_hashed_from_disk_before_promotion` 826-855 [2]
  - `tamper_then_hash` 838-840 [2]
- `test_input_workspace_limit_rejects_before_aes_decrypt` 857-877 [2]
  - `unexpected_decrypt` 864-865 [2]
- `test_missing_complete_source_identity_is_partial_not_complete` 879-894 [2]
- `test_fifo_input_is_rejected_before_read_open` 896-907 [2]
- `test_missing_cryptography_fails_cleanly_at_crypto_stage` 909-927 [2]
  - `missing_crypto` 918-919 [2]
- `test_real_0003_cdb_partial_acceptance_preserves_raw_bytes` 929-956 [2]
- `test_real_0004_sig_is_unsupported_and_preserved` 958-973 [2]
