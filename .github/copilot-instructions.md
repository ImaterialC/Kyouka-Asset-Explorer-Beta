# Copilot repository instructions

Read `AGENTS.md` first, then use `AI_INDEX.md` to load only task-relevant context.

`LEDGER.md` is an index; detailed current specifications live in `docs/ledger/`. Do not load the full history archive unless investigating a specific past decision or regression.

Inspect current source, tests, branch, PR, and exact-head CI before making claims or edits. Keep user intent, current capability status, research evidence, proposed work, and fixed-defect history in their designated documents. Never treat a roadmap item, old PR, filename match, or numeric ID as proof of current behavior or semantic ownership.

The long-term direction is asset-swap-oriented discovery/replacement. Generic asset replacement/repacking is not currently implemented. Add regression tests for behavior changes, validate the exact revision, and update only the owning documentation file.