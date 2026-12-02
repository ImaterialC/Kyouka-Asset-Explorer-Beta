# Kyouka Asset Explorer — Implementation Status

**Status snapshot:** capability matrix for the current repository state  
**Rule:** This file is a concise status index. Verify the cited source and tests before changing or making a stronger claim.

## 1. Capability matrix

| Capability | Status | What exists now | Boundary / evidence pointer |
| :--- | :--- | :--- | :--- |
| CDN TruthVersion and manifest discovery | **Implemented** | Detect/pin a TruthVersion and load asset, sound, and movie manifests. | `src/version_finder.py`, `src/manifests/`; see Ledger Sections 3 and 5. |
| Safe raw downloads | **Implemented** | Bounded parallel downloads, thread-local sessions, retry/cancel, expected-size checks, AssetBundle content-MD5 verification, temporary files, atomic replacement. | `src/downloader.py`, `src/abc/abstract_manifest_file.py`; Ledger Section 5; `tests/test_manifest_integrity.py`. |
| Download vs conversion failure recovery | **Implemented** | Distinct persistent failure stages and stage-aware retry; raw downloads are retained if conversion fails. | `src/dataminer.py`; Ledger Section 5; `tests/test_download_reliability.py`. |
| Asset manifest content-MD5 verification | **Implemented** | Field 2 is retained as `AssetBundle.content_md5`; field 3 remains the CDN pool URL token in `AssetBundle.hash`. Downloads verify both size and MD5, and normal Skip rechecks cached bytes before reuse. Skip Any remains an explicit integrity bypass for existing non-empty files. | `src/manifests/manifest.py`, `src/asset_bundle.py`, `src/abc/abstract_manifest_file.py`, `src/downloader.py`; `tests/test_manifest_integrity.py`. Keep the pool token and byte-level digest distinct. |
| Built-in Quick Target Presets and CDN Path filtering | **PR #38 implemented in main; follow-ups in PR #39 / #40 candidates** | PR #39 adds manifest-aware handoff, original media paths, inspect paging, and combined sound roots. PR #40 corrects Delta to use original audio/video CDN identity and adds output-path containment. Both follow-ups remain unmerged; PR #39 CI passed on Ubuntu/Windows, while Windows GUI acceptance remains open. | `src/preset_resolver.py`, `src/files/file_container.py`, `src/dataminer.py`, `src/gui.py`; Ledger Section 26. |
| Delta Update | **Implemented; real-world completeness remains bounded** | Main compares manifest identity/hash/size and curated Master DB row changes; preserves pending queues and exports translation deltas. PR #39 adds selectable per-target review; PR #40 corrects sound/movie CDN identity to use preserved original manifest paths. These follow-ups are not merged. | `src/delta_update.py`; Ledger Section 18; PR #26. Respect the per-table row cap and baseline caveats. |
| Parallel TruthVersion probe HTTP sessions | **Implemented in PR #40 candidate; CI pending** | Each worker thread now owns its own requests.Session for parallel manifest probes; sessions are closed after the ThreadPoolExecutor exits. | `src/version_finder.py`; `tests/test_version_finder.py`; Ledger Section 28. |
| CDN / Unity output path containment | **Implemented in PR #40 candidate; CI and Windows GUI acceptance pending** | Manifest-backed file paths and Unity container-derived extraction paths reject absolute paths, drive-qualified paths, parent traversal, and resolved symlink escapes outside the chosen output folder. Explicit local-file converter inputs remain unrestricted. | `src/path_safety.py`, `src/asset_bundle.py`, `src/files/`; `tests/test_path_safety.py`; Ledger Section 28. |
| User-saved download/Delta recipes | **Implemented** | Saves and replays bounded download filter options or Delta scope/media choices. | `src/preset_store.py`; `tests/test_preset_store.py`; Ledger Section 18. |
| CPU-aware multi-process conversion/parsing | **Implemented with an application ceiling** | CPU affinity-aware worker default and separate process pool from network download threads. | `src/config.py`; `tests/test_worker_policy.py`; Ledger Section 18.6. |
| Beginner help/tooltips | **Implemented; concise task-guide refinement in PR #39 candidate** | Main has the Quick Guide and control tooltips. PR #39 replaces the paragraph-heavy guide with short step-by-step Story, CG, Character Still, Delta, and Manifest recipes; not yet in main. | `src/gui.py`; `tests/test_gui_settings_and_presets.py`; Ledger Sections 18.5, 19, and 25. Future dynamic dialogs/menus still need audit. |
| Compact GUI activity workflow | **Revised on UX branch; Windows visual acceptance pending** | TruthVersion and compact Open Folder share the upper-right header; smaller notebook tabs and footer spacing; adaptive right-panel scrollbar appears only when filter controls exceed available height; progress bar uses the freed space. | `src/gui.py`; `tests/test_gui_settings_and_presets.py`; Ledger Sections 24–26. |
| Master DB source selection and missing-state UX | **Implemented in PR #38; follow-up lifecycle fix in PR #40 candidate** | Header status checks the selected provider; Settings supports Robo Ninon or a direct HTTPS URL; missing DB disables dependent Metadata controls. PR #40 closes cached SQLite handles before replacing master.db, avoiding open-file replacement failures on Windows. Follow-up is not merged. | `src/config.py`, `src/db_updater.py`, `src/dataminer.py`, `src/gui.py`, `tests/test_db_updater.py`, `tests/test_gui_settings_and_presets.py`; Ledger Section 25. |
| Master DB validation and read-only access | **Implemented** | SQLite validation before activation; schema-aware, read-only querying. | `src/db_updater.py`, `src/mdb.py`, `src/metadata_catalog.py`; Ledger Section 7. | 
| Hierarchical CDN / Master DB browser | **Planned — research target** | Two separate lazy-loaded trees: CDN manifest path hierarchy and read-only Master DB schema/table hierarchy. Not implemented yet. | `RESEARCH_NOTES.md` Section 12; `ROADMAP.md` Priority 3. |

