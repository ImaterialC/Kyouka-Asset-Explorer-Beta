# Kyouka Asset Explorer Beta

**Version 1.0.6** · A desktop and command-line utility for exploring, downloading, extracting, and converting **Princess Connect! Re:Dive** assets.

Kyouka Asset Explorer brings CDN manifest discovery, targeted asset downloads, local asset conversion, asset-name decoding, and Spine .skel building together in one Python application.

> This is an independent community project. It is not affiliated with, endorsed by, or supported by Cygames.

---

## Quick Start

### Requirements

- Windows 10/11, Linux, or macOS.
- Python **3.12 or 3.13 recommended** on Windows. Python 3.10+ may work where compatible package wheels are available.
- Python packages listed in requirements.txt.
- Optional third-party converters for audio and video (see Conversion Tools).

### Windows

1. Install Python 3.12 or 3.13 from [python.org](https://www.python.org/downloads/). Enable **Add Python to PATH**.
2. Download or clone this repository.
3. Double-click **run_gui.bat** to install the required packages and start the desktop application.
4. Double-click **run_cli.bat** to start the interactive terminal interface.

The GUI can still start in raw-download mode if UnityPy cannot be installed. Unity AssetBundle extraction will remain unavailable until UnityPy is installed successfully.

### Linux and macOS

~~~bash
chmod +x run_gui.sh
./run_gui.sh
~~~

### Launch from a terminal

~~~bash
python -m pip install -r requirements.txt

# Desktop interface
python kyouka_asset_explorer.py

# Interactive command-line interface
python kyouka_asset_explorer.py --cli

# Command-line options
python kyouka_asset_explorer.py --help
~~~

---

## Features

| Tool | What it does |
| :--- | :--- |
| **Download & Presets** | Offers ready-made filters for storydata, events, CG artwork, backgrounds, voices, BGM, sound effects, cutscenes, Spine assets, Guildhouse/MyPage, custom searches, and comma-separated filename exclusions. |
| **CDN Manifest Browser** | Loads and searches available manifests, previews their entries, and forwards selected manifest filters to the download workflow. |
| **Local Converter** | Converts existing .unity3d, .awb, and .usm files without downloading them again. |
| **Glossary & ID Decoder** | Explains CDN prefixes, asset paths, developer codenames, 7-digit Story IDs, and 6-digit Unit IDs. |
| **Failed Downloads** | Reads failed_tasks.json and retries previously failed downloads. |
| **Spine .skel Builder** | Downloads shared and unit-specific Spine dependencies, then assembles a .skel file from a Unit ID. |
| **Settings** | Controls the output folder, existing-file policy, conversion options, image format, parallel workers, timeouts, retry count, TruthVersion, and external converter paths. |

### Recommended download workflow

1. Select a preset or enter custom manifest, bundle, and file filters.
2. Select the existing-file policy and conversion options.
3. Click **Preview Targets** and review the manifest count, matching file count, and estimated size.
4. Start the download only after checking the preview.
5. Review the activity log and retry any recorded failures when needed.

The **Except** field accepts comma-separated plain-text keywords. A downloadable target is skipped when its filename contains any listed keyword; matching is case-insensitive, and keywords are not regular expressions. Preview reports how many targets were excluded.

For AssetBundles, exclusion is checked against the bundle filename before download. Objects stored *inside* a Unity AssetBundle are not separate CDN downloads, so their internal names cannot prevent the containing bundle from being downloaded; use **File Filter** to limit which objects are extracted after download.

An empty positive filter can match a very large portion of the game CDN. Always preview broad searches before downloading.

---

## Conversion Tools

| Asset type | Required tool | Output |
| :--- | :--- | :--- |
| Unity AssetBundles (.unity3d) | [UnityPy](https://github.com/K0lb3/UnityPy) | Images, TextAssets, storydata, and supported Unity objects |
| Audio archives (.awb) | [vgmstream](https://github.com/vgmstream/vgmstream) | .wav |
| Criware video (.usm) | [UsmToolkit](https://github.com/Rikux3/UsmToolkit/releases) | .mp4 |

Install optional converters separately and select their executable paths in **Settings**. Raw downloads remain available when a converter is missing or conversion is disabled.

---

## Creator Support

Thank you for using Kyouka Asset Explorer Beta. Support helps maintain this open-source project and makes future improvements possible.

- [Ko-fi](https://ko-fi.com/imaterial)
- [Patreon](https://patreon.com/imaterial)
- [PayPal](https://paypal.me/CorneliaCrimson)

The application opens these pages in your web browser. Kyouka Asset Explorer does not process payments.

---

## Custom Artwork and Asset Rules

All application artwork and visual helpers are kept in the assets directory. The application discovers splash images automatically and loads the optional creator-support animation separately.

~~~text
assets/
├── Splash_1.jpg
├── Splash_2.jpg
├── Splash_3.jpg
├── ...
├── Service.gif       # Optional creator-support animation
├── kyouka.ico        # Optional custom Windows icon
├── icon.py
├── splash.py
└── support.py
~~~

### Splash artwork

- Use the filename pattern Splash_N.jpg (for example, Splash_1.jpg, Splash_2.jpg, and so on).
- Recommended dimensions: **600 × 400 px**.
- JPEG is recommended to keep startup fast.
- Matching files are discovered automatically; one is selected at startup.

### Creator-support artwork

- The optional file is named Service.gif.
- A 600 × 338 px animation is recommended.
- The support dialog reads one frame at a time and reuses its displayed image, rather than loading the entire animation into memory.
- A text-based fallback is shown if the GIF is absent or unreadable.

### Application icon

Place a multi-resolution Windows icon at assets/kyouka.ico. Include common sizes such as 16, 24, 32, 48, 64, 128, and 256 px. The generated Kyouka icon remains the fallback when no custom icon is supplied.

### Artwork and licensing

Only add artwork you created or are authorized to redistribute. Keep any required attribution or license notice with the asset. Public availability does not automatically grant permission to reuse or redistribute an image. See assets/README.md for the asset-directory rules.

---

## CLI Examples

~~~bash
# Download storydata without automatic conversion
python kyouka_asset_explorer.py --manifest story --bundle storydata --mode skip --no-convert

# Exclude downloadable filenames containing any of these keywords
python kyouka_asset_explorer.py --manifest bg --except "seasonal,event,unused"

# Use literal matching and a separate output folder
python kyouka_asset_explorer.py --manifest bg --bundle still_unit_1001 --literal --output ./downloads --convert

# Retry previously failed downloads
python kyouka_asset_explorer.py --retry-failed

# Decode an asset path, Story ID, or Unit ID
python kyouka_asset_explorer.py --explain a/storydata_storydata_5001001.unity3d
~~~

Run python kyouka_asset_explorer.py --help to view all supported command-line arguments.

---

## Configuration and Runtime Files

New settings are saved to `kyouka_config.json` beside the application source, independent of the folder from which Python is launched. Relative output folders are resolved against the application directory; absolute paths are preserved. Saving Settings validates and creates the selected output folder, writes the configuration atomically, and recreates the cached Dataminer so subsequent downloads use the new path.

For compatibility, an existing `pae_config.json` is read when `kyouka_config.json` does not yet exist. Older configuration files found in the launcher's current working directory are also read as a migration fallback. Saving settings creates or updates the application-side `kyouka_config.json`; the legacy file is left untouched.

Other runtime files include:

- failed_tasks.json — retry records for failed downloads.
- master.db — data used by the Spine builder.
- kyouka_log.txt — an activity log when exported from the GUI.

---

## Troubleshooting

**The GUI opens, but Unity extraction is unavailable.**  
Install the dependencies with python -m pip install -r requirements.txt. On Windows, Python 3.12 or 3.13 is recommended for UnityPy compatibility.

**Audio or video conversion is skipped.**  
Check that vgmstream or UsmToolkit is installed and that its executable path is configured in Settings. The original raw file is retained.

**A download fails repeatedly.**  
Check the activity log, verify your connection, and use the Failed Downloads tab to retry recorded files.

**The application does not detect the latest TruthVersion.**  
You can enter a numeric TruthVersion manually in Settings. The application version (1.0.6) is separate from the game's CDN TruthVersion.

---

## Python API

The existing Dataminer API remains available:

~~~python
from src import Dataminer, DownloadMode, RuntimeSettings

settings = RuntimeSettings(
    download_mode=DownloadMode.SKIP.value,
    enable_convert=False,
    output_dir="./downloads",
    max_workers=4,
)

dataminer = Dataminer(settings=settings)
dataminer.datamine(
    manifest_filter="bg",
    assetbundle_filter="still",
    file_filter="",
)
~~~

See example.py for an additional usage example.

---

## Version History

- **1.0.5** — previous PAE-temp application version.
- **1.0.6** — Kyouka Asset Explorer branding, English interface, Kyouka theme, splash and icon helpers, Help/About, creator support, and settings compatibility.

## Disclaimer

Princess Connect! Re:Dive, its game data, and associated trademarks belong to their respective owners. Use this utility responsibly and respect applicable laws, platform terms, and asset creators' rights.
