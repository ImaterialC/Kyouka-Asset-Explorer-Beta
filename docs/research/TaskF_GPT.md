# Kyouka Asset Explorer — Task F Research Report

**Title:** Secondary CDN Text and Supporting-Asset Investigation  
**Research date:** 2026-12-04  
**Repository:** [ImaterialC/Kyouka-Asset-Explorer-Beta](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta)  
**Live `main` inspected:** `275eb01ec434fbe5f70ea047c54c9b35a6a42494`  
**Application version:** `1.0.77`  
**Milestone:** M3 — Source-aware DB → CDN map  
**Task result:** Partial; targeted candidates identified, raw CDN object inspection blocked by network/DNS and missing UnityPy. No Master DB source-map reclassification is justified.

---

## 1. Research objective and scope

Determine whether already-known Master DB Japanese text families—Homescreen dialogue, Guildhouse chirps, and Unit skill/action text—have duplicate, secondary, localized, or otherwise relevant text-bearing representations in original JP CDN Unity resources.

The investigation used a small candidate set, led by exact source-string fingerprints and current manifest records. It did not attempt to scan or download the CDN broadly. It also checked whether resource families already documented as supporting audio or icons should retain that role.

**Out of scope:** repeating the three Story sample acceptance tests already integrated in PR #120; database export as a substitute for original CDN resources; filename/ID matching as proof of semantic ownership; changing application code; translation, story editing, repacking, CDB writing, or deployment.

## 2. Sources and pinned revisions

### Kyouka repository

