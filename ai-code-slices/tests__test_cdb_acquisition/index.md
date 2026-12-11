# `tests/test_cdb_acquisition.py` — 674L | 29.3 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:ed7b9716d819
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `CdbRawAcquisitionTests` [1-2]

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `tempfile`, `threading`, `unittest`, `pathlib`, `src`; 1 deferred
- **Classes (2):**
  - `_FakeDownloader` L28-33 [1]
  - `CdbRawAcquisitionTests(unittest.TestCase)` L36-670 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-308.py.txt`](01_L1-308.py.txt) | 1-308 | 13.0 | module: `_md5`..`test_malformed_cdb_row_is_skipped_without_dropping_valid_manifest_rows` (12) |
| 2 | [`02_L309-674.py.txt`](02_L309-674.py.txt) | 309-674 | 16.3 | CdbRawAcquisitionTests: `_run_datamine_cdb_case`..`test_retry_failed_cdb_never_dispatches_unitypy_or_conversion` (6) |

## Symbols

### `module`
- `_md5` 24-25 [1]

### `class _FakeDownloader` (28-33) [1]
- `__init__` 29-30 [1]
- `close` 32-33 [1]

### `class CdbRawAcquisitionTests` (36-670) [1-2]
- `_cdb` 37-51 [1]
- `test_manifest_rows_create_raw_cdb_and_signature_targets` 53-85 [1]
- `test_master_data_preset_resolves_only_actual_cdb_rows_and_exact_manifests` 87-118 [1]
- `test_preview_gui_lists_opaque_cdb_targets` 120-128 [1]
- `test_cdb_output_path_uses_manifest_path_containment` 130-143 [1]
- `test_raw_cdb_preview_does_not_require_or_dispatch_unitypy` 145-177 [1]
- `test_cdb_pipeline_writes_atomic_sha256_provenance_without_conversion` 179-250 [1]
  - `_fake_download` 202-207 [1]
- `test_provenance_integrity_mismatch_is_recorded_without_mutating_raw_bytes` 252-276 [1]
- `test_malformed_cdb_row_is_skipped_without_dropping_valid_manifest_rows` 278-307 [1]
- `_run_datamine_cdb_case` 309-406 [2]
  - `_fake_download` 345-352 [2]
- `test_datamine_fresh_resolution_acquires_cdb_end_to_end` 408-409 [2]
- `test_datamine_cached_preview_acquires_cdb_end_to_end` 411-412 [2]
- `test_retry_failed_reacquires_cdb_and_resolves_record` 414-491 [2]
  - `_fake_download` 450-455 [2]
- `test_retry_failed_skips_unreconstructable_cdb_record_without_crashing` 493-571 [2]
  - `_fake_bundle_download` 543-547 [2]
- `test_retry_failed_cdb_never_dispatches_unitypy_or_conversion` 573-670 [2]
  - `_fake_download` 631-635 [2]
