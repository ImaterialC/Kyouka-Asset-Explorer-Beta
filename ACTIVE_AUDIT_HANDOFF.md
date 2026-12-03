# Active Maintainer Handoff

**Last verified:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta

## Current repository snapshot

- **Main:** 620851f9c504ae19b9960731e078492b309aa697
- **Application version:** 1.0.60 (next merged PR increments to 1.0.61)
- **Latest merged PR:** [#95 — Bound unknown-size sound and movie downloads (1.0.60)](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/95)
- **Open PR:** [#98 — Add manifest-scoped Skill icon lookup from Master DB](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/98). Its base is the pre-#95 commit and GitHub reports it is not mergeable; carry it onto current main and rerun exact-head CI before any merge.
- **Open documentation PR:** [#102 — Document Coneshell V3 Qwen2 audit and Phase B gate (1.0.61)](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/102). Exact-head Windows/Ubuntu CI is pending; do not merge until both jobs pass.
- **Open research issues:** [#97 — Source-aware Master DB to CDN resource map](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/97); [#100 — Phase B gate for Coneshell V3](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100).
- **Main CI:** post-merge validation run [47175897157](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47175897157) passed Ubuntu and Windows. Repository backup run [47175897069](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47175897069) passed.
- **Current documentation work:** branch docs/coneshell-v3-phase-b-gate-1.0.61, based on the main commit above. It updates CDB evidence, roadmap, status, research synthesis, AI routing, and version metadata. It does not implement a CDB reader.

This is a recovery snapshot, not a permanent technical specification. Recheck GitHub before acting because branch, PR, and CI state can change.

## Current research next step

- Complete Phase B Issue #100. The Qwen2 audit source-verifies much of the V3 cryptographic layout but rejects the supplied CLI for integration due to fail-open hash/RSA/SQLite outcomes, unbounded LZ4, signed-prefix mismatch, and path/output safety gaps.
- Obtain the revised exact Qwen source, dependencies, fixtures, and CLI matrix; pass an independent source/security review; independently replay the exact Windows 10071800 0003 input/output hashes; reconcile the six named SQL exports; then require explicit GPT-6 Phase C approval against the current main SHA.
- Keep Kyouka CDB reader status **Not implemented** and .cdb/.sig unsupported in Parser Validation Lab. Keep 0004 and detached .sig opaque. No reader code, dependency, writer, or Apply/Replace path until the gate closes.
- See RESEARCH_NOTES.md Section 13, docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md Section 9, the Qwen2 audit, and ROADMAP.md Priority 0.

## Restart procedure

1. Read AGENTS.md, then AI_INDEX.md.
2. Read the relevant capability row in IMPLEMENTATION_STATUS.md.
3. Open only the matching subsystem file linked from LEDGER.md.
4. For data/reverse-engineering work, read only the relevant RESEARCH_NOTES.md section.
5. For future-work selection, consult ROADMAP.md.
6. Inspect current source/tests and verify live main, open PRs, and exact-head CI.

Do not load the full technical ledger or historical archive by default. Use docs/history/ENGINEERING_HISTORY.md only for a specific historical regression or design decision.

## Version and merge discipline

Every merged PR, including documentation-only PRs, increments the 1.0.x patch version exactly once. Recalculate from live main before promotion, update src/__init__.py, README.md, and the LEDGER.md revision in the same PR, and never merge a stale branch. Never edit main directly.
