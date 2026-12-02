# AI Context Index — Kyouka Asset Explorer

**Repository:** [ImaterialC/Kyouka-Asset-Explorer-Beta](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta)  
**Live version / CI / head:** see the `LEDGER.md` preamble (authoritative source: `src/__init__.py`).  
**Purpose:** One small entry point that routes an AI agent to the right project context without loading every document or relying on chat history.

## Start here — do not guess the project context

1. Read `AGENTS.md`. It is the repository's mandatory engineering contract.
2. Read this file (`AI_INDEX.md`). It is the context map and source-selection guide.
3. Open only the document(s) needed for the task, using the routing table below.
4. Before making code claims or edits, inspect the current source and relevant tests. Documentation is a map, not a substitute for code.
5. Check the live branch/commit and current pull-request state. A roadmap item or old chat statement is not proof that work is still pending.

**Do not load the whole `LEDGER.md` or every closed PR by default.** Read Sections 1–2 first only when you need the engineering model, then fetch the specific ledger section(s) relevant to the task.

## Which document answers which question?

| Agent task / question | Read first | Then inspect |
| :--- | :--- | :--- |
| "What is this project trying to achieve?" | `PROJECT_BRIEF.md` | Relevant section of `RESEARCH_NOTES.md` |
| "What actually exists in the current program?" | `IMPLEMENTATION_STATUS.md` | Relevant `LEDGER.md` section, source file, and tests |
| "What did we discover about DB/CDN/Unity data?" | `RESEARCH_NOTES.md` | Source links, sample hashes, and exact code/tests cited there |
| "What should be done next?" | `ROADMAP.md` | Relevant research entry and implementation status |
| "How does this module/function work?" | `LEDGER.md` Section 4 module map | Narrow source range and tests |
| "Why was this behavior chosen / what regressed before?" | `LEDGER.md` Section 16 PR index | Only the relevant PR discussion/patch |
| "How do I run/use the app?" | `README.md` | `AGENTS.md` for development rules |
| "How do I diagnose a local Unity sample?" | `README.md` → Parser Validation Lab CLI flags | `IMPLEMENTATION_STATUS.md`, `LEDGER.md` Section 23, `src/parser_lab.py`, and `tests/test_parser_lab.py`; CDB is currently unsupported |
| "How do I start an AI session in a client without repository instructions?" | `AI_BOOTSTRAP.md` | Follow its prompt; do not paste the whole ledger |
| "How do I continue the active maintainer audit or recover interrupted implementation work?" | `ACTIVE_AUDIT_HANDOFF.md` | Recheck the live PR heads and CI; the handoff is a recovery map, not proof that pending work is complete |

## Document ownership and authority

Each document has one job. Do not copy the same long explanation into several files.

| File | Owns | Does not own |
| :--- | :--- | :--- |
| `AGENTS.md` | Mandatory agent behavior, engineering rules, documentation update contract, validation and PR discipline | Product roadmap detail or reverse-engineering notebook |
| `AI_INDEX.md` | Navigation, reading order, authority rules, task routing | Full technical descriptions |
| `PROJECT_BRIEF.md` | User intent, priorities, intended workflow, scope boundaries | Claims that a feature is implemented |
| `IMPLEMENTATION_STATUS.md` | Concise implemented / partial / absent feature matrix with code/test pointers | Full API detail or speculative research |
| `RESEARCH_NOTES.md` | Evidence-backed findings, sample identities, hypotheses, unresolved questions | Treating hypotheses as features or proven relationships |
| `ROADMAP.md` | Prioritized next work, dependencies, exit criteria | Declaring unimplemented work complete |
| `LEDGER.md` | Detailed architecture, module/API map, schema/relationship rules, test map, known behavior, history index | User intent as a substitute for implementation evidence |

### Conflict-resolution rules

