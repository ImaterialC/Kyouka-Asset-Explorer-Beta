# Kyouka Asset Explorer — Technical Ledger

**Ledger revision:** 1.0.146
**Application version:** `src/__init__.py` is authoritative.  
**Repository:** `ImaterialC/Kyouka-Asset-Explorer-Beta`

## Purpose

**Audience:** AI contributors and maintainers. This is a technical reference, not a beginner guide or active work queue. Load only the one subsystem specification relevant to the task; never read every ledger file by default.

This is the technical-specification index for AI agents and maintainers. Detailed specifications are split by subsystem so an agent can load only the information needed for its task.

The ledger records **current implementation contracts**: architecture, module boundaries, data structures, APIs, schema relationships, processing behavior, and test ownership. It is not a general project diary.

## Scope boundaries

- User intent and product direction belong in `PROJECT_BRIEF.md`.
- Implemented / partial / absent capability state belongs in `IMPLEMENTATION_STATUS.md`.
- Current adjudicated data-source evidence belongs in `docs/research/RESEARCH_SUMMARY_2026-12-04.md`; `RESEARCH_NOTES.md` is the short entry point. Raw notebooks and original agent reports belong in the dated research archive.
- Approved work, priorities, and exit criteria belong in `ROADMAP.md`. Deferred wishlists and old proposals do not belong in the active roadmap.
- Current bug disposition belongs in `docs/audits/ACTIVE_FINDINGS.md`; fixed defects and chronological PR decisions belong in `docs/history/ENGINEERING_HISTORY.md`.
- Current session recovery information belongs in `ACTIVE_AUDIT_HANDOFF.md`.

Do not add wishlists, speculative ideas, current bug backlogs, or narratives of old defects to this ledger. Keep historical material in the history archive and verify current behavior against source and tests.

## Current revision

**1.0.146 — Unity/G-07, parser, CYSP, and CDB safety.** Local Unity entry points reject forbidden extensions and container magic before UnityPy; Story and JSON traversal budgets stop before excess decoding; CYSP reads enforce containment and byte/count limits; SQLite validation and staged promotion bind file identity and digest. See [Unity pipeline](docs/ledger/UNITY_PIPELINE.md) and [Master DB](docs/ledger/MASTER_DB.md).

