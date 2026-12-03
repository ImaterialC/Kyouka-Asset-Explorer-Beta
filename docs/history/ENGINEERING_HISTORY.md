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
| [#70](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/70) | Application 1.0.37: defer Unity AssetBundle object payload reads until extraction; use peek_name/container metadata for naming and skip unreadable selected objects before creating output; merged at `68a9116` |
| [#71](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/71) | Application 1.0.38: reject CYSP animation-count overflow, malformed varints, and truncated animation-table offsets; preserve the PR #45 per-instance base cache; merged at `bbf1d91` |
| [#72](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/72) | Application 1.0.39: reject Windows-reserved device names, invalid path characters, ADS syntax, and trailing dot/space; validate no-container Unity filenames while preserving lazy reads; merged at `9ca4209` |
| [#73](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/73) | Application 1.0.40: reject positive truncated Story arguments and preserve original TextAsset bytes through the .raw fallback; merged at `693b09f` |
| [#74](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/74) | Application 1.0.41: sanitize malformed runtime settings and enforce a PNG/WebP/JPG allowlist across settings, CLI, GUI, and BundleFile output naming; merged at e437736 |



---

---

### 18.1 User requirements captured

- The Quick Target Preset list must act as instant shortcuts, not merely fill filter boxes and leave the user to manually configure the rest.
- **Delta Update must be the first/top preset.** It compares what is new/changed, not just filenames or broad static patterns.
- Delta must combine two independent update sources: current CDN TruthVersion manifests and the validated Master DB.
- The user must be able to restrict the Delta download to **All new/changed**, **Event-linked only**, or **Unit-linked only**. Optional sound/movie raw downloads can be included separately.
- Changed/new Japanese-bearing Master DB rows must be exported into translation-ready JSON as part of the Delta workflow, so the user can prepare the newly required translation corpus with one action.
- The user can record a reusable preset/recipe and replay it later. A saved recipe can represent either ordinary download filters/options or a Delta scope/media selection.
- Provide beginner-friendly hover tooltips for GUI controls and a longer Quick Guide.
- Multi-core conversion/parsing must be verified and explained honestly. The question whether 8 is a physical maximum or application limit must be answered accurately.

---

### 18.7 Files added/changed for this milestone

- Added: `src/delta_update.py`
- Added: `src/preset_store.py`
- Added: `tests/test_delta_update.py`
- Added: `tests/test_preset_store.py`
- Added: `tests/test_worker_policy.py`
- Changed: `src/gui.py`, `src/config.py`, `src/dataminer.py`, `tests/test_download_reliability.py`, `src/__init__.py`, `README.md`, and this ledger.

---

### 18.8 Completion status / hand-off

- **Completed and merged:** PR [#26](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/26), squash merge commit `abab7a02bcf5de65dce8151f894547b798d467e3`.
- Application version on `main`: **1.0.12** (`src/__init__.py` and README agree).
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
- **Completed and merged:** PR [#27](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/27), squash merge commit `c4a0a9158a4152f59cffc445c138d66642236edb`. Application version on `main`: **1.0.13**.
- Files changed in this follow-up: `src/gui.py`, `tests/test_gui_settings_and_presets.py`, `src/__init__.py`, `README.md`, and this ledger.
- GitHub Actions run 815 passed on Windows and Ubuntu: compileall, UnityPy verification, GUI/assets imports, and 239 unit tests on each OS. The Help menu commands have hover explanations. Next tooltip audit: dynamic third-party dialogs and any future menus added to the application.


---

## 20. Context-document ownership and continuity

Navigation, ownership, authority, and task-routing rules are defined once in `AI_INDEX.md`. The documentation update contract lives in `AGENTS.md`. Do not restate either table here.

---
## 21. Master Data CDB research

Active research state, manifest snapshots, hashes, CDB reader evidence, unresolved questions, and next experiments live in `RESEARCH_NOTES.md` §6–9 and the task list in `ROADMAP.md` Priority 0. Nothing in this section is an implemented Kyouka capability. Do not duplicate mutable snapshot facts (TruthVersion, sizes, SHAs, commit references) in this ledger.

The independent `Coneshell_call` source was inspected and provides a reader-only `-cdb` extraction path via `OpenCustomVFS()`. It does not implement a CDB writer; its declared `Pack` function pointer is unused by the CDB command. The DLL dependency is Cygames code and is not covered by the wrapper source's MIT license. See `RESEARCH_NOTES.md` §7 for evidence.

---

## 22. AssetBundle byte-integrity verification (PR #33 — merged)

PR #33 closes the manifest-hash gap described in `RESEARCH_NOTES.md` §6 without changing the meaning of the existing CDN URL token.

- `src/manifests/manifest.py` parses field 2 as the full content MD5 and field 3 as the CDN pool token.
- `AssetBundle.content_md5` stores the normalized MD5; `AssetBundle.hash` is unchanged and remains the pool token used by `AssetBundle.url`, Delta identity, and existing inventory keys.
- `AbstractManifestFile.download()` forwards an optional content MD5. Non-AssetBundle files do not gain a made-up digest.
- `RobustDownloader.download()` computes the MD5 incrementally while streaming and validates it with the expected byte count before `os.replace`. Hash mismatch is a failed download; the previous destination is preserved and the temporary `.part` file is removed.
- In normal Skip mode, a non-empty cached AssetBundle is reused only when its expected size and manifest MD5 match. A mismatched digest makes the cache stale and causes a fresh download. Skip Any remains an explicit speed-first bypass and does not validate the content of an existing non-empty file.
- The new `tests/test_manifest_integrity.py` covers same-size corruption, rejection without replacing the previous file, cache re-download, cache hit, field separation, unchanged pool-token URL construction, and MD5 forwarding.
- **Scope boundary:** this verifies the raw AssetBundle bytes represented by the manifest. It does not parse Unity objects, verify CDB samples, migrate the Unity inventory's `content_hash` column, or implement any asset editing/repacking.

**Merged:** PR [#33](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/33), merge commit `f5a63a206e68dc8c079f92c62931d28405a8ea3c`. Exact PR head `9d25b009561f28b4bee571e9d3125ea58f469d8c` passed Windows and Ubuntu quality jobs, including all five new integrity tests and 252 total unit tests per platform. The exact post-merge `main` commit `f5a63a206e68dc8c079f92c62931d28405a8ea3c` also passed run [46850742467](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46850742467): all quality steps passed and 252 tests ran on each platform.

---

## 23. Parser Validation Lab — initial CLI diagnostic (1.0.17 merged)

---

## 19. Complete Help-menu tooltip coverage (1.0.13 follow-up)

User requirement: beginner hover guidance should cover every GUI function/button, not only the main tab controls.

- The 1.0.12 recursive tooltip installer covers buttons, checkboxes, radio buttons, entries, spinboxes, comboboxes, tree views, notebooks, scrollbars, listboxes, text widgets, and clickable labels. Dynamically created windows schedule the installer after construction.
- Tk `Menu` command rows are not child widgets, so the recursive installer cannot discover them. This follow-up explicitly attaches the existing delayed tooltip helper to the Help menu and resolves the hovered command row by menu index.
- Help menu commands now explain: Quick Guide, About, Support the Author, Project Repository, and Report an Issue.
- A headless regression test verifies the menu-row lookup and tooltip text.
- **Completed and merged:** PR [#27](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/27), squash merge commit `c4a0a9158a4152f59cffc445c138d66642236edb`. Application version on `main`: **1.0.13**.
- Files changed in this follow-up: `src/gui.py`, `tests/test_gui_settings_and_presets.py`, `src/__init__.py`, `README.md`, and this ledger.
- GitHub Actions run 815 passed on Windows and Ubuntu: compileall, UnityPy verification, GUI/assets imports, and 239 unit tests on each OS. The Help menu commands have hover explanations. Next tooltip audit: dynamic third-party dialogs and any future menus added to the application.


---

---

## 22. AssetBundle byte-integrity verification (PR #33 — merged)

PR #33 closes the manifest-hash gap described in `RESEARCH_NOTES.md` §6 without changing the meaning of the existing CDN URL token.

- `src/manifests/manifest.py` parses field 2 as the full content MD5 and field 3 as the CDN pool token.
- `AssetBundle.content_md5` stores the normalized MD5; `AssetBundle.hash` is unchanged and remains the pool token used by `AssetBundle.url`, Delta identity, and existing inventory keys.
- `AbstractManifestFile.download()` forwards an optional content MD5. Non-AssetBundle files do not gain a made-up digest.
- `RobustDownloader.download()` computes the MD5 incrementally while streaming and validates it with the expected byte count before `os.replace`. Hash mismatch is a failed download; the previous destination is preserved and the temporary `.part` file is removed.
- In normal Skip mode, a non-empty cached AssetBundle is reused only when its expected size and manifest MD5 match. A mismatched digest makes the cache stale and causes a fresh download. Skip Any remains an explicit speed-first bypass and does not validate the content of an existing non-empty file.
- The new `tests/test_manifest_integrity.py` covers same-size corruption, rejection without replacing the previous file, cache re-download, cache hit, field separation, unchanged pool-token URL construction, and MD5 forwarding.
- **Scope boundary:** this verifies the raw AssetBundle bytes represented by the manifest. It does not parse Unity objects, verify CDB samples, migrate the Unity inventory's `content_hash` column, or implement any asset editing/repacking.

**Merged:** PR [#33](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/33), merge commit `f5a63a206e68dc8c079f92c62931d28405a8ea3c`. Exact PR head `9d25b009561f28b4bee571e9d3125ea58f469d8c` passed Windows and Ubuntu quality jobs, including all five new integrity tests and 252 total unit tests per platform. The exact post-merge `main` commit `f5a63a206e68dc8c079f92c62931d28405a8ea3c` also passed run [46850742467](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46850742467): all quality steps passed and 252 tests ran on each platform.

---

---

## 24. Compact GUI workspace, activity-log tab, and task-state locking (application 1.0.18)

### User problem and intended outcome

The former GUI kept a large Activity/Log dock beneath the main notebook. Its text output and helper descriptions consumed vertical room even when no task was running, while the resizable split could reduce the workspace. The compact UX update moves the log into a dedicated tab and keeps task state in a fixed footer.

### Layout and information hierarchy

- The primary notebook now contains Download, Manifests, Converter, Glossary, Failed, Spine, Settings, Metadata, and Log. Log is immediately after Metadata.
- The former always-visible log dock is removed. The Log tab owns the bounded, tagged activity text widget and compact icon-only Clear / Save controls.
- TruthVersion, task stage, statistics, progress bar, percent, and Cancel are placed in a fixed footer outside the notebook. The footer is not part of a resizable Panedwindow and remains visible while switching tabs or resizing the workspace.
- Main and nested notebook tabs and common buttons use shorter padding and narrower uniform tab widths.
- Explanatory copy that repeated the same concepts beneath preset, filter, Bundle Content, and conversion controls is moved into hover tooltips. The selected preset's internal status text is retained for programmatic/help use but is not rendered as a paragraph in the workspace.
- Delta scope and Include A/V are arranged on one row. The Include A/V tooltip states that .awb/.usm additions/changes are downloaded raw and are not converted in the Delta translation workflow.
- Hover tooltips use a short delay and are positioned inside the containing application/dialog window, flipping above or left near an edge before clamping.

### Task interaction contract

- Starting a data download, Delta run, retry, local conversion, Spine dependency download/build, or relevant Unity inspection/cross-reference selects the Log tab automatically. Preview-only and metadata-browse tasks retain their own workspace.
- While a background task is active, state-changing buttons, inputs, and options are disabled to prevent overlapping jobs or changes to a run's captured settings. Main/nested tab navigation and read-only result selection remain available.
- Cancel and Save Log remain available throughout a task. Clear Log is disabled while busy so streamed diagnostic output cannot be erased accidentally. Previous log entries remain visible; no pre-task log acknowledgement or separate note is required.
- When the task completes or fails, the saved widget states are restored, including controls that were already disabled or readonly before the task.
- Direct callbacks reachable from read-only Treeview selection/double-click events are guarded as well, so they cannot mutate presets, filters, or metadata queues during an active task. Since preset rows remain selectable for reference, their dependent Delta/Apply controls are recalculated after the task unlocks.
- Footer progress labels are clipped to a compact width while preserving the end of long target paths; the completion status is concise and the detailed per-stage counts remain in the Log summary.
- All specialised tooltips use a 90 ms hover delay.

### Preset action naming

- **Apply Filters** copies the selected preset/recipe into the filter fields without running a download.
- **Run Preset** (renamed from Download Now) resolves built-in shortcuts or saved recipes against current live data, previews exact targets, and asks for confirmation; Delta performs its CDN/Master DB comparison and scope flow.
- **Start Download** runs the filter values currently shown in the manual Download workspace. It is not a second name for Run Preset.

### Regression coverage and release discipline

- GUI regression tests cover action locking/state restoration, Cancel and Save Log exemptions, automatic Log selection for background jobs, and Log tab guidance. Preset tooltip/help wording is kept aligned with the visible Run Preset label.
- Validate the exact PR head on Windows and Ubuntu CI. Automated/headless checks do not replace manual Windows UI review at normal and narrow window sizes, including all four screen corners for tooltips.
- The main branch remains at application 1.0.17 until this change is merged. The application patch version is 1.0.18 on the UX branch and must merge together with README and this ledger update.


---

---

## 25. Download navigation, preset interaction, and selectable Master DB provider (application 1.0.18)

### Download workspace and preset behavior

- Download contains one continuous Targets & Filters workspace. Bundle Content and Download Options are groups in the right column, not separate notebook pages. Preview is a peer tab in the main notebook.
- Target filters and filename exclusions remain pre-download filters. Bundle Content selection is separate because a .unity3d file is a container: its contents can only be inspected after the containing file is available locally. Strict cache-only is the opt-in exception that may skip unindexed bundles before download; it can miss new bundles and is disabled by default.
- The RegEx checkbox replaces Literal Search. It is checked by default and applies regex semantics to Manifest, AssetBundle, and File filters. Unchecking it switches those fields to literal matching. Except remains a comma-separated, case-insensitive literal filename exclusion.
- Ordinary Quick Target Presets are applied by double-click. The app verifies the selected preset against the current TruthVersion and fills the resolved filters only. It does not open Preview or start a download. Users explicitly press Preview Targets and Start Download.
- The old Apply Filters and Run Preset buttons are removed. The compact preset action row has Save Preset, Delete Preset, and Run Delta Update. Run Delta Update is enabled only for the built-in Delta preset or a saved Delta recipe because Delta is a live snapshot comparison rather than a static filter recipe.
- A normal saved download recipe restores filters/options on double-click, then awaits the user's explicit Preview and Start Download actions.

### Header status and interaction

- TruthVersion lives in the header, not the progress footer. Its tooltip explains that it identifies the game data/CDN release and is distinct from the application version. Startup checks the current value; double-click the version label to run the previous Detect action manually. The redundant Detect button is removed.
- Header tool indicators are named UnityPy, Audio codec, Video codec, and Master DB. Hover text describes UnityPy, vgmstream/vgmstream-cli (audio codec), and UsmToolkit (video codec); codec indicators remain clickable to open upstream projects.
- Clicking the Master DB indicator checks the configured provider, validates the local SQLite file, and downloads/installs if missing or outdated. Its tooltip reports provider, local version/source/size, and the next action.
- If the Master DB is absent, Metadata shows an explicit install notice and disables functions that depend on it. CDN discovery/download, manifests, local conversion, and local Unity inventory export remain available. Direct callback guards prevent disabled DB operations from being invoked accidentally.

### Third-party Master DB ownership and provider settings

- The Master DB is third-party content and is not bundled or committed. Git ignore rules cover the canonical runtime file and common versioned legacy snapshots.
- Runtime settings add master_db_source and master_db_custom_url. The provider selector defaults to Robo Ninon and also supports a custom direct HTTPS URL. A custom endpoint must return the database file itself and expose useful HEAD metadata (for example a versioned filename, ETag, or Content-Length).
- DatabaseUpdater.for_settings resolves the provider centrally. Dataminer metadata access, the GUI update indicator, and Delta Update use the saved choice. Switching provider is treated as a different source even when the reported version is identical.
- Every downloaded/adopted candidate still passes the existing SQLite integrity and required-schema validation before it becomes active. Without a local Master DB, Metadata functions remain unavailable rather than pretending the bundled application contains an authoritative database.

### Tests and release checks

- GUI tests cover double-click applying filters rather than auto-downloading, main-level Preview navigation, and Metadata unavailable/available control states.
- Updater tests cover the default Robo Ninon provider, direct HTTPS custom providers, rejection of empty/non-HTTPS URLs, and provider switching that triggers an update check.
- CI on Windows and Ubuntu remains mandatory. Manual Windows checks must inspect the compact header row, Settings provider layout, narrow window sizes, and tooltip placement before merge.

---

---

## 26. CDN root filtering, adaptive Download panel, and header compaction (application 1.0.19 — PR #38 merged to main on 2026-12-02)

### CDN path selection and preset semantics

- The former Quick Preset CDN Path column was reference text only. It is now a real pre-download filter over each manifest entry's original CDN path.
- Current known roots are `a/` (Unity AssetBundles), `v/` (character voice), `b/` (background music), `s/` (sound effects), and `m/` (video). The Target Filters dropdown offers those roots and puts `* — All CDN Paths` last.
- Path selection is applied consistently in live preset verification, GUI Preview, GUI Start Download, and CLI preset preview/download. AssetBundle entries use their original `raw_path`; audio/video entries use their original manifest `_path`. Local output paths are never used to infer a remote root.
- The final built-in `*` row now resets CDN Path to wildcard, Manifest, AssetBundle, File, and Except filters to empty, and Bundle Content to All with strict cache-only disabled. Download mode and conversion checkboxes remain configured as before. The row never starts a download; users still review Preview and explicitly start.
- CDN Path is included in GUI and Dataminer preview request keys, preventing a preview for one root from being reused for another. Entries without original remote path metadata fail closed for a specific root, but remain included under `*`.

### Layout and interaction refinement

- TruthVersion returns to the upper-right header next to a compact Open Folder action. Double-clicking TruthVersion still performs manual refresh; the separate Detect button remains removed.
- Open Folder uses a compact button style and no longer takes a slot from the progress footer.
- The progress percentage label is narrowed from 19 to 8 characters; the bar receives the freed horizontal width and sits closer to Cancel. The footer no longer contains the Output button.
- Main notebook tab padding and Download workspace/group padding are modestly reduced. The right Target Filters / Exclude / Bundle Content / Download Options column is hosted in a canvas with a vertical scrollbar that appears only when requested filter height exceeds the viewport.
- The preset list's CDN column is narrowed to recover space for category names. Windows visual review is still necessary to decide whether this trade-off remains readable at minimum width.

### Future folder-tree research target

- A separate CDN folder tree should be lazy-loaded from the active TruthVersion's manifest entries, with discovered path segments and counts. Selecting a folder should hand its exact prefix to the Download CDN Path control and use Preview to resolve concrete targets. It must not download every bundle merely to render the tree.
- A separate Master DB tree should inspect the validated SQLite schema read-only, lazily exposing tables, columns, verified relationships, and bounded table previews. Do not hardcode provider-specific table assumptions into the UI.
- The two trees may share navigation, expand/collapse, search, count display, and selection conventions, but their data models remain separate: CDN = live manifest/path graph; Master DB = SQLite schema/relationship graph. Both are proposed research work, not implemented features.

### Validation and release boundary

- Tests now cover original-path root filtering, path normalization, wildcard behavior, fail-closed unknown paths, preset path restriction, all-target filter reset, and GUI filter-state validation. The actual CI result for the current head must be checked before considering this change verified.
- Windows visual acceptance is required at normal, narrow, and maximized sizes. Confirm header alignment, compact Open Folder height, adaptive scrollbar show/hide, preset readability, and that Download Options are not clipped.
- PR #38 was merged into main at commit 70476bd on 2026-12-02. Main now reports application 1.0.19. This section records the merged implementation; do not reuse the earlier pre-merge status statement.

---

## 27. Manifest handoff, Delta target review, and beginner Help follow-up (PR #39 merged in 1.0.20)

**Candidate branch:** `fix/manifest-delta-help-ux`  
**Base:** main after PR #38 merge, commit `70476bd`  
**Candidate head:** see the current head SHA on PR #39; the branch is updated as review refinements are added.

### Manifest original-path handoff

- AssetBundle entries expose their manifest path through `AssetBundle.raw_path`. Sound and movie manifests previously inserted local `awb/` and `usm/` subfolders without retaining their original manifest path.
- The candidate adds `raw_path` to SoundFile and MovieFile and passes the raw manifest field from SoundManifest/MovieManifest.
- Manifest-level Send to Download maps asset manifests to `a/`, movie manifests to `m/`, and soundmanifest to the union `v/|b/|s/`.
- Inspect Manifest displays Original CDN Path separately from Local Output Path. Double-click passes the entry's original path into exact-target filter creation.
- The candidate extends CDN-root filtering to accept an explicit union of roots. The union is still a bounded set; it does not turn a sound manifest into wildcard-all.
- Filename-only ambiguity remains blocked. This candidate does not yet introduce arbitrary full-path target matching for duplicate basenames.

### Delta Review

- The current main implementation scans and compares snapshots, then presents a summary confirmation before downloading the entire selected scope.
- The candidate adds a separate review window with the actual target name, type, original CDN path, change reason, size, and candidate evidence.
- The Delta download handoff explicitly requests the `text_story` (`BundleContentProfile.TEXT_AND_STORY`) profile. `Dataminer.download_cdn_assets()` now accepts an optional content profile; omitting it preserves the historical Metadata behavior of `ALL`, while explicit Delta callers can retain the translation-oriented profile. The per-run profile is applied to a copied `RuntimeSettings` object and does not mutate saved user settings.
- Rows can be individually included/excluded, with Select All Targets / Select No Targets helpers and a recalculated byte estimate.
- The candidate Delta Review renders at most 250 Treeview rows per page. Search filters across filenames, manifest names, original paths, change reason, and candidate evidence; total counts and selected bytes remain based on the full result set.
- Inspect Manifest uses the same bounded paging/search approach, searching both filenames and original CDN paths while retaining exact entry indexes for double-click handoff.
- Only approved rows are passed to the download stage. Unselected targets remain pending because Delta resolution receives only the approved subset. The existing download-success guard remains authoritative.
- Cancelling the review does not resolve CDN targets.
- Changed Master DB translation JSON is still exported during scan, before the CDN download decision. The candidate explicitly discloses this side effect in the review notes; cancelling a CDN download does not undo an already-written translation export.

### Beginner Help

- The candidate replaces the long paragraph guide with short task recipes for Story/Dialogue, Story/Bond CG, Character 3-star/6-star art discovery, Delta, and Manifest inspection.
- The Help text does not claim that the general still preset covers every character/rarity; users are told to inspect actual Unit manifest paths and filenames.

### Validation boundary

- The candidate contains regression tests for multi-root filtering, manifest root mapping, exact target root preservation, media-manifest raw-path retention, and bounded Delta review pagination/search. The Delta exact-target profile contract is covered at both the Dataminer API boundary and the GUI-to-Dataminer handoff; the Metadata API's omitted-profile default remains covered as `ALL`.
- GitHub Actions run [#46928412342](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46928412342) passed on Ubuntu and Windows for corrected PR #39 head `de3d3c80884b2e2c589ba504d2311d6950553db0` (Python 3.12, UnityPy import, compileall, GUI import, full unittest suite). Manual Windows GUI acceptance is still required.
- Manual Windows GUI acceptance remains required for all three manifest types, exact target handoff, large-manifest paging/search, Delta review paging/selection/cancellation, and Help layout.
- Merge status: PR #39 merged as application version **1.0.20** at `6dbc298acee77b8fc0b3b03d3ca80d512ac05fc4`. Its manifest handoff, Delta review, and Help changes are part of current main.

---

## 28. Reliability, original-path, and output-containment audit (PR #40 merged in 1.0.21)

**Audit branch:** `audit/reliability-path-safety`  
**Base branch:** `fix/manifest-delta-help-ux` (PR #39 candidate)  
**Audit base commit:** `de3d3c80884b2e2c589ba504d2311d6950553db0` (corrected PR #39 head)  
**Main baseline inspected:** `70476bd7304d1393ac38a40ee9f61de09aba31ac` (PR #38 merge)  
**Application version:** remains 1.0.19; this audit does not bump it.

### Confirmed defects corrected in this candidate

1. **Delta audio/video source identity used the local storage path.** PR #39 preserves `SoundFile.raw_path` / `MovieFile.raw_path`, but `build_manifest_targets()` still read `_path` for sound/movie. That field contains the added local `awb/` or `usm/` directory. Delta identity and review labels could therefore expose a local storage path as if it were the original CDN path. The candidate now prefers `raw_path` for every manifest item and retains the prior `_path` fallback for older/synthetic objects. `local_path` remains unchanged for the download resolver.

2. **Master DB update could replace a file while a cached read-only SQLite connection remained open.** The GUI update task called `ensure_latest()` before clearing the process-wide `Dataminer._mdb` cache. The success callback closed it only after the replacement attempt. This ordering is unsafe on Windows, where open handles can prevent atomic replacement. The candidate closes the shared database cache immediately before `ensure_latest()`; CLI and Delta update paths already reset that cache before their own update attempts.

3. **Untrusted manifest/container paths were joined to the output root without containment validation.** CDN paths feed AssetBundle/SoundFile/MovieFile destinations, and Unity object `container` metadata feeds extracted output paths. A parent-traversal, absolute, drive-qualified, or symlink-escaping path could resolve outside the configured output folder. The candidate adds `src/path_safety.py` and applies it to all CDN-backed manifest file destinations and Unity container-derived object destinations. Explicit `from_local()` / local converter overrides remain intentionally unrestricted because the user selected those input files directly.

4. **Default output and runtime state were not fully ignored by Git.** With the default output directory at the application root, downloaded CDN folders and persistent failure/preset/Delta state could appear as untracked repository files. The candidate ignores root `a/`, `v/`, `b/`, `s/`, `m/`, the failure/preset/Delta state files, and transient `.part` / `.tmp` artifacts. Translation exports are not blanket-ignored so a user may deliberately version their own outputs.

5. **TruthVersion probes shared one HTTP session between worker threads.** `find_version()` mapped up to 30 concurrent probes across ten workers while each probe reused the same mutable `requests.Session`. The candidate now creates one session per worker thread and closes every created session after the pool exits.

6. **Master DB update failure handler was unreachable.** `_start_master_db_update()` defined `_error()` but did not pass it to `_run_in_background()`. The candidate now connects `on_error=_error`; a failure-path regression test forces `ensure_latest()` to raise and verifies cache cleanup, status refresh, and error reporting.

### Regression coverage added

- Delta tests assert that sound/movie targets retain their original CDN path while their separate local path still contains the storage-only `awb/` or `usm/` segment.
- Path safety tests cover safe relative paths, parent traversal, absolute POSIX paths, Windows drive paths, UNC paths, symlink escape where supported, all three CDN file classes, deliberate local-file overrides, and Unity container traversal.
- GUI tests assert that the cached SQLite connection is closed before the updater's replacement stage and that a forced updater failure reaches the custom error handler and restores cache/status state.
- A TruthVersion probe test asserts that multiple worker-local sessions are created for concurrent probes and all are closed.

### Dead-script / compatibility audit

No executable Python script in the inspected launch/runtime set was proven dead, so none was deleted:

- `priconne_asset_extractor.py` is the primary dispatcher referenced by the README and launchers.
- `kyouka_asset_explorer.py` is the branded wrapper used in the README/manual launch.
- `pae_gui.py` is retained as a legacy GUI compatibility entry point documented in the architecture map.
- `example.py` documents and exercises the legacy `Dataminer` API; `RuntimeSettings.for_legacy_api()` still supports that path.
- `src/story_deserializer.py` is imported by `src/files/bundle_file.py` and handles storydata extraction.
- `.github/scripts/build_gemini_index.py` is called by `.github/workflows/backup-to-gdrive.yml`.
- `run_gui.bat`, `run_cli.bat`, and `run_gui.sh` are documented launcher entry points.

The audit intentionally does not equate “not a direct entry point” with dead code. No production module was removed solely because it appears old or has no obvious direct launcher.

### Remaining limitations and manual review

- Output-path checks resolve existing symlinks and reject traversal before returning a destination. They are not a defence against a hostile local process racing to replace a directory with a symlink between validation and the later file write (TOCTOU).
- Filename-only Inspect Manifest handoff still blocks duplicate basenames; selecting a full CDN path end-to-end is a separate feature, not silently introduced here.
- Sound/movie raw download retry records continue to preserve the local storage path required by the existing retry constructor; do not replace that queue field with the remote CDN path without introducing a separate explicit local-path field and migration.
- Startup status currently treats the presence of `master.db` as sufficient to enable Metadata controls. Full SQLite/schema validation is performed when the user runs the header database check/update; an invalid pre-existing file can therefore leave Metadata controls temporarily enabled until the first query fails. A future fix should validate in a background task and expose a distinct Checking/Invalid state without blocking Tk.
- Run the exact PR #40 head CI on Ubuntu and Windows. Manual Windows validation remains necessary for asset/audio/movie Manifest handoff, nested Unity extraction destinations, Delta review, and Master DB replacement while Metadata has been used earlier in the session.
- Merge status: PR #40 merged as application version **1.0.21** at `12cc07023ebc8867fabcbff8516402825ede9b0e`. Its path safety, original CDN path identity, GUI DB-refresh error handling, and worker-local TruthVersion sessions are part of current main. The TOCTOU and startup-Master-DB-validation limitations above remain relevant.

---

## 29. Spine default-base cache scoping (PR #45 merged in 1.0.22)

### Confirmed defect

- `Cysp2Skel._default_base`, `_default_base_animation_count`, and `_default_animation_count_index` were class-level attributes.
- The cached buffer is built from `self._cysp_dir/000000_*.cysp`, but the class-level cache had no output-directory identity. Creating a converter for a second output folder could reuse the first folder's bytes and animation offsets.
- Resetting the active Master DB cache also did not clear this default-base cache; that could leave stale animation bytes after a context switch.

### Correction in this candidate

- Move the default-base buffer and its two animation counters into `Cysp2Skel.__slots__` and initialize them per instance.
- Reuse and rewind the buffer for repeated calls on the same converter instance.
- Build a distinct default base and counter state for a different output directory.
- Keep `_unit_class_data` class-scoped: it is explicitly cleared by `Dataminer.reset_database_cache()` and does not depend on the CYSP output directory.

### Regression coverage

- Two converter instances backed by different output directories receive separate buffers and animation offsets.
- Repeated access through one instance rewinds and reuses that instance's buffer, without rebuilding it.

### Validation boundary

- Synchronized candidate head `9eef593f168384cb81232de54dd1f617cfb74d1e` passed exact-head push and pull_request CI on Ubuntu and Windows; pull_request run [#46961983302](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46961983302) ran 310 tests per platform, including the cache-scope regression.
- PR #45 merged at `72837af0b7c8d8d2f160912ac7b8cb29a3a15597` as application version **1.0.22**.
- Synthetic tests prove cache isolation, but a representative real game Spine/CYSP extraction should still be checked manually.

---

## 30. Preserve CDN Path in saved presets (PR #41 merged in 1.0.23)

### Confirmed defect

- The GUI save flow already included `cdn_path_filter` in each preset recipe.
- `src/preset_store.py::_normalize_preset()` rebuilt persisted recipes from a fixed set of keys but omitted the CDN Path field.
- Reopening a preset therefore lost the previously selected root; the GUI fallback of `*` could silently broaden a user's intended download scope.

### Correction in this candidate

- Persist and normalize `cdn_path_filter` alongside the existing preset filters and download options.
- Accept only values exposed by the GUI selector: `*`, `a/`, `v/`, `b/`, `s/`, `v/|b/|s/`, and `m/`.
- Legacy presets without the field default to `*`, preserving historical all-root behavior.
- Invalid stored/supplied root values are rejected rather than silently widened to all paths.

### Regression coverage

- Single-root AssetBundle path persistence through save/reload.
- Combined audio-root persistence for voice/music/effects.
- Legacy preset without the field loads with `*`.
- Invalid CDN root is rejected and is not persisted as an all-path preset.
- The allowed values are checked against the current GUI `CDN_PATH_CHOICES` constant.

### Validation boundary

- PR #41 merged at `823df3dd3caf36de920c3f6744131c1e2632a982` as app version **1.0.23**. Its final head `59c901077affa04b78807f1c40f126d083535a9f` passed push and pull_request CI on Ubuntu and Windows (314 tests each).
- Exact final-head push and pull_request CI passed on Ubuntu and Windows; both platforms executed 314 tests, including GUI round-trip coverage.
- Manual GUI acceptance should save a preset using a non-default CDN Path, close/reopen the preset, and verify the selected root is restored; also confirm a legacy preset opens as All CDN Paths.
- PR #44 merged at `6224f067f74227ba952c93f709be8661c37a0ed6` as application version **1.0.24**. Declared-size streaming guards are active; no absolute cap is applied when a trusted positive size is unavailable.

---

## 31. Streaming download declared-size guards (PR #44 merged in 1.0.24)

### Confirmed defect

- `RobustDownloader.download()` streamed every response chunk into the temporary file and compared the manifest `expected_size` only after EOF.
- `DatabaseUpdater.download_and_install()` likewise read the entire response into `master.db.downloading` and compared the remote/GET size only after the body finished.
- A server response larger than its declared manifest/header size could therefore consume disk until EOF before being rejected.

### Correction in this candidate

- Before writing each chunk, calculate the next cumulative byte count.
- When a positive manifest/declared size is available, reject the response immediately if the next chunk would exceed it. The oversized chunk is not written.
- Preserve the final exact-size check, MD5/SHA-256 validation, atomic replacement, retry/cleanup behavior, and old destination file.
- Apply the same guard to the Master DB updater using HEAD/GET metadata as available.

### Regression coverage

- The generic CDN downloader stops reading after the first chunk that would exceed the declared manifest size, does not write that chunk, preserves the previous destination, and removes the partial file.
- The Master DB updater rejects an oversized GET body before validation/activation and removes its temporary file.

### Residual limitation (must not be overstated)

- If the manifest/HTTP response provides no positive trusted size, these guards cannot impose a trustworthy absolute maximum. A configurable per-kind hard cap or source-specific allowlist remains a separate policy decision; do not introduce an arbitrary cap that rejects legitimate large Unity bundles or Master DB snapshots.

### Validation boundary

- Candidate branch `fix/streaming-download-size-guards` was synchronized directly onto main `823df3dd3caf36de920c3f6744131c1e2632a982`; source/test changes were reapplied to current downloader and DB updater modules.
- Exact-head CI passed on Ubuntu and Windows. PR #44 merged at `6224f067f74227ba952c93f709be8661c37a0ed6` as application version **1.0.24**.
- Residual limitation: without a positive trusted declared size, the current guards do not impose an absolute maximum download size.

---

## 32. Resilient CDN manifest-row parsing (PR #58 merged in application 1.0.25)

### Confirmed defect

- AssetBundle, Sound, and Movie manifest readers split each row into columns and called `int(size)` without validating the value.
- A single row containing a non-numeric, blank, or negative size could raise and abort the entire manifest read, preventing later valid entries from being discovered.
- The previous readers skipped rows with too few columns but did not consistently report why malformed records were ignored.

### Correction in this candidate

- Introduce one shared `parse_manifest_row()` helper in `src/manifests/abstract_manifest.py`.
- Validate minimum column count, non-empty asset path, integer size, and non-negative size.
- Log a contextual warning and skip only the malformed row; continue parsing later entries.
- Preserve the existing column mapping, local AWB/USM storage layout, CDN raw paths, AssetBundle content-MD5, and separate CDN pool token.

### Regression coverage

- Asset manifest: malformed numeric size, negative size, short row, and subsequent valid row.
- Sound and Movie manifests: malformed size rows followed by valid entries.
- Exact-head CI passed on Ubuntu and Windows for final PR #58 head `fa0fc495c891e34c9ce5bc213c1cb682cc6004de`, including compile and full unit tests in both push and pull_request workflows. Post-merge Python quality checks also passed on main merge commit `e28c758523ba75bb9bd33108383c7de122734a28` (run `46976647679`).

### Validation boundary

- PR #58 was based directly on main `6224f067f74227ba952c93f709be8661c37a0ed6` and merged with a merge commit at `e28c758523ba75bb9bd33108383c7de122734a28` as application version **1.0.25**.
- Synthetic fixtures cover malformed sizes and ensure later valid rows remain discoverable. No real CDN manifest containing a malformed record was available for this audit; the valid row layout is unchanged.
- The next merged PR must recalculate the patch from live main and use **1.0.27** if main remains at 1.0.26.

---

## 33. AssetBundle retry provenance and failed-task queue preservation (PR #60 merged in application 1.0.27)

### Confirmed defects in main before this fix

- Failed-download records for AssetBundles did not reliably preserve content MD5, manifest name, and TruthVersion.
- Retry reconstruction could create AssetBundle objects without their original manifest/TruthVersion context or content-MD5 verification value.
- Failed-task queue loading treated invalid JSON, invalid root types, and some malformed list entries as an empty or filtered queue. A subsequent save could overwrite unresolved retry records without warning.
- Failure-record identity did not distinguish the same apparent target/hash across different expected content MD5, manifest, or TruthVersion provenance.
- The GUI loaded failed-task state in table refresh and Retry handlers without catching recovery errors.

### Merged correction

- Persist content_md5, manifest_name, and truth_version for AssetBundle failures; non-AssetBundle record shapes remain compatible.
- Include expected content MD5, manifest name, and TruthVersion in failed-record identity so distinct content/source snapshots are not collapsed into one retry record.
- Restore all three fields when reconstructing AssetBundles for download retry, conversion retry, and missing-raw-file recovery.
- Treat unreadable JSON, non-list roots, and non-object list entries as a recovery error. Preserve original bytes and refuse to overwrite a malformed queue; explicit user clear remains separate.
- Catch queue-recovery RuntimeError in both GUI entry points: the failed-task table shows a recovery-needed state and logs the error; Retry shows an error dialog and does not start a worker.
- Preserve the failure queue lock and existing atomic temporary-file replacement path.

### Regression coverage

- Content MD5, manifest name, and TruthVersion are recorded and restored on retry.
- Same path/pool token with different content MD5, manifest, or TruthVersion remains distinct.
- Malformed JSON, invalid roots, and non-object entries are rejected as a whole; original bytes remain unchanged.
- GUI table refresh and Retry handle recovery errors without crashing or starting a worker.

### Validation

- Final PR #60 head: c210ebc0398ce806e5ec0c75a750f50162373620.
- Exact-head push run 46979053292 and pull_request run 46979061821 passed compile and full unit tests on Ubuntu and Windows.
- PR #60 merged at 61b7b977da7f4931820f8a6f3a7bf49d1dd2396d as application version 1.0.27.

---

## 34. Unity inventory object ordinal and atomic schema-v4 migration (PR #61 merged in application 1.0.28)

### Confirmed schema defect

- The legacy uniqueness key UNIQUE(bundle_id, path_id, object_type) assumes a Path ID is unique throughout an AssetBundle.
- Unity Path IDs are scoped to SerializedFiles. One AssetBundle may contain several SerializedFiles, so the same Path ID and object type can legitimately appear more than once.
- Legacy schema can therefore reject otherwise valid object rows or fail to represent every object. Fallback Path ID zero is particularly collision-prone.
- Japanese text rows are attached through object_id and must remain associated with their original object after migration.

### Merged schema-v4 correction

- Retain path_id as descriptive metadata and introduce object_index as a per-bundle ordinal generated from UnityPy object enumeration.
- Replace the old uniqueness key with UNIQUE(bundle_id, object_index).
- Rebuild unity_objects and unity_object_texts while preserving object IDs, metadata, and Japanese text associations.
- Use BEGIN IMMEDIATE before creating v4 replacement tables, copying rows, dropping old tables, and renaming new tables. This places rebuild DDL and data operations in one SQLite transaction.
- Test helper connections use sqlite3.Row when migration assertions access columns by name.

### Regression coverage

- Existing v1 migration retains bundle/object data and requests a new text scan as required.
- Existing v3 migration retains Japanese text, object provenance, and a clean foreign_key_check.
- Duplicate Path ID values, including zero, can be indexed as distinct current-schema objects and retain separate text.
- Rollback fixture creates a malformed legacy v3 database with an orphan text reference. Migration fails, retains legacy tables/rows and user_version 3, leaves no v4 tables, and succeeds after the orphan is repaired.
- The rollback fixture is synthetic; no real game AssetBundle demonstrating a duplicate Path ID was supplied during this audit.

### Validation

- Fresh-main PR #61 head: 4e3f94f840733befa77d4b06dd9f9372f1466d20; based on main 61b7b977da7f4931820f8a6f3a7bf49d1dd2396d, zero commits behind.
- Exact-head push run 46980382121 and pull_request run 46980394529 passed compile and full unit tests on Ubuntu and Windows.
- PR #61 merged at 3f941223c7a3fe95fa298910701163b3d07502e9 as application version 1.0.28.

---

## 35. Delta state preservation, retired Master tables, and recency retention (PR #62 merged in application 1.0.29)

- Missing state file remains a valid first-run condition. Unreadable JSON, non-object roots, unsupported schema versions, and malformed queue fields now raise a descriptive RuntimeError rather than returning an empty state that could overwrite pending work.
- Schema-v1 queue fields are type-checked while absent historical optional fields remain compatible.
- Changed records whose Master DB table has been retired are skipped individually, allowing valid records from other tables to continue exporting.
- Re-observed existing recent Master keys are removed and reinserted at the end of the bounded retention map before truncation.
- Regression tests cover corrupt JSON/root/schema/field shapes, original-file preservation, retired-table export resilience, and recent-key retention order.
- Final PR #62 head `09d3db1acd616c353cb9d6ca837e7a0f5eaf1c20`; exact-head push run `46981835803` and pull_request run `46981849484` passed compile and full unit tests on Ubuntu and Windows.
- Merged at `597abfd5a296b66ceae8787c0a48b8189043ab74` as application version **1.0.29**.

---

## 36. Failed-task record field validation (PR #63 merged in application 1.0.30)

- PR #60 already rejected invalid JSON, non-list roots, and non-object records in failed_tasks.json, but dictionary records could still contain an invalid `size` field.
- A malformed size could pass queue loading and then raise when the GUI converted it with `int(size)`.
- Missing size remains compatible with older records and defaults to zero for validation; integer values and numeric strings remain accepted.
- Boolean, float, null, non-numeric string, and negative size values now raise RuntimeError before the queue is used. The original queue file is not normalized or rewritten.
- Regression tests verify malformed size values are rejected through load/save attempts, original contents remain unchanged, and legacy numeric-string values remain readable.
- Final PR #63 head `566237662667697f0823166c06519ffce8eaecb9`; exact-head push run `46982847996` and pull_request run `46983112409` passed.
- Merged at `9b03b1be792fb3594603b7e36828eb299ca657d8` as application version **1.0.30**.

---

## 37. Persist Unity inventory re-indexes after text-scanner upgrades (PR #64 merged in application 1.0.31)

- `has_current_text_scan()` detected stale scanner versions, but content-aware preview and the content-profile datamine pipeline persisted new object/text rows only when the bundle was previously absent. Existing stale inventory entries were inspected repeatedly while old rows remained.
- A shared `_inventory_needs_reindex()` decision now covers missing bundles and existing bundles with stale text-scan versions in both paths.
- Re-indexing uses transactional `AssetInventory.index_bundle()`, replacing old object/text rows and recording the current scanner version.
- The local file must still match the selected manifest identity and expected size before inspection; mismatched bytes are retained and not indexed as current.
- Logs distinguish first-time "Indexed" from existing-row "Re-indexed".
- Integration tests use a real temporary SQLite inventory and a current content-profile cache with an old text-scan version. They prove both preview and full content-profile pipeline replace old Japanese text/object rows and update `has_current_text_scan()`.
- Tests use synthetic object records and exact-size local dummy files; no real game bundle acceptance is claimed.
- Final PR #64 head `4e71f3213e9b920894c5ee4ea5dd0a8c93ac024f`; push run `46985617635` and pull_request run `46985710128` passed compile and full unit tests on Ubuntu and Windows.
- PR #64 merged at `efb2fca7003c28b3065fbb4b17fe0a2584e3242a` as application version **1.0.31**. Post-merge main Python quality checks passed on Ubuntu and Windows (run `46986066508`).

---

## 38. Separate raw CDN path from local output path in Metadata ↔ Unity evidence (PR #65 merged in application 1.0.32)

- AssetBundle.path is transformed for local storage (for example, raw a/unit_100101.unity3d becomes local a/unit/assetbundle/unit_100101.unity3d), while the Unity inventory stores the original manifest-relative raw_path.
- MetadataAssetMatch.path remains the local output-relative path used by download_cdn_assets(); new MetadataAssetMatch.raw_path carries the original CDN/manifest identity.
- Candidate-to-inventory matching compares raw path, manifest name, and equal non-empty hash. It does not compare transformed local path against inventory raw path. Legacy candidate objects without raw_path retain a path fallback.
- Raw path is carried through manifest search de-duplication, evidence-link rows, and selected inspection targets. The explicit downloader still resolves the exact local path and revalidates manifest, filename, size, and hash.
- Regression tests verify separate local/raw path values, positive raw-path correlation, non-merging of different raw paths, and exact local download resolution.
- Tests use synthetic metadata/inventory observations and a temporary AssetBundle object; real indexed game-bundle acceptance was not available during this audit.
- Final PR #65 head c74478afc807023dc57c2e2745385b1e378f861a; push run 46986899058 and pull_request run 46987069269 passed compile and full unit tests on Ubuntu and Windows.
- PR #65 merged at 4ae32fa817ed1a4a97c58714c398aca763a346fc as application version 1.0.32.

---

## 39. Preserve distinct AWB subsong WAV outputs (PR #66 merged in application 1.0.33)

- vgmstream emits multiple AWB subsongs as voice;1.wav, voice;2.wav, voice;3.wav, etc. The previous converter stripped the suffix from every track, so every output targeted voice.wav and later tracks silently overwrote earlier audio.
- Skip mode previously checked only base and _1 outputs, missing partial higher tracks such as voice_2.wav.
- Track 1 now maps to voice.wav, track 2 to voice_1.wav, track 3 to voice_2.wav, and so on. Only an ASCII numeric suffix >= 1 is treated as a subsong.
- All destination paths are planned before moving outputs. Duplicate/case-insensitive destinations are rejected before any rename, preventing a partial rename batch and silent overwrite.
- Non-overwrite mode detects any semicolon, numbered, or base output before invoking vgmstream. Explicit overwrite remains required to replace existing tracks.
- Removed a duplicate identical non-empty-output filter.
- Regression tests simulate three subsongs with distinct payloads, a direct-output/subsong target collision, a later-numbered partial output in Skip mode, and preservation of the raw AWB file.
- Tests simulate vgmstream output; no real game multi-subsong AWB was available for acceptance in this audit.
- Final PR #66 head 70305c39c964fe7dd6716cadb23692b18380cf96; push run 46988593922 and pull_request run 46988718982 passed compile and full unit tests on Ubuntu and Windows.
- PR #66 merged at 6e418c36947a4747b0f2c531020600cbe291761f as application version 1.0.33.

---

## 40. Reliable GUI control-event delivery and resilient Tk polling (PR #67 merged in application 1.0.34)

### Confirmed defect

- The GUI used one bounded activity queue (maxsize 5000) for log/stage/progress updates and control signals such as done, error, and version.
- When the activity queue filled, a producer discarded its oldest event without regard to kind. A completion or error event could be lost while unrelated activity updates were still arriving.
- The Tk _drain_queue() loop scheduled its next root.after() only after processing. An exception raised by a UI event callback could escape before that line, stopping all future polling for the GUI session.

### Merged correction

- Keep high-volume log/stage/progress events in the bounded activity queue, where stale activity can be dropped.
- Route done/error/version through a separate queue.SimpleQueue so control events cannot be evicted by activity backpressure.
- Drain activity first and control events last so completion/error state wins over stale progress.
- Extract event handling into _handle_ui_event(), catch errors per event, and put root.after(60, _drain_queue) in finally so polling is restored even when a callback or widget fails.
- Drain a bounded batch per poll (80 activity, 20 control); remaining control events remain queued for the next cycle.

### Regression coverage and acceptance boundary

- A saturated activity queue cannot prevent a done control event from being enqueued.
- A final done callback is applied after stale activity and wins the final stage state.
- A callback exception is contained, logged, and still schedules the next Tk poll.
- Exact-head PR #67 push run 46990110209 and pull_request run 46990122438 passed compile and full unit tests on Ubuntu and Windows.
- PR #67 merged at c6a30067e95bb0f86e03750ae7461317ebe07c7f as application 1.0.34.
- Tests are headless. Manual Windows GUI success/failure/cancel acceptance remains outstanding; no visual acceptance is claimed.

---

## 41. Spreadsheet formula-injection hardening for translation CSV/TSV (PR #69 merged in application 1.0.36)

### Confirmed defect

- The GUI category-corpus export writes CSV and TSV through `write_translation_entries_table()` in `src/translation_export.py`.
- CSV quoting handles commas, tabs, quotes, and embedded newlines, but does not stop spreadsheet applications interpreting formula-like cells.
- Before the fix, user-controlled source text, translation, title, field path, and other scalar output fields were written without neutralizing dangerous prefixes.

### Merged correction

- Sanitize every scalar CSV/TSV field, not only source_text.
- Recognize ASCII formula markers `=`, `+`, `-`, `@`, full-width `＝`, `＋`, `－`, `＠`, and leading TAB/CR/LF/NUL/control/whitespace/BOM prefixes.
- Prefix dangerous strings with an apostrophe in spreadsheet-oriented CSV/TSV only.
- Preserve numeric Python values, ordinary Japanese text, nested `context_json`, and caller-owned dictionaries. JSON output remains unchanged.
- Keep `csv.DictWriter` quoting so embedded commas, tabs, quotes, and newlines remain inside one well-formed cell.

### Regression coverage

- ASCII and full-width formula markers after spaces, tabs, CR/LF, and BOM.
- Leading TAB/CR/LF/NUL without a following formula marker.
- Every scalar translation export field sanitized; context_json remains valid JSON.
- Negative numeric values stay unprefixed; caller-owned source dictionaries remain unchanged.
- CSV and TSV quote/separator breakout strings do not create extra columns.

### Validation and limitations

- Exact-head push run 46995580979 and pull_request run 46995780727 passed compile, GUI/assets import, and full unit tests on Ubuntu and Windows.
- PR #69 merged at 57db12563d105b95157465bf40fd6e24006f56bb as application 1.0.36.
- Apostrophe-prefix is a common mitigation, not a universal guarantee. Excel may remove escape characters during save/reopen; manual Excel/LibreOffice open/save/reopen acceptance remains recommended.
- References: OWASP WSTG CSV Injection (WSTG-INJT-20) and OWASP CSV Injection guidance.

---

## 42. Defer Unity AssetBundle payload reads until extraction (PR #70 merged in application 1.0.37)

### Confirmed performance defect

- BundleFile.__init__() eagerly cached name, path, and size.
- Name resolution for TextAsset called self.data, invoking UnityPy ObjectReader.read() and materializing the complete serialized object payload.
- Path resolution also called self.data to populate Unity container metadata.
- Wrapper creation could therefore parse supported TextAsset/image payloads before content-profile, filename, existing-output, or extraction selection. Mixed AssetBundles paid read/memory cost for objects that might never be extracted.
- AssetBundle.inspect_bundle_details() remains a separate metadata/text inventory path and still reads object metadata for classification/indexing. PR #70 only changes the extraction BundleFile lifecycle.

### Merged correction

- Remove constructor-time name/path/size caching and capture obj.container independently from full payload parsing.
- Use optional UnityPy ObjectReader.peek_name() for lightweight name resolution; fall back to lazy obj.read() when unavailable, empty, or failing.
- Read selected object payloads from process_data() only after extraction selection.
- Existing-output Skip resolves path/name and returns without reading the payload.
- If a selected object fails to read, log and skip before creating its output directory.
- Keep output path containment enforcement when the lazy path is resolved.

### Regression coverage

- Name/container path use peek metadata without full read.
- Missing/failing peek_name fallback is tested.
- BundleFile wrapper creation does not read all image payloads.
- Existing output is skipped without payload read.
- Corrupt selected object is warned/skipped without creating an empty output directory.
- Untrusted container traversal still fails when path is requested.
- Windows stale-inventory tests explicitly close the SQLite fixture connection before TemporaryDirectory cleanup; sqlite3 connection context manager alone does not close it.

### Validation and limits

- Final PR #70 head 885767d5917f82d371ee583d3eab85b29e6d2914.
- Exact-head push run 47000574484 and pull_request run 47000580783 passed compile and full unit tests on Ubuntu and Windows.
- PR #70 merged at 68a91168e4f0bd9026093a9fd2d292e07b82544d as application 1.0.37.
- No representative large live game bundle was profiled; do not claim a measured speed or memory improvement. UnityPy version coverage and manual Windows extraction/corrupt-object acceptance remain recommended.

---

## 43. CYSP animation-count, varint, and animation-table bounds (PR #71 merged in application 1.0.38)

### Evidence boundary and confirmed failure mode

- The Princess Connect-specific CYSP-to-Skel Q&A, Section 05, describes the .skel animation allocation field as one byte (0–255) and warns groups exceeding 255 can fail. The same source explicitly says behavior above 255 was not fully characterized. This is game/tool-specific evidence, not a universal Spine-format statement.
- The converter previously wrote count & 0xFF for both base and combined skeleton counts. Values above 255 silently wrapped (for example 256 became 0).
- The hand-written varint reader could leak low-level errors on truncated bytes and did not reject a continuation bit on its fifth byte or high bits outside the 32-bit range.
- After decoding a count, the converter sought to (count + 1) * 32 without checking the declared animation table offset against the actual CYSP file length. A syntactically valid count paired with truncated table data could silently append an incomplete payload.

### Merged correction

- Replace one-byte masking with a checked encoder that accepts only 0–255 and raises a contextual ValueError for negative or over-limit counts.
- Reject truncated varints, a continuation bit on byte five, decoded values outside the 32-bit range, and negative animation counts.
- Include the source CYSP filename in malformed-count diagnostics.
- Before seeking past the animation table, verify the required (count + 1) * 32 offset does not exceed the source file size; reject truncated tables instead of producing a partial skeleton.
- Preserve PR #45's already-merged per-instance default-base cache.

### Regression coverage

- Base and combined counts accept 255 and reject 256 instead of wrapping.
- Empty/truncated varints, fifth-byte continuation, 32-bit overflow, and negative decoded counts are rejected.
- Error messages include the offending CYSP filename.
- A valid count whose animation table extends beyond the file length is rejected with a source-specific error.
- Existing instance-scoped default-base cache regression remains in the same test suite.

### Validation and limits

- Final PR #71 head 996d9d36ab1c5b5474be1c7473a594b700c3a3fc.
- Exact-head push run 47001978648 and pull_request run 47002127266 passed compile and full unit tests on Ubuntu and Windows.
- PR #71 merged at bbf1d91e23269e03f0b90e9a2862c8a70a59b72f as application 1.0.38.
- The count limit is supported by the game-specific Q&A but the source itself says behavior above 255 was not fully characterized. Synthetic tests validate converter bounds; real game CYSP extraction and opening a generated .skel in the target viewer/runtime remain acceptance tests.

---

## 44. Cross-platform Windows output-path component validation (PR #72 merged in application 1.0.39)

### Confirmed portability gap

- The prior output-root containment resolver rejected traversal, absolute/drive-qualified paths, and symlink escapes, but accepted path components Windows cannot safely represent as ordinary filenames.
- Reserved DOS device names remain reserved even with extensions and when used as a directory component. Trailing spaces/periods can be normalized by Win32 and collide with other names.
- Windows-invalid punctuation/control characters and ADS colon syntax must not be accepted as ordinary output components.
- Unity objects without container metadata also use their internal name as the output leaf; that fallback needed the same validation while preserving the established parent directory.

### Merged correction

- Validate every component in untrusted manifest/container output paths.
- Reject reserved names CON/PRN/AUX/NUL, CONIN$/CONOUT$, COM/LPT 1–9, and superscript COM/LPT variants, including names with extensions.
- Reject trailing ASCII spaces/periods, Win32-invalid punctuation/control characters, and ADS colon syntax.
- Stop trimming the entire input path; reject unsafe components rather than silently rewriting their spelling.
- Validate Unity internal-name fallback when container metadata is absent; keep the parent path and explicit local-file inputs unchanged.
- Preserve PR #70 lazy BundleFile payload reads and validate the fallback leaf without forcing eager payload parsing.

### Regression coverage

- Reserved names rejected as leaf and directory components, including extensions and superscript variants.
- Trailing dot/space, invalid punctuation/control characters, and ADS colon rejected.
- Similar non-reserved names and hidden files remain valid.
- Unity without container metadata rejects a reserved internal filename and retains a safe fallback name.
- Existing absolute/drive/traversal/symlink and lazy BundleFile path checks remain.

### Validation and limits

- Final PR #72 head 98ad9bba3d7b67d9f5330f310c6f5d8564958760.
- Exact-head push run 47003132769 and pull_request run 47003356331 passed compile and full unit tests on Ubuntu and Windows.
- PR #72 merged at 9ca4209f38c3e69857e351327f4284a9858d3613 as application 1.0.39.
- A separate human-facing Windows GUI/CLI acceptance run with real game paths was not performed; deterministic path rules were covered on the Windows CI runner.

---

## 45. Reject truncated positive Story argument payloads and preserve original bytes (PR #73 merged in application 1.0.40)

### Confirmed parser defect

- In `src/story_deserializer.py::deserialize_story_raw()`, a positive argument length extending beyond remaining input was treated like the existing non-positive terminator.
- The parser could append an incomplete raw command and return previously parsed commands as a seemingly valid payload, allowing extraction to write incomplete JSON.
- `BundleFile._extract_text()` already preserves original Story bytes in a `.raw` file when deserialization raises. The silent break prevented that recovery path from activating.

### Merged correction

- Preserve the existing `length <= 0` terminator behavior.
- Raise a contextual `ValueError` when a positive declared length exceeds remaining bytes, including command ID, byte offset, declared length, and remaining bytes.
- Route the error into the existing `.raw` preservation fallback instead of writing partial JSON.

### Regression coverage and evidence boundary

- Synthetic PRINT payloads with positive truncated lengths raise through both `deserialize_story_raw()` and `deserialize_story()`.
- Complete argument followed by the existing zero-length terminator remains valid.
- BundleFile integration verifies original bytes are written to `.raw` and no JSON is produced.
- No real game Story binary was available for this audit. Zero-argument semantics, every command layout, speaker/TAG grouping, print concatenation, and real output correctness remain unverified.

### Validation

- Final PR #73 head: `b1e104b021f1776f49a4534699d84cbf3ccd2aa5`.
- Exact-head push run `47004875783` and pull_request run `47005121299` passed compile and full unit tests on Ubuntu and Windows.
- PR #73 merged at `693b09f769f08ca3d63f4e25997dbf96fd4da3f5` as application version **1.0.40**.

---

## 46. Runtime configuration type safety and Unity image-format path validation (PR #74 merged in application 1.0.41)

### Confirmed defects

- Runtime settings assumed decoded JSON was an object and mostly trusted field types. Malformed roots/values could crash downstream settings/path handling or reset unrelated preferences.
- Tool/output path resolvers called string methods directly, so non-string API/config values could raise.
- CLI and persisted settings only prepended a leading dot to image formats. Traversal-like values could survive non-GUI paths.
- BundleFile.extention appended the configured suffix directly to the object name and was the final output-name boundary.

### Merged correction

- Add shared normalize_image_format() with strict canonical allowlist .png, .webp, and .jpg.
- Reuse it in settings load/save, CLI, GUI Settings, and final BundleFile extension handling.
- Sanitize JSON root and string/boolean/integer/version fields independently. Preserve unrelated valid preferences if one field is malformed.
- Reject unsupported image formats before saving. For legacy config, default only invalid image_format to PNG.
- Guard output/tool resolvers against non-string values and invalid download-mode types.
- Keep the previous valid CLI image format when an unsupported value is entered.

### Regression coverage

- Non-object JSON roots, malformed field types, invalid legacy image format, save rejection, and supported/unsupported suffixes.
- BundleFile rejects unsafe image suffixes at the final output-path boundary.
- The CLI prompt now lists PNG, WebP, and JPG.

### Validation and limits

- Final PR #74 head 02bd1826f1516e43e18f67b4f144bad5c7fbe95c.
- Exact-head push run 47012121585 and pull_request run 47012166432 passed compile and full unit tests on Ubuntu and Windows.
- PR #74 merged at e4377366c460db96b152eafef42e6933f7f9417e as application version 1.0.41.
- Synthetic tests and CI do not replace manual GUI/CLI conversion acceptance with real PNG, WebP, and JPG assets.

---

## 47. Cross-process download temporary-file isolation and HTTP retry classification (PR #75 merged; application 1.0.42)

### Confirmed defects in main

- Downloader temporary-file names were based on destination.name + threading.get_ident(). Thread identifiers are not globally unique across processes; independent app processes targeting the same destination could open, truncate, replace, or unlink the same .part file.
- Retry logic caught every exception and retried it. Permanent HTTP client errors such as 400, 401, 403, 404, 405, 410, and 413 therefore incurred repeated requests and backoff despite the request being invalid or forbidden.

### Merged correction

- Create a short per-download temporary file in the destination directory using tempfile.mkstemp(), whose exclusive creation avoids name collisions across threads/processes.
- Keep the temporary file on the same filesystem as the destination so os.replace() remains atomic.
- Clean up the temporary file on success, retry, cancellation, permanent HTTP failure, and BaseException cleanup.
- Classify HTTP 4xx: only 408, 425, and 429 are retryable; other 4xx responses fail immediately. Network errors, integrity/truncation failures, and server-side HTTP errors retain bounded exponential retry behavior.
- Keep expected-size and content-MD5 validation before replacing the destination.

### Regression coverage

- Two temporary files for the same destination are distinct and exclusively created.
- A permanent HTTP 404 is attempted once even when max_retries is greater than zero.
- HTTP 429 is retried and can succeed on a later attempt.
- Retry classification explicitly keeps 408/425/429 retryable and rejects representative permanent 4xx statuses.
- Existing thread-local Session, expected-size, content-MD5, cache integrity, and cancellation tests remain.

### Validation boundary

- Fresh branch fix/downloader-temp-isolation-retry-policy is based on main e4377366c460db96b152eafef42e6933f7f9417e (application 1.0.41).
- Merged to main as application version 1.0.42 at `b2074c28e3e6b2dd85fb3577def5f00ca523faeb`. Both exact-main Ubuntu and Windows push validation runs passed (workflow runs 47014942095 and 47014131761).
- This does not add an absolute cap for responses with no trusted positive declared size; measure legitimate AssetBundle/Master DB sizes before choosing such a policy.

## PR #75 — downloader temporary-file isolation and HTTP retry classification

- **Merged:** 2026-12-03 into `main`.
- **Application version:** 1.0.42.
- **Merge commit:** `b2074c28e3e6b2dd85fb3577def5f00ca523faeb`.
- **PR:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/75
- **Exact-main validation:** push workflows 47014942095 and 47014131761 completed successfully; both Ubuntu and Windows jobs passed.
