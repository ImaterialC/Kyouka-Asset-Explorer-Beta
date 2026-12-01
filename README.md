# Kyouka Asset Explorer Beta

**Version 1.0.7** · A desktop and command-line utility for exploring, downloading, extracting, and converting **Princess Connect! Re:Dive** assets.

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
| **Download & Presets** | Offers target shortcuts for storydata, events, CG artwork, backgrounds, voices, BGM, sound effects, cutscenes, Spine assets, and Guildhouse/MyPage. Each shortcut is checked against the active TruthVersion manifests and exact matching manifest names are applied only when downloadable targets are found. Custom filters and filename exclusions remain available. |
| **CDN Manifest Browser** | Loads and searches available manifests, previews their entries, and forwards selected manifest filters to the download workflow. |
| **Local Converter** | Converts existing .unity3d, .awb, and .usm files without downloading them again. |
| **Glossary & ID Decoder** | Explains CDN prefixes, asset paths, developer codenames, 7-digit Story IDs, and 6-digit Unit IDs. |
| **Failed Downloads** | Reads failed_tasks.json and retries previously failed downloads. |
| **Spine .skel Builder** | Downloads shared and unit-specific Spine dependencies, then assembles a .skel file from a Unit ID. |
| **Settings** | Controls the output folder, existing-file policy, conversion formats, separate download/conversion worker counts, timeouts, retry count, TruthVersion, and external converter paths. |

### Download filter meanings

The three positive filters are **not interchangeable**:

| Field | What it selects | When it applies |
| :--- | :--- | :--- |
| **Manifest Filter** | CDN index names, such as `movie2manifest`, `soundmanifest`, or `storydata2_assetmanifest`. | First: chooses which manifest list is read. |
| **AssetBundle Filter** | `.unity3d` AssetBundle filenames from asset manifests. | Before download: narrows which bundles are downloaded. It is not used by the sound or movie manifests. |
| **File Filter** | For asset manifests, Unity object names inside each bundle. For sound/movie manifests, downloadable `.awb`/`.usm` target filenames. | After bundle download for Unity objects; before download for audio/video files. |
| **Except** | Comma-separated filename keywords to skip. | Before download: a target is skipped if its filename contains any keyword. |

### Original AssetBundle filenames

Downloaded AssetBundles keep the exact filename from the CDN manifest. The first filename component before the underscore is still used as the local category folder, but it is no longer removed from the file itself. For example, the manifest entry `a/storydata_0000011.unity3d` is stored as `a/storydata/assetbundle/storydata_0000011.unity3d`. This preserves the basename expected by resource-redirect frameworks while retaining the existing category-based directory layout. The manifest-relative CDN path, original filename, and local storage path remain separate concepts.

Bundles downloaded by older versions may still exist under the previous suffix-only name (for example, `0000011.unity3d`). The new layout does not rename or delete those files; the corrected target path will be downloaded separately when the job is run again.

To use a Quick Target Preset, double-click its row or select it and click **Verify & Apply Preset**. Both actions run the same live verification against the active TruthVersion before changing any filters. Hover over a preset for its full explanation; the tooltip appears after a short delay so the preset list stays compact. The application reads the active TruthVersion manifest index, checks the relevant manifest entries with the correct target filter, and applies an anchored exact-name filter only for manifests that contain at least one matching downloadable file. If there are no matching targets, the attempted preset is unselected and the current filters are left unchanged. The diagnostic distinguishes a manifest-pattern miss from a filename-pattern miss and lists the manifest names, target patterns, and per-manifest match counts that were checked; this is shown as a normal **Preset Not Applied** warning rather than a runtime error. Hover over the preset to see its last verification status. The displayed CDN path is reference information; it is not itself a filter. In **CDN Manifest Browser → Inspect Manifest**, double-click a filename-unique `.unity3d`, `.awb`, or `.usm` entry to prepare it in the Download tab. Unity bundles are placed in AssetBundle Filter; audio/video targets are placed in File Filter. If the same displayed filename appears more than once in a manifest, the filename-only handoff is blocked to avoid selecting the wrong item. This action only prepares filters and does not start a download. Run **Preview Targets** before downloading; the GUI opens the dedicated Preview subtab automatically and lists every resolved target (type, filename, local path, and size) in a scrollable table. The preview is not a sample and is not truncated.

