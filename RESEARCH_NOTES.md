# Kyouka Asset Explorer — Reverse-Engineering Research Notes

**Purpose:** Preserve research outcomes and uncertainty so a new AI agent does not repeat earlier work or turn an unverified lead into a product claim.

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

See [Unity pipeline — Content-aware Unity inspection and extraction](docs/ledger/UNITY_PIPELINE.md#content-aware-unity-inspection-and-extraction) and [Inventory and evidence](docs/ledger/INVENTORY_AND_EVIDENCE.md#unity-inventory-schema-and-provenance).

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

## 6. Current JP CDN manifest snapshot — TruthVersion 10071800

**Snapshot date:** 2026-12-02  
**TruthVersion source:** [redive.estertion.win/last_version_jp.json](https://redive.estertion.win/last_version_jp.json)  
**Manifest repository:** [esterTion/redive_master_db_diff](https://github.com/esterTion/redive_master_db_diff)  
**Manifest snapshot commit:** [`3253b6b85f1cbccc61602fba174b51f1c05b7c3f`](https://github.com/esterTion/redive_master_db_diff/commit/3253b6b85f1cbccc61602fba174b51f1c05b7c3f)  
**Version file blob:** `7100d6ad8c01dd1084377fc4062fceb3e33182e7` (`!TruthVersion.txt` contains `10071800`).

The manifest files in that commit contain these entries:

| Manifest | Path | Content MD5 (field 2) | CDN pool token (field 3) | Expected size | Observation |
| :--- | :--- | :--- | :--- | ---: | :--- |
| `masterdata_assetmanifest` | `a/masterdata_master_0003.cdb` | `70030f0182609d42e5ed6981a2003c7c` | `09a0933e0a0055cd` | 30,409,188 bytes | Current JP Master Data CDB candidate |
| `masterdata_assetmanifest` | `a/masterdata_master_0004.cdb` | `cb9938046b2f08303502fe1a3f177168` | `857a740bd1113507` | 112,844,800 bytes | Second current JP Master Data CDB candidate |
| `masterdata_assetmanifest` | `a/masterdata_master_0004.cdb.sig` | `3b049863334904e9cc6bfe7998eb768b` | `30abb23d2457dca9` | 256 bytes | Companion `.sig` entry; exact role is not verified |
| `consttext2_assetmanifest` | `a/consttext_consttext.unity3d` | `b4677e46e708872ed9f22d3033289fd8` | `eb262277b5d1cfc7` | 197,638 bytes | Current Unity bundle candidate; internal content not inspected |
| `unit2_assetmanifest` | `a/unit_chara_serif_100101.unity3d` | `961f33bb4792b88c1a08f6508d292e66` | `c39b0efedb5e9f7f` | 12,749 bytes | Unit/serif-named candidate; payload not inspected |
| `icon2_assetmanifest` | `a/icon_icon_skill_1001.unity3d` | `4aedc6fc74466977ef53ce20084c3e3e` | `6219ec695245275b` | 8,626 bytes | Skill icon candidate, not proof of skill description text |
| `room2_assetmanifest` | `room_emotion_icon_*`, `room_mixspine_*`, room Spine/animation families | See source manifest | See source manifest | Varies | Visual/animation-named candidates; payload not inspected |
| `storydata2_assetmanifest` | `a/storydata_1236001.unity3d` | `a618791b52d4ba9667bf4ac168b24e2b` | `27a21112a1a97372` | 19,623 bytes | Exact expected-size match for supplied `1236001.unity3d` sample |

Source manifest files:
- [`+manifest_masterdata.txt`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_masterdata.txt)
- [`+manifest_consttext2.txt`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_consttext2.txt)
- [`+manifest_unit2.txt`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_unit2.txt)
- [`+manifest_room2.txt`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_room2.txt)
- [`+manifest_icon2.txt`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_icon2.txt)
- [`+manifest_storydata2.txt`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_storydata2.txt)

### Direct target-table evidence in the JP TruthVersion 10071800 SQL snapshot

The full recursive Git tree for commit `3253b6b85f1cbccc61602fba174b51f1c05b7c3f` contains **2,024 hashed `v1_<hash>.sql` table exports** alongside the manifests (2,083 total files; tree SHA `1cd51f752df73b153cdd2864fcc35f738a32572e`; GitHub reports the recursive tree as not truncated). This count replaces the earlier partial root-directory listing count.

I inspected five specific SQL table exports from that commit. Each has a `CREATE TABLE` statement followed by `INSERT INTO` records. For these five exports, the number of INSERT rows matches the corresponding table row count in the supplied `master(2).db`, and at least one complete source record—including Japanese text and identifiers—matches exactly.

| User-facing text family | Semantic table inferred from schema/record matching | 10071800 SQL export | INSERT rows / columns | Exact matching sample evidence |
| :--- | :--- | :--- | :---: | :--- |
| Homescreen | `unit_comments` | [`v1_2d3c802...`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_2d3c80210d1a2d394afce49dd350281d0753b0a4275637e20abf6c34b27b5fff.sql) | 4,659 / 16 | `unit_id=100101`, `id=1001001`, and the Japanese Homescreen line beginning `みんなが笑顔でいてくれたら` |
| Guildhouse | `room_unit_comments` | [`v1_4277ab7...`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_4277ab78772940d1077ab778228c21e6ad649b0d02b869eaed13ba88cdadc5db.sql) | 9,373 / 9 | `unit_id=100101`, `id=1`, and the Japanese chirp beginning `ここに困ってる人は` |
| Unit Skill definition | `skill_data` | [`v1_252418e...`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_252418e9934d816798f32c28d29587a68f9b34003ccbaca9494d252b1669fe51.sql) | 8,192 / 48 | `skill_id=1001001`, `ヒヨリラッシュ`, and its Japanese skill description |
| Unit Skill action | `skill_action` | [`v1_24a9312...`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_24a9312c7e971f8f6f2875ac8905a3947de09f104a05003207d9dc5514fe941b.sql) | 24,925 / 21 | `action_id=100100101`, `物理ダメージ+{0}`, and `敵単体に{0}の物理ダメージ` |
| Monster description | `unit_enemy_data` | [`v1_6765820...`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_6765820aa815dae20c20c2c16a97cf9b6cd77574e674348ff3d246385b82b63e.sql) | 2,482 / 13 | `unit_id=200100`, `ウキキー`, and the complete monster comment |

The obfuscated SQL filenames do not expose semantic table names. The five semantic identities above were inferred by matching row count, column count/order, typed identifiers, and exact full source rows against the supplied deobfuscated DB. They were not guessed from a filename nor taken from the old `redive/nameMap.json`.

That old `nameMap.json` in `esterTion/unity-texture-toolkit` was last updated in commit `b6ac05dd58de3d43b32a80b556f95867d544e01e` on 2024-02-20; its hash names do not directly map to these 10071800 SQL filenames. Do not apply the 2024 map as if it were the current schema map.

**What this establishes:** the published JP 10071800 dataset includes Master Data table exports with direct matching Homescreen, Guildhouse, Skill definition/action, and Monster text records. This is dataset-level evidence beyond the older supplied DB sample. It strongly supports that the texts are represented in Master Data rather than requiring four separate category-specific Unity AssetBundles.

**What it does not establish:** the exact raw 10071800 `masterdata_master_0003.cdb` binary was not acquired/decrypted in this environment. The same repository commit publishes the current CDB manifest and SQL exports; recent JP tool/game-source research ties `0003` to `manifest/master.mdb`. However, direct reproduction of the exact CDB → SQLite → SQL-export chain was not performed here. Matching table counts and selected complete records does not prove that every row/table is identical.

The supplied sample's `enemy_comment_override` table (261 rows) has not yet been mapped to a separate 10071800 SQL export. The core Monster description table `unit_enemy_data` is directly matched.

### Manifest hash semantics and Kyouka integrity gap

The JP manifest rows have two distinct hash-like values. This is not merely naming preference:

- Field 2 is the full 32-hex MD5 used to validate downloaded bytes.
- Field 3 is the CDN pool path token used to construct `/dl/pool/AssetBundles/{token-prefix}/{token}`; it is 16 hex characters in this snapshot and is not interchangeable with the content MD5.

This interpretation is directly confirmed by the independent [`esterTion/unity-texture-toolkit` JP updater](https://github.com/esterTion/unity-texture-toolkit/blob/138aa6a9bda38a98dc247942cfb4ab1d4026619f/redive/main.php): it selects the `masterdata_master_0003.cdb` row, uses field 2 as the expected MD5, field 3 as the pool path token, downloads from `/dl/pool/AssetBundles/{token-prefix}/{token}`, and rejects the result unless both the exact byte size and `md5(downloadedBytes)` match. It then invokes `Coneshell_call.exe -cdb master.cdb master.mdb`, opens `redive.db` with PDO SQLite, enumerates `sqlite_master`, and exports table SQL/data. That is a documented JP data-mining pipeline for `0003`; it does not establish `0004` handling or current binary success in this session.

**Historical implementation gap (before PR #33):** the previous parser unpacked `path, _old_hash, new_hash, _, size`, discarded field 2, and retained only the field-3 pool token in `AssetBundle.hash`. The previous downloader verified size but not field-2 MD5, so same-size incorrect bytes could pass its check. This finding is retained as history, not current implementation status. PR #33 has since added a separate `AssetBundle.content_md5` and streaming MD5 verification; see the implementation follow-up below. The evidence distinction remains important: `AssetBundle.hash` is the CDN pool token, not the byte-level content digest.

This is a separate implementation gap from CDB decryption. Before using Kyouka to acquire a research sample, independently compute the downloaded file's MD5 and compare it to field 2, as well as checking its expected size. A future reliability change should preserve both values with distinct names and verify the content MD5 during download/indexing.

### Implementation follow-up — AssetBundle byte integrity (PR #33 merged)

The finding above describes the pre-1.0.16 implementation. PR #33 (merged in application 1.0.16 at commit `f5a63a206e68dc8c079f92c62931d28405a8ea3c`) preserves field 2 as `AssetBundle.content_md5` and field 3 as the CDN pool token in `AssetBundle.hash`. The pool token still constructs the download URL; the full MD5 is streamed and checked with the expected size before the raw file is atomically installed. Normal `DownloadMode.SKIP` rechecks cached bytes against both values; `SKIP_ANY` intentionally remains a speed-first bypass. Sound/movie download behavior is unchanged. This code change closes the AssetBundle transport-integrity gap only: it does not parse or rebuild CDB files, prove a CDB writer, or enable generic asset swapping. See `tests/test_manifest_integrity.py`, [Download pipeline — Manifest types](docs/ledger/DOWNLOAD_PIPELINE.md#manifest-types), and [Engineering History — PR #33](docs/history/ENGINEERING_HISTORY.md#22-assetbundle-byte-integrity-verification-pr-33-merged).

### Interpretation

- The two `.cdb` files are **confirmed current manifest entries** for TruthVersion 10071800. This is stronger than the previous 10071600 historical lead.
- The older 10071700 manifest snapshot listed only `masterdata_master_0003.cdb`; the 10071800 snapshot lists both `0003` and `0004`, plus a 256-byte `.sig` companion. This is an observed manifest-layout difference; it does not prove the second file is a partition, an update delta, or a signature until the binary/header relationship is inspected.
- Do not assume the `_0004` filename suffix means Coneshell V4. It is a resource filename suffix, not a verified protocol version.
- `unit_chara_serif_100101`, skill icon, and Room entries are candidate/supporting resource names only. Their contents have not been inspected.
- The story manifest entry has the same expected size as the supplied sample; this confirms a manifest identity/size match, not successful object parsing.
- Kyouka's own manifest parser reads the manifest's path/hash/size fields and creates AssetBundle metadata from them. It still does not inspect remote objects before download.

**Critical limitation:** The current `masterdata_master_0003.cdb`, `masterdata_master_0004.cdb`, and const-text bundle binaries were **not acquired** in this research run. Direct CDN fetch attempts failed because the runtime could not resolve the CDN host; web access returned an internal fetch error. This is an environment/access failure, not evidence that the manifest entries are missing or invalid. No current CDB header, payload, or decoded table inventory has been inspected.

## 7. CDB / Coneshell format research — historical protocol evidence, not current-file validation

### What is supported by community documentation

The 2018 reverse-engineering article by esterTion describes Priconne's `.cdb` as a "crypted database": Cygames applies custom encryption and compression, then exposes the result through SQLite's VFS; after extraction, the payload is a standard SQLite3 database. The article also links a Brotli-compressed deobfuscated JP database and the JP TruthVersion endpoint:

- [esterTion — Priconne R 1.6, CDB, network encryption and coneshell.dll](https://estertion.win/2018/08/%E3%83%97%E3%83%AA%E3%82%B3%E3%83%8DR-1-6-%E4%B8%8E-cdb%E3%80%81%E9%80%9A%E4%BF%A1%E5%8A%A0%E5%AF%86-%E4%B8%8E-coneshell-dll/)
- The "crypted database" expansion is the author's interpretation, not an official Cygames format specification.

A separate historical implementation, [`MightyZanark/PriconneUtils`](https://github.com/MightyZanark/PriconneUtils/blob/master/scripts/DBCheck.py), downloads a Master Data manifest hash, writes `master.cdb`, then runs:
```text
Coneshell_call.exe -cdb master.cdb "database/master.db"
```
Its checked-in config uses TruthVersion 10054800. This demonstrates a historical CDB-to-SQLite extraction workflow; it does **not** prove compatibility with the current 10071800 CDB files.

### Open-source Coneshell implementation inspected

[LukeFZ/LibConeshell](https://github.com/LukeFZ/LibConeshell) is MIT-licensed and documents:
- Coneshell V2: magic `C0DE0002`;
- Coneshell V3: magic `C0DE0003`;
- Coneshell V4: no message magic, with LZ4 compression in the message protocol.

More precise source inspection is necessary to avoid overclaiming:

- `ConeshellV2.cs` contains a `DecryptVfs()` implementation for VFS header magic `0x02007ADA`, with AES-GCM decryption, LZ4 decompression, and signature verification support.
- `ConeshellV3.cs` overrides `DecryptVfs()` for VFS header magic `0x03007ADA`, including a preprocessing step before the shared decryption routine. Its implementation accepts a VFS certificate for signature verification.
- `ConeshellV4.cs` implements request/response message encryption and decryption. It does **not** expose `DecryptVfs()` or `EncryptVfs()` in the inspected source. Therefore the README's V4 support must not be interpreted as proof of V4 CDB/VFS support.
- No `EncryptVfs()` writer was found in the inspected V2/V3/V4 source. This library therefore gives us a possible **reader/decryptor lead**, not a demonstrated modified-CDB writer.
- The checked-in V2/V3/V4 unit tests exercise message request/response round trips. They do not demonstrate decrypting or rebuilding either current CDB file.

Relevant source files:
- [`ConeshellV2.cs`](https://github.com/LukeFZ/LibConeshell/blob/master/LibConeshell/ConeshellV2.cs)
- [`ConeshellV3.cs`](https://github.com/LukeFZ/LibConeshell/blob/master/LibConeshell/ConeshellV3.cs)
- [`ConeshellV4.cs`](https://github.com/LukeFZ/LibConeshell/blob/master/LibConeshell/ConeshellV4.cs)
- [`ConeshellV2Tests.cs`](https://github.com/LukeFZ/LibConeshell/blob/master/LibConeshell.Test/ConeshellV2Tests.cs), [`ConeshellV3Tests.cs`](https://github.com/LukeFZ/LibConeshell/blob/master/LibConeshell.Test/ConeshellV3Tests.cs), and [`ConeshellV4Tests.cs`](https://github.com/LukeFZ/LibConeshell/blob/master/LibConeshell.Test/ConeshellV4Tests.cs).

If code from LibConeshell is reused, preserve its MIT copyright/license notice. Do not assume the current CDB's VFS header is V2 or V3 until the actual first bytes and layout are inspected.

### Recent JP client/tool implementation cross-check — commit 2026-11-29

A recent public project, [`cc004/PCRCalculator`](https://github.com/cc004/PCRCalculator), has latest inspected commit [`8dfb8221512fc6a6101b57940ffa2905c134962b`](https://github.com/cc004/PCRCalculator/commit/8dfb8221512fc6a6101b57940ffa2905c134962b), committed 2026-11-29.

Two distinct source observations are relevant:

1. Its JP `Assets/Scrips/AssetManager.cs` builds the JP manifest URL under `/Jpn/AssetBundles/Windows/`, resolves `a/masterdata_master_0003.cdb`, constructs `ConeshellV3.FromTally(Guid.Empty, tally)`, then calls `DecryptVfs(encrypted)`. Its pool download pattern is `/dl/pool/{class}/{hash-prefix}/{hash}`.
2. Its decompiled `Assets/Scrips/Elements/MasterDataManager.cs` defines `CDB_ASSET_NAME = "a/masterdata_master_0003.cdb"` and shows the original game path calling `OpenCustomVFS("manifest/master.mdb", ... LoadFileToBytes(CDB_ASSET_NAME))`.

The first is concrete evidence that a JP client-side tool recently used a Coneshell V3 reader to decrypt the `masterdata_master_0003.cdb` resource. The second ties the same resource name to the game's Master Database VFS path. This strongly supports the CDB → Master DB path for file `0003`.

**Version boundary:** the inspected commit is dated 2026-11-29, shortly before this research snapshot, and its AssetManager accepts a manifest version dynamically. However, its source references `masterdata_master_0003.cdb` only; it contains no `masterdata_master_0004.cdb` handling. It does not by itself prove what the newly listed 10071800 `0004` file contains or how the client consumes it.

**Integrity caveat:** the PCRCalculator repository has a custom `MZQ Noncommercial and Source-Sharing License 1.0`, not MIT. Treat it as a research reference only. Do not copy its source, hard-coded tally material, or decompiled client code into Kyouka without a separate license review. The inspected shared VFS decoder has its RSA signature-verification block commented out, while AES-GCM authentication is still performed. A reader which skips/does not enforce the publisher signature is not proof that the game will accept a rebuilt file.

Relevant source links:
- [JP AssetManager.cs](https://github.com/cc004/PCRCalculator/blob/8dfb8221512fc6a6101b57940ffa2905c134962b/Assets/Scrips/AssetManager.cs)
- [Decompiled MasterDataManager.cs](https://github.com/cc004/PCRCalculator/blob/8dfb8221512fc6a6101b57940ffa2905c134962b/Assets/Scrips/Elements/MasterDataManager.cs)
- [ConeshellV3.cs](https://github.com/cc004/PCRCalculator/blob/8dfb8221512fc6a6101b57940ffa2905c134962b/Assets/Scrips/ConeshellV3.cs)
- [Repository license](https://github.com/cc004/PCRCalculator/blob/8dfb8221512fc6a6101b57940ffa2905c134962b/LICENSE)

A separate `AssetManagerCN.cs` in the same repository loads a `.unity3d` TextAsset master database. That is a different CN path and must not be confused with the JP `.cdb` path in `AssetManager.cs`.

### Independent `Coneshell_call` source inspection — a reader, not a CDB writer

The same JP extraction project, [`esterTion/unity-texture-toolkit/redive/Coneshell_call/main.cpp`](https://github.com/esterTion/unity-texture-toolkit/blob/138aa6a9bda38a98dc247942cfb4ab1d4026619f/redive/Coneshell_call/main.cpp) (blob SHA `cfa3a0588976d2cd12565aa1aefff1f89beb5374`), provides the most concrete command-line implementation examined so far.

Observed source behavior:

1. It loads an external `coneshell.dll` with `LoadLibraryA("coneshell.dll")`, then obtains Cygames Coneshell function pointers from the DLL's `_fx00` export.
2. It declares pointers annotated as `Pack`, `Unpack`, `DecompressUnpacked`, `ResetContext`, `OpenCustomVFS`, `CloseVFS`, `InitializeContext`, `GetPackedSize`, and `GetUnpackedSize`.
3. Its only implemented CLI mode is `-cdb <input> <output>`. With a CDB whose fourth byte is version `3`, it performs a pre-key/header transformation and changes that version byte to `2`; version `2` proceeds directly; any other value returns an error.
4. It calls `OpenCustomVFS(cdbBytes, cdbSize, "master.mdb")`, reads the plaintext database size from the returned VFS structure at offset `0x58`, reads its payload from offset `0x1000`, and writes those bytes to the output path.
5. The source returns immediately after writing the plaintext `.mdb`. The later SQLite-backup block beneath that return is unreachable in this mode.

**What this proves:** an independent JP tool has a concrete V2/V3 CDB-to-plaintext-MDB extraction path based on the game-provided Coneshell DLL. This corroborates the CDB reader route beyond a high-level README or a message-protocol unit test.

**What it does not prove:** this source does not implement a reverse path from modified SQLite back into a CDB. Although the function table declares a `Pack` pointer, the `-cdb` path does not call it; the `Pack` pointer alone is not evidence of a CDB writer. There is no command-line `-pack` mode, no modified-database VFS build, no output CDB serialization, no publisher-signature generation/verification path, and no companion `.sig` handling in this source.

**Dependency/licensing boundary:** the repository source has an MIT license, but `main.cpp` loads a separate `coneshell.dll` whose header comments identify it as Cygames code. The source license does not grant rights to redistribute or bundle that proprietary DLL. Do not copy the DLL or the two checked-in `coneshell_cdb_ver2.7z` / `coneshell_cdb_ver3.7z` archives into Kyouka without independently reviewing their contents and permissions. Reusing the MIT-licensed wrapper source still requires retaining its copyright/license notice; it does not make the DLL itself open source.

Source files:
- [`main.cpp`](https://github.com/esterTion/unity-texture-toolkit/blob/138aa6a9bda38a98dc247942cfb4ab1d4026619f/redive/Coneshell_call/main.cpp)
- [`redive/main.php` — JP manifest fetch, MD5+size verification, and `-cdb` invocation](https://github.com/esterTion/unity-texture-toolkit/blob/138aa6a9bda38a98dc247942cfb4ab1d4026619f/redive/main.php)
- [repository `LICENSE`](https://github.com/esterTion/unity-texture-toolkit/blob/138aa6a9bda38a98dc247942cfb4ab1d4026619f/LICENSE)

### What the current evidence establishes

The user's original uncertainty is now substantially resolved **at the current JP SQL-dataset level**:

- Homescreen `unit_comments`, Guildhouse `room_unit_comments`, Skill `skill_data`/`skill_action`, and Monster `unit_enemy_data` each have direct complete-record matches in the SQL table exports published alongside the JP TruthVersion `10071800` manifest.
- For each inspected export, its INSERT row count matches the corresponding supplied `master(2).db` table count, and a specific record with identifiers and Japanese text matches exactly. See the preceding evidence table and source links.
- The same 10071800 repository commit lists Master Data CDB files. A recent JP implementation decrypts `masterdata_master_0003.cdb` with Coneshell V3, and decompiled JP game code routes that same resource name to `manifest/master.mdb`.

The strongest current conclusion is: **these texts are represented as Master Data database records in the JP 10071800 dataset. The likely replacement target is the Master Data/CDB path, not four separate category-specific `.unity3d` bundles.**

The raw 10071800 CDB binary has not been acquired/decrypted in this runtime, so exact byte provenance from `masterdata_master_0003.cdb` to the SQL exports has not been independently reproduced. The supplied `master(2).db` has `PRAGMA user_version=0` and `application_id=0`, with no embedded TruthVersion marker. Matching selected rows and counts do not prove full-table equality or that the supplied DB sample is exactly release 10071800.

**Asset swapping is still not solved.** A reader/decryption path is evidenced for `0003`, but a safe CDB writer/repack path, publisher-signature/certificate handling, companion `.sig` behavior, and game acceptance of modified output remain unverified.

### Direct binary access status

A direct retrieval of current CDB files was attempted using the manifest's download hashes and the historical JP CDB URL pattern. The runtime's DNS lookup for the CDN failed (`Temporary failure in name resolution`), while web retrieval of the binary endpoint returned an internal fetch error. Therefore:
- current 10071800 `0003/0004` CDB bytes: not acquired in this execution environment;
- a late-November 2026 JP community implementation uses Coneshell V3 to decrypt `0003`, but its resulting DB contents have not been re-run against the 10071800 binary here;
- current `0004` handling: not found in the inspected recent JP code;
- raw CDB payload: not acquired/decrypted here; the five 10071800 SQL table exports are direct dataset-level evidence, but byte provenance from the current CDB has not been independently reproduced;
- full-table equality of the SQL exports and `master(2).db`: not exhaustively compared;
- any valid current CDB writer/repack/signature-generation path: not found or verified. The inspected `Coneshell_call/main.cpp` implements `-cdb` extraction only; its declared `Pack` pointer is not called by that path.

Do not report this as a 404, an invalid CDB, or proof that the files are inaccessible to the user's own machine/network.

## 8. What is not yet known

- Whether current TruthVersion 10071800 `masterdata_master_0003.cdb` and `masterdata_master_0004.cdb` can be decrypted with the VFS version implemented in existing community code.
- Whether the two current CDB entries represent separate database portions, one base plus one supplemental file, or another arrangement; the manifest alone does not establish this.
- Whether the 256-byte `masterdata_master_0004.cdb.sig` file is used for CDB validation/signature and how it relates to the two CDB resources.
- Whether the current extracted SQLite tables/rows exactly match the supplied `master(2).db` sample or a current deobfuscated database dump.
- Whether any target text is duplicated in `consttext_consttext.unity3d`, Unit/Room/Skill visual bundles, or other current assets.
- Whether the supplied `1236001.unity3d` is parseable at UnityPy object level with the configured fallback and current UnityPy version.
- Which object types/TypeTrees are required to edit the target data without losing unknown fields.
- Whether a current CDB can be safely re-encrypted/repacked after one controlled record edit. The inspected `Coneshell_call` source provides extraction only, not this writer path.
- Whether a valid rebuilt file is accepted by the game.

Do not fill these gaps using numeric guesses or generic Unity assumptions.

## 9. Recommended next experiments

1. **Dataset-level text presence is confirmed:** Section 6 contains exact record matches for Homescreen, Guildhouse, Skill definition/action, and Monster in the 10071800 SQL snapshot. Re-resolve the live TruthVersion before repeating the experiment.
2. Acquire the exact current Master Data CDB files from a network environment that can reach the JP CDN. Verify downloaded sizes against 30,409,188 and 112,844,800 bytes; record SHA-256 in addition to manifest hash. Do not acquire entire manifest families.
3. Inspect the CDB header/magic and identify which VFS version applies. Test the candidate V2/V3 decryptor with real CDB input only after checking its required device/version keys and certificate inputs. Do not assume the filename suffix `0004` is a Coneshell version.
4. Determine what the 256-byte `.sig` companion represents by inspecting the real CDB format/source protocol; do not discard or regenerate it speculatively.
5. Extract the current CDB payload to a SQLite file (or document the exact failure stage). Run SQLite integrity/schema checks and compare the target tables with the five 10071800 SQL exports and the supplied deobfuscated DB. Verify the direct CDB → SQLite → SQL-export chain rather than inferring it only from the co-located files.
6. Test `consttext_consttext.unity3d` as a separate Unity candidate. Open it with UnityPy, enumerate object types, extract TextAssets/TypeTrees, and search exact Japanese source fingerprints.
7. For Unit/Room/Icon bundles, inspect a small, user-scoped sample set and record exact object/field evidence; filename names alone remain candidates.
8. Keep story bundle parsing separate: the supplied `1236001.unity3d` is size-matched to the story manifest entry, but object-level extraction remains unverified.
9. Before designing any editor, prove a reader → one-record edit → writer/repack round trip for the actual format. Preserve unrelated records/bytes, verify output independently, and test game/runtime acceptance separately.

## 10. Sample data handling

The sample files were provided for analysis and should remain external test inputs unless redistribution permission is confirmed. Keep hashes and compact diagnostic reports in the repository; do not commit proprietary game files or raw extracted game assets. A synthetic fixture may be committed if it is independently created and has a clear licence/provenance.

---

## 11. Public `redive_jp.db` mirror — historical listing lead and current index check

**Evidence label:** Historical-lead / current directory metadata observed; database contents unverified.

The public reference is the mutable URL:

- Database: [https://redive.estertion.win/db/redive_jp.db](https://redive.estertion.win/db/redive_jp.db)
- Compressed variant: [https://redive.estertion.win/db/redive_jp.db.br](https://redive.estertion.win/db/redive_jp.db.br)
- Directory index: [https://redive.estertion.win/db/](https://redive.estertion.win/db/)
- JP version endpoint: [https://redive.estertion.win/last_version_jp.json](https://redive.estertion.win/last_version_jp.json)
- Resource/API listing: [https://redive.estertion.win/api.htm](https://redive.estertion.win/api.htm)

### Date and version reconciliation

- The earlier listing snapshot reported by the 28 October 2026 lead showed `redive_jp.db` at **28-Oct-2026 01:30**, size **55,107,584 bytes**. This is a historical directory observation, not a retained immutable database artifact.
- The directory index was re-opened on 3 December 2026. It now reports `redive_jp.db` modified **30-Nov-2026 11:01**, size **112,132,096 bytes**, and `redive_jp.db.br` modified **30-Nov-2026 11:02**, size **18,623,597 bytes**. This newer listing is compared with the reported CDB output in Section 12.
- The JP API endpoint currently returns `TruthVersion=10071800`, `hash=70030f0182609d42e5ed6981a2003c7c`, and `PrefabVer=10046900`.
- The mirror's modification timestamp is not a TruthVersion. The API endpoint and directory listing are separate metadata sources; their co-existence does not prove that the mutable SQLite file is byte-for-byte derived from `masterdata_master_0003.cdb` or from the 10071800 SQL export repository.

### What this establishes

- The October 28 lead was relevant: the same public JP DB filename existed with a listing timestamp and size at that time.
- The direct URL now points to a later-listed file from 20 November. Do not treat the October 28 size/date as the current file identity.
- The public API exposes the current JP TruthVersion separately from the DB link. This gives a useful comparison lead for a controlled schema/data audit.

### What remains unverified

- The current `redive_jp.db` and `.br` bytes were not downloaded or hashed in this research run. On 2 December 2026, a direct HTTPS retrieval attempt for `redive_jp.db` failed with `URLError: [Errno -3] Temporary failure in name resolution`; the browser's direct binary-link open was also inaccessible. This is an environment DNS/access failure, **not** evidence that the file is missing, invalid, or corrupt. The directory index and JSON version endpoint remain readable.
- No SQLite header, `PRAGMA user_version`, `application_id`, schema inventory, row counts, or target records from the current mirror have been inspected here.
- No immutable archive URL or 28 October byte-for-byte snapshot was established.
- No direct provenance chain from this mirror to the 10071800 CDB resource or the hashed SQL exports has been reproduced.

### Next controlled experiment

1. Retrieve the current DB and compressed variant from a network environment that can reach `redive.estertion.win`; keep the files outside the repository unless redistribution rights are confirmed.
2. Record retrieval UTC time, actual size, SHA-256, and (for `.br`) decompression tool/version and decompressed SHA-256.
3. Inspect SQLite `quick_check`, `user_version`, `application_id`, schema/table inventory, and selected exact records in read-only mode.
4. Compare target tables against the supplied `master(2).db` and the 10071800 SQL exports by exact schema and row values. Report table-by-table matches and differences; do not infer complete equality from a few rows.
5. Keep the result labelled as a public mirror comparison until the DB-to-CDB provenance is independently demonstrated.

## 12. Proposed UI discovery research — CDN and Master DB folder trees

**Status: proposed next-update research only.** No hierarchical folder-tree browser is currently implemented. This note records the target and acceptance boundaries so a future AI agent does not mistake the idea for an existing feature.

### CDN tree

- Build the hierarchy from original path metadata in manifests for the active TruthVersion. AssetBundle records retain `raw_path`; audio/video entries retain their source manifest path. Do not build a CDN tree from local download directories, which use a separate category layout.
- Discover actual path segments and counts from the loaded manifest index. The currently known roots are `a/`, `v/`, `b/`, `s/`, and `m/`, but do not hardcode these as the only possible future roots.
- Lazy-load branches and show target/manifest counts at each node. Selecting a folder should copy its exact prefix into the Download CDN Path filter and require Preview before download.
- Keep tree construction metadata-only: do not download all Unity bundles or inspect their inner Unity objects simply to populate a path tree. Explain that path counts and Bundle Content object counts describe different stages.

### Master DB tree

- Generate its hierarchy from the validated local SQLite schema, not from hardcoded provider-specific table names or an assumed third-party export list.
- Discover tables, columns, indexes, foreign keys, and safe count metadata read-only. Use verified relationships when grouping; do not infer hierarchy only from similar table names.
- Load table details and result samples on demand with bounded paging. Avoid materializing whole large tables in GUI memory.
- Keep the configured provider independent: Robo Ninon and Custom URL databases should use the same schema-discovery path; optional/missing tables must be reported rather than silently hidden.

### Shared UI and acceptance criteria

- The trees may share expand/collapse, search, selection, count indicators, context-menu conventions, and keyboard navigation, but remain different backends: CDN = manifest path graph; Master DB = SQLite schema/relationship graph.
- Tree selection must hand off to existing Download filters or Metadata search without starting a download/query unexpectedly.
- Provide lazy-load placeholders, progress/cancel for remote manifest refresh, clear empty/error states when Master DB is absent or TruthVersion is not loaded, and a non-tree fallback.
- Benchmark startup cost, expansion latency, memory, and readability at the minimum supported window size. Design for discovery without forcing a taller layout into every workflow.


## 12. Current CDB 10071800 experiment and independent red-team review

Qwen1 reports a successful Windows 10071800 0003.cdb download/decryption, SQLite integrity check, and embedded RSA verification. An independent GPT red-team review agrees with the source-level V2/V3 reader analysis and the distinction between RSA publisher-signature verification and AES-GCM authentication, but explicitly did not independently execute the current CDB binaries. The project lead independently inspected the pinned source code and current version endpoint but could not download the current CDB or mirror database in this runtime.

The public redive_jp.db directory index now lists 112,132,096 bytes (30-Nov-2026), exactly the length Qwen reports for its decrypted SQLite output. Equal size is only a correlation: the mirror bytes have not been downloaded/hashed or compared. Qwen also reports platform-specific manifest MD5/pool-token identities; always record platform separately. 0004.cdb and its 256-byte .sig companion remain opaque. No writer or game-acceptance path is demonstrated. The full evidence table, hashes, pinned source links, licensing boundary, and required reproducibility work are recorded in [CDB 10071800 research synthesis](docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md).

**Evidence rule:** Qwen's binary result is researcher-reported until its exact clean-room script and dependencies are supplied and the same input SHA-256 is independently reproduced. This does not change Kyouka's implementation status: no CDB reader/writer is present in the application.


---

## 13. Coneshell V3 Qwen2 implementation audit — source-valid core, unsafe CLI (2026-12-04)

**Primary audit:** [Coneshell_V3_Qwen2_Code_Audit.md](https://github.com/ImaterialC/Kyouka-Reference/blob/main/Coneshell_V3_Qwen2_Code_Audit.md)  
**Design reconciliation:** [2neon.txt — corrected Phase A and Phase B gate](https://github.com/ImaterialC/Kyouka-Reference/blob/main/2neon.txt)  
**Disposition:** **NOT READY FOR KYOUKA INTEGRATION.** This is a static implementation audit, not an independent CDB replay.

### What the audit source-verified

Against pinned [LukeFZ/LibConeshell commit d73320b1183b6e6b7c5535734f0498bbcc7dc0e1](https://github.com/LukeFZ/LibConeshell/tree/d73320b1183b6e6b7c5535734f0498bbcc7dc0e1), the supplied Python implementation substantially matches the Coneshell V3 cryptographic layout:

- Raw header is 316 bytes; ciphertext begins at byte 316.
- The V3 AES-128 key is derived from the four header transform constants; it does not depend on tally/certificate material.
- The nonce is 16 bytes and AAD is 8 bytes; the GCM tag and embedded 256-byte RSA signature have separate roles.
- The RSA input is exactly 20 bytes: GCM tag[16] followed by LE32(ciphertext_length - 4). It is passed directly to the PKCS#1 v1.5 SHA-1 prehashed API. Do not hash those 20 bytes again and do not describe the input as SHA1(tag || length).

These are source-level algorithm observations. They do not establish that the reported real CDB result is independently reproduced or that the supplied CLI is safe.

### Qwen-reported Windows sample — not independently reproduced

Qwen reports the Windows JP TruthVersion 10071800 a/masterdata_master_0003.cdb identity/result:

| Measurement | Qwen-reported value |
|---|---|
| Input size | 30,506,739 bytes |
| Input MD5 | 94cbee8de322e37c14764107de642741 |
| Input SHA-256 | 6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473 |
| Decrypted SQLite size | 112,132,096 bytes |
| Output SHA-256 | e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d |
| RSA / GCM / SQLite | RSA reportedly valid; AES-GCM reportedly authenticated; SQLite quick_check reportedly ok |

The second-pass auditor did not have the raw CDB, the 524-byte tally / 472-byte certificate, or the exact input bytes and therefore did not independently replay the run. The final cleaned-up code also was not re-run against the full sample according to the report. All values above remain **RESEARCHER-REPORTED**.

Do not confuse this Windows row with the separately reported iOS manifest row (30,409,188 bytes, MD5 70030f0182609d42e5ed6981a2003c7c, pool token 09a0933e0a0055cd). Android, iOS, and Windows entries at the same TruthVersion have different hashes/pool tokens. Keep platform with every sample identity.

### Integration blockers found in the supplied Python CLI

The audit found fail-open behavior that blocks integration:

- Expected input and output SHA-256 mismatches are recorded as booleans but do not stop execution.
- Missing certificate silently skips RSA unless the explicit skip flag is supplied. Invalid RSA and explicit skip can still return exit code 0.
- Output is written before RSA and SQLite validation; a failed later stage can leave a misleading artifact.
- Non-SQLite plaintext and some SQLite validation failures can be reported without a failed exit status.
- The decompression prefix is read as unsigned while the reference reads signed little-endian Int32.
- The LZ4 decoder has no in-loop output ceiling or expansion-ratio limit.
- Input/output/report/certificate/tally path collisions, symlinks, overwrite policy, and atomic promotion are not adequately protected.
- Certificate-to-PEM derivation differs from source in final-byte handling and has no certificate-transform test. Output ordering / reversal parity remains an explicit Phase B check.

The eight supplied synthetic tests are useful smoke tests, but their pass count is Qwen-reported and they do not test the production CLI failure matrix, real certificate transform, path safety, bounded decompression, real SQLite validation, or Windows filesystem behavior.

### SQLite inventory discrepancy

The Qwen report describes 2,024 hashed v1_* tables plus sqlite_stat1. The public 10071800 SQL export tree contains 2,030 SQL files: 2,024 hashed exports plus six named exports (visual_customize, voice_group, voice_group_chara, vote_data, vote_info, vote_unit).

This is a real export-file inventory discrepancy, not proof that six tables are missing from 0003.cdb or stored in 0004.cdb. Resolve it by matching each named export to the extracted table schema and full row multiset, including duplicate multiplicity, NULLs, and SQLite storage classes. Until then, keep mappings unresolved. Qwen's reported single full-table match for unit_comments remains separate from row-count-only matches.

### Phase B gate and implementation boundary

Track the work in [Kyouka Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100). Before any CDB source/dependency integration, require:

1. A revised exact Qwen package with all P0 fail-closed, bounded-memory, SQLite, and path-safety fixes, plus pinned dependencies and complete CLI outcome tests.
2. P1 source parity and certificate-transform fixes/tests.
3. An independent second-pass review against the pinned LibConeshell source.
4. Independent reacquisition and replay of the exact Windows input/output identities above, with RSA and AES-GCM statuses reported separately.
5. Complete SQLite schema inventory and reconciliation of all six named SQL exports.
6. Explicit GPT-6 authorization for Phase C against then-current main SHA and next patch version.

Until all gates pass, Kyouka's CDB reader remains **Not implemented**, .cdb remains unsupported in Parser Validation Lab, and no CDB reader/writer, editor, repack, or Apply/Replace capability may be claimed. 0004.cdb and the detached 256-byte .sig remain opaque.

No game CDB, decrypted database, tally, proprietary DLL, or private key is to be committed to the public repository without a separate rights review. Keep UnityPy and existing Unity parsing isolated from CDB work.
