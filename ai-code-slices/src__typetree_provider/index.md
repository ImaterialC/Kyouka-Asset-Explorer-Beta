# `src/typetree_provider.py` — 1324L | 49.4 KB | `python_ast` (valid) | Base: `3100820` | sha256-lf:cb7496b3dc6d
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `importlib`, `json`, `os`, `stat`, `threading`, `collections`, `dataclasses`, `pathlib`, `typing`, `.config`; 6 deferred
- **Classes (4):**
  - `TypeTreeProviderError(ValueError)` L66-67 [1]
  - `JsonTypeTreeGenerator` L479-512 [2]
  - `DummyDllTypeTreeGeneratorAdapter` L515-562 [2]
  - `TypeTreeProvider` L612-806 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-478.py.txt`](01_L1-478.py.txt) | 1-478 | 17.2 | module: `clear_typetree_caches`..`_parse_json_typetree_payload` (10) |
| 2 | [`02_L479-895.py.txt`](02_L479-895.py.txt) | 479-895 | 16.1 | module: `__init__`..`_discover_provider_files` (11) |
| 3 | [`03_L896-1324.py.txt`](03_L896-1324.py.txt) | 896-1324 | 16.1 | module: `_compute_fingerprint`..`resolve_typetree_fingerprint` (4) |

## Symbols

### `module`
- `clear_typetree_caches` 51-55 [1]
- `_is_reparse_or_symlink` 70-78 [1]
- `_reject_link_components` 81-89 [1]
- `_normalize_assembly_key` 92-98 [1]
- `resolve_env_unity_version` 101-177 [1]
  - `_valid_ver` 109-113 [1]
  - `_walk_files` 132-155 [1]
- `_detect_unitypy_capabilities` 180-255 [1]
- `_hash_and_read_bounded_file` 258-311 [1]
- `_validate_and_normalize_nodes` 314-393 [1]
- `_extract_def_fields` 396-410 [1]
- `_parse_json_typetree_payload` 413-476 [1]
- `_cache_put` 565-575 [2]
- `_digests_match` 578-586 [2]
- `_stat_stamps_for_paths` 589-609 [2]
- `_discover_provider_files` 812-893 [2]
- `_compute_fingerprint` 896-916 [3]
- `preflight_typetree_path` 919-1016 [3]
- `load_typetree_provider` 1019-1288 [3]
- `resolve_typetree_fingerprint` 1291-1300 [3]

### `class TypeTreeProviderError` (66-67) [1]

### `class JsonTypeTreeGenerator` (479-512) [2]
- `__init__` 482-485 [2]
- `get_nodes_up` 487-512 [2]

### `class DummyDllTypeTreeGeneratorAdapter` (515-562) [2]
- `__init__` 518-527 [2]
- `get_nodes_up` 529-562 [2]

### `class TypeTreeProvider` (612-806) [2]
- `_create_generator_with_warnings` 631-742 [2]
- `create_generator` 744-747 [2]
- `attach_to_environment` 749-806 [2]
