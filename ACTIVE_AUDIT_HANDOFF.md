# Active Maintainer Audit — Verified Handoff

Last verified: 2026-12-03 (Asia/Jakarta)  
Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
Authority: current source, tests, GitHub PR heads, exact-head Actions, and AGENTS.md. Historical chats and AI reports are leads, not proof.

> CURRENT MAIN: 915e2bc73ef346bc8359e699d3f1f257dc9bc09a — application 1.0.26 (PR #59 merged).  
> Latest merged code fix: PR #58, application 1.0.25, resilient malformed-row parsing in AssetBundle/Sound/Movie manifests.  
> Latest docs-only merge: PR #59, application 1.0.26, consolidated audit handoff and corrected Ledger.  
> PR #59 exact-head pull_request checks passed Ubuntu/Windows (run #46977333525). Main post-PR59 Python quality run #46977651835 subsequently passed on Ubuntu and Windows.

## 1. Mandatory restart

1. Read AGENTS.md, then AI_INDEX.md.
2. Read this handoff for active audit state.
3. Read LEDGER.md Section 16 for merge history and Sections 27–33 for the verified reliability fixes.
4. Re-query live main, PR heads/bases, reviews, and exact-head CI before any change or merge.
5. Current source and tests decide behavior; reports and handoff are navigation, not proof.

## 2. Current main and sequential patch history

| PR | Version | Scope | Merge commit |
|---|---:|---|---|
| #39 | 1.0.20 | Manifest handoff, Delta review, Help | 6dbc298acee77b8fc0b3b03d3ca80d512ac05fc4 |
| #40 | 1.0.21 | Path containment, CDN identity, Master DB refresh ordering, worker-local version sessions | 12cc07023ebc8867fabcbff8516402825ede9b0e |
| #45 | 1.0.22 | Spine default-base cache per output directory | 72837af0b7c8d8d2f160912ac7b8cb29a3a15597 |
| #41 | 1.0.23 | Save CDN Path in presets | 823df3dd3caf36de920c3f709be8661c37a0ed6 |
| #44 | 1.0.24 | Stop streaming when positive declared size is exceeded | 6224f067f74227ba952c93f709be8661c37a0ed6 |
| #58 | 1.0.25 | Resilient malformed CDN manifest rows | e28c758523ba75bb9bd33108383c7de122734a28 |
| #59 | 1.0.26 | Docs-only audit handoff and Ledger continuity | 915e2bc73ef346bc8359e699d3f1f257dc9bc09a |

Every merged PR, including docs-only, increments patch exactly one. The next merged PR must use 1.0.27 only while main remains 1.0.26. Update src/__init__.py, README version header, and LEDGER preamble in the same PR. Recalculate immediately before merge. Do not reserve patch numbers for parallel Drafts. Never edit main directly.

## 3. Cross-AI reports

Reviewed:
- Gemini: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Gemini.md
- Grox: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Grox.md
- Perplexity: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Perplexity.md
- Qwen: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Qwen.md

The reports overlap heavily: Gemini grouped 16 areas, Perplexity 64 clusters, Qwen 32 items, while Grox emphasized security, pipeline integrity and operations. Do not sum those as unique bugs. Most reports targeted the old main baseline 70476bd... / version 1.0.19. PR #39/#40 and later merges already resolved several items. GPT PR #39 and #40 are merged, not pending.

## 4. Open PR queue — snapshot, re-query before acting

Original PRs #42–#57 were open and Draft at the last live check. Most are based on old main 70476bd...; #55/#56 use an intermediate base 823df3...; #57 is stacked on old PR #55. PR #60 is the new retry-integrity candidate created from current main 1.0.26. Previous CI does not validate a new rebased head.

| PR | Scope | Exact-head evidence on old branch | Next gate |
|---|---|---|---|
| #42 | AssetBundle content MD5, manifest name, TruthVersion; malformed failed-task queue protection | 2896a036... push + PR CI passed Ubuntu/Windows | Re-applied to this current-main branch; validate final head, then create replacement PR |
| #60 | Re-applied retry-integrity fix on current main 1.0.26; candidate app version 1.0.27 | Branch fix/retry-provenance-queue-safety; final exact-head CI pending | Review current PR #60 head; do not reuse the stale #42 branch |
| #43 | Reliable GUI control-event queue and callback resilience | 565c6ff...; stale base | Sync, CI, manual GUI complete/error/cancel checks |
| #46 | Reject positive truncated Story arguments | 5502b9e... synthetic tests | Sync, CI, real Story fixture before changing semantics further |
| #47 | Validate image formats/output paths and config values | a2912de...; stale base | Sync, config compatibility tests and CI |
| #48 | Spreadsheet-safe CSV/TSV translation export | c2c7ec2...; stale base | Sync, CI, inspect actual dangerous cell exports |
| #49 | HTTPS redirect and declared-size Master DB updater protection | 6f32318... old-head push/PR CI passed | Keep Draft: private/loopback HTTPS redirects and unknown-size absolute cap remain unresolved |
| #50 | Preserve CDN raw path identity for Metadata/Unity correlation | 674aba4...; stale base | Sync, CI, representative metadata/bundle check |
| #51 | Persist re-index after text scanner version change | 2814666...; stale base | Sync; verify DB scanner version is updated and survives restart |
| #52 | Prevent AWB subsong WAV overwrites | fb4fe30...; stale base | Sync, CI, test real multi-subsong AWB |
| #53 | Preserve Delta state and tolerate retired Master DB tables | 2b3e1f2... push CI passed after audit changes; exact PR workflow not confirmed | Sync, verify PR workflow and failure paths |
| #54 | Per-bundle object ordinal identity / schema v4 migration | 726d68d... push + PR CI passed Ubuntu/Windows after audit fixes | Sync; test v1–v3 migration and rollback under injected failure |
| #55 | Lazy Unity object payload reads | 24eaf8b... old-head push + PR CI passed | Sync and rerun; large-bundle profiling and Windows extraction/corrupt-object tests |
| #56 | CYSP count and varint bounds | 5ead960... old-head push + PR CI passed | Sync and rerun; real game CYSP and target viewer/runtime check |
| #57 | Windows-invalid/reserved output path components | fe19276... old-head push + PR CI passed; stacked on old #55 | Keep stacked; resync after #55 and manually test Windows GUI/CLI |

A GitHub mergeable flag does not mean a branch is up to date. Sync one PR at a time, inspect the new diff for accidental rollback, and rerun exact-head Ubuntu/Windows CI after the final version/docs commit.

## 5. Verified findings and disposition

### Fixed in merged main

- #39/#40: Delta enum/profile and manifest handoff; CDN raw-path vs local-output-path identity; path containment; Master DB cache closed before replacement; error callback wired; per-thread version probe sessions.
- #41: saved presets retain CDN Path filters, preventing silent broadening to all CDN paths.
- #45: Spine default-base cache is instance-scoped rather than shared across output directories. Same-instance changed-file revalidation remains a separate concern.
- #44: downloads stop when received data exceeds a positive trusted declared size. It does not cap unknown-size responses.
- #58: malformed/short rows, blank asset paths, invalid sizes, and negative sizes are skipped with warnings in AssetBundle/Sound/Movie manifest readers; later valid rows continue to load. Synthetic fixture coverage; no real malformed CDN sample was available.

### Retry integrity: candidate being re-applied on this branch (not main yet)

- Main omitted AssetBundle content MD5, manifest name, and TruthVersion from failed retry records/reconstruction.
- Main treated unreadable JSON, invalid roots, and malformed non-object list entries as empty/filtered queues. A later save could destroy unresolved retries.
- This branch persists/restores those fields, includes content MD5, manifest and TruthVersion in failure identity, and refuses to overwrite malformed queues. Original bytes remain unchanged.
- GUI table refresh now shows a recovery-needed status and logs the error; the Retry button displays a recovery dialog and refuses to launch a worker when the queue is corrupt.
- New PR and exact-head CI are pending after all source/test/docs/version commits.

### Other open candidate defects

- #51 stale text-scanner inventory records can be skipped rather than re-indexed and persisted.
- #52 AWB subsong names stripped after semicolon can overwrite earlier tracks.
- #53 malformed Delta state can be normalized to empty queues; missing/retired DB tables can abort all exports.
- #54 Path ID alone is not unique across SerializedFiles; schema v4 uses a per-bundle ordinal. Audit added BEGIN IMMEDIATE before schema rebuild and corrected test sqlite row_factory. Migration remains high risk.
- #55 eager Unity object reads can consume unnecessary memory; lazy reads need real profiling.
- #56 CYSP serialization bounds need real game/runtime validation.
- #57 Windows reserved device names and invalid path components need manual acceptance.

## 6. Residual risks / hypotheses

- PR #49 redirect SSRF: HTTPS redirects may still reach private/loopback/link-local destinations; DNS rebinding policy is not addressed.
- Unknown-size downloads have no absolute cap. Measure legitimate large bundle and Master DB distributions before selecting limits.
- Story zero-argument command, speaker/TAG grouping and print concatenation semantics are not proven without real fixtures.
- MDB.c exposes a raw cursor outside the lock, but no in-repository caller was identified; a real race is not established.
- Downloader retry logic can retry permanent HTTP 4xx; classify transient vs permanent failures in a focused follow-up.
- Downloader .part names based on destination + thread ID may collide across processes or independent downloader instances; reproduce first.
- GUI shutdown may leave process-pool/subprocess work alive; reproduce on Windows with lifecycle tests.
- Local converter output hierarchy was reported but not verified against intended UX.
- No production module was proven dead. Do not remove compatibility launchers, examples or indirectly imported modules merely because they lack an obvious entry point.

## 7. Audit actions

- PR #42 original branch: fixed missing patch import and added fail-closed validation for malformed non-object queue entries. Old branch exact-head push and PR CI passed at 2896a036...
- PR #53: test patch import fixed; malformed state fields now raise before overwrite. Push CI passed at recorded head; exact PR workflow requires confirmation after sync.
- PR #54: test helper now uses sqlite3.Row; BEGIN IMMEDIATE added before schema v4 rebuild. Exact push and PR workflows passed Ubuntu/Windows at recorded head.
- Current retry branch re-applies #42 on main 1.0.26; candidate version 1.0.27. Exact CI pending.
- PR #58 merged version 1.0.25 after exact-head push/PR CI passed.
- PR #59 merged version 1.0.26; the active handoff and Ledger were consolidated.

## 8. Recommended continuation order

1. Finish the current retry-integrity branch and require exact-head Ubuntu/Windows push and pull_request CI.
2. PR #54 next: add migration failure/rollback coverage using v1/v2/v3 DB fixtures before merge.
3. Sync #50/#51/#52 individually, reviewing schema/data dependencies.
4. Sync #43/#46/#47/#48 one at a time; manual GUI for #43, real Story fixture for #46, backward-compatible config tests for #47, real exports for #48.
5. Keep #49 Draft until redirect and unknown-size policies are resolved.
6. Integrate #55 before #57; require large-bundle profiling and Windows GUI/CLI tests.
7. Keep #56 pending real CYSP extraction and target viewer/runtime validation.
8. After each merge, re-query main and CI before starting the next integration.

## 9. Merge checklist

- [ ] Base is current main or an intentionally stacked, already-merged parent.
- [ ] New diff is reviewed; no rollback of intervening changes.
- [ ] Regression tests cover error and cancellation paths.
- [ ] Exact final-head Ubuntu and Windows CI passed for both push and pull_request.
- [ ] Required real-game/Windows manual gates passed or explicitly documented as deferred.
- [ ] src/__init__.py, README and LEDGER carry the next consecutive patch.
- [ ] Main commit, version and post-merge CI rechecked after merge.

This handoff is not proof a PR is currently mergeable. Re-query live GitHub state before every merge.
