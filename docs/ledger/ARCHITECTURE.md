# Architecture and Module Map

## Project purpose and operating model

Kyouka Asset Explorer joins three distinct data domains:

1. **Game CDN:** versioned manifests describe downloadable Unity bundles, sound files, and movie files.
2. **Deobfuscated Master DB:** a SQLite database stores game metadata, IDs, names, descriptions, dialogue, skill/action relationships, story information, and resource-reference columns.
3. **Local Unity AssetBundles:** downloaded or supplied .unity3d files contain serialized Unity objects such as TextAssets, MonoBehaviours, ScriptableObjects, textures, sprites, story payloads, and other game resources.

The application helps users discover/download selected resources, inspect local bundle contents, convert supported assets, search/export Japanese text, and investigate relationships between Master DB records and Unity objects.

**Critical separation:** Master DB text and Unity serialized text are two independently sourced corpora. Their translation exports remain separate. A numeric ID or matching string is evidence to investigate, not an automatic declaration of ownership.

### Design principles

- Prefer live manifest evidence over guessed preset strings.
- Preserve original CDN names and paths separately from local storage paths.
- Keep network download, Unity parsing, and conversion as distinct stages.
- Keep the GUI responsive with background workers and a Tkinter UI queue.
- Access Master DB read-only.
- Validate a new Master DB before replacing the active database.
- Preserve provenance: source table/record/field, manifest/path/hash, Unity Path ID, object type/name/container, script metadata, and serialized field path.
- Label weak evidence honestly. Do not infer semantic ownership from matching numbers, filenames, or common text.
- Keep converter availability separate from raw-download success.
- Bound broad searches and recursive parsing.

---

## Application entry points and runtime

### Launchers

- **priconne_asset_extractor.py** is the primary dispatcher. No arguments launches the GUI; --cli selects the interactive terminal; non-interactive arguments are passed to src.cli.
- **kyouka_asset_explorer.py** is the branded launcher importing the primary main function.
- **pae_gui.py** and **example.py** preserve older compatibility entry points/APIs.
- **run_gui.bat**, **run_cli.bat**, and **run_gui.sh** provide convenience launchers.

### Dependencies

requirements.txt currently lists requests, UnityPy, and Pillow.

- UnityPy is required to inspect/parse Unity AssetBundles. Raw CDN downloads remain available when UnityPy is unavailable.
- Pillow supports splash artwork and image handling.
- vgmstream is an optional external audio converter.
- UsmToolkit is an optional external video converter.

Raw .awb/.usm downloads do not require conversion tools. Converter errors must not be reported as if the original raw download failed.

### Runtime settings

**src/config.py** defines:
- ManifestType for asset, movie, and sound manifest URL patterns.
- AssetType for asset-bundle, movie, and sound download roots.
- BundleType for supported Unity object categories.
- PricoHost for the JP host and an EN host entry that is not implemented as a complete pipeline.
- DownloadMode: skip, skip_any, redownload.
- Config and RuntimeSettings.

RuntimeSettings includes:
- download behavior and output directory;
- conversion enablement and per-type toggles;
- asset_content_profile and strict cached-only content-index behavior;
- separate download and conversion worker counts;
- connect/read timeouts, retries, and converter timeout;
- optional pinned TruthVersion;
- optional vgmstream and UsmToolkit paths.

Settings persist in kyouka_config.json. Legacy config names and older working-directory state files have migration handling. Relative output paths resolve against the application root rather than the launcher's current working directory.

**Configuration sanitization and image-format boundary:** `RuntimeSettings.load()` validates decoded JSON roots and individual field types independently so one malformed field does not discard unrelated valid preferences. `normalize_image_format()` enforces the canonical allowlist (`.png`, `.webp`, `.jpg`) across settings load/save, CLI configuration, GUI Settings, and `BundleFile` output naming; unsupported or traversal-like suffixes are rejected before writing config or output paths.

### Version concepts

Do not confuse these version values:

- **Application version:** this release line uses 1.0.x. Every accepted merge increments the patch number by exactly one. The live version is authoritative in `src/__init__.py` and synchronized with `README.md` and the `LEDGER.md` revision preamble; TruthVersion is a separate game-content integer.
- **TruthVersion:** the game's CDN content version, a separate integer used to select the correct manifest set and bundle identity. It may be auto-detected or pinned in settings.

The TruthVersion cache is stored per host in versions.json. The JP finder (`src/version_finder.py`) probes the CDN with one `requests.Session` per worker thread (closing every created session after the pool exits) and has a fallback JSON endpoint. The GUI uses the latest result when no explicit version is pinned. Cache reads accept only a JSON object of positive integer versions; malformed roots/entries are ignored, and updates are lock-protected and atomically replaced.

Version cache value validation: `versions.json` accepts only positive JSON integers or legacy digit-only strings. Boolean, decimal, null, and other malformed values are ignored; never coerce a float to an integer because that can silently select a different CDN snapshot while offline.

### Splash lifecycle

