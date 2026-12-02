# Kyouka Asset Explorer

**Version 1.0.21 (PR #40 release candidate)** · A Windows/Linux/macOS desktop and command-line toolkit for discovering, downloading, inspecting, extracting, and converting Princess Connect! Re:Dive assets.

Kyouka connects live CDN manifests, a deobfuscated Master DB, and local Unity AssetBundle inspection in one workflow. Its goal is to make game assets and their source metadata easier to find, understand, archive, translate, and reverse-engineer.

This is an independent community project. It is not affiliated with, endorsed by, or supported by Cygames.

## Start

Requirements: Python 3.12 recommended, packages in requirements.txt, and UnityPy for Unity AssetBundle inspection.

Windows: run run_gui.bat for the desktop app or run_cli.bat for the interactive terminal.

Linux/macOS: run run_gui.sh.

Manual launch:
- Install: python -m pip install -r requirements.txt
- GUI: python kyouka_asset_explorer.py
- Interactive CLI: python kyouka_asset_explorer.py --cli
- CLI help: python kyouka_asset_explorer.py --help

Raw downloads remain available when UnityPy is absent. Reading or extracting Unity AssetBundles requires UnityPy. Audio/video conversion also requires the relevant external converters.

## Validate a local sample

Use the read-only Parser Validation Lab to record sample identity, optionally check manifest size/content MD5, and inspect Unity files in bounded stages:

```bash
python kyouka_asset_explorer.py --validate-sample path/to/sample.unity3d
python kyouka_asset_explorer.py --validate-sample path/to/sample.unity3d --expected-size 123456 --expected-md5 0123456789abcdef0123456789abcdef --report-json reports/sample.json
python kyouka_asset_explorer.py --validate-sample path/to/sample.unity3d --max-objects 50000 --max-text-samples 10
```

The MD5 argument is the full manifest content digest (field 2), not the CDN pool URL token (field 3). The tool records byte size, MD5, SHA-256, application/UnityPy versions, Unity object counts, supported payload-read results, and bounded Japanese text samples. It never modifies or downloads the input sample. CDB and signature-companion files are identified but remain unsupported; no decryption, signature, or rebuild capability is implied. UnityPy's public load path does not expose block decompression as a separate diagnostic stage, so the report states that boundary explicitly.

## What it does

- **CDN discovery:** detects or pins a TruthVersion, loads asset/audio/video manifests, searches entries, and previews the exact files that match.
- **Safe downloads:** supports skip, skip-any, and redownload modes; cancellable retries, timeouts, bounded parallel scheduling, atomic replacement, and AssetBundle manifest size + full MD5 verification. Normal Skip also validates cached bundle bytes; Skip Any deliberately skips non-empty files without rechecking their integrity.
- **Explicit target workflow:** Double-click an ordinary Quick Target Preset to verify live manifest matches and apply its filters only. Review the resolved file list with Preview Targets, then start it with Start Download. Delta Update is different: it compares CDN manifest additions/hash/size changes with Master DB record changes, offers All/Event/Unit scope, and has its own Run Delta Update action with review and confirmation. User-saved presets restore the saved download recipe or Delta scope.
- **Content-aware Unity selection:** distinguishes bundle containers from the objects inside them. Profiles can select text/story, images, Spine, or other supported content; object filters do not reduce the number of .unity3d files downloaded.
- **Local extraction/conversion:** inspects and extracts Unity TextAssets, readable TypeTrees, images, and Spine-related assets; audio/video conversion is optional.
- **Parser Validation Lab:** runs read-only, bounded local-sample diagnostics from the CLI, records manifest integrity and sample hashes, tracks UnityPy stages/object types, and exports a JSON report. CDB remains explicitly unsupported pending a verified reader.
- **Master DB Explorer:** searches schema-aware metadata, discovers Japanese-bearing columns, browses stories/comments/skills/monsters, and exports translation-ready records with source provenance. The third-party Master DB is not bundled or tracked in this repository; choose Robo Ninon or a custom direct HTTPS database provider in Settings. Metadata tools stay disabled until a valid local database is installed.
- **Unit browser:** loads Unit names and IDs from the active Master DB, then browses records linked to a selected Unit. Its choices are rebuilt after a Master DB update; IDs are not hard-coded.
- **Unity inventory:** indexes local bundles, Unity object names, containers, Path IDs, script metadata, and Japanese text fields in a separate SQLite inventory.
- **DB ↔ Unity evidence:** compares exact Japanese strings and typed IDs with indexed Unity objects, then relates those observations to CDN manifest candidates. The report preserves evidence levels and does not claim semantic ownership from matching numbers alone.
- **Failure recovery:** stores download and conversion failures as distinct retry tasks, retries each through its correct stage, reuses a validated local raw file for conversion-only retries, preserves the original filter/profile, and keeps unrelated unresolved failures until they are actually fixed or cleared by the user.
- **Compact GUI:** TruthVersion and plugin/DB indicators are in the header; task progress remains in a fixed footer. Download has one workspace with Preview as a peer tab. The activity log opens automatically for download, parsing, and conversion tasks. Active tasks lock state-changing controls while keeping Cancel and Save Log available.
- **Beginner guidance:** hover tooltips explain the main actions and controls throughout the GUI; F1 / Help → Quick Guide provides the longer workflow guide.
- **Multi-core conversion:** CPU-aware defaults use available process affinity and reserve capacity for the desktop where possible. Conversion/parse processes are separate from download threads and have an application safety ceiling of 8 processes (not an eight-core hardware limit).
- **Spine builder, glossary, and retry tools:** decodes asset/Unit/Story identifiers, explains common CDN paths, builds .skel files from dependencies, and retries failed downloads and conversions without losing unrelated pending failures.

## Download filters

| Filter | Purpose |
| :--- | :--- |
| CDN Path | Selects the original CDN root: a/ Unity AssetBundles, v/ character voices, b/ background music, s/ sound effects, or m/ videos. The GUI also offers a combined audio selection (v/ + b/ + s/) for the complete soundmanifest. The final * option includes every root. |
| Manifest Filter | Chooses which CDN manifest indexes are searched. |
| AssetBundle Filter | Chooses .unity3d bundles before download. |
| File Filter | For Unity bundles, filters objects after the bundle is downloaded. For sound/movie manifests, filters .awb/.usm files before download. |
| Except | Skips downloadable filenames containing any listed term. |

CDN Path is a pre-download filter over each entry's original manifest path, not its local output folder. Manifest → Download chooses the appropriate root set automatically; Inspect Manifest shows the original CDN path separately from the local output path. Use * to include every CDN root; the matching filters remain independent. The Delta Review and Inspect Manifest tables search and paginate large result sets rather than rendering every row at once.

The distinction matters: a .unity3d file is only a container. Its extension does not reveal whether it contains dialogue, labels, textures, or Spine data.

For AssetBundle manifests, the full content MD5 and CDN pool URL token are separate values. Kyouka keeps both: the pool token constructs the CDN URL, while the full MD5 verifies downloaded bytes and cached files in normal Skip mode. Skip Any is an explicit speed-first override and does not verify an existing non-empty file.

Downloaded AssetBundles retain the original CDN filename. A CDN path such as a/storydata_0000011.unity3d is stored in the local category layout under a/storydata/assetbundle/storydata_0000011.unity3d. The prefix remains part of the filename.

## Master DB and translation data

The local Master DB is validated before it is activated. The updater checks SQLite integrity, expected schema coverage, and core metadata requirements before replacing the active database. Cached read-only handles are closed before the update so the database can be atomically replaced on Windows. A failed or incomplete update must not silently replace a working database.

Important source families include:
- Homescreen dialogue: unit_comments.
- Unit skills: unit_skill_data → skill_data → skill_action, with level replacements in unit_skill_data_rf.
- Guildhouse chirps: room_unit_comments (or its singular alias).
- Monster descriptions: unit_enemy_data.comment and enemy_comment_override.comment.
- Stories: story_detail, event_story_detail, seven_story_data, dear_story_detail, and tower_story_detail.

A Japanese translation export from master.db is separate from the export of Japanese strings found in local Unity bundles. The application does not silently merge those corpora. Category Corpus Export streams every Japanese-bearing cell from the selected metadata category without the 250-row search-result limit. Export as JSON, Excel-friendly UTF-8 CSV, or TSV; spreadsheet exports preserve Japanese text, stable entry IDs, source provenance, and nested relationship context (as context_json). Skill exports include verified Unit/slot/action links; monster override entries include exact enemy_parameter matches when present. The Specific Unit view continues to export from its selected search results.

## Metadata Explorer

Choose a category and search by ID, Japanese text, or English text. Leaving the query blank now offers a confirmation to browse the first 250 results from that category; use a search term to narrow large categories.

The **Specific Unit (ID)** category is populated from the active unit_data table and displays available names alongside their Unit IDs. It browses records through known DB relationships, including Unit comments, profiles, Guildhouse, backgrounds, skill slots/actions, and supported character-story/My Page links. When the Master DB changes, the Unit list is refreshed and the previous selection is retained only when that Unit ID still exists.

The splash screen uses a compact Misora-style footer with PriconneRe:TL / Cornelia branding and waits for TruthVersion readiness before showing the main window (up to a 12-second timeout; a cached version can be used when available). UnityPy is lazy-loaded and launchers use fast module-spec checks so the splash appears immediately.

## Technical reference for AI and reverse engineering

**AI_INDEX.md** is the single entry point for AI context. It routes agents to the right document without forcing them to load every project file.

- `PROJECT_BRIEF.md` — user intent, asset-swap priority, target workflow, and scope boundaries.
- `IMPLEMENTATION_STATUS.md` — concise matrix of implemented, partial, planned, and absent capabilities.
- `RESEARCH_NOTES.md` — sample findings, DB/CDN/Unity evidence, historical leads, and unresolved questions.
- `ROADMAP.md` — prioritized next steps and exit criteria.
- `LEDGER.md` — detailed engineering map, APIs, schema relationships, test coverage, limitations, and historical PR index.

AI agents must read `AGENTS.md` and `AI_INDEX.md` first, then consult only the task-relevant documents and ledger sections. The ledger must be consulted before code changes, but the entire file and every closed PR must not be loaded by default. Use `AI_BOOTSTRAP.md` only when the AI client does not automatically load repository instructions.

## Development and versioning

The GitHub Actions quality workflow runs on Windows and Ubuntu with Python 3.12. It installs dependencies, verifies UnityPy, compiles the application, imports the GUI/assets, and runs the unit-test suite. Check the status of the current commit separately rather than treating an earlier CI pass as proof for later revisions.

Project versions follow 1.0.x. Every accepted merge that changes shipped application behavior increments the patch number by one; documentation-only or research-only maintenance does not create an application release. The version in this README header is the human-facing release indicator. PR #35 adds the read-only Parser Validation Lab for local Unity samples, with bounded stage diagnostics and JSON reporting; real-file acceptance remains open. PR #33 adds AssetBundle manifest MD5 verification while preserving the CDN pool token and the explicit Skip Any behavior. PR #32 improved splash branding, CLI/launcher version parity, and startup; PR #28 added streaming CSV/TSV formats to the Master DB corpus exporter; PR #27 added Help-menu command tooltips; PR #26 introduced Delta Update, reusable download/Delta recipes, CPU-aware conversion workers, and contextual GUI tooltips. Generic asset replacement/repacking is not currently implemented in Kyouka. The game CDN TruthVersion is separate from the application's semantic version.

## License

The repository source is distributed under the MIT License; see LICENSE. Game files, third-party artwork, and external converter tools may have separate ownership and licensing. Only redistribute material you are authorized to share.
