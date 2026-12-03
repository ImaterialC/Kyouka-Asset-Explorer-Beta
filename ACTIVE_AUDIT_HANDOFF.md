# Active Maintainer Handoff

**Last verified:** 2026-12-03 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta

## Current repository snapshot

- **Main:** `b2074c28e3e6b2dd85fb3577def5f00ca523faeb`
- **Application version:** `1.0.42`
- **Latest merged PR:** [#75 — downloader temporary-file isolation and HTTP retry classification](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/75)
- **Open PRs:** none observed at verification time.
- **Open issues:** none observed at verification time.
- **Exact-main CI:** both Windows and Ubuntu validation jobs passed in push workflows 47014942095 and 47014131761.

This is a short recovery snapshot, not a permanent technical specification. Recheck GitHub before acting because branch, PR, and CI state can change.

## Restart procedure

1. Read `AGENTS.md`, then `AI_INDEX.md`.
2. Read the relevant capability row in `IMPLEMENTATION_STATUS.md`.
3. Open only the matching subsystem file linked from `LEDGER.md`.
4. For data/reverse-engineering work, read only the relevant `RESEARCH_NOTES.md` section.
5. For future-work selection, consult `ROADMAP.md`.
6. Inspect current source/tests and verify live main, open PRs, and exact-head CI.

Do not load the full technical ledger or historical archive by default. Use `docs/history/ENGINEERING_HISTORY.md` only for a specific historical regression or design decision.

## Version and merge discipline

Every merged PR, including documentation-only PRs, increments the `1.0.x` patch version exactly once. Recalculate from live main before promotion, update `src/__init__.py`, README, and the ledger revision in the same PR, and never merge a stale branch. Never edit main directly.