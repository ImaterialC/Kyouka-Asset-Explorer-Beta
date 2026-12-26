# `tests/test_typetree_provider.py` — 993L | 42.8 KB | `python_ast` (valid) | Base: `ed9ac07` | sha256-lf:bf51f3c39c19
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `importlib`, `io`, `json`, `os`, `sqlite3`, `sys`, `tempfile`, `tkinter`, `unittest`, `pathlib`, `types`, `src`; 1 deferred
- **Classes (4):**
  - `TypeTreeProviderTests(unittest.TestCase)` L69-402 [1]
  - `UnityTextAlignmentAndNodeCheckTests(unittest.TestCase)` L405-460 [1]
  - `CacheFreshnessAndMigrationTests(unittest.TestCase)` L463-680 [2]
  - `ConfigWorkerCliAndSettingsUiTests(unittest.TestCase)` L683-989 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-462.py.txt`](01_L1-462.py.txt) | 1-462 | 19.1 | module: `_sample_nodes`..`test_generated_monobehaviour_rejects_m_script_misalignment` (12) |
| 2 | [`02_L463-993.py.txt`](02_L463-993.py.txt) | 463-993 | 23.8 | module: `test_asset_inventory_v7_to_v8_single_transaction_migration_and_fingerprint`..`test_settings_ui_typetree_row_tooltips_save_clear_and_980x680_scaling_2` (8) |

## Symbols

### `module`
- `_sample_nodes` 58-66 [1]

### `class TypeTreeProviderTests` (69-402) [1]
- `test_empty_path_returns_disabled_provider_with_empty_fingerprint` 70-77 [1]
- `test_json_provider_loads_canonical_formats_and_normalizes_assembly` 79-110 [1]
- `test_same_stamp_provider_rewrite_refreshes_definitions` 112-127 [1]
- `test_json_provider_rejects_duplicate_definitions_and_invalid_nodes` 129-178 [1]
- `test_json_provider_enforces_caps_and_symlink_guards` 180-206 [1]
- `test_dummydll_unavailable_dependency_reports_truthfully_without_crashing` 208-240 [1]
- `test_dummydll_loads_non_recursive_dlls_via_per_file_load_dll` 242-295 [1]
  - cls `FakeTypeTreeGenerator` 254-264 [1]
    - `__init__` 255-256 [1]
    - `load_dll` 258-259 [1]
    - `get_nodes_up` 261-264 [1]
- `test_dummydll_digest_mutation_rejection_per_dll_isolation_case_lookup_and_reuse` 297-369 [1]
  - cls `SelectiveGenerator` 310-327 [1]
    - `__init__` 311-315 [1]
    - `load_dll` 317-320 [1]
    - `get_nodes_up` 322-327 [1]
- `test_preflight_typetree_path_does_zero_reads_and_zero_unitypy_imports` 371-402 [1]

### `class UnityTextAlignmentAndNodeCheckTests` (405-460) [1]
- `test_unitypy_typetreenode_m_children_generic_header_rejected` 406-430 [1]
- `test_generated_monobehaviour_rejects_m_script_misalignment` 432-460 [1]

### `class CacheFreshnessAndMigrationTests` (463-680) [2]
- `test_asset_inventory_v7_to_v8_single_transaction_migration_and_fingerprint` 464-615 [2]
- `test_bundle_content_index_v5_invalidation_and_fingerprint_scoping` 617-680 [2]

### `class ConfigWorkerCliAndSettingsUiTests` (683-989) [2]
- `test_config_sanitizes_and_persists_typetree_path` 684-697 [2]
- `test_inspect_worker_legacy_7_tuple_and_8_tuple_plus_pool_registration` 699-727 [2]
  - `fake_inspect` 702-704 [2]
- `test_cli_accepts_typetree_path_for_allowed_modes_and_rejects_others` 729-737 [2]
- `test_settings_save_clear_reset_and_explorer_preservation_headless` 739-841 [2]
  - cls `FakeVar` 755-763 [2]
    - `__init__` 756-757 [2]
    - `get` 759-760 [2]
    - `set` 762-763 [2]
- `test_dataminer_lazy_provider_gating_skips_typetree_when_all_or_media_only` 843-871 [2]
- `test_settings_ui_typetree_row_tooltips_save_clear_and_980x680_scaling_2` 873-989 [2]
