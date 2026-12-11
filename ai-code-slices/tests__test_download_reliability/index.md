# `tests/test_download_reliability.py` — 1282L | 53.8 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:910a0d552dff
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `FailedTaskQueueTests` [1-2], `ConverterFallbackTests` [2-3]

## Context
- **Imports:** `__future__`, `json`, `multiprocessing`, `os`, `sys`, `threading`, `time`, `tempfile`, `unittest`, `pathlib`, `types`, `src`; 1 deferred
- **Classes (5):**
  - `_FakeDownloader` L79-88 [1]
  - `DownloadParallelismTests(unittest.TestCase)` L91-233 [1]
  - `FailedTaskQueueTests(unittest.TestCase)` L236-672 [1-2]
  - `ConverterFallbackTests(unittest.TestCase)` L675-986 [2-3]
  - `StageAwareRetryTests(unittest.TestCase)` L989-1277 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-439.py.txt`](01_L1-439.py.txt) | 1-439 | 17.8 | module: `_worker_process_id`..`test_assetbundle_download_failure_persists_content_md5_and_reuses_it_on_retry` (18) |
| 2 | [`02_L440-867.py.txt`](02_L440-867.py.txt) | 440-867 | 18.6 | FailedTaskQueueTests: `test_assetbundle_conversion_fallback_reuses_persisted_content_md5`..`test_audio_skip_detects_existing_later_subsong_output` (16) |
| 3 | [`03_L868-1282.py.txt`](03_L868-1282.py.txt) | 868-1282 | 17.4 | ConverterFallbackTests: `test_success_exit_without_refreshing_existing_audio_output_is_a_failure`..`test_paired_download_and_conversion_failures_are_not_converted_twice` (12) |

## Symbols

### `module`
- `_worker_process_id` 32-34 [1]
- `_worker_run_cancellable_converter` 37-52 [1]
- `_save_failed_queue_records_from_process` 55-76 [1]

### `class _FakeDownloader` (79-88) [1]
- `__init__` 80-81 [1]
- prop `is_cancelled` 83-85 [1]
- `close` 87-88 [1]

### `class DownloadParallelismTests` (91-233) [1]
- `test_process_pool_uses_multiple_worker_processes_when_enabled` 92-110 [1]
- `test_cancel_stops_already_running_converter_processes_in_pool` 112-164 [1]
  - `collect_results` 119-130 [1]
- `test_conversion_worker_count_respects_cpu_affinity_and_task_count` 166-170 [1]
- `test_conversion_worker_count_respects_global_multiprocessing_disable` 172-175 [1]
- `test_pipeline_runs_multiple_downloads_at_the_same_time` 176-233 [1]
  - `concurrent_download` 194-206 [1]

### `class FailedTaskQueueTests` (236-672) [1-2]
- `test_corrupt_failed_queue_is_not_treated_as_empty_or_overwritten` 237-259 [1]
- `test_failed_queue_with_malformed_record_is_not_partially_discarded` 261-276 [1]
- `test_assetbundle_failure_records_preserve_manifest_and_truth_version` 278-317 [1]
- `test_failed_queue_with_invalid_size_is_preserved` 319-344 [1]
- `test_failed_queue_accepts_legacy_numeric_string_size` 346-355 [1]
- `test_assetbundle_retry_restores_manifest_identity_and_truth_version` 357-393 [1]
- `test_assetbundle_download_failure_persists_content_md5_and_reuses_it_on_retry` 395-438 [1]
  - `fake_pipeline` 427-429 [1]
- `test_assetbundle_conversion_fallback_reuses_persisted_content_md5` 440-480 [2]
  - `fake_pipeline` 462-464 [2]
- `test_assetbundle_conversion_failed_record_keeps_content_md5` 482-499 [2]
- `test_failed_record_identity_keeps_manifest_truth_version_distinct` 501-532 [2]
- `test_unrelated_run_does_not_erase_existing_failures` 534-562 [2]
- `test_concurrent_process_writers_preserve_every_failed_task_record` 564-614 [2]
- `test_resolving_download_failure_keeps_conversion_failure_for_same_file` 617-645 [2]
- `test_different_filters_are_distinct_retry_tasks` 647-672 [2]

### `class ConverterFallbackTests` (675-986) [2-3]
- `test_enabled_movie_conversion_without_tool_is_a_failure` 676-685 [2]
- `test_enabled_audio_conversion_without_tool_is_a_failure` 687-696 [2]
- `test_success_exit_without_movie_output_is_a_failure` 698-714 [2]
- `test_success_exit_without_audio_output_is_a_failure` 716-732 [2]
- `test_successful_movie_conversion_promotes_staged_output` 734-760 [2]
  - `fake_converter` 746-749 [2]
- `test_success_exit_without_refreshing_existing_movie_output_is_a_failure` 762-784 [2]
- `test_multiple_awb_subsongs_keep_distinct_wav_outputs` 786-816 [2]
  - `fake_vgmstream` 796-801 [2]
- `test_awb_subsong_target_collision_fails_before_renaming_any_track` 818-844 [2]
  - `fake_vgmstream` 828-832 [2]
- `test_audio_skip_detects_existing_later_subsong_output` 846-866 [2]
- `test_success_exit_without_refreshing_existing_audio_output_is_a_failure` 868-890 [3]
- `test_cancelled_audio_conversion_discards_staged_partial_wavs` 892-917 [3]
  - `cancelled_converter` 902-905 [3]
- `test_cancelled_movie_conversion_preserves_existing_mp4_and_discards_staging` 919-949 [3]
  - `cancelled_converter` 931-934 [3]
- `test_asset_bundle_is_released_when_extraction_raises` 951-986 [3]
  - cls `FakeBundle` 960-967 [3]
    - `extract_matching` 963-964 [3]
    - `release` 966-967 [3]

### `class StageAwareRetryTests` (989-1277) [3]
- `_write_failed_queue` 990-992 [3]
- `_fake_worker_results` 994-1000 [3]
  - `run` 996-999 [3]
- `test_cdn_conversion_retry_uses_existing_raw_file_even_in_redownload_mode` 1002-1057 [3]
- `test_cdn_conversion_failure_remains_queued_after_conversion_retry_fails` 1059-1111 [3]
- `test_missing_cdn_conversion_source_falls_back_to_download_pipeline` 1113-1157 [3]
- `test_size_mismatched_conversion_source_uses_size_verifying_download_mode` 1159-1199 [3]
- `test_per_type_conversion_toggle_off_keeps_cdn_conversion_failure_pending` 1201-1236 [3]
- `test_paired_download_and_conversion_failures_are_not_converted_twice` 1238-1277 [3]
