# Active Maintainer Handoff

**Last verified:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta

## Current repository snapshot

- **Main:** `620851f9c504ae19b9960731e078492b309aa697`
- **Application version:** `1.0.60` (`src/__init__.py`)
- **Latest merged PR:** [#95 — Bound unknown-size sound and movie downloads (1.0.60)](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/95)
- **Open development PR:** [#101 — Serialize Master DB updates and isolate per-attempt staging (1.0.61)](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/101), branch `fix/master-db-update-serialization-1.0.61`; exact-head CI is green and the PR is ready for final merge review.
- **Open issues:** [#96](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/96) and [#97](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/97) overlap on the source-aware Master DB → CDN resource map; [#99](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/99) tracks cross-process Master DB update races.
- **Verified CI:** PR #95 exact-head `065340a6629d5fcb2bc40f6b2b5c7f3f3bad08c4` passed Windows and Ubuntu in [run 47175551557](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47175551557). Post-merge main `620851f9c504ae19b9960731e078492b309aa697` passed Windows and Ubuntu in [run 47175897157](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47175897157). PR #101 exact head `5f94d8995d7b2f8221e8995eb42c981f4f016566` passed 443 tests on each platform in [run 47177918080](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47177918080).

This is a recovery snapshot, not a permanent technical specification. Recheck live GitHub branch, PR, issue, and CI state before acting.

## Immediate next step

1. Recheck PR #101's exact head, base, review state, and mergeability; its exact-head Windows and Ubuntu CI are currently green. Merge only that verified head.
2. After merge, verify the new main SHA and post-merge CI, then close Issue #99 as completed.
3. Consolidate the overlapping scope of issues #96 and #97 before building the source-aware Master DB → CDN map. Preserve evidence tiers: a filename/ID candidate is not verified semantic ownership.

## Product priorities and boundaries

- The long-term product goal is a trustworthy source-aware discovery and eventual asset-swap workflow, not simply larger CSV/TSV exports.
- Current Master DB and Unity discovery are partial. Homescreen/Guildhouse dialogue, Skill descriptions/actions, Story scripts, and Monster descriptions have different source relationships; do not invent CDN mappings from numeric IDs.
- Story bundle candidates must be downloaded selectively and their internal TextAsset/object content inspected before semantic ownership is claimed.
- Master-data `.cdb` reader/rebuilder is **not implemented**. The reported 10071800 `0003` experiment still needs exact binary/hash/script reproduction; `0004` and `.sig` remain unclassified. No production writer/signature path is proven.
- Generic Unity TextAsset/MonoBehaviour editing, container rebuilding, and game/runtime acceptance are not implemented. Do not market extraction as asset replacement.
- Keep the Parser Validation Lab read-only until real supplied sample acceptance is recorded.

## Restart procedure

1. Read `AGENTS.md`, then `AI_INDEX.md`.
2. Read the relevant capability row in `IMPLEMENTATION_STATUS.md`.
3. Open only the matching subsystem file linked from `LEDGER.md`.
4. For data/reverse-engineering work, read only the relevant `RESEARCH_NOTES.md` section.
5. For future-work selection, consult `ROADMAP.md` and the source-aware discovery issues.
6. Inspect current source/tests and verify live main, open PRs, and exact-head CI.

Do not load the full technical ledger or historical archive by default. Use `docs/history/ENGINEERING_HISTORY.md` only for a specific historical regression or design decision.

## Version and merge discipline

Every merged PR, including documentation-only PRs, increments the `1.0.x` patch version exactly once. Recalculate from live main before promotion, update `src/__init__.py`, `README.md`, and the `LEDGER.md` revision in the same PR, and never merge a stale branch. Never edit main directly.