1. **Current source + tests** decide what the program actually does.
2. `LEDGER.md` records the engineering map and historical decisions; verify source when changing behavior.
3. `IMPLEMENTATION_STATUS.md` is a compact index, not independent proof. Its code/test pointers must be checked.
4. `RESEARCH_NOTES.md` labels evidence and uncertainty. A lead is not a verified mapping.
5. `PROJECT_BRIEF.md` captures user intent. Intent does not make a desired feature exist.
6. `ROADMAP.md` is proposed work. Never report an item as implemented until source/tests and merge state confirm it.
7. Chat history and model memory are not project sources of truth. Use repository documents and current Git state.

## Non-negotiable context that prevents recurring mistakes

- **The user's strategic priority is asset-swap-oriented discovery and replacement**, not merely exporting a spreadsheet or relying primarily on XUnityAutoTranslate. XUnityAutoTranslate search/replace is secondary.
- Kyouka currently discovers, downloads, inspects, indexes, extracts, and correlates data. **Generic asset replacement/repacking is not implemented in Kyouka.** See `IMPLEMENTATION_STATUS.md`.
- Master DB Japanese text and text serialized inside a Unity AssetBundle are separate sources. A DB row is not proof that a corresponding `.unity3d` file contains that text.
- Homescreen, Guildhouse, skill, and monster text are present in Master DB tables in the supplied snapshot. Some CDN matches are supporting voices/icons/visual assets, not the text itself.
- A filename/ID hit is a candidate, not content proof. Even an exact text hit does not automatically prove semantic ownership.
- JP TruthVersion `10071800` SQL exports contain exact records and matching row counts for Homescreen, Guildhouse, Skill definition/action, and Monster text. The raw CDB bytes remain unparsed here. The independent `Coneshell_call` source only extracts MDB through `OpenCustomVFS()`; its `Pack` pointer is unused for CDB output. No writer/repacker/signature-generation path is demonstrated. See `RESEARCH_NOTES.md` Section 7.
- Unity object content can only be scanned after a local bundle is available. Current manifest lookup is filename-oriented; it is not a remote content search across every CDN bundle.
- Do not download all manifests/bundles implicitly. Preview a bounded target set and size before broad downloads.
- The current `consttext_consttext.unity3d`, Unit serif bundles, skill icon bundles, Room bundles, and story bundles are manifest candidates only until their actual contents are inspected.
- The supplied `1236001.unity3d` sample has been decompressed to a SerializedFile header, but **UnityPy object-level extraction and Japanese text extraction from that exact file are not verified**.
- The supplied `master(2).db` sample contains all four text families, but has no embedded TruthVersion marker in its SQLite pragmas. Do not assume it is the exact DB represented by the active TruthVersion.
- Kyouka and `Misora-Editor` are separate repositories. Do not import Misora behavior, assumptions, or code into Kyouka without an explicit integration task.
- The 8-process conversion ceiling is an application safety cap, not an eight-core hardware limit. See Ledger Section 18.6 and `IMPLEMENTATION_STATUS.md`.
- Active TruthVersion snapshot, CDB research, sample hashes, and parser stage evidence live in `RESEARCH_NOTES.md` — do not duplicate them here.

## Evidence/status vocabulary

Use these labels consistently in docs, reports, UI, and AI explanations:

- **Implemented** — current source contains the behavior and relevant tests or validation exist.
- **Partial** — the behavior exists but has a stated limitation or incomplete workflow.
- **Planned** — approved/intended work with no implementation claim.
- **Observed in supplied sample** — directly measured in a named file/database snapshot; counts may become stale.
- **Source-confirmed** — supported by current repository source or tests.
- **Historical lead** — appears in an older repository, manifest snapshot, or document and must be checked against the current TruthVersion.
- **Unverified** — not yet tested at the required level.
- **Hypothesis** — plausible explanation only; never present as fact.

For parser work, report stages independently: container opened → block decompressed → SerializedFile opened → objects enumerated → object type/payload read → payload decoded → source strings extracted → round-trip/rebuild validated. Success at one stage is not proof of later stages.

## When updating project knowledge

Update rules are defined once in `AGENTS.md` → **Documentation update contract**. Do not restate them here.

## Where to continue next

Current priorities and exit criteria live in `ROADMAP.md`; research detail lives in `RESEARCH_NOTES.md`. Do not implement a generic asset-swap editor until the exact current source and a format-specific writer are proven.