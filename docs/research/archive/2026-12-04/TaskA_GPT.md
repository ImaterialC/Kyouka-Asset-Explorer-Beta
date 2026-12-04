# Kyouka Asset Explorer — Task A Research Report

## Story Coverage Expansion and Master DB Correlation

**Research date:** 2026-12-04  
**Milestone:** M3 — Source-aware DB → CDN map  
**Repository:** [ImaterialC/Kyouka-Asset-Explorer-Beta](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta)  
**Research mode:** Read-only source, manifest, and prior supplied-sample evidence review. No application code or repository branch was modified.

---

## 1. Executive summary

This investigation expands the evidence picture beyond the three Story files accepted by PR #120, identifies a useful event-story sample already examined in an earlier supplied-data experiment, selects a small tutorial candidate from the current JP manifest, and resolves the **documented** Master DB routing for `1236001`.

The most important results are:

1. **The three PR #120 repository samples can be re-pinned to JP TruthVersion `10071600`, not `10071800`.** The PR test comments cite `PriconneAssetExtractor` commit `122eda14a3901d7f911c2c408dd71df7ac2d64f`, which no longer resolves in that repository. A resolvable repository snapshot at commit `3613f2e81a8191c873613fceee8b9931a7617f7e` has a `versions.json` mapping the JP CDN host to `10071600`, and its `storydata2_assetmanifest` rows exactly match the MD5, pool token, and size values in the acceptance test.
2. **The live JP version on the research date is `10071800`.** Its independently pinned manifest snapshot at `esterTion/redive_master_db_diff` commit `3253b6b85f1cbccc61602fba174b51f1c05b7c3f` has the same three paths and sizes, but all three MD5s and pool tokens differ from the PR #120 fixtures. The current sample acceptance therefore proves real-file parsing and raw-byte preservation for the `10071600` sample set; it does not prove those same local bytes are the `10071800` CDN objects.
3. **`1236001` has a clear documented Master DB route:** it is a seven-digit Story ID with prefix `1`, which current Kyouka source categorizes as a Character Story and routes only to `story_detail`. The expected record selector is `story_detail.story_id = 1236001`; `title` and, where present, `requirement_id` are the relevant fields. The actual `10071800` DB row was not re-queried in this session, so the record's title and `requirement_id` remain unverified here.
4. **`5222005` is a valuable additional event-story sample.** An earlier supplied raw sample was independently inspected and matched a `seven_story_data` record (`story_id=5222005`, `event_id=10222`, `story_index=6`). Its old local MD5 does not match the `10071800` manifest row. The current `10071800` manifest now has a row for `5222005`, unlike the `10071600` snapshot. This creates a high-value, bounded cross-version acquisition target, but the current `10071800` bytes have not been downloaded or parsed in this investigation.
5. **The current decoder recognises the command IDs for voice, choices, TAG, inserts, and additional variants, but variant coverage has not been measured.** The Parser Validation Lab records total and Japanese-bearing command counts, not per-command histograms. The committed Story decoder tests exercise truncation and PRINT/BUSTUP aggregation; they do not explicitly test VO, CHOICE, TAG grouping, INSERT_STORY, or MULTI_LIPSYNC.
6. **The smallest useful next acquisition set is two files:** current-TruthVersion `storydata_5222005.unity3d` (to compare an existing event-story sample against its `10071800` revision) and `storydata_0000011.unity3d` (a 3,148-byte `tutorial0` manifest candidate). `5222006` is a bounded optional follow-up if `5222005` does not expose a sufficiently different event command layout.

The principal access blocker was direct network access to the Akamai CDN: the research runtime could not resolve the CDN host, and the web fetcher could not open the binary object URL. No new raw CDN bytes, local SHA-256 values, or new parser results are claimed below.

## 2. Scope and research questions

The research was limited to Task A:

- expand Story sample evidence beyond `1001012`, `1209003`, and `1236001`;
- identify materially different Story families and command layouts worth sampling;
- inspect current decoder and Parser Validation Lab behavior for VO, CHOICE, INSERT_STORY, TAG, and less-common commands;
- compare JP manifest snapshots across more than one TruthVersion;
- identify the documented Master DB relation for `1236001`;
- retain explicit distinctions between semantic DB evidence, manifest candidate identity, and inspected raw Unity content.

No application code was changed, no dependency was added, no raw game bundle was committed, and no blanket manifest or CDN download was performed.

## 3. Repository and PR state verified

The supplied task described PR #120 as active. Live GitHub state at research time showed that it had already merged.

| Item | Live state |
|---|---|
| Pre-PR baseline | `9e6b07dddcd58527043f98237669414ac8de100a` |
| PR #120 | Closed and merged |
| Final PR head | `71e0413f02f10d9e81ebc44b8fd8e802ef0ef2c5` |
| Merge commit / current `main` | `275eb01ec434fbe5f70ea047c54c9b35a6a42494` |
| Current application version | `1.0.77` |
| Final PR-head CI | Run [47234226169](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47234226169), `success`, head `71e0413f02f10d9e81ebc44b8fd8e802ef0ef2c5` |
| Post-merge `main` CI | Runs [47234658754](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47234658754) and [47234658714](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47234658714), both `success`, head `275eb01ec434fbe5f70ea047c54c9b35a6a42494` |

