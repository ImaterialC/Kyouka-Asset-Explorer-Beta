# `src/alias_catalog.py` — 1923L | 76.1 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:4fa44bdb7fe1
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AliasCatalog` [3-4]

## Context
- **Imports:** `__future__`, `errno`, `hashlib`, `json`, `os`, `re`, `sqlite3`, `stat`, `threading`, `time`, `unicodedata`, `contextlib`, `dataclasses`, `datetime`, `pathlib`, `typing`, `urllib`, `.config`, `.glossary`, `.mdb`; 3 deferred
- **Classes (6):**
  - `AliasStoreError(ValueError)` L259-260 [1]
  - `UnitAliasRecord` L263-270 [1]
  - `AliasUnitCandidate` L273-281 [1]
  - `FeatureAliasSpec` L284-294 [1]
  - `AliasResolution` L297-339 [1]
  - `AliasCatalog` L1124-1899 [3-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-467.py.txt`](01_L1-467.py.txt) | 1-467 | 16.7 | module: `has_expansion`..`_is_pure_kana` (10) |
| 2 | [`02_L468-925.py.txt`](02_L468-925.py.txt) | 468-925 | 18.0 | module: `_strip_variant_suffix`..`_coerce_unit_record` (19) |
| 3 | [`03_L926-1399.py.txt`](03_L926-1399.py.txt) | 926-1399 | 18.5 | module: `load_units_from_mdb`..`_load_catalog_definitions` (19) |
| 4 | [`04_L1400-1923.py.txt`](04_L1400-1923.py.txt) | 1400-1923 | 22.8 | AliasCatalog: `_build_layer2_and_layer3`..`resolve` (6) |

## Symbols

### `module`
- `_katakana_to_hiragana` 342-354 [1]
- `_transliterate_hiragana` 357-401 [1]
- `kana_to_romaji` 404-411 [1]
- `_fold_romaji_variants` 414-427 [1]
- `normalize_romaji` 430-439 [1]
- `_normalize_ascii_phrase` 442-444 [1]
- `_compact_ascii_key` 447-453 [1]
- `_is_pure_kana` 456-465 [1]
- `_strip_variant_suffix` 468-477 [2]
- `_contains_japanese` 480-481 [2]
- `_quote_ident` 484-485 [2]
- `_sqlite_ro_uri` 488-491 [2]
- `_default_user_aliases_path` 494-495 [2]
- `_user_alias_transaction_lock` 498-553 [2]
- `_normalize_str_list` 556-571 [2]
- `_normalize_positive_int_list` 577-590 [2]
- `_normalize_event_slug_list` 593-613 [2]
- `_validate_events_mapping` 616-652 [2]
- `_validate_catalog_payload` 655-723 [2]
- `_read_user_aliases_with_status` 726-749 [2]
- `load_user_aliases` 752-764 [2]
- `ensure_user_aliases_template` 767-787 [2]
- `_backup_corrupt_user_file` 790-797 [2]
- `_write_json_atomic` 800-810 [2]
- `save_user_alias_character` 813-855 [2]
- `delete_user_alias_character` 858-883 [2]
- `_coerce_unit_record` 886-923 [2]
- `load_units_from_mdb` 926-962 [3]
- `_detect_obfuscated_kana_column` 965-995 [3]
- `load_units_from_sqlite` 998-1121 [3]
  - `_progress` 1017-1020 [3]

### `class AliasStoreError` (259-260) [1]

### `class UnitAliasRecord` (263-270) [1]

### `class AliasUnitCandidate` (273-281) [1]

### `class FeatureAliasSpec` (284-294) [1]

### `class AliasResolution` (297-339) [1]
- prop `has_expansion` 318-324 [1]
- `to_dict` 326-339 [1]

### `class AliasCatalog` (1124-1899) [3-4]
- `__init__` 1127-1164 [3]
- prop `warnings` 1166-1168 [3]
- prop `packaged_payload` 1170-1172 [3]
- prop `user_payload` 1174-1176 [3]
- prop `user_warning` 1178-1180 [3]
- prop `feature_specs` 1182-1187 [3]
- `is_feature_phrase` 1189-1190 [3]
- `has_character_mapping` 1192-1203 [3]
- `enumerate_character_variants` 1205-1271 [3]
  - `_add_direct` 1228-1231 [3]
- `resolve_character_only` 1273-1275 [3]
- `from_mdb` 1277-1289 [3]
- `from_sqlite` 1291-1304 [3]
- `refresh_units` 1306-1308 [3]
- `_ensure_units_loaded` 1310-1320 [3]
- `_index_units` 1322-1378 [3]
- `_load_catalog_definitions` 1380-1398 [3]
- `_build_layer2_and_layer3` 1400-1491 [4]
- `_add_char_mapping` 1493-1508 [4]
- `_resolve_base_unit` 1510-1584 [4]
  - `_add_record` 1538-1541 [4]
- `_split_composite_query` 1586-1615 [4]
- `_build_glossary_hints` 1617-1630 [4]
- `resolve` 1632-1899 [4]
  - `_add_non_subsumed` 1812-1818 [4]
