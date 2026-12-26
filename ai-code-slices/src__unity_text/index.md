# `src/unity_text.py` — 780L | 26.2 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:197e1512069a
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `inspect`, `json`, `threading`, `collections`, `dataclasses`, `typing`, `.asset_inventory`, `.translation_export`
- **Classes (3):**
  - `TextExtractionBounds` L26-33 [1]
  - `TextExtractionResult` L51-61 [1]
  - `TypeTreeAlignmentError(ValueError)` L303-304 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-398.py.txt`](01_L1-398.py.txt) | 1-398 | 12.8 | module: `bounded_field_path`..`_generated_tree_has_monobehaviour_header` (12) |
| 2 | [`02_L399-780.py.txt`](02_L399-780.py.txt) | 399-780 | 13.4 | module: `resolve_generated_monobehaviour_nodes`..`read_monoscript_metadata` (9) |

## Symbols

### `module`
- `bounded_field_path` 64-72 [1]
- `extract_japanese_text_fields_detailed` 75-178 [1]
  - `visit` 112-168 [1]
- `extract_japanese_text_fields` 181-204 [1]
- `decode_text_asset_payload` 207-225 [1]
- `safe_parse_json_text` 228-252 [1]
- `extract_text_asset_fields_detailed` 255-287 [1]
- `extract_text_asset_fields` 290-300 [1]
- `_node_name` 307-316 [1]
- `_node_level` 319-333 [1]
- `_extract_child_nodes` 336-343 [1]
- `_is_generic_monobehaviour_header_node` 346-372 [1]
- `_generated_tree_has_monobehaviour_header` 375-396 [1]
- `resolve_generated_monobehaviour_nodes` 399-433 [2]
- `has_game_specific_typetree` 436-463 [2]
- `read_monobehaviour_header_safe` 466-490 [2]
- `_extract_pptr_pair` 493-511 [2]
- `_validate_generated_header_alignment` 514-582 [2]
- `_get_reader_capabilities` 589-626 [2]
- `_read_typetree_with_optional_nodes` 629-664 [2]
- `read_monobehaviour_typetree_checked` 667-716 [2]
- `read_monoscript_metadata` 719-756 [2]

### `class TextExtractionBounds` (26-33) [1]

### `class TextExtractionResult` (51-61) [1]

### `class TypeTreeAlignmentError` (303-304) [1]
