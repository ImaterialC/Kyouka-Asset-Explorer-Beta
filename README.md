# Kyouka Asset Explorer

**Version 1.0.59** · A desktop and command-line toolkit for discovering, downloading, inspecting, and extracting Princess Connect! Re:Dive assets.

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

## Typical workflow

1. Choose a Quick Target Preset or search the available CDN manifests.
2. Select **Preview Targets** and review the exact files and filters.
3. Select **Start Download** to acquire the chosen assets.
4. Inspect local Unity bundles and extract supported content.
5. Use Master DB Explorer and Unity inventory to research metadata and local asset evidence.

For guided help inside the application, press **F1** or open **Help → Quick Guide**.

Use **Delta Update** to compare changes between CDN manifest versions and the available Master DB state.

## What it supports

- CDN manifest discovery and filtered downloads.
- AssetBundle integrity checks and retryable download tasks.
- Local Unity object inspection and supported extraction.
- Master DB search, Unit browsing, and translation-oriented exports.
- Local Unity inventory and DB/CDN/Unity evidence correlation.
- Typed Master DB → CDN resource candidates with provenance and exact manifest scopes, including skill icon lookup from icon_type.
- Story, Spine, and optional audio/video conversion tools.
- GUI guidance and command-line workflows.

Unity AssetBundle inspection requires UnityPy. Audio/video conversion requires the corresponding external tools. Raw downloads remain available without UnityPy.

## Important boundaries

Kyouka is currently a discovery, datamining, download, inspection, indexing, and extraction tool. **Generic asset replacement/repacking and Master DB CDB rebuilding are not implemented.** Finding a matching filename or ID does not prove that a bundle contains the target text.

## Project and license

Source code is distributed under the MIT License; see [LICENSE](LICENSE). Game files, third-party artwork, and external tools may have separate ownership and licensing terms.

For development and AI-agent documentation, start with [AGENTS.md](AGENTS.md) and [AI_INDEX.md](AI_INDEX.md).
