# `src/asset_bundle.py` — 843L | 37.2 KB | `python_ast` (valid) | Base: `7f87084` | sha256-lf:f3d83af644dd
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AssetBundle` [1-2]

## Context
- **Imports:** `__future__`, `contextlib`, `json`, `threading`, `pathlib`, `typing`, `.abc`, `.asset_inventory`, `.bundle_content_index`, `.config`, `.derivative_layout`, `.files`, `.monobehaviour_extractors`, `.path_safety`, `.process_control`, `.story_deserializer`, `.typetree_provider`, `.unity_text`; 1 deferred
- **Classes (2):**
  - `BundleInspectionLimitError(RuntimeError)` L45-46 [1]
  - `AssetBundle(AbstractManifestFile, FileContainer[BundleFile])` L78-843 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-229.py.txt`](01_L1-229.py.txt) | 1-229 | 7.8 | module: `_get_unitypy`..`_read` (13) |
| 2 | [`02_L230-843.py.txt`](02_L230-843.py.txt) | 230-843 | 29.4 | AssetBundle: `inspect_bundle_details`..`extract_matching` (3) |

## Symbols

### `module`
- `_get_unitypy` 54-75 [1]

### `class BundleInspectionLimitError` (45-46) [1]

### `class AssetBundle` (78-843) [1-2]
- `__init__` 79-97 [1]
- `from_local` 99-106 [1]
- prop `base_dir` 108-110 [1]
- prop `raw_path` 112-114 [1]
- prop `original_name` 116-121 [1]
- prop `name` 123-126 [1]
- prop `path` 128-143 [1]
- prop `url` 145-148 [1]
- prop `files` 150-154 [1]
- `release` 156-158 [1]
- `_collect_bundle_files_from_env` 160-201 [1]
- `_read` 203-228 [1]
- `inspect_bundle_details` 230-671 [2]
- `inspect_content` 673-676 [2]
- `extract_matching` 678-843 [2]

## Warnings
- Part 2 keeps a complete structural span at 614 lines (14 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
