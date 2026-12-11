# `src/metadata_catalog.py` — 2484L | 95.6 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:26fb9f896869
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MetadataCatalog` [2-6]

## Context
- **Imports:** `__future__`, `hashlib`, `re`, `sqlite3`, `collections`, `dataclasses`, `typing`, `.alias_catalog`, `.mdb`, `.translation_export`
- **Classes (6):**
  - `MetadataGroup` L25-32 [1]
  - `MetadataAuditEntry` L35-44 [1]
  - `MetadataAudit` L47-70 [1]
  - `MetadataSearchResult` L73-80 [1]
  - `MetadataSearchResults(list)` L83-93 [1]
  - `MetadataCatalog` L483-2468 [2-6]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-429.py.txt`](01_L1-429.py.txt) | 1-429 | 10.8 | module: `missing_required`..`_parse_ascii_int` (8) |
| 2 | [`02_L430-851.py.txt`](02_L430-851.py.txt) | 430-851 | 17.2 | module: `validate_metadata_connection`..`comment_field_inventory` (13) |
| 3 | [`03_L852-1287.py.txt`](03_L852-1287.py.txt) | 852-1287 | 18.4 | MetadataCatalog: `_resolve_tables`..`_query_table_for_term` (6) |
| 4 | [`04_L1288-1735.py.txt`](04_L1288-1735.py.txt) | 1288-1735 | 18.4 | MetadataCatalog: `_query_table_for_unit_ids`..`_skill_action_level_analysis` (5) |
| 5 | [`05_L1736-2169.py.txt`](05_L1736-2169.py.txt) | 1736-2169 | 18.8 | MetadataCatalog: `_search_unit_skills` |
| 6 | [`06_L2170-2484.py.txt`](06_L2170-2484.py.txt) | 2170-2484 | 11.9 | MetadataCatalog: `story_id_type`..`_record_preview` (8) |

## Symbols

### `module`
- `_quote_identifier` 400-402 [1]
- `_as_text` 405-410 [1]
- `_present_any` 413-414 [1]
- `_parse_ascii_int` 417-427 [1]
- `validate_metadata_connection` 430-480 [2]

### `class MetadataGroup` (25-32) [1]

### `class MetadataAuditEntry` (35-44) [1]

### `class MetadataAudit` (47-70) [1]
- prop `missing_required` 52-58 [1]
- prop `warnings` 60-66 [1]
- prop `is_complete` 68-70 [1]

### `class MetadataSearchResult` (73-80) [1]

### `class MetadataSearchResults` (83-93) [1]
- `__init__` 86-93 [1]

### `class MetadataCatalog` (483-2468) [2-6]
- `clear_japanese_text_cache` 491-495 [2]
- `__init__` 497-508 [2]
- `get_alias_catalog` 510-519 [2]
- `_table_names` 521-526 [2]
- `_comment_field_candidates` 528-557 [2]
- `_japanese_text_fields_by_table` 559-620 [2]
- `japanese_text_field_inventory` 622-640 [2]
- `iter_japanese_text_entries` 642-723 [2]
- `_columns` 725-742 [2]
- `audit` 744-794 [2]
- `table_inventory` 796-814 [2]
- `comment_field_inventory` 816-850 [2]
- `_resolve_tables` 852-872 [3]
- `list_units` 874-922 [3]
- `_search_unit_records` 924-1194 [3]
  - `_append_table_rows` 976-1067 [3]
- `_escape_like_pattern` 1196-1199 [3]
- `_result_identity` 1201-1212 [3]
- `_query_table_for_term` 1214-1286 [3]
- `_query_table_for_unit_ids` 1288-1335 [4]
- `_query_suggested_table_rows` 1337-1383 [4]
- `search` 1385-1633 [4]
  - `_append_skill_alias_hits` 1451-1471 [4]
  - `_append_unique` 1517-1541 [4]
- `_display_number` 1635-1640 [4]
- `_skill_action_level_analysis` 1642-1734 [4]
- `_search_unit_skills` 1736-2168 [5]
  - `fetch_rows` 1758-1780 [5]
  - `slot_sort_key` 1948-1971 [5]
  - `reference_order` 2038-2040 [5]
- `story_id_type` 2170-2175 [6]
- `_related_row` 2177-2207 [6]
- `_related_rows` 2209-2251 [6]
- `_unit_asset_annotations` 2253-2325 [6]
- `_story_annotations` 2327-2415 [6]
- `_record_key` 2417-2445 [6]
- `_record_title` 2447-2453 [6]
- `_record_preview` 2455-2468 [6]
