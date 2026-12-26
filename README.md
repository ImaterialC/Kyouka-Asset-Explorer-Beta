## AI Code Audit — Start Here (ai-code-slices/00_MAP.md)
**STOP before reading large source files or scanning the full tree.** Pre-built symbol jump-maps and byte-exact slices for this repository are indexed in [`ai-code-slices/00_MAP.md`](ai-code-slices/00_MAP.md).

- **Step 1:** Open [`ai-code-slices/00_MAP.md`](ai-code-slices/00_MAP.md) first for the file inventory, split monolith folders, and unsplit symbol index.
- **Chat / MCP / Bounded-fetch AI:** Follow `00_MAP.md` → `<folder>/index.md` → read ONLY the targeted `.txt` slices (2 hops max; do not fetch monoliths whole).
- **Shell / Local-clone AI:** Use `<folder>/index.md` and the unsplit symbol index as your symbol-to-`Orig Lines` jump table, then read exact line ranges from canonical files (skip `.txt` mirrors and exclude `ai-code-slices/` from grep).
- **Audit rules:** Always cite **original repository line numbers** (`Orig Lines`), never slice-local line `1`. Canonical source files are authoritative; inspect `docs/` and `tests/` directly when relevant.

# Kyouka Asset Explorer

**Version 1.0.146** · A desktop and command-line toolkit for discovering, downloading, inspecting, and extracting Princess Connect! Re:Dive assets.

Kyouka brings CDN manifests, Master DB metadata, and local Unity AssetBundle inspection into one workflow. It helps you find the files behind game content and examine them locally.

This is an independent community project. It is not affiliated with, endorsed by, or supported by Cygames.

## Get started

**Requirements:** Python 3.12 recommended. Install the packages listed in `requirements.txt`.

- **Windows desktop app:** run `run_gui.bat`.
- **Windows terminal:** run `run_cli.bat`.
- **Linux / macOS:** run `run_gui.sh`.
- **Manual install:** `python -m pip install -r requirements.txt`
- **Manual GUI launch:** `python kyouka_asset_explorer.py`
- **Manual CLI launch:** `python kyouka_asset_explorer.py --cli`
- **CLI help:** `python kyouka_asset_explorer.py --help`

The main window opens while Kyouka checks the latest TruthVersion. You can use a cached version during the check. Double-click the TruthVersion in the header to retry, or pin a version in Settings.

## Typical workflow

1. Choose **Browse in Explorer…** on Download to find a character or event. Check files or folders and select **Send to Download**. Send more files to add them to the same queue.
2. Review **Preview Queue** and select **Download Queue (N)** when ready. **Clear Queue** removes the selection and leaves downloaded files in place.
3. For bulk filters, select a standard **Quick Target Preset** and choose **Apply Preset**, or double-click it. Check **Active Target**, adjust **Advanced Filters** if needed, then use **Preview Targets** and **Start Download**. Choose **Use Queue (N)** to return to a paused queue.
4. Inspect local Unity bundles and extract supported content.
5. Use Master DB Explorer and Unity inventory to research metadata and local asset evidence.

**Keep original files** by leaving **Delete raw file after conversion** unchecked. For a standard filter download, you can check it once to remove newly downloaded originals after successful conversion. It resets for the next run. Download Queue, Delta, CDB, retries and Local Converter always leave this option off.

**Total** tracks the batch. **DL** follows one active file and shows how many others are transferring. **Total Size** counts newly downloaded bytes, including originals removed after conversion. Red ⚠️ tips explain risky actions.

For guided help inside the application, press **F1** or open **Help → Quick Guide**.

Use **Delta Update** to compare changes between CDN manifest versions and the available Master DB state.

## Kyouka's place in the translation workflow

Kyouka is the **datamining stage**: after a game/CDN update, identify new or changed resources, preview and selectively download them, inspect/index them, and retain the original raw files. Text downloads stay raw by default. Supported parsers can also emit readable text or JSON. Other resource types may be converted when supported. Parsers and converters write derivatives separately from the raw source.

The downstream responsibilities are separate:

