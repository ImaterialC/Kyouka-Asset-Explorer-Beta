# Kyouka Asset Explorer — Reverse-Engineering Research Notes

**Purpose:** Preserve research outcomes and uncertainty so a new AI agent does not repeat earlier work or turn an unverified lead into a product claim.  
**Reviewed repository baseline:** `main` at `42a0b1f66a0a2716f2a911e4c7a76959e2c331da`  
**Current application version:** 1.0.14

> This file is a research notebook, not an implementation specification. Re-check current TruthVersion manifests and source files before acting on historical observations.

## 1. Research question and user target

The user wants an asset-swap-oriented pipeline for Japanese Princess Connect! Re:Dive text, with XUnityAutoTranslate search/replace as a secondary method. The key unresolved question is not merely "which DB row has the string?" It is:

**Which exact file/object/data record is consumed by the game for this text, and can that source be safely edited and rebuilt?**

The main target families are Homescreen dialogue, Unit Skills/action text, Guildhouse chirps, Monster descriptions, and story text.

## 2. Master DB source map — observed in supplied snapshot

Supplied read-only sample:
- File: `master(2).db`
- Size: 52,756,480 bytes
- SHA-256: `63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e`
- The counts below describe this exact snapshot only. Always inspect the active DB schema and re-count before relying on them.

| Content | Table(s) / relation | Snapshot observation |
| :--- | :--- | :--- |
| Unit roster | `unit_data` | 465 rows |
| Homescreen | `unit_comments` | 4,659 rows; all 4,659 `description` values contain Japanese |
| Guildhouse | `room_unit_comments` | 9,373 rows; 9,372 `description` values contain Japanese |
| Skill slot mapping | `unit_skill_data` | 2,782 rows |
| Skill level replacements | `unit_skill_data_rf` | 72 rows |
| Skill metadata | `skill_data` | 8,192 rows; 7,668 Japanese-bearing cells across `name`, `description`, `name_jp`, `description_jp` |
| Skill action text | `skill_action` | 24,925 rows; 13,365 Japanese-bearing cells across `level_up_disp`, `description` |
| Monster descriptions | `unit_enemy_data` | 2,482 rows; 4,665 Japanese-bearing cells across `unit_name`, `comment` |
| Monster overrides | `enemy_comment_override` | 261 rows; all 261 `comment` values contain Japanese |
| Supporting source tables | `unit_profile`, `unit_background`, `story_detail`, `still` | 362, 356, 3,051, and 2,905 rows respectively |

Skill/action relationship audit in this same DB snapshot:
- 24,837 distinct non-zero action IDs were referenced from the skill/action relationships inspected.
- 24,813 referenced IDs had a matching `skill_action.action_id`.
- 24 IDs across 28 reference cells were unresolved in this snapshot.
- Do not guess those missing relationships or associate rows by nearby/numerically similar IDs.

The Master DB is an excellent original-string and relationship source. This does **not** prove those same text values are present in any particular CDN AssetBundle.

## 3. Known data-to-resource observations

The user's older repository `ImaterialC/PriconneAssetExtractor` documents a community resource map in its [README section "Community Q&A & Resource Mapping Reference"](https://github.com/ImaterialC/PriconneAssetExtractor/blob/main/README.md#community-qa--resource-mapping-reference). Treat it as a useful prior observation, not a guarantee for the current TruthVersion.

| Data family | Documented association | What it means / does not mean |
| :--- | :--- | :--- |
| Homescreen `unit_comments` | `soundmanifest`: `v/vo_cmn_<unit_id>.acb/.awb` | Supporting voice resources; the dialogue text itself is in Master DB in the documented map. |
| Guildhouse `room_unit_comments` | `soundmanifest`: `v/vo_room_<unit_id>.acb/.awb` | Supporting chirp voice; not proof that the text is in the audio bundle. |
| Unit Skills `skill_data` | `icon2_assetmanifest`: `a/icon_skill_<icon_type>.unity3d` | Skill icon association, not the skill description text itself. |
| Stories | `storydata2_assetmanifest`: `storydata_<story_id>.unity3d`; voice family `vo_adv_<story_id>` | Story scripts have a direct bundle family in that repository's documented map; verify the current manifest and actual internal objects. |
| Monster descriptions | No direct text-specific CDN mapping was documented | Do not invent a monster text bundle mapping from Unit/enemy/prefab number matches. |

Current Kyouka code is consistent with the important Homescreen/Guildhouse warning: `src/metadata_asset_links.py` explicitly says those dialogue strings are stored in Master DB and creates `vo_cmn_<unit_id>` / `vo_room_<unit_id>` queries scoped to sound manifests. Tests: `tests/test_metadata_asset_links.py`.

## 4. What current Kyouka lookup does — and does not do

### Implemented discovery path

- `src/metadata_asset_links.py` builds typed candidate queries from selected Master DB rows. Examples include Unit IDs, prefab IDs, skill IDs, action IDs, story IDs, and the known Homescreen/Guildhouse voice filename conventions.
- `iter_manifest_asset_matches()` queries manifest entries by their names through the manifest's `get_files(...)` interface. It does not read remote Unity object payloads from CDN manifests.
- The query role and explanatory evidence are retained so a filename hit is not relabeled as a proven semantic relationship.
- Once an AssetBundle is local, `src/dataminer.py` and `src/asset_bundle.py` can inspect supported Unity objects, build a content profile, and index readable text/object metadata in `src/asset_inventory.py`.
- `src/metadata_unity_links.py` compares DB Japanese strings against this **already indexed local Unity inventory** using exact string equality, and can report typed identifier-token matches separately.

