# `src/dataminer.py` — 3899L | 164.9 KB | `python_ast` (valid) | Base: `ed9ac07` | sha256-lf:fcb7ba6304df
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Dataminer` [1-8], `Dataminer._run_pipeline` [6-8]

## Context
- **Imports:** `__future__`, `gc`, `inspect`, `threading`, `collections`, `concurrent`, `contextlib`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.`, `.raw_cleanup`, `.abc`, `.asset_bundle`, `.asset_inventory`, `.bundle_content_index`, `.typetree_provider`, `.config`, `.cysp2skel`, `.dataminer_workers`, `.db_updater`, `.downloader`, `.download_handoff`, `.failed_task_store`, `.files`, `.local_convert_planner`, `.manifests`, `.mdb`, `.metadata_catalog`, `.metadata_asset_links`, `.metadata_unity_links` (+3 more); 1 deferred
- **Classes (5):**
  - `DataminePreview` L123-155 [1]
  - `DatamineSummary` L158-183 [1]
  - `_ResolvedTarget` L186-190 [1]
  - `DatamineCallbacks` L216-224 [1]
  - `Dataminer` L354-3899 [1-8]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-451.py.txt`](01_L1-451.py.txt) | 1-451 | 15.0 | module: `_metadata_manifest_kind`..`disable_multiprocessing` (23) |
| 2 | [`02_L452-873.py.txt`](02_L452-873.py.txt) | 452-873 | 17.8 | Dataminer: `enable_multiprocessing`..`cross_reference_metadata_with_indexed_unity_text` (8) |
| 3 | [`03_L874-1308.py.txt`](03_L874-1308.py.txt) | 874-1308 | 19.1 | Dataminer: `find_indexed_unity_objects`..`list_available_manifests` (6) |
| 4 | [`04_L1309-1736.py.txt`](04_L1309-1736.py.txt) | 1309-1736 | 22.8 | Dataminer: `preview_targets`..`datamine` (2) |
| 5 | [`05_L1737-2266.py.txt`](05_L1737-2266.py.txt) | 1737-2266 | 22.0 | Dataminer: `retry_failed`..`download_spine_dependencies` (3) |
| 6 | [`06_L2267-2770.py.txt`](06_L2267-2770.py.txt) | 2267-2770 | 21.3 | Dataminer: `_index_asset_inventory_only`..`_run_pipeline` (2) |
| 7 | [`07_L2771-3369.py.txt`](07_L2771-3369.py.txt) | 2771-3369 | 24.6 | cont: `_run_pipeline` |
| 8 | [`08_L3370-3899.py.txt`](08_L3370-3899.py.txt) | 3370-3899 | 22.3 | def Dataminer._run_pipeline: `_handle_download_result`..`get_skel` (5) |

## Symbols

### `module`
- `_metadata_manifest_kind` 111-120 [1]
- `_manifest_raw_path` 193-197 [1]
- `_target_identity_key` 200-213 [1]
- `_preview_request_key` 227-250 [1]
- `_bundle_identity` 253-255 [1]
- `_inventory_needs_reindex` 258-260 [1]
- `_iter_worker_results` 264-278 [1]
- `_bundle_inspection_worker_count` 284-293 [1]
- `_conversion_worker_count` 296-301 [1]
- `_emit_log` 304-310 [1]
- `_emit_stage` 313-315 [1]
- `_emit_progress` 318-327 [1]
- `_emit_telemetry` 330-336 [1]
- `_download_accepts_target_id` 339-351 [1]

### `class DataminePreview` (123-155) [1]
- prop `total_files` 144-146 [1]
- prop `total_bytes` 148-155 [1]

### `class DatamineSummary` (158-183) [1]

### `class _ResolvedTarget` (186-190) [1]

### `class DatamineCallbacks` (216-224) [1]

### `class Dataminer` (354-3899) [1-8]
- `__init__` 369-397 [1]
- prop `version` 399-401 [1]
- prop `settings` 403-413 [1]
- `reset_database_cache` 415-424 [1]
- `download_mdb` 426-446 [1]
- `disable_multiprocessing` 448-450 [1]
- `enable_multiprocessing` 452-454 [2]
- `get_master_db_path` 456-458 [2]
- prop `mdb` 460-490 [2]
- `get_metadata_catalog` 492-494 [2]
- `get_asset_inventory` 496-502 [2]
- `find_cdn_assets` 503-537 [2]
- `find_cdn_asset_queries` 539-693 [2]
- `cross_reference_metadata_with_indexed_unity_text` 695-872 [2]
- `find_indexed_unity_objects` 874-934 [3]
- `download_cdn_assets` 936-1238 [3]
  - `_emit_unmatched_failed` 1000-1021 [3]
- prop `cysp2skel` 1240-1248 [3]
- `refresh_manifests` 1250-1254 [3]
- `get_manifests` 1256-1279 [3]
- `list_available_manifests` 1281-1307 [3]
- `preview_targets` 1309-1655 [4]
- `datamine` 1657-1735 [4]
- `retry_failed` 1737-2053 [5]
  - `merge_summary` 1753-1783 [5]
- `convert_local_files` 2055-2223 [5]
- `download_spine_dependencies` 2225-2265 [5]
- `_index_asset_inventory_only` 2267-2486 [6]
- `_run_pipeline` 2488-3772 [6-8]
  - `_record_target` 2615-2627 [6]
  - `_flush_failed_records` 2653-2666 [6]
  - `_download_item` 2668-2691 [6]
  - `_record_conversion_failure` 2693-2738 [6]
  - `_enqueue_conversion` 2740-2769 [6]
  - `_apply_profile_and_route` 2771-2849 [7]
  - `_emit_inspect_progress` 2851-2862 [7]
  - `_route_bundle_stage2` 2864-3013 [7]
  - `_handle_broken_inspect_pool` 3015-3051 [7]
  - `_handle_broken_convert_pool` 3053-3085 [7]
  - `_process_inspection_result` 3087-3228 [7]
  - `_process_conversion_result` 3230-3345 [7]
  - `_initiate_cancel` 3347-3366 [7]
  - `warn` 3742-3743 [8]
  - `locked_failures` 3748-3751 [8]
- `_handle_download_result` 3774-3843 [8]
- `_save_failed_records` 3845-3862 [8]
- `load_failed_records` 3864-3869 [8]
- `clear_failed_records` 3871-3873 [8]
- `get_skel` 3875-3899 [8]
