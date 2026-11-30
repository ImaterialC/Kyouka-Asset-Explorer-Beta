# Kyouka Asset Explorer Beta

**Version 1.0.6** · A desktop and command-line utility for exploring, downloading, extracting, and converting **Princess Connect! Re:Dive** assets.

Kyouka Asset Explorer combines CDN manifest browsing, targeted asset downloads, local conversion, asset-name decoding, and Spine .skel building in one application. The graphical interface is built with Python's standard Tkinter/ttk toolkit.

> This is a community-made research utility. It is not affiliated with, endorsed by, or supported by Cygames.

---

## Quick Start

### Requirements

- **Python 3.12 or 3.13 is recommended on Windows**, especially when installing UnityPy and its native dependencies.
- Python 3.10 or newer may work depending on available package wheels.
- requests and Pillow are required by the graphical launcher. UnityPy is required for Unity AssetBundle extraction.
- Audio and video conversion require optional third-party tools (see below).

### Windows

1. Install Python 3.12 or 3.13 from [python.org](https://www.python.org/downloads/). Enable **Add Python to PATH**.
2. Download or clone this repository.
3. Double-click **run_gui.bat** to install missing Python packages and launch the application.
4. For the terminal interface, double-click **run_cli.bat**.

The GUI can still open in a limited mode if UnityPy is unavailable. Raw downloads, manifest browsing, the glossary, and supported external converters remain available; Unity AssetBundle extraction will require UnityPy.

### Linux / macOS

~~~bash
chmod +x run_gui.sh
./run_gui.sh
~~~

### Launch with Python

~~~bash
python -m pip install -r requirements.txt

# Desktop GUI
python pae_gui.py

# Interactive terminal menu
python priconne_asset_extractor.py --cli
~~~

---

## Features

| Section | Description |
| :--- | :--- |
| **Download & Presets** | 12 ready-to-use CDN presets for storydata, events, CG artwork, backgrounds, character voices, BGM, sound effects, cutscenes, Spine assets, Guildhouse/MyPage, and custom filters. Supports regular expressions and literal search, target previews, size estimates, progress reporting, and cancellation. |
| **CDN Manifest Browser** | Load and search CDN manifests, inspect manifest entries, view category descriptions, and send selected filters to the download tab. |
| **Local Converter** | Convert previously downloaded .unity3d, .awb, and .usm files without downloading them again. |
| **Glossary & ID Decoder** | Look up CDN prefixes, Cygames developer codenames, asset paths, 7-digit Story IDs, and 6-digit Unit IDs. |
| **Failed Downloads** | Inspect failed_tasks.json and retry recorded failed downloads. |
| **Spine .skel Builder** | Download shared and unit-specific Spine dependencies, then assemble a .skel file using the unit ID. |
| **Settings** | Configure output paths, existing-file handling, conversion options, image format, worker count, timeouts, retries, TruthVersion, and external converter paths. |

### Preview before downloading

Use **Preview Targets** before starting a download. It reports matching manifests, estimated file count, and total size. Empty filters may match a very large portion of the game CDN, so review the preview carefully.

### Conversion requirements

- **Images, TextAssets, and storydata:** UnityPy is required for .unity3d extraction.
- **Audio (.awb → .wav):** install [vgmstream](https://github.com/vgmstream/vgmstream) and select vgmstream-cli.exe in Settings.
- **Video (.usm → .mp4):** install [UsmToolkit](https://github.com/Rikux3/UsmToolkit/releases) and select UsmToolkit.exe in Settings.

Raw assets remain on disk when an optional converter is unavailable or conversion is disabled.

---

## Custom Kyouka Artwork

The visual assets are isolated in the **assets/** directory. You can personalize the splash screen and application icon without editing Python code.

### Splash screen

Add your own JPEG artwork to assets/ using this filename pattern:

- Splash_1.jpg
- Splash_2.jpg
- Splash_3.jpg
- and so on

Recommended size: **600 × 400 px** (3:2). The application discovers matching files automatically and chooses one at startup. A generated Kyouka-themed fallback is used when no custom splash image is present.

### Application icon

Place a Windows multi-resolution icon at **assets/kyouka.ico**. The application prefers it over the generated fallback icon. Include common sizes such as 16, 24, 32, 48, 64, 128, and 256 px.

### Artwork guidelines

Only add artwork that you created or are authorized to redistribute. Preserve any attribution or license notice required by the artwork's creator. Do not assume that an image is reusable merely because it is publicly viewable. See [assets/README.md](assets/README.md) for the complete asset naming guide.

---

## CLI Examples

~~~bash
# Download storydata bundles without conversion; skip matching local files
python priconne_asset_extractor.py --manifest story --bundle storydata --mode skip --no-convert

# Use literal matching and a dedicated output folder
python priconne_asset_extractor.py --manifest bg --bundle still_unit_1001 --literal --output ./downloads --convert

# Retry failed downloads from the previous run
python priconne_asset_extractor.py --retry-failed

# Decode an asset path, Story ID, or Unit ID
python priconne_asset_extractor.py --explain a/storydata_storydata_5001001.unity3d
~~~

Run **python priconne_asset_extractor.py --help** to see all command-line options.

---

## Configuration and Compatibility

New settings are saved to **kyouka_config.json** in the working directory.

For existing users, the application will read **pae_config.json** when the new Kyouka settings file does not exist. Saving settings creates or updates kyouka_config.json; the old file is left untouched.

Other runtime files may include:

- failed_tasks.json — retry information for failed downloads.
- kyouka_log.txt — exported activity log (when saved from the GUI).
- master.db — data file used by the Spine builder.

---

## Python API

The existing Dataminer API remains available:

~~~python
from src import Dataminer, RuntimeSettings, DownloadMode

settings = RuntimeSettings(
    download_mode=DownloadMode.SKIP.value,
    enable_convert=False,
    output_dir="./downloads",
    max_workers=4,
)

dm = Dataminer(settings=settings)
dm.datamine(
    manifest_filter="bg",
    assetbundle_filter="still",
    file_filter="",
)
~~~

See [example.py](example.py) for additional examples.

---

## Versioning

- **1.0.5** — previous application version.
- **1.0.6** — Kyouka Asset Explorer Beta rebrand, English interface, Kyouka splash and icon helpers, Help/About dialogs, settings-file compatibility, and localization/maintenance updates.

The application's version number is separate from the game's **TruthVersion**, which identifies CDN data.

## Credits and Disclaimer

Kyouka Asset Explorer is an independent community utility. Princess Connect! Re:Dive, its assets, and related trademarks belong to their respective owners. Respect the game's terms, applicable laws, and the rights of asset creators when accessing, extracting, or sharing data.
