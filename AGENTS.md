# Repository AI Engineering Rules

These rules apply to every AI assistant or coding agent modifying this repository.

## Mandatory preflight

1. Read this file first.
2. Read `AI_INDEX.md`. It is the single navigation entry point for project context; use its task-routing table to select only the relevant documents.
3. Read `README.md` for the human-facing product summary when needed. Read `PROJECT_BRIEF.md` when the task involves project intent, target workflow, priorities, or scope.
4. Read the relevant rows in `IMPLEMENTATION_STATUS.md` before claiming a capability exists. For detailed engineering context, read only the relevant `LEDGER.md` sections.
5. For reverse-engineering, DB/CDN/Unity mapping, parser experiments, or sample files, read the relevant sections of `RESEARCH_NOTES.md`. Treat historical leads and hypotheses as unverified until checked against current data.
6. For planning, read `ROADMAP.md`; do not treat planned work as implemented.
7. Inspect the current source files and relevant tests before designing or editing code. This index and the ledger are maps, not substitutes for implementation.
8. When a task concerns a milestone, previous decision, regression, or historical behavior, use `LEDGER.md` Section 16 to identify and inspect only the relevant pull request(s). Never read every closed PR as routine context.

## Token and context discipline

- Begin at `AI_INDEX.md`; do not rely on chat history or ask the user to repeat context already recorded in the repository.
- Do not paste or summarize every project document into the conversation.
- Do not fetch the complete closed-PR archive unless the user explicitly asks for a full historical audit.
- Prefer targeted file reads, exact function ranges, and tests over broad source dumps.
- Keep intent, implementation status, research evidence, and proposals separate. Never turn a user goal, historical lead, or roadmap item into an implementation claim.
- Current source and relevant tests are authoritative for what the program actually does. When documentation and source disagree, report the discrepancy and correct the relevant document.

## Engineering rules

- Preserve existing behavior unless the requested change requires otherwise.
- Add regression tests for bugs and behavior changes, including failure and cancellation paths.
- Keep raw download success separate from conversion success. A failed conversion must not destroy a valid raw asset.
- Failed download/conversion items must remain visible and retryable. An unrelated successful run must not erase unresolved failures.
- Intentional skips caused by disabled user settings are not failures.
- Preserve the exact File Filter, literal flag, and content profile when retrying a failed conversion.
- Keep parallel work bounded; avoid submitting an unbounded Future for every target.
- Close HTTP sessions and release UnityPy/bundle resources on success, failure, and cancellation.
- Keep GUI queues, logs, caches, parser recursion, result sizes, and retained object graphs bounded.
- Do not claim a parser works on a real game file unless that specific file has been parsed successfully. Synthetic tests and CI imports are not proof of real-file compatibility.
- Do not infer DB-to-CDN ownership from numeric ID or filename matches. Preserve provenance and evidence level.
- Do not make broad downloads or destructive replacement implicit. Preview the exact target set and preserve original data.

## Completion and documentation

- Run the relevant tests first, then the full test suite and compilation/import checks where practical.
- Do not claim tests passed unless the exact code revision was tested.
- Keep `README.md` concise and human-readable; do not move the full engineering ledger into it.
- **Every merged PR increments the 1.0.x patch version by exactly one, including docs-only PRs.** A closed/unmerged PR consumes no number. Before final merge, calculate the next patch from live main; update `src/__init__.py`, the README version header, and the `LEDGER.md` preamble in that same PR. Merge sequentially, synchronize the next branch onto updated main, and rerun exact-head CI. Never assign the same patch number to parallel PRs or let a stale branch lower the version. See Ledger Section 15.
- Open a focused PR with a clear scope and validation report. Verify CI for the exact PR head and then verify post-merge main CI.
- Do not merge a PR while required CI is failing or still running.

### Documentation update contract (single home — other files point here, never restate it)

| Trigger | Home file | What not to do |
| :--- | :--- | :--- |
| Capability / status change (implemented / partial / absent) | `IMPLEMENTATION_STATUS.md` row + code/test pointers | Do not restate the full matrix in `AI_INDEX.md` or `README.md`. |
| New evidence / sample finding / tested hypothesis | `RESEARCH_NOTES.md` (sample hash, TruthVersion, tool version, exact parser stage reached) | Do not copy mutable sample facts into `LEDGER.md` or `IMPLEMENTATION_STATUS.md`. |
| Priority / dependency / exit-criteria change | `ROADMAP.md` | Do not mark roadmap items as implemented in other files. |
| Architecture / API / schema / behavior / test / limitation change | relevant `LEDGER.md` section | — |
| Merged milestone | one row in `LEDGER.md` Section 16 | Do not append milestone narrative to `LEDGER.md`; the PR description owns it. |
| User intent / priority / scope change | `PROJECT_BRIEF.md` | Do not treat intent as an implementation fact. |
| Application version bump | `src/__init__.py` + `README.md` header + `LEDGER.md` preamble in the **same PR** | No other file may hard-code the live version. |
| Navigation / ownership / conflict-resolution change | `AI_INDEX.md` | Do not restate ownership tables elsewhere. |

When in doubt, read the ownership table in `AI_INDEX.md` and put the fact where its "Owns" column says.