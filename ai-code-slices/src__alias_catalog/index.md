# `src/alias_catalog.py` — 1921L | 76.0 KB | `python_ast` (valid) | Base: `ed9ac07` | sha256-lf:be74fff5733a
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AliasCatalog` [3-4]

## Context
- **Imports:** `__future__`, `errno`, `hashlib`, `json`, `os`, `re`, `sqlite3`, `stat`, `threading`, `time`, `unicodedata`, `contextlib`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.config`, `.glossary`, `.mdb`, `.path_safety`; 3 deferred
- **Classes (6):**
  - `AliasStoreError(ValueError)` L259-260 [1]
  - `UnitAliasRecord` L263-270 [1]
  - `AliasUnitCandidate` L273-281 [1]
  - `FeatureAliasSpec` L284-294 [1]
  - `AliasResolution` L297-339 [1]
  - `AliasCatalog` L1122-1897 [3-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-467.py.txt`](01_L1-467.py.txt) | 1-467 | 16.8 | module: `has_expansion`..`_is_pure_kana` (10) |
| 2 | [`02_L468-923.py.txt`](02_L468-923.py.txt) | 468-923 | 18.0 | module: `_strip_variant_suffix`..`_coerce_unit_record` (19) |
| 3 | [`03_L924-1397.py.txt`](03_L924-1397.py.txt) | 924-1397 | 18.5 | module: `load_units_from_mdb`..`_load_catalog_definitions` (19) |
| 4 | [`04_L1398-1921.py.txt`](04_L1398-1921.py.txt) | 1398-1921 | 22.8 | AliasCatalog: `_build_layer2_and_layer3`..`resolve` (6) |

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
- `_sqlite_ro_uri` 488-489 [2]
- `_default_user_aliases_path` 492-493 [2]
- `_user_alias_transaction_lock` 496-551 [2]
- `_normalize_str_list` 554-569 [2]
- `_normalize_positive_int_list` 575-588 [2]
- `_normalize_event_slug_list` 591-611 [2]
- `_validate_events_mapping` 614-650 [2]
- `_validate_catalog_payload` 653-721 [2]
- `_read_user_aliases_with_status` 724-747 [2]
- `load_user_aliases` 750-762 [2]
- `ensure_user_aliases_template` 765-785 [2]
- `_backup_corrupt_user_file` 788-795 [2]
- `_write_json_atomic` 798-808 [2]
- `save_user_alias_character` 811-853 [2]
- `delete_user_alias_character` 856-881 [2]
- `_coerce_unit_record` 884-921 [2]
- `load_units_from_mdb` 924-960 [3]
- `_detect_obfuscated_kana_column` 963-993 [3]
- `load_units_from_sqlite` 996-1119 [3]
  - `_progress` 1015-1018 [3]

### `class AliasStoreError` (259-260) [1]

### `class UnitAliasRecord` (263-270) [1]

### `class AliasUnitCandidate` (273-281) [1]

### `class FeatureAliasSpec` (284-294) [1]

### `class AliasResolution` (297-339) [1]
- prop `has_expansion` 318-324 [1]
- `to_dict` 326-339 [1]

### `class AliasCatalog` (1122-1897) [3-4]
- `__init__` 1125-1162 [3]
- prop `warnings` 1164-1166 [3]
- prop `packaged_payload` 1168-1170 [3]
- prop `user_payload` 1172-1174 [3]
- prop `user_warning` 1176-1178 [3]
- prop `feature_specs` 1180-1185 [3]
- `is_feature_phrase` 1187-1188 [3]
- `has_character_mapping` 1190-1201 [3]
- `enumerate_character_variants` 1203-1269 [3]
  - `_add_direct` 1226-1229 [3]
- `resolve_character_only` 1271-1273 [3]
- `from_mdb` 1275-1287 [3]
- `from_sqlite` 1289-1302 [3]
- `refresh_units` 1304-1306 [3]
- `_ensure_units_loaded` 1308-1318 [3]
- `_index_units` 1320-1376 [3]
- `_load_catalog_definitions` 1378-1396 [3]
- `_build_layer2_and_layer3` 1398-1489 [4]
- `_add_char_mapping` 1491-1506 [4]
- `_resolve_base_unit` 1508-1582 [4]
  - `_add_record` 1536-1539 [4]
- `_split_composite_query` 1584-1613 [4]
- `_build_glossary_hints` 1615-1628 [4]
- `resolve` 1630-1897 [4]
  - `_add_non_subsumed` 1810-1816 [4]
