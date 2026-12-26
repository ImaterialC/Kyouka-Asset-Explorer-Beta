# `src/coneshell_v3.py` — 1237L | 55.7 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:c279384e0137
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `argparse`, `hashlib`, `json`, `os`, `re`, `sqlite3`, `stat`, `struct`, `sys`, `tempfile`, `dataclasses`, `pathlib`, `typing`, `.path_safety`, `path_safety`; 4 deferred
- **Classes (4):**
  - `ReadLimits` L85-109 [1]
  - `CdbError(Exception)` L112-116 [1]
  - `V3Header` L119-135 [1]
  - `_ArgumentParser(argparse.ArgumentParser)` L1178-1181 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-415.py.txt`](01_L1-415.py.txt) | 1-415 | 15.6 | module: `_load_cryptography_crypto`..`lz4_block_decode_bounded` (12) |
| 2 | [`02_L416-826.py.txt`](02_L416-826.py.txt) | 416-826 | 19.2 | module: `decode_v3_payload`..`_write_json_atomic` (16) |
| 3 | [`03_L827-1237.py.txt`](03_L827-1237.py.txt) | 827-1237 | 20.9 | module: `_fail`..`main` (5) |

## Symbols

### `module`
- `_load_cryptography_crypto` 58-80 [1]
- `_rotr32` 138-143 [1]
- `_pcg_loop` 146-159 [1]
- `derive_v3_aes_key` 162-194 [1]
- `parse_v3_header` 197-245 [1]
- `_read_certificate_material` 248-264 [1]
- `derive_v3_public_key_pem` 267-290 [1]
- `verify_v3_rsa_signature` 293-329 [1]
- `decrypt_v3_aes_gcm` 332-346 [1]
- `lz4_block_decode_bounded` 349-413 [1]
  - `read_extended_length` 359-373 [1]
- `decode_v3_payload` 416-471 [2]
- `_is_reparse_or_symlink` 474-483 [2]
- `_reject_link_components` 486-492 [2]
- `_canonical` 495-497 [2]
- `_paths_alias` 500-506 [2]
- `_validate_input_file` 509-550 [2]
- `_validate_output_target` 553-572 [2]
- `_ensure_distinct_paths` 575-580 [2]
- `_sqlite_uri` 583-584 [2]
- `_same_file_snapshot` 587-594 [2]
- `validate_obfuscated_sqlite` 597-708 [2]
  - `_bounded_progress` 629-632 [2]
- `_hash_expected` 711-717 [2]
- `_hash_staged_file` 720-754 [2]
- `_atomic_temp_file` 757-770 [2]
- `_atomic_promote` 773-814 [2]
- `_write_json_atomic` 817-824 [2]
- `_fail` 827-833 [3]
- `inspect_cdb_v3` 836-1175 [3]
  - `_check_existing_sqlite_match` 1069-1092 [3]
- `build_argument_parser` 1184-1203 [3]
- `main` 1206-1233 [3]

### `class ReadLimits` (85-109) [1]
- `__post_init__` 96-109 [1]

### `class CdbError` (112-116) [1]
- `__init__` 113-116 [1]

### `class V3Header` (119-135) [1]

### `class _ArgumentParser` (1178-1181) [3]
- `error` 1179-1181 [3]
