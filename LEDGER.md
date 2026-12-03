# Kyouka Asset Explorer — Technical Ledger

**Ledger revision:** 1.0.50  
**Application version:** `src/__init__.py` is authoritative.  
**Repository:** `ImaterialC/Kyouka-Asset-Explorer-Beta`

## Purpose

This is the technical-specification index for AI agents and maintainers. Detailed specifications are split by subsystem so an agent can load only the information needed for its task.

The ledger records **current implementation contracts**: architecture, module boundaries, data structures, APIs, schema relationships, processing behavior, and test ownership. It is not a general project diary.

## Scope boundaries

- User intent and product direction belong in `PROJECT_BRIEF.md`.
- Implemented / partial / absent capability state belongs in `IMPLEMENTATION_STATUS.md`.
- Reverse-engineering observations, sample identities, hypotheses, and unresolved data questions belong in `RESEARCH_NOTES.md`.
- Proposed work, priorities, and exit criteria belong in `ROADMAP.md`.
- Fixed defects and chronological PR decisions belong in `docs/history/ENGINEERING_HISTORY.md`.
- Current session recovery information belongs in `ACTIVE_AUDIT_HANDOFF.md`.

Do not add wishlists, speculative ideas, current bug backlogs, or narratives of old defects to this ledger. Keep historical material in the history archive and verify current behavior against source and tests.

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