The user-supplied run `47233755642` also completed successfully, but it tested the earlier PR head `b1bec8fd761e0d58cb12254f515e2c70a4f1c265`, not the final PR head. The exact final-head and post-merge run IDs above were independently checked.

The three PR #120 acceptance samples were not re-run as this report's primary task. Their recorded integrated results are treated as prior CI evidence from the current repository notes and acceptance test, not as executions performed during this research session.

## 4. Sources and pinned revisions

### 4.1 Kyouka source of truth

All current Kyouka source references below are pinned to `main` commit `275eb01ec434fbe5f70ea047c54c9b35a6a42494`.

- [`AGENTS.md`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/AGENTS.md) — preflight, evidence, raw-preservation, and product-scope requirements.
- [`AI_INDEX.md`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/AI_INDEX.md) — routes research to `RESEARCH_NOTES.md` and the relevant ledgers.
- [`RESEARCH_NOTES.md`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/RESEARCH_NOTES.md) — supplied-sample hashes, earlier Master DB experiment, and PR #120 acceptance records.
- [`docs/ledger/UNITY_PIPELINE.md`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/docs/ledger/UNITY_PIPELINE.md) — UnityPy inspection, raw retention, Parser Validation Lab, and bounded extraction behavior.
- [`docs/ledger/MASTER_DB.md`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/docs/ledger/MASTER_DB.md) — story table families and ID-prefix routing.
- [`src/story_deserializer.py`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/src/story_deserializer.py) — command enum and raw/high-level decoders.
- [`src/parser_lab.py`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/src/parser_lab.py) — raw Story command parse stage and reported metrics.
- [`src/metadata_catalog.py`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/src/metadata_catalog.py) — `STORY_TABLES_BY_PREFIX`, `STORY_ID_TYPES`, and required table columns.
- [`src/metadata_asset_links.py`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/src/metadata_asset_links.py) — Story-ID manifest queries and the instruction to inspect internal bundle identity.
- [`tests/test_story_deserializer.py`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/tests/test_story_deserializer.py) — focused decoder tests.
- [`tests/test_story_sample_acceptance.py`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/tests/test_story_sample_acceptance.py) — three repository-committed real-file acceptance samples.

### 4.2 JP manifest snapshot for the PR #120 fixtures — TruthVersion 10071600

