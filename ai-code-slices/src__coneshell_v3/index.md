# `src/coneshell_v3.py` — 1203L | 53.6 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:e7f56deb1504
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `argparse`, `hashlib`, `json`, `os`, `re`, `sqlite3`, `stat`, `struct`, `sys`, `tempfile`, `dataclasses`, `pathlib`, `typing`; 4 deferred
- **Classes (4):**
  - `ReadLimits` L80-104 [1]
  - `CdbError(Exception)` L107-111 [1]
  - `V3Header` L114-130 [1]
  - `_ArgumentParser(argparse.ArgumentParser)` L1144-1147 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-410.py.txt`](01_L1-410.py.txt) | 1-410 | 15.4 | module: `_load_cryptography_crypto`..`lz4_block_decode_bounded` (12) |
| 2 | [`02_L411-801.py.txt`](02_L411-801.py.txt) | 411-801 | 17.9 | module: `decode_v3_payload`..`_write_json_atomic` (15) |
| 3 | [`03_L802-1203.py.txt`](03_L802-1203.py.txt) | 802-1203 | 20.2 | module: `_fail`..`main` (5) |

## Symbols

### `module`
- `_load_cryptography_crypto` 53-75 [1]
- `_rotr32` 133-138 [1]
- `_pcg_loop` 141-154 [1]
- `derive_v3_aes_key` 157-189 [1]
- `parse_v3_header` 192-240 [1]
- `_read_certificate_material` 243-259 [1]
- `derive_v3_public_key_pem` 262-285 [1]
- `verify_v3_rsa_signature` 288-324 [1]
- `decrypt_v3_aes_gcm` 327-341 [1]
- `lz4_block_decode_bounded` 344-408 [1]
  - `read_extended_length` 354-368 [1]
- `decode_v3_payload` 411-466 [2]
- `_is_reparse_or_symlink` 469-478 [2]
- `_reject_link_components` 481-487 [2]
- `_canonical` 490-492 [2]
- `_paths_alias` 495-501 [2]
- `_validate_input_file` 504-545 [2]
- `_validate_output_target` 548-567 [2]
- `_ensure_distinct_paths` 570-575 [2]
- `_sqlite_uri` 578-580 [2]
- `validate_obfuscated_sqlite` 583-672 [2]
  - `_bounded_progress` 595-598 [2]
- `_hash_expected` 675-681 [2]
- `_hash_staged_file` 684-718 [2]
- `_atomic_temp_file` 721-734 [2]
- `_atomic_promote` 737-789 [2]
- `_write_json_atomic` 792-799 [2]
- `_fail` 802-808 [3]
- `inspect_cdb_v3` 811-1141 [3]
  - `_check_existing_sqlite_match` 1035-1058 [3]
- `build_argument_parser` 1150-1169 [3]
- `main` 1172-1199 [3]

### `class ReadLimits` (80-104) [1]
- `__post_init__` 91-104 [1]

### `class CdbError` (107-111) [1]
- `__init__` 108-111 [1]

### `class V3Header` (114-130) [1]

### `class _ArgumentParser` (1144-1147) [3]
- `error` 1145-1147 [3]