For example, to download videos, choose **Video Cutscene / Union Burst** and click **Verify & Apply Preset**. The application checks the actual `movie2manifest` entries and applies the exact manifest name only if it contains downloadable videos. Leave File Filter empty for all listed videos, or enter a filename pattern to narrow the `.usm` targets. The application always supports downloading raw `.usm` files; converting them to `.mp4` is optional and requires conversion to be enabled and UsmToolkit configured. A missing converter must not be confused with a failed raw download.

For Unity AssetBundles, **File Filter does not reduce network downloads**. It limits which objects are extracted after a selected `.unity3d` bundle has been downloaded. Use **AssetBundle Filter** when you need fewer bundle downloads.
### Content-aware `.unity3d` filtering

A `.unity3d` extension identifies a Unity AssetBundle container; it does not tell the application whether that container holds labels, story scripts, images, or Spine data. The **Content Inside .unity3d Bundles** selector inspects supported Unity objects and offers these profiles:

| Profile | Bundles included when they contain |
| :--- | :--- |
| **All supported content** | At least one supported object |
| **Text + Story (no images / Spine)** | An ordinary TextAsset or a recognized Storydata TextAsset |
| **Storydata only** | A Storydata TextAsset |
| **TextAssets only (no Story / Spine)** | An ordinary TextAsset |
| **Images only** | A Texture2D or Sprite |
| **Spine .cysp only** | A TextAsset whose internal name identifies a `.cysp` file |

**First use versus later runs matters:**

- A bundle with no content-index entry is *unknown*. In normal mode, the first run downloads that bundle once, inspects its internal objects with UnityPy, stores the result in `.kyouka_bundle_index.json` in the selected output directory, and then keeps or removes the newly downloaded bundle according to the selected profile.
- Later previews use the hash-and-size keyed index to exclude known non-matching bundles **before download**. If the CDN hash or size changes, the old entry is not trusted.
- **Strict cache-only** skips unknown bundles without downloading them. This can miss new content, so use it only when you prefer not to fetch unindexed bundles.
- A mixed bundle is still one indivisible `.unity3d` download. For example, if a bundle contains both a label TextAsset and a background texture, selecting Text + Story still downloads the complete container on first use, but only the matching text/story objects are extracted when conversion is enabled. The texture bytes are not downloaded separately because they are inside that same bundle.
- If an existing local bundle has a size different from the current manifest, its contents are not indexed under the new hash. Refresh it with **Skip** (which redownloads size-mismatched files) or **Redownload** rather than relying on **Skip any** for content indexing.

The Unity inspection reads Japanese text from `TextAsset.m_Script` and opportunistically reads serialized fields from `MonoBehaviour` / `ScriptableObject` TypeTrees when UnityPy has the required TypeTree metadata. For `MonoBehaviour`, it also records the referenced MonoScript class, namespace, and assembly when the script pointer is readable. The inventory distinguishes **parsed script objects** from **unparsed script candidates**: only the latter are retained conservatively by text/story content profiles because their fields could not be inspected. It does not install or invent custom game TypeTrees: when a custom TypeTree is unavailable, the object remains a conservative unparsed candidate and the reason is retained. This is a bounded metadata/text scan, not a binary dump; it keeps field paths and Japanese strings but does not copy arbitrary Unity payload bytes.

The GUI offers the selector and strict-cache checkbox on the Download tab. The CLI accepts `--content-profile all|text_story|story|text|images|spine` and `--skip-unindexed-content-bundles`.

When a non-`all` content profile inspects a local AssetBundle, the same Unity scan also builds a metadata-only object inventory in `.kyouka_asset_inventory.sqlite3` inside the selected output folder. The same inventory is also populated when you download a Unity bundle through **Master DB Metadata → Find Supporting CDN Assets → Download Selected CDN Files**; this targeted workflow indexes the selected bundle without applying the unrelated content profile. Ordinary downloads using the `all` profile do not trigger an extra scan. The inventory records the bundle's TruthVersion, manifest name, original CDN path/name, hash, local path, and each Unity object's Path ID and type. Internal object names and container paths are recorded when UnityPy can read them; per-object name-read errors are retained instead of silently discarding those objects. The inventory does not copy Unity payload bytes. If an older `.kyouka_bundle_index.json` already contains a bundle classification but the object inventory does not, the next content-aware preview/download performs a one-time local scan to backfill it. The inventory is a searchable local index for object-level discovery and Master DB cross-referencing; a matching identifier is still a candidate, not a verified semantic relationship.

