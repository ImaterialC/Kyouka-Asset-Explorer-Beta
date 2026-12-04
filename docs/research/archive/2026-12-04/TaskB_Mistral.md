# Kyouka Asset Explorer — Research Report

## Task B — Monster Text: Original CDN Source Investigation

**Milestone:** M3 — Source-aware DB → CDN map
**Priority:** Very high
**Research date:** 2026-12-04
**Researcher:** Independent research agent (Task B)
**Status:** Complete. No application code, dependencies, or product scope were changed. No downloads were made from the game CDN.

---

## 1. Research objective and scope

Determine whether Monster descriptions have a direct text-bearing CDN source, whether they are Master DB-only for the inspected version, or whether the relationship remains unresolved.

Sub-questions addressed:

1. Exact relevant columns and keys in `unit_enemy_data`.
2. Whether `enemy_comment_override` exists in the currently inspected database schema, and its actual relationship to the Monster description records.
3. Documented CDN resource relationships for these records.
4. Which manifest families contain plausible resource candidates, and why.
5. Whether a small number of strong candidates can be acquired and inspected for the actual Japanese source text.
6. Whether an exact text fingerprint occurs inside any acquired raw Unity/CDN resource.
7. Whether there is evidence of duplicate or secondary representations of Monster text.

**In scope:** Master DB schema/records, source code of Kyouka main, the pinned JP 10071800 SQL dataset, and a metadata-only scan of pinned CDN manifest families. **Out of scope:** blanket CDN downloads, CDB decryption, application changes.

---

## 2. Sources and pinned revisions

