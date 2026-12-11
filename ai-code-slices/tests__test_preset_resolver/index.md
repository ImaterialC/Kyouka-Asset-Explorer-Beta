# `tests/test_preset_resolver.py` — 724L | 30.4 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:e9c752992706
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `PresetResolverTests` [1-2]

## Context
- **Imports:** `__future__`, `re`, `unittest`, `types`, `src`; 11 deferred
- **Classes (4):**
  - `Manifest` L16-38 [1]
  - `SoundManifest(Manifest)` L41-42 [1]
  - `MovieManifest(Manifest)` L45-46 [1]
  - `PresetResolverTests(unittest.TestCase)` L49-720 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-359.py.txt`](01_L1-359.py.txt) | 1-359 | 14.3 | module: `__init__`..`test_builtin_presets_catalog_pins_boundaries_and_enforces_filter_box_discipline` (20) |
| 2 | [`02_L360-724.py.txt`](02_L360-724.py.txt) | 360-724 | 16.1 | PresetResolverTests: `test_builtin_presets_prevent_cross_family_leakage`..`test_cli_preset_menu_uses_dynamic_bounds_locks_cdb_and_narrows_presets` (3) |

## Symbols

### `class Manifest` (16-38) [1]
- `__init__` 17-20 [1]
- `get_files` 22-38 [1]

### `class SoundManifest` (41-42) [1]

### `class MovieManifest` (45-46) [1]

### `class PresetResolverTests` (49-720) [1-2]
- `test_story_and_cg_preset_uses_only_live_manifests_with_still_targets` 50-73 [1]
- `test_resolver_restricts_matches_to_the_preset_cdn_root` 75-95 [1]
- `test_sound_preset_filters_audio_filenames_not_bundle_names` 97-116 [1]
- `test_movie_preset_uses_movie_file_filter` 118-135 [1]
- `test_no_manifest_match_explains_the_manifest_pattern` 137-151 [1]
- `test_no_target_match_lists_checked_manifest_and_target_pattern` 153-172 [1]
- `test_no_matching_downloadable_targets_raises_without_a_filter` 175-186 [1]
- `test_manifest_names_are_escaped_and_filter_is_anchored` 188-207 [1]
- `test_exact_unity_bundle_uses_bundle_filter_and_all_content_override` 209-221 [1]
- `test_exact_audio_and_video_targets_use_file_filter` 223-234 [1]
- `test_exact_filters_escape_regex_metacharacters` 236-248 [1]
- `test_exact_filters_reject_unknown_or_missing_target_types` 250-254 [1]
- `test_cdn_path_filter_selects_only_original_manifest_root` 256-267 [1]
- `test_cdn_path_filter_accepts_multiple_original_roots` 269-279 [1]
- `test_manifest_cdn_roots_preserve_sound_manifest_three_root_scope` 281-294 [1]
  - cls `Manifest` 282-283 [1]
  - cls `SoundManifest` 285-286 [1]
  - cls `MovieManifest` 288-289 [1]
- `test_exact_target_uses_original_path_root_instead_of_manifest_wildcard` 296-300 [1]
- `test_custom_preset_is_not_resolved_automatically` 302-311 [1]
- `test_builtin_presets_catalog_pins_boundaries_and_enforces_filter_box_discipline` 313-358 [1]
- `test_builtin_presets_prevent_cross_family_leakage` 360-548 [2]
  - cls `CaseSensitiveManifest` 365-379 [2]
    - `get_files` 366-379 [2]
  - cls `CaseSensitiveSound` 383-390 [2]
    - `get_files` 384-390 [2]
  - cls `CaseSensitiveMovie` 394-395 [2]
  - `assert_preset_matches` 466-477 [2]
- `test_compose_preset_extra_filter_preserves_dollar_anchors_and_validates_composed_regex` 550-596 [2]
- `test_cli_preset_menu_uses_dynamic_bounds_locks_cdb_and_narrows_presets` 598-720 [2]
  - `fake_input` 610-612 [2]
