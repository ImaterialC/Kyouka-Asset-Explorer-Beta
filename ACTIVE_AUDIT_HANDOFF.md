# Active Maintainer Audit — Verified Handoff

Last verified: 2026-12-03 (Asia/Jakarta)
Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta
Source of truth: current main, source/tests, live PR heads, exact-head Actions, and AGENTS.md. Reports and this file are navigation aids, not implementation proof.

> CURRENT MAIN: 57db12563d105b95157465bf40fd6e24006f56bb — application 1.0.36 (PR #69 merged).
> Latest merged fix: PR #69 — harden translation CSV/TSV formula/control-prefix handling across every scalar output field.
> Current candidate: PR #70 — defer Unity AssetBundle object payload reads until extraction; candidate 1.0.37.

## 1. Mandatory restart

1. Read AGENTS.md, then AI_INDEX.md.
2. Read this handoff and LEDGER.md Section 16.
3. Read Ledger Sections 7–9 and 33–42 for Master DB network boundaries, inventory, metadata evidence, retry, Delta, audio conversion, GUI queue reliability, translation export safety, and lazy Unity extraction.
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
| #66 | 1.0.33 | Preserve distinct AWB subsong WAV outputs and reject destination collisions | 6e418c36947a4747b0f2c531020600cbe291761f |
| #67 | 1.0.34 | Reliable GUI control-event delivery and resilient Tk polling | c6a30067e95bb0f86e03750ae7461317ebe07c7f |
| #68 | 1.0.35 | Validate Master DB HTTPS redirect destinations and pin connections to public IPs while retaining TLS hostname verification | 0652d2ed8ee40b7b0ea80b28c8ef1e3727d991ea |
| #69 | 1.0.36 | Harden translation CSV/TSV export against formula/control-prefix injection | 57db12563d105b95157465bf40fd6e24006f56bb |

Every merged PR, including docs-only, increments patch exactly one. Next PR may use 1.0.37 only while main remains 1.0.36. Update src/__init__.py, README version header, and Ledger preamble in the same PR. Recalculate from live main before every merge. Never edit main directly.

## 3. Active candidate — PR #70

Branch: fix/lazy-unity-object-metadata-current-main  
Base: main 57db12563d105b95157465bf40fd6e24006f56bb  
Candidate version: 1.0.37.

Confirmed performance defect:
- BundleFile.__init__() previously evaluated name and path to populate cached protocol fields.
- Name resolution and path resolution both forced the UnityPy object reader to parse the complete serialized payload.
- This occurs during supported-object wrapper creation before filename/content/existing-output selection. Large mixed bundles may parse payloads that are never extracted.

Candidate correction:
- Remove constructor-time name/path/size reads.
- Capture container metadata separately from payload.
- Use optional UnityPy peek_name() for lightweight output naming.
- Fall back to a lazy full object read when peek_name is missing, empty, or fails.
- Only parse full payload when process_data() runs for a selected extraction.
- If a selected object is unreadable, report it and skip before creating the destination folder.
- Existing-output Skip can now resolve the filename/path and return without parsing the image/TextAsset payload.

Validation boundary:
- Exact-head Ubuntu and Windows push + pull_request workflows must pass.
- Inventory metadata/text inspection remains a separate read path and is not made lazy by this PR.
- No representative large real game AssetBundle has been profiled here; do not claim a measured speed or memory improvement.
- Manual Windows extraction and corrupt-object acceptance, and a large-bundle profile, remain outstanding.

## 4. Open backlog snapshot

| PR / area | Remaining work |
|---|---|
| #46 Story parser | Rebase old branch; verify command semantics and zero-argument cases using real Story samples |
| #47 Image format/config paths | Rebase; compatibility tests for old settings and Windows |
| #70 Lazy Unity object payload reads | Fresh-main candidate 1.0.37; exact-head CI, profile representative large bundles, manual Windows extraction/corrupt-object acceptance |
| #56 CYSP parser bounds | Rebase onto current main; real game CYSP extraction and target viewer/runtime validation |
| #57 Windows output paths | Rebase after #70 merges; preserve its Windows path validation/tests, then exact-head CI and manual GUI/CLI checks |
| Master DB unknown-size maximum | Measure legitimate current Master DB size distributions before choosing an absolute cap; do not pick an arbitrary value |
| Excel/LibreOffice CSV acceptance | Formula hardening is merged in #69; manual open/save/reopen behavior remains recommended |

Superseded branches: #43 was replaced by merged #67; #49 was replaced by merged #68; #48 was replaced by merged #69; #52 was replaced by merged #66; #50/#51 were replaced by merged #65/#64. Older #42/#54/#53 were closed after #60/#61/#62 merged. Original #55 is stale and is superseded by current-main PR #70.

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
- #66: vgmstream subsongs map to unique WAV paths; collisions fail before rename and Skip detects later-numbered partial tracks. Real AWB acceptance is still outstanding.
- #67: GUI activity updates remain bounded while done/error/version control events use a reliable queue; callback errors are isolated and Tk polling is restored in finally. Manual Windows GUI acceptance remains outstanding.
- #68: Master DB requests validate every redirect hop, reject non-public DNS answers and IPv6 transition/NAT64 destinations, and pin TCP sockets to the checked IP while preserving TLS hostname verification. Unknown-size cap and live provider redirect acceptance remain open.
- #69: GUI category CSV/TSV sanitizes every scalar cell for formula/control prefixes; JSON context and caller records are preserved. Manual spreadsheet save/reopen acceptance remains recommended.

## 6. Residual risks and acceptance boundaries

- PR #67 manual Windows GUI acceptance is still outstanding.
- PR #68 refuses environment/system HTTP proxy configuration for Master DB requests; proxy support needs a trusted-proxy policy. Its live Robo Ninon → signed CDN redirect chain acceptance is also outstanding.
- Master DB responses without a positive declared length still have no absolute byte cap. Measure legitimate database sizes before selecting one.
- PR #69 apostrophe-prefix sanitization is a common spreadsheet mitigation, not a universal guarantee; manually test Excel/LibreOffice open and save/reopen.
- PR #70 does not make AssetInventory metadata/text scanning lazy; that path still reads supported objects for classification/indexing. Large real-game bundle profiling and Windows extraction remain outstanding.
- Story command semantics need real game fixtures.
- CYSP correctness needs real game samples and target runtime/viewer validation.
- Downloader broad exception retry may retry permanent HTTP 4xx failures.
- Downloader temporary .part naming may collide across processes; reproduce before classifying as confirmed.
- GUI shutdown may leave worker/process-pool/subprocess jobs alive; reproduce on Windows.
- No production executable/module was proven dead. Do not remove compatibility launchers or indirect imports based only on low direct references.

## 7. Merge checklist

- [ ] Branch is based on current main and has no commits behind.
- [ ] Full diff checked for accidental rollback of merged fixes.
- [ ] Regression tests cover queue saturation, final-state ordering, and callback failure.
- [ ] Exact final-head Ubuntu and Windows push + pull_request workflows all pass.
- [ ] Manual Windows GUI acceptance is performed or explicitly retained as a documented residual limitation.
- [ ] Version, README, Ledger preamble, implementation status, and handoff agree.
- [ ] Main SHA/version and post-merge CI are rechecked after merge.

Always query live GitHub state before deciding to merge.