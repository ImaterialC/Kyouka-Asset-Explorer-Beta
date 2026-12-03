# Active Maintainer Audit — Verified Handoff

Last verified: 2026-12-03 (Asia/Jakarta)
Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta
Source of truth: current main, source/tests, live PR heads, exact-head Actions, and AGENTS.md. Reports and this file are navigation aids, not implementation proof.

> CURRENT MAIN: e4377366c460db96b152eafef42e6933f7f9417e — application 1.0.41 (PR #74 merged).
> Latest merged fix: PR #74 — sanitizes malformed runtime configuration and enforces PNG/WebP/JPG image suffixes at settings, CLI, GUI, and BundleFile output boundaries.
> Active candidate: PR #75 — cross-process downloader temporary-file isolation and permanent HTTP 4xx retry classification; candidate 1.0.42.

## 1. Mandatory restart

1. Read AGENTS.md, then AI_INDEX.md.
2. Read this handoff and LEDGER.md Section 16.
3. Read Ledger Sections 7–9 and 33–47 for Master DB network safety, inventory, metadata evidence, retries, Delta, GUI queue, translation export, lazy Unity extraction, Story parsing, config, and downloader behavior.
4. Read relevant IMPLEMENTATION_STATUS.md rows and inspect source/tests.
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
| #74 | 1.0.41 | Runtime config type safety and PNG/WebP/JPG output-format validation | e4377366c460db96b152eafef42e6933f7f9417e |

Every merged PR, including docs-only, increments patch exactly one. The next merge may use 1.0.42 only while main remains 1.0.41. Update src/__init__.py, README version header, and Ledger preamble in the same PR. Recalculate immediately before merge. Never edit main directly.

## 3. Active candidate — PR #75

Branch: fix/downloader-temp-isolation-retry-policy
Base: main e4377366c460db96b152eafef42e6933f7f9417e
Candidate version: 1.0.42

Scope:
- Replace destination + thread-ID .part names with a short exclusive tempfile.mkstemp() file in the destination directory. This avoids collisions between independent processes downloading the same destination and keeps os.replace() atomic.
- Ensure the unique temp file is removed on success, retry, cancellation, permanent failure, and BaseException cleanup.
- Stop retrying permanent HTTP client errors (400/401/403/404/405/409/410/413/etc.). Continue retrying 408, 425, 429, network errors, integrity/truncation failures, and server errors using bounded backoff.
- Preserve existing size and MD5 validation and thread-local HTTP Sessions.
- Regression tests cover unique temp files, one-attempt HTTP 404, retry/success after HTTP 429, and status classification.

Validation gate:
- Exact-head Ubuntu and Windows push + pull_request workflows must all pass.
- Candidate does not introduce an absolute cap for unknown-size downloads; that policy remains open pending real size-distribution measurement.

## 4. Open backlog / acceptance snapshot

| Area | Remaining work / acceptance |
|---|---|
| PR #75 downloader hardening | Exact-head CI; review concurrent same-destination process behavior and HTTP retry classification |
| Story parser | PR #73 merged; validate representative real Story assets and command semantics (zero-argument, TAG/speaker, print concatenation) |
| Lazy Unity extraction | PR #70 merged; profile representative large bundles and manual Windows extraction/corrupt-object checks |
| CYSP conversion | PR #71 merged; open generated .skel from real game CYSP in target viewer/runtime |
| AWB conversion | PR #66 merged; real multi-subsong AWB acceptance remains desirable |
| GUI control lifecycle | PR #67 merged; manual Windows success/failure/cancel and shutdown acceptance remains outstanding |
| Windows paths | PR #72 merged; manually verify common game paths through GUI/CLI |
| CSV/TSV spreadsheet behavior | PR #69 merged; manually open/save/reopen in Excel and LibreOffice |
| Master DB network | PR #68 blocks non-public redirect destinations and pins the validated IP. Real Robo Ninon to signed CDN chain acceptance remains outstanding. System HTTP proxy is disabled pending a trusted-proxy policy. |
| Unknown-size download maximum | No absolute cap when no positive trusted declared size exists. Measure legitimate AssetBundle/Master DB sizes before choosing a cap; do not choose arbitrarily. |
| Image conversion | PR #74 merged; manual GUI/CLI conversions using real PNG, WebP, and JPG outputs remain recommended |
| Independent multi-AI audit | After all pending fixes are merged and docs synchronized, freeze one main SHA/version and repeat independent five-AI debugging. Cross-check duplicate findings, require source/test evidence, then implement only independently verified defects. |

## 5. Current verified fixes in main

- #64 scanner-version re-index persists refreshed Unity text inventory for existing local bundles that match manifest size.
- #65 Metadata to Unity evidence preserves original raw CDN path separately from local output path.
- #66 AWB subsong outputs stay distinct; duplicate destinations fail before rename and Skip recognizes later-numbered partial outputs.
- #67 reliable GUI control events use a separate queue from bounded activity traffic; Tk polling recovers after callback errors.
- #68 Master DB redirects are validated per hop, non-public DNS destinations are rejected, and TCP connects to the validated public IP with TLS hostname verification retained.
- #69 CSV/TSV scalar exports neutralize ASCII/full-width formula markers and leading controls; JSON/context and caller data remain unchanged.
- #70 Unity object payload reads are deferred until extraction; metadata peeking avoids unnecessary full reads.
- #71 CYSP count overflow, malformed varints, and out-of-range animation-table offsets are rejected.
- #72 Windows reserved names, invalid punctuation/control characters, ADS colon, trailing dot/space, and unsafe no-container Unity names are rejected.
- #73 positive truncated Story argument lengths raise contextual errors and trigger .raw preservation.
- #74 config JSON roots/fields are sanitized independently and image suffixes are allowlisted at settings, CLI, GUI, and BundleFile output boundaries.

## 6. Residual risks and acceptance boundaries

- Downloader responses without a positive trusted declared size still lack an absolute byte cap.
- PR #68 disables environment/system proxy settings; trusted proxy support needs its own policy.
- Real game Story command layout/semantics and CYSP runtime output remain unverified by synthetic tests.
- Large AssetBundle profiling, real AWB conversion, GUI/CLI Windows acceptance, real image conversions, and spreadsheet open/save/reopen remain outstanding recommendations.
- Generic CDB writer/repack/signature and end-to-end asset swapping remain unimplemented.
- No production module was proven dead. Do not remove indirect imports, compatibility launchers, or public API paths only because direct references are few.

## 7. Merge checklist

- [ ] Branch is based on live main; no stale rollback.
- [ ] Full diff reviewed against current main.
- [ ] Exact-head Ubuntu and Windows push + pull_request CI all pass.
- [ ] Manual/real-game gates are passed or explicitly documented as residual.
- [ ] src/__init__.py, README and Ledger carry next consecutive patch.
- [ ] Verify merge state, main SHA/version, and post-merge CI.

Never treat this handoff as proof a PR is mergeable; re-query GitHub before every merge.