Repository: [ImaterialC/PriconneAssetExtractor](https://github.com/ImaterialC/PriconneAssetExtractor)  
Pinned commit: [`3613f2e81a8191c873613fceee8b9931a7617f7e`](https://github.com/ImaterialC/PriconneAssetExtractor/commit/3613f2e81a8191c873613fceee8b9931a7617f7e)  
Commit date: `2026-11-17T13:24:01Z`  
Manifest: [`manifest/storydata2_assetmanifest`](https://github.com/ImaterialC/PriconneAssetExtractor/blob/3613f2e81a8191c873613fceee8b9931a7617f7e/manifest/storydata2_assetmanifest)  
Manifest blob: `980b547447e8d2f46d28144ef9b2b3bd45f7fbb6`  
Version marker: [`versions.json`](https://github.com/ImaterialC/PriconneAssetExtractor/blob/3613f2e81a8191c873613fceee8b9931a7617f7e/versions.json), blob `3610f75e6703a2275379c28a1a08c5035b9b2ce8`, containing `{"prd-priconne-redive.akamaized.net": 10071600}`.

This is a resolvable replacement reference for the unresolvable `122eda14a3901d7f911c2c408dd71df7ac2d64f` commit cited in the PR test comment. Its rows match the expected MD5, pool token, and size values in `tests/test_story_sample_acceptance.py` for all three repository files.

### 4.3 JP manifest snapshot for the current version — TruthVersion 10071800

Repository: [esterTion/redive_master_db_diff](https://github.com/esterTion/redive_master_db_diff)  
Pinned commit: [`3253b6b85f1cbccc61602fba174b51f1c05b7c3f`](https://github.com/esterTion/redive_master_db_diff/commit/3253b6b85f1cbccc61602fba174b51f1c05b7c3f)  
Commit date: `2026-11-30T03:02:49Z`  
Version marker: [`!TruthVersion.txt`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%21TruthVersion.txt), blob `7100d6ad8c01dd1084377fc4062fceb3e33182e7`, containing `10071800`.  
Manifest: [`+manifest_storydata2.txt`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_storydata2.txt), blob `a7ec75c9371ba805d3804a070a317d172bd32c32`.

The recursive source tree at this revision contains 2,024 hashed SQL table exports. The Story manifest file has 19,441 lines and 9,541 `a/storydata_<id>.unity3d` rows. The SQL table names are hashed; a numeric occurrence in an unidentified SQL export was not treated as a semantic Story-table mapping.

### 4.4 Current JP TruthVersion endpoint

The live [`last_version_jp.json`](https://redive.estertion.win/last_version_jp.json) endpoint returned `TruthVersion=10071800`, `hash=70030f0182609d42e5ed6981a2003c7c`, and `PrefabVer=10046900` when checked on 2026-12-04. This confirms that `10071800` was the current JP TruthVersion exposed by that endpoint on the research date. 【turn965654view0】

## 5. Methodology and tools actually used

1. Read current `AGENTS.md`, `AI_INDEX.md`, task-relevant research notes, Unity pipeline ledger, Master DB ledger, current source modules, and focused tests at the pinned Kyouka `main` commit.
2. Queried live GitHub repository, branch, PR, commit, workflow-run, and tree metadata. Compared pre-PR baseline, final PR head, merge commit, and post-merge `main`.
3. Read the two pinned public JP manifest snapshots and their version markers. Compared exact Story rows by original CDN path, expected size, field-2 content MD5, and field-3 pool token.
4. Read the current decoder enum, raw command decoder, high-level Story normalizer, Parser Validation Lab metrics, and focused decoder tests. No command-variant histogram was available in the persisted test report.
5. Reused the sample-level raw bundle/DB findings recorded in Kyouka `RESEARCH_NOTES.md` as earlier supplied-sample evidence. These experiments were not re-executed in this session.
6. Checked the current connected Library for the previously cited Master DB file; no matching database file was available in the active Library. The earlier notes record a user-supplied database hash, but its bytes were not accessible to this research runtime.
7. Attempted direct retrieval of a known CDN bundle URL. The web fetcher could not open the binary object URL, and the container runtime reported DNS resolution failure for `prd-priconne-redive.akamaized.net`. No current bundle bytes were obtained.

**Not performed:** no new raw CDN download; no new UnityPy execution; no local Parser Validation Lab execution; no local test-suite execution; no SQLite query against the cited 10071800 DB; no code edits; no repository writes.

## 6. Manifest comparison and raw evidence

### 6.1 Accepted repository samples: 10071600 fixture identity vs 10071800 manifest identity

All three paths retain the same expected byte size between these snapshots, but their manifest MD5 and CDN pool token change. This is a manifest-level difference, not proof of the actual current CDN payload because the `10071800` objects were not downloaded.

| Story ID | Original CDN path | 10071600 MD5 / pool token | 10071800 MD5 / pool token | Expected size in both snapshots |
|---|---|---|---|---:|
| `1001012` | `a/storydata_1001012.unity3d` | `12feafa5793939ebd679dc9d85968964` / `189ed01f9f9a9035` | `a0d476ba2c5e92e75cb73e2bef12ed5a` / `6d3aa11be8652662` | 21,354 |
| `1209003` | `a/storydata_1209003.unity3d` | `f6513c0822d16f6c9768f24bf8d64edb` / `391d0622e8e226ba` | `102312afc4c0991e679d4e1acb40f136` / `f9350260aea38bb7` | 24,482 |
| `1236001` | `a/storydata_1236001.unity3d` | `4eae5c720b427b775882fadfd55a3b59` / `ac567b92b639e3c4` | `a618791b52d4ba9667bf4ac168b24e2b` / `27a21112a1a97372` | 19,623 |

**Classification:** `VERIFIED` for the rows and values in their respective pinned manifest snapshots. The three local repository files were accepted against the `10071600` MD5/size values in the PR #120 CI record. They are not verified as `10071800` local bytes.

### 6.2 Prior supplied sample: 5222005

The earlier sample-level experiment recorded:

| Field | Observed value |
|---|---|
| Story ID | `5222005` |
| Local filename | `storydata_5222005.unity3d` |
| Original CDN path candidate | `a/storydata_5222005.unity3d` |
| Local byte size | 17,169 |
| Local MD5 | `285341cf0691e190527225975a54f44a` |
| Local SHA-256 | `bd0bea28e191de3d98c8d85d56d0c3e017c2028e8b1a7300fa6e36c86b605569` |
| Internal TextAsset name | `storydata_5222005` |
| TextAsset Path ID | Not recorded in the cited notes |
| Extracted Story payload | 48,746 bytes |
| Raw decoded commands | 1,411 total / 357 Japanese-bearing |
| Parser method | Independent low-level UnityFS / SerializedFile v22 reader plus Kyouka-equivalent raw command decode; not an integrated UnityPy Parser Lab run |
| Master DB row | `seven_story_data.story_id=5222005`, `event_id=10222`, `story_index=6` |
| DB title | `ハッピーチームM.I.C！　\n《特命》大人、“がんばる”の禁止！？ 第5話` |
| DB subtitle / opening title observed in sample | `大人ってすごい！` |

The supplied raw Story TextAsset and the `seven_story_data` row were observed together in the earlier experiment. This supports a sample-specific semantic relationship. It does not establish the sample's original CDN pool token or TruthVersion.

### 6.3 5222005 current manifest row and version difference

The `10071600` `PriconneAssetExtractor` manifest snapshot at `3613f2e...` has **no** `storydata_5222005.unity3d` row. The pinned JP `10071800` manifest at `3253b6b...` does contain one:

| Field | 10071800 manifest value |
|---|---|
| Story ID | `5222005` |
| Manifest | `+manifest_storydata2.txt` |
| Original CDN path | `a/storydata_5222005.unity3d` |
| CDN pool token | `e30d721d7e1b6f62` |
| Expected byte size | 17,169 |
| Manifest field-2 content MD5 | `3c9435996185f0fb282a68bf84ba9ec2` |
| Expected pool URL suffix | `e3/e30d721d7e1b6f62` |

The old supplied sample MD5 (`285341cf...`) is different from the `10071800` manifest MD5 (`3c943599...`) despite the same byte size. The old sample must not be labelled a `10071800` CDN object based on filename and size. The current manifest row is a targeted acquisition candidate; actual 10071800 bytes and SHA-256 remain unavailable.

**Classification:** `OBSERVED IN SUPPLIED SAMPLE` for the historical raw payload and DB row; `VERIFIED` for the 10071800 manifest row; `CANDIDATE` for associating the newly listed 10071800 CDN object with the previously inspected payload; historical raw-sample TruthVersion and exact old CDN provenance remain `UNRESOLVED`.

### 6.4 Small tutorial-family candidate: 0000011

The `10071800` manifest also exposes a very small file whose fourth manifest field is `tutorial0`:

| Field | 10071800 manifest value |
|---|---|
| Story ID | `0000011` |
| Manifest | `+manifest_storydata2.txt` |
| Original CDN path | `a/storydata_0000011.unity3d` |
| Manifest group field | `tutorial0` |
| CDN pool token | `3fe7916c3e72c782` |
| Expected byte size | 3,148 |
| Manifest field-2 content MD5 | `5524a1246714bb4a3ff8006985981cf1` |

The group field is a manifest classification only. It is not proof of the semantic Master DB table or internal Story family. The ID has prefix `0`, which current Kyouka source deliberately treats as ambiguous across multiple possible Story tables. No raw bytes, DB row, Unity object, or command count were inspected.

**Classification:** `VERIFIED` for the manifest row; `CANDIDATE` for tutorial semantics; Master DB relation, object identity, parser result, and command layout remain `UNRESOLVED`.

## 7. Story coverage matrix

The matrix keeps actual inspected bytes distinct from current manifest candidates. For the three PR files, the local SHA-256 and Unity object Path IDs are the previously recorded integrated acceptance values. For `5222005`, the old sample's Path ID was not recorded. For `0000011`, only manifest metadata is available.

| Story ID | Story family | Master DB relation | TruthVersion / platform | Manifest revision and CDN path | Integrity evidence | Unity object | Parser and commands | Coverage / evidence |
|---|---|---|---|---|---|---|---|---|
| `1001012` | Character Story (prefix `1`) | `story_detail.story_id=1001012`; prior sample text matched DB `title` / `sub_title` | Raw sample: `10071600`, JP. Prior DB cross-check: `10071800`, JP | `PriconneAssetExtractor` `3613f2e...`; `a/storydata_1001012.unity3d`. `10071800` row also exists with changed MD5/pool | 21,354 bytes; 10071600 MD5 `12feafa5793939ebd679dc9d85968964`; SHA-256 `c7b14c38892f811398e4a249661cff827322ff499db819c67a2c55adc031dd3a` | TextAsset `storydata_1001012`; Path ID `-8566578965417721430` | UnityPy 1.25.4; `story_deserializer_raw_v1`; `parsed`; 2,156 commands / 506 Japanese-bearing | `VERIFIED` parser and 10071600 manifest identity; `OBSERVED IN SUPPLIED SAMPLE` DB content match. Per-command variant histogram not recorded. |
| `1209003` | Character Story (prefix `1`) | `story_detail.story_id=1209003`; prior sample title/subtitle matched the DB record | Raw sample: `10071600`, JP. Prior DB cross-check: `10071800`, JP | `PriconneAssetExtractor` `3613f2e...`; `a/storydata_1209003.unity3d`. `10071800` row also exists with changed MD5/pool | 24,482 bytes; 10071600 MD5 `f6513c0822d16f6c9768f24bf8d64edb`; SHA-256 `fe121177c8bda3f92df9fdec6e07d9c06a325b556c907ee257c65742805589ef` | TextAsset `storydata_1209003`; Path ID `7287338629068157305` | UnityPy 1.25.4; `story_deserializer_raw_v1`; `parsed`; 2,243 commands / 686 Japanese-bearing | `VERIFIED` parser and 10071600 manifest identity; `OBSERVED IN SUPPLIED SAMPLE` DB content match. Per-command variant histogram not recorded. |
| `1236001` | Character Story (prefix `1`) | **Documented route:** `story_detail.story_id=1236001`; `title` and optional `requirement_id`. Actual DB row values were not queried in this session | Raw sample: `10071600`, JP. Current DB reference in earlier notes: `10071800`, JP; exact row verification pending | `PriconneAssetExtractor` `3613f2e...`; `a/storydata_1236001.unity3d`. `10071800` row has changed MD5/pool | 19,623 bytes; 10071600 MD5 `4eae5c720b427b775882fadfd55a3b59`; SHA-256 `25904609e52a037e1306dc36154223b9466950827c4f9cbaa1853b19fe1ae05c` | TextAsset `storydata_1236001`; Path ID `8595844536093626020` | UnityPy 1.25.4; `story_deserializer_raw_v1`; `parsed`; 1,688 commands / 455 Japanese-bearing | `VERIFIED` parser and 10071600 manifest identity; `DOCUMENTED RELATIONSHIP` to `story_detail`; actual DB record title / requirement and semantic text match remain `UNRESOLVED`. |
| `5222005` | Event Story; prior raw sample points to the newer seven-year event table family | `seven_story_data.story_id=5222005`, `event_id=10222`, `story_index=6`; title/subtitle observed in supplied DB/raw sample | Raw sample's TruthVersion: `UNRESOLVED`. Correlated DB snapshot: `10071800`, JP. Current manifest: `10071800`, JP | No row in the `10071600` manifest snapshot; current `10071800` row in `+manifest_storydata2.txt`: `a/storydata_5222005.unity3d` | Historical local sample: 17,169 bytes; MD5 `285341cf0691e190527225975a54f44a`; SHA-256 `bd0bea28e191de3d98c8d85d56d0c3e017c2028e8b1a7300fa6e36c86b605569`. Current 10071800 expected MD5 `3c9435996185f0fb282a68bf84ba9ec2`, pool `e30d721d7e1b6f62`, same size; no current SHA | TextAsset `storydata_5222005`; Path ID not recorded | Independent low-level UnityFS v22 reader + raw decoder; 1,411 commands / 357 Japanese-bearing; not integrated UnityPy acceptance | `OBSERVED IN SUPPLIED SAMPLE` for old raw+DB relation; `VERIFIED` for current manifest row; current bundle match and old sample provenance `UNRESOLVED`. |
| `0000011` | Tutorial candidate from manifest field `tutorial0`; prefix `0` remains System/other | Prefix `0` can route to multiple Story tables; no row or table relation verified | Manifest: `10071800`, JP | `+manifest_storydata2.txt` at `3253b6b...`; `a/storydata_0000011.unity3d` | Expected size 3,148; MD5 `5524a1246714bb4a3ff8006985981cf1`; pool `3fe7916c3e72c782`; no local SHA | Not inspected | Not parsed; no command counts | `VERIFIED` manifest row; semantic family, DB relation, Unity object, and parser coverage `CANDIDATE` / `UNRESOLVED`. |

### 7.1 Exact 1236001 Master DB relationship

Current source defines:

- `STORY_ID_TYPES["1"] = "Character story"`;
- `STORY_TABLES_BY_PREFIX["1"] = ("story_detail",)`;
- the `main_story` metadata group requires `story_detail.story_id` and `story_detail.title`;
- `MASTER_DB.md` identifies `story_detail` columns as `story_id`, `title`, and `requirement_id` where present;
- `metadata_asset_links.py` derives its Story query from `story_id` and explicitly instructs the caller to inspect the bundle's internal TextAsset/container name before classifying the content.

Therefore the **exact documented relation** for `1236001` is the `story_detail` record selected by `story_id = 1236001`. The relevant DB fields are `title` and optional `requirement_id`. This is stronger than a filename-only guess because the current application explicitly maps prefix `1` to this table, but it is still a `DOCUMENTED RELATIONSHIP`, not a verified row read in this session.

The earlier Kyouka notes report a supplied `PriconneMasterDatabase_10071800.db` with size 52,756,480 bytes and SHA-256 `63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e`. That file was not available in the active Library/runtime for an independent read-only query in this task. No `SELECT` result, row title, `requirement_id`, or record checksum is claimed here.

The PR #120 test also intentionally constructs the sample `AssetBundle` with `truth_version=None`, and it asserts parser/inventory identity rather than a semantic `story_detail` join. Its passing result cannot be used as proof of the `1236001` DB row.

## 8. Story command decoder coverage assessment

### 8.1 What current source recognises

`src/story_deserializer.py` defines command IDs including:

- `TAG=7`;
- `CHOICE=11`;
- `VO=12`;
- `BUSTUP=50`;
- `INSERT_STORY=99`;
- `MULTI_LIPSYNC=102`;
- additional IDs through `MINI_GAME=109`;
- `UNKNOWN=112` as a fallback enum member.

`deserialize_story_raw()` reads command records and returns an enum plus decoded argument strings. It raises when a positive declared argument length exceeds the remaining payload. `deserialize_command()` reverses the byte transform used by this format, attempts Base64 decoding, and decodes text as UTF-8.

### 8.2 High-level normalisation is deliberately narrower

`deserialize_story()` has explicit handling for:

- `PRINT` text aggregation;
- `CHOICE` entries;
- `BUSTUP` block boundaries;
- `TAG` grouping;
- `TITLE`, `SITUATION`, `OUTLINE`, `VO`, and `GOTO` values.

It does not have command-specific high-level cases for `INSERT_STORY`, `MULTI_LIPSYNC`, and most visual/audio/timing command IDs. The raw decoder still returns those as raw command records when they can be decoded. This is not evidence that Kyouka's raw datamining path edits or repacks Story; it is a boundary between generic raw command visibility and the narrower normalised dictionary.

### 8.3 What the tests actually exercise

`tests/test_story_deserializer.py` contains focused tests for:

- truncated positive argument lengths raising `ValueError`;
- a complete argument followed by a zero-length terminator;
- fragmented PRINT text aggregation;
- PRINT fragments separated by BUSTUP blocks;
- 10,000 small PRINT fragments.

It does **not** explicitly test command-specific VO decoding, multiple CHOICE records, TAG grouping semantics, INSERT_STORY, MULTI_LIPSYNC, or unknown numeric command IDs.

The Parser Validation Lab's `ParserLabReport` contains total Story command count, Japanese-bearing command count, parse failures, and per-TextAsset totals. The stage builds an internal command tree containing command names and arguments, but the persisted summary does not expose a per-command-ID histogram. A `parsed` stage therefore means the stream yielded command records without a parser exception; it does not prove every command's semantic arguments or control-flow behavior were interpreted correctly.

### 8.4 Concrete decoder evidence gaps / risks

**Finding A — unknown command ID identity is discarded (`VERIFIED` source behavior).** `deserialize_command()` converts an unrecognised numeric ID to the single `CommandId.UNKNOWN` enum value. The original numeric value is not retained in the returned tuple, and Parser Lab records `command_id.name`, not the unknown integer. A new command introduced by a future game version could therefore be counted as `UNKNOWN` without preserving which ID appeared. Whether any current raw Story sample contains such an ID is `UNRESOLVED`.

**Finding B — malformed text may be accepted with replacement characters (`VERIFIED` source behavior; real-sample impact `UNRESOLVED`).** The decoder calls `base64.b64decode()` without strict validation and decodes UTF-8 with `errors="replace"` in both the normal and fallback branches. Invalid Base64 characters can be tolerated by the default decoder, and invalid UTF-8 can become replacement characters without raising. Parser Lab may consequently report `parsed` even though a text argument was decoded lossily. No supplied sample has been shown to trigger this behavior; this is a concrete validation gap, not a claim that the three accepted files are corrupted.

**Finding C — no command-variant telemetry in acceptance (`VERIFIED` test/source behavior).** Current acceptance checks totals and the existence of Japanese-bearing commands, but not which command IDs occur, how many times each occurs, or whether argument shapes are valid. Therefore the acceptance set cannot currently substantiate actual VO/CHOICE/TAG/INSERT_STORY coverage from its persisted CI result.

**Finding D — raw vs normalised output must remain distinct (`VERIFIED` source behavior).** The high-level normaliser only maps a subset of command types. Any caller relying on `deserialize_story()` as a complete command-preserving representation would lose the unhandled command types from that dictionary. The raw `deserialize_story_raw()` route is the appropriate evidence-preserving form for Kyouka's inspection/indexing objective. No claim is made that the narrower normaliser is used for Kyouka's core inventory path.

### 8.5 Actual variant exercise status

| Variant | Command ID | Decoder recognition | High-level case | Actual occurrence in named supplied raw bundles |
|---|---:|---|---|---|
| TAG grouping | 7 | Yes | Yes | Not recorded per command ID; `UNRESOLVED` |
| CHOICE | 11 | Yes | Yes | Not recorded per command ID; `UNRESOLVED` |
| VO / voice marker | 12 | Yes | Yes | Not recorded per command ID; `UNRESOLVED` |
| INSERT_STORY | 99 | Yes | No explicit high-level case | Not recorded; `UNRESOLVED` |
| MULTI_LIPSYNC | 102 | Yes | No explicit high-level case | Not recorded; `UNRESOLVED` |
| Unknown/new command ID | Other numeric values | Collapsed to `UNKNOWN` | No | Not recorded; exact numeric ID would be lost |

The three PR #120 samples and the prior `5222005` sample have verified command totals in their respective records, but those totals do not reveal which of the variants above were actually present.

## 9. Negative findings and unresolved questions

1. **No current CDN bytes were downloaded.** The Akamai host could not be resolved by the research runtime. The current `10071800` manifest MD5 values are expected metadata only; current local SHA-256 values do not exist in this report.
2. **No direct `story_detail` query for `1236001` was run.** The documented table/key mapping is clear, but the exact `title` and `requirement_id` values remain unverified here.
3. **No command-ID distribution is retained for the accepted samples.** Voice, choice, insert, TAG, and uncommon variants remain unproven as actual sample occurrences.
4. **The older PR test reference `122eda...` is not resolvable at the named repository.** Re-pinning the same expected rows to the available `3613f2e...` snapshot establishes a valid `10071600` reference; the original test comment should not be treated as a reproducible immutable source link.
5. **The current `10071800` snapshot differs from the PR sample fixture values.** The same path and size do not prove byte identity. The three accepted local sample files should be tagged as `10071600` samples, with `10071800` records treated as new manifest targets until their bytes are acquired and verified.
6. **The old `5222005` sample does not match the current `10071800` MD5.** Its original CDN token and TruthVersion remain unresolved. The current manifest row is a new targeted candidate, not proof that the old file has the same content.
7. **No raw sample for `0000011` is present in the accepted repository set.** `tutorial0` is only a manifest field and does not establish semantic ownership or the parser layout.
8. **The hashed SQL snapshot cannot be used as a shortcut for `1236001`.** Numeric occurrences in obfuscated SQL exports are not a semantic table mapping without an independently established schema/table identity. This report does not infer `story_detail` from a coincidental numeric hit.

## 10. Recommended next actions and M3 exit criteria

### 10.1 Smallest targeted sample set

Acquire only the following manifest-selected files from pinned TruthVersion `10071800` after previewing their exact manifest identity in Kyouka:

| Priority | Story ID | Original CDN path | Expected size | Expected MD5 | Pool token | Purpose |
|---|---|---|---:|---|---|---|
| 1 | `5222005` | `a/storydata_5222005.unity3d` | 17,169 | `3c9435996185f0fb282a68bf84ba9ec2` | `e30d721d7e1b6f62` | Compare current event-story bundle with the earlier supplied `seven_story_data` sample; verify raw update and command layout |
| 2 | `0000011` | `a/storydata_0000011.unity3d` | 3,148 | `5524a1246714bb4a3ff8006985981cf1` | `3fe7916c3e72c782` | Test the smallest `tutorial0` sample and determine whether prefix-zero/tutorial command layout differs |

Optional third target: `5222006`, path `a/storydata_5222006.unity3d`, 16,230 bytes, expected MD5 `7dfc55d4f07cd2f21f9f73958ac8f903`, pool token `36d1b52dc419e1ff`. Add it only if `5222005` does not supply a sufficiently distinct event layout or if a paired adjacent-story comparison is needed.

These are three manifest rows at most, not a blanket download. Preserve each downloaded raw file unchanged and record its actual byte size, MD5, SHA-256, manifest revision, pool token, and TruthVersion.

### 10.2 Resolve 1236001 DB row

Use the matching JP `PriconneMasterDatabase_10071800.db` snapshot, after checking its file hash and `PRAGMA quick_check`, to query exactly:

```sql
SELECT story_id, title, requirement_id
FROM story_detail
WHERE story_id = 1236001;
```

First introspect that `story_detail` exists and which of these columns are present; `requirement_id` is optional by documented schema. Record database file SHA-256 and TruthVersion. Then compare the returned title/subtitle with the text extracted from the actual `storydata_1236001` TextAsset. Do not treat the internal TextAsset name or the filename alone as semantic proof.

### 10.3 Record variant coverage instead of only aggregate counts

For every newly acquired sample, record a command histogram keyed by the original numeric command ID, not merely enum name. Preserve unknown numeric IDs. For `TAG`, `CHOICE`, and `VO`, capture argument count and a bounded representative argument shape; for `INSERT_STORY` and `MULTI_LIPSYNC`, preserve all raw arguments and separately record whether a high-level semantic interpretation exists. Add malformed Base64/UTF-8 observations to the report without altering raw payload bytes.

The validation record should distinguish:

- container / SerializedFile load success;
- target TextAsset internal name and Path ID;
- raw payload size and source hash;
- raw command framing success;
- command-ID distribution;
- Japanese-bearing command count;
- semantic Master DB record match;
- raw-file SHA-256 before and after inspection.

### 10.4 Compare the same ID across TruthVersions

For a meaningful multi-version result, compare a bounded pair of `10071600` and `10071800` objects by exact manifest row and actual downloaded bytes. `1001012`, `1209003`, and `1236001` are useful because both snapshots contain them with changed MD5/pool tokens and unchanged expected sizes. `5222005` is useful because it is absent from the available `10071600` manifest snapshot but present in `10071800`. Do not infer semantic content changes from manifest hashes alone; acquire and parse both pinned versions.

### 10.5 M3 exit criteria

M3 should not be marked complete until:

1. at least one additional non-character Story family has an exact raw CDN identity and local integrity verification;
2. at least one distinct tutorial/system candidate has been acquired and its actual internal Unity TextAsset identity established, or the candidate is rejected with evidence;
3. `1236001` has an exact `story_detail` row query result from a pinned JP Master DB and a text-level match or a clearly documented mismatch;
4. the selected samples have command-ID histograms proving which VO/CHOICE/TAG/INSERT_STORY/less-common variants are actually present;
5. at least one same-ID, two-TruthVersion pair has both raw files acquired and inspected, with the manifest-to-bytes link reproduced for each version.

**Affected milestone:** M3 — Source-aware DB → CDN map. The decoder findings also provide an input to the Unity Parser Validation Lab coverage backlog, but this research did not change implementation scope or code.

## 11. `RESEARCH_NOTES.md` summary candidate

> **2026-12-04 — Story coverage and manifest-version follow-up (Task A).** PR #120 is merged as `1.0.77` at `275eb01ec434fbe5f70ea047c54c9b35a6a42494`. The three integrated Story fixtures re-pin to JP TruthVersion `10071600` via `ImaterialC/PriconneAssetExtractor` commit `3613f2e81a8191c873613fceee8b9931a7617f7e` (`versions.json` maps the JP host to `10071600`); the old `122eda...` commit cited in the test comment is not currently resolvable. The JP `10071800` snapshot at `esterTion/redive_master_db_diff` commit `3253b6b85f1cbccc61602fba174b51f1c05b7c3f` contains the same paths and expected sizes but different MD5/pool tokens for `1001012`, `1209003`, and `1236001`. Thus the committed local samples are not proven to be current `10071800` bytes. Current source documents `1236001` as a prefix-1 Character Story routed to `story_detail.story_id=1236001`; actual row values were not queried in this session. An earlier supplied `5222005` raw sample (17,169 bytes, MD5 `285341cf0691e190527225975a54f44a`, SHA-256 `bd0bea28e191de3d98c8d85d56d0c3e017c2028e8b1a7300fa6e36c86b605569`) was independently observed to match `seven_story_data` row `story_id=5222005`, `event_id=10222`, `story_index=6`; its TruthVersion/CDN provenance remains unresolved. The `10071800` manifest now contains a `5222005` row (size 17,169, MD5 `3c9435996185f0fb282a68bf84ba9ec2`, pool `e30d721d7e1b6f62`) and a small `0000011` `tutorial0` candidate (3,148 bytes, MD5 `5524a1246714bb4a3ff8006985981cf1`, pool `3fe7916c3e72c782`). Neither current bundle was downloaded. Source review shows `VO`, `CHOICE`, `TAG`, `INSERT_STORY`, and `MULTI_LIPSYNC` command IDs are defined, but current Parser Lab reports aggregate counts without per-ID histograms and tests do not exercise these variants explicitly. Unknown numeric command IDs collapse to a generic `UNKNOWN`, and Base64/UTF-8 decoding is permissive/lossy by source behavior. Next bounded M3 targets: acquire current `5222005` and `0000011`, query `story_detail` row `1236001` from pinned `10071800` Master DB, and record command histograms plus exact raw hashes. No code, dependencies, branch, or repository files were changed during this research.

## 12. Limitations and attribution

- Manifest rows are direct evidence of expected CDN path, field-2 content MD5, pool token, and expected size for the pinned revision. They are not substitutes for downloading and inspecting the raw resource.
- Prior sample data and prior parser/DB observations are attributed to `RESEARCH_NOTES.md`; they were not re-executed during this task.
- A source-level code behavior is not evidence that a real Story payload exercises that behavior.
- The current JP endpoint was checked live on the research date, but no claim is made about future TruthVersions.
- No exact `10071800` local SHA-256 is available for any newly proposed bundle in this report.
- No universal Story format support conclusion is warranted from the accepted three samples or the older `5222005` sample.

## 13. References

### Kyouka

- [Main commit `275eb01`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/commit/275eb01ec434fbe5f70ea047c54c9b35a6a42494)
- [PR #120](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/120)
- [Final PR-head CI run `47234226169`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47234226169)
- [Post-merge main CI run `47234658754`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47234658754)
- [Post-merge main CI run `47234658714`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47234658714)
- [Story sample acceptance test](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/tests/test_story_sample_acceptance.py)
- [Story decoder](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/src/story_deserializer.py)
- [Parser Validation Lab](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/src/parser_lab.py)
- [Master DB Story table/prefix mapping](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/src/metadata_catalog.py)

### JP manifests and TruthVersion

- [PriconneAssetExtractor commit `3613f2e`](https://github.com/ImaterialC/PriconneAssetExtractor/commit/3613f2e81a8191c873613fceee8b9931a7617f7e)
- [PriconneAssetExtractor `versions.json` at `3613f2e`](https://github.com/ImaterialC/PriconneAssetExtractor/blob/3613f2e81a8191c873613fceee8b9931a7617f7e/versions.json)
- [PriconneAssetExtractor Story manifest at `3613f2e`](https://github.com/ImaterialC/PriconneAssetExtractor/blob/3613f2e81a8191c873613fceee8b9931a7617f7e/manifest/storydata2_assetmanifest)
- [JP 10071800 data snapshot commit `3253b6b`](https://github.com/esterTion/redive_master_db_diff/commit/3253b6b85f1cbccc61602fba174b51f1c05b7c3f)
- [JP 10071800 TruthVersion marker](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%21TruthVersion.txt)
- [JP 10071800 Story manifest](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_storydata2.txt)
- [Live JP TruthVersion endpoint](https://redive.estertion.win/last_version_jp.json)

---

**Research disposition:** Partial completion with actionable manifest expansion and source-level findings. Raw CDN acquisition and direct `1236001` Master DB row verification remain blocked; no claim of universal Story parser support is made.
