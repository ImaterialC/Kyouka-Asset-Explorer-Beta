# Copilot repository instructions

Before any code change, follow the mandatory preflight and engineering rules in the repository-root `AGENTS.md`.

Start with `AI_INDEX.md` and use its task-routing table. Read only the relevant project brief, implementation status, research notes, roadmap, and `LEDGER.md` sections. Do not load every document or every closed PR by default.

Keep user intent, implemented behavior, research evidence, and proposed work separate. The user's primary long-term direction is asset-swap-oriented discovery/replacement; generic asset replacement/repacking is not currently implemented in Kyouka. Master DB text, CDN filename candidates, and Unity object text are separate evidence sources.

Inspect current source and tests before editing. Keep download and conversion failures separately retryable, preserve user filters on retry, bound parallel scheduling and GUI memory, release resources on all paths, and report per-item progress with two decimal places. Add regression tests and update the correct documentation files. Do not claim validation that has not run on the exact code revision.
