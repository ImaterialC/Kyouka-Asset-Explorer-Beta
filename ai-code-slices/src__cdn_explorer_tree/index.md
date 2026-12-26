# `src/cdn_explorer_tree.py` — 2838L | 109.6 KB | `python_ast` (valid) | Base: `ed9ac07` | sha256-lf:abc7162f0f1d
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `CdnExplorerTree` [4-6]

## Context
- **Imports:** `__future__`, `re`, `threading`, `collections`, `dataclasses`, `pathlib`, `typing`, `.alias_catalog`, `.glossary`, `.intent_resolver`, `.metadata_asset_links`, `.path_safety`
- **Classes (10):**
  - `ExplorerTarget` L443-563 [2]
  - `ExplorerGroupClassification` L566-578 [2]
  - `ExplorerNode` L739-753 [2]
  - `ExplorerSelectionSummary` L756-766 [2]
  - `ExplorerSelectionStats` L769-786 [2]
  - `ExplorerItemRow` L789-795 [2]
  - `ExplorerItemPage` L798-835 [2]
  - (+3 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-442.py.txt`](01_L1-442.py.txt) | 1-442 | 15.6 | module: `format_bytes`..`_derive_local_rel_path` (7) |
| 2 | [`02_L443-875.py.txt`](02_L443-875.py.txt) | 443-875 | 14.1 | module: `create`..`is_filtered` (15) |
| 3 | [`03_L876-1315.py.txt`](03_L876-1315.py.txt) | 876-1315 | 17.4 | module: `build_explorer_handoff_plan`..`_match_explorer_glossary_terms` (10) |
| 4 | [`04_L1316-1819.py.txt`](04_L1316-1819.py.txt) | 1316-1819 | 20.8 | CdnExplorerTree: `__init__`..`get_node` (11) |
| 5 | [`05_L1820-2334.py.txt`](05_L1820-2334.py.txt) | 1820-2334 | 20.7 | CdnExplorerTree: `is_folder`..`_ordered_folder_leaf_ids` (25) |
| 6 | [`06_L2335-2838.py.txt`](06_L2335-2838.py.txt) | 2335-2838 | 21.1 | CdnExplorerTree: `get_item_page`..`filter_tree` (5) |

## Symbols

### `module`
- `format_bytes` 308-315 [1]
- `_normalize_posix_rel` 318-322 [1]
- `_is_cdb_or_sig_path` 325-331 [1]
- `_is_target_cdb` 334-339 [1]
- `icon_key_for_target` 342-358 [1]
- `_compact_count_text` 361-367 [1]
- `_derive_local_rel_path` 370-440 [1]
- `_prefix_matches` 581-589 [2]
- `_extract_catchall_subgroup` 592-607 [2]
- `_extract_event_subgroup` 610-642 [2]
- `classify_explorer_group` 645-736 [2]
- `build_explorer_handoff_plan` 876-932 [3]
- `explorer_target_to_metadata_match` 935-963 [3]
- `_manifest_root_key` 966-972 [3]
- `_build_intent_banner` 975-1056 [3]
- `_leaf_matches_what` 1059-1106 [3]
- `_leaf_matches_who_patterns` 1109-1172 [3]
- `_leaf_matches_event_patterns` 1175-1221 [3]
- `_matches_cdn_prefixes` 1224-1235 [3]
- `_build_alias_banner` 1238-1274 [3]
- `_match_explorer_glossary_terms` 1277-1313 [3]

### `class ExplorerTarget` (443-563) [2]
- `create` 459-522 [2]
- `from_manifest_item` 524-563 [2]

### `class ExplorerGroupClassification` (566-578) [2]

### `class ExplorerNode` (739-753) [2]

### `class ExplorerSelectionSummary` (756-766) [2]

### `class ExplorerSelectionStats` (769-786) [2]
- prop `standard_selected_count` 780-782 [2]
- prop `standard_selected_bytes` 784-786 [2]

### `class ExplorerItemRow` (789-795) [2]

### `class ExplorerItemPage` (798-835) [2]
- prop `page_count` 811-815 [2]
- prop `page_index` 817-819 [2]
- prop `start_display` 821-823 [2]
- prop `end_display` 825-827 [2]
- prop `has_prev` 829-831 [2]
- prop `has_next` 833-835 [2]

### `class ExplorerFilterResult` (838-861) [2]
- prop `is_filtered` 855-861 [2]

### `class ExplorerHandoffPlan` (864-873) [2]

### `class CdnExplorerTree` (1316-2811) [4-6]
- `__init__` 1319-1515 [4]
  - `_path_sort_key` 1458-1467 [4]
- prop `top_folder_id` 1517-1519 [4]
- prop `folder_count` 1521-1523 [4]
- prop `truth_version` 1525-1527 [4]
- prop `manifest_count` 1529-1531 [4]
- prop `root_ids` 1533-1535 [4]
- prop `total_file_count` 1537-1539 [4]
- prop `total_bytes` 1541-1543 [4]
- `from_targets` 1545-1776 [4]
- `from_manifests` 1778-1815 [4]
- `get_node` 1817-1818 [4]
- `is_folder` 1820-1822 [5]
- `folder_children` 1824-1834 [5]
- `folder_parent` 1836-1837 [5]
- `folder_path` 1839-1840 [5]
- `iter_folder_ids` 1842-1843 [5]
- `nearest_existing_folder` 1845-1850 [5]
- `qualified_folder_label` 1852-1856 [5]
- `get_children` 1858-1869 [5]
- `get_ancestors` 1871-1877 [5]
- `_leaf_in_folder` 1879-1885 [5]
- `_active_descendant_leaves` 1887-1905 [5]
- `_build_scope_maps` 1907-1933 [5]
- `_resolve_scope_maps` 1935-1948 [5]
- `_set_leaf_checked` 1950-1988 [5]
- `_set_leaves_checked_batch` 1990-2056 [5]
- `item_count` 2058-2071 [5]
- `get_check_state` 2073-2100 [5]
- `toggle_node` 2102-2136 [5]
- `clear_selection` 2138-2152 [5]
- `get_checked_leaf_ids` 2154-2156 [5]
- `restore_checked_leaf_ids` 2158-2160 [5]
- `get_selection_stats` 2162-2183 [5]
- `get_selected_targets` 2185-2200 [5]
- `get_selection_summary` 2202-2226 [5]
- `_ordered_folder_leaf_ids` 2228-2333 [5]
- `get_item_page` 2335-2394 [6]
- `format_node_label` 2396-2408 [6]
- `format_node_count_size` 2410-2424 [6]
- `format_folder_compact_count` 2426-2439 [6]
- `filter_tree` 2441-2811 [6]
