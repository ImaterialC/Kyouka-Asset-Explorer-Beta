# Active Maintainer Audit — Verified Handoff

Last verified: 2026-12-03 (Asia/Jakarta)  
Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
Source of truth: current main, source/tests, live PR heads, exact-head Actions, and AGENTS.md. Reports and this file are navigation aids, not implementation proof.

> CURRENT MAIN: `efb2fca7003c28b3065fbb4b17fe0a2584e3242a` — application **1.0.31** (PR #64 merged).  
> Latest merged fix: PR #64 — persist Unity object/text re-indexes when the text-scanner version changes.  
> Current candidate: PR #65 — separate local output path from raw CDN path in Metadata ↔ Unity evidence; candidate **1.0.32**.

## 1. Mandatory restart

1. Read `AGENTS.md`, then `AI_INDEX.md`.
2. Read this handoff and `LEDGER.md` Section 16.
3. Read Ledger Sections 8, 9, and 33–38 for inventory, metadata evidence, retry, Delta, and current path-identity work.
4. Read relevant `IMPLEMENTATION_STATUS.md` rows and inspect their source/test pointers.
5. Re-query live main, PR heads/bases, reviews, and exact-head CI before every merge.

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
| #64 | 1.0.31 | Persist Unity inventory re-indexes after scanner upgrades | `efb2fca7003c28b3065fbb4b17fe0a2584e3242a` |

Every merged PR, including docs-only, increments patch exactly one. Next PR may use **1.0.32** only while main remains 1.0.31. Update `src/__init__.py`, README version header, and Ledger preamble in the same PR. Recalculate from live main before each merge. Never edit main directly.

## 3. Active candidate — PR #65

Branch: `fix/metadata-unity-raw-path-identity`  
Base: main `efb2fca7003c28b3065fbb4b17fe0a2584e3242a`  
Candidate version: **1.0.32**.

Confirmed defect:
- AssetBundle manifest identity `a/unit_100101.unity3d` is transformed to local storage path `a/unit/assetbundle/unit_100101.unity3d`.
- Unity inventory stores the original manifest-relative `raw_path`.
- Before this fix, `MetadataAssetMatch.path` was the local path, while `_candidate_matches_bundle()` compared it to inventory `raw_path`. Same-file candidates therefore failed to reach `combined` or `identifier_and_object_match` even when manifest and non-empty hash matched.

Candidate correction:
- `MetadataAssetMatch.path` remains the local output-relative path used by `download_cdn_assets()` to resolve the exact manifest item.
- Add `MetadataAssetMatch.raw_path` for the original CDN/manifest identity.
- Compare candidate raw path with inventory raw path while retaining manifest-name and equal non-empty hash requirements.
- Preserve the field through deduplication, evidence-link creation, and selected inspection target construction.
- Keep raw path in the inspection target but continue resolving the selected file through local path, filename, size, and hash validation.

Regression tests:
- The manifest iterator returns distinct local and raw paths.
- Matching raw path + manifest + non-empty hash combines CDN and exact Japanese text evidence.
- Different raw paths do not merge based on transformed local path alone.
- Selected inspection target retains both path namespaces.
- The explicit download resolver selects only the exact item using the local path and continues hash/size revalidation.

Tests use synthetic metadata and a temporary local bundle object, not a representative real game bundle. Real-file evidence remains useful.

## 4. Open backlog snapshot

| PR / area | Remaining work |
|---|---|
| #43 GUI control queue | Rebase old branch; exact-head CI and manual GUI completion/error/cancel/shutdown tests |
| #46 Story parser | Rebase; verify command semantics and zero-argument cases using real Story samples |
| #47 Image format/config paths | Rebase; compatibility tests for old settings and Windows |
| #48 CSV/TSV formula injection | Rebase; exact-head CI and inspect exports with dangerous cell prefixes |
| #49 Master DB HTTPS redirect/download | Keep blocked until redirects cannot reach private/loopback/link-local networks and unknown-size cap policy is defined |
| #52 AWB subsong collisions | Rebase; exact-head CI plus a real multi-subsong AWB acceptance test |
| #55 Lazy Unity object reads | Rebase; profile real large bundles and test Windows extraction/corrupt objects |
| #56 CYSP parser bounds | Rebase; real game CYSP extraction and target viewer/runtime validation |
| #57 Windows output paths | Rebase after #55; manually check reserved filenames in GUI and CLI |

Original PR #50 targets stale main `70476bd...` and is superseded by fresh-main PR #65; close it once #65 is opened. Old PR #51 was superseded by merged #64. Superseded #42/#54/#53 were closed after #60/#61/#62 merged.

## 5. Current verified fixes in main

- #39/#40: manifest-aware preset handoff, original CDN media paths, Delta target review, output path containment, Master DB replacement ordering, and worker-local version sessions.
- #41: saved recipes preserve CDN Path scope.
- #44: streamed downloads stop when they exceed a positive declared size; unknown-size absolute caps remain unresolved.
- #45: Spine default-base cache is scoped per output directory.
- #58: malformed AssetBundle/Sound/Movie manifest rows are skipped without aborting later valid rows.
- #60/#63: retry records preserve AssetBundle content MD5, manifest, and TruthVersion; malformed queue containers and invalid size fields are rejected without overwriting the original file; GUI reports recovery errors.
- #61: schema v4 uses per-bundle object ordinals and an atomic migration with rollback tests.
- #62: malformed Delta state fails closed, retired Master tables do not abort unrelated exports, and re-observed recent keys move to the end of retention.
- #64: preview and content-profile datamine pipeline persist re-indexed object/text inventory when a bundle's scanner version is stale.

## 6. Residual risks and acceptance boundaries

- #49 redirect SSRF: private/loopback/link-local destinations and DNS rebinding still require a robust policy.
- Unknown-size downloads have no absolute cap; measure legitimate AssetBundle and Master DB size distributions before selecting one.
- Story command semantics need real game fixtures.
- CYSP correctness needs real game samples and target runtime/viewer validation.
- Downloader broad exception retry may retry permanent HTTP 4xx failures.
- Downloader temporary `.part` naming may collide across processes; reproduce before classifying as confirmed.
- GUI shutdown may leave worker/process-pool/subprocess jobs alive; reproduce on Windows.
- No production executable/module was proven dead. Do not remove compatibility launchers or indirect imports based only on low direct references.

## 7. Merge checklist

- [ ] Branch is based on current main and has no commits behind.
- [ ] Full diff checked for accidental rollback of merged fixes.
- [ ] Regression tests cover raw-path matching and exact selected local download target.
- [ ] Exact final-head Ubuntu and Windows push + pull_request workflows all pass.
- [ ] Version, README, Ledger preamble, implementation status, and handoff agree.
- [ ] Main SHA/version and post-merge CI are rechecked after merge.

Always query live GitHub state before deciding to merge.
