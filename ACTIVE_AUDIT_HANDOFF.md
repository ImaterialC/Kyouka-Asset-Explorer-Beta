# Active Maintainer Audit — Verified Handoff

Last verified: 2026-12-03 (Asia/Jakarta)  
Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
Source of truth: current main, source/tests, live PR heads, exact-head Actions, and AGENTS.md. Reports and this file are navigation aids, not implementation proof.

> CURRENT MAIN: `9b03b1be792fb3594603b7e36828eb299ca657d8` — application **1.0.30** (PR #63 merged).  
> Latest merged fix: PR #63 — field-level validation of failed-task record sizes.  
> Current candidate: PR #64 — persist Unity inventory re-indexes after text-scanner upgrades; candidate **1.0.31**.

## 1. Mandatory restart

1. Read `AGENTS.md`, then `AI_INDEX.md`.
2. Read this handoff and `LEDGER.md` Section 16.
3. Read Ledger Sections 8 and 33–37 for inventory, retry, Delta, and current scanner work.
4. Read relevant `IMPLEMENTATION_STATUS.md` rows and inspect their source/test pointers.
5. Re-query live main, PR heads/bases, review threads, and exact-head CI before every merge.

## 2. Sequential version history

| PR | Version | Scope | Merge commit |
|---|---:|---|---|
| #39 | 1.0.20 | Manifest CDN handoff, Delta target review, Help workflow | `6dbc298acee77b8fc0b3b03d3ca80d512ac05fc4` |
| #40 | 1.0.21 | Path containment, CDN identity, DB refresh ordering, worker-local version sessions | `12cc07023ebc8867fabcbff8516402825ede9b0e` |
| #45 | 1.0.22 | Spine default-base cache per output directory | `72837af0b7c8d8d2f160912ac7b8cb29a3a15597` |
| #41 | 1.0.23 | Saved preset CDN Path | `823df3dd3caf36de920c3f709be8661c37a0ed6` |
| #44 | 1.0.24 | Stop streaming beyond a positive declared size | `6224f067f74227ba952c93f709be8661c37a0ed6` |
| #58 | 1.0.25 | Resilient malformed CDN manifest rows | `e28c758523ba75bb9bd33108383c7de122734a28` |
| #59 | 1.0.26 | Consolidated audit handoff | `915e2bc73ef346bc8359e699d3f1f257dc9bc09a` |
| #60 | 1.0.27 | AssetBundle retry provenance / failed-task queue safety / GUI recovery | `61b7b977da7f4931820f8a6f3a7bf49d1dd2396d` |
| #61 | 1.0.28 | Unity object ordinals / atomic inventory schema v4 | `3f941223c7a3fe95fa298910701163b3d07502e9` |
| #62 | 1.0.29 | Delta state safety / retired Master table export / recency ordering | `597abfd5a296b66ceae8787c0a48b8189043ab74` |
| #63 | 1.0.30 | Failed-task record size-field validation | `9b03b1be792fb3594603b7e36828eb299ca657d8` |

Every merged PR, including docs-only, increments patch exactly one. Next PR may use **1.0.31** only while main remains 1.0.30. Update `src/__init__.py`, README version header, and Ledger preamble in the same PR. Recalculate from live main before each merge. Never edit main directly.

## 3. Active candidate — PR #64

Branch: `fix/inventory-scanner-version-refresh`  
Base: main `9b03b1be792fb3594603b7e36828eb299ca657d8`  
Candidate version: **1.0.31**.

Confirmed defect:
- `has_current_text_scan()` correctly detects an existing bundle whose `text_scan_version` is older than `UNITY_TEXT_SCAN_VERSION`.
- In content-aware preview, the bundle was inspected again, but the result was persisted only when the bundle did not already exist. Existing stale rows survived and the same bundle was scanned repeatedly.
- In the content-profile datamine pipeline, stale rows were added to `scan_targets`, but the final persistence step also checked only whether the bundle was absent. A cached content-profile result could trigger a Unity rescan without refreshing object/text inventory.
- The metadata-only selected-bundle indexing path already checks both bundle existence and scanner version, and re-indexes correctly.

Candidate fix:
- Share `_inventory_needs_reindex()` between preview and content-profile pipeline persistence.
- When an existing bundle's scan version is stale, call transactional `AssetInventory.index_bundle()` with fresh object records, replacing old object/text rows and updating the scanner version.
- Keep the local-file identity/size check; never index stale or mismatched bytes under current manifest metadata.
- Log first-time indexing separately from re-indexing.
- Integration tests seed a real temporary SQLite row with an old scan version and retain a current content-profile cache. The preview and pipeline must replace old Japanese text/object metadata and update `has_current_text_scan()`.

No real game bundle is used by these tests. Representative real-file acceptance remains valuable after merge.

## 4. Open backlog snapshot

| PR / area | Remaining work |
|---|---|
| #43 GUI control queue | Rebase old branch; exact-head CI and manual GUI completion/error/cancel/shutdown tests |
| #46 Story parser | Rebase; verify command semantics and zero-argument cases using real Story samples |
| #47 Image format/config paths | Rebase; compatibility tests for old settings and Windows |
| #48 CSV/TSV formula injection | Rebase; exact-head CI and inspect exports with dangerous cell prefixes |
| #49 Master DB HTTPS redirect/download | Keep blocked until redirects cannot reach private/loopback/link-local networks and unknown-size cap policy is defined |
| #50 Metadata-to-Unity evidence path identity | Rebase; exact-head CI and compare representative DB row, manifest path, bundle, and local object provenance |
| #52 AWB subsong collisions | Rebase; exact-head CI plus a real multi-subsong AWB acceptance test |
| #55 Lazy Unity object reads | Rebase; profile real large bundles and test Windows extraction/corrupt objects |
| #56 CYSP parser bounds | Rebase; real game CYSP extraction and target viewer/runtime validation |
| #57 Windows output paths | Rebase after #55; manually check reserved filenames in GUI and CLI |

Original PR #51 targets stale main `70476bd...` and will be superseded by fresh-main PR #64. Re-query it and close only after PR #64 is opened. Superseded PR #42/#54/#53 have already been closed after replacements #60/#61/#62 merged.

## 5. Current verified fixes in main

- #39/#40: manifest-aware preset handoff, original CDN media paths, Delta target review, output path containment, Master DB replacement ordering, and worker-local version sessions.
- #41: saved recipes preserve CDN Path scope.
- #44: streamed downloads stop when they exceed a positive declared size; unknown-size absolute caps remain unresolved.
- #45: Spine default-base cache is scoped per output directory.
- #58: malformed AssetBundle/Sound/Movie manifest rows are skipped without aborting later valid rows.
- #60/#63: retry records preserve AssetBundle content MD5, manifest, and TruthVersion; malformed queue containers and invalid size fields are rejected without overwriting the original file; GUI reports recovery errors.
- #61: schema v4 uses per-bundle object ordinals and an atomic migration with rollback tests.
- #62: malformed Delta state fails closed, retired Master tables do not abort unrelated exports, and re-observed recent keys move to the end of retention.

## 6. Residual risks and acceptance boundaries

- #49 redirect SSRF: private/loopback/link-local destinations and DNS rebinding still require a robust policy.
- Unknown-size downloads have no absolute cap; measure legitimate AssetBundle and Master DB size distributions before selecting one.
- Story command semantics need real game fixtures.
- CYSP correctness needs real game samples and target runtime/viewer validation.
- Downloader broad exception retry may retry permanent HTTP 4xx failures.
- Downloader temporary `.part` naming may collide across processes; reproduce before classifying as confirmed.
- GUI shutdown may leave worker/process-pool/subprocess jobs alive; reproduce on Windows.
- No production executable/module was proven dead. Do not remove compatibility launchers or indirect imports based only on low direct references.
- Generic asset editing/repacking and verified end-to-end asset swapping remain unimplemented; see `IMPLEMENTATION_STATUS.md` and `ROADMAP.md`.

## 7. Merge checklist

- [ ] Branch is based on current main and has no commits behind.
- [ ] Full diff checked for accidental rollback of merged fixes.
- [ ] Regression tests cover preview and full datamine pipeline persistence.
- [ ] Exact final-head Ubuntu and Windows push + pull_request workflows all pass.
- [ ] Version, README, Ledger preamble, implementation status, and handoff agree.
- [ ] Main SHA/version and post-merge CI are rechecked after merge.

Always query live GitHub state before deciding to merge.
