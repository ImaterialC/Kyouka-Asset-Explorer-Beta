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
| What is the user ultimately trying to achieve? | `PROJECT_BRIEF.md` | Relevant research evidence |
| What does the current application actually support? | `IMPLEMENTATION_STATUS.md` | Relevant source and tests |
| How is a module or subsystem implemented? | `LEDGER.md` | One relevant `docs/ledger/*.md` file, then source/tests |
| What did a sample, DB, CDN, or Unity experiment establish? | `RESEARCH_NOTES.md` | Exact sample identity, data, and cited source |
| How should current JP Master Data CDB research be resumed? | `docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md` and [Qwen2 Code Audit](https://github.com/ImaterialC/Kyouka-Reference/blob/main/Coneshell_V3_Qwen2_Code_Audit.md) | `ROADMAP.md` Priority 0 and [Phase B Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100); do not integrate CDB code/dependencies until the revised reader passes source/security review and exact Windows replay, SQL inventory is reconciled, and GPT-6 explicitly authorizes Phase C |
| What should be done next? | `ROADMAP.md` | Relevant status and research entries |
| Why was a behavior introduced or previously fixed? | Search `docs/history/ENGINEERING_HISTORY.md` for the specific PR | Live PR diff and current implementation |
| What did the latest source audit find? | `docs/audits/SOURCE_AUDIT_2026-12-03.md` | Recheck current source and tests before remediation |
| How do I launch or use the app? | `README.md` | GUI Quick Guide where needed |
| How do I diagnose one local Unity sample? | [Unity pipeline — Parser Validation Lab](docs/ledger/UNITY_PIPELINE.md#parser-validation-lab-api-and-stage-specification) | `IMPLEMENTATION_STATUS.md`, `src/parser_lab.py`, `tests/test_parser_lab.py` |
| How should an AI session start in a client without repository instructions? | `AI_BOOTSTRAP.md` | Follow the bootstrap prompt |
| How should interrupted work be resumed? | `ACTIVE_AUDIT_HANDOFF.md` | Recheck live main, open PRs, and CI |

## Document ownership

| File / directory | Owns | Does not own |
| :--- | :--- | :--- |
| `README.md` | Human quick-start and product boundaries | Engineering internals |
| `AGENTS.md` | Rules for all AI/coding agents | Full technical reference |
| `AI_INDEX.md` | Routing, source authority, and ownership | Detailed implementation |
| `PROJECT_BRIEF.md` | User intent, long-term priority, scope | Feature status |
| `IMPLEMENTATION_STATUS.md` | Capability matrix and current verification pointers | Deep API details or speculative findings |
| `LEDGER.md` + `docs/ledger/` | Current technical specifications by subsystem | Wishlist, old bug narratives, open research questions |
| `RESEARCH_NOTES.md` | Evidence, sample identities, hypotheses, uncertainty | Shipping capability claims |
| `ROADMAP.md` | Proposed work, priority, dependencies, exit criteria | Implemented behavior |
| `docs/history/ENGINEERING_HISTORY.md` | Fixed-defect and PR chronology | Active bug tracker or current status |
| `docs/audits/` | Dated source-audit findings, evidence, reproduction paths, and remediation guidance | Application status claims or fixed-defect history |
| `ACTIVE_AUDIT_HANDOFF.md` | Current maintainer snapshot and restart steps | Permanent project history |

## Authority and conflict resolution

1. Current source and relevant tests determine actual behavior.
2. Live GitHub main/PR/CI state determines merge and validation status.
3. `IMPLEMENTATION_STATUS.md` is a concise capability index; verify its pointers.
4. `docs/ledger/` describes current technical contracts; verify source before editing.
5. `RESEARCH_NOTES.md` may contain observations or hypotheses. Preserve their evidence labels.
6. `ROADMAP.md` is proposed work, not a promise or implementation claim.
7. `PROJECT_BRIEF.md` records user intent, not current program capability.
8. Chat history and model memory are not repository sources of truth.

## Non-negotiable project context

- The long-term direction is asset-swap-oriented discovery and replacement; XUnityAutoTranslate-style search/replace is secondary.
- Current Kyouka capabilities center on discovery, download, inspection, indexing, extraction, and correlation. Generic asset replacement/repacking is not implemented.
- Master DB text, CDN filename candidates, and text inside local Unity bundles are distinct evidence sources.
- Coneshell V3 work is currently a separate read-only research gate. Qwen's real-file result remains researcher-reported until exact Windows input/output hashes are independently reproduced; synthetic prototype tests do not change Kyouka's CDB implementation status.
- Numeric IDs and filenames create candidates, not proof of semantic ownership.
- Do not download the full CDN implicitly; preview a bounded target set first.
- Kyouka and Misora-Editor are separate repositories. Do not transfer capabilities or implementation assumptions between them.

## Evidence vocabulary

- **Implemented:** present in current source, with relevant tests or validation.
- **Partial:** some behavior exists, with a material boundary stated.
- **Planned:** proposed work not yet implemented.
- **Observed in supplied sample:** directly measured in a named sample; not automatically generalizable.
- **Candidate:** plausible relation or filename match requiring further proof.
- **Verified:** directly confirmed by current source, tests, live data, or a named reproducible experiment.

Use the same terms in status, research, and implementation reports.
