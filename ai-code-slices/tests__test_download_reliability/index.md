# `tests/test_download_reliability.py` — 1430L | 60.5 KB | `python_ast` (valid) | Base: `7f87084` | sha256-lf:c2431768a444
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `FailedTaskQueueTests` [1-2], `ConverterFallbackTests` [2-3]

## Context
- **Imports:** `__future__`, `json`, `multiprocessing`, `os`, `sys`, `threading`, `time`, `tempfile`, `unittest`, `pathlib`, `types`, `src`; 1 deferred
- **Classes (5):**
  - `_FakeDownloader` L80-89 [1]
  - `DownloadParallelismTests(unittest.TestCase)` L92-234 [1]
  - `FailedTaskQueueTests(unittest.TestCase)` L237-675 [1-2]
  - `ConverterFallbackTests(unittest.TestCase)` L678-1134 [2-3]
  - `StageAwareRetryTests(unittest.TestCase)` L1137-1425 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-484.py.txt`](01_L1-484.py.txt) | 1-484 | 19.7 | module: `_worker_process_id`..`test_assetbundle_conversion_fallback_reuses_persisted_content_md5` (19) |
| 2 | [`02_L485-965.py.txt`](02_L485-965.py.txt) | 485-965 | 21.0 | FailedTaskQueueTests: `test_assetbundle_conversion_failed_record_keeps_content_md5`..`test_multiple_awb_subsongs_keep_distinct_wav_outputs` (15) |
| 3 | [`03_L966-1430.py.txt`](03_L966-1430.py.txt) | 966-1430 | 19.7 | ConverterFallbackTests: `test_awb_subsong_target_collision_fails_before_renaming_any_track`..`test_paired_download_and_conversion_failures_are_not_converted_twice` (14) |

## Symbols

### `module`
- `_worker_process_id` 33-35 [1]
- `_worker_run_cancellable_converter` 38-53 [1]
- `_save_failed_queue_records_from_process` 56-77 [1]

### `class _FakeDownloader` (80-89) [1]
- `__init__` 81-82 [1]
- prop `is_cancelled` 84-86 [1]
- `close` 88-89 [1]

### `class DownloadParallelismTests` (92-234) [1]
- `test_process_pool_uses_multiple_worker_processes_when_enabled` 93-111 [1]
- `test_cancel_stops_already_running_converter_processes_in_pool` 113-165 [1]
  - `collect_results` 120-131 [1]
- `test_conversion_worker_count_respects_cpu_affinity_and_task_count` 167-171 [1]
- `test_conversion_worker_count_respects_global_multiprocessing_disable` 173-176 [1]
- `test_pipeline_runs_multiple_downloads_at_the_same_time` 177-234 [1]
  - `concurrent_download` 195-207 [1]

### `class FailedTaskQueueTests` (237-675) [1-2]
- `test_corrupt_failed_queue_is_not_treated_as_empty_or_overwritten` 238-260 [1]
- `test_failed_queue_with_malformed_record_is_not_partially_discarded` 262-277 [1]
- `test_assetbundle_failure_records_preserve_manifest_and_truth_version` 279-318 [1]
- `test_failed_queue_with_invalid_size_is_preserved` 320-345 [1]
- `test_failed_queue_accepts_legacy_numeric_string_size` 347-356 [1]
- `test_assetbundle_retry_restores_manifest_identity_and_truth_version` 358-394 [1]
- `test_assetbundle_download_failure_persists_content_md5_and_reuses_it_on_retry` 396-441 [1]
  - `fake_pipeline` 428-431 [1]
- `test_assetbundle_conversion_fallback_reuses_persisted_content_md5` 443-483 [1]
  - `fake_pipeline` 465-467 [1]
- `test_assetbundle_conversion_failed_record_keeps_content_md5` 485-502 [2]
- `test_failed_record_identity_keeps_manifest_truth_version_distinct` 504-535 [2]
- `test_unrelated_run_does_not_erase_existing_failures` 537-565 [2]
- `test_concurrent_process_writers_preserve_every_failed_task_record` 567-617 [2]
- `test_resolving_download_failure_keeps_conversion_failure_for_same_file` 620-648 [2]
- `test_different_filters_are_distinct_retry_tasks` 650-675 [2]

### `class ConverterFallbackTests` (678-1134) [2-3]
- `test_enabled_movie_conversion_without_tool_is_a_failure` 679-688 [2]
- `test_enabled_audio_conversion_without_tool_is_a_failure` 690-699 [2]
- `test_success_exit_without_movie_output_is_a_failure` 701-717 [2]
- `test_success_exit_without_audio_output_is_a_failure` 719-735 [2]
- `test_successful_movie_conversion_promotes_staged_output` 737-767 [2]
  - `fake_converter` 751-754 [2]
- `test_success_exit_without_refreshing_existing_movie_output_is_a_failure` 769-791 [2]
- `test_movie_adx_missing_vgmstream_test_exe_reports_remediation_without_mutating_tools` 793-836 [2]
- `test_movie_adx_diagnostic_handles_file_not_found_and_negative_controls` 838-929 [2]
- `test_multiple_awb_subsongs_keep_distinct_wav_outputs` 931-964 [2]
  - `fake_vgmstream` 941-946 [2]
- `test_awb_subsong_target_collision_fails_before_renaming_any_track` 966-992 [3]
  - `fake_vgmstream` 976-980 [3]
- `test_audio_skip_detects_existing_later_subsong_output` 994-1014 [3]
- `test_success_exit_without_refreshing_existing_audio_output_is_a_failure` 1016-1038 [3]
- `test_cancelled_audio_conversion_discards_staged_partial_wavs` 1040-1065 [3]
  - `cancelled_converter` 1050-1053 [3]
- `test_cancelled_movie_conversion_preserves_existing_mp4_and_discards_staging` 1067-1097 [3]
  - `cancelled_converter` 1079-1082 [3]
- `test_asset_bundle_is_released_when_extraction_raises` 1099-1134 [3]
  - cls `FakeBundle` 1108-1115 [3]
    - `extract_matching` 1111-1112 [3]
    - `release` 1114-1115 [3]

### `class StageAwareRetryTests` (1137-1425) [3]
- `_write_failed_queue` 1138-1140 [3]
- `_fake_worker_results` 1142-1148 [3]
  - `run` 1144-1147 [3]
- `test_cdn_conversion_retry_uses_existing_raw_file_even_in_redownload_mode` 1150-1205 [3]
- `test_cdn_conversion_failure_remains_queued_after_conversion_retry_fails` 1207-1259 [3]
- `test_missing_cdn_conversion_source_falls_back_to_download_pipeline` 1261-1305 [3]
- `test_size_mismatched_conversion_source_uses_size_verifying_download_mode` 1307-1347 [3]
- `test_per_type_conversion_toggle_off_keeps_cdn_conversion_failure_pending` 1349-1384 [3]
- `test_paired_download_and_conversion_failures_are_not_converted_twice` 1386-1425 [3]