Parsing/inspection and extraction now use a separate bounded process pool, independent of the network download threads. **Settings → Parallel Conversion / Parse Processes** controls this pool (1–8, default 2). UnityPy bundle loads and extraction run in worker processes so CPU-heavy work can use multiple cores. Audio/video conversion jobs are dispatched in parallel as well; each worker launches its own converter process. The scheduler keeps only a small number of tasks in flight rather than submitting the whole library at once. Cancellation stops scheduling new files and lets already-running file operations finish safely. Use 1 worker for the most conservative memory profile, or raise the value gradually if RAM and CPU resources permit.

The **Except** field accepts comma-separated plain-text keywords. Matching is case-insensitive; keywords are not regular expressions. Preview reports how many downloadable targets were excluded.

An empty positive filter can match a very large portion of the game CDN. Always preview broad searches before downloading.

---

## Master DB Metadata Explorer

The **Master DB Metadata** tab reads metadata from a validated local `master.db`. The canonical runtime file `master.db` is not committed, and the current `main` branch does not ship a versioned `PriconneMasterDatabase_*.db` snapshot. The updater can adopt a valid versioned snapshot placed beside the application as an offline recovery candidate; otherwise, it obtains the database through Robo Ninon's database endpoint. The tab shows a compact visible Master DB state (Missing, Snapshot available, Present, Checking, or Ready) and puts the full local-file/version/validation explanation in a short-delay tooltip beside **Master DB**. **Check / Download Latest** validates an existing local DB, adopts a valid versioned snapshot when one is available and the canonical file is missing or corrupt, compares it with the version published through Robo Ninon's database endpoint, and downloads it when missing or outdated. The update button, Search Metadata, JSON export, and related-CDN lookup also have concise hover guidance. The SQLite file and required schema are validated before activation. Category routing, Story ID prefixes, and skill-level details are available through short-delay tooltips rather than explanatory paragraphs that shrink the results area. The Skill Level control is shown only for Unit Skills. Search status appears on the right side of the Matching Database Records header. Audit, table inventory, and comment-field discovery actions are kept on a separate compact row. The adjacent Robo Ninon site link opens its main site; Robo Ninon is not presented as only a database host. This database version is separate from the game's CDN TruthVersion.

### Search, export, and download from a metadata row

The metadata result is now the starting point for a CDN cross-reference workflow:

1. Confirm that **Master DB Metadata** reports a validated database; use **Check / Download Latest** when needed.
2. Search a character, dialogue, story, skill, or other record. Double-click a result row to inspect related CDN files, or select it and choose **Find Supporting CDN Assets...**.
3. The application reads the CDN manifests for the active TruthVersion and searches actual manifest filenames for the selected row's identifier. This step downloads/reads manifest indexes only, not the matching game assets.
4. Review the returned manifest, filename, manifest-relative path, type, and size. **Add Selected to Download Queue** stages the selected rows in the exact Metadata queue for the current app session; double-clicking a row queues that one exact item. The queue retains manifest, relative path, and hash, so same-named files in different folders remain distinct. Open the Download tab and choose **Download Metadata (N)** to download the queued targets. The staged queue is cleared when the app closes. **Download Selected CDN Files** remains available for immediate direct downloads. **Use as Download Target** prepares a filename filter only when the selected filename is unique.
5. For a selected Unity bundle, the exact-target action uses all supported content for that run only; your saved content profile is unchanged. A stale path/hash selection is rejected before any file is queued. Run **Preview Targets** before **Start Download**.
6. Use **Export Search Results (JSON)** to save the text/metadata currently shown in the search result list. This is important for homescreen and Guildhouse comments: the dialogue strings are already in master.db, so they should be exported directly rather than re-downloaded from a .unity3d bundle.