| Source | Identity | Notes |
| :--- | :--- | :--- |
| Kyouka main (task baseline) | commit `9e6b07dddcd58527043f98237669414ac8de100a`, application 1.0.76 | Read `AGENTS.md`, `AI_INDEX.md`, `RESEARCH_NOTES.md`, `LEDGER.md`, `docs/ledger/MASTER_DB.md`, `src/metadata_asset_links.py`, `src/metadata_catalog.py`, `src/db_updater.py`, `src/master_db_translation.py` |
| Live `main` at report time | commit `275eb01ec434fbe5f70ea047c54c9b35a6a42494`, application 1.0.77 | PR #120 was **merged** 2026-12-04T00:15:05Z (merged head `71e0413f02f10d9e81ebc44b8fd8e802ef0ef2c5`, not the `b1bec8f…` head named in the task brief). The task brief's "active PR" state was stale; nothing in this report depends on PR #120 content |
| PR #120 | [#120](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/120) | Story acceptance + Guildhouse source-role clarification. Contains no Monster-specific work; reviewed to avoid repeating it |
| JP 10071800 SQL dataset | `esterTion/redive_master_db_diff` @ commit [`3253b6b85f1cbccc61602fba174b51f1c05b7c3f`](https://github.com/esterTion/redive_master_db_diff/commit/3253b6b85f1cbccc61602fba174b51f1c05b7c3f) | 2,024 hashed `v1_*.sql` exports + manifests (RESEARCH_NOTES §6) |
| `unit_enemy_data` 10071800 export | [`v1_6765820aa815dae20c20c2c16a97cf9b6cd77574e674348ff3d246385b82b63e.sql`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_6765820aa815dae20c20c2c16a97cf9b6cd77574e674348ff3d246385b82b63e.sql) | Directly fetched and inspected this run |
| Reference manifests | `ImaterialC/PriconneAssetExtractor` @ commit [`122eda14a390d1f7b911c2c408dd71df7ac2d64f`](https://github.com/ImaterialC/PriconneAssetExtractor/commit/122eda14a390d1f7b911c2c408dd71df7ac2d64f), `manifest/` directory | Metadata-only scan of 45 of 49 families |
| Live JP version endpoint | [redive.estertion.win/last_version_jp.json](https://redive.estertion.win/last_version_jp.json) | Re-resolved this run: `TruthVersion=10071800`, `hash=70030f0182609d42e5ed6981a2003c7c`, `PrefabVer=10046900`. The pinned snapshot is still current |
| Historical table-name map | `esterTion/unity-texture-toolkit` @ `138aa6a9bda38a98dc247942cfb4ab1d4026619f`, `redive/nameMap.json` | 594 tables; used for negative evidence only |
| Researcher-reported CDB evidence | `ImaterialC/Kyouka-Reference` files `2Qwen.txt`, `3qwen.txt` | Used as researcher-reported context, not as independent proof |
| Supplied Master DB sample | `master(2).db` / `PriconneMasterDatabase_10071800.db`, 52,756,480 bytes, SHA-256 `63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e` | Not accessible in this research runtime; relied on previously recorded observations (RESEARCH_NOTES §2, §13) and current Kyouka source schema requirements |

---

## 3. Methodology and tools actually used

1. Read `AGENTS.md` and `AI_INDEX.md`, then only the task-relevant documents (Master DB ledger, research notes, the four source modules named above), plus the live PR #120 diff file list.
2. Re-resolved the live JP TruthVersion endpoint to confirm the pinned 10071800 snapshot is still current.
3. Directly fetched the pinned `unit_enemy_data` SQL export and inspected its `CREATE TABLE` statement and the first INSERT rows (the export uses obfuscated table **and column** names; semantic mapping was done by ordinal position and exact record values, not by filename or ID guessing).
4. Attempted to derive the `v1_<hash>` export filenames for `enemy_parameter` / `enemy_comment_override` by hash construction (plain SHA-256 of table name, plus salt variants). All failed; the obfuscated table names are game-side values with a versioned salt, so the mapping cannot be derived from the table name. Cross-checked the 2024 `nameMap.json` (594 tables) for coverage.
5. Performed a **metadata-only** scan (no CDN downloads) of 45 of the 49 manifest families at the pinned `PriconneAssetExtractor` commit, counting and sampling every entry whose filename contains `enemy`.
6. Verified, in current Kyouka source at `9e6b07d`, the exact Monster-related schema expectations, candidate-query behavior, and the `enemy_comment_override` join logic.
7. Attempted one bounded CDN pool reachability probe using an already-published manifest row's pool token (no bulk download); the request was blocked by the web-access layer of this environment.
8. **Not done:** acquiring any Unity bundle, running UnityPy/Parser Validation Lab, decrypting CDB, and any in-bundle Japanese fingerprint search. These were skipped because the manifest scan produced **zero text-bearing candidate bundles** to acquire (see §5.5).

---

## 4. Raw evidence

### 4.1 `unit_enemy_data` SQL export schema (fetched this run)

`CREATE TABLE` from `v1_6765820…sql` at commit `3253b6b8…`, exactly as served (table and column names are the game's own obfuscated `v1_…` values):

```sql
CREATE TABLE 'v1_6765820aa815dae20c20c2c16a97cf9b6cd77574e674348ff3d246385b82b63e' (
  '7ffed0832b6142e3916794bde8b455b3da46c60d00a77abbef9bb78b44f70a26' INTEGER NOT NULL,
  '523d1091938f1111afe80685073f707576149aa04dfa7d270400de8f4acb2038' INTEGER NOT NULL,
  '1b440f8fa1037152eb2e863de857005d0ffb99b9b89e2f81e9d10f0eedc84d5e' INTEGER NOT NULL,
  '886f2bad7bdce70a8d5536b0696b0b2a00b5913fb2a3c55e6848b89a5ed64664' TEXT NOT NULL,
  '8f81ff3222005cf5b3a1c8cb936cd221d0cb0e1b8906c39c2a36da6541037a05' TEXT NOT NULL,
  '102564277c67c58eac2c2a32c75a8abf916a94ca555a7413f4dda53e90e97a17' INTEGER NOT NULL,
  '198080fc0abf31ccc637232775e3e9f560f7517ec4f042123baf91dccc6360fc' INTEGER NOT NULL,
  '3dcc6408dd9b4ecdb6c1a9c4908d5a248d0e5cdfda3160acba5aaea9fd307044' REAL NOT NULL,
  '5928dcc5696c75cc39d2518071baad91407cd50cf50e3ca38a3a9bcb26c6b688' INTEGER NOT NULL,
  '3cfccb87e65177745bfdc72c83c402263a58d3702358e0ff9648fdcd5ae91d86' INTEGER NOT NULL,
  'd16be5c040317cc8dbea9e71bc143df293800dd0ae23c9502536103c94a5f9cf' INTEGER NOT NULL,
  '5b842c9b9eae2b7d8861a9a17fd7972f162914faf2bf87f788599bee2d67252b' INTEGER NOT NULL,
  '68747d8544f15ddf18f8860fd1e352e9047bb24237c94cd33d874599626e3b28' INTEGER NOT NULL,
  PRIMARY KEY('198080fc0abf31ccc637232775e3e9f560f7517ec4f042123baf91dccc6360fc'));
```

13 columns: INTEGER, INTEGER, INTEGER, TEXT, TEXT, INTEGER, INTEGER (PRIMARY KEY), REAL, INTEGER, INTEGER, INTEGER, INTEGER, INTEGER.

### 4.2 First INSERT rows (fetched this run, verbatim)

```sql
INSERT INTO `v1_6765820…` VALUES (800, 0, 200100, "ウキキー", "【物理】遠距離攻撃\n大きな岩を投げて、遠くから\n攻撃してくるサルの魔物。", 0, 200100, 3.5, 0, 270, 0, 0, 1);
INSERT INTO `v1_6765820…` VALUES (360, 0, 200100, "ウキキー", "【物理】遠距離攻撃\n大きな岩を投げて、遠くから\n攻撃してくるサルの魔物。", 0, 200101, 3.5, 0, 270, 0, 0, 1);
INSERT INTO `v1_6765820…` VALUES (800, 0, 200200, "バルーンバード", "【回復】範囲回復\nぷっくりお腹に溜めた魔力を、\n癒しの波動に変えるトリの魔物。", 0, 200200, 3, 0, 270, 0, 0, 1);
```

Observations:

- Ordinal 3 = `unit_id` (200100, 200100, 200200) and ordinal 4 = `unit_name` (ウキキー, バルーンバード). The ordinal-5 TEXT column carries the complete Japanese monster comment. This independently re-confirms, at the raw-record level, the exact sample evidence previously recorded in RESEARCH_NOTES §6 (`unit_id=200100`, `ウキキー`, complete monster comment).
- The PRIMARY KEY column (ordinal 7) is a per-row unique ID: rows 1 and 2 share `unit_id=200100` and **byte-identical** name/comment text but differ in the PK (200100 vs 200101) and in ordinal 1 (800 vs 360). Row 3 (PK 200200) carries different text for a different monster.
- Note on access: the fetch served the first ~32,793 characters of the export (CREATE TABLE plus the leading INSERT block, ordered by `unit_id`, which conveniently begins at 200100). The remaining rows of the 2,482-row export were not re-fetched this run; row-count equality for this export was previously established (RESEARCH_NOTES §6; researcher-reported in `Kyouka-Reference/2Qwen.txt`).

### 4.3 Kyouka source schema expectations (verified in source at `9e6b07d`)

- `src/db_updater.py`: `REQUIRED_TABLE_COLUMNS["unit_enemy_data"] = {"unit_id", "prefab_id", "motion_type"}` — the updater refuses a Master DB lacking these columns.
- `src/metadata_catalog.py`: the `monsters` group is `("unit_enemy_data",)` with `required_columns=("unit_id", "unit_name")` and `required_any_columns=("comment", "description")`; the "Monster descriptions" category is `("unit_enemy_data", "enemy_comment_override")`.
- `src/master_db_translation.py`: `_enemy_parameter_matches()` resolves override IDs **only** by exact `enemy_comment_override.enemy_id = enemy_parameter.enemy_id` equality; it requires both tables to exist and both to expose an `enemy_id` column; unmatched overrides remain exported and marked (`status: "no_exact_match"` / `"source_unavailable"`; `join` recorded verbatim in the exported context).
- `src/metadata_asset_links.py`: for `unit_enemy_data` rows the plan states the description "is already in master.db", queries CDN only for possible supporting visual bundles (`unit_id` as `enemy_unit_id`, `prefab_id` as `enemy_prefab_id` "DB-backed visual-resource candidate"), and explicitly warns that filename hits are not semantic proof. For `enemy_comment_override` rows: "This override description is already stored in master.db … no direct CDN mapping is established by that row."

### 4.4 `enemy_comment_override` in the datasets

- Supplied 10071800-snapshot Master DB: exists, 261 rows, all 261 `comment` values contain Japanese (RESEARCH_NOTES §2; row count also reported in `Kyouka-Reference/2Qwen.txt` row-count evidence).
- 2024 `nameMap.json` (594 tables): **absent** — the table post-dates that map's table inventory.
- 10071800 SQL export dataset (2,024 files): export filename **not identified**. `Kyouka-Reference/3qwen.txt` records the same open item (`('enemy_comment_override', None)` with `status: 'UNKNOWN_EXPORT_NAME'`). This run confirmed the filename cannot be derived: plain SHA-256 of the table name (and salt variants) does not match the known `unit_enemy_data` filename hash, because the `v1_` names are game-side obfuscated identifiers, not content-addressed names.
- `Kyouka-Reference/2Qwen.txt` (researcher-reported, not independently reproduced): in the raw decrypted 10071800 DB, the 2,024 `v1_` tables form 766 distinct (rowcount, ncols) groups, 647 of which are exact pairs — a reported duplicate/decoy-table hypothesis that further complicates name-free table identification.

### 4.5 Manifest scan result (45 of 49 families, pinned commit `122eda14`, metadata-only)

Every entry whose filename contains `enemy`:

| Manifest family | Matching entries | Nature |
| :--- | --- | :--- |
| `spine2_assetmanifest` | 6 — `a/spine_sdcolorenemy_202901_1.unity3d`, `…_302200_1`, `…_304900_1`, `…_305300_1`, `…_305600_1`, `…_307200_1` | Supporting visual (SD color) resources keyed by Unit-style IDs; filename/ID candidates only |
| `clanbattle2_assetmanifest` | 2 — `a/clanbattle_clan_battle_notice_enemy01.unity3d`, `…enemy02.unity3d` | UI notice resources (visual) |
| `event2_assetmanifest` | 2 — `a/event_enemypedestal.unity3d`, `a/event_partseventacnbattlemapenemystatus.unity3d` | UI parts (visual) |
| `minigame2_assetmanifest` | 2 — `a/minigame_nbbeffectenemydead.unity3d`, `a/minigame_nbbenemy.unity3d` | Minigame effect/sprite resources (visual) |
| All other 41 scanned families | 0 | — |

Zero matches: `unit2_assetmanifest` (560,000 bytes, fully scanned), `all2_assetmanifest` (579,585 bytes, fully scanned), `room2`, `bg2`, `atlasngui2`, `howtoplay2`, `lipsyncothers2`, and 36 more (full scan). Not scanned (size limits of this runtime's fetch path): `icon2_assetmanifest` (first ~32 KB scanned, 335 lines, 0 enemy matches; remainder of ~2 MB unscanned), `soundmanifest` (2.6 MB), `movie2manifest`, `storydata2_assetmanifest` (1.9 MB). These four have low plausibility for enemy text (icon/voice/movie/story naming, and `storydata_` names carry Story IDs, not enemy IDs), but the boundary is recorded rather than assumed away.

### 4.6 CDN reachability probe

One bounded probe of an already-published pool URL (the 197,638-byte `consttext` bundle row's pool token `eb262277b5d1cfc7`, from the previously pinned manifest snapshot) was attempted. The web-access layer of this environment refused the binary endpoint. This is an access limitation of the research environment, not evidence about the CDN or the resource.

---

## 5. Findings with evidence classifications

### 5.1 `unit_enemy_data` exact schema and keys (RQ1)

- **VERIFIED (raw record, this run):** the 10071800 export of `unit_enemy_data` has 13 columns with PRIMARY KEY on ordinal 7 (INTEGER, per-row unique); ordinal 3 = `unit_id`, ordinal 4 = `unit_name`, ordinal 5 = the Japanese monster comment (full multi-line text present in the export).
- **VERIFIED (source, `9e6b07d`):** the deobfuscated Master DB must contain `unit_id`, `prefab_id`, `motion_type` in `unit_enemy_data` (enforced by `db_updater`), and Kyouka's Monster category reads `unit_name` plus `comment`/`description`.
- **UNRESOLVED (bounded):** the semantic names of the remaining obfuscated columns (ordinals 1, 2, 6, 8–13, including which ordinal is `prefab_id` and which is `motion_type`) were not re-derived in this run because the supplied deobfuscated DB binary is not accessible from this environment. No values were guessed.
- **OBSERVED IN SUPPLIED SAMPLE (previously recorded, RESEARCH_NOTES §2):** 2,482 rows, 4,665 Japanese-bearing cells across `unit_name`/`comment` in the supplied DB snapshot.

### 5.2 `enemy_comment_override` existence and role (RQ2, RQ3)

- **VERIFIED (source, `9e6b07d`):** the table exists in Kyouka's supported schema and its only implemented relationship is the exact join `enemy_comment_override.enemy_id = enemy_parameter.enemy_id`. It is **not** related to `unit_enemy_data` by any implemented or documented key. Kyouka treats override text as Master-DB-stored and establishes no CDN mapping from the row.
- **OBSERVED IN SUPPLIED SAMPLE:** 261 rows, all with Japanese `comment` values (previously recorded; consistent with source handling).
- **UNRESOLVED:** its export filename in the 10071800 SQL dataset (not derivable; not identified by prior research either), and the exact game-side display context the override applies to. The role determination stands as: a separate Master DB override table keyed to `enemy_parameter`, distinct from `unit_enemy_data`, with no evidence of any relationship to `unit_enemy_data` rows.
- **Negative result (this run):** `enemy_comment_override` is absent from the 2024 `nameMap.json` table inventory; the export-filename gap is a real open item, not a forgotten lookup.

### 5.3 Documented CDN relationships (RQ4)

- **DOCUMENTED RELATIONSHIP:** the community resource map (recorded in RESEARCH_NOTES §3 from the `PriconneAssetExtractor` README) documents **no** direct text-specific CDN mapping for Monster descriptions. Kyouka's current source model is explicitly "description already in master.db; search CDN only for supporting visual bundles."
- **VERIFIED (this run, metadata-only):** current pinned manifests contain no text-bearing enemy-named bundle family. The only enemy-named entries are 12 visual/UI resources across 4 families (§4.5).

### 5.4 DB → manifest → CDN candidate table (bounded)

| DB anchor (10071800) | Candidate manifest entry (pinned `122eda14`) | Relationship claim | Classification |
| :--- | :--- | :--- | :--- |
| `unit_enemy_data.unit_id` = 202901, 302200, 304900, 305300, 305600, 307200 | `spine2`: `a/spine_sdcolorenemy_<unit_id>_1.unity3d` (6 entries) | Supporting visual (SD color) resource; filename/ID candidate only; expected to contain Spine/texture data, not the description text | **Filename/ID candidate only** |
| `unit_enemy_data` (all rows) | none found in any of the 45 scanned manifest families | No text-bearing candidate exists in the current manifest snapshot | **Master DB text source** |
| `unit_enemy_data.prefab_id` | no enemy prefab bundle family found in scanned manifests | Battle-model/prefab resources were not found under an `enemy` name; a visual model, if acquired, would not carry the description text | **Unresolved (visual-only interest)** |
| `enemy_comment_override.enemy_id` | none | No CDN mapping established by the row (Kyouka source) | **Unresolved** |
| Any Monster text | `consttext2`: `a/consttext_consttext.unity3d` (197,638 bytes, previously pinned in RESEARCH_NOTES §6) | Generic shared-constant-text bundle; possible secondary representation for UI strings, untested for Monster comments | **Candidate (secondary-representation hypothesis only)** |

No candidate was acquired: the only manifest-level candidates are visual resources with no defensible claim on the Japanese description text, and the task forbids forcing a CDN relationship. Acquiring them could not answer the text-ownership question.

### 5.5 Text fingerprint inside raw Unity/CDN resources (RQ6, RQ7)

- **Not performed, and not performable from the evidence available:** no text-bearing candidate bundle exists to acquire, and the CDN pool endpoint is not reachable from this environment (§4.6). Therefore no exact-Japanese-fingerprint search inside a raw resource was executed in this run, and **no claim about the presence or absence of Monster text inside Unity bundles is made from this report.**
- **DOCUMENTED RELATIONSHIP:** Kyouka's existing tooling (`src/metadata_unity_links.py`) compares DB Japanese strings against already-indexed local Unity inventory by exact string equality; a future bounded acquisition of the six `spine_sdcolorenemy` bundles and `consttext_consttext.unity3d` can be checked with the application's own path (RESEARCH_NOTES §4, §9).

### 5.6 Duplicate or secondary representations of Monster text (RQ8)

- **OBSERVED (raw records, this run):** within `unit_enemy_data` itself, the same Monster text is duplicated across variant rows: `unit_id=200100` appears with PK 200100 and PK 200101 carrying byte-identical `unit_name` and `comment` (differing in ordinal-1 and other numeric fields). Monster text therefore already has multiple DB rows per monster; any downstream consumer must deduplicate by text content, not by `unit_id`.
- **CANDIDATE (researcher-reported, not reproduced):** `Kyouka-Reference/2Qwen.txt` reports that the raw decrypted 10071800 DB's 2,024 `v1_` tables pair up by (rowcount, ncols) — a possible duplicate/decoy table structure that would also mean Monster text may exist twice inside the Master Data path itself. Untested here.
- **UNRESOLVED:** whether Monster comment text is duplicated in `consttext_consttext.unity3d` or any other Unity bundle (existing open question in RESEARCH_NOTES §8; untested here for the reason in §5.5).

### 5.7 Conclusion on direct CDN text ownership

**For the inspected version (JP TruthVersion 10071800): Monster descriptions are Master DB-sourced. No direct text-bearing CDN resource was identified.** The conclusion rests on three independent layers that all agree: (1) the community resource map documents no monster-text bundle; (2) an exhaustive metadata-only scan of the current pinned manifests found zero text-bearing enemy-named entries across 45 families; and (3) the 10071800 SQL dataset carries the complete Monster text records inside Master Data (`unit_enemy_data` export directly re-verified at raw-record level this run). This is consistent with, and now independently strengthens, Kyouka's implemented source model in `metadata_asset_links.py`. Per the task's own rule, this is stated as the strongest supported conclusion for this version, **not** as proof for every TruthVersion, and it does not exclude an as-yet-unidentified non-`enemy`-named text container (the `consttext` candidate remains open).

---

## 6. Negative findings and unresolved questions

Negative findings (evidence of absence, bounded):

1. No `enemy`-named entry of any kind in `unit2_assetmanifest` or `all2_assetmanifest` (full scans), nor in 39 other fully scanned families.
2. No text-bearing (message/description/serif-named) bundle among the 12 enemy-named entries that do exist; all are visual/UI/minigame resources.
3. `enemy_comment_override` is not derivable from table-name hashes and is absent from the 2024 nameMap; its 10071800 export filename remains unknown after two independent research efforts.
4. Kyouka source implements no CDN mapping for Monster text and correctly labels the two known candidate IDs (`unit_id`, `prefab_id`) as non-semantic.

Unresolved questions:

1. Semantic names of the obfuscated columns of `unit_enemy_data` other than ordinals 3/4/5 (needs the deobfuscated DB binary; no guessing performed).
2. `enemy_comment_override`'s export filename in the 10071800 dataset, its exact game-side display context, and whether the reported (rowcount, ncols) decoy-pair structure hides it in plain sight.
3. Whether Monster comment text also exists inside `consttext_consttext.unity3d` or any other bundle (requires one bounded acquisition + inventory + exact-string cross-check).
4. Whether the six `spine_sdcolorenemy` Unit-style IDs map to `unit_enemy_data.unit_id` rows (plausible ID namespaces but unverified; treat as candidates).
5. Generalization beyond TruthVersion 10071800 is explicitly not claimed.

---

## 7. Limitations and access blockers

1. The supplied Master DB sample (`master(2).db`, SHA-256 recorded in §2) and the three Story samples are not accessible from this research runtime; all DB-sample observations are cited from previously recorded, classified evidence, not re-measured.
2. The CDN pool endpoint is blocked by the web-access layer of this environment (one bounded probe attempted and refused). No CDN byte was acquired in this run.
3. The web fetch path truncates text at ~32 KB, which bounded the SQL export inspection to the schema plus leading rows and left four large manifest families partially or wholly unscanned for `enemy` (§4.5 records exactly which).
4. GitHub code search does not index the `redive_master_db_diff` data repository (0 hits even for `unit_enemy_data`), so name-free table identification inside the 2,024-file export set cannot be assisted by search.
5. No experiment in this report involved downloading any Unity bundle, running UnityPy, or decrypting CDB; accordingly no parser or in-bundle claim is made.

---

## 8. Recommended next action and affected milestone

**Milestone:** M3 — Source-aware DB → CDN map. The Monster row of the source map can be recorded as: **text = Master DB (`unit_enemy_data`, with `enemy_comment_override` as a separate `enemy_parameter`-keyed override); CDN = supporting visuals only (no text-bearing candidate identified).**

Recommended next investigations, in priority order, all bounded:

1. **Close the `enemy_comment_override` export gap (highest value):** in a CDN-capable environment, acquire `masterdata_master_0003.cdb` (30,409,188 bytes, content MD5 `70030f0182609d42e5ed6981a2003c7c` per the pinned manifest row) via the already-documented verification flow, and identify the override table by structure (261 rows, all-Japanese comment column, `enemy_id` join against `enemy_parameter`), using the reported (rowcount, ncols) twin analysis to handle the decoy-pair hypothesis. Record TruthVersion, platform, exact bytes/hashes, and export filename.
2. **Complete the `unit_enemy_data` ordinal map:** from the deobfuscated DB (or the decrypted CDB once available), record the 13-column semantic schema and which ordinals are `prefab_id`/`motion_type`; no guessing.
3. **One bounded text-duplication check:** acquire `consttext_consttext.unity3d` (197,638 bytes, previously pinned) plus the six small `spine_sdcolorenemy` bundles, run the application's own Parser Validation Lab + Unity inventory, and cross-check exact Monster strings via the existing Unity-links path. This would convert the §5.5/§5.6 open items into either a verified secondary representation or a clean negative.
4. Only if a new manifest family appears in a future TruthVersion with enemy-text naming, repeat the §4.5 scan for that version; otherwise the M3 Monster mapping needs no further CDN work.

---

## 9. Concise summary for `RESEARCH_NOTES.md`

> ### Monster text source determination (Task B, 2026-12-04)
>
> **Evidence label:** VERIFIED for raw SQL records and current source; metadata-only manifest scan; no CDN bytes acquired; scoped to JP TruthVersion 10071800.
>
> Live `last_version_jp.json` still returns TruthVersion 10071800, so the pinned `3253b6b8` snapshot remains current. The pinned `unit_enemy_data` export (`v1_6765820…sql`) was re-inspected at raw-record level: 13 obfuscated columns, PRIMARY KEY on ordinal 7 (per-row unique: `unit_id=200100` has two rows, PK 200100/200101, with **byte-identical** `unit_name`/`comment`), ordinal 3/4/5 = `unit_id`/`unit_name`/complete Japanese comment. Monster text is therefore present in Master Data, and is already duplicated per-variant inside the table itself.
>
> `enemy_comment_override` (261 rows in the supplied DB) is implemented only as an exact `enemy_id = enemy_parameter.enemy_id` join in `src/master_db_translation.py`; it has no implemented or documented relationship to `unit_enemy_data`. Its 10071800 SQL export filename remains UNRESOLVED (not in the 2024 nameMap; not derivable; `v1_` names are salted game-side identifiers; researcher-reported (rowcount, ncols) decoy-pair structure may hide it).
>
> A metadata-only scan of 45 of 49 pinned `PriconneAssetExtractor` manifest families found enemy-named entries only in `spine2` (6 × `spine_sdcolorenemy_<unit_id>_1`), `clanbattle2` (2), `event2` (2), and `minigame2` (2) — all visual/UI. `unit2` and `all2` fully scanned: zero. **No text-bearing Monster CDN candidate exists in the current manifest snapshot; the strongest supported conclusion is that Monster descriptions are Master DB-sourced for this version.** Unscanned residuals: most of `icon2`, and `soundmanifest`/`movie2manifest`/`storydata2` (low plausibility, boundary recorded). CDN pool endpoint unreachable from this runtime; no bundle acquired, so in-bundle text absence is **not** claimed. Open: `consttext_consttext.unity3d` as a secondary-representation candidate, and the six SD-color bundles as supporting visuals, both checkable with one bounded acquisition via the existing Parser Lab/Unity-links path.