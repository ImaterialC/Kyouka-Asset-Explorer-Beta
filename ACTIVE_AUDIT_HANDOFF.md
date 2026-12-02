# Active Maintainer Audit — Verified Handoff

Last verified: 2026-12-03 (Asia/Jakarta)
Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta
Authority: current source, tests, GitHub PR heads, exact-head Actions, and AGENTS.md. Historical chats and AI reports are leads, not proof.

> CURRENT MAIN: 61b7b977da7f4931820f8a6f3a7bf49d1dd2396d — application 1.0.27 (PR #60 merged).
> Latest merged code fix: PR #60 — preserves AssetBundle retry provenance and prevents malformed failed-task queues from being silently discarded.
> PR #60 exact-head push and pull_request CI passed Ubuntu/Windows (runs #46979053292 and #46979061821). Recheck post-merge main CI.

## 1. Mandatory restart

1. Read AGENTS.md, then AI_INDEX.md.
2. Read this handoff and LEDGER.md Section 16 for current state and merged history.
3. Read LEDGER.md Sections 27–34 for reliability, queue, and inventory migration details.
4. Re-query main, PR heads/bases, reviews, comments, and exact-head Actions before changing or merging anything.
5. Current source and tests decide behavior; reports and handoff are navigation, not proof.

## 2. Main and consecutive version history

| PR | Version | Scope | Merge commit |
|---|---:|---|---|
| #39 | 1.0.20 | Manifest handoff, Delta review, Help | 6dbc298acee77b8fc0b3b03d3ca80d512ac05fc4 |
| #40 | 1.0.21 | Path containment, CDN identity, Master DB refresh ordering, worker-local version sessions | 12cc07023ebc8867fabcbff8516402825ede9b0e |
| #45 | 1.0.22 | Spine default-base cache per output directory | 72837af0b7c8d8d2f160912ac7b8cb29a3a15597 |
| #41 | 1.0.23 | Save CDN Path in presets | 823df3dd3caf36de920c3f709be8661c37a0ed6 |
| #44 | 1.0.24 | Stop streaming when positive declared size is exceeded | 6224f067f74227ba952c93f709be8661c37a0ed6 |
| #58 | 1.0.25 | Resilient malformed CDN manifest rows | e28c758523ba75bb9bd33108383c7de122734a28 |
| #59 | 1.0.26 | Docs-only audit handoff and Ledger continuity | 915e2bc73ef346bc8359e699d3f1f257dc9bc09a |
| #60 | 1.0.27 | AssetBundle retry provenance, failed-task queue safety, GUI recovery | 61b7b977da7f4931820f8a6f3a7bf49d1dd2396d |

Every merged PR, including docs-only, increments patch exactly one. Next merged PR must use 1.0.28 only while main remains 1.0.27. Update src/__init__.py, README version header, and LEDGER preamble in the same PR. Recalculate before merge; never edit main directly.

## 3. AI reports already reviewed

- Gemini: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Gemini.md
- Grox: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Grox.md
- Perplexity: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Perplexity.md
- Qwen: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Qwen.md

The findings overlap heavily and must not be summed as unique bug counts. Gemini grouped 16 areas, Perplexity 64 clusters, Qwen 32 items; Grox emphasized security, pipeline reliability, and operations. Most reports were written against main 70476bd... / app 1.0.19. GPT PRs #39/#40 and later PRs already resolved several issues.

## 4. Open PR queue snapshot — re-query before acting

| PR | Scope | Head/base snapshot | Remaining gates |
|---|---|---|---|
| #43 | GUI control queue resilience | Original head 565c6ff... on stale base | Sync to main, CI, manual GUI complete/error/cancel checks |
| #46 | Reject positive truncated Story arguments | Original head 5502b9e... on stale base | Sync, CI, real Story fixtures for semantics |
| #47 | Validate image formats/output paths and config values | Original head a2912de... on stale base | Sync, CI, config backward compatibility |
| #48 | Spreadsheet formula injection in CSV/TSV | Original head c2c7ec2... on stale base | Sync, exact-head CI, inspect actual exports |
| #49 | HTTPS redirect / declared-size Master DB hardening | Original head 6f32318... | Keep blocked: private/loopback redirect SSRF and unknown-size hard cap not addressed |
| #50 | CDN raw-path identity for Metadata/Unity correlation | Original head 674aba4... on stale base | Sync, CI, representative bundle+metadata check |
| #51 | Persist re-index after scanner version change | Original head 2814666... on stale base | Sync; DB version update + restart persistence test |
| #52 | Prevent AWB subsong WAV overwrites | Original head fb4fe30... on stale base | Sync, CI, real multi-subsong AWB |
| #53 | Preserve Delta state and tolerate retired Master DB tables | Original head 2b3e1f2... | Sync, current PR workflow, all state recovery paths |
| #55 | Lazy Unity object reads | Original head 24eaf8b... on intermediate base | Sync, large-bundle profiling, Windows extraction/corrupt-object tests |
| #56 | CYSP count/varint bounds | Original head 5ead960... on intermediate base | Sync, real game CYSP and target viewer/runtime validation |
| #57 | Windows reserved/invalid output path components | Original head fe19276... stacked on #55 | Rebase after #55; manual Windows GUI/CLI path checks |
| #61 | Unity object ordinal identity and atomic v4 inventory migration | Fresh branch fix/unity-inventory-migration-atomicity; candidate1.0.28 | Exact-head CI; rollback test on Ubuntu/Windows; close stale #54 as superseded after opening #61 |

Superseded branches: original PR #42 was superseded by merged PR #60; close it if still open. Original PR #54 is based on stale main 70476bd... and is superseded by fresh-main PR #61; close it once #61 is created. Do not reuse old branches merely because they remain mergeable.

## 5. Confirmed fixes in main

- #39/#40: Delta enum/profile and manifest handoff, CDN raw/local path separation, output containment, Master DB cache closure before replacement, error callback wiring, per-thread version sessions.
- #41: preset retains CDN Path filter.
- #45: Spine default-base cache per converter instance/output folder; same-instance changed-file invalidation remains.
- #44: stops streamed downloads when received bytes exceed positive declared size; unknown-size absolute cap remains unresolved.
- #58: invalid manifest rows are skipped with warnings; later valid AssetBundle/Sound/Movie rows remain discoverable.
- #60: retry records preserve content MD5, manifest name and TruthVersion; retry identity distinguishes content digest/source/version; malformed queue files are rejected without overwriting; GUI reports recovery-needed/error without crashing.

## 6. PR #61 inventory migration candidate

Legacy inventory used UNIQUE(bundle_id, path_id, object_type), but Unity Path IDs are scoped to SerializedFiles. An AssetBundle may contain more than one SerializedFile, so duplicate Path ID/type values are possible within one bundle. PR #61 re-applies ordinal-based schema-v4 changes from old PR #54 onto current main.

Candidate changes:
- Add per-bundle object_index; retain path_id as metadata.
- Use UNIQUE(bundle_id, object_index).
- Preserve object IDs, metadata, and Japanese text associations while rebuilding tables.
- Run table creation/copy/drop/rename under BEGIN IMMEDIATE.
- Rollback test uses an orphaned legacy text row: migration must fail, preserve old tables/data/version3 and leave no *_v4 tables; after repairing the row, the same DB must migrate successfully.
- Tests cover v1/v3 migration and fresh-schema duplicate Path IDs, including zero.

Branch is based on main1.0.27 (61b7b977...) and candidate1.0.28. Old PR #54 remains a stale duplicate until closed. Treat migration as data-integrity critical: do not merge without exact-head Ubuntu/Windows push+pull_request CI and rollback test success.

## 7. Residual risks / hypotheses

- PR #49 redirect SSRF: HTTPS redirects may still reach private/loopback/link-local destinations; DNS rebinding policy unresolved.
- Unknown-size downloads lack an absolute maximum; measure real large AssetBundle and Master DB distributions before choosing a cap.
- Story command semantics and zero-argument commands require real game fixtures.
- MDB.c exposes a raw cursor outside the lock but no in-repo caller was found; a real race is not established.
- Downloader retries broad exceptions and may retry permanent HTTP 4xx; classify retryable statuses.
- Downloader .part paths based on destination/thread id may collide across processes; reproduce first.
- GUI shutdown may leave process-pool/converter child processes running; reproduce on Windows.
- Local converter output hierarchy was reported but not verified.
- No executable/module was proven dead. Do not remove compatibility launchers or indirect imports based only on low direct references.

## 8. Merge checklist

- [ ] Branch is based on current main or an already-merged parent.
- [ ] Full diff reviewed for stale rollback.
- [ ] Regression tests cover corruption and failure/rollback paths.
- [ ] Exact-head Ubuntu and Windows push + pull_request checks all pass.
- [ ] Required real-game/Windows manual gates are complete or explicitly documented as residual.
- [ ] src/__init__.py, README, and LEDGER have the next consecutive patch.
- [ ] Main commit/version/post-merge CI rechecked after merge.

Never use this snapshot as proof of current mergeability; query GitHub again before each merge.