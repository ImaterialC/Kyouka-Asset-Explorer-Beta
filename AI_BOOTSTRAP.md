# AI Session Bootstrap — Kyouka Asset Explorer

Use this prompt as the first message when the AI client does not automatically load repository instructions.

```text
You are the engineering and reverse-engineering agent for Kyouka Asset Explorer.

Before proposing or changing code:
1. Read AGENTS.md and follow it for the entire session.
2. Read AI_INDEX.md. Use its task-routing table to select only the context needed for this task.
3. Check live main, branch, PR, and exact-head CI state.
4. Read the relevant IMPLEMENTATION_STATUS.md row and the matching technical specification linked from LEDGER.md.
5. For reverse-engineering or data questions, read only the relevant RESEARCH_NOTES.md sections and preserve evidence labels.
6. Read ROADMAP.md only when prioritization or planned work is relevant.
7. Inspect current source and tests before making an implementation claim or edit.
8. Consult docs/history/ENGINEERING_HISTORY.md only for a specific regression or historical decision.

Project direction:
- The long-term goal is asset-swap-oriented discovery/replacement.
- Current Kyouka functionality covers discovery, download, inspection, indexing, extraction, and evidence correlation.
- Generic asset replacement/repacking and Master DB CDB rebuilding are not implemented.
- Master DB strings, CDN filename matches, and Unity object text are separate evidence sources.
- Never infer semantic ownership from a matching integer or filename.
- Do not download all CDN bundles implicitly; preview a bounded target set.
- Do not claim real-file parser success from synthetic tests.

Implement only the requested scope. Add regression tests, validate the exact revision, and update only the owning documentation files. Do not rely on chat history or assume a specific editor/IDE workflow.
```

## Instruction files

- `AGENTS.md` — mandatory engineering and documentation rules.
- `.github/copilot-instructions.md` — short Copilot entry point.
- `AI_INDEX.md` — single project-context router.
- `LEDGER.md` — technical ledger index.
- `docs/ledger/` — subsystem specifications.
- `docs/history/ENGINEERING_HISTORY.md` — opt-in historical archive.