### Japanese text is database content, not necessarily a CDN file

Several translation-critical strings are already stored directly in `master.db`. For example, homescreen dialogue is in `unit_comments.description`; Guildhouse chibi dialogue is in `room_unit_comments.description`; Japanese skill names/descriptions and action text are in `skill_data` and `skill_action`; and monster descriptions are in `unit_enemy_data.comment` / `enemy_comment_override.comment`. These are database records, not individual `.unity3d` download targets. A missing CDN filename match for one of these rows does not mean the Japanese text is unavailable.

The Metadata category **All Japanese text** searches every detected text column that actually contains Japanese characters. It is not restricted to column names such as `comment` or `description`, so it can find fields such as `quest_name`, `equipment_name`, and `name_jp` in otherwise uncurated tables.

- **Export Translation Entries** flattens the Japanese strings in the currently displayed search results into translation-ready entries. Each entry includes a stable ID, source table, record key, field path, original Japanese text, context, and an empty `translation` field.
- **Export All Japanese Text** scans the full active `master.db` and exports every detected Japanese-bearing text cell with its source provenance. Use this when building a broader translation corpus rather than exporting one search.
- **Find Supporting CDN Assets** is a separate workflow for resources such as voice archives, images, and Unity bundles. It searches current CDN manifests for candidate supporting assets; it does not download the database text itself.

This separation is intentional: Kyouka should make every Japanese string searchable and exportable even when that string has no one-file-per-record resource in the CDN.

Unit-skill rows use their nested `unit_data`, `active_skill_data`, `base_skill_data`, and `skill_action_records` to search the owning Unit ID, prefab aliases, skill IDs, and action IDs. Voice-group rows use their actual `group_id` or `group_unit_id` key. Each CDN query now carries its identifier role, the database relationship used to derive it, and the manifest kinds it is allowed to search. The result table shows the identifier that actually matched each filename; selecting a row displays its relationship explanation. Multiple typed queries share one manifest load, and duplicate file matches retain all matching identifier evidence.

The lookup is type-aware. Homescreen and Guildhouse voice conventions (`vo_cmn_<unit_id>` and `vo_room_<unit_id>`) search the sound manifest rather than treating every occurrence of a Unit ID as an audio match. Character, prefab, background, still, skill, action, story, and monster-prefab IDs search the relevant Unity AssetBundle manifests. A skill/action numeric match is explicitly marked as an unverified candidate because IDs can overlap namespaces: in the supplied database, `1209003` is both a `story_detail.story_id` and a `skill_data.skill_id`. The supplied `1209003.unity3d` sample contains `storydata_1209003` and `lipsync_1209003` internal paths, so it is a story bundle, not proof of a skill bundle.

For `unit_enemy_data`, the resolver searches both the row's `unit_id` and its DB-backed `prefab_id` as possible supporting visual-bundle identifiers. This is still a candidate relationship; the database text in `unit_enemy_data.comment` is exported directly and does not require a matching CDN file.

A filename match is a candidate, not proof that every visual resource is linked to that DB row. Some homepage presentation assets can use prefab IDs, base-character IDs, or shared resource IDs instead of the exact unit_id; indexed Unity object names and container paths can strengthen inspection, but numeric/name substring matches remain unverified until the bundle contents are examined.

When a local Unity object inventory exists, **Find Supporting CDN Assets** also shows an **Indexed Unity objects** tab. It searches previously inspected object names, container paths, and bundle filenames for the same DB-derived identifiers and displays the matched query, Unity object type, Path ID, TruthVersion, manifest, original CDN path, and local bundle path. These are literal substring candidates, not semantic database links: a matching number or name alone does not prove that the object belongs to the selected record. Double-clicking a row is not a download action; use **Copy Local Bundle Path** to inspect its source bundle. The inventory is built by content-aware previews/downloads using a profile other than **All**.

The local inventory also stores Japanese scalar strings found in TextAssets and readable Unity TypeTrees. Each extracted string is linked to its serialized field path, object type/name, Path ID, optional MonoScript class/namespace/assembly, TruthVersion, manifest, original CDN path, content hash, and local bundle path. Existing schema-v1 inventories are migrated in place without discarding their bundle/object rows. The Metadata tab's **Export Indexed Unity Text** writes these strings as a separate translation-ready JSON corpus; **Export All Japanese Text** continues to export only the active `master.db`. The two sources remain separate and are never silently merged. A TypeTree parsing failure is reported as unavailable; it is not treated as an empty or verified translation record.

