# Active Maintainer Handoff

**Last refreshed:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
**Verified main at refresh:** application **1.0.87**, commit `6b0a3382c2a3843eca52ec599170aa93d3e96475`  
**Recently merged:** PR #130 — Stage A raw Master Data CDB/.sig acquisition; PR #129 — sample-specific Story 1236001 payload comparison with pinned Master DB row values.  
**Open PRs at refresh:** none. A follow-up metadata synchronization proposes **1.0.88**.

## Current implementation checkpoints

- Main contains three committed Story samples, including `1236001.unity3d` (19,623 bytes; MD5 `4eae5c720b427b775882fadfd55a3b59`; SHA-256 `25904609e52a037e1306dc36154223b9466950827c4f9cbaa1853b19fe1ae05c`).
- The source Master DB copy is 52,756,480 bytes; SHA-256 `63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e`; SQLite `quick_check=ok`, `user_version=0`, `application_id=0`. Its TruthVersion is not authenticated.
- The Story 1236001 regression decodes the Unity TextAsset and compares TITLE/SITUATION to pinned row values from that hashed DB copy. The DB binary is not in the repository or queried by CI; the test is a pinned row-value oracle, not an automated SQLite↔Unity integration test.
- PR #129 exact-head CI passed 497 tests with one skip on both Ubuntu and Windows (workflow [47349765645](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47349765645)).
- Stage A is integrated by PR #130. Kyouka-run live CDB acquisition and the actual CDN binary SHA-256 remain unverified from this environment.

## Active priorities

1. Broaden Story parser command-family and TruthVersion coverage without claiming universal support.
2. Continue Issue #96 source-aware DB→CDN mapping; the Story 1236001 evidence is sample-specific.
3. Obtain network-capable Stage A CDB/.sig acquisitions with manifest/platform/TruthVersion, expected size/MD5, actual size/MD5/SHA-256, and byte-preservation evidence.
4. Issue #100 CDB reader gate: Phase B Gate 3 full SQL reconciliation and Gate 4 independent security review remain open. Phase C is not authorized.

## Product boundaries

Kyouka is the original-source datamining stage. Misora-Editor is the separate Story-only editor; PriconneRe-TL is the downstream translation/runtime and asset-swap project. Kyouka does not run CAT, edit/repack assets, Apply/Replace, or deploy into the game.

## Engineering rules

- Read `AGENTS.md` and `AI_INDEX.md`; verify live GitHub state, source, tests, and exact-head CI.
- Work on branches and focused PRs; do not force-push or modify `main` directly.
- Every merged PR, including documentation-only work, increments `1.0.x` exactly once and synchronizes app, README, and ledger versions.
- Keep raw files on parser/converter failure, previews bounded, and source evidence explicit.
- A failed fetch is an access limitation, not proof a resource does not exist.
- Keep .cdb/.sig opaque in Parser Lab. No CDB writer/repack/signature-generation path belongs in Kyouka.
