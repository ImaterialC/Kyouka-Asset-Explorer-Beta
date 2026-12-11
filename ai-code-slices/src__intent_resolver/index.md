# `src/intent_resolver.py` — 1994L | 81.2 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:8d3252f4adb4
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `IntentResolver` [3-4]

## Context
- **Imports:** `__future__`, `json`, `re`, `sqlite3`, `stat`, `unicodedata`, `dataclasses`, `pathlib`, `typing`, `urllib`, `.alias_catalog`, `.config`, `.mdb`
- **Classes (7):**
  - `FacetSpec` L108-118 [1]
  - `CharacterVariantInfo` L279-288 [1]
  - `EventRegistryEntry` L291-306 [1]
  - `DerivedCdnPatterns` L309-352 [1]
  - `IntentResolution` L355-395 [1]
  - `_LazyMasterDbCache` L571-1001 [2]
  - `IntentResolver` L1004-1966 [3-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-494.py.txt`](01_L1-494.py.txt) | 1-494 | 15.3 | module: `has_who_patterns`..`_is_playable_unit_id` (9) |
| 2 | [`02_L495-1003.py.txt`](02_L495-1003.py.txt) | 495-1003 | 22.5 | module: `_build_variant_reverse_map`..`_populate` (9) |
| 3 | [`03_L1004-1389.py.txt`](03_L1004-1389.py.txt) | 1004-1389 | 16.6 | IntentResolver: `__init__`..`_build_event_patterns` (14) |
| 4 | [`04_L1390-1994.py.txt`](04_L1390-1994.py.txt) | 1390-1994 | 26.8 | IntentResolver: `resolve_intent`..`_resolve_character_intent` (2) |

## Symbols

### `module`
- `_sqlite_ro_uri` 398-401 [1]
- `_is_raw_path_or_filename` 404-412 [1]
- `_extract_edge_ascii_facet` 415-433 [1]
- `_extract_facet_and_rarity_tokens` 436-474 [1]
- `detect_query_facet` 477-488 [1]
- `_is_playable_unit_id` 491-492 [1]
- `_build_variant_reverse_map` 495-517 [2]
- `_format_variant_info` 520-549 [2]
- `_load_packaged_event_aliases` 552-568 [2]

### `class FacetSpec` (108-118) [1]

### `class CharacterVariantInfo` (279-288) [1]

### `class EventRegistryEntry` (291-306) [1]

### `class DerivedCdnPatterns` (309-352) [1]
- prop `has_who_patterns` 332-341 [1]
- prop `has_event_patterns` 343-352 [1]

### `class IntentResolution` (355-395) [1]
- prop `variant_reset_signature` 392-395 [1]

### `class _LazyMasterDbCache` (571-1001) [2]
- `__init__` 574-592 [2]
- `ensure_loaded` 594-601 [2]
- `_detect_source_label` 603-606 [2]
- `_load_from_mdb` 608-630 [2]
  - `_query` 624-625 [2]
  - `_cols` 627-628 [2]
- `_load_from_sqlite` 632-683 [2]
  - `_progress` 645-648 [2]
  - `_query` 665-666 [2]
  - `_cols` 668-672 [2]
- `_populate` 685-1001 [2]

### `class IntentResolver` (1004-1966) [3-4]
- `__init__` 1007-1036 [3]
- prop `alias_catalog` 1038-1040 [3]
- prop `warnings` 1042-1045 [3]
- prop `db_available` 1047-1050 [3]
- prop `db_source_label` 1052-1055 [3]
- prop `db_table_notices` 1057-1060 [3]
- `_load_curated_events` 1062-1133 [3]
- `_ensure_db_ready` 1135-1155 [3]
- `get_all_event_entries` 1157-1160 [3]
- `_lookup_events` 1162-1222 [3]
  - `_add` 1170-1174 [3]
- `_extract_facet_and_rarity` 1224-1231 [3]
- `_is_char_vs_event_collision` 1233-1243 [3]
- `_build_character_patterns` 1245-1341 [3]
- `_build_event_patterns` 1343-1388 [3]
- `resolve_intent` 1390-1735 [4]
- `_resolve_character_intent` 1737-1966 [4]

## Warnings
- Part 4 keeps a complete structural span at 605 lines (5 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
