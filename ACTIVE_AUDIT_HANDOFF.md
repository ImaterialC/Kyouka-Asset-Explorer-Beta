# Active Maintainer Audit — Verified Handoff

Last verified: 2026-12-03 (Asia/Jakarta)  
Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
Authority: current source, tests, GitHub PR heads, exact-head Actions, and AGENTS.md. Historical chats and AI reports are discovery leads, not proof.

> CURRENT MAIN: e28c758523ba75bb9bd33108383c7de122734a28 — application 1.0.25.  
> Latest merged audit fix: PR #58 — resilient malformed-row handling in AssetBundle, Sound, and Movie manifests.  
> Post-merge Python quality checks passed on Ubuntu and Windows at main commit e28c758 (Actions run #46976647679). The separate Google Drive backup workflow was still running at last inspection; it is not the Python validation gate.

## 1. Mandatory restart

1. Read AGENTS.md, then AI_INDEX.md.
2. Read this handoff for the active audit map.
3. Read LEDGER.md Section 16 for merged history and Sections 27–32 for Delta, path, retry, inventory, and manifest details.
4. Re-query live main, PR heads/bases, reviews, and exact-head CI before making changes. This handoff is a timestamped snapshot.
5. Inspect current source and tests before accepting any prior AI claim. Documentation is a map, not a substitute for implementation.

## 2. Main and consecutive version history

| PR | Version | Scope | Merge commit |
|---|---:|---|---|
| #39 | 1.0.20 | Manifest CDN handoff, Delta review, Help workflow | 6dbc298acee77b8fc0b3b03d3ca80d512ac05fc4 |
| #40 | 1.0.21 | Output path containment, CDN identity, DB refresh ordering, worker-local version sessions | 12cc07023ebc8867fabcbff8516402825ede9b0e |
| #45 | 1.0.22 | Spine default-base cache scoped per output directory | 72837af0b7c8d8d2f160912ac7b8cb29a3a15597 |
| #41 | 1.0.23 | Persist CDN Path in saved presets | 823df3dd3caf36de920c3f709be8661c37a0ed6 |
| #44 | 1.0.24 | Stop download as soon as a chunk exceeds positive declared size | 6224f067f74227ba952c93f709be8661c37a0ed6 |
| #58 | 1.0.25 | Skip malformed manifest rows and continue valid discovery | e28c758523ba75bb9bd33108383c7de122734a28 |

Version policy: every merged PR, including docs-only PRs, increments patch exactly one. The next merged PR must use 1.0.26 only while main remains 1.0.25. Update src/__init__.py, README version header, and LEDGER preamble in the same PR. Recalculate immediately before merge. Do not reserve a patch number for parallel Drafts. Never edit main directly.

## 3. Cross-AI reports reviewed

- Gemini: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Gemini.md
- Grox: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Grox.md
- Perplexity: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Perplexity.md
- Qwen: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Qwen.md

The reports overlap substantially and their item counts must not be added together. Gemini organized findings into 16 groups, Perplexity into 64 clusters, Qwen into 32 items, and Grox emphasized security, pipeline integrity, and operations. Most were written against an earlier main baseline (70476bd..., app 1.0.19). PR #39/#40 and subsequent merged PRs already address several findings. Re-open an item only if current main still shows the defect or a regression.

The GPT PRs #39 and #40 are merged, not waiting for approval. The report corpus is not itself a source of truth: claims have been grouped, compared against source and tests, and downgraded where evidence is missing.

## 4. Open PR queue snapshot — re-query before acting

All entries below were open and Draft at the time of verification. Most are based on old main 70476bd...; PR #55/#56 use an intermediate base 823df3...; PR #57 is intentionally stacked on PR #55. Their old CI runs do not validate a future rebased head.

| PR | Scope | Verified head / CI snapshot | Remaining gate |
|---|---|---|---|
| #42 | Preserve AssetBundle content MD5, manifest name and TruthVersion through failed-download retries; refuse partial overwrite of malformed failed-task queues | 2896a036ba1fd04fee3564facd7fea6e95c7f3fb; push and pull_request CI passed Ubuntu/Windows | Sync to current main, inspect final diff, rerun exact-head CI |
| #43 | Separate reliable GUI control events from lossy progress/log queue; keep Tk polling alive after callback failures | 565c6ff38221ae965ddd512c5f6d13c66c86385f; stale base | Sync, exact-head CI, manual GUI complete/error/cancel checks |
| #46 | Reject positive truncated Story argument payloads instead of silently returning incomplete parse | 5502b9e06d780637f3e777718c129d02d5ef920b; synthetic tests, stale base | Sync and CI; compare real Story fixtures before expanding semantics |
| #47 | Validate image output formats and sanitize malformed config values | a2912deec3b5460f40c5700a8ff6bb43754299a0; stale base | Sync, inspect settings compatibility, exact-head CI |
| #48 | Protect CSV/TSV translation exports from spreadsheet formula injection | c2c7ec27b5d418446ba9f1c14688ab9012373efb; stale base | Sync, exact-head CI, verify dangerous cell prefixes in actual exports |
| #49 | Master DB HTTPS redirect and declared-size hardening | 6f32318e6c53347ceea9a5b122b615820b3b7f2f; old-head push/PR CI passed | Keep Draft: private/loopback HTTPS redirect destinations remain reachable; no hard limit when no trusted declared size |
| #50 | Preserve original CDN path identity for metadata-to-Unity combined evidence | 674aba47a9fe66759268f0d72e632e7dbd7773f0; stale base | Sync, exact-head CI, test representative real metadata/bundle correlation |
| #51 | Re-index local bundles when text scanner version is stale | 2814666fe8c3e44deaa6f0bc7c00edde2cb3300c; stale base | Sync; ensure re-index writes updated scanner state and persists across restart |
| #52 | Prevent AWB subsong WAV filename collisions | fb4fe30e314d73ef4c2113fba6095468fbd9264d; stale base | Sync, exact-head CI, test a real multi-subsong AWB |
| #53 | Preserve Delta state and tolerate retired Master DB tables | 2b3e1f21e33cfc58ef7fbdba2875613b75978288; push CI passed after audit changes, exact PR workflow for this head not confirmed | Sync, ensure exact pull_request CI passes, review state-preservation tests |
| #54 | Use per-bundle object ordinal rather than Path ID alone as inventory identity | 726d68db93821e5b1ec19389be38c7af155ff0ad; push and PR CI passed Ubuntu/Windows after audit fixes | Sync, test schema v1–v3 migration and failure rollback before merge |
| #55 | Defer Unity object payload reads until extraction | 24eaf8bcaf889e465a41f4589d2c1514bfe1675a; exact-head push/PR CI passed Ubuntu/Windows | Sync and rerun; large real-bundle profiling and Windows extraction/corrupt-object tests |
| #56 | Bound CYSP animation counts and validate varints | 5ead960df63d69d572e42114c8141bedead500e3; exact-head push/PR CI passed Ubuntu/Windows | Sync and rerun; real game CYSP extraction and target viewer/runtime check |
| #57 | Reject Windows reserved/invalid output path components | fe1927697c4922977ffc514b88d9d4bf4fa2abb4; exact-head push/PR CI passed Ubuntu/Windows; stacked on old PR #55 head | Keep stacked; sync after #55 and manually verify Windows GUI/CLI path behavior |
| #58 | Malformed CDN manifest row resilience | Merged as 1.0.25 | Complete |

A GitHub mergeable flag does not prove the branch is current. Before review/merge, synchronize one PR at a time, inspect the new diff for accidental rollback, and rerun push and pull_request CI on the final head.

## 5. Confirmed findings and disposition

### Fixed in merged main

- #39/#40: Delta target profile/enum, manifest handoff, CDN raw-path versus local output-path identity, output path containment, Master DB cache closure before replacement, error callback wiring, and per-thread TruthVersion sessions. See LEDGER Sections 27–28.
- #41: saved presets retain CDN Path filter; reopening a recipe must not silently broaden a narrow selection to all CDN paths.
- #45: Spine default-base cache is instance-scoped instead of shared across output directories. A same-instance source file changed in place is not automatically revalidated.
- #44: streaming stops when the received data exceeds a positive trusted declared size. It does not provide an absolute cap for responses with no positive trusted size.
- #58: malformed/short rows, empty asset paths, non-integer sizes, and negative sizes are skipped with contextual warnings in AssetBundle, Sound, and Movie manifest readers; subsequent valid rows continue to load. Exact-head CI passed on Ubuntu and Windows for both push and pull_request, followed by post-merge Python quality checks.

### Fixed on open PR branches, not in main

- Retry provenance / queue corruption (#42): main previously dropped AssetBundle content MD5 and manifest/TruthVersion context during failed-download reconstruction. Invalid failed_tasks JSON or malformed list entries could be interpreted as an empty/filtered queue and later overwritten. PR #42 now preserves the fields and refuses malformed entries. Do not report fixed in main until #42 merges.
- Stale inventory re-index (#51): bundles with old text scanner metadata can be skipped rather than scanned and persisted again.
- AWB collisions (#52): renaming every vgmstream subsong by stripping the semicolon suffix causes tracks to overwrite. Candidate retains distinct names.
- Delta state (#53): malformed/unsupported persisted state must not be normalized to empty queues and overwritten; missing/retired DB tables should not abort all export work. Audit fixed missing patch import in test and added structure validation.
- Unity inventory identity (#54): Path ID is not reliably unique across SerializedFiles; schema v4 uses object ordinal. Audit fixed its test helper to use sqlite3.Row and added BEGIN IMMEDIATE before schema rebuild so table DDL/copy/rename occur in one transaction. Test rollback against deliberately interrupted migration before merge.
- Lazy Unity reads (#55), CYSP parsing (#56), and Windows path component safety (#57) require the validation gates in the queue above.

### Residual risks or hypotheses — do not overstate

- Unknown-size download cap: no universal max was selected because legitimate large Unity bundles and Master DB snapshots need measured limits.
- Redirect SSRF: PR #49 does not yet prevent HTTPS redirects to loopback/private/link-local addresses or DNS rebinding. Define policy before approval.
- Story format semantics: #46 only fixes impossible positive lengths. It does not prove zero-argument command, speaker/TAG grouping, or concatenation semantics for all game versions.
- CYSP format limits: synthetic tests are not proof of correct real game output; inspect generated .skel with the target viewer/runtime.
- MDB raw cursor: MDB.c exposes a cursor outside the connection lock, but no in-repository caller was found; a real data race is not established. Track as API-hardening risk, not confirmed bug.
- Downloader retry policy: broad exception retry can waste time retrying permanent HTTP 4xx responses; classify retryable/permanent statuses in a separate fix.
- Downloader partial-file collisions: part-file naming uses destination plus thread identifier; separate processes or downloader instances might collide. Reproduce before treating this as confirmed.
- GUI shutdown: closing while process-pool workers/subprocesses are active may leave work alive or skip cleanup; reproduce on Windows and add lifecycle tests.
- Local converter output hierarchy: reported by Qwen but not verified against the intended user workflow.
- Dead code: no executable/module was proven dead by this audit. Do not delete compatibility launchers, documented examples, or modules with indirect imports solely because they lack an obvious direct entry point.

## 6. Audit actions already performed

- PR #42: added fail-closed handling when failed_tasks.json contains a non-object entry; regression test confirms the original file is preserved. Exact-head Ubuntu/Windows push and PR CI passed at 2896a036...
- PR #53: imported unittest.mock.patch for its Delta tests and added validation so malformed state field types/list contents raise rather than being normalized and overwritten. Push CI passed at the recorded head; exact pull_request CI must still be confirmed after sync.
- PR #54: changed test SQLite connection row_factory to sqlite3.Row and added BEGIN IMMEDIATE before schema v4 rebuild. Exact-head push and PR workflows passed on Ubuntu/Windows at 726d68d...
- PR #58: built a common manifest row parser for AssetBundle, Sound and Movie manifests; fixed a malformed test fixture after CI identified literal newline characters; bumped version and corrected Ledger; merged as 1.0.25 only after final SHA CI passed.

## 7. Recommended continuation order

1. PR #42: sync first because it addresses retry data integrity and its exact-head push/PR CI had passed on the old base.
2. PR #54: review its high-impact schema migration next; add failure/rollback test using v1/v2/v3 fixtures before promotion.
3. PR #50/#51/#52: related CDN/inventory correctness; check dependency and schema effects from #54 before sequencing.
4. PR #43/#46/#47/#48: sync and validate separately. Require GUI acceptance for #43, real Story samples before broader parser work in #46, config backward-compatibility tests for #47, and real CSV/TSV output review for #48.
5. PR #49 remains blocked until redirect SSRF and unknown-size download policies are decided.
6. PR #55 then #57: #57 depends on #55. Require large-bundle profiling and manual Windows tests.
7. PR #56 remains pending real game CYSP extraction and target runtime/viewer validation.
8. After every merge, recheck main version/commit and main CI before touching the next PR. Update the handoff and Ledger on the next scoped docs PR.

## 8. Merge checklist

- [ ] PR base is current main (or an intentionally stacked, already-merged parent).
- [ ] New diff is reviewed against current main; no stale branch rollback or dropped intervening fix.
- [ ] Tests cover regression and error/cancel paths.
- [ ] Exact-head Ubuntu and Windows CI passed for both push and pull_request after the final version bump and docs.
- [ ] Required real-game / Windows manual validation is complete or explicitly left as a documented blocker.
- [ ] src/__init__.py, README version header and LEDGER preamble have the next sequential patch in the same PR.
- [ ] Main is checked again immediately after merge.

Do not treat this file as proof that a PR is currently mergeable. Re-query GitHub before every merge.