The GUI creates a hidden Tk root and a Kyouka splash Toplevel. It waits for startup TruthVersion readiness before showing the main window. The maximum wait is 12 seconds. If TruthVersion becomes ready first, the splash displays the ready version and closes. If startup reaches the timeout, the GUI opens and the version check continues in the background. A cached version may be used when the version service is unavailable.

Files:
- **assets/splash.py** — KyoukaSplashScreen and artwork discovery.
- **src/gui.py** — startup readiness state, timeout, and launch_gui orchestration.

Splash artwork convention: assets/Splash_1.jpg, Splash_2.jpg, and so on. assets/README.md documents image dimensions and support artwork.

---

## High-level architecture and source map

| Area | Main files | Responsibility |
| :--- | :--- | :--- |
| Launchers | priconne_asset_extractor.py, kyouka_asset_explorer.py, pae_gui.py | Dispatch GUI/CLI and preserve compatibility. |
| GUI | src/gui.py | Tkinter tabs, controls, previews, result tables, queues, dialogs, background callbacks. |
| CLI | src/cli.py | Interactive/non-interactive downloads, previews, presets, manifests, glossary, Spine builder, retries, local Parser Validation Lab, and headless `--update-master-db` JSON/check/force operations. |
| Pipeline orchestration | src/dataminer.py | Coordinate CDN discovery, downloads, retries, extraction, indexing, and metadata cross-checks. |
| Settings | src/config.py | Host/manifest enums, dependency detection, persistent settings, path migration, image-format allowlist. |
| Path safety | src/path_safety.py | Output-root containment, cross-platform Windows path-component validation, and RFC 8089 SQLite file URI normalization via `build_sqlite_file_uri` for Windows extended-length paths. |
| TruthVersion | src/version_finder.py | CDN version probing, fallback endpoint, per-host cache. |
| Database update | src/db_updater.py | Return detailed Master DB update results; fetch, validate, adopt, and atomically activate databases under a bounded cross-process lock. |
| SQLite access | src/mdb.py | Read-only SQLite wrapper, thread-safe query access, batched iteration. |
| Metadata schema/search | src/metadata_catalog.py | Table groups, schema inspection, Japanese field discovery, audit, search, skill resolver, Unit browser. |
| CDN metadata search | src/metadata_asset_links.py | Typed IDs, DB-derived search plans, manifest scoping, provenance-rich matches. |
| DB/Unity correlation | src/metadata_unity_links.py | Source Japanese strings, exact text links, typed internal ID evidence, CDN cross-evidence, inspection target validation. |
| Delta Update | src/delta_update.py | Compare CDN manifest snapshots and curated Master DB rows, persist pending delta state, and export changed DB translation entries. |
| Manifest abstraction | src/manifests/* | Parse/download asset, sound, and movie manifests. |
| File abstractions | src/abc/*, src/files/*, src/protocols.py | Common path/download/extract interfaces and typed file containers. |
| HTTP | src/downloader.py | Requests sessions, retry policy, streaming, atomic replacement, size checks, cancellation. |
| Unity loading | src/asset_bundle.py | UnityPy loading, object classification, content inspection, metadata extraction. |
| Parser Validation Lab | src/parser_lab.py | Read-only local sample identity/integrity checks, bounded UnityPy stage diagnostics, Japanese text samples, and JSON reporting; CDB remains unsupported. |
| Unity text parsing | src/unity_text.py | Bounded TypeTree recursion, TextAsset decoding, JSON flattening, MonoScript metadata. |
| Unity index | src/asset_inventory.py | Separate SQLite index for bundle/object/serialized-text provenance. |
| Content profiles | src/bundle_content_index.py | Bundle content classification and JSON cache. |
| Presets | src/preset_resolver.py, src/preset_store.py | Resolve target presets against live manifest entries and persist bounded user download/Delta recipes. |
| Translation | src/translation_export.py, src/master_db_translation.py | Japanese detection, stable entry IDs, provenance/context, category-scoped streaming, and typed DB relationship enrichment. |
| Story payload | src/story_deserializer.py | Decode binary story command streams. |
| Spine | src/cysp2skel.py | Build skeleton buffers/files from CYSP data and Master DB mappings. |
| Glossary & Aliases | src/glossary.py, src/alias_catalog.py, src/intent_resolver.py, src/ui/glossary_aliases_panel.py, config/aliases.json, config/event_aliases.json | Explain CDN prefixes/codenames, decode Unit/Story IDs, resolve Romaji/character/event aliases (`IntentResolver` wraps `AliasCatalog` for Explorer and Glossary), and inspect Search Aliases with provenance. |
| CDN Explorer | src/cdn_explorer_tree.py, src/ui/explorer_tab.py, src/ui/explorer_icons.py | Headless virtual 3-root CDN folder model, AND-intersected Who x What filtering, 2-pane Tkinter Explorer UI with chip toolbar, and `G-07`-isolated Download handoff. |
| Branding | assets/* | Icon, splash, and creator-support artwork/dialog. |
