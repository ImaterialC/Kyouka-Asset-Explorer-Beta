# Kyouka Asset Explorer — Implementation Status

**Status snapshot:** application 1.0.14  
**Reviewed repository baseline:** `main` at `42a0b1f66a0a2716f2a911e4c7a76959e2c331da`  
**Application version source:** `src/__init__.py`  
**Rule:** This file is a concise status index. Verify the cited source and tests before changing or making a stronger claim.

## 1. Capability matrix

| Capability | Status | What exists now | Boundary / evidence pointer |
| :--- | :--- | :--- | :--- |
| CDN TruthVersion and manifest discovery | **Implemented** | Detect/pin a TruthVersion and load asset, sound, and movie manifests. | `src/version_finder.py`, `src/manifests/`; see Ledger Sections 3 and 5. |
| Safe raw downloads | **Implemented** | Bounded parallel downloads, thread-local sessions, retry/cancel, expected-size checks, temporary files, atomic replacement. | `src/downloader.py`; Ledger Section 5; `tests/test_download_reliability.py`. |
| Download vs conversion failure recovery | **Implemented** | Distinct persistent failure stages and stage-aware retry; raw downloads are retained if conversion fails. | `src/dataminer.py`; Ledger Section 5; `tests/test_download_reliability.py`. |
| Asset manifest content-MD5 verification | **Not implemented in current AssetBundle pipeline** | `src/manifests/manifest.py` discards field 2 (`_old_hash`) and retains field 3 as the pool URL token. `src/asset_bundle.py` uses that token for the CDN URL; `RobustDownloader` checks expected size only, not the full content MD5. | Current JP manifest semantics and the independent reference downloader's size+MD5 validation are documented in `RESEARCH_NOTES.md` Section 6. Keep CDN pool token and content MD5 separate; do not report the pool token as the byte-level content hash. |
| Built-in Quick Target Presets | **Implemented; workflow acceptance still needs manual review** | Presets validate against live manifest matches and preview exact targets before confirmation. | `src/preset_resolver.py`, `src/cli.py`, `src/gui.py`; Ledger Section 18; PR #26. |
| Delta Update | **Implemented; real-world completeness remains bounded** | Compares manifest identity/hash/size changes and curated Master DB row changes; scope filters, pending queues, translation delta export, review/confirmation. | `src/delta_update.py`; Ledger Section 18; PR #26. Respect the per-table row cap and baseline caveats. |
| User-saved download/Delta recipes | **Implemented** | Saves and replays bounded download filter options or Delta scope/media choices. | `src/preset_store.py`; `tests/test_preset_store.py`; Ledger Section 18. |
| CPU-aware multi-process conversion/parsing | **Implemented with an application ceiling** | CPU affinity-aware worker default and separate process pool from network download threads. | `src/config.py`; `tests/test_worker_policy.py`; Ledger Section 18.6. |
| Beginner help/tooltips | **Implemented for documented GUI controls and Help menu commands** | Hover explanations and F1 / Help → Quick Guide. | `src/gui.py`; `tests/test_gui_settings_and_presets.py`; Ledger Sections 18.5 and 19. Future dynamic dialogs/menus still need audit. |
| Master DB validation and read-only access | **Implemented** | SQLite validation before activation; schema-aware, read-only querying. | `src/db_updater.py`, `src/mdb.py`, `src/metadata_catalog.py`; Ledger Section 7. |
| JP 10071800 target text source evidence | **Research-confirmed at SQL-export level; raw CDB byte provenance still pending** | SQL exports in the 10071800 repository snapshot contain matching full records for `unit_comments`, `room_unit_comments`, `skill_data`, `skill_action`, and `unit_enemy_data`. The INSERT row counts match the corresponding supplied DB table counts and sampled complete records match exactly. | See `RESEARCH_NOTES.md` Section 6 for current SQL filenames, counts, column counts, and exact evidence. This confirms the current dataset's text representation, not a CDB writer or game-safe asset swap. |
| Japanese Master DB search and category corpus export | **Implemented** | Homescreen, skill/action, Guildhouse, monster, and story metadata search; provenance-aware JSON/CSV/TSV corpus export. | `src/metadata_catalog.py`, `src/master_db_translation.py`, `src/translation_export.py`; PR #23 and #28; Ledger Section 10. |
| Unity local bundle inspection and content profiles | **Partial** | Local bundles can be inspected for supported Unity object types; TextAssets and readable TypeTrees are scanned; content profiles classify text/story, images, Spine, or all. | `src/asset_bundle.py`, `src/unity_text.py`, `src/bundle_content_index.py`; Ledger Section 6. A profile filters content after a bundle is local; it does not reduce the number of `.unity3d` files downloaded. |
| Unity object/text inventory | **Partial** | Local bundle objects and Japanese serialized text are indexed with manifest/path/hash/Path ID/type/name/field provenance. | `src/asset_inventory.py`; Ledger Section 8. Only inspected local files are searchable. |
| DB → CDN candidate discovery | **Partial** | Typed IDs from selected DB records generate manifest filename searches with roles and evidence notes. | `src/metadata_asset_links.py`; `tests/test_metadata_asset_links.py`; Ledger Section 9. A filename hit is not proof of content. |
| DB ↔ local Unity exact-text correlation | **Partial** | Exact Japanese DB strings can be compared against the already indexed local Unity inventory. | `src/metadata_unity_links.py`, `src/dataminer.py`; `tests/test_metadata_unity_links.py`; Ledger Section 9. This does not remotely search object payloads across the CDN. |
| Generic Unity TextAsset edit/rebuild | **Not implemented** | Extraction/inspection paths exist; no Kyouka-wide byte-preserving edit/repack workflow has been established. | Do not infer an editor from the extraction pipeline. |
| Generic MonoBehaviour/ScriptableObject editing | **Not implemented** | Some readable TypeTrees can be inspected/indexed; missing/custom TypeTrees remain unsupported or unparsed. | `src/unity_text.py`, `src/asset_bundle.py`; Ledger Section 6. |
| Master-data `.cdb` reader / rebuilder | **Not implemented; reader evidence only, writer/repack unverified** | Current 10071800 SQL exports confirm target rows; recent JP source uses Coneshell V3 for `masterdata_master_0003.cdb`. `Coneshell_call/main.cpp` independently implements only `-cdb` extraction through `OpenCustomVFS()` and an external Cygames `coneshell.dll`. Its declared `Pack` pointer is unused in that path. No CDB writer, VFS rebuild, publisher-signature generation, or game-acceptance path is demonstrated; `0004` and `.sig` remain unexplained. | See `RESEARCH_NOTES.md` Sections 6–7 for SQL evidence, manifest hashes, direct source links, reader behavior, dependency/license boundary, and current binary-access limitation. Do not route CDB through UnityPy or call read-only extraction an asset-swap capability. |
| Current-TruthVersion manifest-wide text-content survey | **Not implemented** | Current manifest search is filename/metadata based; inner objects are inspected only after local download. | `src/metadata_asset_links.py`, `src/dataminer.py`; Ledger Section 9. |
| Parser Validation Lab | **Planned** | A staged diagnostic tool/report has been specified but not implemented. | See `ROADMAP.md` Priority 0. |
| Verified end-to-end asset swapping | **Not implemented** | No proven generic path currently takes one of the target DB text families through source resolution, edit, rebuild, and runtime validation. | This is the longer-term goal in `PROJECT_BRIEF.md`, not a shipped feature. |

