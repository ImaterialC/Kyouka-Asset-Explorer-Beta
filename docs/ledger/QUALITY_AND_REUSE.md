# Quality Gates, Test Map, and Reuse Boundaries

## Validation contract

- Treat current source and tests as authoritative; a ledger description is a map, not proof.
- Run focused tests for the touched subsystem before broader validation.
- Run the repository's full test suite and compile/import checks when practical.
- Validate the exact candidate commit on the supported CI platforms before merge.
- Do not describe synthetic fixtures as proof of compatibility with real game files.
- Preserve failure, cancellation, bounded-resource, and cross-platform cases in regression coverage.

## CI workflow

The repository's quality workflow is defined in `.github/workflows/quality.yml`. It validates on Windows and Ubuntu using Python 3.12. Consult the workflow file for the exact current commands and dependency setup; do not duplicate a stale command list here.

## Test ownership map

| Subsystem | Primary tests |
| :--- | :--- |
| CDN version and manifest parsing | `tests/test_version_finder.py`, `tests/test_manifest_integrity.py`, manifest-specific tests |
| Downloading and retry recovery | `tests/test_downloader.py`, `tests/test_download_reliability.py`, `tests/test_manifest_integrity.py` |
| Delta and saved presets | `tests/test_delta_update.py`, `tests/test_preset_store.py` |
| Master DB update and metadata | `tests/test_db_updater.py`, metadata/catalog tests |
| Unity inspection and extraction | `tests/test_bundle_content_filter.py`, Unity text/parser tests |
| Local Unity inventory and evidence | `tests/test_asset_inventory.py`, `tests/test_metadata_asset_links.py`, `tests/test_metadata_unity_links.py` |
| Story / CYSP conversion | `tests/test_story_deserializer.py`, `tests/test_cysp2skel.py` |
| GUI task delivery and settings | `tests/test_gui_settings_and_presets.py`, GUI event/control tests |
| Output path safety | `tests/test_path_safety.py` |
| Translation export | `tests/test_translation_export_formats.py` |

Use the source tree to confirm exact test filenames before running a targeted command. This table is a routing aid, not an exhaustive enumeration.

## Reuse and extraction boundaries

The code is organized around separable capabilities: manifest/download abstractions, schema-aware Master DB access, Unity object inspection, the local inventory, evidence correlation, and translation export. Reuse a subsystem only after tracing its source dependencies, data contracts, output-path assumptions, and tests. Do not copy a GUI-bound helper into a standalone tool without identifying and replacing its dependencies.

## Licensing

The repository source is MIT-licensed. Preserve the MIT notice when reusing substantial portions of repository code. Game files, third-party artwork, proprietary tools, and external converters have separate ownership/licensing terms.