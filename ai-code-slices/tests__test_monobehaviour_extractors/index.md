# `tests/test_monobehaviour_extractors.py` — 1203L | 51.8 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:afe8e6156c06
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MonoBehaviourExtractorTests` [1-3]

## Context
- **Imports:** `__future__`, `json`, `multiprocessing`, `re`, `tempfile`, `unittest`, `pathlib`, `types`, `typing`, `src`; 8 deferred
- **Classes (4):**
  - `FakeUnityObject` L47-108 [1]
  - `FakeUnityEnvironment` L111-113 [1]
  - `MonoBehaviourExtractorTests(unittest.TestCase)` L162-1078 [1-3]
  - `ExternalFixtureMonoBehaviourAcceptanceTests(unittest.TestCase)` L1087-1199 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-418.py.txt`](01_L1-418.py.txt) | 1-418 | 16.1 | module: `_make_monoscript`..`test_genuinely_different_uiatlas_with_same_name_disambiguates_deterministically` (13) |
| 2 | [`02_L419-825.py.txt`](02_L419-825.py.txt) | 419-825 | 18.5 | MonoBehaviourExtractorTests: `test_stripped_or_throwing_typetree_does_not_fail_texture2d_extraction`..`test_over_budget_monobehaviours_warn_and_skip_without_breaking_textures` (7) |
| 3 | [`03_L826-1203.py.txt`](03_L826-1203.py.txt) | 826-1203 | 17.2 | MonoBehaviourExtractorTests: `test_zero_eager_texture2d_reads_on_skip_and_non_uiatlas_bundles`..`test_real_movie_210800901_subtitledata_extraction` (6) |

## Symbols

### `module`
- `_make_monoscript` 28-37 [1]
- `_make_pptr` 40-44 [1]
- `_sprite` 116-131 [1]
- `_mp_preclaim_worker` 134-159 [1]

### `class FakeUnityObject` (47-108) [1]
- `__init__` 48-92 [1]
- `peek_name` 94-95 [1]
- `read` 97-101 [1]
- `read_typetree` 103-108 [1]

### `class FakeUnityEnvironment` (111-113) [1]
- `__init__` 112-113 [1]

### `class MonoBehaviourExtractorTests` (162-1078) [1-3]
- `test_lipsyncothers_records_preserve_verbatim_lines_and_sibling_fields` 163-188 [1]
- `test_lipsyncothers_invalid_shape_is_reported` 190-192 [1]
- `test_uiatlas_schema_v1_uv_math_dedup_flatten_prefix_and_skip_overwrite` 194-356 [1]
- `test_genuinely_different_uiatlas_with_same_name_disambiguates_deterministically` 358-417 [1]
- `test_stripped_or_throwing_typetree_does_not_fail_texture2d_extraction` 419-471 [2]
- `test_atlas_ignores_foreign_material_and_same_named_texture` 473-502 [2]
- `test_missing_texture_dimensions_emits_null_dims_and_derived_uv` 504-542 [2]
- `test_elements_subtitledata_extraction_gating_flatten_prefix_and_skip_overwrite` 544-656 [2]
- `test_per_bundle_layout_batching_writes_registry_once_for_20_objects` 658-736 [2]
- `test_layout_session_flush_merges_concurrent_external_claims_without_clobbering` 738-766 [2]
- `test_over_budget_monobehaviours_warn_and_skip_without_breaking_textures` 768-824 [2]
- `test_zero_eager_texture2d_reads_on_skip_and_non_uiatlas_bundles` 826-898 [3]
- `test_preclaim_commits_registry_before_first_derivative_file_write` 900-955 [3]
  - `tracked_write` 935-937 [3]
  - `tracked_extract_image` 939-941 [3]
- `test_invalid_windows_reserved_uiatlas_records_error_without_blocking_sibling_subtitle` 957-1022 [3]
- `test_competing_processes_preclaim_batch_no_clobber` 1024-1078 [3]

### `class ExternalFixtureMonoBehaviourAcceptanceTests` (1087-1199) [3]
- `test_real_atlascommon_bundle_matches_reference_628_sprites_and_uv` 1088-1165 [3]
- `test_real_movie_210800901_subtitledata_extraction` 1167-1199 [3]