The Metadata tab also provides **Cross-check DB ↔ Unity Text** for a selected row. It collects the row's Japanese source strings, compares them by exact string equality with serialized Japanese text in the local Unity inventory for the active TruthVersion, and combines those matches with the row's typed CDN filename candidates. The report separates three evidence levels:

- **Identifier / filename candidate only** — a DB-derived ID or documented filename convention matched a CDN manifest entry; no exact local Unity text match was found.
- **Exact Japanese text** — a complete Japanese string from the selected DB result also exists in an indexed Unity serialized field, but no matching DB-derived CDN candidate was established.
- **CDN identifier + exact Japanese text** — both observations apply to the same TruthVersion, manifest, CDN-relative path, and compatible content hash.
- **Unity object identifier only** — a typed DB identifier appears as a complete token in an indexed Unity `object_name` or `container`; this does not establish the object's semantic meaning.
- **CDN identifier + Unity object ID token** — the CDN filename candidate and internal Unity object-token hit refer to the same manifest/path and equal non-empty content hash. This is still token-level evidence, not proof of ownership.

The combined label is deliberately not called verified: identical text and a DB-linked filename are strong cross-evidence, but do not by themselves prove that a Unity object semantically owns or implements the selected DB record. The report exposes the master.db table/record/field, Unity field/object/Path ID, script metadata, CDN path/hash, and can be exported as JSON. The scan collects at most 150 Japanese fields from the selected DB search result to keep the comparison bounded. A text-bearing DB row without a supported identifier still receives the exact local Unity text comparison; only the CDN filename-candidate part is skipped. Typed identifier searches are restricted to query roles whose manifest kinds include Unity AssetBundles and look only inside object names/containers, not bundle filenames or Japanese text. Token boundaries prevent a query like `1209003` from matching `12090030`, while underscores and punctuation may separate a token. The original DB role is retained verbatim: if `skill_id=1209003` occurs in a container named `storydata_1209003`, the report says that the skill ID token occurs there; it does not reinterpret it as a story ID. Numeric namespace collisions remain possible. The reports do not merge either source into the other translation export.

For an **identifier / filename candidate only** row whose CDN kind is a Unity AssetBundle, select that row and use **Download & Inspect Selected Bundle**. After a size/path confirmation, the application downloads only that exact manifest entry, revalidates its manifest-relative path, size, and available hash, indexes its Unity objects with UnityPy, and refreshes the cross-reference report. Audio and video candidates are not eligible for serialized Unity text inspection. This action never downloads the entire candidate list; other candidates remain untouched.

### Homepage and My Page asset relationships

For character rows and homescreen comments, the cross-reference also follows optional relationships found in the active master.db schema:

- `unit_comments` / `room_unit_comments` → `unit_data` to include `prefab_id` and `prefab_id_battle` aliases.
- `unit_comments` / character profile rows → `unit_background` to include the explicit `bg_id` used by homepage background bundles.
- Character-story rows in `story_detail` are selected by `requirement_id = unit_id`; their related `still` rows are included only when `my_page_flag = 1`. The search then checks each `still_id` and its `unit_id_1` visual-character identifier.

For Hiyori (`unit_id=100101`) in the supplied database, these relationships include homepage background `bg_id=500040`, My Page still `still_id=100100201`, and still-character ID `100111`. These are DB-backed search identifiers; the application still verifies each resulting filename against the active CDN manifests before displaying it.

Because these are optional schema relationships, missing tables or columns are ignored rather than guessed. The UI presents filename matches as candidates; a DB relationship does not prove that the matching bundle contains a particular object until that bundle is downloaded and inspected.


### Metadata categories

