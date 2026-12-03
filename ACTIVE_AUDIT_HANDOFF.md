# Active Maintainer Handoff

**Last verified:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta

## Current repository snapshot

- **Main:** 207c641657f3ca5b03d4b467b98472c2217efbd2
- **Application version:** 1.0.61
- **Latest merged PR:** [#101 — Serialize Master DB updates and isolate per-attempt staging (1.0.61)](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/101)
- **Open research issues:** [#96 — Source-aware Master DB to CDN resource map](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/96); [#100 — Phase B gate for Coneshell V3](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100).
- **Closed/superseded work:** #97 is closed as overlapping/duplicate source-map scope; #99 was closed after the PR #101 race/staging fix; PR #98 was closed because its branch was based on pre-1.0.60 main and was not mergeable.
- **Verified main CI:** post-merge main commit passed Ubuntu and Windows in run [47179226778](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47179226778). Repository backup run [47179226625](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47179226625) passed.
- **Current documentation work:** branch \`docs/qwen2-coneshell-phase-b-1.0.62\`, based on main commit above. It updates Qwen2 CDB evidence, the Phase B roadmap, implementation status, AI routing, synthesis and handoff. It does not add a CDB reader to Kyouka.

This is a recovery snapshot, not a permanent technical specification. Recheck live GitHub branch, PR, issue, and CI state before acting.

## Current research next step

- Complete Phase B Issue #100. The Qwen2 audit source-verifies much of the V3 cryptographic layout but rejects the supplied CLI for integration due to fail-open hash/RSA/SQLite outcomes, unbounded LZ4, signed-prefix mismatch, certificate parity and path/output safety gaps.
- A separate research-only Python candidate has been prepared outside the Kyouka Beta repository. It has 31 passing synthetic tests on Linux only. It has not passed Windows validation, independent source/security review, or exact Windows CDB/tally replay. Treat it as a candidate test artifact, not as Phase B acceptance or a Kyouka capability.
- Obtain independent source/security review, run tests on Windows and Linux, independently replay the exact Windows 10071800 0003 input/output hashes with RSA and AES-GCM separately reported, and reconcile the six named SQL exports against the 2,024 hashed SQLite tables.
- Require explicit GPT-6 Phase C approval against the then-current main SHA and next patch version before any CDB reader code/dependency is added to Kyouka.
- Keep Kyouka CDB reader status **Not implemented** and .cdb / .sig unsupported in Parser Validation Lab. Keep 0004.cdb and detached .sig opaque. No writer, signature generation, edit/repack, or Apply/Replace path is authorized.
- See \`RESEARCH_NOTES.md\` Section 13, \`docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md\` Section 9, the Qwen2 audit, and \`ROADMAP.md\` Priority 0.

## Product priorities and boundaries

- The long-term goal is source-aware CDN datamining and eventual asset swapping, not larger CSV/TSV exports or generic filename search.
- Homescreen/Guildhouse dialogue and Skill definitions/actions are Master DB text in the current dataset evidence; related voice/icon CDN files are supporting assets. Story bundles require internal object/text proof. No direct Monster text bundle relation is established.
- Master DB text, CDN filename candidates, and text inside local Unity bundles remain separate evidence sources. Preserve source provenance and evidence level.
- No implicit full-CDN download. Preview a bounded target set and acquire selected exact CDN entries only.
- Do not infer game acceptance, CDB writer, generic Unity editor, or asset replacement from successful download, decryption, or extraction.

## Restart procedure

1. Read \`AGENTS.md\`, then \`AI_INDEX.md\`.
2. Read the relevant capability row in \`IMPLEMENTATION_STATUS.md\`.
3. Open only the matching subsystem file linked from \`LEDGER.md\`.
4. For data/reverse-engineering work, read only the relevant \`RESEARCH_NOTES.md\` section.
5. For future-work selection, consult \`ROADMAP.md\` and issues #96/#100.
6. Inspect current source/tests and verify live main, open PRs, and exact-head CI.

Do not load the full technical ledger or historical archive by default. Use \`docs/history/ENGINEERING_HISTORY.md\` only for a specific historical regression or design decision.

## Version and merge discipline

Every merged PR, including documentation-only PRs, increments the 1.0.x patch version exactly once. Recalculate from live main before promotion, update \`src/__init__.py\`, \`README.md\`, and the \`LEDGER.md\` revision in the same PR, and never merge a stale branch. Never edit main directly.
