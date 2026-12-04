# Active Maintainer Handoff

**Last refreshed:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
**Verified main:** application **1.0.86**, commit `f9542ae75d1a065b803c7f80b0f42d40c4ffb98e`  
**Recently merged:** PR #130 — raw Master Data CDB/.sig acquisition Stage A.  
**Current work:** restore the sample-specific Story 1236001 DB-row comparison and synchronize evidence documentation as application **1.0.87**.

## Repository state and discrepancy

- PR #130 is merged; its merge commit `3b2c019aaea9843b3e8df54e7e3d25cbacd20b9b` is the parent of current main.
- A later main commit `f9542ae75d1a065b803c7f80b0f42d40c4ffb98e` adds a research installer binary. Current main still reports version 1.0.86.
- GitHub marks PR #129 merged at `6b0a3382c2a3843eca52ec599170aa93d3e96475`, but that merge commit is not in the current main ancestry. The test and its updated evidence documentation are absent from current main. Do not assume a PR's merged flag proves its contents remain on the current branch.
- The earlier documentation synchronization PR #131 was closed without merge. Do not treat its branch as an integration source; its diff diverged substantially from current main.
- Current main quality checks and backup workflow triggered by `f9542ae` completed successfully. That does not restore the missing Story comparison.

## Verified Story 1236001 evidence

- Supplied DB copy: 52,756,480 bytes; SHA-256 `63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e`; SQLite `quick_check=ok`, `user_version=0`, `application_id=0`. TruthVersion is not authenticated.
- Row: `story_detail.story_id=1236001`, `requirement_id=123601`, `story_group_id=1236`, title `トモ（ハロウィン） 第1話`, subtitle `仮装少女の人助け`.
- Committed bundle: `1236001.unity3d`, 19,623 bytes; MD5 `4eae5c720b427b775882fadfd55a3b59`; SHA-256 `25904609e52a037e1306dc36154223b9466950827c4f9cbaa1853b19fe1ae05c`.
- PR #129's exact-head workflow passed 497 tests on Ubuntu and 497 on Windows (one skipped each). Its regression loads the bundle with UnityPy, decodes the Story TextAsset, and compares TITLE/SITUATION with frozen values transcribed from the hashed DB row. CI does not open or query the DB binary. This is sample-level evidence, not a version-certified or universal DB↔CDN relation.

## Active priorities

1. Restore the PR #129 Story 1236001 comparison test and evidence updates onto current main; validate the exact new PR head on Windows and Ubuntu before merge.
2. Continue Issue #96 source-aware DB→CDN mapping across Story IDs and other families. Preserve DB table/key/field, TruthVersion/platform, manifest/path, pool token, expected size, manifest MD5, local hashes, Unity object/field/Path ID. Do not infer semantic ownership from numeric or filename coincidences.
3. Run Kyouka's Stage A CDB/.sig acquisition on a network-capable machine and record exact manifest identity, expected size/MD5, actual size/MD5/SHA-256, and byte preservation.
4. Issue #100 CDB reader gate: Phase B Gate 3 full SQL reconciliation and Gate 4 independent security review remain open. Phase C is not authorized.

## Product boundaries

Kyouka is the original-source datamining stage. Misora-Editor is the separate Story-only editor; PriconneRe-TL is the downstream translation/runtime and asset-swap project. Kyouka does not run CAT, edit/repack assets, Apply/Replace, or deploy into the game.

## Engineering rules

- Read `AGENTS.md` and `AI_INDEX.md`; verify live GitHub state, source, tests, and exact-head CI.
- Work on branches and focused PRs; do not force-push or modify `main` directly.
- Every merged PR, including documentation-only work, increments `1.0.x` once and synchronizes app, README, and ledger versions.
- Keep raw files on parser/converter failure, previews bounded, and source evidence explicit.
- A failed fetch is an access limitation, not proof a resource does not exist.
- Keep .cdb/.sig opaque in Parser Lab. No CDB writer/repack/signature-generation path belongs in Kyouka.
