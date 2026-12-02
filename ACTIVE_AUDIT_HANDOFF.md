# Active Maintainer Audit — Verified Handoff

Last verified: 2026-12-03 (Asia/Jakarta)
Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta
Source of truth: current main, source/tests, live PR heads, exact-head Actions, and AGENTS.md. Reports and this file are navigation aids, not implementation proof.

> CURRENT MAIN: 4ae32fa817ed1a4a97c58714c398aca763a346fc — application 1.0.32 (PR #65 merged).
> Latest merged fix: PR #65 — preserve raw CDN path separately from local output path in Metadata ↔ Unity evidence.
> Current candidate: PR #66 — preserve distinct AWB subsong WAV outputs; candidate 1.0.33.

## 1. Mandatory restart

1. Read AGENTS.md, then AI_INDEX.md.
2. Read this handoff and LEDGER.md Section 16.
3. Read Ledger Sections 8–9 and 33–39 for inventory, metadata evidence, retry, Delta, and audio conversion.
4. Read relevant IMPLEMENTATION_STATUS.md rows and inspect their source/test pointers.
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

Every merged PR, including docs-only, increments patch exactly one. Next PR may use 1.0.33 only while main remains 1.0.32. Update src/__init__.py, README version header, and Ledger preamble in the same PR. Recalculate from live main before every merge. Never edit main directly.

## 3. Active candidate — PR #66

Branch: fix/awb-subsong-output-collisions
Base: main 4ae32fa817ed1a4a97c58714c398aca763a346fc
Candidate version: 1.0.33.

Confirmed defect:
- vgmstream emits AWB subsongs as voice;1.wav, voice;2.wav, voice;3.wav, etc.
- Current code removed the semicolon suffix from every output, causing all tracks to target voice.wav; later tracks overwrote earlier tracks.
- Skip mode checked only voice.wav and voice_1.wav, so a partial higher subsong such as voice_2.wav could be missed.

Candidate fix:
- Track 1 -> voice.wav; track 2 -> voice_1.wav; track 3 -> voice_2.wav.
- Precompute all destinations and reject collisions before moving any output.
- Non-overwrite mode checks all known semicolon, numbered, and base output patterns.
- Raw AWB remains unchanged.
- Regression tests cover three distinct subsong payloads, an explicit target collision, and Skip with only a later-numbered output.

Tests mock vgmstream output and do not use a real game AWB multi-subsong sample. Real-file acceptance remains a separate validation boundary.

## 4. Open backlog snapshot

| PR / area | Remaining work |
|---|---|
| #43 GUI control queue | Rebase old branch; exact-head CI and manual GUI completion/error/cancel/shutdown tests |
| #46 Story parser | Rebase; verify command semantics and zero-argument cases using real Story samples |
| #47 Image format/config paths | Rebase; compatibility tests for old settings and Windows |
| #48 CSV/TSV formula injection | Rebase; exact-head CI and inspect exports with dangerous cell prefixes |
| #49 Master DB HTTPS redirect/download | Keep blocked until redirects cannot reach private/loopback/link-local networks and unknown-size cap policy is defined |
| #55 Lazy Unity object reads | Rebase; profile real large bundles and test Windows extraction/corrupt objects |
| #56 CYSP parser bounds | Rebase; real game CYSP extraction and target viewer/runtime validation |
| #57 Windows output paths | Rebase after #55; manually check reserved filenames in GUI and CLI |

Original PR #52 targets stale main 70476bd... and is superseded by fresh-main PR #66; close it after #66 is opened. Original PR #50 was superseded by merged #65. Original PR #51 was superseded by merged #64. Old #42/#54/#53 were closed after #60/#61/#62 merged.

## 5. Current verified fixes in main

- #39/#40: manifest-aware preset handoff, original CDN media paths, Delta target review, output path containment, Master DB replacement ordering, and worker-local version sessions.
- #41: saved recipes preserve CDN Path scope.
- #44: streamed downloads stop when they exceed a positive declared size; unknown-size absolute caps remain unresolved.
- #45: Spine default-base cache is scoped per output directory.
- #58: malformed AssetBundle/Sound/Movie manifest rows are skipped without aborting later valid rows.
- #60/#63: retry records preserve AssetBundle content MD5, manifest, and TruthVersion; malformed queue containers and invalid size fields are rejected without overwriting the original file; GUI reports recovery errors.
- #61: schema v4 uses per-bundle object ordinals and an atomic migration with rollback tests.
- #62: malformed Delta state fails closed, retired Master tables do not abort unrelated exports, and recent changes move to the retention tail.
- #64: preview and content-profile pipeline persist re-indexed Unity inventory when text scanner version is stale.
- #65: Metadata ↔ Unity evidence compares raw CDN path identity while selected downloads still use the exact local output path.

## 6. Residual risks and acceptance boundaries

- AWB subsong logic is unit-tested against simulated vgmstream output; use a representative multi-subsong game AWB for final acceptance.
- #49 redirect SSRF: private/loopback/link-local destinations and DNS rebinding still require a robust policy.
- Unknown-size downloads have no absolute cap; measure legitimate AssetBundle and Master DB sizes before choosing one.
- Story command semantics need real game fixtures.
- CYSP correctness needs real game samples and target runtime/viewer validation.
- Downloader broad exception retry may retry permanent HTTP 4xx failures.
- Downloader temporary .part naming may collide across processes; reproduce before classifying as confirmed.
- GUI shutdown may leave worker/process-pool/subprocess jobs alive; reproduce on Windows.
- No production executable/module was proven dead. Do not remove compatibility launchers or indirect imports based only on low direct references.

## 7. Merge checklist

- [ ] Branch is based on current main and has no commits behind.
- [ ] Full diff checked for accidental rollback of merged fixes.
- [ ] Regression tests cover distinct subsong contents, output collisions, and Skip behavior.
- [ ] Exact final-head Ubuntu and Windows push + pull_request workflows all pass.
- [ ] Version, README, Ledger preamble, implementation status, and handoff agree.
- [ ] Main SHA/version and post-merge CI are rechecked after merge.

Always query live GitHub state before deciding to merge.