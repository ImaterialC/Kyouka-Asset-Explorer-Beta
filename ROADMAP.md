# Kyouka Asset Explorer — Active Roadmap

**Reviewed baseline** · application 1.0.138 · proposed release 1.0.139
**Checkpoint** · 25 December 2026.

This file records the approved order of unfinished work and a compact closeout of completed milestones. It is not a wishlist, audit archive, or feature catalogue. Current capabilities belong in [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md); technical contracts belong in the relevant specification indexed by [LEDGER.md](LEDGER.md). The post-M-04 priorities and scope amendments are ratified in [GitHub Issue #170](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/170#issuecomment-7790941014).

## Product objective

Kyouka is the **original-source CDN datamining stage**. It identifies new or changed resources, helps the user resolve exact candidates, previews a bounded target set, acquires selected original raw bytes, inspects and indexes supported formats, and preserves provenance. The raw file remains the source of truth; parsers and converters create optional derivatives.

Do not replace actual CDN mining with SQL exports, spreadsheet dumps, filename or ID matching, or a database-only shortcut. These are supporting evidence, not the acquired original resource. Do not blanket-download the CDN.

Downstream boundaries remain fixed:
- **Misora-Editor:** dedicated Story editing.
- **PriconneRe-TL:** translation/runtime and downstream asset-swap application.
- **Kyouka:** discovery, raw acquisition, inspection, indexing, supported parsing/conversion, and provenance only. No CAT, Story editing, generic asset editing/repacking, Apply/Replace, or game deployment.

## M-SKILL-01 prerequisite

Slice 0 adds 46 skill-column anchors to the derived Master DB adapter. Sparse fields can be unavailable with provenance warnings. Changes to the 13 unused unit slots require mapping review. Mimi compilation remains a separate milestone.

## Ordered active work

### 1. M-09 — Incremental Monolith Decomposition & Hygiene Refactor

**Status:** CDB Splits 1–3 and GUI M-09.1–M-09.6 are complete. Remaining consolidated batches M-09.7–M-09.9B must finish before M-08.

- Continue bounded, behavior-preserving extraction from `src/gui.py`, `src/cdb_anchor_map.py`, and `src/dataminer.py` within the approved module boundaries and G-09 zero-`src.gui`-import rule.
- Keep each remaining batch small and covered by focused regression tests. Do not perform a big-bang rewrite or add major GUI tabs before M-09 closes.

**Exit:** M-09.7–M-09.9B establish clear GUI, anchor, and dataminer module boundaries without changing established behavior or introducing forbidden import cycles.

### 2. M-08 — All-in-One Atlas Utility

**Status:** owner-approved Option B scope amendment; execute after M-09.

- Build a clean-room, cross-platform Python + Pillow utility with no .NET 6 dependency.
- Support **Slice**, **Compare**, and **Rebuild PNG derivative** for both:
  - NGUI UIAtlas JSON: Kyouka .atlas.json and XUAT mSprites JSON, preserving the original texture_width and texture_height so UV ratios do not shift.
  - Spine Texture Atlas: .atlas / .atlas.txt plus PNG pages, including 90-degree rotated regions and multi-page sheets.
- **Locked safety boundary:** create derivative PNG outputs at new paths only. Never mutate input files, repack .unity3d bundles, or touch game folders. Binary .skel editing and recompiling remain strictly out of scope.

**Exit:** deterministic derivative-only operations are covered by fixtures for both atlas families, including rotated and multi-page Spine cases, with source-file identity preserved.

### 3. M-01 and M-02 — Master DB Browser and Optional Handoff

**Status:** approved, separately scoped follow-on work.

1. **M-01 — Muimi-DB-Explorer adaptation / Master DB Hierarchical Browser:** adapt the useful hierarchical browsing model to Kyouka's read-only Master DB and existing capability boundaries.
2. **M-02 — Optional Kyouka to Leave-it-to-Mimi bridge:** provide an optional handoff path and streaming per-Unit ID JSONL corpus export. Keep the bridge optional and preserve Kyouka's raw-source/provenance role.

**Exit:** each feature has a bounded read-only contract, explicit user initiation, and tests for large or partially available local databases/corpora before being treated as complete.

### 4. M-03 — Evaluate a Structured Who × What Quick Filter

**Status:** evaluation only; wait for the owner's local Windows field test of v1.0.113–v1.0.138.

- Evaluate whether a structured Who × What Quick Filter in the Download tab solves a demonstrated workflow problem after the Explorer, preset, queue, telemetry, and Settings changes have been exercised locally.
- Do not implement a second overlapping filter surface before the field-test findings are recorded.

**Exit:** record a clear keep/change/drop decision based on actual use, filter semantics, and bounded target selection.

## Parked / separately governed work

These items are not in the active execution order unless the owner explicitly reprioritizes them.

- **M-05 — Final DownloadCompleteDialog GIF overhaul:** parked until the owner supplies the original Union Burst animation.
- **M-06 — 0004.cdb research:** parked; requires explicit owner approval before any new research or implementation. No 0004.cdb parser, writer, signer, or repacker is authorized.
- **M-07 — Read-only visual OCR discovery layer:** parked optional research for rasterized text in textures or video frames. It is discovery evidence only, separate from exact serialized strings; no editing or repacking.
- **Issue #96 — Source-aware Master DB to CDN mapping:** remains a long-running research item. Preserve the distinction between Master DB text, direct CDN text/content, supporting assets, candidates, and unresolved evidence. Do not infer ownership from filename or numeric similarity.
- **Validation backlog:** runtime acceptance of CYSP-to-Skel derivatives; a Kyouka-generated live-CDN Stage A 0003.cdb run reaching RSA + GCM status complete (exit 0) with the required local certificate/tally material; and additional distinct Story samples beyond the currently accepted fixtures. These are validation gates, not permission to widen parser or deployment scope.

## Completed — do not reopen as active tasks

The following milestones are complete through v1.0.138.

- **v1.0.99 — Inventory byte-identity binding ([PR #144](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/144)):** bind metadata-only inventory results to the exact inspected bundle bytes using pre/post size, MD5, and SHA-256 checks, plus an expected-local-SHA-256 check at the inventory commit boundary. Reject results when the file changes during inspection.
- **v1.0.100 — Alias Catalog Stage 1 ([PR #147](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/147)):** add synonym, variant, and Romaji resolution with strict numeric-ID/token boundaries, active-database authority, normalization, and hardened user-alias validation.
- **v1.0.101 — Context-aware GUI Stage 2 ([PR #148](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/148)):** add capability-specific Download panels, the read-only CDB workflow panel, compact Metadata exports, alias feedback, and Options actions for editing, opening, and reloading aliases.

### Waves 1–5C (v1.0.102–v1.0.112)

- **Wave 1 — v1.0.102 ([PR #153](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/153)):** improve truthful CDB completion reporting and safe reruns, deterministic composite-key exports, Spine .cysp/.skel classification, and opt-in derivative-only output layout.
- **Wave 2A — v1.0.103 ([PR #154](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/154)):** add bounded read-only NGUI UIAtlas and SubtitleData JSON derivatives and batch-safe derivative layout claims.
- **Wave 2B — v1.0.104 ([PR #155](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/155)):** introduce the bounded three-stage download, inspection, and conversion pipeline with backpressure, cancellation, and crash resilience.
- **Wave 3A — v1.0.105 ([PR #156](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/156)):** align Delta controls and pending-queue behavior, add codec Auto-Detect and explicit tooltips, improve the Quick Guide, and add verified presets.
- **Wave 3B — v1.0.106 ([PR #157](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/157)):** add the completion dialog, optimized animation, header cleanup, and safe minimize-to-tray behavior.
- **Wave 4A — v1.0.107 ([PR #158](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/158)):** expand read-only Phase C3 CDB anchors across 14 additional verified text tables and broaden the category/export UI.
- **Wave 4B — v1.0.108 ([PR #159](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/159)):** add the derived read-only 0003.cdb SQLite adapter with real tables and declared keys, and promote official_cdb as the default Master DB provider for new installs.
- **Wave 4C — v1.0.109 ([PR #160](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/160)):** add the virtual CDN folder-tree Explorer tab across AssetBundles, Sound, and Movie manifests.
- **Wave 5A — v1.0.110 ([PR #162](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/162)):** complete widget-specific tooltip coverage, simplify CDB controls and hints, add reusable subtree mousewheel scrolling, and improve high-DPI Explorer/dialog layout.
- **Wave 5B — v1.0.111 ([PR #163](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/163)):** add thread-safe three-bar Total/DL/Conv telemetry, target-scoped transfer snapshots, retry/cancellation parity, and the animated connection signal footer.
- **Wave 5C — v1.0.112 ([PR #164](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/164)):** deliver the two-pane Windows-Explorer-style CDN browser with a headless tree model, bounded paging, selection aggregation, breadcrumbs, and responsive navigation.

### Explorer UX Overhaul — Stages 1–4 (v1.0.113–v1.0.116)

- **Stage 1 — v1.0.113 ([PR #165](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/165)):** add census-verified Explorer groups, the headless IntentResolver, Who × What and variant chips, event/character disambiguation, Candidate DB links, and the Glossary Search Aliases view.
- **Stage 2 — v1.0.114 ([PR #166](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/166)):** reduce built-in presets to 14 anchored non-leaky entries, harden CLI preset filter composition, and rewrite the F1 Quick Guide as a task-first guide.
- **Stage 3 — v1.0.115 ([PR #168](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/168)):** unify Explorer and Metadata handoff into an exact Download Queue, separate highlighted from applied presets, add safe queue previews and Advanced Filters, and enforce G-07 CDB isolation.
- **Stage 4 — v1.0.116 ([PR #169](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/169)):** finish aligned Total/DL/Conv and per-file download telemetry, add one-run opt-in raw cleanup for standard Filter downloads only, standardize red danger tooltips, and compact the completion dialog with two animation variants.

### UX-01..UX-03 and M-04 series (v1.0.117–v1.0.121)

- **UX-01..UX-03 — v1.0.117 ([PR #171](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/171)):** verify the UsmToolkit ADX dependency without mutating external tool folders and provide actionable remediation; clean up External Media Tools Settings and show Third-Party Mirror instead of legacy provider branding; remove the unused C2 Core control from the CDB panel.
- **M-04A — v1.0.118 ([PR #172](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/172)):** harden semantic CDB anchors, separate the 34-table derived Master DB adapter contract from the 38 anchored text tables across 12 categories, and make cache invalidation and composite-key ordering deterministic.
- **M-04B — v1.0.119 ([PR #173](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/173)):** add the read-only Tier 2 schema-agnostic full-CDB JP text harvester, with tier1, tier1_plus_residual, and full_jp scopes, twin-table deduplication, and a structural coverage report.
- **M-04C.1 — v1.0.120 ([PR #174](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/174)):** add lossless streaming Story command extraction, explicit preview/corpus bounds and truncation reporting, structured ConstText and Subtitle derivatives, and the streaming --export-unity-text CSV/TSV/JSON exporter with a sanitized coverage report.
- **M-04C.2 — v1.0.121 ([PR #175](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/175)):** add opt-in read-only TypeTree JSON/DummyDll providers, provider-fingerprint-scoped inventory/content caches, UI prefab .uitext.json extraction, and --typetree-path support in the CLI and Settings. An unset provider preserves v1.0.120 behavior.

### UX-04 — Fast Non-Blocking Startup (v1.0.122)

The main window opens after widget construction while the header tracks automatic TruthVersion discovery. See [Issue #170](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/170#issuecomment-7791555693).

### M-09 closeout and follow-on releases (v1.0.123–v1.0.138)

- **v1.0.123 — M-09.1:** extract the shared UI palette and hover tooltips.
- **v1.0.124 — M-SKILL-01 Slice 0:** add native skill-column anchors to the derived Master DB adapter.
- **v1.0.125 — M-09.2:** extract the Offline Converter tab with an immutable request snapshot.
- **v1.0.126 — M-09 CDB Split 1:** isolate shared anchor declarations.
- **v1.0.127 — M-09.3:** extract the F1 Quick Guide dialog and content.
- **v1.0.128 — M-09 CDB Split 2:** isolate export anchor declarations.
- **v1.0.129 — M-09.4:** extract Spine and Failed tabs.
- **v1.0.130 — M-09 CDB Split 3:** isolate Master adapter anchors.
- **v1.0.131 — M-09.5:** extract the Log tab.
- **v1.0.132 — LipSyncOthers:** add dialogue discovery and extraction.
- **v1.0.133–v1.0.135 — Master DB Option A:** expand the derived adapter through 51, 352, and 380 tables.
- **v1.0.136 — 10071910 drift resilience:** harden the `seven_navi_comment` anchor and non-core drift handling.
- **v1.0.137 — Delta G-07 isolation:** exclude CDB/signature targets and preserve proven Batch 1 progress.
- **v1.0.138 — M-09.6:** extract Glossary and Manifests tabs plus the Manifest Contents inspection dialog.

## Explicitly deferred / outside scope

These are not current tasks unless the Project Lead explicitly reprioritizes them:

- No CDB writer, signer, repacker, or SQLite-to-CDB rebuild. 0004.cdb and detached .sig verification remain unsupported.
- No mutation of original CDN files or raw Unity bundles; supported parsers and converters produce derivatives only.
- No generic asset editing/repacking, Apply/Replace, CAT, Story editing, or game deployment in Kyouka.
- No blanket CDN crawling or automatic full-resource downloads.
- No new major GUI tabs before the M-09 decomposition gate. Do not reintroduce broad GUI redesigns or speculative search surfaces without measured user need.

Do not add unapproved ideas to the active queue. A new roadmap item must identify the user problem, evidence, dependency, bounded scope, and measurable exit condition.
