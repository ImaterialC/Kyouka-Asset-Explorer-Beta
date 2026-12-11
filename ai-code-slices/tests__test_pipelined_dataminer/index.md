# `tests/test_pipelined_dataminer.py` — 1324L | 55.8 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:2623cbf2d2a8
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `PipelinedDataminerTests` [1-3]

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `pickle`, `tempfile`, `threading`, `time`, `unittest`, `concurrent`, `pathlib`, `types`, `src`; 1 deferred
- **Classes (4):**
  - `_FakeDownloader` L44-57 [1]
  - `_FakeVar` L60-68 [1]
  - `_FakeProgressBar` L71-80 [1]
  - `PipelinedDataminerTests(unittest.TestCase)` L97-1320 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-515.py.txt`](01_L1-515.py.txt) | 1-515 | 20.6 | module: `_md5_hex`..`test_cancellation_under_backpressure_unblocks_and_flushes_failed_tasks` (17) |
| 2 | [`02_L516-931.py.txt`](02_L516-931.py.txt) | 516-931 | 17.4 | PipelinedDataminerTests: `test_backpressure_halts_new_downloads_when_conversion_queue_is_saturated`..`test_pickle_roundtrip_and_interleaved_telemetry_with_cdb` (5) |
| 3 | [`03_L932-1324.py.txt`](03_L932-1324.py.txt) | 932-1324 | 17.8 | PipelinedDataminerTests: `test_submit_oserror_and_runtime_error_contained_in_stage2_and_stage3`..`test_windows_extended_unc_path_normalization_is_case_insensitive` (4) |

## Symbols

### `module`
- `_md5_hex` 40-41 [1]
- `_spawn_probe_convert_worker` 83-94 [1]

### `class _FakeDownloader` (44-57) [1]
- `__init__` 45-47 [1]
- prop `is_cancelled` 49-51 [1]
- `cancel` 53-54 [1]
- `close` 56-57 [1]

### `class _FakeVar` (60-68) [1]
- `__init__` 61-62 [1]
- `get` 64-65 [1]
- `set` 67-68 [1]

### `class _FakeProgressBar` (71-80) [1]
- `__init__` 72-74 [1]
- `stop` 76-77 [1]
- `configure` 79-80 [1]

### `class PipelinedDataminerTests` (97-1320) [1-3]
- `test_streaming_overlap_starts_conversion_before_next_download_finishes` 98-165 [1]
  - `fake_download` 116-126 [1]
  - `fake_convert` 128-135 [1]
- `test_spawn_process_pool_executes_streaming_conversions_in_child_processes` 167-213 [1]
  - `fake_download` 182-185 [1]
- `test_non_matching_profile_deletes_new_bundle_before_conversion` 215-296 [1]
  - `fake_download` 253-256 [1]
  - `fake_inspect` 258-262 [1]
  - `fake_convert` 264-269 [1]
- `test_digest_mutation_guard_rejects_commits_and_parent_owns_inventory_commits` 298-415 [1]
  - `fake_download` 336-339 [1]
  - `fake_inspect` 341-360 [1]
  - `spy_index_bundle` 367-371 [1]
- `test_cancellation_under_backpressure_unblocks_and_flushes_failed_tasks` 417-514 [1]
  - `fake_download` 438-446 [1]
  - `slow_convert` 448-462 [1]
  - `_trigger_cancel` 464-468 [1]
  - `sound_download` 474-484 [1]
- `test_backpressure_halts_new_downloads_when_conversion_queue_is_saturated` 516-587 [2]
  - `fake_download` 535-541 [2]
  - `blocked_convert` 543-552 [2]
  - `_wait_then_cancel` 554-559 [2]
- `test_concurrent_resolve_output_path_with_mkdir_is_thread_safe` 589-614 [2]
  - `_worker` 597-607 [2]
- `test_broken_process_pool_preserves_raw_files_and_records_conversion_failures` 616-696 [2]
  - `fake_download` 632-635 [2]
  - cls `_BrokenPoolDouble` 637-662 [2]
    - `__init__` 638-641 [2]
    - `signal_cancel` 643-644 [2]
    - `submit` 646-659 [2]
    - `shutdown` 661-662 [2]
- `test_broken_inspection_pool_keeps_raw_bundles_and_unblocks_pipeline` 698-778 [2]
  - `fake_download` 721-725 [2]
  - cls `_BrokenInspectPool` 729-752 [2]
    - `__init__` 730-732 [2]
    - `signal_cancel` 734-735 [2]
    - `submit` 737-749 [2]
    - `shutdown` 751-752 [2]
- `test_pickle_roundtrip_and_interleaved_telemetry_with_cdb` 780-930 [2]
  - `dl_cdb` 837-840 [2]
  - `dl_movie` 842-845 [2]
  - `fake_convert` 847-849 [2]
- `test_submit_oserror_and_runtime_error_contained_in_stage2_and_stage3` 932-1078 [3]
  - `fake_download` 950-953 [3]
  - cls `_SubmitErrorConvertPool` 955-971 [3]
    - `__init__` 956-957 [3]
    - `signal_cancel` 959-960 [3]
    - `submit` 962-968 [3]
    - `shutdown` 970-971 [3]
  - `fake_dl_bundle` 1027-1031 [3]
  - cls `_SubmitErrorInspectPool` 1033-1048 [3]
    - `__init__` 1034-1035 [3]
    - `signal_cancel` 1037-1038 [3]
    - `submit` 1040-1045 [3]
    - `shutdown` 1047-1048 [3]
- `test_thread_fallback_serializes_in_process_unitypy_across_inspect_and_convert` 1080-1187 [3]
  - `fake_dl_bundle` 1106-1110 [3]
  - `fake_dl_sound` 1112-1115 [3]
  - `instrumented_inspect` 1125-1139 [3]
  - `instrumented_convert` 1141-1160 [3]
- `test_cooperative_cancel_event_stops_multi_object_extraction_and_inspection` 1189-1301 [3]
  - `_make_text_obj` 1211-1219 [3]
  - `_make_subtitle_mb` 1221-1245 [3]
  - `on_log` 1253-1257 [3]
  - `_cancelling_read` 1279-1285 [3]
    - `_read` 1280-1284 [3]
- `test_windows_extended_unc_path_normalization_is_case_insensitive` 1303-1320 [3]
