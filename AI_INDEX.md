# AI Context Index — Kyouka Asset Explorer

**Purpose:** one entry point for every AI contributor. Read this file after `AGENTS.md`; then load only the context routed to the current task.

## Startup workflow

1. Read `AGENTS.md` and this index.
2. Check live `main`, open PRs/issues, branch HEAD, and exact-head CI. The handoff and chat history are not authoritative.
3. Identify the task class and open only its routed documents below.
4. Read the relevant capability row, one technical specification, and the corresponding source/tests before making claims.
5. For changes, work on a focused branch/PR. Update the owning document only; do not repeat long explanations across several files.
6. Verify the exact PR head on Windows and Ubuntu. Never merge on a running or failing required check.

**Do not load all documents, all ledger modules, historical audits, or raw agent reports by default.** Archived material is evidence, not active backlog.

## Task routing

| Task | Read first | Then inspect |
|---|---|---|
| Understand Kyouka's mission and downstream boundaries | `PROJECT_BRIEF.md` | Only relevant external project README if needed |
| Check what is implemented today | `IMPLEMENTATION_STATUS.md` | The cited source and owning tests |
| Change or inspect a subsystem | `LEDGER.md` | One matching `docs/ledger/*.md`, then exact source/tests |
| Investigate a defect | `docs/audits/ACTIVE_FINDINGS.md` | Current source/tests; revalidate any archived audit finding |
| Research DB/CDN/Unity sample provenance | `RESEARCH_NOTES.md` | `docs/research/RESEARCH_SUMMARY_2026-12-04.md`, then one exact source report if needed |
| Resume CDB/Coneshell work | `CDB_PHASE_B_STATUS.md` | `docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md`, then Issue #100 |
| Inspect implemented M-04B CDB text extraction (1.0.119) | `docs/ledger/MASTER_DB.md` | `src/cdb_full_extract.py`, `tests/test_cdb_full_extract.py`; GUI/preset contract in `docs/ledger/DELTA_AND_GUI.md` |
| Inspect implemented M-04C.1 Unity lossless text extraction and export (1.0.120) | `docs/ledger/UNITY_PIPELINE.md` | `src/story_deserializer.py`, `src/unity_text.py`, `src/asset_bundle.py`, `src/asset_inventory.py`, `src/bundle_content_index.py`, `src/monobehaviour_extractors.py`, `src/parser_lab.py`, `src/unity_text_export.py`, `src/cli.py`; related tests in `tests/test_story_deserializer.py`, `tests/test_asset_inventory.py`, `tests/test_unity_text_export.py` |
| Inspect implemented M-04C.2 opt-in TypeTree providers and UI prefab text extraction (1.0.121) | `docs/ledger/UNITY_PIPELINE.md` | `src/typetree_provider.py`, `src/unity_text.py`, `src/asset_inventory.py`, `src/bundle_content_index.py`, `src/monobehaviour_extractors.py`, `src/unity_text_export.py`, `src/parser_lab.py`, `src/cli.py`; Settings contract in `docs/ledger/DELTA_AND_GUI.md`; tests in `tests/test_typetree_provider.py`, `tests/test_ui_text_extractors.py` |
| Decide the next project work | `ROADMAP.md` | Only the relevant active issue or research evidence |
| Understand a historical fix/decision | Search `docs/history/ENGINEERING_HISTORY.md` | Exact PR, source diff, and regression test |
| Use or install the application | `README.md` | In-app Quick Guide |

## Canonical document ownership