| Category | Database tables |
| :--- | :--- |
| Homescreen dialogue | `unit_comments` |
| Unit skills | `unit_skill_data`, `skill_data`, `skill_action`, and optional `unit_skill_data_rf` level replacements |
| Guildhouse chibi chirps | `room_unit_comments` (singular `room_unit_comment` alias also checked) |
| Unit descriptions | `unit_data` |
| Voice group labels | `voice_group`, `voice_group_chara` |
| Monster descriptions | `unit_enemy_data`, `enemy_comment_override` |
| Character / main / guild / special / anniversary stories | `story_detail` |
| Legacy event stories | `event_story_detail` |
| Event stories from the newer 7th-anniversary data model | `seven_story_data` |
| Dear / intimacy stories | `dear_story_detail` |
| Luna Tower stories | `tower_story_detail` |
| Caravan / event navigation comments | `caravan_navi_comment`, `event_navi_comment`, `seven_navi_comment`, and the additional `*_navi_comment` tables discovered in the active DB |
| Detected comment/text fields | Dynamic scan of all tables for comment/description/dialogue/text-like column names |
| Additional dialogue / message sources | `login_bonus_message_data`, `hatsune_diary_script`, plus other discovered text-bearing tables |

**Unit skill parsing** is relational rather than a flat text search. Search by Unit ID/name, skill ID/name, or an action ID/description. The explorer follows `unit_data.unit_id` → `unit_skill_data` slot (for example `union_burst`, `main_skill_1`, `ex_skill_1`) → `skill_data.skill_id` → each non-zero `action_N` / `depend_action_N` reference in `skill_action`. It shows English/Japanese skill names and descriptions, cast time, every linked action, the raw `action_value_1..7` parameters, action type/details, target fields, and `level_up_disp`.

The **Skill Level** control (1–999) previews only formula patterns currently verified against the supplied database. For `skill_action.action_type=1` damage rows with a supported class ID and a `{0}` description placeholder, it shows `action_value_1 + action_value_2 × Skill Lv + action_value_3 × Physical/Magic ATK`; the attack stat is left as a variable because the actual character stats, defense, critical state, and battle modifiers are not all part of that skill row. For observed `action_type=10` regular stat effects and `action_type=90` start-of-battle stat effects with the supported parameter signature, it evaluates `action_value_2 + action_value_3 × Skill Lv` and substitutes the result into the Japanese description. As an example from the supplied Hiyori data, the normal Union Burst damage action uses `30 + 30 × Skill Lv + 2.4 × Physical ATK`; the `Kitty Combo` buff uses `30 + 30 × Skill Lv`; and the EX skill buff uses `15 + 15 × Skill Lv`. At selected Skill Lv 10 these yield a 330 damage coefficient before ATK scaling, a 330-point stat effect, and a 165-point start-of-battle stat effect respectively. These are previews of the DB parameters, not a full battle simulator. Other action types (the DB contains over 100 distinct action types) are deliberately shown with their original raw fields and an explicit “formula not mapped” note; the viewer never applies a guessed formula to them.

The supplied database has 2,782 unit-to-skill slot rows, 8,192 skill definitions, 24,925 skill-action rows, and 72 level-based replacement rows in `unit_skill_data_rf`. The Hiyori example confirms the actual links and parameter values against the real `unit_data`, `unit_skill_data`, `skill_data`, and `skill_action` tables.

The optional `unit_skill_data_rf` relation is checked for level-based skill replacement. If the selected Skill Level reaches a row's `min_lv` (and does not exceed a non-negative `max_lv`), the viewer follows `rf_skill_id` and displays the active replacement skill. This matters because Cygames has announced level-threshold changes to skill effects and descriptions, including changes at skill Lv 261+ and 301+ ([official 2022 notice](https://priconne-redive.jp/news/20200/), [official 2023 notice](https://priconne-redive.jp/news/25235/)). Those notices also state that description wording can switch at specified levels, so formulas must not be extrapolated blindly.

**Comments & dialogues** searches the known comment-bearing families, including the generic and event-specific navigation-comment tables. It also covers `unit_data.comment`, `enemy_comment_override.comment`, login-bonus messages, and Hatsune diary script text. Voice group names are searchable separately through **Voice group labels**. The additional **Detected comment/text fields** category dynamically selects tables with text-affinity columns named like `comment`, `description`, `dialog`, `message`, `text`, `line`, `script`, or `detail`, so uncurated tables can also be searched. **Find Comment Fields** reports those candidate columns and counts non-empty rows across the database; numeric IDs and other non-text fields are excluded from this inventory. Text search inspects every non-BLOB column in each selected table, rather than assuming all text is stored in a column named `description`. For example, monster text is stored in `unit_enemy_data.comment`, homescreen text in `unit_comments.description`, and skill actions use `skill_action.description` / `level_up_disp`.