- Supplied base revision: `9e6b07dddcd58527043f98237669414ac8de100a`.
- Read `AGENTS.md` and `AI_INDEX.md` at the supplied base before proceeding, then rechecked the live `main` tree.
- Live `main`: `275eb01ec434fbe5f70ea047c54c9b35a6a42494`, application `1.0.77`.
- Relevant current documents: `RESEARCH_NOTES.md`, `ROADMAP.md`, `docs/ledger/MASTER_DB.md`, `IMPLEMENTATION_STATUS.md`, and `ACTIVE_AUDIT_HANDOFF.md`.
- Relevant current source/tests: `src/config.py`, `src/manifests/abstract_manifest.py`, `src/manifests/manifest.py`, `src/abc/abstract_manifest_file.py`, `src/metadata_asset_links.py`, `src/metadata_unity_links.py`, `src/asset_bundle.py`, `src/asset_inventory.py`, and `tests/test_metadata_unity_links.py`.
- [PR #120](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/120) was not active at research time: it had merged on 2026-12-04. Its final head was `71e0413f02f10d9e81ebc44b8fd8e802ef0ef2c5`; merge commit/current `main` is `275eb01ec434fbe5f70ea047c54c9b35a6a42494`.
- Final PR-head CI run [47234226169](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47234226169) succeeded. Post-merge `main` CI run [47234658714](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47234658714) also reported success. These validate repository revisions, not this CDN investigation.

### JP TruthVersion and manifest snapshot

- Live JP version endpoint: [last_version_jp.json](https://redive.estertion.win/last_version_jp.json), read on 2026-12-04; it reported `TruthVersion=10071800` and hash `70030f0182609d42e5ed6981a2003c7c`.
- Pinned manifest/data repository: [esterTion/redive_master_db_diff](https://github.com/esterTion/redive_master_db_diff), commit [`3253b6b85f1cbccc61602fba174b51f1c05b7c3f`](https://github.com/esterTion/redive_master_db_diff/commit/3253b6b85f1cbccc61602fba174b51f1c05b7c3f), dated 2026-11-30 and identified by its commit message as `10071800`. GitHub reports the commit signature as verified.
- Manifest files inspected from that exact commit: `+manifest_consttext2.txt`, `+manifest_unit2.txt`, `+manifest_icon2.txt`, `+manifest_sound.txt`, and `+manifest_room2.txt`.
- Supporting source fingerprints were looked up in the pinned commit's SQL exports for the obfuscated table names documented in the existing Kyouka research notes. SQL is used only as a fingerprint aid, not as a replacement for raw game-resource acquisition.

### Prior source-role documentation

- Current `RESEARCH_NOTES.md` and `docs/ledger/MASTER_DB.md` describe Homescreen as `unit_comments`, Guildhouse as `room_unit_comments` / schema-dependent `room_unit_comment`, and Skills/actions as `skill_data` / `skill_action`.
- The older [PriconneAssetExtractor README resource map](https://github.com/ImaterialC/PriconneAssetExtractor#community-qa--resource-mapping-reference) documents the corresponding voice and icon associations. It is treated as a prior documented relationship, not raw-resource proof.

## 3. Methodology and tools actually used

1. Read repository agent instructions and navigation index, then verified current `main`, PR #120, and exact-head / post-merge CI state through GitHub repository endpoints.
2. Read the current Master DB ledger and relevant research/roadmap notes. Inspected the current source paths responsible for manifest-row parsing, CDN URL construction, DB-derived filename candidates, local Unity text inventory, and exact text cross-reference.
3. Retrieved the pinned JP `10071800` manifest rows for the small candidates below. Parsed the manifest tuple as Kyouka currently does: path, field-2 content MD5, field-3 CDN pool token, flags, expected byte size.
4. Retrieved four bounded SQL table-export files from the same pinned data commit and located exact Japanese examples. These records provide stable comparison fingerprints only.
5. Scanned the pinned `room2_assetmanifest` path list for filename terms `text`, `serif`, `comment`, `dialog`, and `label`.
6. Attempted a direct network HEAD request for the one global `consttext` bundle's CDN pool URL. DNS resolution failed in this runtime. Checked the local Python environment for UnityPy; the import was unavailable.
7. No raw CDN bundle was acquired, no Unity bundle was opened, no internal object/text fields were observed, no hash was computed for an acquired local bundle, and no tests were run as part of this research task.

### Relevant implementation behavior confirmed from source

- `src/config.py` defines the JP host as `prd-priconne-redive.akamaized.net`, Windows AssetBundle manifest path as `dl/Resources/%s/Jpn/AssetBundles/Windows/manifest/%s`, and asset pool prefix as `dl/pool/AssetBundles`.
- `parse_manifest_row()` in `src/manifests/abstract_manifest.py` returns the raw path, first hash, second hash, and size. `src/manifests/manifest.py` names these `content_md5` and `pool_token` respectively. The pool token is not the content MD5.
- `AbstractManifestFile.url` builds a pool URL from the pool token, including its first two characters as the pool directory.
- `src/metadata_asset_links.py` performs manifest filename searches; a filename hit is explicitly a candidate. Existing Home/Guild queries explain that the text is in Master DB and query `vo_cmn_*` / `vo_room_*` as supporting sound. Skill queries explicitly label `icon_skill_*` as a supporting icon.
- `src/metadata_unity_links.py` compares exact Japanese source strings against already-indexed local Unity inventory. The comparison uses exact string equality; there is no normalization layer in the compared source path. Its evidence labels keep identifier candidates, exact-text occurrences, and combined observations distinct; even combined evidence does not by itself prove semantic ownership.
- `AssetBundle.inspect_bundle_details()` uses UnityPy to inspect local Unity objects and bounded Japanese-bearing text. It retains object type, object name, signed Path ID, field path, and parser metadata. A local inventory is not a remote CDN payload search.

## 4. DB text fingerprints used

The examples below are from pinned `10071800` SQL exports, used as repeatable exact-string fingerprints. The existing Kyouka research notes already record the semantic table mapping and earlier supplied-DB sample observations. The actual `master(2).db` bytes were not present in this runtime, so this run did not independently re-run those DB queries.

| Family | Master DB source identity | Fingerprint used | Pinned SQL export |
|---|---|---|---|
| Homescreen | `unit_comments.description`; documented sample key `unit_id=100101`, `id=1001001` | `みんなが笑顔でいてくれたら\nあたしも笑顔でいられるんだ！\nだからほら、スマイルスマイル！` | [`v1_2d3c802…b27b5fff.sql`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_2d3c80210d1a2d394afce49dd350281d0753b0a4275637e20abf6c34b27b5fff.sql) |
| Guildhouse | `room_unit_comments.description`; `unit_id=100101` in the matching export row | `ここに困ってる人は\nいないよね…？\nよかった♪` | [`v1_4277ab7…cdadc5db.sql`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_4277ab78772940d1077ab778228c21e6ad649b0d02b869eaed13ba88cdadc5db.sql) |
| Skill definition | `skill_data.description`; documented `skill_id=1001001`, name `ヒヨリラッシュ` | `目の前の敵１キャラに物理大ダメージを与え、前方範囲内の敵に物理中ダメージを与える。` | [`v1_252418e…1669fe51.sql`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_252418e9934d816798f32c28d29587a68f9b34003ccbaca9494d252b1669fe51.sql) |
| Skill action | `skill_action.action_id=100100101`; fields `level_up_disp`, `description` | `物理ダメージ+{0}` and `敵単体に{0}の物理ダメージ` | [`v1_24a9312…14fe941b.sql`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_24a9312c7e971f8f6f2875ac8905a3947de09f104a05003207d9dc5514fe941b.sql) |

**Evidence qualification:** the SQL exports' table identifiers are hashed/obfuscated. Their semantic table labels above are based on the existing repository research mapping, which documented matching schema/order, row counts, identifiers, and complete record examples against the supplied deobfuscated DB snapshot. This investigation re-fetched the export contents and exact strings; it did not independently reconstruct that full mapping from a local DB. The exports are a candidate fingerprint source only, not evidence that these strings occur in a Unity bundle.

## 5. Candidate manifests and raw CDN paths

All entries below are from the pinned `10071800` JP manifest snapshot. The values are not interchangeable: **field 2 is the manifest content MD5; field 3 is the pool token**.

| Role / candidate | Manifest | Original CDN path | Expected bytes | Field-2 content MD5 | Field-3 pool token | CDN pool URL generated from current Kyouka source | Classification |
|---|---|---|---:|---|---|---|---|
| Global constant-text candidate | `consttext2_assetmanifest` | `a/consttext_consttext.unity3d` | 197,638 | `b4677e46e708872ed9f22d3033289fd8` | `eb262277b5d1cfc7` | `https://prd-priconne-redive.akamaized.net/dl/pool/AssetBundles/eb/eb262277b5d1cfc7` | `CANDIDATE` |
| Representative character-serif candidate | `unit2_assetmanifest` | `a/unit_chara_serif_100101.unity3d` | 12,749 | `961f33bb4792b88c1a08f6508d292e66` | `c39b0efedb5e9f7f` | `https://prd-priconne-redive.akamaized.net/dl/pool/AssetBundles/c3/c39b0efedb5e9f7f` | `CANDIDATE` |
| Skill icon support | `icon2_assetmanifest` | `a/icon_icon_skill_1001.unity3d` | 8,626 | `4aedc6fc74466977ef53ce20084c3e3e` | `6219ec695245275b` | `https://prd-priconne-redive.akamaized.net/dl/pool/AssetBundles/62/6219ec695245275b` | `DOCUMENTED RELATIONSHIP` as supporting icon; internal payload not inspected |

The pinned `unit2_assetmanifest` contains 1,284 filename entries matching `serif`; the table above deliberately selects only one small representative (`unit_id`-like suffix `100101`) and does not authorize acquisition of the wider set. The repeated suffix is a candidate selector, not proof that its bundle contains a Japanese Homescreen string or any particular DB row.

### Supporting audio records for Unit 100101

Pinned `soundmanifest` entries:

| Resource role | Original manifest path | Expected bytes | Field-2 content MD5 | Field-3 pool token |
|---|---|---:|---|---|
| Homescreen voice | `v/vo_cmn_100101.acb` | 7,008 | `a4b327329cb9557ac89ba5f37d6a386d` | `af92051f3cf89009` |
| Homescreen voice | `v/vo_cmn_100101.awb` | 165,760 | `f1715a438efc49c4e2dc2b1241e58ede` | `53a5125be2fe9f65` |
| Guildhouse voice | `v/vo_room_100101.acb` | 8,768 | `fc72b68d7d7b47288ae42a33b9a1dfc3` | `6eed3c9012288d6c` |
| Guildhouse voice | `v/vo_room_100101.awb` | 1,541,568 | `599b53c2f196548b1da690ba5c3cd52a` | `a10310b735a3dea4` |

These are audio resources in the Sound manifest, not primary Japanese text records. No audio was acquired or decoded during this investigation.

## 6. Raw-file acquisition and Unity-object evidence

### Acquisition result

The targeted HEAD request for the global constant-text bundle failed before HTTP response because this runtime could not resolve `prd-priconne-redive.akamaized.net` (`NameResolutionError` / temporary DNS resolution failure). A web open of the same CDN resource was also inaccessible from this environment. This is an access blocker, **not evidence that the CDN resource is absent**.

UnityPy import check in the available Python environment returned `ModuleNotFoundError: No module named 'UnityPy'`. No dependency was installed for this task.

### Raw evidence ledger

| Candidate | Download outcome | Actual local size | Actual local MD5 | Actual local SHA-256 | Unity objects / fields / Path IDs | Exact fingerprint comparison |
|---|---|---:|---|---|---|---|
| `consttext_consttext.unity3d` | Blocked before HTTP response by DNS | Not acquired | Not available | Not available | Not inspected | Not run |
| `unit_chara_serif_100101.unity3d` | Not attempted after primary access blocker; retained as second bounded candidate | Not acquired | Not available | Not available | Not inspected | Not run |
| `icon_icon_skill_1001.unity3d` | Not acquired; support role only | Not acquired | Not available | Not available | Not inspected | Not applicable |
| Four Unit 100101 audio entries | Not acquired; support role only | Not acquired | Not available | Not available | Not applicable | Not applicable |

No internal Unity object name, Path ID, object type, `TextAsset.m_Script`, MonoBehaviour/ScriptableObject TypeTree field, parser identity, or local content hash is available for Task F. No raw-resource text occurrence is classified as found or absent. In particular, no claim is made that the consttext bundle duplicates any of the four fingerprints.

## 7. Findings and evidence classifications

### F-1 — Existing Master DB text source roles remain supported

**Classification:** `OBSERVED IN SUPPLIED SAMPLE` + `DOCUMENTED RELATIONSHIP`.

The existing Kyouka research notes record the supplied DB snapshot as containing Homescreen strings in `unit_comments`, Guildhouse strings in `room_unit_comments`, and Skill/action text in `skill_data` / `skill_action`. The pinned 10071800 SQL exports contain exact Japanese example records matching those documented fingerprints. This supports preserving the existing DB source classifications. The active raw `master(2).db` bytes were not locally re-queried in this session.

### F-2 — `consttext_consttext.unity3d` is the highest-value secondary-text candidate

**Classification:** `CANDIDATE`.

A global-sounding constant-text filename exists as one bounded entry in `consttext2_assetmanifest`, with a pinned path, expected size, MD5, and pool token. The name makes it worth inspecting for duplicated constants, UI labels, or localized display strings. Filename and manifest presence alone say nothing about its actual internal objects or whether it contains any of the target DB strings.

### F-3 — Character serif bundles are a second, lower-confidence candidate family

**Classification:** `CANDIDATE`.

The `unit2_assetmanifest` contains a large family named `unit_chara_serif_*`; a single Unit 100101 bundle is pinned above. It may contain per-character speech/display resources, but the naming does not demonstrate that it stores Homescreen dialogue, Guildhouse text, skill descriptions, or the source DB strings. It should only be inspected after the global consttext target or in the same tightly bounded two-file run.

### F-4 — Known voice and icon mappings remain supporting assets

**Classification:** `DOCUMENTED RELATIONSHIP`.

The current code and existing resource-map documentation associate `vo_cmn_<unit_id>` and `vo_room_<unit_id>` with supporting voice audio, and `icon_skill_<icon_type>` with a supporting skill icon. The exact Unit 100101 sound-manifest rows and one icon-manifest row are present in the pinned snapshot. No raw audio/icon contents were inspected. These relationships do not convert the audio or icon into the authoritative text source.

### F-5 — No second direct text-bearing source has been proved

**Classification:** `UNRESOLVED`.

There is no raw CDN byte acquisition and no internal Unity object/text-field evidence in this run. Therefore, it is not possible to classify `consttext` or `unit_chara_serif` as a duplicate, localized display resource, a supporting label, or a separate authoritative source.

## 8. Negative findings and unresolved questions

- A pinned filename scan of `room2_assetmanifest` found 2,655 nonempty entries and zero paths containing `text`, `serif`, `comment`, `dialog`, or `label` (case-insensitive). This is a **verified filename-scan result for this exact manifest snapshot only**. It does not rule out Japanese text stored inside objects whose bundle paths use unrelated names.
- The current Kyouka DB-to-CDN candidate planner does not contain literal `consttext` or `serif` routing. This confirms no explicit query path for those candidate families in the inspected source; it does not establish that no user can manually select those resources.
- No normalized/approximate string comparison was performed. The intended acceptance comparison is exact scalar-string equality first; if normalization is later needed, document each rule and report both raw and normalized comparisons.
- It remains unknown whether the global consttext bundle contains any of the four target strings, a distinct localized display string, or unrelated constants.
- It remains unknown whether the chosen character-serif bundle contains Japanese text, and whether any such text overlaps the DB families.
- The Monster description family and `enemy_comment_override` still have no direct CDN text-resource candidate established by this investigation.
- No platform-specific manifest comparison beyond the Kyouka Windows JP manifest path was performed. The pinned public snapshot is treated as the stated `10071800` source snapshot; no raw platform-specific CDN bytes were downloaded.

## 9. Limitations and access blockers

1. **CDN DNS/network:** The CDN hostname could not be resolved by this runtime. No status code, transfer size, MD5, or SHA-256 was obtained. Do not interpret this as an HTTP 404 or deleted resource.
2. **UnityPy unavailable:** The dependency was not installed, so no Unity object extraction could be run here. No dependency changes were made.
3. **Master DB bytes unavailable in this runtime:** The supplied `master(2).db` sample described by existing notes was not mounted. This run used the already-documented source/table mapping plus exact strings from the pinned 10071800 SQL exports; it did not execute new queries against the DB binary.
4. **Public SQL export limitation:** The SQL export table names are obfuscated. The semantic labels are carried over from the existing repository mapping, not inferred from SQL filenames. The exports are not substitutes for the original CDB/CDN sources.
5. **No experiment claims beyond execution:** There was no raw file parse, no exact internal string match, no parser-validation result, no hash verification, and no test execution for Task F.

## 10. Recommendation and affected milestone

**Recommendation: keep the existing Master DB source map unchanged.** No current evidence justifies moving Homescreen, Guildhouse, or Skill/action text away from the Master DB or calling any current Unity CDN resource a confirmed duplicate/secondary text source.

Record `consttext_consttext.unity3d` and one representative `unit_chara_serif_100101.unity3d` as prioritized M3 research candidates only. When a network-capable environment with the supported UnityPy version is available:

1. Resolve the current JP TruthVersion and re-pin the exact platform manifest revision before acquisition.
2. Acquire only the two entries listed in Section 5, using the manifest expected size and field-2 content MD5 for download/cache verification. Keep field-3 pool token as separate CDN identity metadata.
3. Preserve both original raw files byte-for-byte and record actual size, MD5, SHA-256, TruthVersion/platform, manifest, raw path, pool token, and expected digest before inspection.
4. Inspect actual internal Unity objects and record object name, signed Path ID, type, container, and exact text field path. Use `TextAsset.m_Script` and supported MonoBehaviour/ScriptableObject TypeTree fields where available; record parse errors rather than silently skipping them.
5. Compare exact internal source strings against the fingerprints in Section 4. Report raw exact matches separately from any explicitly documented normalized comparisons. Treat a match as text occurrence evidence, not immediate semantic ownership.
6. Only expand the candidate set if the two-file inspection yields concrete object/text evidence that warrants it. Do not download all 1,284 `unit_chara_serif` filename candidates or any broad manifest set.

**Milestone effect:** M3 remains open. Task F advances the candidate map and records a reproducible blocked acquisition attempt, but does not meet the required raw CDN/internal-object proof gate. Audio and icon support roles remain unchanged.

## 11. Concise summary for `RESEARCH_NOTES.md`

> **Task F — secondary CDN text check (2026-12-04):** On pinned JP TruthVersion `10071800` manifest commit `3253b6b85f1cbccc61602fba174b51f1c05b7c3f`, identified two bounded Unity candidates for follow-up: `consttext2_assetmanifest` → `a/consttext_consttext.unity3d` (197,638 bytes; field-2 MD5 `b4677e46e708872ed9f22d3033289fd8`; pool token `eb262277b5d1cfc7`) and `unit2_assetmanifest` → `a/unit_chara_serif_100101.unity3d` (12,749 bytes; MD5 `961f33bb4792b88c1a08f6508d292e66`; token `c39b0efedb5e9f7f`). Reconfirmed exact DB fingerprint examples in pinned SQL exports for `unit_comments`, `room_unit_comments`, `skill_data`, and `skill_action`; these remain fingerprint sources, not proof of Unity duplication. Pinned Unit 100101 `vo_cmn_*` / `vo_room_*` entries remain supporting audio, and `icon_icon_skill_1001` remains a supporting icon. `room2_assetmanifest` had 2,655 paths and zero filename hits for text/serif/comment/dialog/label (manifest-name evidence only). A targeted CDN request failed at DNS resolution and UnityPy was unavailable, so neither Unity candidate was acquired or inspected; no actual hashes, object IDs, Path IDs, text fields, or exact Unity text matches exist. **Keep the Master DB source map unchanged; M3 remains open.**

---

## Reference links

- [Kyouka live `main` at inspected SHA](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/tree/275eb01ec434fbe5f70ea047c54c9b35a6a42494)
- [Kyouka `AGENTS.md`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/AGENTS.md)
- [Kyouka `AI_INDEX.md`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/AI_INDEX.md)
- [Kyouka `RESEARCH_NOTES.md`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/RESEARCH_NOTES.md)
- [Kyouka `ROADMAP.md`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/ROADMAP.md)
- [Kyouka Master DB ledger](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/docs/ledger/MASTER_DB.md)
- [Pinned `10071800` manifest commit](https://github.com/esterTion/redive_master_db_diff/commit/3253b6b85f1cbccc61602fba174b51f1c05b7c3f)
- [Pinned `consttext2` manifest](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_consttext2.txt)
- [Pinned `unit2` manifest](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_unit2.txt)
- [Pinned `icon2` manifest](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_icon2.txt)
- [Pinned `sound` manifest](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_sound.txt)
- [Pinned `room2` manifest](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_room2.txt)
