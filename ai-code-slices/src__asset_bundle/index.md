# `src/asset_bundle.py` — 667L | 28.3 KB | `python_ast` (valid) | Base: `14d6e0b` | sha256-lf:620b4735667c
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AssetBundle` [1-2]

## Context
- **Imports:** `__future__`, `contextlib`, `threading`, `pathlib`, `typing`, `.abc`, `.asset_inventory`, `.bundle_content_index`, `.config`, `.derivative_layout`, `.files`, `.monobehaviour_extractors`, `.path_safety`, `.process_control`, `.story_deserializer`, `.unity_text`; 1 deferred
- **Classes (2):**
  - `BundleInspectionLimitError(RuntimeError)` L35-36 [1]
  - `AssetBundle(AbstractManifestFile, FileContainer[BundleFile])` L68-667 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-219.py.txt`](01_L1-219.py.txt) | 1-219 | 7.5 | module: `_get_unitypy`..`_read` (13) |
| 2 | [`02_L220-667.py.txt`](02_L220-667.py.txt) | 220-667 | 20.8 | AssetBundle: `inspect_bundle_details`..`extract_matching` (3) |

## Symbols

### `module`
- `_get_unitypy` 44-65 [1]

### `class BundleInspectionLimitError` (35-36) [1]

### `class AssetBundle` (68-667) [1-2]
- `__init__` 69-87 [1]
- `from_local` 89-96 [1]
- prop `base_dir` 98-100 [1]
- prop `raw_path` 102-104 [1]
- prop `original_name` 106-111 [1]
- prop `name` 113-116 [1]
- prop `path` 118-133 [1]
- prop `url` 135-138 [1]
- prop `files` 140-144 [1]
- `release` 146-148 [1]
- `_collect_bundle_files_from_env` 150-191 [1]
- `_read` 193-218 [1]
- `inspect_bundle_details` 220-520 [2]
- `inspect_content` 522-525 [2]
- `extract_matching` 527-667 [2]
