# Delta Update, Presets, and GUI Workflows

### 18.2 Delta engine design and current implementation

New module: `src/delta_update.py`.

- Manifest targets are materialized from Asset, Sound, and Movie manifests with typed identity: manifest kind + manifest name + CDN path. Filename alone is not identity.
- CDN comparison uses additions/removals and content hash/expected-size changes. Same-size content with a changed hash is a change; same hash with a changed size is also a change.
- The local state file is `.kyouka_delta_state.json` under the configured output directory. It stores the prior manifest snapshot, Master DB row hashes/typed identifiers, pending targets, unresolved Master DB IDs, a bounded recent-change history, and pending translation rows.
- Master DB snapshots cover the curated translation/Unit/Event table list in `MASTER_TRANSLATION_FIELDS`. Each row is hashed without storing full Japanese source text in the state file. Translation text is fetched from the current validated DB only when exporting.
- Per-table snapshot scanning is capped at 250,000 rows. If the cap is reached, the affected table is disclosed as truncated and is excluded from claims of complete row-delta comparison. This is a deliberate safety bound, not proof that no rows beyond the sample changed.
- First run without a previous manifest or DB backup establishes a baseline. It must not claim all existing files/rows are newly added. The GUI explicitly explains when a previous CDN or Master DB baseline is unavailable.
- Candidate Unit/Event classification uses typed identifier columns from the current DB catalogue plus retained recent changed IDs. Numeric tokens in asset names/paths are candidate evidence only; they are not semantic proof. IDs from skill/action/navigation-comment tables are not automatically treated as Unit/Event IDs.
- Historical changed IDs are retained with a 5,000-record bound so a related CDN asset appearing in a later TruthVersion can still be recognized. Current DB IDs override older retained IDs for the same stable table/row key.
- Unmatched changed Unit/Event DB IDs remain in the persistent pending DB-ID queue until an appropriate CDN candidate is found; this queue is not arbitrarily truncated, so a large game update does not silently discard identifiers. Translation rows use a separate queue and are not discarded merely because the CDN association is unknown.
- Pending targets survive unselected scopes, cancelled/failed downloads, and failed conversion/indexing stages. A successful confirmed action resolves the selected target queue. Re-run behavior and per-target partial success still require CI/GUI workflow review..
- Delta's one-click action checks/updates the Master DB through `DatabaseUpdater`, loads the live CDN manifests, builds a plan, exports changed Master DB translation entries, displays counts/estimated bytes/evidence caveats, and asks for confirmation before downloading.
- The translation output is `translation/master_db_delta_<TruthVersion>.json`. Existing entries are merged by a stable source-location `entry_id` (table + record key + field path, excluding mutable source text); source text changes preserve the previous source and set `translation_review_required=true`. Existing translator text is preserved rather than overwritten by the exporter's default empty translation field. A failed/unreadable export is not treated as successful queue resolution.
- New/changed CDN targets are refreshed using `DownloadMode.REDOWNLOAD`; Master-DB-only candidate targets use size-aware `DownloadMode.SKIP` so unchanged local files can be reused.
- The automatic Delta conversion profile is translation-oriented: TextAsset/story extraction on, image/Spine/audio/video conversion off. Optional audio/video inclusion means raw download only.

---

### 18.4 User-recorded presets

New module: `src/preset_store.py`.

- User recipes are stored in `user_presets.json` through the existing runtime-state path helper.
- Maximum 100 recipes; names are 1–60 characters; filter expressions are validated and bounded to 512 characters.
- Ordinary recipes retain Manifest Filter, AssetBundle Filter, File Filter, Except, literal mode, content profile, strict-unindexed behavior, existing-file mode, master conversion switch, and each per-type conversion switch.
- Delta recipes retain `preset_kind=delta`, `delta_scope=all|event|unit`, and `delta_include_media`.
- Save/reload/delete operations have unit tests. Deleting a recipe must not alter active filter fields or built-in presets.
- Delta is the first row in the preset tree. Built-in quick shortcuts use the verify → exact preview → confirmation flow. Delta uses the live CDN/Master DB comparison → scope → translation export → review/confirmation flow.
- The preset tooltip now resolves against the combined `_preset_entries` list, not the built-in `PRESETS` array. This matters because Delta is first and user recipes are interleaved in the visible list.

---

### 18.5 GUI tooltips and beginner guidance

- The GUI installs delayed hover tooltips recursively for buttons, checkboxes, radio buttons, entries, spinboxes, comboboxes, scales, tree views, notebooks, clickable labels, scrollbars, listboxes, and text widgets.
- Common high-impact controls have specific explanations; other controls receive a contextual fallback based on their widget type and containing LabelFrame.
- Notebook tab tooltips explain each workspace and nested Download section.
- Delta, saved Delta recipes, saved download recipes, and built-in quick presets have distinct preset-row explanations.
- F1 / Help → Quick Guide provides the longer workflow guide.
- Tk Menu command rows are not child widgets and were not covered by the initial recursive installer. PR #27 later added Help-menu command hover guidance; see Section 19. Continue to audit newly added menus and dynamically created dialogs rather than assuming future controls are automatically covered.

---

### 18.6 Multi-core worker policy

- Download concurrency and conversion/parsing concurrency are separate settings and resource pools.
- Download threads have an application cap of 12 (network I/O bound).
- Conversion/parse workers use separate Python processes for CPU-heavy Unity parsing/conversion.
- `available_cpu_count()` prefers `os.process_cpu_count()` when available, then OS affinity (including Windows process affinity via `GetProcessAffinityMask`), then `os.cpu_count()`.
- The default conversion count is CPU-aware: use all available CPUs for 1–2 CPU environments, otherwise reserve one CPU for desktop responsiveness, with a minimum of one and a maximum of **8**.
- `MAX_CONVERSION_WORKERS = 8` is an application safety cap, not a hardware limitation and not proof that only eight cores can be used. On a 16/24/32-core machine the application still caps conversion/parse processes at 8 until a measured stress-test justifies changing it.
- Settings migration upgrades the old hard-coded default of 2 to the CPU-aware default, but preserves a custom legacy worker count. Existing explicit settings are clamped to available CPU affinity and the app safety cap.
- Do not increase 8 based on core count alone. Measure peak RSS, throughput, UI responsiveness, cancellation latency, and UnityPy stability on representative bundles at 1/2/4/8 processes first.
- Tests cover CPU fallback, CPU-aware migration, preservation of a custom legacy count, and clamping to affinity/safety cap. CI must confirm Windows behavior of the affinity API and multiprocessing.