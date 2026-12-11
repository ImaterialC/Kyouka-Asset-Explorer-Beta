# `tests/test_monobehaviour_extractors.py` — 1135L | 48.5 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:5284e35ac20e
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MonoBehaviourExtractorTests` [1-2]

## Context
- **Imports:** `__future__`, `json`, `multiprocessing`, `re`, `tempfile`, `unittest`, `pathlib`, `types`, `typing`, `src`; 7 deferred
- **Classes (4):**
  - `FakeUnityObject` L43-104 [1]
  - `FakeUnityEnvironment` L107-109 [1]
  - `MonoBehaviourExtractorTests(unittest.TestCase)` L158-1010 [1-2]
  - `ExternalFixtureMonoBehaviourAcceptanceTests(unittest.TestCase)` L1019-1131 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-589.py.txt`](01_L1-589.py.txt) | 1-589 | 23.7 | module: `_make_monoscript`..`test_elements_subtitledata_extraction_gating_flatten_prefix_and_skip_overwrite` (14) |
| 2 | [`02_L590-1135.py.txt`](02_L590-1135.py.txt) | 590-1135 | 24.8 | MonoBehaviourExtractorTests: `test_per_bundle_layout_batching_writes_registry_once_for_20_objects`..`test_real_movie_210800901_subtitledata_extraction` (9) |

## Symbols

### `module`
- `_make_monoscript` 24-33 [1]
- `_make_pptr` 36-40 [1]
- `_sprite` 112-127 [1]
- `_mp_preclaim_worker` 130-155 [1]

### `class FakeUnityObject` (43-104) [1]
- `__init__` 44-88 [1]
- `peek_name` 90-91 [1]
- `read` 93-97 [1]
- `read_typetree` 99-104 [1]

### `class FakeUnityEnvironment` (107-109) [1]
- `__init__` 108-109 [1]

### `class MonoBehaviourExtractorTests` (158-1010) [1-2]
- `test_uiatlas_schema_v1_uv_math_dedup_flatten_prefix_and_skip_overwrite` 159-321 [1]
- `test_genuinely_different_uiatlas_with_same_name_disambiguates_deterministically` 323-382 [1]
- `test_stripped_or_throwing_typetree_does_not_fail_texture2d_extraction` 384-434 [1]
- `test_missing_texture_dimensions_emits_null_dims_and_derived_uv` 436-474 [1]
- `test_elements_subtitledata_extraction_gating_flatten_prefix_and_skip_overwrite` 476-588 [1]
- `test_per_bundle_layout_batching_writes_registry_once_for_20_objects` 590-668 [2]
- `test_layout_session_flush_merges_concurrent_external_claims_without_clobbering` 670-698 [2]
- `test_over_budget_monobehaviours_warn_and_skip_without_breaking_textures` 700-756 [2]
- `test_zero_eager_texture2d_reads_on_skip_and_non_uiatlas_bundles` 758-830 [2]
- `test_preclaim_commits_registry_before_first_derivative_file_write` 832-887 [2]
  - `tracked_write` 867-869 [2]
  - `tracked_extract_image` 871-873 [2]
- `test_invalid_windows_reserved_uiatlas_records_error_without_blocking_sibling_subtitle` 889-954 [2]
- `test_competing_processes_preclaim_batch_no_clobber` 956-1010 [2]

### `class ExternalFixtureMonoBehaviourAcceptanceTests` (1019-1131) [2]
- `test_real_atlascommon_bundle_matches_reference_628_sprites_and_uv` 1020-1097 [2]
- `test_real_movie_210800901_subtitledata_extraction` 1099-1131 [2]
