# Copilot repository instructions

Before any code change, follow the mandatory preflight and engineering rules in the repository-root `AGENTS.md`.

In particular: read the relevant parts of `LEDGER.md` before development; use Ledger Section 16 to inspect only relevant historical PRs when needed; never load the whole ledger or every closed PR by default.

Inspect current source and tests before editing. Keep download and conversion failures separately retryable, preserve user filters on retry, bound parallel scheduling and GUI memory, release resources on all paths, and report per-item progress with two decimal places. Add regression tests and update the ledger for every meaningful behavior or finding. Do not claim validation that has not run on the exact code revision.
