# Active Maintainer Audit — Verified Handoff

Last verified: 2026-12-03 (Asia/Jakarta)  
Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
Source of truth: current main, source/tests, live PR heads, exact-head Actions, and AGENTS.md. Reports and this file are navigation aids, not implementation proof.

> CURRENT MAIN: `693b09f769f08ca3d63f4e25997dbf96fd4da3f5` — application **1.0.40** (PR #73 merged).  
> Latest merged fix: PR #73 — rejects positive truncated Story argument payloads and allows BundleFile's existing `.raw` preservation fallback to run.  
> Active candidate: PR #74 — runtime configuration/type validation and strict Unity image-format allowlist; candidate **1.0.41**.

## 1. Mandatory restart

1. Read `AGENTS.md`, then `AI_INDEX.md`.
2. Read this handoff and `LEDGER.md` Section 16.
3. Read Ledger Sections 7–9 and 33–46 for Master DB network boundaries, inventory, metadata evidence, retry, Delta, audio, GUI queues, translation export safety, lazy Unity extraction, Story parser, and config/image-format validation.
4. Read relevant `IMPLEMENTATION_STATUS.md` rows and inspect their source/test pointers.
5. Re-query live main, PR heads/bases, reviews, and exact-head CI before every merge.

## 2. Sequential version history

| PR | Version | Scope | Merge commit |
|---|---:|---|---|
| #39 | 1.0.20 | Manifest CDN handoff, Delta target review, Help workflow | 6dbc298acee77b8fc0b3b03d3ca80d512ac05fc4 |
| #40 | 1.0.21 | Path containment, CDN identity, DB refresh ordering, worker-local version sessions | 12cc07023ebc8867fabcbff8516402825ede9b0e |
| #45 | 1.0.22 | Spine default-base cache per output directory | 72837af0b7c8d8d2f160912ac7b8cb29a3a15597 |
| #41 | 1.0.23 | Saved preset CDN Path | 823df3dd3caf36de920c3f709be8661c37a0ed6 |
| #44 | 1.0.24 | Stop streaming beyond a positive declared size | 6224f067f74227ba952c93f709be8661c37a0ed6 |
| #58 | 1.0.25 | Resilient malformed CDN manifest rows | e28c758523ba75bb9bd33108383c7de122734a28 |
| #59 | 1.0.26 | Consolidated audit handoff | 915e2bc73ef346bc8359e699d3f1f257dc9bc09a |
| #60 | 1.0.27 | AssetBundle retry provenance / failed-task queue safety / GUI recovery | 61b7b977da7f4931820f8a6f3a7bf49d1dd2396d |
| #61 | 1.0.28 | Unity object ordinals / atomic inventory schema v4 | 3f941223c7a3fe95fa298910701163b3d07502e9 |
| #62 | 1.0.29 | Delta state safety / retired Master table export / recency ordering | 597abfd5a296b66ceae8787c0a48b8189043ab74 |
| #63 | 1.0.30 | Failed-task record size-field validation | 9b03b1be792fb3594603b7e36828eb299ca657d8 |
| #64 | 1.0.31 | Persist Unity inventory re-indexes after scanner upgrades | efb2fca7003c28b3065fbb4b17fe0a2584e3242a |
| #65 | 1.0.32 | Separate raw CDN path from local output path in Metadata ↔ Unity evidence | 4ae32fa817ed1a4a97c58714c398aca763a346fc |
| #66 | 1.0.33 | Preserve distinct AWB subsong WAV outputs and reject destination collisions | 6e418c36947a4747b0f2c531020600cbe291761f |
| #67 | 1.0.34 | Reliable GUI control-event delivery and resilient Tk polling | c6a30067e95bb0f86e03750ae7461317ebe07c7f |
| #68 | 1.0.35 | Validate Master DB HTTPS redirect destinations and pin connections to public IPs while retaining TLS hostname verification | 0652d2ed8ee40b7b0ea80b28c8ef1e3727d991ea |
| #69 | 1.0.36 | Harden translation CSV/TSV export against formula/control-prefix injection | 57db12563d105b95157465bf40fd6e24006f56bb |
| #70 | 1.0.37 | Defer Unity AssetBundle payload reads until extraction | 68a91168e4f0bd9026093a9fd2d292e07b82544d |
| #71 | 1.0.38 | Reject CYSP count overflow, malformed varints, and truncated animation-table offsets | bbf1d91e23269e03f0b90e9a2862c8a70a59b72f |
| #72 | 1.0.39 | Reject Windows-reserved/invalid output path components and validate no-container Unity filenames | 9ca4209f38c3e69857e351327f4284a9858d3613 |
| #73 | 1.0.40 | Reject positive truncated Story arguments and preserve original bytes through the .raw fallback | 693b09f769f08ca3d63f4e25997dbf96fd4da3f5 |

Every merged PR, including docs-only, increments patch exactly one. The next merge may use **1.0.41 only while main remains 1.0.40**. Update `src/__init__.py`, README version header, and the Ledger preamble in the same PR. Recalculate from live main immediately before merge. Never edit main directly.

## 3. Active candidate — PR #74

Branch: `fix/image-format-config-validation-current-main`  
Base: main `693b09f769f08ca3d63f4e25997dbf96fd4da3f5`  
Candidate version: **1.0.41**

Scope:
- Add a single `normalize_image_format()` allowlist for PNG, WebP, and JPG and reuse it in settings load/save, CLI, GUI, and the final BundleFile extension boundary.
- Sanitize config JSON roots and field types independently; preserve unrelated valid preferences when a single field is malformed.
- Make path resolvers and download-mode handling resilient to non-string/malformed API values.
- Keep a prior valid CLI image format when the entered value is unsupported.
- Add regression coverage for malformed config roots/fields, image format traversal, pre-write rejection, legacy numeric settings, and BundleFile path construction.

Validation gate:
- Require exact-head Ubuntu and Windows CI for both `push` and `pull_request`.
- Manual GUI/CLI conversion of real PNG, WebP, and JPG outputs remains recommended after merge; CI does not prove external converter acceptance.
- Old PR #47 is a stale duplicate (base 1.0.17) and must be closed as superseded after this fresh-main PR is opened.

## 4. Open backlog snapshot

| Area | Remaining work / acceptance |
|---|---|
| PR #74 runtime config and image-format validation | Exact-head CI, then manual GUI/CLI PNG/WebP/JPG conversion |
| Story parser | PR #73 merged; validate representative real Story assets and command semantics (zero-argument commands, TAG/speaker grouping, print concatenation) |
| Lazy Unity extraction | PR #70 merged; profile representative large bundles and manually test Windows extraction/corrupt selected objects |
| CYSP conversion | PR #71 merged; extract real game CYSP and open generated .skel in the intended viewer/runtime |
| AWB conversion | PR #66 merged; acceptance with a real multi-subsong AWB remains desirable |
| GUI control-event lifecycle | PR #67 merged; manual Windows success/failure/cancel and shutdown acceptance remains outstanding |
| Windows paths | PR #72 merged; manually verify common game paths through GUI and CLI on Windows |
| CSV/TSV spreadsheet behavior | PR #69 merged; manually open/save/reopen in Excel and LibreOffice to confirm target workflow |
| Master DB network transfer | PR #68 blocks non-public redirect destinations and pins the validated IP; transfers without a trusted positive declared size still lack an absolute byte cap. Measure real size distributions before selecting one. |
| Live Master DB redirect chain | PR #68 CI covers redirect and IP policy; real Robo Ninon → signed CDN redirect acceptance remains outstanding. Its HTTP proxy support is deliberately disabled pending a trusted-proxy policy. |
| Independent multi-AI audit | After all current fixes are merged and documentation is synchronized, freeze one main SHA/version and repeat the independent five-AI debug review. Compare overlapping findings, require source/test evidence, and implement only independently verified defects. |

Superseded branches: #43 was replaced by merged #67; #49 by merged #68; #48 by merged #69; #52 by merged #66; #50/#51 by merged #65/#64. Older #42/#54/#53 were closed after #60/#61/#62 merged. Original #55/#56/#57 were superseded by merged #70/#71/#72. Original #46 was superseded by merged #73. Original #47's old base is 1.0.17; PR #74 re-applies its still-relevant runtime/image-format validation on current main.

## 5. Current verified fixes in main

- #64: existing local AssetBundles are re-indexed when their stored text-scanner version is older, provided the local file still matches expected manifest size.
- #65: Metadata ↔ Unity evidence retains original CDN raw path separately from local output path; exact path/hash evidence does not establish semantic ownership.
- #66: AWB subsong outputs remain distinct; duplicate destinations fail before rename; Skip detects later-numbered partial outputs.
- #67: done/error/version control events use a reliable queue separate from bounded progress/log traffic; Tk polling reschedules after callback errors.
- #68: each Master DB HTTPS redirect hop is validated, non-public DNS results are rejected, and TCP is pinned to the validated public IP while TLS hostname verification is preserved.
- #69: CSV/TSV scalar exports neutralize ASCII/full-width formula markers and leading controls without mutating caller data or changing JSON context.
- #70: Unity object payload reads are deferred until extraction; metadata peeking avoids unnecessary full reads and unreadable selected objects are skipped before creating output files.
- #71: CYSP animation count overflow, malformed varints, and out-of-range animation-table offsets are rejected.
- #72: Windows reserved device names, invalid punctuation/control characters, ADS syntax, trailing dot/space, and unsafe no-container Unity filenames are rejected.
- #73: positive truncated Story argument lengths raise a contextual error and trigger the existing .raw source-preservation fallback.

## 6. Residual risks and acceptance boundaries

- No real Story sample was tested for PR #73. The parser still needs broader real command-layout validation.
- No real CYSP output was opened in the target runtime/viewer during this audit.
- Real multi-subsong AWB conversion, large-bundle profiling, and manual Windows GUI/CLI workflows remain recommended acceptance tests.
- PR #68 disables environment/system HTTP proxy settings for Master DB requests; trusted proxy support needs a separate policy. Its real provider/CDN redirect chain should be exercised outside synthetic CI.
- Download responses without a positive trusted declared size still lack an absolute byte cap. Do not choose one arbitrarily; first measure legitimate AssetBundle and Master DB size distributions.
- CSV/TSV safety tests cover dangerous prefixes, but Excel/LibreOffice open/save/reopen acceptance remains recommended.
- The broader CDB writer/repack/signature path and generic asset replacement remain unimplemented; extraction and read-only analysis are not asset-swap readiness.
- No production module was proven dead. Do not delete indirect imports, compatibility launchers, or public API paths solely because they lack direct in-repository callers.

## 7. Merge checklist

- [ ] Branch is based on current main, not a stale PR branch.
- [ ] Review the full diff against main; no rollback of intervening changes.
- [ ] Exact-head Ubuntu and Windows `push` + `pull_request` CI all pass.
- [ ] Manual/real-game gates are complete or explicitly documented as residual.
- [ ] `src/__init__.py`, README version header, and Ledger preamble use the next consecutive patch.
- [ ] Verify PR merge state, then main SHA/version and post-merge CI.

Never treat this handoff as proof that a PR is currently mergeable; query live GitHub state before each merge.