### Story ID routing

The first digit is a discovery hint, not proof that a CDN file exists:

| Prefix | Meaning | Metadata source |
| :---: | :--- | :--- |
| 0 | System / other | Check all story metadata tables |
| 1 | Character story | `story_detail` |
| 2 | Main story | `story_detail` |
| 3 | Guild story | `story_detail` |
| 4 | Special (Guild / Arena / Dungeon / April Fool) | `story_detail` |
| 5 | Event story | `event_story_detail` and `seven_story_data` |
| 6 | Dear / intimacy story | `dear_story_detail` |
| 7 | Luna Tower | `tower_story_detail` |
| 9 | Anniversary / raid | `story_detail` |

Each story table is searched by its actual `story_id` column. The explorer returns the database row; it does not assume an asset filename or queue a CDN download unless a separate, verified manifest mapping is available.

**Verified character-story example: `1001012`.** The supplied real bundle is named `1001012.unity3d` and contains a `TextAsset` named `storydata_1001012`. In the supplied `PriconneMasterDatabase_10071800.db`, the matching `story_detail` row has `story_group_id=1001`, `love_level=12`, `requirement_id=100101`, and `pre_story_id=1001011`. The related `unit_data` row resolves `unit_id=100101` to Hiyori (`ヒヨリ`), and `chara_story_status` has `chara_id_1=1001` plus the localized unlock name.