**1.0.144 — Headless Master DB update CLI.** `ensure_latest_detailed()` returns structured update results; `--update-master-db` supports JSON output, force, check-only, and bounded lock waits. See [Master DB](docs/ledger/MASTER_DB.md#headless-master-db-update-contract).

**1.0.143 - SQLite URI normalization.** See [Architecture](docs/ledger/ARCHITECTURE.md) for the path safety contract.

**1.0.142 - M-09.9B.** Dataminer delegates workers, cancellation plumbing and stage pools to a focused module. See [Download pipeline](docs/ledger/DOWNLOAD_PIPELINE.md#dataminer-workers-and-stage-pools).

**1.0.141 — M-09.9A.** Dataminer delegates failed-task persistence, local conversion preparation and retry planning to focused modules. See [Download pipeline](docs/ledger/DOWNLOAD_PIPELINE.md#dataminer-preparation-modules).

**1.0.140 — M-09.8.** Download tab shell, Preview tab, and Delta Review dialog move into `src/ui/`; `src/gui.py` retains application orchestration and guarded callbacks. See [Delta and GUI](docs/ledger/DELTA_AND_GUI.md#m-098-download-preview-and-delta-review-ui).

**1.0.139 — M-09.7.** Settings, Metadata, and the Metadata result dialogs move into `src/ui/`; `src/gui.py` retains application orchestration and guarded callbacks. See [Delta and GUI](docs/ledger/DELTA_AND_GUI.md#m-097-settings-metadata-and-metadata-result-dialogs).

**1.0.138 — M-09.6.** Glossary and Manifests tab widgets plus the paginated Manifest Contents dialog move to `src/ui/`; application provenance and dispatch remain in `src/gui.py`. See [Delta and GUI](docs/ledger/DELTA_AND_GUI.md#m-096-glossary-manifests-and-manifest-contents-ui).

**1.0.137 — Delta Update G-07 isolation.** Delta discovery, state migration, selection, GUI dispatch and telemetry exclude CDB/signature targets. A clean Batch 1 may resolve explicitly satisfied targets if Batch 2 fails. See [Delta and GUI](docs/ledger/DELTA_AND_GUI.md).

**1.0.135 — Master DB Option A Wave 2.** The adapter registers 380 tables with typed string-key anchors and the enemy name fallback. See [Master DB](docs/ledger/MASTER_DB.md).

**1.0.134 — Master DB Option A Wave 1.** The adapter registers 352 tables, with isolated optional projections and schema v3 cache invalidation. See [Master DB](docs/ledger/MASTER_DB.md).

**1.0.133 — Master DB 51 tables.** `MASTER_ADAPTER_ANCHOR_SPECS` reuses the 17 optional talent_knight/abyss_deep/caravan `OPTION_A_ANCHOR_SPECS` (adapter keeps its own `caravan_navi_comment`), so `master_cdb_derived.db` covers all 12 CDB non-story categories; the changed `adapter_contract_sha256` invalidates 34-table caches. See [Master DB](docs/ledger/MASTER_DB.md).

**1.0.131 — M-09.5.** The Log tab moves to `src/ui/log_tab.py`. See [GUI](docs/ledger/DELTA_AND_GUI.md).

**1.0.130 — M-09 CDB Split 3.** The adapter anchor builder moves to `src/cdb_adapter_anchors.py`. See [Master DB](docs/ledger/MASTER_DB.md).

**1.0.129 — M-09.4.** Extract Spine and Failed views. See [GUI](docs/ledger/DELTA_AND_GUI.md).

**1.0.128 — M-09 CDB Split 2.** The CDB export anchor registry moves to `src/cdb_export_anchors.py`. See [Master DB](docs/ledger/MASTER_DB.md).

**1.0.127 — M-09.3.** The F1 Quick Guide dialog and sections move to `src/ui/quick_guide_dialog.py`. See [GUI](docs/ledger/DELTA_AND_GUI.md).

**1.0.126 - M-09 CDB Split 1.** Shared anchor declarations and the base registry move to flat modules. See [Master DB](docs/ledger/MASTER_DB.md).

**1.0.124 — M-SKILL-01 Slice 0.** The derived Master DB includes additional skill anchors and per-copy census provenance. See [Master DB](docs/ledger/MASTER_DB.md).

**1.0.123 - M-09.1.** Shared GUI palette and hover tooltip components are extracted into `src/ui/`.

**1.0.122 — UX-04.** The GUI opens as soon as the workspace is ready. See [TruthVersion startup and discovery](docs/ledger/DELTA_AND_GUI.md#truthversion-startup-and-discovery) for background checks, foreground discovery and cache publication.

## Subsystem index

| Task / subsystem | Read this specification |
| :--- | :--- |
| Application structure, entry points, runtime, and source map | [Architecture](docs/ledger/ARCHITECTURE.md) |
| CDN manifests, filters, presets, downloader, retries, and failure queue | [Download pipeline](docs/ledger/DOWNLOAD_PIPELINE.md) |
| Unity inspection, TypeTrees, TextAssets, Story, Spine, and Parser Validation Lab | [Unity pipeline](docs/ledger/UNITY_PIPELINE.md) |
| Master DB lifecycle, schema catalogue, table relationships, and translation corpus export | [Master DB](docs/ledger/MASTER_DB.md) |
| Unity inventory schema, provenance, and DB/CDN/Unity evidence | [Inventory and evidence](docs/ledger/INVENTORY_AND_EVIDENCE.md) |
| Delta Update, saved recipes, GUI guidance, and worker policy | [Delta and GUI workflows](docs/ledger/DELTA_AND_GUI.md) |
| Quality gates, test map, reuse boundaries, and licensing | [Quality and reuse](docs/ledger/QUALITY_AND_REUSE.md) |

## Read procedure

1. Read `AGENTS.md`, then `AI_INDEX.md`.
2. Use the task-routing table in `AI_INDEX.md`.
3. Open only the relevant subsystem document(s) above.
4. Inspect the current source and tests before making or changing an implementation claim.
5. Consult the history archive only when a regression, design decision, or historical PR matters.

Never load all subsystem documents or the history archive by default.
