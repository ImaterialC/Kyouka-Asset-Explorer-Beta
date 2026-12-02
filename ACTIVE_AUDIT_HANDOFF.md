# Active Maintainer Audit — Verified Handoff

Last verified: 2026-12-03 (Asia/Jakarta)
Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta
Authority: live source, tests, GitHub PR heads, exact-head Actions, and AGENTS.md. Historical chats and reports are discovery leads, not proof.

> CURRENT MAIN: 3f941223c7a3fe95fa298910701163b3d07502e9 — application 1.0.28 (PR #61 merged).
> Latest merged code fix: PR #61 — per-bundle object ordinals and atomic SQLite schema-v4 migration.
> PR #61 exact-head push and pull_request CI passed Ubuntu/Windows (runs #46980382121 and #46980394529). Main post-merge checks are being rechecked.

## 1. Mandatory restart

1. Read AGENTS.md, then AI_INDEX.md.
2. Read this handoff and LEDGER.md Section 16 for current state and merged history.
3. Read LEDGER.md Sections 27–35 for reliability, queue, inventory migration, and Delta fixes.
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
| #61 | 1.0.28 | Unity object ordinal identity and atomic inventory migration | 3f941223c7a3fe95fa298910701163b3d07502e9 |

Every merged PR, including docs-only, increments patch exactly one. The next merge must use 1.0.29 only while main remains 1.0.28. Update src/__init__.py, README version header, and LEDGER preamble in the same PR. Recalculate before each merge; never edit main directly.

## 3. AI reports already reviewed

- Gemini: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Gemini.md
- Grox: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Grox.md
- Perplexity: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Perplexity.md
- Qwen: https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Qwen.md

The findings overlap heavily and must not be summed as unique bug counts. Gemini grouped 16 areas, Perplexity 64 clusters, Qwen 32 items; Grox emphasized security, pipeline reliability, and operations. Most reports targeted main 70476bd... / app 1.0.19. GPT PRs #39/#40 and later merges addressed several findings.

## 4. Open PR queue — re-query before acting

| PR | Scope | Original head/base | Remaining gates |
|---|---|---|---|
| #43 | GUI control queue resilience | 565c6ff... stale base | Sync, CI, manual GUI complete/error/cancel tests |
| #46 | Reject positive truncated Story arguments | 5502b9e... stale base | Sync, CI, real Story fixtures for semantics |
| #47 | Validate image formats/output paths and config values | a2912de... stale base | Sync, CI, config compatibility |
| #48 | Spreadsheet formula injection in CSV/TSV | c2c7ec2... stale base | Sync, CI, inspect exports |
| #49 | HTTPS redirect / declared-size Master DB hardening | 6f32318... | Keep blocked: private/loopback redirect SSRF and unknown-size hard cap unresolved |
| #50 | CDN raw-path identity for Metadata/Unity correlation | 674aba4... stale base | Sync, CI, representative bundle/metadata check |
| #51 | Persist re-index after scanner version change | 2814666... stale base | Sync; scanner version update + restart persistence test |
| #52 | Prevent AWB subsong WAV overwrites | fb4fe30... stale base | Sync, CI, real multi-subsong AWB |
| #62 | Delta state preservation, retired Master table export, recent-key retention | Fresh branch fix/delta-state-preservation-current-main; candidate1.0.29 | Exact-head CI and old schema-v1 compatibility checks |
| #55 | Lazy Unity object reads | 24eaf8b... intermediate base | Sync, large-bundle profiling, Windows extraction/corrupt-object tests |
| #56 | CYSP count/varint bounds | 5ead960... intermediate base | Sync, real CYSP and target runtime/viewer validation |
| #57 | Windows reserved/invalid output paths | fe19276... stacked on old #55 | Rebase after #55, manual Windows GUI/CLI checks |

Superseded branches already closed: #42 by merged #60; #54 by merged #61. Original PR #53 is stale and is superseded by fresh-main PR #62; close it after #62 is opened.

## 5. Confirmed fixes in main

- #39/#40: Delta target/profile, manifest handoff, CDN raw/local path separation, output containment, Master DB cache closure before replacement, error callback wiring, worker-local version sessions.
- #41: preset retains CDN Path filter.
- #45: Spine default-base cache per converter instance/output folder; same-instance changed-file invalidation remains a residual.
- #44: stops streamed downloads when received bytes exceed a positive declared size; unknown-size absolute cap remains unresolved.
- #58: invalid manifest rows are skipped with warnings; later valid AssetBundle/Sound/Movie rows remain discoverable.
- #60: retry records preserve content MD5, manifest name and TruthVersion; malformed failed-task queues are rejected without overwriting; GUI reports recovery errors safely.
- #61: per-bundle object_index removes Path ID uniqueness collisions; schema-v4 migration is transactional and rollback-tested.

## 6. PR #62 Delta candidate

Main previously treated corrupted/unsupported Delta state as empty state, so a subsequent save could erase pending work. Exporting one record from a retired Master DB table also aborted valid exports from other tables. Re-observing a recent Master key did not refresh its position in the bounded retention map.

PR #62 reapplies these fixes on current main1.0.28 while preserving PR #39 manifest-path changes. It adds fail-closed state shape validation, missing-table skip behavior, recent-key pop/reinsert, and regression tests for corrupt-state preservation, malformed queue shape, retired-table resilience, and recent retention.

Fresh branch fix/delta-state-preservation-current-main, candidate version1.0.29. Do not merge until exact-head Ubuntu/Windows push + pull_request CI passes and older valid schema-v1 state remains compatible.

## 7. Residual risks and hypotheses

- PR #49 redirect SSRF: HTTPS redirects may still reach private/loopback/link-local destinations; DNS rebinding policy unresolved.
- Unknown-size downloads lack an absolute maximum; measure real AssetBundle and Master DB distributions before choosing a cap.
- Story command semantics and zero-argument commands need real game fixtures.
- MDB.c exposes a raw cursor outside the lock but no in-repo caller was found; a real race is not established.
- Downloader retries broad exceptions and may retry permanent HTTP 4xx; classify retryable statuses.
- Downloader .part paths based on destination/thread id may collide across processes; reproduce first.
- GUI shutdown may leave worker/process-pool/converter children alive; reproduce on Windows.
- Local converter output hierarchy was reported but not verified.
- Failed-task records that are dictionaries but contain a non-numeric size may still need explicit field-level validation; malformed JSON/root/list entry protection is in #60, not a complete schema validator.
- No executable/module was proven dead. Do not remove compatibility launchers or indirect imports merely because they lack obvious direct references.

## 8. Merge checklist

- [ ] Branch is based on current main or an already-merged parent.
- [ ] Full diff reviewed for stale rollback.
- [ ] Regression tests cover malformed state, error, and cancellation paths.
- [ ] Exact-head Ubuntu and Windows push + pull_request checks all pass.
- [ ] Required real-game/Windows gates are complete or explicitly documented as residual.
- [ ] src/__init__.py, README, and LEDGER have the next consecutive patch.
- [ ] Main commit/version/post-merge CI rechecked after merge.

Never use this snapshot as proof of current mergeability; query GitHub again before each merge.