| Japanese Master DB search and category corpus export | **Implemented** | Homescreen, skill/action, Guildhouse, monster, and story metadata search; provenance-aware JSON/CSV/TSV corpus export. | `src/metadata_catalog.py`, `src/master_db_translation.py`, `src/translation_export.py`; PR #23 and #28; Ledger Section 10. |
| Unity local bundle inspection and content profiles | **Partial** | Local bundles can be inspected for supported Unity object types; TextAssets and readable TypeTrees are scanned; content profiles classify text/story, images, Spine, or all. | `src/asset_bundle.py`, `src/unity_text.py`, `src/bundle_content_index.py`; Ledger Section 6. A profile filters content after a bundle is local; it does not reduce the number of `.unity3d` files downloaded. |
| Unity object/text inventory | **Partial** | Local bundle objects and Japanese serialized text are indexed with manifest/path/hash/Path ID/type/name/field provenance. | `src/asset_inventory.py`; Ledger Section 8. Only inspected local files are searchable. |
| DB → CDN candidate discovery | **Partial** | Typed IDs from selected DB records generate manifest filename searches with roles and evidence notes. | `src/metadata_asset_links.py`; `tests/test_metadata_asset_links.py`; Ledger Section 9. A filename hit is not proof of content. |
| DB ↔ local Unity exact-text correlation | **Partial** | Exact Japanese DB strings can be compared against the already indexed local Unity inventory. | `src/metadata_unity_links.py`, `src/dataminer.py`; `tests/test_metadata_unity_links.py`; Ledger Section 9. This does not remotely search object payloads across the CDN. |
| Generic Unity TextAsset edit/rebuild | **Not implemented** | Extraction/inspection paths exist; no Kyouka-wide byte-preserving edit/repack workflow has been established. | Do not infer an editor from the extraction pipeline. |
| Generic MonoBehaviour/ScriptableObject editing | **Not implemented** | Some readable TypeTrees can be inspected/indexed; missing/custom TypeTrees remain unsupported or unparsed. | `src/unity_text.py`, `src/asset_bundle.py`; Ledger Section 6. |
| Master-data `.cdb` reader / rebuilder | **Not implemented; reader evidence only, writer/repack unverified** | Current 10071800 SQL exports confirm target rows; recent JP source uses Coneshell V3 for `masterdata_master_0003.cdb`. `Coneshell_call/main.cpp` independently implements only `-cdb` extraction through `OpenCustomVFS()` and an external Cygames `coneshell.dll`. Its declared `Pack` pointer is unused in that path. No CDB writer, VFS rebuild, publisher-signature generation, or game-acceptance path is demonstrated; `0004` and `.sig` remain unexplained. | See `RESEARCH_NOTES.md` Sections 6–7 for SQL evidence, manifest hashes, direct source links, reader behavior, dependency/license boundary, and current binary-access limitation. Do not route CDB through UnityPy or call read-only extraction an asset-swap capability. |
| Current-TruthVersion manifest-wide text-content survey | **Not implemented** | Current manifest search is filename/metadata based; inner objects are inspected only after local download. | `src/metadata_asset_links.py`, `src/dataminer.py`; Ledger Section 9. |
| Parser Validation Lab | **Partial** | Read-only CLI diagnostics for one local sample: byte size, MD5/SHA-256, optional manifest integrity checks, UnityPy load/SerializedFile/object/payload/text stages, bounded object/text samples, and atomic JSON reports. Real supplied-sample acceptance has not yet been run; `.cdb` and `.sig` remain unsupported. | `src/parser_lab.py`, `src/cli.py`, `tests/test_parser_lab.py`; see `ROADMAP.md` Priority 0. Synthetic tests are not proof of real-file compatibility. |
| Verified end-to-end asset swapping | **Not implemented** | No proven generic path currently takes one of the target DB text families through source resolution, edit, rebuild, and runtime validation. | This is the longer-term goal in `PROJECT_BRIEF.md`, not a shipped feature. |

