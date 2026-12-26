# `src/asset_bundle.py` — 885L | 38.9 KB | `python_ast` (valid) | Base: `ed9ac07` | sha256-lf:ab2b8e2824a4
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AssetBundle` [1-2]

## Context
- **Imports:** `__future__`, `contextlib`, `threading`, `pathlib`, `typing`, `.abc`, `.asset_inventory`, `.bundle_content_index`, `.coneshell_v3`, `.config`, `.derivative_layout`, `.files`, `.monobehaviour_extractors`, `.path_safety`, `.process_control`, `.story_deserializer`, `.typetree_provider`, `.unity_text`; 1 deferred
- **Classes (2):**
  - `BundleInspectionLimitError(RuntimeError)` L86-87 [1]
  - `AssetBundle(AbstractManifestFile, FileContainer[BundleFile])` L119-885 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-272.py.txt`](01_L1-272.py.txt) | 1-272 | 9.5 | module: `_sniff_forbidden_magic`..`_read` (15) |
| 2 | [`02_L273-885.py.txt`](02_L273-885.py.txt) | 273-885 | 29.3 | AssetBundle: `inspect_bundle_details`..`extract_matching` (3) |

## Symbols

### `module`
- `_sniff_forbidden_magic` 51-70 [1]
- `_validate_unity_bundle_input` 73-83 [1]
- `_get_unitypy` 95-116 [1]

### `class BundleInspectionLimitError` (86-87) [1]

### `class AssetBundle` (119-885) [1-2]
- `__init__` 120-138 [1]
- `from_local` 140-148 [1]
- prop `base_dir` 150-152 [1]
- prop `raw_path` 154-156 [1]
- prop `original_name` 158-163 [1]
- prop `name` 165-168 [1]
- prop `path` 170-185 [1]
- prop `url` 187-190 [1]
- prop `files` 192-196 [1]
- `release` 198-200 [1]
- `_collect_bundle_files_from_env` 202-243 [1]
- `_read` 245-271 [1]
- `inspect_bundle_details` 273-712 [2]
- `inspect_content` 714-717 [2]
- `extract_matching` 719-885 [2]

## Warnings
- Part 2 keeps a complete structural span at 613 lines (13 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
