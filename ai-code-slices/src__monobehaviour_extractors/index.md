# `src/monobehaviour_extractors.py` — 2504L | 88.0 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:35990982b0ce
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `extract_monobehaviour_structures` [4-5]

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `math`, `os`, `re`, `uuid`, `collections`, `dataclasses`, `pathlib`, `typing`, `.bundle_content_index`, `.raw_cleanup`, `.config`, `.derivative_layout`, `.path_safety`, `.translation_export`, `.unity_text`
- **Classes (11):**
  - `UiComponentTextResult` L123-130 [1]
  - `HierarchyResolution` L133-143 [1]
  - `_GameObjectHierarchyNode` L146-150 [1]
  - `_TransformHierarchyNode` L153-156 [1]
  - `ConstTextExtractionResult` L159-172 [1]
  - `SubtitleExtractionResult` L175-185 [1]
  - `LipSyncOthersExtractionResult` L188-201 [1]
  - (+4 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-465.py.txt`](01_L1-465.py.txt) | 1-465 | 13.5 | module: `_path_key`..`_split_compound_ext` (16) |
| 2 | [`02_L466-933.py.txt`](02_L466-933.py.txt) | 466-933 | 16.3 | module: `_monobehaviour_rel_location`..`_matches_consttext_data_array` (20) |
| 3 | [`03_L934-1457.py.txt`](03_L934-1457.py.txt) | 934-1457 | 18.0 | module: `extract_consttext_records`..`_derive_prospective_uiatlas_meta` (7) |
| 4 | [`04_L1458-2008.py.txt`](04_L1458-2008.py.txt) | 1458-2008 | 19.8 | module: `_build_uiatlas_payload`..`extract_monobehaviour_structures` (5) |
| 5 | [`05_L2009-2504.py.txt`](05_L2009-2504.py.txt) | 2009-2504 | 20.4 | cont: `extract_monobehaviour_structures` |

## Symbols

### `module`
- `_path_key` 230-234 [1]
- `_emit_log` 237-250 [1]
- `_sanitize_filename` 253-255 [1]
- `_bounded_str` 258-261 [1]
- `_safe_int` 264-270 [1]
- `_safe_float` 273-282 [1]
- `_mapping_or_attr` 285-288 [1]
- `_object_sf_name` 291-295 [1]
- `_object_path_id` 298-299 [1]
- `_object_container` 302-310 [1]
- `_pptr_key` 313-326 [1]
- `_read_typetree_safe` 329-340 [1]
- `_read_texture_info` 343-374 [1]
- `_read_linked_material_meta` 377-421 [1]
- `_read_linked_gameobject_meta` 424-446 [1]
- `_split_compound_ext` 449-463 [1]
- `_monobehaviour_rel_location` 466-495 [2]
- `_resolve_monobehaviour_target_path` 498-542 [2]
- `_write_json_atomic` 545-555 [2]
- `_is_uiatlas_enabled` 558-568 [2]
- `_is_subtitle_enabled` 571-581 [2]
- `_is_consttext_enabled` 584-592 [2]
- `_is_uitext_enabled` 595-603 [2]
- `_is_lipsyncothers_enabled` 606-614 [2]
- `classify_ui_text_component` 617-632 [2]
- `extract_ui_component_texts` 635-701 [2]
  - `_record` 647-659 [2]
- `_sf_pptr_key` 704-718 [2]
- `_sanitize_hierarchy_segment` 721-723 [2]
- `_matches_consttext_data_array` 921-931 [2]
- `extract_consttext_records` 934-1036 [3]
- `extract_lipsyncothers_records` 1039-1209 [3]
- `extract_subtitle_records` 1212-1276 [3]
- `_matches_subtitle_record_list` 1279-1292 [3]
- `_peek_object_name` 1295-1302 [3]
- `_collect_sorted_uiatlas_sprites` 1305-1365 [3]
- `_derive_prospective_uiatlas_meta` 1368-1455 [3]
- `_build_uiatlas_payload` 1458-1596 [4]
- `_build_consttext_payload` 1599-1655 [4]
- `_build_lipsyncothers_payload` 1658-1717 [4]
- `_build_subtitle_payload` 1720-1778 [4]
- `extract_monobehaviour_structures` 1781-2468 [4-5]
  - `_ensure_textures_loaded` 1849-1858 [4]

### `class UiComponentTextResult` (123-130) [1]

### `class HierarchyResolution` (133-143) [1]

### `class _GameObjectHierarchyNode` (146-150) [1]

### `class _TransformHierarchyNode` (153-156) [1]

### `class ConstTextExtractionResult` (159-172) [1]

### `class SubtitleExtractionResult` (175-185) [1]

### `class LipSyncOthersExtractionResult` (188-201) [1]

### `class _TextureInfo` (204-211) [1]

### `class _LinkedObjectMeta` (214-218) [1]

### `class _PendingMonoBehaviourOutput` (221-227) [1]

### `class UnityHierarchyResolver` (726-918) [2]
- `__init__` 729-738 [2]
- `register_object` 740-752 [2]
- `clear` 754-761 [2]
- `_read_transform` 763-784 [2]
- `_ensure_transform_index` 786-791 [2]
- `_read_gameobject` 793-834 [2]
- `resolve_component_hierarchy` 836-918 [2]
