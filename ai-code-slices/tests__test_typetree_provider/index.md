# `tests/test_typetree_provider.py` — 976L | 41.9 KB | `python_ast` (valid) | Base: `9a9b0fa` | sha256-lf:59755b20a837
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `importlib`, `io`, `json`, `os`, `sqlite3`, `sys`, `tempfile`, `tkinter`, `unittest`, `pathlib`, `types`, `src`; 1 deferred
- **Classes (4):**
  - `TypeTreeProviderTests(unittest.TestCase)` L69-385 [1]
  - `UnityTextAlignmentAndNodeCheckTests(unittest.TestCase)` L388-443 [1]
  - `CacheFreshnessAndMigrationTests(unittest.TestCase)` L446-663 [2]
  - `ConfigWorkerCliAndSettingsUiTests(unittest.TestCase)` L666-972 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-445.py.txt`](01_L1-445.py.txt) | 1-445 | 18.1 | module: `_sample_nodes`..`test_generated_monobehaviour_rejects_m_script_misalignment` (11) |
| 2 | [`02_L446-976.py.txt`](02_L446-976.py.txt) | 446-976 | 23.8 | module: `test_asset_inventory_v7_to_v8_single_transaction_migration_and_fingerprint`..`test_settings_ui_typetree_row_tooltips_save_clear_and_980x680_scaling_2` (8) |

## Symbols

### `module`
- `_sample_nodes` 58-66 [1]

### `class TypeTreeProviderTests` (69-385) [1]
- `test_empty_path_returns_disabled_provider_with_empty_fingerprint` 70-77 [1]
- `test_json_provider_loads_canonical_formats_and_normalizes_assembly` 79-110 [1]
- `test_json_provider_rejects_duplicate_definitions_and_invalid_nodes` 112-161 [1]
- `test_json_provider_enforces_caps_and_symlink_guards` 163-189 [1]
- `test_dummydll_unavailable_dependency_reports_truthfully_without_crashing` 191-223 [1]
- `test_dummydll_loads_non_recursive_dlls_via_per_file_load_dll` 225-278 [1]
  - cls `FakeTypeTreeGenerator` 237-247 [1]
    - `__init__` 238-239 [1]
    - `load_dll` 241-242 [1]
    - `get_nodes_up` 244-247 [1]
- `test_dummydll_digest_mutation_rejection_per_dll_isolation_case_lookup_and_reuse` 280-352 [1]
  - cls `SelectiveGenerator` 293-310 [1]
    - `__init__` 294-298 [1]
    - `load_dll` 300-303 [1]
    - `get_nodes_up` 305-310 [1]
- `test_preflight_typetree_path_does_zero_reads_and_zero_unitypy_imports` 354-385 [1]

### `class UnityTextAlignmentAndNodeCheckTests` (388-443) [1]
- `test_unitypy_typetreenode_m_children_generic_header_rejected` 389-413 [1]
- `test_generated_monobehaviour_rejects_m_script_misalignment` 415-443 [1]

### `class CacheFreshnessAndMigrationTests` (446-663) [2]
- `test_asset_inventory_v7_to_v8_single_transaction_migration_and_fingerprint` 447-598 [2]
- `test_bundle_content_index_v5_invalidation_and_fingerprint_scoping` 600-663 [2]

### `class ConfigWorkerCliAndSettingsUiTests` (666-972) [2]
- `test_config_sanitizes_and_persists_typetree_path` 667-680 [2]
- `test_inspect_worker_legacy_7_tuple_and_8_tuple_plus_pool_registration` 682-710 [2]
  - `fake_inspect` 685-687 [2]
- `test_cli_accepts_typetree_path_for_allowed_modes_and_rejects_others` 712-720 [2]
- `test_settings_save_clear_reset_and_explorer_preservation_headless` 722-824 [2]
  - cls `FakeVar` 738-746 [2]
    - `__init__` 739-740 [2]
    - `get` 742-743 [2]
    - `set` 745-746 [2]
- `test_dataminer_lazy_provider_gating_skips_typetree_when_all_or_media_only` 826-854 [2]
- `test_settings_ui_typetree_row_tooltips_save_clear_and_980x680_scaling_2` 856-972 [2]
