# `src/unity_text_export.py` — 1761L | 75.7 KB | `python_ast` (valid) | Base: `ed9ac07` | sha256-lf:7e9674472c61
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `export_unity_bundle_texts` [2-3]

## Context
- **Imports:** `__future__`, `csv`, `gc`, `hashlib`, `json`, `os`, `stat`, `tempfile`, `collections`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.`, `.asset_bundle`, `.bundle_content_index`, `.cdb_full_extract`, `.coneshell_v3`, `.monobehaviour_extractors`, `.story_deserializer`, `.translation_export`, `.typetree_provider`, `.unity_text`
- **Classes (6):**
  - `UnityExportLimits` L101-127 [1]
  - `_InputBudgetExceeded(Exception)` L130-131 [1]
  - `_ExportWriterError(Exception)` L134-135 [1]
  - `_PromotionRollbackError(Exception)` L138-144 [1]
  - `_BundleDiscoveryResult` L147-155 [1]
  - `_StreamingExportWriters` L326-421 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-581.py.txt`](01_L1-581.py.txt) | 1-581 | 20.4 | module: `__post_init__`..`_discover_unity_bundles` (14) |
| 2 | [`02_L582-1165.py.txt`](02_L582-1165.py.txt) | 582-1165 | 26.5 | module: `_requested_formats`..`export_unity_bundle_texts` (2) |
| 3 | [`03_L1166-1761.py.txt`](03_L1166-1761.py.txt) | 1166-1761 | 28.8 | def export_unity_bundle_texts: `format_unity_export_summary` |

## Symbols

### `module`
- `_value` 158-161 [1]
- `_canonical_entry_id` 164-183 [1]
- `_check_non_unity_extension` 186-196 [1]
- `_hash_bundle_file` 199-218 [1]
- `_create_stage_file` 221-229 [1]
- `_promote_staged_outputs` 232-323 [1]
- `_discover_unity_bundles` 424-579 [1]
  - `_note_skip` 447-450 [1]
- `_requested_formats` 582-590 [2]
- `export_unity_bundle_texts` 593-1708 [2-3]
  - `_base_failed_report` 630-687 [2]
  - `_emit_row` 823-891 [2]
  - `_next_occurrence` 935-939 [2]
- `format_unity_export_summary` 1711-1751 [3]

### `class UnityExportLimits` (101-127) [1]
- `__post_init__` 114-127 [1]

### `class _InputBudgetExceeded` (130-131) [1]

### `class _ExportWriterError` (134-135) [1]

### `class _PromotionRollbackError` (138-144) [1]
- `__init__` 141-144 [1]

### `class _BundleDiscoveryResult` (147-155) [1]

### `class _StreamingExportWriters` (326-421) [1]
- `__init__` 329-336 [1]
- `open` 338-363 [1]
- `write_entry` 365-393 [1]
- `finalize_staged` 395-409 [1]
- `abort` 411-421 [1]