## 2. Current Master Data research boundary

- The research snapshot for JP TruthVersion `10071800` lists `masterdata_master_0003.cdb` (30,409,188 bytes), `masterdata_master_0004.cdb` (112,844,800 bytes), and a 256-byte `.sig` companion. Each manifest entry has a full 32-hex content MD5 (field 2) and a separate 16-hex CDN pool token (field 3).
- Five SQL table exports in the same 10071800 snapshot now directly match the target source families (Homescreen, Guildhouse, Skill definition/action, Monster) by INSERT count and exact sample record. See `RESEARCH_NOTES.md` Section 6.
- A recent JP implementation (PCRCalculator, commit 2026-11-29) downloads `a/masterdata_master_0003.cdb`, constructs `ConeshellV3.FromTally(...)`, and calls `DecryptVfs()`. Decompiled game source in the same repo routes the same CDB name to `OpenCustomVFS("manifest/master.mdb", ...)`.
- The MIT-licensed `esterTion/unity-texture-toolkit` `Coneshell_call/main.cpp` independently exposes a `-cdb` extraction command: it loads external `coneshell.dll`, calls `OpenCustomVFS`, and writes the plaintext `master.mdb` payload. It declares a `Pack` pointer but does not use it in the CDB path. No CDB writer/repack/signature-generation path is present in the inspected source; the external DLL is Cygames code and is not covered by the wrapper repository's MIT license.
- This is evidence for the `0003` V3 reader path, but the exact current 10071800 binary was not acquired here and the inspected code does not mention `0004`. The SQL exports confirm target data in the versioned dataset, but their exact byte provenance from the CDB has not been independently reproduced.
- The inspected LibConeshell V2/V3 code has VFS decryption paths but no VFS writer. Coneshell V4 code is request/response protocol code, not a demonstrated V4 CDB reader/writer.
- PCRCalculator is under a custom noncommercial/source-sharing license and is a research reference only; do not copy its source into Kyouka without a separate license review.
- Current CDB files could not be downloaded from this runtime due CDN DNS failure. No current CDB has been parsed. Kyouka currently discards the manifest's full MD5 in `src/manifests/manifest.py`; the downloader verifies size only. Verify CDB MD5 independently before treating a sample as exact. The supplied deobfuscated `master(2).db` has no TruthVersion marker in its SQLite pragmas, so exact version matching is unverified.

Generic CDB read/edit/rebuild is not implemented in Kyouka. Current dataset-level text presence is research-confirmed; binary read/write and game acceptance remain open. See `RESEARCH_NOTES.md` Sections 6–8 and `ROADMAP.md` Priority 0.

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