| Document | Owns | Does not own |
|---|---|---|
| `README.md` | Human installation, quick-start, supported workflows | Engineering internals or backlog |
| `PROJECT_BRIEF.md` | User intent, product mission, repository responsibilities | Implemented capability claims |
| `AGENTS.md` | Engineering and contributor rules | Detailed technical contracts |
| `AI_INDEX.md` | AI routing and startup flow | Full project explanations |
| `AI_BOOTSTRAP.md` | Copyable first prompt for clients that do not load repository instructions | Duplicate technical documentation |
| `IMPLEMENTATION_STATUS.md` | Current implemented/partial/not-implemented capability matrix | Historical narratives or speculative work |
| `LEDGER.md` + `docs/ledger/` | AI/maintainer-only architecture, APIs, schemas, and behavior contracts | Wishlists, active bugs, or PR chronology |
| `RESEARCH_NOTES.md` + `docs/research/RESEARCH_SUMMARY_2026-12-04.md` | Compact current data-source facts, evidence, uncertainty, and active research | Application capability claims |
| `CDB_PHASE_B_STATUS.md` | Current CDB/Coneshell gate and safety boundary | General research diary |
| `ROADMAP.md` | Ordered, approved next work and exit criteria | Unapproved idea backlog or fixed defects |
| `docs/audits/ACTIVE_FINDINGS.md` | Revalidated open risks and disposition of prior audit findings | Historical report text |
| `docs/audits/archive/` | Immutable audit reports from their original baselines | Current status or active work queue |
| `docs/history/ENGINEERING_HISTORY.md` | Merged changes and fixed defects by chronology | Current capability or bug state |
| `ACTIVE_AUDIT_HANDOFF.md` | Short current baseline and session recovery | Permanent specification |

## Non-negotiable product context

- **Kyouka is the original-source datamining tool.** It discovers changed/new CDN resources, lets users preview and selectively acquire exact raw bytes, inspects/indexes supported files, and provides provenance plus optional parser/conversion derivatives.
- **Original raw files are the deliverable anchor.** Text remains raw by default; supported parsing can add readable output. Converted/parser output never replaces or destroys the downloaded source.
- **Do not replace CDN mining with a DB-only shortcut.** Master DB rows, SQL exports, public mirrors, IDs, and filename matches are useful evidence/candidates, not proof of CDN ownership or substitutes for the original resource.
- **Never blanket-download the CDN.** Resolve a bounded candidate set, preview exact targets, then let the user explicitly acquire it.
- **Downstream responsibilities stay separate:** Story editing is Misora-Editor; translation/runtime and asset-swap application is PriconneRe-TL. Kyouka does not run CAT, edit/repack assets, Apply/Replace, or deploy into the game.
- **CDB read scope (1.0.119):** Authorized read-only Coneshell V3 `0003.cdb` decoding supports standalone non-Story text export, including M-04B's three export scopes in `src/cdb_full_extract.py`, and the derived read-only `master_cdb_derived.db`. `0004.cdb`, detached `.sig` verification, CDB writing/signing/repacking, and game deployment remain prohibited or unsupported.
- **Unity text export (1.0.120):** M-04C.1 adds bounded lossless text extraction and streaming local bundle export through `src/unity_text_export.py`; raw input bytes remain the source of record.
- **TypeTree and UI text (1.0.121):** M-04C.2 adds opt-in read-only TypeTree JSON / DummyDll providers and UI prefab `.uitext.json` extraction. An unset `--typetree-path` reports provider mode `"none"` and preserves v1.0.120 behavior; configured fingerprints scope `AssetInventory` v8 and `BundleContentIndex` v6 caches.

## Evidence vocabulary

- **Implemented:** present in current main and supported by relevant tests.
- **Partial:** a bounded portion is implemented; state the tested scope and missing part.
- **Not implemented:** absent from current Beta source.
- **Observed / researcher-reported:** an exact experiment reported by an identified source; do not upgrade it to maintainer-reproduced without a separate run.
- **Candidate:** a filename/ID/resource relationship that has not been semantically verified.
- **Open:** a stated acceptance gate is incomplete. Do not treat a blocked network fetch as a negative result.

## Archive discipline

- A resolved bug is recorded in Engineering History and, where relevant, the resolved table in `docs/audits/ACTIVE_FINDINGS.md`; its original audit remains in the archive.
- An idea is not a roadmap item until it is approved and prioritized. Deferred UI ideas and obsolete wishlists belong in dated research archive files.
- Do not reactivate old reports, branches, or PR descriptions without comparing them to current main and tests.
- Keep raw GPT/Mistral/Qwen reports immutable. Update the adjudicated summary when later evidence changes a conclusion.
