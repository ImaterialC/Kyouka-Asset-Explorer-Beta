# `tests/test_wave1_skel_and_flatten.py` — 684L | 30.6 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:0b5983fcd8af
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SpineSkelAndFlattenTests` [1-2]

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `sqlite3`, `tempfile`, `unittest`, `contextlib`, `pathlib`, `types`, `src`; 1 deferred
- **Classes (3):**
  - `FakeUnityObject` L42-74 [1]
  - `FakeUnityEnvironment` L77-79 [1]
  - `SpineSkelAndFlattenTests(unittest.TestCase)` L82-674 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-380.py.txt`](01_L1-380.py.txt) | 1-380 | 16.8 | module: `__init__`..`test_flatten_prefix_derivative_only_collisions_case_idempotence_and_invariants` (9) |
| 2 | [`02_L381-684.py.txt`](02_L381-684.py.txt) | 381-684 | 13.8 | SpineSkelAndFlattenTests: `test_windows_reserved_names_and_260_char_ceiling`..`_hold_layout_lock_for_test` (7) |

## Symbols

### `module`
- `_hold_layout_lock_for_test` 677-680 [2]

### `class FakeUnityObject` (42-74) [1]
- `__init__` 43-67 [1]
- `peek_name` 69-70 [1]
- `read` 72-74 [1]

### `class FakeUnityEnvironment` (77-79) [1]
- `__init__` 78-79 [1]

### `class SpineSkelAndFlattenTests` (82-674) [1-2]
- `test_classifier_handles_cysp_skel_atlas_and_storydata_precedence` 83-117 [1]
- `test_index_format_version_4_invalidates_stale_v3_cache` 119-155 [1]
- `test_bounded_64_byte_skel_sniff_and_byte_exact_extraction` 157-250 [1]
- `test_legacy_preset_store_defaults_flatten_and_prefix_false` 252-272 [1]
- `test_flatten_prefix_derivative_only_collisions_case_idempotence_and_invariants` 274-379 [1]
- `test_windows_reserved_names_and_260_char_ceiling` 381-414 [2]
- `test_sound_and_movie_flatten_prefix_and_two_run_skip` 416-473 [2]
  - `fake_run_proc` 448-456 [2]
- `test_two_bundles_with_same_skel_name_both_extract_when_flattened` 475-541 [2]
- `test_flattened_same_stem_awb_files_from_different_dirs_both_convert_and_skip_on_rerun` 543-595 [2]
  - `fake_run_proc` 569-574 [2]
- `test_layout_transaction_lock_times_out_on_contention` 597-618 [2]
- `test_same_named_same_type_same_path_id_objects_in_one_bundle_flatten_and_rerun` 620-674 [2]
