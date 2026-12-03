# Active Maintainer Handoff

**Last verified:** 2026-12-03 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta

## Current repository snapshot

- **Main:** `1d21d223ea39c066db82e24f679c86fe7ed6dba5`
- **Application version:** `1.0.43` (next merged PR increments to `1.0.44` while `main` remains at `1.0.43`)
- **Latest merged PR:** [#76 — Restructure AI documentation and split technical ledger (1.0.43)](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/76)
- **Open PRs:** none observed on `main` prior to opening the `1.0.44` consistency-repair PR.
- **Open issues:** none observed at verification time.
- **Verified CI:** PR #76 exact-head `311e676ebe28fce037961474876236e8b071947d` passed both `Validate (windows-latest)` and `Validate (ubuntu-latest)` in run [47021825094](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47021825094). Previous code-change main commit `b2074c28e3e6b2dd85fb3577def5f00ca523faeb` (PR #75, `1.0.42`) passed Windows and Ubuntu push runs [47014942095](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47014942095) and [47014131761](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47014131761). Re-verify exact-head and post-merge CI on live GitHub before any merge.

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

Every merged PR, including documentation-only PRs, increments the `1.0.x` patch version exactly once. Recalculate from live main before promotion, update `src/__init__.py`, `README.md`, and the `LEDGER.md` revision in the same PR, and never merge a stale branch. Never edit main directly.