1. [Misora-Editor](https://github.com/ImaterialC/Misora-Editor) is the dedicated Story editor. Kyouka discovers/acquires the current storydata resources; Misora handles subsequent Story editing.
2. [PriconneRe-TL](https://github.com/ImaterialC/PriconneRe-TL) is the downstream translator/runtime project using BepInEx and XUnity.AutoTranslator. The user's asset-swap plugin operates in that environment, where prepared assets are integrated for game use.

CAT/translation automation, Story editing, asset-swap application, and game deployment are not Kyouka features. Kyouka's output is reliable raw data, optional parser/conversion results, and provenance for the downstream workflow.

## What it supports

- CDN manifest discovery and filtered downloads.
- AssetBundle and raw Master Data CDB/.sig downloads with manifest size/MD5 verification and SHA-256 provenance, plus read-only Coneshell V3 (`0003.cdb`) inspection/extraction via CLI (`--inspect-cdb`) and Parser Lab.
- Local Unity object inspection and supported extraction.
- Master DB search (with English/Romaji/variant alias resolution and `--resolve-alias`), Unit browsing, and translation-oriented exports.
- Local Unity inventory and DB/CDN/Unity evidence correlation.
- Separate CDN pool-token, manifest MD5, and local Unity file MD5/SHA-256 provenance.
- Manifest-scoped Skill icon candidates derived from `skill_data.icon_type`.
- Story ID CDN candidates scoped to storydata2_assetmanifest.
- Story, Spine, and optional audio/video conversion tools.
- GUI guidance and command-line workflows.

## Standalone CDB text export (M-04B)

The read-only `--export-cdb-text` command accepts `--export-scope {tier1,tier1_plus_residual,full_jp}`. The default is `tier1`, which exports the curated category set. `tier1_plus_residual` adds schema-agnostic Japanese-text candidates not covered by the selected Tier 1 tables and writes `unmapped_jp.{csv,tsv,json}`; `full_jp` performs anchor-free extraction and writes `all_jp.{csv,tsv,json}`. The available formats are selected with `--export-format`.

Residual and full exports also write `cdb_jp_coverage.json`, a structural coverage report sanitized to contain zero Japanese text. It records discovery, twin-deduplication, and export counts without replacing the original CDB bytes.

## Unity text export (M-04C.1 and M-04C.2)

Use `python kyouka_asset_explorer.py --export-unity-text path/to/bundles --export-dir out_unity --export-format all` to stream one local bundle or a directory tree into `unity_jp_text.csv`, `.tsv`, and `.json`, plus a zero-Japanese-character `unity_jp_coverage.json`. G-07 format and magic checks reject non-Unity inputs before UnityPy is called. The exporter preserves the input bundles and reports partial or failed scans explicitly; `--unity-overwrite` permits replacing existing outputs and `--include-non-japanese` adds decoded non-Japanese strings.

M-04C.2 adds an opt-in, read-only TypeTree provider for canonical TypeTree JSON files/folders or DummyDll files/folders. Leave `--typetree-path` unset (coverage mode `"none"`) to keep the v1.0.120 parsing behavior; configured provider fingerprints scope inventory and content-index caches. Supported UI text components in prefab hierarchies can be exported as `.uitext.json` derivatives and included in Unity text export. Settings stores the provider path in `RuntimeSettings.typetree_path` and exposes it in the compact `TypeTree / DummyDll:` row.

Unity AssetBundle inspection requires UnityPy. Audio/video conversion requires the corresponding external tools. Raw downloads remain available without UnityPy.

## Documentation and research

- [AI context index](AI_INDEX.md)
- [Current implementation status](IMPLEMENTATION_STATUS.md)
- [Active research register](docs/research/RESEARCH_SUMMARY_2026-12-04.md)
- [Approved roadmap](ROADMAP.md)
- [Active audit findings](docs/audits/ACTIVE_FINDINGS.md)
- [Audit archive index](docs/audits/README.md)

## Important boundaries

For the current Master DB CDB / Coneshell scope, AI contributors should consult [CDB_PHASE_B_STATUS.md](CDB_PHASE_B_STATUS.md) for research evidence and the [Master DB ledger](docs/ledger/MASTER_DB.md) for implemented contracts. Kyouka supports read-only Coneshell V3 `0003.cdb` inspection, standalone non-Story export, and a derived read-only Master DB; `0004.cdb`, detached `.sig` verification, and CDB writing remain unsupported.

Finding a matching filename or ID does not prove that a bundle contains the target text.

Kyouka is currently a discovery, datamining, download, inspection, indexing, and extraction tool. Raw Master Data CDB/.sig acquisition is a datamining operation; supported read-only Coneshell V3 `0003.cdb` decoding and SQLite extraction are available through the CDB reader/export workflow. `0004.cdb`, detached `.sig` verification, CDB writing/signing/repacking, generic asset replacement, and game deployment are unsupported. Finding a matching filename or ID does not prove that a bundle contains the target text.

Kyouka is currently a discovery, datamining, download, inspection, indexing, and extraction tool. Raw Master Data CDB/.sig acquisition is a datamining operation; supported read-only Coneshell V3 `0003.cdb` decoding and SQLite extraction are available through the CDB reader/export workflow. `0004.cdb`, detached `.sig` verification, CDB writing/signing/repacking, generic asset replacement, and game deployment are unsupported. Finding a matching filename or ID does not prove that a bundle contains the target text.

## Project and license

Source code is distributed under the MIT License; see [LICENSE](LICENSE). Game files, third-party artwork, and external tools may have separate ownership and licensing terms.

For development and AI-agent documentation, start with [AGENTS.md](AGENTS.md) and [AI_INDEX.md](AI_INDEX.md). The technical ledger is an AI/maintainer reference, split by subsystem; it should not be read in full for ordinary use.

