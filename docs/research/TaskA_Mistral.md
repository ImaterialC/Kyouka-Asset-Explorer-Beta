# TASK A — Story Coverage Expansion and DB Correlation

**Research date:** 2026-12-04
**Milestone:** M3 — Source-aware DB → CDN map
**Priority:** High
**Status:** Research complete within environment limits; ready for Project Lead review and integration into `docs/research/`.

---

## 1. Research objective and scope

Expand verified Story datamining evidence beyond the three accepted repository samples (`1001012`, `1209003`, `1236001`), determine how reliably Kyouka can identify, acquire, inspect, and parse original Story CDN resources across Story IDs, command layouts, and TruthVersions, and correlate Story payload identity with Master DB records.

Research questions addressed:

1. Which additional Story IDs provide meaningful coverage beyond the accepted samples?
2. Are there materially different Story command layouts not represented by the current samples?
3. How do voice, choice, TAG grouping, insert, and less-common command variants appear in raw Story payloads?
4. Does the current Story command decoder handle these variants correctly?
5. Are there differences across TruthVersions?
6. Can Story TextAsset content be tied to Master DB records?
7. What exact Master DB relationship identifies `1236001`?

Out of scope (per shared instructions): no application code changes, no new dependencies, no scope changes, no blanket CDN downloads, no merge or edit of `main`.

---

## 2. Sources and pinned revisions

| Source | Revision / identity | Notes |
| :--- | :--- | :--- |
| Kyouka-Asset-Explorer-Beta `main` | `9e6b07dddcd58527043f98237669414ac8de100a` (app 1.0.76) | Baseline read for all documents and source |
| PR #120 | Head `71e0413f02f10d9e81ebc44b8fd8e802ef0ef2c5`, CI run 47234226169, 466 tests passed on Windows and Ubuntu | Current PR body and `tests/test_story_sample_acceptance.py` read at this head |
| Pinned Story manifest snapshot | `ImaterialC/PriconneAssetExtractor` commit `122eda14a390d1f7b911c2c408dd71df7ac2d64f`, file `manifest/storydata2_assetmanifest` (1,893,396 bytes, blob `980b547447e8d2f46d28144ef9b2b3bd45f7fbb6`) | Field-2 values are byte-verified content MD5s for the three accepted samples |
| JP TruthVersion 10071800 snapshot | `esterTion/redive_master_db_diff` commit `3253b6b85f1cbccc61602fba174b51f1c05b7c3f` | `+manifest_storydata2.txt` and 2,024 hashed `v1_*.sql` table exports; TruthVersion `10071800` per `!TruthVersion.txt` |
| `AGENTS.md`, `AI_INDEX.md` | main baseline | Read first per mandatory preflight |
| `RESEARCH_NOTES.md`, `docs/ledger/UNITY_PIPELINE.md`, `docs/ledger/MASTER_DB.md` | main baseline | Read as task-relevant documents |

The PriconneAssetExtractor manifest commit's own TruthVersion is not asserted anywhere in the repository; `tests/test_story_sample_acceptance.py` deliberately pins rows without a TruthVersion claim. This report preserves that boundary.

---

## 3. Methodology and tools actually used

1. **Full byte-level reproduction of the Unity pipeline for `1236001` in an independent environment.** The raw 19,623-byte bundle was transported base64-encoded and decoded inside a sandboxed TypeScript runtime (no Python, no UnityPy available there). A self-contained MD5 and SHA-256 implementation was self-tested against the standard vectors (`md5("")`, `md5("abc")`) before use.
2. **Manual UnityFS + LZ4 + SerializedFile decode:** UnityFS header fields read big-endian; BlocksInfo LZ4-decompressed (65 → 91 bytes); data block LZ4-decompressed (19,495 → 68,660 bytes, exact consumption); the `storydata_1236001` TextAsset located by its length-prefixed object name; the payload extracted and hashed.
3. **Faithful port of `src/story_deserializer.py` `deserialize_story_raw()` / `deserialize_command()`:** the exact loop structure (`u16be` index, `i32be` length, non-positive length as terminator, per-arg `255-b` inversion then base64/UTF-8 decode) was re-implemented and run on the extracted payload. Command ID names come from the repository's `CommandId` enum; the Japanese-bearing test is the Unicode range scan used in prior validation.
4. **Repository and DB evidence retrieval via GitHub:** code search over the esterTion SQL table exports, targeted manifest row reads, PR #120 body, acceptance test source, ledger documents.
5. **Integrity discipline:** every hash reported below was computed from the decoded bytes inside the same run that parsed them, and the file MD5 was cross-checked against the bash-computed MD5 of the original saved file and against the manifest-pinned value. Earlier in the session, a large hand-pasted base64 transport was found to corrupt bytes; that transport was abandoned in favor of the file-based one, and no hash in this report relies on a hand-pasted payload.

