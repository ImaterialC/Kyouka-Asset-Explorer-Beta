# Active Maintainer Handoff

**Last refreshed:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
**Verified pre-sync main:** application **1.0.87**, commit `7bc0df1beb77dd37e8123a9bf2f475de1eefcd8e`  
**Latest completed integration:** PR #132 — restored Story 1236001 DB-row-value comparison.  
**Post-purge maintenance:** exact path-scoped ignore rules and a 1.0.88 documentation/version sync are proposed in this PR.

## Repository and PR state

- PR #130 merged raw Master Data CDB/.sig acquisition Stage A (application 1.0.86; merge commit `3b2c019aaea9843b3e8df54e7e3d25cbacd20b9b`). This is acquisition only; Kyouka-run live CDN acceptance remains pending.
- PR #132 merged at `7bc0df1beb77dd37e8123a9bf2f475de1eefcd8e`, directly on the rewritten `f9542ae75d1a065b803c7f80b0f42d40c4ffb98e` baseline. It restored the Story 1236001 comparison test and evidence after the earlier PR #129 merge commit was no longer in the rewritten main ancestry.
- PR #129 remains marked merged by GitHub, but its former merge commit is not part of the rewritten main history. The needed test/evidence content is restored by PR #132; do not rebase old pre-rewrite branches onto current main with a merge commit.
- PR #131 was closed without merge. Do not use its branch as an integration source.
- At the verified base snapshot there were no open PRs. The PR in which this handoff is updated is a new post-purge maintenance change.

## Licensed-file history purge

The Project Lead confirmed that the rewrite targeted **exactly seven paths under `sample/`**: two game runtime files and five Master Data/CDB-related files. The local operation used `git-filter-repo --invert-paths --force`, then attempted force-pushes of all local branches and tags.

- All seven specified paths were checked against GitHub `main` at the verified base and each returned 404 (absent).
- This maintenance PR adds exact path-scoped `.gitignore` rules for those seven paths only. It does not ignore the whole `sample/` directory or delete other samples.
- The GitHub Actions workflows associated with PR #132 passed after integration: quality workflow `47353797556` passed Windows and Ubuntu (497 tests, one skip on each); backup workflow `47353797506` succeeded.
- A successful branch/tag force-push does not by itself prove that GitHub cached commit views, hidden pull-request references, forks, or other people's clones no longer retain old objects. GitHub's documented next step for complete removal of qualifying sensitive/intellectual-property material is a Support request with the affected PR references and the first changed commit IDs from the rewrite. See the [GitHub sensitive-data removal guide](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository).

## Story 1236001 evidence

- Supplied DB copy: 52,756,480 bytes; SHA-256 `63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e`; SQLite `quick_check=ok`, `user_version=0`, `application_id=0`. Its TruthVersion is not authenticated.
- Row: `story_detail.story_id=1236001`, `requirement_id=123601`, `story_group_id=1236`, title `トモ（ハロウィン） 第1話`, subtitle `仮装少女の人助け`.
- Committed bundle: `1236001.unity3d`, 19,623 bytes; MD5 `4eae5c720b427b775882fadfd55a3b59`; SHA-256 `25904609e52a037e1306dc36154223b9466950827c4f9cbaa1853b19fe1ae05c`.
- CI opens the bundle with UnityPy, decodes the raw Story command stream, and compares TITLE/SITUATION to frozen values from that DB row. CI does **not** vendor or query the SQLite database; this is sample-level semantic evidence, not a universal DB↔CDN mapping or authenticated TruthVersion relation.

## Active priorities

1. Continue Issue #96 source-aware DB→CDN mapping across additional Story IDs and other content families. Preserve DB table/key/field, TruthVersion/platform, manifest/path, pool token, expected size, manifest MD5, local hashes, Unity object/field/Path ID. Do not infer semantic ownership from numeric or filename coincidences.
2. Exercise Stage A on a network-capable machine and record exact live manifest identity, expected size/MD5, downloaded size/MD5/SHA-256, and byte preservation. A passing synthetic CI suite is not proof of a live CDN acquisition.
3. Issue #100 CDB Phase B Gate 3 full SQL reconciliation and Gate 4 independent security review remain open. Phase C is not authorized. Keep CDB and .sig opaque in Parser Lab; no CDB writer, signature generation, edit, or repack path belongs in Kyouka.

## Product boundaries

Kyouka is the original-source datamining/acquisition/inspection stage. Misora-Editor is the separate Story-only editor. PriconneRe-TL is the downstream translation/runtime and asset-swap project. Kyouka does not run CAT, edit/repack assets, Apply/Replace, or deploy into the game.

## Engineering rules

- Read `AGENTS.md` and `AI_INDEX.md`; verify live GitHub state, source, tests, and exact-head CI.
- Work on branches and focused PRs; do not force-push or modify `main` directly for routine changes.
- Every merged PR, including documentation-only PRs, increments `1.0.x` once and synchronizes app, README, and ledger versions.
- Keep raw files on parser/converter failure, previews bounded, and source evidence explicit.
- A failed fetch is an access limitation, not proof a resource does not exist.
- Keep .cdb/.sig opaque in Parser Lab. No CDB writer/repack/signature-generation path belongs in Kyouka.
