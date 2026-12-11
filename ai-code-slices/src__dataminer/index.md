# `src/dataminer.py` — 4594L | 189.9 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:71d71dcbfe47
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Dataminer` [3-10], `Dataminer._run_pipeline` [7-10]

## Context
- **Imports:** `__future__`, `gc`, `inspect`, `json`, `multiprocessing`, `os`, `threading`, `collections`, `concurrent`, `contextlib`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.`, `.abc`, `.asset_bundle`, `.asset_inventory`, `.bundle_content_index`, `.config`, `.cysp2skel`, `.db_updater`, `.downloader`, `.files`, `.manifests`, `.mdb`, `.metadata_catalog`, `.metadata_asset_links`, `.metadata_unity_links`, `.process_control`, `.progress_telemetry`; 3 deferred
- **Classes (5):**
  - `DataminePreview` L83-115 [1]
  - `DatamineSummary` L118-139 [1]
  - `DatamineCallbacks` L160-168 [1]
  - `_StreamingStagePool` L573-656 [2]
  - `Dataminer` L838-4594 [3-10]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-381.py.txt`](01_L1-381.py.txt) | 1-381 | 12.9 | module: `_metadata_manifest_kind`..`_inspect_bundle_content_worker` (14) |
| 2 | [`02_L382-837.py.txt`](02_L382-837.py.txt) | 382-837 | 15.3 | module: `_convert_target_worker`..`_build_retry_target` (19) |
| 3 | [`03_L838-1357.py.txt`](03_L838-1357.py.txt) | 838-1357 | 21.1 | Dataminer: `__init__`..`cross_reference_metadata_with_indexed_unity_text` (15) |
| 4 | [`04_L1358-1787.py.txt`](04_L1358-1787.py.txt) | 1358-1787 | 18.3 | Dataminer: `find_indexed_unity_objects`..`list_available_manifests` (6) |
| 5 | [`05_L1788-2194.py.txt`](05_L1788-2194.py.txt) | 1788-2194 | 21.6 | Dataminer: `preview_targets`..`datamine` (2) |
| 6 | [`06_L2195-2769.py.txt`](06_L2195-2769.py.txt) | 2195-2769 | 25.7 | Dataminer: `retry_failed` |
| 7 | [`07_L2770-3366.py.txt`](07_L2770-3366.py.txt) | 2770-3366 | 24.3 | Dataminer: `convert_local_files`..`_run_pipeline` (4) |
| 8 | [`08_L3367-3965.py.txt`](08_L3367-3965.py.txt) | 3367-3965 | 24.8 | cont: `_run_pipeline` |
| 9 | [`09_L3966-4325.py.txt`](09_L3966-4325.py.txt) | 3966-4325 | 15.1 | cont: `_run_pipeline` |
| 10 | [`10_L4326-4594.py.txt`](10_L4326-4594.py.txt) | 4326-4594 | 11.0 | def Dataminer._run_pipeline: `_handle_download_result`..`get_skel` (5) |

## Symbols

### `module`
- `_metadata_manifest_kind` 71-80 [1]
- `_target_identity_key` 142-157 [1]
- `_preview_request_key` 171-193 [1]
- `_bundle_identity` 196-198 [1]
- `_inventory_needs_reindex` 201-203 [1]
- `_initialize_process_pool_cancel_event` 214-217 [1]
- `_get_process_pool_cancel_event` 220-225 [1]
- `_failed_tasks_process_lock` 230-259 [1]
- `_failed_record_identity` 262-279 [1]
- `_conversion_enabled_for_kind` 282-289 [1]
- `_failed_record_for_target` 292-319 [1]
- `_inspect_bundle_content_worker` 323-379 [1]
- `_convert_target_worker` 382-456 [2]
  - `on_log` 397-398 [2]
- `_run_thread_convert_worker` 463-482 [2]
- `_iter_worker_results` 485-567 [2]
- `_bundle_inspection_worker_count` 662-669 [2]
- `_conversion_worker_count` 672-683 [2]
- `_emit_log` 686-692 [2]
- `_emit_stage` 695-697 [2]
- `_emit_progress` 700-709 [2]
- `_emit_telemetry` 712-718 [2]
- `_download_accepts_target_id` 721-733 [2]
- `_is_external_process_cancelled` 736-748 [2]
- `_discover_local_conversion_files` 751-770 [2]
- `_build_retry_target` 773-835 [2]

### `class DataminePreview` (83-115) [1]
- prop `total_files` 104-106 [1]
- prop `total_bytes` 108-115 [1]

### `class DatamineSummary` (118-139) [1]

### `class DatamineCallbacks` (160-168) [1]

### `class _StreamingStagePool` (573-656) [2]
- `__init__` 576-592 [2]
- prop `process_cancel_event` 594-596 [2]
- `_ensure_pool` 598-620 [2]
- `signal_cancel` 622-624 [2]
- `submit` 626-650 [2]
- `shutdown` 652-656 [2]

### `class Dataminer` (838-4594) [3-10]
- `__init__` 853-881 [3]
- prop `version` 883-885 [3]
- prop `settings` 887-897 [3]
- `reset_database_cache` 899-908 [3]
- `download_mdb` 910-930 [3]
- `disable_multiprocessing` 932-934 [3]
- `enable_multiprocessing` 936-938 [3]
- `get_master_db_path` 940-942 [3]
- prop `mdb` 944-974 [3]
- `get_metadata_catalog` 976-978 [3]
- `get_asset_inventory` 980-986 [3]
- `find_cdn_assets` 987-1021 [3]
- `find_cdn_asset_queries` 1023-1177 [3]
- `cross_reference_metadata_with_indexed_unity_text` 1179-1356 [3]
- `find_indexed_unity_objects` 1358-1418 [4]
- `download_cdn_assets` 1420-1717 [4]
  - `_emit_unmatched_failed` 1482-1503 [4]
- prop `cysp2skel` 1719-1727 [4]
- `refresh_manifests` 1729-1733 [4]
- `get_manifests` 1735-1758 [4]
- `list_available_manifests` 1760-1786 [4]
- `preview_targets` 1788-2117 [5]
- `datamine` 2119-2193 [5]
- `retry_failed` 2195-2768 [6]
  - `merge_summary` 2211-2237 [6]
  - `retry_scope` 2239-2244 [6]
  - `retry_task_key` 2246-2255 [6]
- `convert_local_files` 2770-2959 [7]
- `download_spine_dependencies` 2961-3001 [7]
- `_index_asset_inventory_only` 3003-3212 [7]
- `_run_pipeline` 3214-4407 [7-10]
  - `_item_key` 3337-3342 [7]
  - `_flush_failed_records` 3396-3409 [8]
  - `_download_item` 3411-3434 [8]
  - `_record_conversion_failure` 3436-3480 [8]
  - `_enqueue_conversion` 3482-3513 [8]
  - `_apply_profile_and_route` 3515-3593 [8]
  - `_emit_inspect_progress` 3595-3606 [8]
  - `_route_bundle_stage2` 3608-3753 [8]
  - `_handle_broken_inspect_pool` 3755-3791 [8]
  - `_handle_broken_convert_pool` 3793-3825 [8]
  - `_process_inspection_result` 3827-3964 [8]
  - `_process_conversion_result` 3966-4081 [9]
  - `_initiate_cancel` 4083-4102 [9]
- `_handle_download_result` 4409-4468 [10]
- `_save_failed_records` 4470-4511 [10]
- `load_failed_records` 4513-4560 [10]
- `clear_failed_records` 4562-4568 [10]
- `get_skel` 4570-4594 [10]
