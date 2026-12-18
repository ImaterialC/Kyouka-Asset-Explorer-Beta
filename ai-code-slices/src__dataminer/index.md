# `src/dataminer.py` — 4771L | 198.8 KB | `python_ast` (valid) | Base: `4235823` | sha256-lf:85a11fef0b34
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Dataminer` [3-10], `Dataminer._run_pipeline` [8-10]

## Context
- **Imports:** `__future__`, `gc`, `inspect`, `json`, `multiprocessing`, `os`, `threading`, `collections`, `concurrent`, `contextlib`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.`, `.raw_cleanup`, `.abc`, `.asset_bundle`, `.asset_inventory`, `.bundle_content_index`, `.typetree_provider`, `.config`, `.cysp2skel`, `.db_updater`, `.downloader`, `.download_handoff`, `.files`, `.manifests`, `.mdb`, `.metadata_catalog`, `.metadata_asset_links`, `.metadata_unity_links`, `.process_control` (+1 more); 3 deferred
- **Classes (6):**
  - `DataminePreview` L86-118 [1]
  - `DatamineSummary` L121-146 [1]
  - `_ResolvedTarget` L149-153 [1]
  - `DatamineCallbacks` L179-187 [1]
  - `_StreamingStagePool` L630-713 [2]
  - `Dataminer` L895-4771 [3-10]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-438.py.txt`](01_L1-438.py.txt) | 1-438 | 14.9 | module: `_metadata_manifest_kind`..`_convert_target_worker` (16) |
| 2 | [`02_L439-894.py.txt`](02_L439-894.py.txt) | 439-894 | 15.3 | module: `_convert_file`..`_build_retry_target` (19) |
| 3 | [`03_L895-1414.py.txt`](03_L895-1414.py.txt) | 895-1414 | 21.1 | Dataminer: `__init__`..`cross_reference_metadata_with_indexed_unity_text` (15) |
| 4 | [`04_L1415-1849.py.txt`](04_L1415-1849.py.txt) | 1415-1849 | 19.1 | Dataminer: `find_indexed_unity_objects`..`list_available_manifests` (6) |
| 5 | [`05_L1850-2277.py.txt`](05_L1850-2277.py.txt) | 1850-2277 | 22.8 | Dataminer: `preview_targets`..`datamine` (2) |
| 6 | [`06_L2278-2856.py.txt`](06_L2278-2856.py.txt) | 2278-2856 | 25.9 | Dataminer: `retry_failed` |
| 7 | [`07_L2857-3310.py.txt`](07_L2857-3310.py.txt) | 2857-3310 | 18.4 | Dataminer: `convert_local_files`..`_index_asset_inventory_only` (3) |
| 8 | [`08_L3311-3726.py.txt`](08_L3311-3726.py.txt) | 3311-3726 | 17.2 | Dataminer: `_run_pipeline` |
| 9 | [`09_L3727-4301.py.txt`](09_L3727-4301.py.txt) | 3727-4301 | 23.8 | cont: `_run_pipeline` |
| 10 | [`10_L4302-4771.py.txt`](10_L4302-4771.py.txt) | 4302-4771 | 20.3 | def Dataminer._run_pipeline: `_handle_download_result`..`get_skel` (5) |

## Symbols

### `module`
- `_metadata_manifest_kind` 74-83 [1]
- `_manifest_raw_path` 156-160 [1]
- `_target_identity_key` 163-176 [1]
- `_preview_request_key` 190-213 [1]
- `_bundle_identity` 216-218 [1]
- `_inventory_needs_reindex` 221-223 [1]
- `_initialize_process_pool_cancel_event` 234-237 [1]
- `_get_process_pool_cancel_event` 240-245 [1]
- `_failed_tasks_process_lock` 250-279 [1]
- `_failed_record_identity` 282-299 [1]
- `_conversion_enabled_for_kind` 302-309 [1]
- `_failed_record_for_target` 312-339 [1]
- `_inspect_bundle_content_worker` 343-423 [1]
- `_convert_target_worker` 426-436 [1]
- `_convert_file` 439-513 [2]
  - `on_log` 454-455 [2]
- `_run_thread_convert_worker` 520-539 [2]
- `_iter_worker_results` 542-624 [2]
- `_bundle_inspection_worker_count` 719-726 [2]
- `_conversion_worker_count` 729-740 [2]
- `_emit_log` 743-749 [2]
- `_emit_stage` 752-754 [2]
- `_emit_progress` 757-766 [2]
- `_emit_telemetry` 769-775 [2]
- `_download_accepts_target_id` 778-790 [2]
- `_is_external_process_cancelled` 793-805 [2]
- `_discover_local_conversion_files` 808-827 [2]
- `_build_retry_target` 830-892 [2]

### `class DataminePreview` (86-118) [1]
- prop `total_files` 107-109 [1]
- prop `total_bytes` 111-118 [1]

### `class DatamineSummary` (121-146) [1]

### `class _ResolvedTarget` (149-153) [1]

### `class DatamineCallbacks` (179-187) [1]

### `class _StreamingStagePool` (630-713) [2]
- `__init__` 633-649 [2]
- prop `process_cancel_event` 651-653 [2]
- `_ensure_pool` 655-677 [2]
- `signal_cancel` 679-681 [2]
- `submit` 683-707 [2]
- `shutdown` 709-713 [2]

### `class Dataminer` (895-4771) [3-10]
- `__init__` 910-938 [3]
- prop `version` 940-942 [3]
- prop `settings` 944-954 [3]
- `reset_database_cache` 956-965 [3]
- `download_mdb` 967-987 [3]
- `disable_multiprocessing` 989-991 [3]
- `enable_multiprocessing` 993-995 [3]
- `get_master_db_path` 997-999 [3]
- prop `mdb` 1001-1031 [3]
- `get_metadata_catalog` 1033-1035 [3]
- `get_asset_inventory` 1037-1043 [3]
- `find_cdn_assets` 1044-1078 [3]
- `find_cdn_asset_queries` 1080-1234 [3]
- `cross_reference_metadata_with_indexed_unity_text` 1236-1413 [3]
- `find_indexed_unity_objects` 1415-1475 [4]
- `download_cdn_assets` 1477-1779 [4]
  - `_emit_unmatched_failed` 1541-1562 [4]
- prop `cysp2skel` 1781-1789 [4]
- `refresh_manifests` 1791-1795 [4]
- `get_manifests` 1797-1820 [4]
- `list_available_manifests` 1822-1848 [4]
- `preview_targets` 1850-2196 [5]
- `datamine` 2198-2276 [5]
- `retry_failed` 2278-2855 [6]
  - `merge_summary` 2294-2324 [6]
  - `retry_scope` 2326-2331 [6]
  - `retry_task_key` 2333-2342 [6]
- `convert_local_files` 2857-3046 [7]
- `download_spine_dependencies` 3048-3088 [7]
- `_index_asset_inventory_only` 3090-3309 [7]
- `_run_pipeline` 3311-4574 [8-10]
  - `_record_target` 3462-3474 [8]
  - `_flush_failed_records` 3529-3542 [8]
  - `_download_item` 3544-3567 [8]
  - `_record_conversion_failure` 3569-3614 [8]
  - `_enqueue_conversion` 3616-3645 [8]
  - `_apply_profile_and_route` 3647-3725 [8]
  - `_emit_inspect_progress` 3727-3738 [9]
  - `_route_bundle_stage2` 3740-3889 [9]
  - `_handle_broken_inspect_pool` 3891-3927 [9]
  - `_handle_broken_convert_pool` 3929-3961 [9]
  - `_process_inspection_result` 3963-4104 [9]
  - `_process_conversion_result` 4106-4221 [9]
  - `_initiate_cancel` 4223-4242 [9]
  - `warn` 4551-4552 [10]
- `_handle_download_result` 4576-4645 [10]
- `_save_failed_records` 4647-4688 [10]
- `load_failed_records` 4690-4737 [10]
- `clear_failed_records` 4739-4745 [10]
- `get_skel` 4747-4771 [10]
