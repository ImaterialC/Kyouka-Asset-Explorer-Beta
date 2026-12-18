# `src/typetree_provider.py` — 1307L | 48.6 KB | `python_ast` (valid) | Base: `4235823` | sha256-lf:0318db26371d
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `importlib`, `json`, `os`, `stat`, `threading`, `collections`, `dataclasses`, `pathlib`, `typing`, `.config`; 6 deferred
- **Classes (4):**
  - `TypeTreeProviderError(ValueError)` L66-67 [1]
  - `JsonTypeTreeGenerator` L479-512 [2]
  - `DummyDllTypeTreeGeneratorAdapter` L515-562 [2]
  - `TypeTreeProvider` L601-794 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-412.py.txt`](01_L1-412.py.txt) | 1-412 | 14.6 | module: `clear_typetree_caches`..`_extract_def_fields` (9) |
| 2 | [`02_L413-883.py.txt`](02_L413-883.py.txt) | 413-883 | 18.2 | module: `_parse_json_typetree_payload`..`_discover_provider_files` (11) |
| 3 | [`03_L884-1307.py.txt`](03_L884-1307.py.txt) | 884-1307 | 15.8 | module: `_compute_fingerprint`..`resolve_typetree_fingerprint` (4) |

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
- `_parse_json_typetree_payload` 413-476 [2]
- `_cache_put` 565-575 [2]
- `_stat_stamps_for_paths` 578-598 [2]
- `_discover_provider_files` 800-881 [2]
- `_compute_fingerprint` 884-904 [3]
- `preflight_typetree_path` 907-1004 [3]
- `load_typetree_provider` 1007-1271 [3]
- `resolve_typetree_fingerprint` 1274-1283 [3]

### `class TypeTreeProviderError` (66-67) [1]

### `class JsonTypeTreeGenerator` (479-512) [2]
- `__init__` 482-485 [2]
- `get_nodes_up` 487-512 [2]

### `class DummyDllTypeTreeGeneratorAdapter` (515-562) [2]
- `__init__` 518-527 [2]
- `get_nodes_up` 529-562 [2]

### `class TypeTreeProvider` (601-794) [2]
- `_create_generator_with_warnings` 620-730 [2]
- `create_generator` 732-735 [2]
- `attach_to_environment` 737-794 [2]
