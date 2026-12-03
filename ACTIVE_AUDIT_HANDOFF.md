# Active Maintainer Handoff

**Last verified:** 2026-12-03 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta

## Current repository snapshot

- **Main:** `be9f183a7b6772d2934f502a9f5876ab63601267`
- **Application version:** `1.0.44` (next merged PR increments to `1.0.45`)
- **Latest merged PR:** [#77 — Documentation consistency audit and handoff synchronization (1.0.44)](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/77)
- **Open PRs:** none observed after PR #77 merged.
- **Open issues:** none observed at verification time.
- **Verified CI:** PR #77 exact-head `1e7c9254a97831db4304f7c765fd9758641dcc27` passed Ubuntu and Windows in run [47030183258](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47030183258). Post-merge `main` commit `be9f183a7b6772d2934f502a9f5876ab63601267` passed Ubuntu and Windows in push run [47032710931](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47032710931); repository backup run [47032710999](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47032710999) also succeeded. Recheck live GitHub state before any merge.

This is a short recovery snapshot, not a permanent technical specification. Recheck GitHub before acting because branch, PR, and CI state can change.

## Current research next step

- Reproduce the Qwen1 Windows 10071800 0003 result from its exact clean-room script and input SHA-256 before implementing a production reader. Keep CDB reader status **not implemented** until code is in Kyouka with tests.
- Treat 0004 and its .sig companion as opaque. Do not begin writer or asset-swap work without a verified format-specific write/signature path and separate runtime acceptance.
- See `RESEARCH_NOTES.md` Section 12, `docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md`, and `ROADMAP.md` Priority 0.

## Restart procedure

1. Read `AGENTS.md`, then `AI_INDEX.md`.
2. Read the relevant capability row in `IMPLEMENTATION_STATUS.md`.
3. Open only the matching subsystem file linked from `LEDGER.md`.
4. For data/reverse-engineering work, read only the relevant `RESEARCH_NOTES.md` section.
5. For future-work selection, consult `ROADMAP.md`.
6. Inspect current source/tests and verify live main, open PRs, and exact-head CI.

Do not load the full technical ledger or historical archive by default. Use `docs/history/ENGINEERING_HISTORY.md` only for a specific historical regression or design decision.

## Version and merge discipline

Every merged PR, including documentation-only PRs, increments the `1.0.x` patch version exactly once. Recalculate from live main before promotion, update `src/__init__.py`, `README.md`, and the `LEDGER.md` revision in the same PR, and never merge a stale branch. Never edit main directly.