## 2. Current Master Data research boundary

- The research snapshot for JP TruthVersion `10071800` lists `masterdata_master_0003.cdb` (30,409,188 bytes), `masterdata_master_0004.cdb` (112,844,800 bytes), and a 256-byte `.sig` companion. Each manifest entry has a full 32-hex content MD5 (field 2) and a separate 16-hex CDN pool token (field 3).
- A recent JP implementation (PCRCalculator, commit 2026-11-29) downloads `a/masterdata_master_0003.cdb`, constructs `ConeshellV3.FromTally(...)`, and calls `DecryptVfs()`. Decompiled game source in the same repo routes the same CDB name to `OpenCustomVFS("manifest/master.mdb", ...)`.
- This is evidence for the `0003` V3 reader path, but the exact current 10071800 binary was not acquired here and the inspected code does not mention `0004`.
- The inspected LibConeshell V2/V3 code has VFS decryption paths but no VFS writer. Coneshell V4 code is request/response protocol code, not a demonstrated V4 CDB reader/writer.
- PCRCalculator is under a custom noncommercial/source-sharing license and is a research reference only; do not copy its source into Kyouka without a separate license review.
- Current CDB files could not be downloaded from this runtime due CDN DNS failure. No current CDB has been parsed. The AssetBundle download path now has a separate full-MD5 verification implementation on PR #33; this does not decrypt or validate CDB structure. The supplied deobfuscated `master(2).db` has no TruthVersion marker in its SQLite pragmas, so exact version matching is unverified.

The independent `Coneshell_call` utility is extraction-only; its imported `Pack` pointer does not implement a CDB writer. Generic CDB read/edit/rebuild is not implemented in Kyouka. See `RESEARCH_NOTES.md` Sections 6–7 and `ROADMAP.md` Priority 0.

## 3. Critical multi-core clarification

- Network downloads use threads and have a separate application limit (12 download workers in the current design).
- Unity conversion/parsing uses separate Python process workers.
- `MAX_CONVERSION_WORKERS = 8` is an **application safety ceiling**, not a hardware or Python limit. A machine with more than eight available CPU cores will still be capped at eight conversion/parse processes by this setting.
- The default is CPU-aware and considers process CPU availability/affinity; it can reserve one CPU for desktop responsiveness. Explicit settings are clamped by available CPU affinity and the application ceiling.
- Do not raise the cap based only on the number of physical/logical cores. Benchmark throughput, peak memory, GUI responsiveness, cancellation, and UnityPy reliability at controlled worker counts first.

Source/test pointers: `src/config.py`, `tests/test_worker_policy.py`; Ledger Section 18.6.

## 4. Translation export is auxiliary to asset replacement

The 1.0.14 CSV/TSV feature is a streaming format option for the already implemented Master DB category corpus exporter. It preserves source provenance and nested relationship context. It is useful for review, translation preparation, and source-string fingerprinting, but it does **not**:
- identify the actual runtime file used by the game;
- prove that the text exists in a Unity bundle;
- patch `.unity3d` or `.cdb`;
- rebuild or validate a game-consumable replacement asset.

See PR [#28](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/28) and Ledger Section 10.

## 5. CI and validation record

- PR #28 exact head `983907dbcaeb7393a1487e7f8b4f063e4fb4ea61` passed the recorded Windows and Ubuntu CI run (#831), with 243 unit tests passing on each OS, plus compile/import/UnityPy checks. This verifies that PR head, not every later commit.
- The current main documentation baseline is `42a0b1f66a0a2716f2a911e4c7a76959e2c331da`. The workflow status for that later documentation commit must be checked separately before claiming it passed.
- CI's UnityPy installation/import and synthetic tests do not prove parsing of a particular supplied real game file. See `RESEARCH_NOTES.md`.

## 6. Update policy

When a feature or behavior changes, update the relevant row and pointers here. Keep details in `LEDGER.md`; keep hypotheses and real-sample experiments in `RESEARCH_NOTES.md`; keep proposed tasks in `ROADMAP.md`.
