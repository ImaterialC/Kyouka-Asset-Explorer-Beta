# `src/monobehaviour_extractors.py` — 2197L | 77.7 KB | `python_ast` (valid) | Base: `4235823` | sha256-lf:0ecafac5b10a
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `math`, `os`, `re`, `uuid`, `collections`, `dataclasses`, `pathlib`, `typing`, `.bundle_content_index`, `.raw_cleanup`, `.config`, `.derivative_layout`, `.path_safety`, `.translation_export`, `.unity_text`
- **Classes (10):**
  - `UiComponentTextResult` L117-124 [1]
  - `HierarchyResolution` L127-137 [1]
  - `_GameObjectHierarchyNode` L140-144 [1]
  - `_TransformHierarchyNode` L147-150 [1]
  - `ConstTextExtractionResult` L153-166 [1]
  - `SubtitleExtractionResult` L169-179 [1]
  - `_TextureInfo` L182-189 [1]
  - (+3 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-516.py.txt`](01_L1-516.py.txt) | 1-516 | 15.3 | module: `_path_key`..`_resolve_monobehaviour_target_path` (18) |
| 2 | [`02_L517-999.py.txt`](02_L517-999.py.txt) | 517-999 | 16.9 | module: `_write_json_atomic`..`extract_consttext_records` (18) |
| 3 | [`03_L1000-1512.py.txt`](03_L1000-1512.py.txt) | 1000-1512 | 17.8 | module: `extract_subtitle_records`..`_build_subtitle_payload` (8) |
| 4 | [`04_L1513-2170.py.txt`](04_L1513-2170.py.txt) | 1513-2170 | 26.8 | module: `extract_monobehaviour_structures` |
| 5 | [`05_L2171-2197.py.txt`](05_L2171-2197.py.txt) | 2171-2197 | 0.8 | module |

## Symbols

### `module`
- `_path_key` 208-212 [1]
- `_emit_log` 215-228 [1]
- `_sanitize_filename` 231-233 [1]
- `_bounded_str` 236-239 [1]
- `_safe_int` 242-248 [1]
- `_safe_float` 251-260 [1]
- `_mapping_or_attr` 263-266 [1]
- `_object_sf_name` 269-273 [1]
- `_object_path_id` 276-277 [1]
- `_object_container` 280-288 [1]
- `_pptr_key` 291-304 [1]
- `_read_typetree_safe` 307-318 [1]
- `_read_texture_info` 321-352 [1]
- `_read_linked_material_meta` 355-399 [1]
- `_read_linked_gameobject_meta` 402-424 [1]
- `_split_compound_ext` 427-435 [1]
- `_monobehaviour_rel_location` 438-467 [1]
- `_resolve_monobehaviour_target_path` 470-514 [1]
- `_write_json_atomic` 517-527 [2]
- `_is_uiatlas_enabled` 530-540 [2]
- `_is_subtitle_enabled` 543-553 [2]
- `_is_consttext_enabled` 556-564 [2]
- `_is_uitext_enabled` 567-575 [2]
- `classify_ui_text_component` 578-593 [2]
- `extract_ui_component_texts` 596-662 [2]
  - `_record` 608-620 [2]
- `_sf_pptr_key` 665-679 [2]
- `_sanitize_hierarchy_segment` 682-684 [2]
- `_matches_consttext_data_array` 882-892 [2]
- `extract_consttext_records` 895-997 [2]
- `extract_subtitle_records` 1000-1064 [3]
- `_matches_subtitle_record_list` 1067-1080 [3]
- `_peek_object_name` 1083-1090 [3]
- `_collect_sorted_uiatlas_sprites` 1093-1153 [3]
- `_derive_prospective_uiatlas_meta` 1156-1246 [3]
- `_build_uiatlas_payload` 1249-1390 [3]
- `_build_consttext_payload` 1393-1449 [3]
- `_build_subtitle_payload` 1452-1510 [3]
- `extract_monobehaviour_structures` 1513-2168 [4]
  - `_ensure_textures_loaded` 1582-1593 [4]

### `class UiComponentTextResult` (117-124) [1]

### `class HierarchyResolution` (127-137) [1]

### `class _GameObjectHierarchyNode` (140-144) [1]

### `class _TransformHierarchyNode` (147-150) [1]

### `class ConstTextExtractionResult` (153-166) [1]

### `class SubtitleExtractionResult` (169-179) [1]

### `class _TextureInfo` (182-189) [1]

### `class _LinkedObjectMeta` (192-196) [1]

### `class _PendingMonoBehaviourOutput` (199-205) [1]

### `class UnityHierarchyResolver` (687-879) [2]
- `__init__` 690-699 [2]
- `register_object` 701-713 [2]
- `clear` 715-722 [2]
- `_read_transform` 724-745 [2]
- `_ensure_transform_index` 747-752 [2]
- `_read_gameobject` 754-795 [2]
- `resolve_component_hierarchy` 797-879 [2]

## Warnings
- Part 4 keeps a complete structural span at 658 lines (58 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
