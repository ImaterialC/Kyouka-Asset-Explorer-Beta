# `src/intent_resolver.py` — 1992L | 81.2 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:834b30fab340
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `IntentResolver` [3-4]

## Context
- **Imports:** `__future__`, `json`, `re`, `sqlite3`, `stat`, `unicodedata`, `dataclasses`, `pathlib`, `typing`, `.path_safety`, `.alias_catalog`, `.config`, `.mdb`
- **Classes (7):**
  - `FacetSpec` L108-118 [1]
  - `CharacterVariantInfo` L279-288 [1]
  - `EventRegistryEntry` L291-306 [1]
  - `DerivedCdnPatterns` L309-352 [1]
  - `IntentResolution` L355-395 [1]
  - `_LazyMasterDbCache` L569-999 [2]
  - `IntentResolver` L1002-1964 [3-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-492.py.txt`](01_L1-492.py.txt) | 1-492 | 15.3 | module: `has_who_patterns`..`_is_playable_unit_id` (9) |
| 2 | [`02_L493-1001.py.txt`](02_L493-1001.py.txt) | 493-1001 | 22.5 | module: `_build_variant_reverse_map`..`_populate` (9) |
| 3 | [`03_L1002-1387.py.txt`](03_L1002-1387.py.txt) | 1002-1387 | 16.6 | IntentResolver: `__init__`..`_build_event_patterns` (14) |
| 4 | [`04_L1388-1992.py.txt`](04_L1388-1992.py.txt) | 1388-1992 | 26.8 | IntentResolver: `resolve_intent`..`_resolve_character_intent` (2) |

## Symbols

### `module`
- `_sqlite_ro_uri` 398-399 [1]
- `_is_raw_path_or_filename` 402-410 [1]
- `_extract_edge_ascii_facet` 413-431 [1]
- `_extract_facet_and_rarity_tokens` 434-472 [1]
- `detect_query_facet` 475-486 [1]
- `_is_playable_unit_id` 489-490 [1]
- `_build_variant_reverse_map` 493-515 [2]
- `_format_variant_info` 518-547 [2]
- `_load_packaged_event_aliases` 550-566 [2]

### `class FacetSpec` (108-118) [1]

### `class CharacterVariantInfo` (279-288) [1]

### `class EventRegistryEntry` (291-306) [1]

### `class DerivedCdnPatterns` (309-352) [1]
- prop `has_who_patterns` 332-341 [1]
- prop `has_event_patterns` 343-352 [1]

### `class IntentResolution` (355-395) [1]
- prop `variant_reset_signature` 392-395 [1]

### `class _LazyMasterDbCache` (569-999) [2]
- `__init__` 572-590 [2]
- `ensure_loaded` 592-599 [2]
- `_detect_source_label` 601-604 [2]
- `_load_from_mdb` 606-628 [2]
  - `_query` 622-623 [2]
  - `_cols` 625-626 [2]
- `_load_from_sqlite` 630-681 [2]
  - `_progress` 643-646 [2]
  - `_query` 663-664 [2]
  - `_cols` 666-670 [2]
- `_populate` 683-999 [2]

### `class IntentResolver` (1002-1964) [3-4]
- `__init__` 1005-1034 [3]
- prop `alias_catalog` 1036-1038 [3]
- prop `warnings` 1040-1043 [3]
- prop `db_available` 1045-1048 [3]
- prop `db_source_label` 1050-1053 [3]
- prop `db_table_notices` 1055-1058 [3]
- `_load_curated_events` 1060-1131 [3]
- `_ensure_db_ready` 1133-1153 [3]
- `get_all_event_entries` 1155-1158 [3]
- `_lookup_events` 1160-1220 [3]
  - `_add` 1168-1172 [3]
- `_extract_facet_and_rarity` 1222-1229 [3]
- `_is_char_vs_event_collision` 1231-1241 [3]
- `_build_character_patterns` 1243-1339 [3]
- `_build_event_patterns` 1341-1386 [3]
- `resolve_intent` 1388-1733 [4]
- `_resolve_character_intent` 1735-1964 [4]

## Warnings
- Part 4 keeps a complete structural span at 605 lines (5 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
