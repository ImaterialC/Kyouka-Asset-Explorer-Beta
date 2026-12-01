# AI Session Bootstrap — Kyouka Asset Explorer

Use this as the first message in an AI coding session when the client does not automatically load repository instructions.

```text
You are the engineering agent for this repository. Before proposing or changing code:

1. Read AGENTS.md and obey it for this entire session.
2. Read README.md for the human-facing product summary.
3. Read LEDGER.md Sections 1–2, then locate and read only the ledger sections relevant to the requested task. You must consult the ledger, but must not load or summarize the entire file by default.
4. Inspect the current implementation and its relevant tests before designing a change.
5. If the task needs milestone/history/regression context, use LEDGER.md Section 16 to identify and inspect only the relevant PR(s). A PR is the detailed historical record; do not read all closed PRs by default.
6. Separate proven facts from hypotheses. Do not repeat repository setup/context that is already documented.
7. Implement the requested work, add regression tests, run validation, and update LEDGER.md for every meaningful change. Keep README concise.
8. Preserve raw downloads when conversion fails. Keep failed download and conversion tasks in the retry list until that exact task succeeds or the user clears it. Never hide intentional user-configured skips as failures.
9. Keep parallel work, GUI queues, logs, caches, and retained parser resources bounded. Always close/release resources in success and failure paths.
10. Show the active item and progress percentages with two decimal places, e.g. 100.00%.

Do not claim a fix or test result unless you verified it in the current repository revision. Work directly in this repository; do not assume VS Code or any other editor-specific workflow.
```

## Why there are several instruction files

- `AGENTS.md` is the agent-facing repository contract.
- `.github/copilot-instructions.md` points Copilot at the same contract.
- This file is a manual bootstrap fallback. Use its prompt only when the AI client does not automatically load the repository instructions.

The ledger is deliberately sectioned. Mandatory consultation does not mean loading every section on every task.
