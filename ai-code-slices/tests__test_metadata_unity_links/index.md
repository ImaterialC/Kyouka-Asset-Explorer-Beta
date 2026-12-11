# `tests/test_metadata_unity_links.py` — 809L | 32.8 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:53f6689826f7
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MetadataUnityLinkTests` [1-2]

## Context
- **Imports:** `__future__`, `tempfile`, `unittest`, `pathlib`, `types`, `src`
- **Classes:** `MetadataUnityLinkTests(unittest.TestCase)` L22-804 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-399.py.txt`](01_L1-399.py.txt) | 1-399 | 16.4 | MetadataUnityLinkTests: `test_builds_exact_inspection_target_and_rejects_non_candidates`..`test_builds_combined_exact_text_and_identifier_evidence_without_overclaiming` (9) |
| 2 | [`02_L400-809.py.txt`](02_L400-809.py.txt) | 400-809 | 16.4 | MetadataUnityLinkTests: `test_hash_mismatch_keeps_exact_text_and_cdn_candidate_separate`..`test_keeps_exact_text_evidence_when_cdn_lookup_fails` (7) |

## Symbols

### `class MetadataUnityLinkTests` (22-804) [1-2]
- `test_builds_exact_inspection_target_and_rejects_non_candidates` 23-57 [1]
- `test_collects_only_japanese_source_fields_with_record_provenance` 59-82 [1]
- `test_skill_result_keeps_related_source_table_and_action_key` 84-109 [1]
- `test_skill_override_list_keeps_each_override_record_key` 111-132 [1]
- `test_text_only_db_record_can_match_local_unity_without_an_identifier` 134-174 [1]
- `test_unity_object_identifier_tokens_are_reported_without_semantic_claims` 176-224 [1]
- `test_cdn_candidate_and_object_token_combine_only_with_matching_nonempty_hash` 226-282 [1]
- `test_story_identifier_link_keeps_parser_status_and_parsed_source_fields` 284-327 [1]
- `test_builds_combined_exact_text_and_identifier_evidence_without_overclaiming` 329-398 [1]
- `test_hash_mismatch_keeps_exact_text_and_cdn_candidate_separate` 400-436 [2]
- `test_dataminer_cross_reference_filters_to_current_version_and_merges_evidence` 438-502 [2]
- `test_db_record_without_japanese_text_can_match_typed_unity_object_id` 505-556 [2]
- `test_cdn_and_unity_cross_evidence_uses_raw_path_but_download_uses_local_path` 558-668 [2]
  - cls `Manifest` 574-579 [2]
    - `get_files` 578-579 [2]
- `test_same_pool_token_with_conflicting_manifest_md5_stays_separate` 670-716 [2]
- `test_same_pool_token_and_manifest_md5_can_combine` 718-760 [2]
- `test_keeps_exact_text_evidence_when_cdn_lookup_fails` 762-804 [2]