For this verified prefix-1, seven-digit character-story format, the ID can therefore be displayed as `1 | 001 | 012`: prefix `1` is the Character Story category; prefix plus the next three digits yields the database `story_group_id=1001` (also matched by `chara_id_1)); the final three digits yield `love_level=12`. The actual character Unit ID is `requirement_id=100101`, not the three-digit segment `001`. The explorer verifies these segments against the row before labeling the layout as verified. Do not generalize this exact slicing to other story prefixes or database releases without matching their own schema fields.

### Integrity and coverage audit

The database updater checks SQLite `quick_check`, table count, Spine-required columns, and the required metadata families above before replacing the active database. In the GUI, **Audit Expected Tables** reports the actual table name, row count, columns, and missing fields for each category. **All DB Tables** lists the database's complete actual table inventory, including tables outside the curated search categories.

`unit_skill_data`, `skill_action`, and `seven_navi_comment` were verified in the supplied `PriconneMasterDatabase_10071800.db` and are now required by the updater's schema gate, including their key text/ID columns. The `unit_skill_data_rf` table is exposed as an optional release-specific mapping and is not required for older database releases. A green core audit means the listed required categories are present and structurally usable. It does **not** mean every one of the database's hundreds of tables has a dedicated curated category; the dynamic text-field discovery and full table inventory expose additional tables.

The complete search and audit run in a background worker to keep the GUI responsive. Results show their source table and complete row values, so column provenance remains visible. Automatic field discovery is heuristic and name-based: it helps surface uncurated candidates, but does not prove that every candidate contains player-facing dialogue or guarantee that a field with an unusual name is found. The All DB Tables inventory remains the authoritative view of the actual schema.

## Conversion Tools

| Asset type | Required tool | Output |
| :--- | :--- | :--- |
| Unity AssetBundles (.unity3d) | [UnityPy](https://github.com/K0lb3/UnityPy) | Images, TextAssets, storydata, and supported Unity objects |
| Audio archives (.awb) | [vgmstream](https://github.com/vgmstream/vgmstream) | .wav |
| Criware video (.usm) | [UsmToolkit](https://github.com/Rikux3/UsmToolkit) | .mp4 |

Install optional converters separately and select their executable paths in **Settings**. The GUI's Audio (vgmstream) and Video (UsmToolkit) status badges are clickable shortcuts to their respective upstream repositories. Raw downloads remain available when a converter is missing or conversion is disabled. The Settings tab has independent controls for parallel network downloads and parallel parsing/conversion processes. The latter defaults to 2 workers and can be set from 1 to 8.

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

# Use literal matching, a separate output folder, and four conversion workers
python kyouka_asset_explorer.py --manifest bg --bundle still_unit_1001 --literal --output ./downloads --convert --convert-workers 4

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

The runtime state files `versions.json` (detected TruthVersion cache) and `failed_tasks.json` (download retry records) are also stored beside the application, independent of the launcher's current working directory. On first access, a legacy copy in the current working directory is copied into the application folder and retained in its original location as a recovery copy.

### Game master database

The game database is obtained from [Robo Ninon's database endpoint](https://roboninon.win/db/download). The endpoint returns a versioned deobfuscated database filename (for example, `PriconneMasterDatabase_10071800.db`); this database version is independent of the game's CDN TruthVersion. The site's main page is [roboninon.win](https://roboninon.win/), which is the broader Robo Ninon service rather than merely a database download link.

`master.db` (the active canonical filename) is intentionally **not stored in this Git repository**; it is stored beside the application source, not in the selected asset output directory. The updater recognizes versioned `PriconneMasterDatabase_*.db` files placed beside the application as validated offline fallback candidates, records the snapshot version when adopting one, and still compares/downloads the remote version when Robo Ninon is reachable. No versioned database snapshot is currently present in the `main` branch, so a fresh offline installation without a local database or manually supplied snapshot must reach the remote endpoint once. The Metadata tab shows whether the local file exists and includes **Check / Download Latest**. That action checks the endpoint's HTTP metadata, validates any local copy, and downloads a new database only when it is missing or outdated. Downloads are staged and checked with SQLite `PRAGMA quick_check`, a minimum table-count check, and required metadata/Spine columns before activation. A previous database is preserved as `master.db.bak`; version, ETag, size, table count, and SHA-256 are recorded in `master.db.meta.json`. A valid local database remains usable when the remote endpoint is unavailable.

The Metadata Explorer searches the validated database and resolves selected records to candidate files in the current CDN manifests. The Spine Builder also reads `unit_data` and `unit_enemy_data` to resolve unit prefab and motion data. The browser exposes curated metadata families, an expected-table audit, a complete table inventory, and dynamically discovered comment/text-like fields; it does not claim that every SQLite table has a dedicated curated category.

Other runtime files include:

- versions.json — cached CDN TruthVersion values, stored beside the application.
- failed_tasks.json — retry records for failed downloads, stored beside the application.
- master.db — validated deobfuscated game database used by the Metadata Explorer and Spine Builder.
- master.db.meta.json — source/version and integrity metadata for the local DB.
- master.db.bak — previous DB preserved before a successful replacement.
- kyouka_log.txt — an activity log when exported from the GUI.

---

## Troubleshooting

**The GUI opens, but Unity extraction is unavailable.**  
Install the dependencies with python -m pip install -r requirements.txt. On Windows, Python 3.12 or 3.13 is recommended for UnityPy compatibility.

**Audio or video conversion is skipped.**  
Check that vgmstream or UsmToolkit is installed and that its executable path is configured in Settings. The original raw file is retained.

**A download fails repeatedly.**  
Check the activity log, verify your connection, and use the Failed Downloads tab to retry recorded files.

**TruthVersion detection can still fail when its sources are unavailable.**  
When no TruthVersion is pinned in Settings, the application attempts automatic detection using an upstream version endpoint and CDN manifest probes, then caches the result. You can enter a numeric TruthVersion manually in Settings when automatic detection is unavailable or returns an unexpected value. The application version (1.0.7) is separate from the game's CDN TruthVersion.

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
    max_convert_workers=2,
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

- **1.0.7** — isolate HTTP sessions per concurrent download worker and add regression coverage for worker-session separation and safe cleanup.
- **1.0.5** — previous PAE-temp application version.
- **1.0.6** — Kyouka Asset Explorer branding, English interface, Kyouka theme, splash and icon helpers, Help/About, creator support, and settings compatibility.

## Disclaimer

Princess Connect! Re:Dive, its game data, and associated trademarks belong to their respective owners. Use this utility responsibly and respect applicable laws, platform terms, and asset creators' rights.
