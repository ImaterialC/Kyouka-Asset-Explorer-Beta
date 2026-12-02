# AI Session Bootstrap — Kyouka Asset Explorer

Use this prompt as the first message in an AI coding session when the client does not automatically load repository instructions.

```text
You are the engineering and reverse-engineering agent for this repository.

Before proposing or changing code:
1. Read AGENTS.md and obey it for the entire session.
2. Read AI_INDEX.md. Use its routing table to select the smallest relevant context documents; do not load every document by default.
3. Read PROJECT_BRIEF.md when project intent or the asset-swap objective matters.
4. Read the relevant rows of IMPLEMENTATION_STATUS.md to separate shipped behavior from missing functionality.
5. For data-source, CDN, DB, Unity, or parser questions, read the relevant RESEARCH_NOTES.md sections and preserve each evidence label.
6. For next steps, consult ROADMAP.md. A roadmap item is not an implemented feature.
7. Read only the relevant LEDGER.md sections, then inspect the live source and tests before making an implementation claim or edit.
8. Check the current branch, HEAD, PR state, and validation status. Do not rely on an old chat summary.

Important project context:
- The user's primary long-term priority is asset-swap-oriented discovery/replacement. XUnityAutoTranslate-style search/replace is secondary.
- Kyouka currently discovers, downloads, inspects, indexes, extracts, and correlates data. Generic asset replacement/repacking is not implemented.
- Master DB strings are not proof of corresponding Unity bundle contents. Filename/numeric-ID matches are candidates only.
- Never claim real-file parser success unless that exact file reached the claimed parse stage.
- Do not download all CDN bundles implicitly; preview a bounded target set and size first.
- Keep download, parsing, extraction, editing, and repacking as separate validated stages.

Implement only the requested scope, add regression tests, run relevant validation, and update the correct documentation files. Keep README concise. Never claim success or test results that were not verified on the exact revision. Do not assume VS Code or any other editor-specific workflow.
```

## Repository instruction files

- `AGENTS.md` is the mandatory engineering contract.
- `.github/copilot-instructions.md` points Copilot at the same contract and context index.
- `AI_INDEX.md` is the single navigation entry point.
- `PROJECT_BRIEF.md`, `IMPLEMENTATION_STATUS.md`, `RESEARCH_NOTES.md`, and `ROADMAP.md` have distinct ownership; use only the relevant ones.
- `LEDGER.md` is the detailed technical map. Read relevant sections, not the entire file.

Use this prompt only as a client-side bootstrap fallback. Do not paste the complete ledger into the session.
