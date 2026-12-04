# AI Context Index — Kyouka Asset Explorer

**Purpose:** Route an AI agent to the smallest reliable context set. Do not load every project document.

## Start here

1. Read `AGENTS.md`.
2. Read this index.
3. Read only the document(s) needed for the current task.
4. Check live GitHub state and inspect the current source/tests before making claims or edits.

**Technical ledger:** `LEDGER.md` is a short index. Detailed specifications are split into `docs/ledger/`. **Historical PR material is not routine context:** use `docs/history/ENGINEERING_HISTORY.md` only when a specific regression or decision requires it.

## Task routing

| Task / question | Read first | Then inspect |
| :--- | :--- | :--- |
| What is the end-to-end translation/datamining pipeline and each program's role? | `PROJECT_BRIEF.md` | Relevant research evidence and external project README files |
| What does the current application actually support? | `IMPLEMENTATION_STATUS.md` | Relevant source and tests |
| How is a module or subsystem implemented? | `LEDGER.md` | One relevant `docs/ledger/*.md` file, then source/tests |
| What did a sample, DB, CDN, or Unity experiment establish? | `RESEARCH_NOTES.md` | Exact sample identity, data, and cited source |
| What did the multi-agent research conclude? | `docs/research/README.md` | Read `RESEARCH_SUMMARY_2026-12-04.md`, then the detailed reconciliation or archived source reports only as needed |
| How should Master DB CDB / Coneshell research be resumed? | `CDB_PHASE_B_STATUS.md` | `docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md` and `docs/research/PARALLEL_RESEARCH_RECONCILIATION_2026-12-04.md`; Phase B stays open until all independent evidence passes |
| What should be done next? | `ROADMAP.md` | Relevant status and research entries |
| Why was a behavior introduced or previously fixed? | Search `docs/history/ENGINEERING_HISTORY.md` for the specific PR | Live PR diff and current implementation |
| What did the latest source audits find? | `docs/audits/DELTA_STATE_AND_CDN_IDENTITY_AUDIT_2026-12-04.md` and `docs/audits/CDN_CONTENT_INDEX_CACHE_AUDIT_2026-12-04.md` | Recheck current source and tests before remediation |
| How do I launch or use the app? | `README.md` | GUI Quick Guide where needed |
| How do I diagnose one local Unity sample? | [Unity pipeline — Parser Validation Lab](docs/ledger/UNITY_PIPELINE.md#parser-validation-lab-api-and-stage-specification) | `IMPLEMENTATION_STATUS.md`, `src/parser_lab.py`, `tests/test_parser_lab.py` |
| How should an AI session start in a client without repository instructions? | `AI_BOOTSTRAP.md` | Follow the bootstrap prompt |
| How should interrupted work be resumed? | `ACTIVE_AUDIT_HANDOFF.md` | Recheck live main, open PRs, and CI |

## Document ownership

| File / directory | Owns | Does not own |
|---|---|---|
| `README.md` | Human quick-start and product boundaries | Engineering internals |
| `AGENTS.md` | Rules for all AI/coding agents | Full technical reference |
| `AI_INDEX.md` | Navigation, source authority, and ownership | Detailed implementation |
| `CDB_PHASE_B_STATUS.md` | Root-level AI entry point for CDB/Coneshell purpose, current gate state, blockers, and evidence routes | Full protocol/research details |
| `PROJECT_BRIEF.md` | User intent, long-term priority, scope | Feature status |
| `IMPLEMENTATION_STATUS.md` | Capability matrix and current verification pointers | Deep API details or speculative findings |
| `LEDGER.md` + `docs/ledger/` | Current technical specifications by subsystem | Wishlist, old bug narratives, open research questions |
| `RESEARCH_NOTES.md` | Evidence, sample hashes, hypotheses, uncertainty | Shipping capability claims |
| `docs/research/` | Research navigation, adjudicated synthesis, and immutable original reports | Current implementation claims or source-of-truth status |
| `ROADMAP.md` | Proposed priorities, dependencies, and exit criteria | Technical specification |
| `docs/history/ENGINEERING_HISTORY.md` | Fixed defects and chronological PR decisions | Active bug tracker or current status |
| `docs/audits/` | Dated source-audit findings, evidence, reproduction paths, and remediation guidance | Application status claims or fixed-defect history |
| `ACTIVE_AUDIT_HANDOFF.md` | Current maintainer snapshot and restart steps | Permanent technical specification |

## Authority and conflict resolution

1. Current source and relevant tests determine actual behavior.
2. Live GitHub main/PR/CI state determines merge and validation status.
3. `IMPLEMENTATION_STATUS.md` is a concise capability index; verify its pointers.
4. `docs/ledger/` describes current technical contracts; verify source before editing.
5. `RESEARCH_NOTES.md` and `docs/research/` may contain observations or hypotheses. Preserve their evidence labels.
6. `ROADMAP.md` is proposed work, not a promise or implementation claim.
7. `PROJECT_BRIEF.md` records user intent, not current program capability.
8. Chat history and model memory are not repository sources of truth.

## Non-negotiable project context

- Kyouka is the datamining stage in a larger translation/asset-swap pipeline. It tracks game/CDN updates, discovers new or changed resources, previews and selectively downloads them, retains raw originals, inspects/indexes data, and provides optional parser/conversion outputs.
- Text-bearing files remain available as original raw downloads. A parser may additionally emit readable text or JSON where supported. Non-text resources may be converted using supported tools. Parsed/converted files are derivatives and never replace the raw source.
- Misora-Editor is the separate Story-specific editor. It consumes Story data discovered by Kyouka; it is not a generic editor for all Kyouka downloads. See https://github.com/ImaterialC/Misora-Editor.
- PriconneRe-TL is the separate downstream translator/runtime project. Its documented stack uses BepInEx and XUnity.AutoTranslator; the user's workflow uses an asset-swap plugin there to deploy prepared assets into the game. See https://github.com/ImaterialC/PriconneRe-TL.
- CAT/translation automation, Story editing, asset-swap application, and in-game deployment are downstream responsibilities. Kyouka does not perform them. Do not add CAT, edit/repack, Apply/Replace, or game-deployment features to Kyouka as though they were part of its datamining role.
- For the current Story path, Kyouka datamines storydata bundles; Misora handles subsequent Story editing. Do not attribute Misora's editing/repacking abilities to Kyouka.
- Master DB text, CDN filename candidates, supporting media, and text inside local Unity bundles are distinct evidence sources. Numeric IDs and filenames create candidates, not proof of semantic ownership.
- Do not download the full CDN implicitly; preview a bounded target set first.
- Kyouka, Misora-Editor, and PriconneRe-TL are separate repositories with separate responsibilities. Never transfer capabilities between them.

## Evidence vocabulary

- **Implemented:** present in current source, with relevant tests or validation.
- **Partial:** some behavior exists, with a material boundary stated.
- **Planned:** proposed work not yet implemented.
- **Observed in supplied sample:** directly measured in a named sample; not automatically generalizable.
- **Candidate:** plausible relation or filename match requiring further proof.
- **Verified:** directly confirmed by current source, tests, live data, or a named reproducible experiment.

Use the same terms in status, research, and implementation reports.
