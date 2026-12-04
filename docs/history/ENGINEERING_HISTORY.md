# Engineering History Archive

This file preserves milestone and PR records migrated out of the technical ledger. It is historical context, not an active bug tracker, feature-status document, or roadmap.

**Reading rule:** Do not load this archive during routine task setup. Search for the relevant PR or milestone only when investigating a regression or tracing why a behavior was introduced. Verify all historical claims against current source, tests, and live GitHub state before acting.

## 16. Milestone and historical PR index

Use this index to find the relevant historical discussion. Open the smallest relevant PR set; do not read the entire closed-PR archive by default. Each link is a durable record of scope, rationale, implementation, and review/CI context.

| PR | Milestone |
| :--- | :--- |
| [#1](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/1) | Interactive CLI, settings and core stability |
| [#2](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/2) | Desktop GUI, launchers and offline converter |
| [#3–4](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/3) · [#4](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/4) | Python launcher compatibility and Windows batch fixes |
| [#5–6](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/5) · [#6](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/6) | 1.0.6 branding, English UI and support/about polish |
| [#7](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/7) | Settings persistence and preset hand-off |
| [#8–10](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/8) · [#9](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/9) · [#10](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/10) | Master DB metadata, content filters and metadata-to-CDN links |
| [#11](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/11) | Parallel conversion and Metadata/preset/preview refinement |
| [#12–16](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/12) · [#13](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/13) · [#14](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/14) · [#15](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/15) · [#16](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/16) | Original CDN filenames, Unity inventory, typed ID correlation and runtime state |
| [#17](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/17) | Master DB Japanese-text search/export |
| [#18](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/18) | Japanese text extraction from local Unity AssetBundles |
| [#19–21](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/19) · [#20](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/20) · [#21](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/21) | DB/Unity evidence, selected CDN candidate inspection and typed identifiers |
| [#22](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/22) | README/ledger baseline and Metadata Explorer/Unit browsing |
| [#23](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/23) | Category-scoped Master DB corpus export; application 1.0.9 |
| [#24](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/24) | Bounded parallel download reliability, failure persistence, AI onboarding and precise progress; application 1.0.10 |
| [#25](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/25) | Stage-aware failed-task retry, size-verified CDN recovery, cross-platform regression tests and persistent roadmap; application 1.0.11 |
| [#26](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/26) | Delta Update, translation corpus refresh, saved download/Delta recipes, beginner tooltips and CPU-aware conversion workers; application 1.0.12 (merged at `abab7a0`) |
| [#27](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/27) | Complete hover guidance for Help menu commands; application 1.0.13 (merged at `c4a0a91`) |
| [#28](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/28) | Streaming CSV/TSV translation corpus exports with preserved source/context; application 1.0.14 (merged at `983907d`); Windows/Ubuntu CI passed |
| [#32](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/32) | Application 1.0.15: compact splash branding, live CLI/launcher version parity, lazy UnityPy loading and faster startup (merged at `0974431`) |
| [#33](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/33) | Application 1.0.16: separate AssetBundle content MD5 from the CDN pool token, verify download/cache bytes, and add integrity regression tests; merged at `f5a63a2`; PR-head and post-merge Windows/Ubuntu CI each passed with 252 tests per platform |
| [#34](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/34) | Documentation-only continuity sync after 1.0.16: consolidate version/document ownership, record the `redive_jp.db` mirror lead, and specify Parser Validation Lab requirements; merged at `d1736fb`; no application version change |
| [#35](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/35) | Application 1.0.17: initial read-only Parser Validation Lab CLI, manifest integrity gates, bounded UnityPy stages, JSON reports, and 20 regression tests; merged at `deeed69`; exact PR-head and post-merge Windows/Ubuntu CI each passed with 272 tests per platform |
| [#36](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/36) | Documentation-only post-merge handoff sync: record PR #35 as merged, capture post-merge CI evidence, and document the `redive_jp.db` retrieval DNS blocker; merged at `026cf68`; no application version change |
| [#38](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/38) | Application 1.0.19: CDN root filtering, adaptive Download panel, header compaction, and selectable Master DB provider; merged at `70476bd` |
| [#39](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/39) | Application 1.0.20: manifest CDN handoff, Delta review, and Help workflow; merged at `6dbc298` |
| [#40](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/40) | Application 1.0.21: output path containment, CDN path identity, Master DB refresh ordering, and per-thread version-probe sessions; merged at `12cc070` |
| [#45](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/45) | Application 1.0.22: scope Spine default-base cache per output directory; merged at `72837af` |
| [#41](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/41) | Application 1.0.23: persist CDN Path filters in saved presets; merged at `823df3d` |
| [#44](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/44) | Application 1.0.24: stop streamed downloads immediately when they exceed a positive declared size; merged at `6224f06` |
| [#58](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/58) | Application 1.0.25: skip malformed CDN manifest rows without aborting discovery across AssetBundle, Sound, and Movie manifests; merged at `e28c758` |
| [#59](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/59) | Documentation-only continuity update: consolidate active audit handoff, record PR #58, and align docs; application 1.0.26; merged at `915e2bc` |
| [#60](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/60) | Application 1.0.27: preserve AssetBundle retry content MD5/manifest/TruthVersion, fail closed on malformed failed-task state, and surface queue recovery errors safely in GUI; merged at `61b7b97` |
| [#61](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/61) | Application 1.0.28: use per-bundle Unity object ordinals, preserve object/text identity, and transact schema-v4 migration with rollback coverage; merged at `3f94122` |
| [#62](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/62) | Application 1.0.29: fail closed on malformed Delta state, continue exports when Master DB tables are retired, and refresh recent-key retention; merged at `597abfd` |
| [#63](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/63) | Application 1.0.30: validate failed-task record size fields while preserving malformed queue files and legacy numeric-string sizes; merged at `9b03b1b` |
| [#64](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/64) | Application 1.0.31: persist Unity object/text re-indexes when existing bundle rows use an older text-scanner version; merged at `efb2fca` |
| [#65](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/65) | Application 1.0.32: preserve raw CDN path separately from local output path in Metadata ↔ Unity evidence; merged at `4ae32fa` |
| [#66](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/66) | Application 1.0.33: preserve distinct vgmstream AWB subsong WAV outputs, reject destination collisions, and detect later numbered outputs in Skip mode; merged at `6e418c3` |
| [#67](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/67) | Application 1.0.34: protect done/error/version GUI control events from activity-queue backpressure and keep Tk polling alive after callback errors; merged at `c6a3006` |
| [#68](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/68) | Application 1.0.35: validate each Master DB HTTPS redirect destination, reject non-public DNS results, and pin TCP connections to the validated IP while preserving TLS hostname verification; merged at `0652d2e` |
| [#69](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/69) | Application 1.0.36: harden translation CSV/TSV export against ASCII/full-width formula markers and leading control prefixes across scalar columns; preserve numeric values, JSON context, and caller data; merged at `57db125` |
| [#70](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/70) | Application 1.0.37: defer Unity AssetBundle object payload reads until extraction; use `peek_name`/container metadata for naming and skip unreadable selected objects before creating output; merged at `68a9116` |
| [#71](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/71) | Application 1.0.38: reject CYSP animation-count overflow, malformed varints, and truncated animation-table offsets; preserve the PR #45 per-instance base cache; merged at `bbf1d91` |
| [#72](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/72) | Application 1.0.39: reject Windows-reserved device names, invalid path characters, ADS syntax, and trailing dot/space; validate no-container Unity filenames while preserving lazy reads; merged at `9ca4209` |
| [#73](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/73) | Application 1.0.40: reject positive truncated Story arguments and preserve original TextAsset bytes through the `.raw` fallback; merged at `693b09f` |
| [#74](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/74) | Application 1.0.41: sanitize malformed runtime settings and enforce a PNG/WebP/JPG allowlist across settings, CLI, GUI, and `BundleFile` output naming; merged at `e437736` |
| [#75](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/75) | Application 1.0.42: isolate downloader temporary files with `tempfile.mkstemp()` and separate transient HTTP 408/425/429 retries from permanent 4xx errors; merged at `b2074c2` |
| [#76](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/76) | Application 1.0.43: reduce human README, split technical ledger into `docs/ledger/` subsystem files, and archive chronological PR history in `docs/history/ENGINEERING_HISTORY.md`; merged at `1d21d22` |

---

## 18. Delta Update, reusable presets, beginner tooltips, and CPU-aware workers (PR #26 merged in 1.0.12)

### 18.1 User requirements captured

- The Quick Target Preset list must act as instant shortcuts, not merely fill filter boxes and leave the user to manually configure the rest.
- **Delta Update must be the first/top preset.** It compares what is new/changed, not just filenames or broad static patterns.
- Delta must combine two independent update sources: current CDN TruthVersion manifests and the validated Master DB.
- The user must be able to restrict the Delta download to **All new/changed**, **Event-linked only**, or **Unit-linked only**. Optional sound/movie raw downloads can be included separately.
- Changed/new Japanese-bearing Master DB rows must be exported into translation-ready JSON as part of the Delta workflow, so the user can prepare the newly required translation corpus with one action.
- The user can record a reusable preset/recipe and replay it later. A saved recipe can represent either ordinary download filters/options or a Delta scope/media selection.
- Provide beginner-friendly hover tooltips for GUI controls and a longer Quick Guide.
- Multi-core conversion/parsing must be verified and explained honestly. The question whether 8 is a physical maximum or application limit must be answered accurately.

### 18.7 Files added/changed for this milestone

- Added: `src/delta_update.py`
- Added: `src/preset_store.py`
- Added: `tests/test_delta_update.py`
- Added: `tests/test_preset_store.py`
- Added: `tests/test_worker_policy.py`
- Changed: `src/gui.py`, `src/config.py`, `src/dataminer.py`, `tests/test_download_reliability.py`, `src/__init__.py`, `README.md`, and the technical ledger.

### 18.8 Completion status / hand-off

- **Completed and merged:** PR [#26](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/26), squash merge commit `abab7a02bcf5de65dce8151f894547b798d467e3`.
- Application version at merge: **1.0.12** (`src/__init__.py` and `README.md` synchronized).
- Final exact PR head: `4470f2db4fc3d5e632c8a6d7b6527706b1c49607`.
- Final GitHub Actions run 806 passed on Ubuntu and Windows for that exact head: compileall, UnityPy verification, GUI/assets import, and 238 unit tests on each OS. No test failures. No local test run is claimed.
- Earlier CI attempts found and corrected an indentation error, stale GUI handlers/test assumptions, a translation entry identity that changed with source text, failure to preserve translator-entered text, and a Windows-only CPU-affinity test assumption. The final CI is green after those fixes.
- The 2,002-row regression test confirms unresolved Master DB IDs are not silently truncated. Recent matched-ID history remains bounded at 5,000; the full current Master DB ID catalogue is also used to classify new/changed CDN targets.
- Follow-up items recorded at the time of PR #26: real-game large Master DB/manifest performance benchmarks, manual GUI workflow validation on Windows, dynamic-control tooltip coverage, and per-target partial-success handling. PR #27 subsequently covered the Help-menu command rows; see Section 19. Re-check the current source and live workflow before treating any item as open.
- The measured Delta performance/reliability pass was the next recommendation at the time of the 1.0.12 milestone. This is historical context, not the current project priority. Current priorities and exit criteria are maintained in the root `ROADMAP.md`; synthetic CI tests still do not prove real CDN-to-DB semantic ownership or full parser compatibility.

---

## 19. Complete Help-menu tooltip coverage (1.0.13 follow-up)

User requirement: beginner hover guidance should cover every GUI function/button, not only the main tab controls.

- The 1.0.12 recursive tooltip installer covers buttons, checkboxes, radio buttons, entries, spinboxes, comboboxes, tree views, notebooks, scrollbars, listboxes, text widgets, and clickable labels. Dynamically created windows schedule the installer after construction.
- Tk `Menu` command rows are not child widgets, so the recursive installer cannot discover them. This follow-up explicitly attaches the existing delayed tooltip helper to the Help menu and resolves the hovered command row by menu index.
- Help menu commands now explain: Quick Guide, About, Support the Author, Project Repository, and Report an Issue.
- A headless regression test verifies the menu-row lookup and tooltip text.
- **Completed and merged:** PR [#27](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/27), squash merge commit `c4a0a9158a4152f59cffc445c138d66642236edb`. Application version at merge: **1.0.13**.
- Files changed in this follow-up: `src/gui.py`, `tests/test_gui_settings_and_presets.py`, `src/__init__.py`, `README.md`, and the technical ledger.
- GitHub Actions run 815 passed on Windows and Ubuntu: compileall, UnityPy verification, GUI/assets imports, and 239 unit tests on each OS. The Help menu commands have hover explanations. Next tooltip audit: dynamic third-party dialogs and any future menus added to the application.

---

## 20. Context-document ownership and continuity

Navigation, ownership, authority, and task-routing rules are defined once in `AI_INDEX.md`. The documentation update contract lives in `AGENTS.md`. Do not restate either table here.

---

## 21. Master Data CDB research

Active research state, manifest snapshots, hashes, CDB reader evidence, unresolved questions, and next experiments live in `RESEARCH_NOTES.md` Sections 6–9 and the task list in `ROADMAP.md` Priority 0. Nothing in this section is an implemented Kyouka capability. Do not duplicate mutable snapshot facts (TruthVersion, sizes, SHAs, commit references) here.

The independent `Coneshell_call` source was inspected and provides a reader-only `-cdb` extraction path via `OpenCustomVFS()`. It does not implement a CDB writer; its declared `Pack` function pointer is unused by the CDB command. The DLL dependency is Cygames code and is not covered by the wrapper source's MIT license. See `RESEARCH_NOTES.md` Section 7 for evidence.

---

## 22. AssetBundle byte-integrity verification (PR #33 merged)

PR #33 closes the manifest-hash gap described in `RESEARCH_NOTES.md` Section 6 without changing the meaning of the existing CDN URL token.

- `src/manifests/manifest.py` parses field 2 as the full content MD5 and field 3 as the CDN pool token.
- `AssetBundle.content_md5` stores the normalized MD5; `AssetBundle.hash` is unchanged and remains the pool token used by `AssetBundle.url`, Delta identity, and existing inventory keys.
- `AbstractManifestFile.download()` forwards an optional content MD5. Non-AssetBundle files do not gain a made-up digest.
- `RobustDownloader.download()` computes the MD5 incrementally while streaming and validates it with the expected byte count before `os.replace`. Hash mismatch is a failed download; the previous destination is preserved and the temporary file is removed.
- In normal Skip mode, a non-empty cached AssetBundle is reused only when its expected size and manifest MD5 match. A mismatched digest makes the cache stale and causes a fresh download. Skip Any remains an explicit speed-first bypass and does not validate the content of an existing non-empty file.
- `tests/test_manifest_integrity.py` covers same-size corruption, rejection without replacing the previous file, cache re-download, cache hit, field separation, unchanged pool-token URL construction, and MD5 forwarding.
- **Scope boundary:** this verifies the raw AssetBundle bytes represented by the manifest. It does not parse Unity objects, verify CDB samples, migrate the Unity inventory's `content_hash` column, or implement any asset editing/repacking.

**Merged:** PR [#33](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/33), merge commit `f5a63a206e68dc8c079f92c62931d28405a8ea3c` (application 1.0.16). Exact PR head `9d25b009561f28b4bee571e9d3125ea58f469d8c` passed Windows and Ubuntu quality jobs, including all five new integrity tests and 252 total unit tests per platform. The exact post-merge `main` commit `f5a63a206e68dc8c079f92c62931d28405a8ea3c` also passed run [46850742467](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46850742467): all quality steps passed and 252 tests ran on each platform.

---

## 23. Parser Validation Lab — initial CLI diagnostic (PR #35 merged in 1.0.17)

- PR [#35](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/35) merged application **1.0.17** into `main` at `deeed697ebac86f86a3eb664e3d057f4e1233367`.
- `src/parser_lab.py`, `src/cli.py`, and `tests/test_parser_lab.py` introduced the initial read-only CLI diagnostic harness and 20 synthetic regression tests.
- Both the exact PR head and the post-merge `main` commit passed Windows and Ubuntu CI with 272 tests per platform (post-merge run [46860019039](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46860019039)).
- Synthetic tests do not prove parsing of real supplied samples such as `1236001.unity3d`, and `.cdb`/`.sig` remain unsupported.
- Current API, CLI flags, stage model, and limits live in [Unity pipeline — Parser Validation Lab](../ledger/UNITY_PIPELINE.md#parser-validation-lab-api-and-stage-specification).

---

## 24. Compact GUI workspace, activity-log tab, and task-state locking (historical UX milestone)

### User problem and intended outcome

The former GUI kept a large Activity/Log dock beneath the main notebook. Its text output and helper descriptions consumed vertical room even when no task was running, while the resizable split could reduce the workspace. The compact UX update moved the log into a dedicated tab and placed task state in a fixed footer.

### Layout and information hierarchy

- The primary notebook contains Download, Manifests, Converter, Glossary, Failed, Spine, Settings, Metadata, and Log (later refined with Preview as a peer tab in Section 25/26).
- The former always-visible log dock was removed. The Log tab owns the bounded, tagged activity text widget and compact icon-only Clear / Save controls.
- Task stage, statistics, progress bar, percent, and Cancel were placed in a fixed footer outside the notebook (TruthVersion later returned to the upper-right header in Section 26).
- Main and nested notebook tabs and common buttons use shorter padding and narrower uniform tab widths.
- Explanatory copy that repeated the same concepts beneath preset, filter, Bundle Content, and conversion controls moved into hover tooltips.
- Delta scope and Include A/V were arranged on one row. The Include A/V tooltip states that `.awb`/`.usm` additions/changes are downloaded raw and are not converted in the Delta translation workflow.
- Hover tooltips use a short delay (90 ms) and flip above or left near an edge before clamping.

### Task interaction contract

- Starting a data download, Delta run, retry, local conversion, Spine dependency download/build, or relevant Unity inspection/cross-reference selects the Log tab automatically. Preview-only and metadata-browse tasks retain their own workspace.
- While a background task is active, state-changing buttons, inputs, and options are disabled to prevent overlapping jobs or changes to a run's captured settings. Main/nested tab navigation and read-only result selection remain available.
- Cancel and Save Log remain available throughout a task. Clear Log is disabled while busy so streamed diagnostic output cannot be erased accidentally.
- When the task completes or fails, the saved widget states are restored, including controls that were already disabled or readonly before the task.
- Direct callbacks reachable from read-only Treeview selection/double-click events are guarded as well, so they cannot mutate presets, filters, or metadata queues during an active task.

### Historical note

This UX design evolved through Sections 25 and 26 (where Apply Filters / Run Preset were replaced by double-click filter application plus explicit Preview Targets / Start Download / Run Delta Update) and was merged into `main` in PR #38 (application **1.0.19**). Automated/headless checks do not replace manual Windows UI review at normal and narrow window sizes.

---

## 25. Download navigation, preset interaction, and selectable Master DB provider (historical UX milestone)

### Download workspace and preset behavior

- Download contains one continuous Targets & Filters workspace. Bundle Content and Download Options are groups in the right column, not separate notebook pages. Preview is a peer tab in the main notebook.
- Target filters and filename exclusions remain pre-download filters. Bundle Content selection is separate because a `.unity3d` file is a container: its contents can only be inspected after the containing file is available locally. Strict cache-only is the opt-in exception that may skip unindexed bundles before download; it can miss new bundles and is disabled by default.
- The RegEx checkbox replaces Literal Search. It is checked by default and applies regex semantics to Manifest, AssetBundle, and File filters. Unchecking it switches those fields to literal matching. Except remains a comma-separated, case-insensitive literal filename exclusion.
- Ordinary Quick Target Presets are applied by double-click. The app verifies the selected preset against the current TruthVersion and fills the resolved filters only. It does not open Preview or start a download. Users explicitly press Preview Targets and Start Download.
- The old Apply Filters and Run Preset buttons were removed. The compact preset action row has Save Preset, Delete Preset, and Run Delta Update. Run Delta Update is enabled only for the built-in Delta preset or a saved Delta recipe because Delta is a live snapshot comparison rather than a static filter recipe.
- A normal saved download recipe restores filters/options on double-click, then awaits the user's explicit Preview and Start Download actions.

### Header status and interaction

- TruthVersion lives in the header, not the progress footer. Its tooltip explains that it identifies the game data/CDN release and is distinct from the application version. Startup checks the current value; double-click the version label to run the previous Detect action manually. The redundant Detect button was removed.
- Header tool indicators are named UnityPy, Audio codec, Video codec, and Master DB. Hover text describes UnityPy, vgmstream/vgmstream-cli (audio codec), and UsmToolkit (video codec); codec indicators remain clickable to open upstream projects.
- Clicking the Master DB indicator checks the configured provider, validates the local SQLite file, and downloads/installs if missing or outdated. Its tooltip reports provider, local version/source/size, and the next action.
- If the Master DB is absent, Metadata shows an explicit install notice and disables functions that depend on it. CDN discovery/download, manifests, local conversion, and local Unity inventory export remain available. Direct callback guards prevent disabled DB operations from being invoked accidentally.

### Third-party Master DB ownership and provider settings

- The Master DB is third-party content and is not bundled or committed. Git ignore rules cover the canonical runtime file and common versioned legacy snapshots.
- Runtime settings added `master_db_source` and `master_db_custom_url`. The provider selector defaults to Robo Ninon and also supports a custom direct HTTPS URL. A custom endpoint must return the database file itself and expose useful HEAD metadata (for example a versioned filename, ETag, or Content-Length).
- `DatabaseUpdater.for_settings` resolves the provider centrally. Dataminer metadata access, the GUI update indicator, and Delta Update use the saved choice. Switching provider is treated as a different source even when the reported version is identical.
- Every downloaded/adopted candidate still passes the existing SQLite integrity and required-schema validation before it becomes active. Without a local Master DB, Metadata functions remain unavailable rather than pretending the bundled application contains an authoritative database.

### Tests and release checks

- GUI tests cover double-click applying filters rather than auto-downloading, main-level Preview navigation, and Metadata unavailable/available control states.
- Updater tests cover the default Robo Ninon provider, direct HTTPS custom providers, rejection of empty/non-HTTPS URLs, and provider switching that triggers an update check.

---

## 26. CDN root filtering, adaptive Download panel, and header compaction (PR #38 merged in 1.0.19)

### CDN path selection and preset semantics

- The former Quick Preset CDN Path column was reference text only. It became a real pre-download filter over each manifest entry's original CDN path.
- Current known roots are `a/` (Unity AssetBundles), `v/` (character voice), `b/` (background music), `s/` (sound effects), and `m/` (video). The Target Filters dropdown offers those roots and puts `* — All CDN Paths` last.
- Path selection is applied consistently in live preset verification, GUI Preview, GUI Start Download, and CLI preset preview/download. AssetBundle entries use their original `raw_path`; audio/video entries use their original manifest `_path` (later extended with `raw_path` in PR #39). Local output paths are never used to infer a remote root.
- The final built-in `*` row resets CDN Path to wildcard, Manifest, AssetBundle, File, and Except filters to empty, and Bundle Content to All with strict cache-only disabled. Download mode and conversion checkboxes remain configured as before. The row never starts a download; users still review Preview and explicitly start.
- CDN Path is included in GUI and Dataminer preview request keys, preventing a preview for one root from being reused for another. Entries without original remote path metadata fail closed for a specific root, but remain included under `*`.

### Layout and interaction refinement

- TruthVersion returned to the upper-right header next to a compact Open Folder action. Double-clicking TruthVersion still performs manual refresh; the separate Detect button remains removed.
- Open Folder uses a compact button style and no longer takes a slot from the progress footer.
- The progress percentage label was narrowed from 19 to 8 characters; the bar receives the freed horizontal width and sits closer to Cancel. The footer no longer contains the Output button.
- Main notebook tab padding and Download workspace/group padding were modestly reduced. The right Target Filters / Exclude / Bundle Content / Download Options column is hosted in a canvas with a vertical scrollbar that appears only when requested filter height exceeds the viewport.
- The preset list's CDN column was narrowed to recover space for category names. Windows visual review remains necessary to confirm readability at minimum width.

### Validation and merge record

- Tests cover original-path root filtering, path normalization, wildcard behavior, fail-closed unknown paths, preset path restriction, all-target filter reset, and GUI filter-state validation.
- PR #38 was merged into `main` at commit `70476bd` on 2026-12-02 as application version **1.0.19**. Windows visual acceptance at normal, narrow, and maximized sizes remains recommended.

---

## 27. Manifest handoff, Delta target review, and beginner Help follow-up (PR #39 merged in 1.0.20)

**Branch:** `fix/manifest-delta-help-ux`  
**Base:** `main` after PR #38 merge (`70476bd`)  
**Merge status:** Merged as application version **1.0.20** at `6dbc298acee77b8fc0b3b03d3ca80d512ac05fc4`.

### Manifest original-path handoff

- AssetBundle entries expose their manifest path through `AssetBundle.raw_path`. Sound and movie manifests previously inserted local `awb/` and `usm/` subfolders without retaining their original manifest path.
- PR #39 added `raw_path` to `SoundFile` and `MovieFile` and passed the raw manifest field from `SoundManifest`/`MovieManifest`.
- Manifest-level Send to Download maps asset manifests to `a/`, movie manifests to `m/`, and `soundmanifest` to the union `v/|b/|s/`.
- Inspect Manifest displays Original CDN Path separately from Local Output Path. Double-click passes the entry's original path into exact-target filter creation.
- CDN-root filtering was extended to accept an explicit union of roots. The union is still a bounded set; it does not turn a sound manifest into wildcard-all.
- Filename-only ambiguity remains blocked.

### Delta Review

- Replaced the summary-only confirmation with a separate review window displaying target name, type, original CDN path, change reason, size, and candidate evidence.
- The Delta download handoff explicitly requests the `text_story` (`BundleContentProfile.TEXT_AND_STORY`) profile. `Dataminer.download_cdn_assets()` accepts an optional content profile; omitting it preserves the historical Metadata behavior of `ALL`, while explicit Delta callers retain the translation-oriented profile on a copied `RuntimeSettings` object without mutating saved user settings.
- Rows can be individually included/excluded, with Select All Targets / Select No Targets helpers and a recalculated byte estimate.
- Delta Review renders at most 250 Treeview rows per page. Search filters across filenames, manifest names, original paths, change reason, and candidate evidence; total counts and selected bytes remain based on the full result set.
- Inspect Manifest uses the same bounded paging/search approach, searching both filenames and original CDN paths while retaining exact entry indexes for double-click handoff.
- Only approved rows are passed to the download stage. Unselected targets remain pending because Delta resolution receives only the approved subset. Cancelling the review does not resolve CDN targets.
- Changed Master DB translation JSON is exported during scan before the CDN download decision; this side effect is disclosed in the review notes.

### Beginner Help

- Replaced the long paragraph guide with short task recipes for Story/Dialogue, Story/Bond CG, Character 3-star/6-star art discovery, Delta, and Manifest inspection.
- The Help text explicitly avoids claiming that the general still preset covers every character/rarity.

### Validation boundary

- Regression tests cover multi-root filtering, manifest root mapping, exact target root preservation, media-manifest raw-path retention, bounded Delta review pagination/search, and the Delta exact-target profile contract.
- GitHub Actions run [#46928412342](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46928412342) passed on Ubuntu and Windows for final PR #39 head `de3d3c80884b2e2c589ba504d2311d6950553db0` (Python 3.12, UnityPy import, compileall, GUI import, full unittest suite). Manual Windows GUI acceptance remains recommended.

---

## 28. Reliability, original-path, and output-containment audit (PR #40 merged in 1.0.21)

**Branch:** `audit/reliability-path-safety`  
**Merge status:** Merged as application version **1.0.21** at `12cc07023ebc8867fabcbff8516402825ede9b0e`.

### Confirmed defects corrected in PR #40

1. **Delta audio/video source identity used the local storage path.** PR #39 preserved `SoundFile.raw_path` / `MovieFile.raw_path`, but `build_manifest_targets()` still read `_path` for sound/movie. Fixed to prefer `raw_path` for every manifest item while retaining `_path` fallback for legacy/synthetic objects. `local_path` remains unchanged for the download resolver.
2. **Master DB update could replace a file while a cached read-only SQLite connection remained open.** The GUI update task called `ensure_latest()` before clearing `Dataminer._mdb`. Fixed to close the shared database cache immediately before `ensure_latest()`.
3. **Untrusted manifest/container paths were joined to the output root without containment validation.** Added `src/path_safety.py` and applied it to all CDN-backed manifest file destinations and Unity container-derived object destinations. Explicit `from_local()` / local converter overrides remain intentionally unrestricted.
4. **Default output and runtime state were not fully ignored by Git.** Updated `.gitignore` for root `a/`, `v/`, `b/`, `s/`, `m/`, failure/preset/Delta state files, and transient `.part` / `.tmp` artifacts. Translation exports are not blanket-ignored.
5. **TruthVersion probes shared one HTTP session between worker threads.** Updated `find_version()` to create one `requests.Session` per worker thread and close every created session after the pool exits.
6. **Master DB update failure handler was unreachable.** Connected `on_error=_error` in `_start_master_db_update()` and added a regression test forcing `ensure_latest()` to raise.

### Regression coverage added

- Delta tests assert sound/movie targets retain original CDN paths separately from local storage paths.
- Path safety tests cover safe relative paths, parent traversal, absolute POSIX paths, Windows drive paths, UNC paths, symlink escapes, all three CDN file classes, deliberate local-file overrides, and Unity container traversal.
- GUI tests assert cached SQLite connection closure before replacement and error-handler reachability.
- TruthVersion probe test asserts worker-local sessions are created and closed.

### Dead-script / compatibility audit

No executable Python script in the inspected launch/runtime set was proven dead, so none was deleted (`priconne_asset_extractor.py`, `kyouka_asset_explorer.py`, `pae_gui.py`, `example.py`, `src/story_deserializer.py`, `.github/scripts/build_gemini_index.py`, `run_gui.bat`, `run_cli.bat`, `run_gui.sh`).

### Remaining limitations noted at merge

- Output-path checks resolve existing symlinks and reject traversal before returning a destination; they are not a defense against a hostile local TOCTOU symlink race between validation and write.
- Filename-only Inspect Manifest handoff still blocks duplicate basenames.
- Startup status checks `master.db` presence; full SQLite/schema validation runs during header DB check/update.

---

## 29. Spine default-base cache scoping (PR #45 merged in 1.0.22)

### Confirmed defect

- `Cysp2Skel._default_base`, `_default_base_animation_count`, and `_default_animation_count_index` were class-level attributes without output-directory identity. Creating a converter for a second output folder could reuse the first folder's bytes and animation offsets.

### Merged correction

- Moved the default-base buffer and its two animation counters into `Cysp2Skel.__slots__` and initialized them per instance.
- Reuses and rewinds the buffer for repeated calls on the same converter instance; builds a distinct default base for a different output directory.
- Kept `_unit_class_data` class-scoped (explicitly cleared by `Dataminer.reset_database_cache()`).

### Regression coverage & validation

- Verified separate buffers/offsets across different output directories and rewind/reuse on repeated calls.
- Synchronized head `9eef593f168384cb81232de54dd1f617cfb74d1e` passed exact-head push and pull_request CI on Ubuntu and Windows; pull_request run [#46961983302](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46961983302) ran 310 tests per platform.
- PR #45 merged at `72837af0b7c8d8d2f160912ac7b8cb29a3a15597` as application version **1.0.22**.

---

## 30. Preserve CDN Path in saved presets (PR #41 merged in 1.0.23)

### Confirmed defect

- `src/preset_store.py::_normalize_preset()` omitted `cdn_path_filter`, so reopening a saved preset lost the selected CDN root and fell back to `*`.

### Merged correction

- Persist and normalize `cdn_path_filter` alongside existing preset filters and download options.
- Accept only values exposed by the GUI selector (`*`, `a/`, `v/`, `b/`, `s/`, `v/|b/|s/`, `m/`).
- Legacy presets without the field default to `*`; invalid stored/supplied values are rejected rather than widened.

### Regression coverage & validation

- Tests cover single-root and combined audio-root round-trips, legacy fallback, invalid-root rejection, and parity with GUI `CDN_PATH_CHOICES`.
- Final head `59c901077affa04b78807f1c40f126d083535a9f` passed push and pull_request CI on Ubuntu and Windows (314 tests each).
- PR #41 merged at `823df3dd3caf36de920c3f6744131c1e2632a982` as application version **1.0.23**.

---

## 31. Streaming download declared-size guards (PR #44 merged in 1.0.24)

### Confirmed defect

- `RobustDownloader.download()` and `DatabaseUpdater.download_and_install()` streamed every response chunk before comparing the total size after EOF, allowing an oversized server body to consume disk before rejection.

### Merged correction

- Before writing each chunk, calculate the next cumulative byte count and abort immediately if it exceeds a positive declared manifest/header size.
- Preserves final exact-size checks, MD5/SHA-256 validation, atomic replacement, retry/cleanup behavior, and existing destination files.

### Regression coverage, limitation & validation

- Tests verify both CDN downloader and Master DB updater abort before writing an oversized chunk and clean up temporary files.
- Residual limitation: without a positive trusted declared size, these guards do not impose an absolute maximum download size.
- Exact-head CI passed on Ubuntu and Windows. PR #44 merged at `6224f067f74227ba952c93f709be8661c37a0ed6` as application version **1.0.24**.

---

## 32. Resilient CDN manifest-row parsing (PR #58 merged in application 1.0.25)

### Confirmed defect

- AssetBundle, Sound, and Movie manifest readers called `int(size)` without validation, allowing one malformed row to abort discovery of later valid entries.

### Merged correction

- Introduced one shared `parse_manifest_row()` helper in `src/manifests/abstract_manifest.py` validating minimum column count, non-empty asset path, integer size, and non-negative size.
- Logs a contextual warning and skips only the malformed row while continuing discovery.

### Regression coverage & validation

- Tests cover malformed numeric sizes, negative sizes, and short rows across Asset, Sound, and Movie manifests.
- Final PR #58 head `fa0fc495c891e34c9ce5bc213c1cb682cc6004de` passed exact-head Ubuntu and Windows push and pull_request CI. Post-merge quality checks passed on main merge commit `e28c758523ba75bb9bd33108383c7de122734a28` (run `46976647679`).
- Merged as application version **1.0.25**.

---

## 33. AssetBundle retry provenance and failed-task queue preservation (PR #60 merged in application 1.0.27)

### Confirmed defects in main before this fix

- Failed-download records for AssetBundles did not reliably preserve content MD5, manifest name, and TruthVersion.
- Retry reconstruction could create AssetBundle objects without their original manifest/TruthVersion context or content-MD5 verification value.
- Failed-task queue loading treated invalid JSON, invalid root types, and some malformed list entries as an empty or filtered queue. A subsequent save could overwrite unresolved retry records without warning.
- Failure-record identity did not distinguish the same apparent target/hash across different expected content MD5, manifest, or TruthVersion provenance.
- The GUI loaded failed-task state in table refresh and Retry handlers without catching recovery errors.

### Merged correction

- Persist `content_md5`, `manifest_name`, and `truth_version` for AssetBundle failures; non-AssetBundle record shapes remain compatible.
- Include expected content MD5, manifest name, and TruthVersion in failed-record identity so distinct content/source snapshots are not collapsed into one retry record.
- Restore all three fields when reconstructing AssetBundles for download retry, conversion retry, and missing-raw-file recovery.
- Treat unreadable JSON, non-list roots, and non-object list entries as a recovery error. Preserve original bytes and refuse to overwrite a malformed queue; explicit user clear remains separate.
- Catch queue-recovery `RuntimeError` in both GUI entry points: the failed-task table shows a recovery-needed state and logs the error; Retry shows an error dialog and does not start a worker.
- Preserve the failure queue lock and existing atomic temporary-file replacement path.

### Regression coverage & validation

- Final PR #60 head: `c210ebc0398ce806e5ec0c75a750f50162373620`.
- Exact-head push run `46979053292` and pull_request run `46979061821` passed compile and full unit tests on Ubuntu and Windows.
- PR #60 merged at `61b7b977da7f4931820f8a6f3a7bf49d1dd2396d` as application version **1.0.27**.

---

## 34. Unity inventory object ordinal and atomic schema-v4 migration (PR #61 merged in application 1.0.28)

### Confirmed schema defect

- The legacy uniqueness key `UNIQUE(bundle_id, path_id, object_type)` assumed a Path ID is unique throughout an AssetBundle, whereas Unity Path IDs are scoped to SerializedFiles.

### Merged schema-v4 correction

- Retained `path_id` as descriptive metadata and introduced `object_index` as a per-bundle ordinal with `UNIQUE(bundle_id, object_index)`.
- Rebuilds `unity_objects` and `unity_object_texts` inside a single `BEGIN IMMEDIATE` transaction while preserving object IDs, metadata, and Japanese text associations.

### Regression coverage & validation

- Covers v1 and v3 migrations, duplicate Path IDs (including 0), and rollback of a malformed legacy v3 DB with an orphan text reference.
- Fresh-main PR #61 head: `4e3f94f840733befa77d4b06dd9f9372f1466d20`. Exact-head push run `46980382121` and pull_request run `46980394529` passed on Ubuntu and Windows.
- PR #61 merged at `3f941223c7a3fe95fa298910701163b3d07502e9` as application version **1.0.28**.

---

## 35. Delta state preservation, retired Master tables, and recency retention (PR #62 merged in application 1.0.29)

- Missing state file remains a valid first-run condition. Unreadable JSON, non-object roots, unsupported schema versions, and malformed queue fields raise a descriptive `RuntimeError` rather than returning an empty state that could overwrite pending work.
- Schema-v1 queue fields are type-checked while absent historical optional fields remain compatible.
- Changed records whose Master DB table has been retired are skipped individually, allowing valid records from other tables to continue exporting.
- Re-observed existing recent Master keys are removed and reinserted at the end of the bounded retention map before truncation.
- Final PR #62 head `09d3db1acd616c353cb9d6ca837e7a0f5eaf1c20`; exact-head push run `46981835803` and pull_request run `46981849484` passed compile and full unit tests on Ubuntu and Windows.
- Merged at `597abfd5a296b66ceae8787c0a48b8189043ab74` as application version **1.0.29**.

---

## 36. Failed-task record field validation (PR #63 merged in application 1.0.30)

- Missing `size` remains compatible with older records and defaults to zero for validation; integer values and numeric strings remain accepted.
- Boolean, float, null, non-numeric string, and negative size values raise `RuntimeError` before the queue is used; the original queue file is not normalized or rewritten.
- Final PR #63 head `566237662667697f0823166c06519ffce8eaecb9`; exact-head push run `46982847996` and pull_request run `46983112409` passed.
- Merged at `9b03b1be792fb3594603b7e36828eb299ca657d8` as application version **1.0.30**.

---

## 37. Persist Unity inventory re-indexes after text-scanner upgrades (PR #64 merged in application 1.0.31)

- Shared `_inventory_needs_reindex()` decision covers missing bundles and existing bundles with stale text-scan versions in both content-aware preview and the content-profile datamine pipeline.
- Re-indexing uses transactional `AssetInventory.index_bundle()`, replacing old object/text rows and recording the current scanner version when the local file matches manifest identity and expected size.
- Final PR #64 head `4e71f3213e9b920894c5ee4ea5dd0a8c93ac024f`; push run `46985617635` and pull_request run `46985710128` passed on Ubuntu and Windows.
- PR #64 merged at `efb2fca7003c28b3065fbb4b17fe0a2584e3242a` as application version **1.0.31** (post-merge main run `46986066508` passed).

---

## 38. Separate raw CDN path from local output path in Metadata ↔ Unity evidence (PR #65 merged in application 1.0.32)

- `MetadataAssetMatch.path` remains the local output-relative path used by `download_cdn_assets()`; `MetadataAssetMatch.raw_path` carries the original CDN/manifest identity.
- Candidate-to-inventory matching compares raw path, manifest name, and equal non-empty hash rather than comparing transformed local path against inventory raw path.
- Final PR #65 head `c74478afc807023dc57c2e2745385b1e378f861a`; push run `46986899058` and pull_request run `46987069269` passed on Ubuntu and Windows.
- PR #65 merged at `4ae32fa817ed1a4a97c58714c398aca763a346fc` as application version **1.0.32**.

---

## 39. Preserve distinct AWB subsong WAV outputs (PR #66 merged in application 1.0.33)

- Track 1 maps to `voice.wav`, track 2 to `voice_1.wav`, track 3 to `voice_2.wav`, etc., preventing multi-subsong vgmstream outputs from overwriting one another.
- All destination paths are planned before moving outputs; duplicate/case-insensitive destinations are rejected before any rename; non-overwrite mode detects any semicolon, numbered, or base output before invoking vgmstream.
- Final PR #66 head `70305c39c964fe7dd6716cadb23692b18380cf96`; push run `46988593922` and pull_request run `46988718982` passed on Ubuntu and Windows.
- PR #66 merged at `6e418c36947a4747b0f2c531020600cbe291761f` as application version **1.0.33**.

---

## 40. Reliable GUI control-event delivery and resilient Tk polling (PR #67 merged in application 1.0.34)

- Keeps high-volume log/stage/progress events in the bounded activity queue (`maxsize` 5000) while routing `done`/`error`/`version` through a separate `queue.SimpleQueue` drained after activity events.
- Extracted `_handle_ui_event()`, isolates per-event callback exceptions, and reschedules `root.after(60, _drain_queue)` inside `finally`.
- Exact-head PR #67 push run `46990110209` and pull_request run `46990122438` passed on Ubuntu and Windows.
- PR #67 merged at `c6a30067e95bb0f86e03750ae7461317ebe07c7f` as application version **1.0.34**. Manual Windows GUI success/failure/cancel acceptance remains outstanding.

---

## 41. Spreadsheet formula-injection hardening for translation CSV/TSV (PR #69 merged in application 1.0.36)

- Sanitizes every scalar CSV/TSV field against ASCII formula markers (`=`, `+`, `-`, `@`), full-width equivalents (`＝`, `＋`, `－`, `＠`), and leading TAB/CR/LF/NUL/control/whitespace/BOM prefixes by prefixing an apostrophe in CSV/TSV output only.
- Preserves numeric Python values, ordinary Japanese text, nested `context_json`, caller-owned dictionaries, and JSON output.
- Exact-head push run `46995580979` and pull_request run `46995780727` passed on Ubuntu and Windows.
- PR #69 merged at `57db12563d105b95157465bf40fd6e24006f56bb` as application version **1.0.36**. Manual Excel/LibreOffice open/save/reopen acceptance remains recommended.

---

## 42. Defer Unity AssetBundle payload reads until extraction (PR #70 merged in application 1.0.37)

- Removed constructor-time name/path/size caching in `BundleFile.__init__()`; captures `obj.container` independently and uses `peek_name()` with lazy `obj.read()` fallback.
- Reads selected object payloads in `process_data()` only after extraction selection; Skip avoids payload reads; unreadable selected objects log and skip before creating output directories.
- Final PR #70 head `885767d5917f82d371ee583d3eab85b29e6d2914`; exact-head push run `47000574484` and pull_request run `47000580783` passed on Ubuntu and Windows.
- PR #70 merged at `68a91168e4f0bd9026093a9fd2d292e07b82544d` as application version **1.0.37**. Real large-bundle profiling and manual Windows extraction remain recommended.

---

## 43. CYSP animation-count, varint, and animation-table bounds (PR #71 merged in application 1.0.38)

- Replaced one-byte masking (`count & 0xFF`) with checked 0–255 encoding; rejects truncated varints, fifth-byte continuation, 32-bit overflow, negative counts, and truncated `(count + 1) * 32` animation-table offsets while preserving the PR #45 per-instance base cache.
- Final PR #71 head `996d9d36ab1c5b5474be1c7473a594b700c3a3fc`; exact-head push run `47001978648` and pull_request run `47002127266` passed on Ubuntu and Windows.
- PR #71 merged at `bbf1d91e23269e03f0b90e9a2862c8a70a59b72f` as application version **1.0.38**. Real game CYSP extraction and opening generated `.skel` in the target viewer/runtime remain acceptance checks.

---

## 44. Cross-platform Windows output-path component validation (PR #72 merged in application 1.0.39)

- Validates every component of untrusted manifest/container output paths against Windows reserved device names (`CON`/`PRN`/`AUX`/`NUL`, `CONIN$`/`CONOUT$`, `COM`/`LPT` 1–9 and superscript variants, including with extensions and as directory components), trailing ASCII spaces/periods, Win32-invalid punctuation/control characters, and ADS colon syntax.
- Validates Unity no-container internal fallback filenames without forcing eager payload parsing.
- Final PR #72 head `98ad9bba3d7b67d9f5330f310c6f5d8564958760`; exact-head push run `47003132769` and pull_request run `47003356331` passed on Ubuntu and Windows.
- PR #72 merged at `9ca4209f38c3e69857e351327f4284a9858d3613` as application version **1.0.39**.

---

## 45. Reject truncated positive Story argument payloads and preserve original bytes (PR #73 merged in application 1.0.40)

- Preserved `length <= 0` terminator behavior while raising contextual `ValueError` when a positive declared argument length exceeds remaining Story bytes, routing into `BundleFile._extract_text()` `.raw` preservation instead of emitting partial JSON.
- Final PR #73 head: `b1e104b021f1776f49a4534699d84cbf3ccd2aa5`; exact-head push run `47004875783` and pull_request run `47005121299` passed on Ubuntu and Windows.
- PR #73 merged at `693b09f769f08ca3d63f4e25997dbf96fd4da3f5` as application version **1.0.40**. Real game Story binary validation remains outstanding.

---

## 46. Runtime configuration type safety and Unity image-format path validation (PR #74 merged in application 1.0.41)

- Added shared `normalize_image_format()` enforcing `.png`, `.webp`, and `.jpg` across settings load/save, CLI, GUI Settings, and `BundleFile` output naming; sanitized JSON roots and config fields independently.
- Final PR #74 head `02bd1826f1516e43e18f67b4f144bad5c7fbe95c`; exact-head push run `47012121585` and pull_request run `47012166432` passed on Ubuntu and Windows.
- PR #74 merged at `e4377366c460db96b152eafef42e6933f7f9417e` as application version **1.0.41**. Manual GUI/CLI conversion acceptance with real PNG, WebP, and JPG assets remains recommended.

---

## 47. Cross-process download temporary-file isolation and HTTP retry classification (PR #75 merged in application 1.0.42)

### Confirmed defects in main

- Downloader temporary-file names were based on `destination.name + threading.get_ident()`, which is not globally unique across independent processes targeting the same destination.
- Retry logic caught every exception and retried permanent HTTP client errors (such as 400, 401, 403, 404, 405, 410, 413).

### Merged correction

- Creates an exclusive per-download temporary file in the destination directory with `tempfile.mkstemp()`, preserving same-filesystem atomic `os.replace()` and cleaning up on every exit path (success, retry, cancellation, permanent failure, `BaseException`).
- Retries transient HTTP 408, 425, and 429 along with network, integrity/truncation, and server-side errors; fails immediately on permanent HTTP 4xx responses.
- Preserves expected-size and content-MD5 validation and thread-local `requests.Session` instances.

### Validation boundary

- Merged to `main` on 2026-12-03 as application version **1.0.42** at `b2074c28e3e6b2dd85fb3577def5f00ca523faeb` ([PR #75](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/75)).
- Both exact-main Ubuntu and Windows push validation runs passed (workflow runs [47014942095](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47014942095) and [47014131761](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47014131761)).
- Unknown-size responses still have no absolute byte cap pending real size-distribution measurement.

---

## 48. Documentation restructuring and technical ledger split (PR #76 merged in application 1.0.43)

- Reduced human-facing `README.md` to quick start, typical workflow, supported capabilities, and scope boundaries.
- Replaced the monolithic `LEDGER.md` with a concise subsystem index pointing to seven documents under `docs/ledger/` (`ARCHITECTURE.md`, `DOWNLOAD_PIPELINE.md`, `UNITY_PIPELINE.md`, `MASTER_DB.md`, `INVENTORY_AND_EVIDENCE.md`, `DELTA_AND_GUI.md`, `QUALITY_AND_REUSE.md`).
- Migrated historical milestone and fixed-defect PR narratives into `docs/history/ENGINEERING_HISTORY.md`.
- Updated `AGENTS.md`, `AI_INDEX.md`, `AI_BOOTSTRAP.md`, and `.github/copilot-instructions.md` for task-scoped routing.
- Merged to `main` on 2026-12-03 as application version **1.0.43** at `1d21d223ea39c066db82e24f679c86fe7ed6dba5` ([PR #76](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/76)).
- Exact PR head `311e676ebe28fce037961474876236e8b071947d` passed both `Validate (windows-latest)` and `Validate (ubuntu-latest)` in workflow run [47021825094](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47021825094).

---

## 49. Documentation consistency repair and handoff synchronization (PR #77 merged in application 1.0.44)

- Repaired stale active handoff snapshot, replaced obsolete numeric references to the former monolithic `LEDGER.md` with direct subsystem-document anchors, and corrected malformed migration leftovers in `IMPLEMENTATION_STATUS.md`.
- Updated the AI task router, research-note links, subsystem ledger descriptions, and archived PR chronology to match the documentation split introduced in PR #76.
- Synchronized application version, README header, and ledger revision to **1.0.44**.
- PR [#77](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/77) merged on 2026-12-03 at `be9f183a7b6772d2934f502a9f5876ab63601267`; exact PR head `1e7c9254a97831db4304f7c765fd9758641dcc27` passed Ubuntu and Windows in run [47030183258](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47030183258). Post-merge `main` passed both platforms in run [47032710931](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47032710931).

---

## 50. P1 Quick Guide construction failure (PR #83 merged, release 1.0.47)

- Fixed `_show_help()` passing tuple `pady=(0, 8)` to classic `tk.Label`, which rejects tuple screen distances; label padding is now scalar `pady=0`, with the intended bottom spacing applied by `body_label.pack(..., pady=(0, 8))`.
- Repaired the headless test scrollbar fake with a compatible `set()` method. The regression test checks all seven heading/body pairs, scalar label padding, packed bottom spacing, footer construction, and Close behavior by invoking its callable and confirming the window is destroyed.
- Red-before-green: with the fake repaired and production code unchanged, the mock test reached the first body label and failed specifically with `TclError: bad screen distance "0 8"`. After the source correction, both focused tests passed locally on Windows, including the real-Tk dialog test.
- Application version, README header, and ledger revision are synchronized to **1.0.47**; live `main` remained at **1.0.46** when checked on 2026-12-03. The final PR #83 head passed exact-head push run [47107740685](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47107740685) and pull-request run [47107746236](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47107746236) on Windows and Ubuntu; the Windows real-Tk test passed, while Ubuntu skipped that test because no display was available. PR #83 was squash-merged on 2026-12-03 as `cd41553a779e6797969204e0ae90ad323f9a2b7d`, releasing application version **1.0.47**.


---

## 51. CLI exit status reflects conversion failures and cancellation (PR #84 merged, release 1.0.48)

- Fixed both non-interactive CLI completion paths (`--manifest` and `--retry-failed`) so process status reflects failed downloads, failed conversions, and cancellation rather than only download failures.
- Exit contract: complete work returns 0; failed download or conversion returns 1; cancellation returns 130. Cancellation takes precedence when it accompanies another failure.
- Added focused tests for the shared exit-code decision and both CLI execution paths.
- PR #84 was based on application version **1.0.47** and released **1.0.48**. Exact-head push workflow run [47118764202](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47118764202) passed on Windows and Ubuntu (399 tests per platform, one skip per platform). PR #84 was squash-merged on 2026-12-03 as `74d521f837f632cf776e84efd42e1d24477e42f6`.



---

## 52. AWB output matching treats literal filename characters literally (PR #85 merged, release 1.0.49)

- Replaced glob patterns built from the raw AWB stem with directory-entry prefix/suffix matching. Square brackets and other glob metacharacters in valid filenames are no longer interpreted as wildcard syntax.
- Reused the same candidate-output discovery routine before conversion (skip/overwrite checks) and after conversion (subsong discovery/renaming), preventing the two paths from disagreeing.
- Added regression tests for converting three subsongs from a bracketed AWB basename and skipping when a later indexed WAV already exists.
- PR #85 was based on application version **1.0.48** and released **1.0.49**. Exact-head push run [47119447944](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47119447944) and pull-request run [47119480174](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47119480174) passed on Windows and Ubuntu (401 tests per platform, one skip per platform); both bracketed-name regression tests passed on both platforms. PR #85 was squash-merged on 2026-12-03 as `5311d9c42d912a082094245b30a107b197a81c37`.


---

## 53. Consolidated source audit reports and Help proposal (PR #80 merged, release 1.0.50)

- Consolidates the findings-only audit reports previously submitted as PRs #80 and #81, plus the Quick Guide finding / external Help proposal from PR #82. Their original source baselines and evidence classifications remain stated inside each report.
- Current adjudication recorded in the PR description: KSA-01 was fixed in PR #84, KSA-03 in PR #85, and H-01 in PR #83. Remaining KSA/KSB findings are audit leads, not silently treated as fixed or all dynamically reproduced. P-HELP-01 remains a separate future feature proposal.
- No application source or tests are changed by this documentation consolidation.
- This merge candidate increments the patch version from **1.0.49** to **1.0.50** and synchronizes application version, README header, and ledger revision.
- Consolidation PR #80 passed exact-head push run [47120019229](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47120019229) and pull-request run [47120030677](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47120030677) on Windows and Ubuntu. It was squash-merged on 2026-12-03 as `598a9b6381400f1cbf4ce7c6cc0877c73a5d88c8`, releasing **1.0.50**.


---

## 54. Validate Master DB identifiers before opening CYSP inputs (PR #86 merged, release 1.0.51)

- Validate `motion_type` and `prefab_id` from the selected Master DB as non-empty ASCII decimal filename identifiers before CYSP input resolution.
- Resolve each constructed CYSP input and require it to remain beneath the configured CYSP asset directory, rejecting symlink escapes as well as path-component attacks.
- Add regression coverage for POSIX traversal, Windows separators/drive prefixes, empty identifiers, and a symlink pointing outside the asset directory.
- PR #86 was based on application version **1.0.50** and released **1.0.51**. Exact-head push run [47120740799](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47120740799) and pull-request run [47120824761](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47120824761) passed on Windows and Ubuntu (404 tests per platform, one skip per platform); all three new CYSP path-safety tests passed on both platforms. PR #86 was squash-merged on 2026-12-03 as `986f9f007c9ab42207e8fac0269cf2abdcf31c29`.


---

## 55. Aggregate Story PRINT fragments with a single join (PR #87 merged, release 1.0.52)

- Replaced per-command immutable string concatenation in Story PRINT parsing with per-block fragment accumulation and one final `"".join(...)`.
- Preserved the existing JSON shape, first speaker/name behavior, command order, and BUSTUP block boundaries.
- Added tests for ordered fragmented text, independent aggregation after BUSTUP, and 10,000 one-character PRINT fragments.
- PR #87 was based on application version **1.0.51** and released **1.0.52**. Exact-head PR workflow run [47121530621](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47121530621) passed on Windows and Ubuntu (407 tests per platform, one skip per platform); all three new Story PRINT aggregation tests passed on both platforms. PR #87 was squash-merged on 2026-12-03 as `007a0152973f9d31df7748b3b07d5ff33fcad35c`.


---

## 56. TruthVersion detection honors cancellation (PR #88 merged, release 1.0.53)

- Added an explicit cancellation result for TruthVersion detection instead of returning a candidate version when the event is set.
- Replaced the blocking parallel pool.map batch with bounded future collection that checks cancellation, cancels queued probes, and waits only for currently running requests to finish within their configured request timeout.
- Added cancellation checks before/after the JP fallback HTTP request, before caching, and in the GUI completion callback. A cancelled detection no longer overwrites the detected version as Ready; an already available cached/configured value is retained.
- Added tests for pre-cancel, cancellation during fallback response, cancellation during a probe batch, resource cleanup, and GUI Ready-state handling.
- PR #88 was based on application version **1.0.52** and released **1.0.53**. Exact-head PR workflow run [47123870570](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47123870570) and push run [47123856584](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47123856584) passed on Windows and Ubuntu (412 tests per platform, one skip per platform). PR #88 was squash-merged on 2026-12-03 as `9a18dd0608342a8ac6e3394bbbbb199f583ee759`; both main push workflows [47124236455](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47124236455) and [47124236457](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47124236457) passed.


---

## 57. Do not reuse unverifiable media caches in normal Skip mode (PR #89 merged, release 1.0.54)

- When the manifest provides neither a positive expected size nor a content MD5, normal `DownloadMode.SKIP` now re-fetches an existing non-empty file instead of treating it as valid. The downloader has no integrity evidence for such a cache.
- Preserve `DownloadMode.SKIP_ANY` as the explicit speed-first bypass; regression tests prove it still skips an unknown-size existing cache.
- Updated the download-pipeline specification and KSA-02 audit status. This is a **partial** mitigation: unknown-size media transfers still lack an independent absolute byte ceiling, and zero-size manifest entry frequency in production has not been established.
- PR #89 was based on application version **1.0.53** and released **1.0.54**. Exact-head PR workflow run [47143858192](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47143858192) passed on Windows and Ubuntu (414 tests per platform, one skip per platform); both new unknown-size cache regression tests passed on both platforms. PR #89 was squash-merged on 2026-12-03 as `868ac45303a2f1a38620c1b971a0807ac5f720a7`.


---

## 58. Serialize failed-task queue mutations across processes (PR #91, release 1.0.55)

- Added a persistent sidecar lock file around the failed-task queue read/merge/atomic-replace/delete transaction, in addition to the existing in-process RLock. Uses `msvcrt.locking` on Windows and `fcntl.flock` on POSIX; the lock is released automatically when a process exits.
- Added an optional explicit queue path to the internal save/load methods so a spawned-process regression can exercise a shared temporary queue without depending on the repository installation path.
- Added a multiprocessing test with three independent spawned writers, eight unique failures each; all 24 records must survive.
- Updated the KSA-05 audit status and the download-pipeline specification.
- PR #91 was based on application version **1.0.54** and released **1.0.55**. Exact-head PR workflow run [47145307726](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47145307726) passed on Windows and Ubuntu (415 tests per platform, one skip per platform); the concurrent multi-process regression passed on both platforms. PR #91 was squash-merged on 2026-12-03 as `cacdfe09ef10a8dab144e80986293a6396167379`.


---

## 59. Bound Master DB downloads when size metadata is absent (PR #90, release 1.0.56)

- Add a provider-independent **512 MiB** Master DB transfer ceiling. Positive size declarations from remote metadata and GET `Content-Length` are rejected before staging when they exceed the limit; streamed bodies are checked incrementally before each chunk is written, including responses with no `Content-Length`.
- Oversized transfers fail closed, remove the attempt's `.downloading` file, and leave the previously installed database and its backup/metadata untouched.
- Add regression tests for oversized remote metadata, oversized GET `Content-Length`, and an unknown-length body crossing the limit. Tests also assert that an existing valid Master DB remains byte-for-byte unchanged.
- This addresses the separate Master DB byte-ceiling gap recorded as F-02 in `docs/audits/SOURCE_AUDIT_2026-12-03.md`. It does not change the independent sound/movie media-transfer issue tracked by KSA-02.
- The 512 MiB ceiling provides approximately 4.8× headroom over the 112,132,096-byte public mirror observation recorded for the 10071800 research snapshot. Reassess only when a newer verified upstream database size approaches the limit.
- PR #90 was rebased onto application version **1.0.55** at `cacdfe09ef10a8dab144e80986293a6396167379` and released **1.0.56**. Exact-head PR workflow run [47146188902](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47146188902) passed on Windows and Ubuntu (418 tests per platform, one skip per platform); all three Master DB ceiling tests passed on both platforms. PR #90 was squash-merged on 2026-12-03 as `3f50816c799ab1ba6febb376c7b0132bb81ab96f`.


---

## 60. Cancel active audio/video converter processes safely (PR #92, release 1.0.57)

- Added `run_external_process()` with event polling, captured-output draining, converter timeout preservation, and process-tree termination. POSIX uses a new process group with SIGTERM followed by SIGKILL after a 1.5-second grace period; Windows uses `taskkill /T /F` with direct-process kill fallback.
- Propagated cancellation into spawned conversion workers through a shared spawn-context event initialized per process pool; direct single-worker execution receives the original threading event.
- Staged audio/video converter outputs in unique per-file temporary directories and promoted them only after success. Cancellation now discards partial WAV/MP4 files and preserves an existing MP4 during overwrite.
- Changed GUI Close to keep the window alive while cancellation drains the active worker and cleanup completes.
- Added three process-control tests, a spawned-process-pool cancellation test with two confirmed running child processes, audio/video partial-output cleanup tests, and GUI close lifecycle tests.
- A full-suite Windows run also exposed a first-open race in the existing failed-task queue lock initializer: concurrent processes could contend while writing its sentinel byte before acquiring the lock. The Windows implementation now locks byte zero directly without writing a sentinel; the existing three-process/eight-record concurrency test remains the regression gate.
- PR #90 Master DB ceiling history was reconciled with its actual merge and exact-head CI evidence; the implementation-status file records the 1.0.56 base snapshot.
- PR #92 was based on application version **1.0.56** at `3f50816c799ab1ba6febb376c7b0132bb81ab96f` and released **1.0.57**. Exact-head PR workflow [47151102312](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47151102312) and push workflow [47151087882](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47151087882) passed on Windows and Ubuntu (427 tests per platform, one skip per platform); the active-process cancellation, process-pool, audio/video staging, and multi-process queue-lock regressions passed. PR #92 was squash-merged on 2026-12-03 as `7e91abcdd533fa9d66e69a78993dcc1f21ecb311`. Post-merge main workflow [47151659271](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47151659271) passed on Windows and Ubuntu.


---

## 61. Stream legacy AssetInventory schema migration in bounded batches (PR #93, release 1.0.58)

- Replaced full-table `fetchall()` materialization of legacy `unity_objects` and `unity_object_texts` with independent cursor streams using `fetchmany()` batches capped at 512 rows.
- Retained stable `ORDER BY bundle_id, object_id` ordinal assignment and the per-bundle next-index map; legacy text rows remain ordered by `text_id`.
- Kept both copies and the temporary-table rename inside the existing `BEGIN IMMEDIATE` transaction. The existing rollback-on-orphan test continues to prove the old schema/data survive a failed copy.
- Added a generated v3 inventory fixture with 1,200 objects across two bundles and 2,400 Japanese text rows. The regression observes all eight batches, enforces the 512-row maximum, and checks object ordinals, text, schema version, and foreign-key integrity.
- KSA-06 is updated to implemented in the audit; KSA-07 remains a separate ordinary Unity bundle-inspection/resource-budget concern.
- PR #93 was based on application version **1.0.57** at `7e91abcdd533fa9d66e69a78993dcc1f21ecb311` and released **1.0.58**. Exact-head PR workflow [47153790275](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47153790275) passed on Windows and Ubuntu (428 tests per platform, one skip per platform); the generated 1,200-object/2,400-text bounded-batch migration regression passed on both. PR #93 was squash-merged as `b11b6e1e13ecbee92670906fbee1bd686ecbde5e`. Post-merge main workflows [47154413820](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47154413820) and [47154413908](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47154413908) passed.


---

## 62. Bound ordinary Unity extraction and inspection budgets (PR #94, release 1.0.59)

- Added a 100,000 serialized-object ceiling to both `AssetBundle._read()` (ordinary extraction wrapper creation) and `inspect_bundle_details()`. Known object counts are rejected before per-object processing; running counters enforce the limit where collection length is unavailable.
- Added 100,000 Japanese text fields, 64 MiB cumulative raw TextAsset payload bytes before JSON decoding, and 64 MiB aggregate extracted Japanese UTF-8 text limits for metadata inspection.
- Capped inspection concurrency at two workers for content-profile and inventory-only paths. For content-profile scans, the parent indexes each result immediately and keeps only the small content summary across bundles.
- Over-budget scans raise a contextual error and return no partial content/inventory result; raw files remain available.
- Added regression coverage for ordinary extraction preflight, inspection preflight, aggregate field/payload/text limits, and independent worker-count policy.
- Documented the remaining boundary: UnityPy initial load, internal decompression/page caches, and one TypeTree materialization are not covered by an application-level RSS watchdog.
- PR #94 was based on application version **1.0.58** at `b11b6e1e13ecbee92670906fbee1bd686ecbde5e` and released **1.0.59**. Exact-head PR workflow [47163828139](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47163828139) and push workflow [47163814577](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47163814577) passed on Windows and Ubuntu (434 tests per platform, one skip per platform). PR #94 was squash-merged as `2e96fc5a4d7a7b402ab255a6152f97eeaddbe53e`; post-merge main workflows [47164538228](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47164538228) and [47164538054](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47164538054) passed on Windows and Ubuntu.


---

## 63. Bound unknown-size sound and movie media transfers (PR #95, release 1.0.60)

- Added configurable default transfer ceilings for manifest entries whose expected size is not positive: **512 MiB for sound** and **2 GiB for movie**. These values have approximately 11.8× and 4.47× headroom over the largest entries in a 2026-11-30 public manifest snapshot.
- The reference snapshot is `ImaterialC/PriconneAssetExtractor` commit `122eda14a390d1f7b911c2c408dd71df7ac2d64f`: soundmanifest 30,866 rows, maximum 45,489,318 bytes (`b/bgm_EX.awb`); movie2manifest 3,870 rows, maximum 480,564,768 bytes (`m/t/story_221800302.usm`). This is sample evidence, not a guarantee for future live CDN versions.
- Added editable `kyouka_config.json` fields `max_unknown_size_sound_bytes` and `max_unknown_size_movie_bytes`; each is sanitized and capped at 16 GiB.
- The downloader rejects an oversized Content-Length before streaming and enforces the cap incrementally for every chunk. Limit errors are non-retryable, partial `.part` files are deleted, and the prior destination is preserved.
- The cap is passed only to sound/movie targets with non-positive manifest size. Positive-size targets and AssetBundles retain their existing verification paths.
- Added regressions for header preflight, missing-header streamed overrun, destination/temporary-file preservation, media-kind cap routing, positive-size behavior, settings defaults/round-trip/sanitization.
- Reconciled KSA-01/03/04/05/06/07 and KSB-01/02/03 audit status with merged PRs #84–#94. KSA-07 remains a partial application-level mitigation because UnityPy internal RSS is outside the inspection budgets.
- PR #95 was based on application version **1.0.59** at `2e96fc5a4d7a7b402ab255a6152f97eeaddbe53e` and released **1.0.60**. The failing test fixture was corrected to use relative output paths under a supplied `base_dir`, and positive-size sound/movie coverage was expanded. Exact-head workflow [47175551557](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47175551557) passed on Windows and Ubuntu. PR #95 was merged on 2026-12-03 as `620851f9c504ae19b9960731e078492b309aa697`; post-merge main workflow [47175897157](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47175897157) passed on Windows and Ubuntu.


---

## 64. Serialize Master DB updates and isolate per-attempt staging (PR #101, release 1.0.61)

- Added a per-canonical-database thread/process lock covering the full `ensure_latest()` lifecycle and direct `download_and_install()` operations. Windows uses `msvcrt` byte-range locking; POSIX uses `flock`; cancellation is polled while waiting.
- Replaced fixed `.downloading`, `.adopting`, and metadata `.tmp` names with exclusive unique staging files in the destination directory. Each updater cleans up only its own paths and leaves legacy/shared filenames untouched.
- Prepare and write the metadata sidecar before DB activation. If metadata activation fails after DB replacement, restore the previous active DB from the last-good backup using a unique rollback stage (or remove the new DB if no previous DB existed).
- Added spawned-process regression coverage that drives the real updater API from two competing processes and checks serialization and sidecar version/SHA-256 consistency. Added a fault-injection test for metadata promotion rollback, and updated the stale-staging-file regression to assert that unrelated fixed staging files are preserved.
- PR #101 was based on application version **1.0.60** at `620851f9c504ae19b9960731e078492b309aa697` and released **1.0.61**. Code commit `5f94d8995d7b2f8221e8995eb42c981f4f016566` passed [workflow 47177918080](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47177918080): all 443 unit tests passed on both Windows and Ubuntu, with one expected Tk-display skip per platform. Final PR head `902b2c941bfeec427ed674e44cc9be06f769d4ea` also passed both platforms in push workflow [47178579063](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47178579063) and pull-request workflow [47178588013](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47178588013). It merged as `207c641657f3ca5b03d4b467b98472c2217efbd2`; post-merge main workflow [47179226778](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47179226778) passed on Windows and Ubuntu.


---

## 65. Add manifest-scoped Skill icon candidates (PR #103, release 1.0.62)

- Extend typed MetadataAssetQuery with an optional exact, case-insensitive manifest-name allowlist. Queries without an allowlist keep their previous manifest behavior.
- Resolve distinct active/base skill_data.icon_type values to the documented icon_skill_<icon_type> filename family and scope those candidates exclusively to icon2_assetmanifest.
- Preserve skill_icon_filename as a separate evidence role. A match represents the supporting icon resource only; skill names/descriptions/actions remain Master DB content and are not attributed to the icon bundle.
- Add regressions for deduplicated active/base icon types, distinct active/base icon types, and exclusion of same-named candidates from unrelated manifests.
- PR #103 was based on application version 1.0.61 at 207c641657f3ca5b03d4b467b98472c2217efbd2; exact-head Windows and Ubuntu CI passed in workflows [47180090493](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47180090493) and [47180101632](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47180101632). It merged as 9883e5dc292a50b1f81f07f274b1c19e09fe9291 for release 1.0.62. Post-merge Windows/Ubuntu quality validation passed in [47180887808](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47180887808).

---

## 66. Clarify the end-to-end datamining pipeline and repository responsibilities (PR #105 merged, release 1.0.63)

- Record the user-confirmed workflow: game/CDN update → Kyouka datamining and selective raw acquisition → optional parser text/JSON or supported conversions → Misora-Editor for Story-only editing → PriconneRe-TL/BepInEx/XUnity.AutoTranslator downstream runtime and asset-swap deployment.
- Define Kyouka as the datamining layer only. CAT/translation automation, Story editing, generic content editing/repacking, Apply/Replace, and game deployment remain outside Kyouka.
- Make raw source retention the primary contract. Parsed text/JSON and converted files are optional derivatives and must not replace the original downloaded file.
- Refresh AI routing, README, project brief, roadmap, implementation status, and active handoff so future agents do not confuse capabilities between the three repositories.
- PR #105 merged on 2026-12-03 as 1.0.63 at d29db0c2b0bc597c07cb82a0309eb28b06ef8f28. Its product-boundary guidance remains authoritative.


---

## 67. Preserve distinct CDN and local Unity bundle integrity provenance (PR #106, release 1.0.64)

- Replace the misleading Unity inventory content_hash storage column with pool_token, retaining the legacy value because it came from AssetBundle.hash and identifies the CDN pool URL, not the bytes' content digest.
- Add manifest_content_md5, actual_size, local_md5, and local_sha256 to schema v5. Migrate existing inventories by renaming the old column and adding fields without deleting bundle, object, or Japanese-text rows.
- Feed manifest field-2 MD5 from every datamining/indexing path. When present, hash the exact local file in bounded chunks and reject missing, wrong-size, or digest-mismatched files before transactional re-indexing replaces the previous object/text rows.
- Make inventory freshness depend on the current manifest MD5 when supplied. Preserve the old content_hash read/API alias only for compatibility; new code uses the explicit pool_token field.
- Tighten DB↔CDN↔Unity evidence matching: require matching manifest, raw CDN path, and non-empty pool token; if both sides have manifest MD5, require those digests to agree. Preserve local file hashes separately and never label the pool token as a content MD5.
- Add regressions for schema v1/v3 migration preservation, pool-token/MD5/SHA-256 separation, manifest digest mismatch protection, missing raw-file handling when a digest is available, and conflicting digest evidence remaining separate.
- PR #106 was based on application 1.0.63 at d29db0c2b0bc597c07cb82a0309eb28b06ef8f28 and merged as f76b36b6ad3086ae2208997ec0954f6b18883f4b for release 1.0.64. Exact-head PR workflow [47187757713](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47187757713) passed 449 tests on Windows and Ubuntu; push workflow [47187741725](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47187741725) also passed both platforms. Post-merge main quality workflow [47188213626](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47188213626) passed 449 tests on Windows and Ubuntu, and repository backup workflow [47188213771](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47188213771) passed.


---

## 68. Scope Story ID discovery to the documented Story manifest (PR #108, release 1.0.66)

- Restrict only typed story_id filename candidates to storydata2_assetmanifest, the documented source manifest for storydata_<story_id>.unity3d.
- Keep character-story requirement_id and related Unit, prefab, background, and still lookups as separate typed candidates so they continue searching their own relevant manifests.
- Preserve the evidence boundary: a manifest-scoped filename result is still a candidate until the acquired bundle's internal TextAsset/container/object content is inspected.
- Add plan-level regressions for character and non-character Story records, plus an end-to-end manifest lookup proving that a same-named Unit-manifest file is excluded.
- PR #108 was based on application version 1.0.65 at 1ade0180531a883720ddda0d652b54987df66820 and merged as 98c323c7b81f5d9ccbddd651c0204ddf8034ae38 for release 1.0.66. Exact-head PR workflow [47190103612](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47190103612) passed 450 unit tests on Windows and Ubuntu. Push workflow [47189933974](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47189933974) passed both platforms. Post-merge main quality workflow [47190424709](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47190424709) passed 450 tests on Windows and Ubuntu; repository backup workflow [47190424302](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47190424302) passed.

---

## 69. Read-only Story TextAsset inventory and manifest-scoped local ID matching (PR #112, release 1.0.69)

- Enforce each typed query's optional exact `manifest_names` allowlist when searching local Unity object names and container paths. Story-ID matches remain within `storydata2_assetmanifest`; independent requirement/linked-resource query roles retain their own scope behavior.
- During selected local bundle inspection, parse Story-classified TextAssets with `deserialize_story_raw()`. Index Japanese-bearing raw command arguments with stable field paths; do not apply display normalization or modify the raw bundle.
- Add per-object parser identity, status, and bounded error provenance to Unity inventory schema v6. Bump scanner version to 2 so previous local scans become stale and are re-inspected. The v5→v6 migration retains bundle/object/text rows.
- Surface bounded Story source fields and parser status in DB↔Unity identifier evidence. The initial release's automated tests used synthetic payloads; it did not yet exercise UnityPy's actual string return type.
- Exact-head PR workflow [47201490091](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47201490091) passed **455 tests on Windows and 455 on Ubuntu**. PR #112 merged from main 1.0.68 as release 1.0.69, commit `ae0d7a411987731badfdbb8ea4761c19f3c6724f`. Post-merge quality workflow [47202116871](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47202116871) and repository backup [47202116839](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47202116839) both succeeded.
- Independent sample-level research subsequently decoded three user-supplied raw Story bundles and matched their opening TITLE/SITUATION strings against `story_detail` or `seven_story_data`; see `RESEARCH_NOTES.md` Section 13. Two samples also match exact size/MD5 rows in a pinned Story manifest. This exposed the UnityPy str/UTF-8-`surrogateescape` integration gap, addressed by candidate 1.0.70 in Section 70.
- Scope remains inspection/indexing only. Story editing remains in Misora-Editor; no CDB reader integration is made here.

---

## 70. Restore UnityPy Story TextAsset bytes with surrogateescape (PR #113 merged, release 1.0.70)

- UnityPy's generated `TextAsset.m_Script` is typed as `str`. Its `EndianBinaryReader.read_aligned_string()` returns UTF-8 decoded with `surrogateescape` (UnityPy source commit `21a3b6e90986db3ffa5e9c3a5f41f0669b9dc75f`). Kyouka 1.0.69's new Story inventory parser accepted only bytes/memoryview, while the established extraction path already round-tripped strings with `surrogateescape`.
- Candidate 1.0.70 re-encodes Story TextAsset strings with UTF-8/`surrogateescape` before command parsing and uses the same reversible handler for raw-byte budget accounting. Bytes and memoryviews remain unchanged.
- New regression `test_inspection_restores_unitypy_surrogateescaped_story_textasset_bytes` simulates UnityPy's exact string contract using a command payload containing high bytes; it verifies byte-perfect round-trip, Japanese Title/Print strings, placeholder preservation, exact raw-payload byte budget, parser status, and unchanged raw bundle bytes.
- The real-sample investigation in `RESEARCH_NOTES.md` Section 13 records three supplied files and exact input hashes/sizes, payload byte counts, decoded command counts, Japanese-bearing command counts, DB table/record matches, and two exact manifest MD5/pool-token rows. A second same-named local 1001012 file is explicitly identified as a different byte stream and excluded from the CDN match.
- Evidence limit: UnityPy is not installed in the research runtime; the three samples were opened with a separate read-only UnityFS/SerializedFile v22 inspection script and the same command-decoding algorithm in Kyouka's source. Candidate 1.0.70 has a targeted UnityPy str-return regression, but the integrated Kyouka inspection/Parser Validation Lab still needs to run in a UnityPy-enabled environment.
- No raw game assets or extracted payloads are committed. Do not generalize three sample matches to all IDs/versions. Keep CDB work behind Issue #100 and Story editing in Misora-Editor.


## 71. Serialize Delta state transactions across processes (PR #117 merged, release 1.0.74)

- Address KDB-01 from the 2026-12-04 source audit. The prior process-local `threading.RLock` did not prevent two independent Kyouka processes from overwriting each other's pending Delta work.
- Add a persistent per-state lock file and a cross-platform transaction lock: `msvcrt.locking` on Windows and `fcntl.flock` on POSIX. Keep the existing in-process re-entrant lock.
- Hold the lock across Master DB snapshot construction, state read/merge/write, and both pending-queue resolution paths. Locking only the final save would leave stale-snapshot overwrites possible.
- Replace thread-ID-derived temporary names with unique same-directory temporary files and atomic `os.replace`. Keep the lock file after release to avoid lock-path/inode races.
- Add a spawn-based multiprocessing regression that verifies concurrent independent updates are not lost and that temporary files are cleaned up.
- PR #117 merged as 1.0.74 and synchronized `src/__init__.py`, `README.md`, and `LEDGER.md`. Exact-head and post-merge main CI passed 457 tests on Windows and Ubuntu (one skipped each).


## 73. Bind Unity content-profile cache to manifest/local byte identity (PR #118 merged, release 1.0.75)

- Address KDB-03 from the 2026-12-04 source audit. A profile cache keyed only by CDN pool token/path and size could reuse a stale non-matching classification after the manifest content MD5 changed.
- Bump `BundleContentIndex` to format v3. Cache identity now includes manifest field-2 MD5; when MD5 is absent, the exact local SHA-256 is mandatory. Pool token and size alone cannot create or retrieve a profile.
- Invalidate legacy format-v2 entries because they lack a trustworthy freshness digest; affected local bundles are reclassified on demand.
- Verify local size/manifest MD5 before preview and download-time inspection, then verify the same integrity tuple after scanning before updating the cache. Fresh scans replace older summaries even when a prior cache entry existed.
- Keep raw bundles when integrity or scan results are uncertain; do not remove a newly downloaded raw file based on an unverified stale classification.
- Add regressions for changed MD5 with unchanged path/token/size, same-size stale local bytes, missing-MD5 local SHA-256 identity, scanner refresh, and retention of a newly downloaded bundle.
- PR #118 merged as 1.0.75 and synchronized `src/__init__.py`, `README.md`, and `LEDGER.md`. Exact-head push/PR workflows and post-merge main CI each passed 464 tests on Windows and Ubuntu (one skipped each); repository backup succeeded.


## 74. Cross-check case-folded CDN path identity against available manifest snapshot (research only, 2026-12-04)

- Scanned all 49 manifest files in the available public PriconneAssetExtractor snapshot at commit `3613f2e81a8191c873613fceee8b9931a7617f7e`.
- Parsed 113,428 manifest rows; no malformed path rows and no case-insensitive path-collision groups were found. The Story manifest alone contains 19,384 rows and no collisions.
- The 39-character snapshot SHA previously recorded in Issue #96 is not a valid resolvable Git commit; the scan is explicitly attributed to the actual `3613f2e...` commit.
- KDB-02 remains conditional. No case-normalization change was made because no real collision was reproduced. A future TruthVersion may differ.
- This research does not establish that every current CDN manifest or every platform/TruthVersion has been scanned; it is a bounded negative result for this exact snapshot.


## 75. Verify uploaded Story samples and harden Windows Delta lock initialization (PR #120 merged, release 1.0.77)

- The user added three original raw Story bundles to the repository root: `1001012.unity3d`, `1209003.unity3d`, and `1236001.unity3d`. Their exact size, field-2 manifest MD5, and field-3 pool token match the pinned Story manifest snapshot.
- Extend Parser Validation Lab with a `story_command_decode` stage using the existing `deserialize_story_raw()`, reporting bounded Story TextAsset name, signed Path ID, script payload byte count, command count, Japanese-bearing command count, and parser status.
- Add real-file acceptance coverage through Parser Lab, `AssetBundle.inspect_bundle_details()`, and a temporary SQLite `AssetInventory`. All three samples parse; their raw SHA-256 values are unchanged after inspection.
- Exact-head workflow [47233755642](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47233755642) passed 466 tests on Windows and Ubuntu (one skipped each).
- The broader Windows run exposed a race in PR #117's persistent lockfile initialization: concurrent processes could collide on the write/flush of an initialization byte. Remove the write; `msvcrt.locking()` supports locking a byte range beyond EOF. Extend the multiprocessing test to assert that the new persistent lock file remains empty and both processes' state increments survive.
- PR #120 also synchronizes the source-map/roadmap handoff and patch version homes to application 1.0.77. No CDB reader, Story editing, repacking, Apply/Replace, or downstream deployment work is added.


## 76. Implement raw Master Data CDB acquisition — Stage A (PR #130 merged, release 1.0.86)

- Add manifest-backed raw targets for `masterdata_master_*.cdb` and matching `.cdb.sig` companions without treating them as Unity AssetBundles.
- Discover matching entries from the live asset-manifest index, preview the bounded set, and acquire original bytes using exact declared-size and field-2 content-MD5 verification. Keep field-3 pool token separate.
- Write atomic batch provenance with platform/TruthVersion, manifest name, CDN path, pool token, expected and actual size/MD5, local SHA-256, and application version.
- Keep .cdb/.sig opaque in Parser Lab. No CDB reader, decryptor, SQLite integration, signer, writer, rebuild, or game acceptance was added.
- PR #130 merged as application 1.0.86 at `9a5fa695379e190c61f30d9e569a12b1e206c650`. Exact-head workflow [47319639037](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47319639037) passed on Windows and Ubuntu (490 tests, one skipped per platform).
- Boundary: a Kyouka-run live CDN acquisition report with actual downloaded SHA-256 remains required for real-world Stage A acceptance.

## 77. Restore Story 1236001 payload-to-DB-row sample comparison after history rewrite (PR #132 merged, release 1.0.87)

- Restore a regression that loads the committed `1236001.unity3d` sample with UnityPy, reads `storydata_1236001`, decodes the raw Story command stream, and compares the first TITLE/SITUATION values with the frozen values from the identified `story_detail.story_id=1236001` DB row.
- Pin the Story bundle SHA-256 and the supplied DB filename/size/SHA-256. The DB binary is not committed or opened by CI; the test is a frozen row-value oracle, not an automated SQLite↔Unity integration.
- Preserve the limits: the supplied DB has no authenticated TruthVersion marker; the match is sample-specific and does not establish a universal DB↔CDN relation.
- PR #132 merged on the rewritten main baseline at `7bc0df1beb77dd37e8123a9bf2f475de1eefcd8e`. Exact-head workflow [47353797556](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47353797556) passed 497 tests with one skip on both Windows and Ubuntu. Backup workflow [47353797506](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47353797506) succeeded.
