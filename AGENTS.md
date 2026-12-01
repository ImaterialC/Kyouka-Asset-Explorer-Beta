# Repository AI Engineering Rules

These rules apply to every AI assistant or coding agent modifying this repository.

## Mandatory preflight

1. Read this file first.
2. Read `README.md` for the human-facing product summary.
3. Read `LEDGER.md` before designing or editing code. At minimum read Sections 1–2, then identify and read only the ledger subsections relevant to the task. Do not load the whole ledger by default.
4. Inspect the current source files and relevant tests. This ledger is an index and technical reference, not a substitute for the actual implementation.
5. When the task concerns a milestone, previous decision, regression, or historical behavior, use Section 16 of `LEDGER.md` to identify and inspect only the relevant pull request(s). Pull requests are the detailed historical record. Never read every closed PR as routine context.

## Token and context discipline

- Do not paste or summarize the entire ledger into the conversation.
- Do not fetch the complete closed-PR archive unless the user explicitly asks for a full historical audit.
- Prefer targeted file reads, exact function ranges, and tests over broad source dumps.
- Separate facts observed in source/tests/PRs from hypotheses and proposed changes.
- Do not repeat setup or repository context already documented here.

## Engineering rules

- Preserve existing behavior unless the requested change requires otherwise.
- Add regression tests for bugs and behavior changes, including failure and cancellation paths.
- Keep raw download success separate from conversion success. A failed conversion must not destroy a valid raw asset.
- Failed download/conversion items must remain visible and retryable. An unrelated successful run must not erase unresolved failures.
- Intentional skips caused by disabled user settings are not failures.
- Preserve the exact File Filter, literal flag, and content profile when retrying a failed conversion.
- Keep parallel work bounded; avoid submitting an unbounded Future for every target.
- Close HTTP sessions and release UnityPy/bundle resources on success, failure, and cancellation.
- Show progress with the current item and a percentage formatted to two decimal places (for example, `100.00%`).
- Avoid unbounded GUI queues, logs, caches, or retained object graphs.
- Do not claim a parser works on a real game file unless that specific file has been parsed successfully. Synthetic tests and CI imports are not proof of real-file compatibility.

## Completion and documentation

- Run the relevant tests first, then the full test suite and compilation/import checks where practical.
- Do not claim tests passed unless the exact code revision was tested.
- Update `LEDGER.md` whenever architecture, behavior, findings, limitations, or meaningful tests change.
- Keep `README.md` concise and human-readable; do not move the full engineering ledger into it.
- Update `src/__init__.py` and `README.md` together when the application version changes. Follow the 1.0.x patch-version policy in Ledger Section 15.
- Open a focused PR with a clear scope and validation report. Verify CI for the exact PR head and then verify post-merge main CI.
- Do not merge a PR while required CI is failing or still running.
