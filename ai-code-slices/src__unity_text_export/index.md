# `src/unity_text_export.py` — 1726L | 73.6 KB | `python_ast` (valid) | Base: `9a9b0fa` | sha256-lf:50f494a61837
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `export_unity_bundle_texts` [2-3]

## Context
- **Imports:** `__future__`, `csv`, `gc`, `hashlib`, `json`, `os`, `stat`, `struct`, `tempfile`, `collections`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.`, `.asset_bundle`, `.bundle_content_index`, `.cdb_full_extract`, `.coneshell_v3`, `.monobehaviour_extractors`, `.story_deserializer`, `.translation_export`, `.typetree_provider`, `.unity_text`
- **Classes (6):**
  - `UnityExportLimits` L96-122 [1]
  - `_InputBudgetExceeded(Exception)` L125-126 [1]
  - `_ExportWriterError(Exception)` L129-130 [1]
  - `_PromotionRollbackError(Exception)` L133-139 [1]
  - `_BundleDiscoveryResult` L142-150 [1]
  - `_StreamingExportWriters` L343-438 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-598.py.txt`](01_L1-598.py.txt) | 1-598 | 21.1 | module: `__post_init__`..`_discover_unity_bundles` (15) |
| 2 | [`02_L599-1165.py.txt`](02_L599-1165.py.txt) | 599-1165 | 25.6 | module: `_requested_formats`..`export_unity_bundle_texts` (2) |
| 3 | [`03_L1166-1726.py.txt`](03_L1166-1726.py.txt) | 1166-1726 | 26.9 | def export_unity_bundle_texts: `format_unity_export_summary` |

## Symbols

### `module`
- `_value` 153-156 [1]
- `_canonical_entry_id` 159-178 [1]
- `_check_non_unity_extension` 181-191 [1]
- `_sniff_forbidden_magic` 194-213 [1]
- `_hash_bundle_file` 216-235 [1]
- `_create_stage_file` 238-246 [1]
- `_promote_staged_outputs` 249-340 [1]
- `_discover_unity_bundles` 441-596 [1]
  - `_note_skip` 464-467 [1]
- `_requested_formats` 599-607 [2]
- `export_unity_bundle_texts` 610-1673 [2-3]
  - `_base_failed_report` 647-703 [2]
  - `_emit_row` 838-906 [2]
  - `_next_occurrence` 950-954 [2]
- `format_unity_export_summary` 1676-1716 [3]

### `class UnityExportLimits` (96-122) [1]
- `__post_init__` 109-122 [1]

### `class _InputBudgetExceeded` (125-126) [1]

### `class _ExportWriterError` (129-130) [1]

### `class _PromotionRollbackError` (133-139) [1]
- `__init__` 136-139 [1]

### `class _BundleDiscoveryResult` (142-150) [1]

### `class _StreamingExportWriters` (343-438) [1]
- `__init__` 346-353 [1]
- `open` 355-380 [1]
- `write_entry` 382-410 [1]
- `finalize_staged` 412-426 [1]
- `abort` 428-438 [1]