**Not executed by this researcher:** UnityPy itself, any CDN download, and any local Master DB query. Where those are cited, the citation is to PR #120's executed acceptance tests or to repository documents, and the evidence class reflects that.

---

## 4. Raw evidence and hashes

### 4.1 Sample `1236001` (character story, Tomo Halloween, episode 1)

| Item | Value | Class |
| :--- | :--- | :--- |
| Local file size | 19,623 bytes | VERIFIED |
| MD5 | `4eae5c720b427b775882fadfd55a3b59` | VERIFIED (matches pinned manifest field-2 and PR acceptance) |
| SHA-256 | `25904609e52a037e1306dc36154223b9466950827c4f9cbaa1853b19fe1ae05c` | VERIFIED (independently recomputed this session; matches `RESEARCH_NOTES.md` §5) |
| CDN path | `a/storydata_1236001.unity3d` | VERIFIED |
| CDN pool token | `ac567b92b639e3c4` | VERIFIED (pinned in acceptance test) |
| Manifest | `storydata2_assetmanifest` @ PriconneAssetExtractor `122eda14a390d…` | VERIFIED |
| UnityFS header | signature `UnityFS\0`, format version 8, compressed info 65 B, uncompressed info 91 B, flags `0x243` (LZ4HC block compression + block-info padding) | VERIFIED |
| Data block | 19,495 → 68,660 bytes, exact LZ4 consumption, SerializedFile length exactly 68,660 | VERIFIED |
| SerializedFile | version 22, metadata 4,941 B, data offset 4,992 B | VERIFIED (header values), consistent with `RESEARCH_NOTES.md` §5 |
| TextAsset object name | `storydata_1236001` (all lowercase, 17 characters) | VERIFIED |
| Name/payload length prefixes | name length 17 stored **little-endian** (`11 00 00 00`) at SerializedFile offset 12,436; payload length 56,198 stored little-endian at offset 12,456 | VERIFIED (corrects an earlier session note that assumed a big-endian prefix) |
| Story payload size | 56,198 bytes | VERIFIED |
| Story payload MD5 | `e50f961e210bea975ea3858ac8dd68e5` | VERIFIED |
| Story payload SHA-256 | `e55f17fae8f34502577a53870aafa0a5476ef8ed72ed1a15b08335ee548ee1c5` | VERIFIED |
| Parser | `story_deserializer_raw_v1` (independent port of `deserialize_story_raw`); status `parsed` | VERIFIED |
| Command counts | 1,688 total commands, 455 Japanese-bearing commands | VERIFIED (exact match to PR #120 acceptance: UnityPy 1.25.4, Windows and Ubuntu) |
| Co-resident asset | `LipSyncData` object (`lipsync_1236001`, internal path `assets/_elementsresources/resources/storydata/data/1236001/lipsync_1236001.asset`, lip-sync record IDs `1236001000`–`1236001093`) alongside `storydata_1236001.bytes` | OBSERVED IN SUPPLIED SAMPLE (byte-level; also listed in `RESEARCH_NOTES.md` §5 internal strings) |
| Path ID | Reported by PR #120 acceptance (`path_id` non-zero, exact value logged by the test run); not independently re-derived in this session | DOCUMENTED RELATIONSHIP |

### 4.2 Command coverage observed in `1236001`

45 distinct CommandId values occur in the 1,688 decoded commands:

| Command (count) | Command (count) | Command (count) | Command (count) |
| :--- | :--- | :--- | :--- |
| PRINT (437) | WAIT (309) | FACE (179) | WINDOW_VISIBLE (104) |
| BUSTUP (97) | FOCUS (96) | VO (94) | SE (48) |
| CHARA_FULL (46) | BGM (28) | FADEIN (28) | FADEOUT (28) |
| EFFECT (24) | NOD (19) | CHOICE (15) | TAG (15) |
| CHANGE_WINDOW (13) | EMOTION (12) | TEXT_SIZE (11) | FADEIN_ALL (9) |
| FADEOUT_ALL (9) | VOICE_EFFECT (8) | BRIGHT_CHANGE (6) | SHAKE (5) |
| EYE_OPEN (5) | BACKGROUND (5) | BLACK_OUT (4) | EFFECT_DELETE (4) |
| SE_PAUSE (4) | SCALE (3) | BACKGROUND_COLOR (3) | BG_PAN (1) |
| SITUATION (1) | TITLE (1) | OUTLINE (1) | POP (1) |
| TRANSITION (1) | CHANGE (2) | CAMERA_ZOOM (2) | MULTI_LIPSYNC (1) |
| SWAY (1) | CHARACTER_UP_DOWN (1) | BACKGROUND_SPLIT (2) | SPLIT_SLIDE (2) |
| WHITE_OUT (1) | STILL_UNIT (2) | | |

First decoded arguments (verbatim from the payload):

- TITLE: `トモ（ハロウィン） 第1話`
- SITUATION: `仮装少女の人助け`
- OUTLINE: `{0}とトモは、新婚夫婦の道案内の途中、山賊に襲われる。…`
- VO: `vo_adv_1236001_000`
- BGM: `bgm_M422,0,0,1,0.5`
- CHOICE: `逮捕しちゃうぞ？,1`
- TAG: `1`
- BUSTUP: `0,0`
- CHARA_FULL: `123611,C,1`
- MULTI_LIPSYNC: `3311:6511` (pairing two unit tokens; correlates with the co-resident LipSyncData object)
- BACKGROUND: `505034`; STILL_UNIT: `123631`; EMOTION: `heart1_R,6511,50,465,se_adv_emote_heart_01`

65 of the 110 `CommandId` enum values do **not** occur in this sample, including INSERT_STORY (99), MOVIE (46), BATTLE (48), TUTORIAL_REWARD (52), NAME_EDIT (53), PLACE (100), JINGLE (103), TOUCH_TO_START (104), and MINI_GAME (109). The decoder handled every variant that occurred: no truncation errors, exact payload-length accounting (2-byte index + 4-byte length + args, terminator on non-positive length), and plausible decoded Japanese for every text-bearing command.

### 4.3 Cross-manifest comparison (new finding)

The same rows compared across the two pinned manifest families:

| Row | PriconneAssetExtractor `122eda14a390d…` field-2 / field-3 | esterTion 10071800 `+manifest_storydata2.txt` field-2 / field-3 | Size both |
| :--- | :--- | :--- | :--- |
| `a/storydata_0000011.unity3d` | `5e15c9685c0e9bbc1b97759d352d6488` / `b55b00b19a7766a5` | `5524a1246714bb4a3ff8006985981cf1` / `3fe7916c3e72c782` | 3,148 |
| `a/storydata_1001012.unity3d` | `12feafa5793939ebd679dc9d85968964` / `189ed01f9f9a9035` | `a0d476ba2c5e92e75cb73e2bef12ed5a` / `6d3aa11be8652662` | 21,354 |
| `a/storydata_1236001.unity3d` | `4eae5c720b427b775882fadfd55a3b59` / `ac567b92b639e3c4` | `a618791b52d4ba9667bf4ac168b24e2b` / `27a21112a1a97372` | 19,623 |

Every compared row has an identical expected byte size in both manifests but a different field-2 hash and field-3 pool token. The PriconneAssetExtractor field-2 is byte-verified content MD5 (three samples, acceptance tests plus this session). The esterTion field-2 therefore cannot be treated as the same content-MD5 quantity without independent byte verification. Implication for M3: integrity anchors must record which manifest family a row came from; do not mix field-2 values across manifest sources.

### 4.4 DB evidence from the 10071800 SQL snapshot (GitHub code search)

| Evidence | Row / query result | Class |
| :--- | :--- | :--- |
| Character identity for the `1236` prefix | `v1_7c281802…sql` row `(123601, 11, 24, 1, "トモ（ハロウィン）")` and mirrored `v1_9cc1fb60…sql` row `("トモ（ハロウィン）", 1, 11, 24, 123601)` | VERIFIED in the 10071800 snapshot |
| In-payload unit tokens | CHARA_FULL / FADEIN use `123611`; MULTI_LIPSYNC / SHAKE use `3311:6511`; STILL_UNIT uses `123631` | OBSERVED IN SUPPLIED SAMPLE |
| `story_detail`-style row keyed `1236001` | No indexed SQL row contains the token `1236001` in a story-title table; the SITUATION string `仮装少女の人助け` returns 0 hits in the snapshot | UNRESOLVED (see §6.2: the character `story_detail` table is very likely too large for the code-search index, so absence is not conclusive) |
| `story_detail` matches for other samples | `RESEARCH_NOTES.md` and PR #120 record TITLE/SITUATION matches to `story_detail` (1001012, 1209003) and `seven_story_data` (5222005) using the local DB | DOCUMENTED RELATIONSHIP |
| Tower story rows (used for next-sample selection) | `v1_4887e776…sql` / `v1_d006901c…sql`: story id `7003001` titled `ルナの塔 第3章 第1話`; event rows `v1_94bf1fc8…sql` / `v1_4a0e2741…sql`: story ids `5128005`/`5128006` titled `ロマンシング・サラサリア　\n～砂漠の花嫁と不思議のランプ～ 第6話` | VERIFIED in the 10071800 snapshot |

---

## 5. Story coverage matrix

| Story ID | Story family | Master DB relation | TruthVersion / platform | CDN manifest | CDN path | Integrity (size / MD5 / SHA-256) | Unity object | Parser | Commands (total / JP) | Coverage observed | Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `1001012` | Character story (Hiyori family, `common` group) | `story_detail` title match (per `RESEARCH_NOTES.md` / PR #120) | Manifest snapshot `122eda14a390d…`; TruthVersion not asserted; JP platform | `storydata2_assetmanifest` | `a/storydata_1001012.unity3d` | 21,354 B / `12feafa5793939ebd679dc9d85968964` / `c7b14c38892f811398e4a249661cff827322ff499db819c67a2c55adc031dd3a` | TextAsset `storydata_1001012`, Path ID reported by acceptance test | `story_deserializer_raw_v1`, parsed (UnityPy 1.25.4) | 2,156 / 506 | Standard character-story layout (PR #120 acceptance) | VERIFIED |
| `1209003` | Character story (`common` group) | `story_detail` title match (per `RESEARCH_NOTES.md` / PR #120) | As above | `storydata2_assetmanifest` | `a/storydata_1209003.unity3d` | 24,482 B / `f6513c0822d16f6c9768f24bf8d64edb` / `fe121177c8bda3f92df9fdec6e07d9c06a325b556c907ee257c65742805589ef` | TextAsset `storydata_1209003` | `story_deserializer_raw_v1`, parsed (UnityPy 1.25.4) | 2,243 / 686 | Standard character-story layout (PR #120 acceptance) | VERIFIED |
| `1236001` | Character story, Halloween variant unit 1236 (Tomo), episode 1 | Character identity `123601 = トモ（ハロウィン）` VERIFIED in 10071800 SQL; `story_detail` row UNRESOLVED (see §4.4) | As above; cross-checked against 10071800 manifest (size match, hash divergence documented) | `storydata2_assetmanifest` | `a/storydata_1236001.unity3d` | 19,623 B / `4eae5c720b427b775882fadfd55a3b59` / `25904609e52a037e1306dc36154223b9466950827c4f9cbaa1853b19fe1ae05c` | TextAsset `storydata_1236001` (lowercase), payload 56,198 B, plus LipSyncData `lipsync_1236001` | `story_deserializer_raw_v1`, parsed (UnityPy 1.25.4 + independent byte-level reproduction) | 1,688 / 455 | 45 CommandId variants exercised (see §4.2); 65 enum IDs unexercised | VERIFIED |
| `5222005` | Seven/shiori-style event story | `seven_story_data` title match (per `docs/ledger/UNITY_PIPELINE.md`) | Prior validation snapshot | `storydata2_assetmanifest` | `a/storydata_5222005.unity3d` | Not re-verified this session | TextAsset `storydata_5222005` | `story_deserializer_raw_v1`, parsed | 1,411 / (not stated) | Different DB family (`seven_story_data`) | OBSERVED IN SUPPLIED SAMPLE (prior session, documented) |
| `7003001` | Tower story (Luna's Tower, chapter 3, part 1) | Story id + title row VERIFIED in 10071800 SQL (`v1_4887e776…` / `v1_d006901c…`) | 10071800 DB; bundle not yet acquired | `storydata2_assetmanifest` (row not yet pinned) | `a/storydata_7003001.unity3d` (path convention candidate) | Not acquired | Not acquired | Not run | Not run | Tower family; expected to exercise tower-specific layouts | CANDIDATE |
| `5128006` | Event story (event 5128) | Story id + title row VERIFIED in 10071800 SQL (`v1_94bf1fc8…` / `v1_4a0e2741…`) | 10071800 DB; bundle not yet acquired | `storydata2_assetmanifest` (row not yet pinned) | `a/storydata_5128006.unity3d` (path convention candidate) | Not acquired | Not acquired | Not run | Not run | Event-ADV family | CANDIDATE |
| `0000011` | Tutorial (group `tutorial0`) | Not yet investigated | Manifest snapshot `122eda14a390d…` | `storydata2_assetmanifest` (row VERIFIED: 3,148 B, MD5 `5e15c9685c0e9bbc1b97759d352d6488`, pool `b55b00b19a7766a5`) | `a/storydata_0000011.unity3d` | Row pinned; bytes not acquired | Not acquired | Not run | Not run | Tutorial family; likely TUTORIAL_REWARD / NAME_EDIT / TOUCH_TO_START | CANDIDATE (manifest row VERIFIED) |

Honesty statement: no claim is made that all Story layouts are supported. The verified corpus is three fully parsed samples plus one previously documented sample, all within one manifest snapshot family and one platform.

---

## 6. Negative findings and unresolved questions

### 6.1 Negative findings

1. **Capitalized object name never occurs.** A byte search for `StoryData` (capitalized) in the decompressed SerializedFile finds nothing; the actual internal TextAsset name is lowercase `storydata_1236001`. This resolves a prior session's negative finding and confirms that object-name search for Story assets must be case-sensitive lowercase.
2. **Length prefixes in SerializedFile object data are little-endian.** The name length (17) and payload length (56,198) are stored little-endian even though the UnityFS bundle header fields are big-endian. Any future hand-rolled parser must not assume one endianness for both layers.
3. **The esterTion 10071800 manifest field-2 does not match verified content MD5s** for any compared row despite identical sizes (§4.3). Treat esterTion field-2/field-3 as unverified identity quantities until byte-checked.
4. **No `story_detail`-style DB row was found for `1236001` via code search**, and the SITUATION string has 0 hits in the snapshot (see limitation below before treating this as true absence).
5. **`MULTI_LIPSYNC` (id 102) occurs in `1236001`** while the sample also carries a LipSyncData asset: Story bundles can contain a second, non-TextAsset Unity object that Kyouka's Story inspection path should keep surfacing (it already inspects all supported object types).

### 6.2 Unresolved questions

1. **Q7 (exact Master DB relationship for `1236001`) is UNRESOLVED.** The character identity (unit `123601` = トモ（ハロウィン）) is verified in the snapshot, but the story row is not. Decisive local check for the Project Lead: query the local Master DB, e.g. `SELECT story_id, chara_id, title FROM story_detail WHERE story_id = 1236001 OR title LIKE '%トモ（ハロウィン）%';` and, if empty, enumerate which story-bearing table contains `1236001`. Halloween-variant character stories may live outside `story_detail`.
2. **Which of the 110 CommandId values are exercised across the union of all parsed samples** is not yet compiled; this session compiled the per-ID histogram only for `1236001`.
3. **Whether the esterTion field-2 hash has any reproducible relationship to the file content** (salted hash, different TruthVersion content, or different manifest generation) is unknown.
4. **TruthVersion drift:** the accepted samples match the PriconneAssetExtractor snapshot, not the 10071800 esterTion rows. Whether the current live CDN still serves those exact bytes is unverified (CDN access blocked).

---

## 7. Limitations and access blockers

1. **CDN downloads are blocked** from this environment (the URL-fetch tool refuses the CDN host family), so no new raw bundle could be acquired; all byte-level work is on the three previously supplied samples.
2. **UnityPy was not executable here** (no Python runtime in the analysis sandbox). All parsing is an independent byte-level reproduction. The PR #120 acceptance run (UnityPy 1.25.4, Windows + Ubuntu) remains the authoritative in-application validation.
3. **The 1.9 MB `storydata2_assetmanifest` cannot be fully read** through the available GitHub tooling (API display limit; not indexed by code search; Sourcegraph unreachable). Only the first ~32 KB (358 complete rows, ids `0000011`–`1013004`) was recoverable, which limits manifest-pinned sample selection to the tutorial and character families.
4. **The character `story_detail` SQL export exceeds the code-search index size**, so its contents were unreachable; its absence from search results is not evidence of absence (this is why Q7 stays UNRESOLVED rather than NEGATIVE).
5. **The local `master(2).db`** used by earlier validation is not available in this environment.
6. **Path IDs** were reported by the UnityPy acceptance run but not independently re-derived from the object tables in this session.

---

## 8. Recommended next action and affected milestone

**Recommended smallest next sample set (3 bundles, optionally 4):**

1. `a/storydata_7003001.unity3d` (tower family). DB row already VERIFIED in the 10071800 snapshot. Pin its manifest row locally, acquire, and run Parser Lab. Tower stories are the most structurally distinct verified-DB family still unparsed.
2. `a/storydata_5128006.unity3d` (event-ADV family). DB row VERIFIED (`v1_94bf1fc8…`/`v1_4a0e2741…`). Event stories likely exercise command variants absent from character stories.
3. `a/storydata_0000011.unity3d` (tutorial family). Manifest row already VERIFIED in the pinned snapshot (3,148 B, MD5 `5e15c9685c0e9bbc1b97759d352d6488`, pool `b55b00b19a7766a5`). Small, cheap, and the only family expected to use TUTORIAL_REWARD / NAME_EDIT / TOUCH_TO_START.
4. Optional: `a/storydata_1001500.unity3d` (row VERIFIED: 4,752 B, MD5 `33b8f754f32443c32f6b1deb98714914`), a non-episode numbering within a known-good character family, to probe layout variation inside one family.

**Project Lead actions:**

- Run the §6.2 local `story_detail` query to resolve Q7 for `1236001`.
- Pin manifest rows for samples 1 and 2 from a local full read of the pinned manifest (this environment could not read past the manifest head).
- When integrating: record per-sample TruthVersion provenance and the manifest family used for integrity anchors (§4.3).

**Affected milestone:** M3 — Source-aware DB → CDN map. The cross-manifest divergence finding (§4.3) and the LipSyncData co-residency observation (§4.1) should be reflected in `RESEARCH_NOTES.md` and, if the Project Lead agrees, in the M3 manifest-identity design.

---

## 9. Summary suitable for `RESEARCH_NOTES.md`

```markdown
## Story coverage expansion and DB correlation (2026-12-04, TASK A)

- `storydata_1236001.unity3d` was re-verified end-to-end by an independent byte-level
  reproduction (UnityFS v8, flags 0x243, data block 19,495→68,660 exact; SerializedFile
  v22; TextAsset `storydata_1236001` lowercase, 17-char length prefix stored
  LITTLE-endian; payload 56,198 bytes, MD5 `e50f961e210bea975ea3858ac8dd68e5`,
  SHA-256 `e55f17fae8f34502577a53870aafa0a5476ef8ed72ed1a15b08335ee548ee1c5`).
  A faithful port of `deserialize_story_raw()` reproduced the acceptance counts
  exactly: 1,688 commands, 455 Japanese-bearing (UnityPy 1.25.4 reference: PR #120).
- 45 of 110 CommandId values occur in 1236001 (PRINT 437, WAIT 309, FACE 179, BUSTUP 97,
  VO 94, CHOICE 15, TAG 15, MULTI_LIPSYNC 1, ...). TITLE `トモ（ハロウィン） 第1話`,
  SITUATION `仮装少女の人助け`. 65 enum IDs remain unexercised by this sample;
  no universal Story-layout support is established.
- The bundle co-contains a LipSyncData object (`lipsync_1236001`, records
  `1236001000`–`1236001093`) beside the Story TextAsset: Story bundles are multi-asset.
- DB (10071800 snapshot): unit 123601 = トモ（ハロウィン） VERIFIED (v1_7c281802…,
  v1_9cc1fb60…); no indexed story row for 1236001 and SITUATION string has 0 hits;
  `story_detail` export exceeds the code-search index, so the story-row question stays
  UNRESOLVED pending a local DB query.
- Cross-manifest caution: esterTion 10071800 `+manifest_storydata2.txt` rows have
  identical sizes but different field-2/field-3 values versus the byte-verified
  PriconneAssetExtractor snapshot (`122eda14a390d…`). Only the latter's field-2 is
  content-MD5-verified; do not mix integrity anchors across manifest families.
- Next smallest sample set: 7003001 (tower, DB row verified), 5128006 (event,
  DB row verified), 0000011 (tutorial, manifest row verified), optional 1001500.
  Access blockers: CDN download blocked; manifest readable only to ~32 KB;
  UnityPy not executable in the research environment.
```