### Consequence

There is no manifest-wide remote search that opens every CDN bundle and searches its serialized contents before download. For an unknown text family, the current workflow is candidate filename search → safe preview/download → local parser/inspection → index → exact text/ID cross-check. A content profile cannot reduce the number of `.unity3d` files sent over the network before the bundle is downloaded.

### Evidence cautions

- Filename match: candidate only.
- Typed numeric token inside object/container name: stronger object observation, but not semantic ownership.
- Exact Japanese string in a local Unity object: direct text occurrence, but shared strings or duplicated sources are possible.
- DB schema relationship: establishes a relation between DB rows, not necessarily between that DB row and a CDN bundle.
- Combined evidence must retain exact manifest/path/hash identity and still must not overclaim semantic ownership.

See `LEDGER.md` Sections 6, 8, and 9.

## 5. Supplied Unity sample — low-level container result only

Sample:
- File: `1236001.unity3d`
- Size: 19,623 bytes
- SHA-256: `25904609e52a037e1306dc36154223b9466950827c4f9cbaa1853b19fe1ae05c`

Verified at low level:
- UnityFS format version 8; player version `5.x.x`; engine version `0.0.0`; flags `0x243`.
- Info block LZ4HC: 65 compressed bytes → 91 decompressed bytes.
- One data block: 19,495 compressed bytes → 68,660 decompressed bytes.
- One CAB node: `CAB-0e2fbe1a9c86c0f832c572ee77946e2e`.
- Block data starts at offset 128 after the block-info alignment.
- SerializedFile header version 22; 4 serialized types; metadata size 4,941 bytes; data offset 4,992.
- Internal strings include `storydata_1236001.bytes`, `lipsync_1236001.asset`, and lip-sync record IDs `1236001000`–`1236001093`.

**Not verified:** UnityPy object enumeration, TextAsset payload extraction, decoded Japanese story text, edit/rebuild, or game acceptance of a modified output.

The local inspection environment was Python 3.13 without UnityPy installed; network/DNS prevented installing UnityPy there. The repository's CI installs UnityPy, but CI import/synthetic tests do not parse this specific sample. `src/config.py` currently sets `UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.58f2"`; test the real sample with the application's configured parser and record the exact UnityPy version and first failing stage. The sample reports engine version `0.0.0`, so fallback handling matters.

The observed offset alignment is consistent with the modern UnityFS block-info padding interpretation. There is no evidence here that the file is encrypted. Do not describe it as encrypted or fully parsed.

## 6. Historical manifest leads — NOT current confirmation

The older `PriconneAssetExtractor` manifest snapshot was version `10071600`. It recorded:

| Historical manifest candidate | Historical path | Historical size | Status |
| :--- | :--- | ---: | :--- |
| `masterdata_assetmanifest` | `a/masterdata_master_0003.cdb` | 14,944,321 bytes | Historical lead only; actual format/content not inspected here |
| `consttext2_assetmanifest` | `a/consttext_consttext.unity3d` | 194,924 bytes | Historical lead only; actual contents not inspected here |

These entries may be useful candidates to re-check in a **current live TruthVersion**. They are not evidence that the files still exist, have the same hash/size, or contain the user's target strings. In particular, do not assume a `.cdb` file is a Unity AssetBundle. Identify its magic/header and format independently before selecting a parser.

Other old-manifest families such as `unit2_assetmanifest`, `room2_assetmanifest`, `icon2_assetmanifest`, and `storydata2_assetmanifest` are contextual leads, not current target lists.

## 7. What is not yet known

- Which current TruthVersion asset(s) contain the runtime copies of Homescreen, Guildhouse, Unit Skill, and Monster text, if any.
- Whether those strings are stored in a shared master-data `.cdb`, a `.unity3d`, another packed file, or delivered/constructed through a different path.
- Whether the historical `consttext_consttext.unity3d` contains any relevant strings in current builds.
- Whether the supplied `1236001.unity3d` is parseable at UnityPy object level with the configured fallback and current UnityPy version.
- Which object types/TypeTrees are required to edit the target data without losing unknown fields.
- Whether a valid rebuilt file is accepted by the game.

Do not fill these gaps using numeric guesses or generic Unity assumptions.

## 8. Recommended next experiments

1. Resolve the current live TruthVersion; enumerate exact current manifest names, paths, hashes, and sizes for master-data, const-text, Unit, room, icon, and story families.
2. Compare candidates against the historical paths above without assuming the old manifest is current.
3. Acquire only a small, explicitly previewed sample set. Record the source TruthVersion, manifest, path, hash, expected size, and actual size.
4. Build/run the Parser Validation Lab described in `ROADMAP.md`: record each stage from container open through object enumeration, TextAsset decode, TypeTree access, and content extraction.
5. Use exact Japanese strings from the supplied DB as fingerprints against the **locally inspected** object contents. Record exact field path, Unity Path ID, object type, bundle hash, and the evidence class.
6. If a target is found, determine whether it can be edited and rebuilt losslessly. Begin with the smallest payload and prove that all unrelated object bytes/records remain unchanged.
7. Only then design a user-facing asset-swap operation for that specific format.

## 9. Sample data handling

The sample files were provided for analysis and should remain external test inputs unless redistribution permission is confirmed. Keep hashes and compact diagnostic reports in the repository; do not commit proprietary game files or raw extracted game assets. A synthetic fixture may be committed if it is independently created and has a clear licence/provenance.
