# `src/cdn_explorer_tree.py` — 2831L | 109.4 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:cffcdfd57997
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `CdnExplorerTree` [4-6]

## Context
- **Imports:** `__future__`, `re`, `threading`, `collections`, `dataclasses`, `pathlib`, `typing`, `.alias_catalog`, `.glossary`, `.intent_resolver`, `.metadata_asset_links`, `.path_safety`
- **Classes (10):**
  - `ExplorerTarget` L436-556 [2]
  - `ExplorerGroupClassification` L559-571 [2]
  - `ExplorerNode` L732-746 [2]
  - `ExplorerSelectionSummary` L749-759 [2]
  - `ExplorerSelectionStats` L762-779 [2]
  - `ExplorerItemRow` L782-788 [2]
  - `ExplorerItemPage` L791-828 [2]
  - (+3 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-435.py.txt`](01_L1-435.py.txt) | 1-435 | 15.4 | module: `format_bytes`..`_derive_local_rel_path` (7) |
| 2 | [`02_L436-868.py.txt`](02_L436-868.py.txt) | 436-868 | 14.1 | module: `create`..`is_filtered` (15) |
| 3 | [`03_L869-1308.py.txt`](03_L869-1308.py.txt) | 869-1308 | 17.4 | module: `build_explorer_handoff_plan`..`_match_explorer_glossary_terms` (10) |
| 4 | [`04_L1309-1812.py.txt`](04_L1309-1812.py.txt) | 1309-1812 | 20.8 | CdnExplorerTree: `__init__`..`get_node` (11) |
| 5 | [`05_L1813-2327.py.txt`](05_L1813-2327.py.txt) | 1813-2327 | 20.7 | CdnExplorerTree: `is_folder`..`_ordered_folder_leaf_ids` (25) |
| 6 | [`06_L2328-2831.py.txt`](06_L2328-2831.py.txt) | 2328-2831 | 21.1 | CdnExplorerTree: `get_item_page`..`filter_tree` (5) |

## Symbols

### `module`
- `format_bytes` 301-308 [1]
- `_normalize_posix_rel` 311-315 [1]
- `_is_cdb_or_sig_path` 318-324 [1]
- `_is_target_cdb` 327-332 [1]
- `icon_key_for_target` 335-351 [1]
- `_compact_count_text` 354-360 [1]
- `_derive_local_rel_path` 363-433 [1]
- `_prefix_matches` 574-582 [2]
- `_extract_catchall_subgroup` 585-600 [2]
- `_extract_event_subgroup` 603-635 [2]
- `classify_explorer_group` 638-729 [2]
- `build_explorer_handoff_plan` 869-925 [3]
- `explorer_target_to_metadata_match` 928-956 [3]
- `_manifest_root_key` 959-965 [3]
- `_build_intent_banner` 968-1049 [3]
- `_leaf_matches_what` 1052-1099 [3]
- `_leaf_matches_who_patterns` 1102-1165 [3]
- `_leaf_matches_event_patterns` 1168-1214 [3]
- `_matches_cdn_prefixes` 1217-1228 [3]
- `_build_alias_banner` 1231-1267 [3]
- `_match_explorer_glossary_terms` 1270-1306 [3]

### `class ExplorerTarget` (436-556) [2]
- `create` 452-515 [2]
- `from_manifest_item` 517-556 [2]

### `class ExplorerGroupClassification` (559-571) [2]

### `class ExplorerNode` (732-746) [2]

### `class ExplorerSelectionSummary` (749-759) [2]

### `class ExplorerSelectionStats` (762-779) [2]
- prop `standard_selected_count` 773-775 [2]
- prop `standard_selected_bytes` 777-779 [2]

### `class ExplorerItemRow` (782-788) [2]

### `class ExplorerItemPage` (791-828) [2]
- prop `page_count` 804-808 [2]
- prop `page_index` 810-812 [2]
- prop `start_display` 814-816 [2]
- prop `end_display` 818-820 [2]
- prop `has_prev` 822-824 [2]
- prop `has_next` 826-828 [2]

### `class ExplorerFilterResult` (831-854) [2]
- prop `is_filtered` 848-854 [2]

### `class ExplorerHandoffPlan` (857-866) [2]

### `class CdnExplorerTree` (1309-2804) [4-6]
- `__init__` 1312-1508 [4]
  - `_path_sort_key` 1451-1460 [4]
- prop `top_folder_id` 1510-1512 [4]
- prop `folder_count` 1514-1516 [4]
- prop `truth_version` 1518-1520 [4]
- prop `manifest_count` 1522-1524 [4]
- prop `root_ids` 1526-1528 [4]
- prop `total_file_count` 1530-1532 [4]
- prop `total_bytes` 1534-1536 [4]
- `from_targets` 1538-1769 [4]
- `from_manifests` 1771-1808 [4]
- `get_node` 1810-1811 [4]
- `is_folder` 1813-1815 [5]
- `folder_children` 1817-1827 [5]
- `folder_parent` 1829-1830 [5]
- `folder_path` 1832-1833 [5]
- `iter_folder_ids` 1835-1836 [5]
- `nearest_existing_folder` 1838-1843 [5]
- `qualified_folder_label` 1845-1849 [5]
- `get_children` 1851-1862 [5]
- `get_ancestors` 1864-1870 [5]
- `_leaf_in_folder` 1872-1878 [5]
- `_active_descendant_leaves` 1880-1898 [5]
- `_build_scope_maps` 1900-1926 [5]
- `_resolve_scope_maps` 1928-1941 [5]
- `_set_leaf_checked` 1943-1981 [5]
- `_set_leaves_checked_batch` 1983-2049 [5]
- `item_count` 2051-2064 [5]
- `get_check_state` 2066-2093 [5]
- `toggle_node` 2095-2129 [5]
- `clear_selection` 2131-2145 [5]
- `get_checked_leaf_ids` 2147-2149 [5]
- `restore_checked_leaf_ids` 2151-2153 [5]
- `get_selection_stats` 2155-2176 [5]
- `get_selected_targets` 2178-2193 [5]
- `get_selection_summary` 2195-2219 [5]
- `_ordered_folder_leaf_ids` 2221-2326 [5]
- `get_item_page` 2328-2387 [6]
- `format_node_label` 2389-2401 [6]
- `format_node_count_size` 2403-2417 [6]
- `format_folder_compact_count` 2419-2432 [6]
- `filter_tree` 2434-2804 [6]
