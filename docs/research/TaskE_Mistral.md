# Task E — Full CDB / SQL Export Schema and Row Reconciliation (TruthVersion 10071800)

**Research date:** 2026-12-04
**Milestone:** M4 — CDB Phase B · **Priority:** Critical · **Gate:** [Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100)
**Status of this report:** schema/export inventory and mapping **completed and verified where marked**; full row-multiset reconciliation **NOT EXECUTED** because the exact decoded Windows CDB SQLite output is not available in this research runtime. No substitute database was used. No repository or application code was modified.

---

## 1. Research objective and scope

Establish whether the decrypted Windows TruthVersion `10071800` `0003.cdb` SQLite payload is consistent with the corresponding SQL exports, by proving or disproving the data relationship at schema and row-multiset level, not merely table counts.

Scope as assigned:

- The reported 2,024 hashed SQLite tables (Qwen-reported, RESEARCHER-REPORTED).
- The corresponding hashed SQL exports in the public 10071800 export tree.
- The six named SQL export files from the current 10071800 research package.
- The five known hashed text-table exports (`unit_comments`, `room_unit_comments`, `skill_data`, `skill_action`, `unit_enemy_data`) and all other named exports.

Out of scope (per shared instructions): CDB writer/rebuilder/signer proposals, Phase C authorization, `0004.cdb`/`.sig` format work, and any substitution of mirrors, spreadsheets, or ID/filename matching for the original CDN resource.

## 2. Sources and pinned revisions

| Source | Identity | Used for |
|---|---|---|
| Main repository | `ImaterialC/Kyouka-Asset-Explorer-Beta` @ `9e6b07dddcd58527043f98237669414ac8de100a` (app 1.0.76) | `AGENTS.md`, `AI_INDEX.md`, `CDB_PHASE_B_STATUS.md`, [RESEARCH_NOTES.md](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/9e6b07dddcd58527043f98237669414ac8de100a/RESEARCH_NOTES.md), [docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/9e6b07dddcd58527043f98237669414ac8de100a/docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md) |
| Research candidate | `ImaterialC/Kyouka-Reference` @ `528bbf3107b657e8790e36c8f819bb2ce73e371c` ([PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8), exact-head CI [run 47189613762](https://github.com/ImaterialC/Kyouka-Reference/actions/runs/47189613762)) | Package `PHASE_B_STATUS.md`, `PACKAGE_CONTENTS.txt`, `SHA256SUMS.txt`, `coneshell_v3.py`; `2Qwen.txt`, `3qwen.txt`, [Coneshell_V3_Independent_RedTeam_Validation.md](https://github.com/ImaterialC/Kyouka-Reference/blob/528bbf3107b657e8790e36c8f819bb2ce73e371c/Coneshell_V3_Independent_RedTeam_Validation.md), `2neon.txt` (Phase A/B design) |
| SQL export tree | [`esterTion/redive_master_db_diff` @ `3253b6b85f1cbccc61602fba174b51f1c05b7c3f`](https://github.com/esterTion/redive_master_db_diff/tree/3253b6b85f1cbccc61602fba174b51f1c05b7c3f) (`!TruthVersion.txt` = `10071800`) | All SQL export inspection in this report |
| Binary CDB sample | Windows TruthVersion `10071800` `a/masterdata_master_0003.cdb`, manifest identity per Qwen (size 30,506,739; MD5 `94cbee8de322e37c14764107de642741`; input SHA-256 `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473`) | **Not available in this runtime.** All decrypted-side facts remain RESEARCHER-REPORTED (output SHA-256 `e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d`) |

## 3. Methodology and tools actually used

1. Read `AGENTS.md` and `AI_INDEX.md` at the pinned main head; read only the routed documents (`CDB_PHASE_B_STATUS.md`, the 10071800 research synthesis, Issue #100, `RESEARCH_NOTES.md`).
2. Read the research-only candidate package at the exact PR #8 head: package status, contents manifest, checksums, and reader source.
3. Enumerated the export tree via the GitHub contents API at the pinned commit. The API returns at most 1,000 directory entries; the observed prefix is **1,000 entries = 947 hashed `v1_<64hex>.sql` + 53 metadata files** (`!TruthVersion.txt` + 52 `+manifest_*.txt`). Because `!` and `+` sort before `v`, this prefix necessarily contains **all** metadata files, which makes the prefix counts arithmetically decisive (§4.1).
4. Fetched complete file contents for the six named SQL exports and leading content (first ~32,700 characters per file) for the five large hashed exports via raw.githubusercontent.com. Files larger than the fetch window are explicitly marked truncated; no row count in this report is derived from a truncated window.
5. Ran a bounded SHA-256 hash-derivation probe (§4.6) in a local sandbox using an independently written, sanity-checked SHA-256 implementation (`sha256("abc")` verified against the standard test vector) to test whether the `v1_<hash>` names are derived from semantic table names.
6. No CDN download was attempted or possible (§9). No decrypted CDB output, mirror database, or other substitute was used.

## 4. Raw evidence

### 4.1 Export-tree inventory — `VERIFIED` (prefix) + `DOCUMENTED RELATIONSHIP` (tail)

Observed directly this session (contents API, pinned commit):

- First 1,000 entries, alphabetical: 947 files matching `v1_[0-9a-f]{64}.sql`, plus exactly 53 non-SQL files (`!TruthVersion.txt` and 52 `+manifest_*.txt`, including `+manifest_masterdata.txt`).
- `!TruthVersion.txt` (blob `7100d6ad8c01dd1084377fc4062fceb3e33182e7`, 9 bytes) contains `10071800`, matching the live JP version endpoint recorded in the research synthesis.

Count reconciliation, all three sources agreeing:

| Quantity | Value | Evidence level |
|---|---:|---|
| Total files in recursive tree | 2,083 | DOCUMENTED RELATIONSHIP ([RESEARCH_NOTES.md §6](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/9e6b07dddcd58527043f98237669414ac8de100a/RESEARCH_NOTES.md), non-truncated recursive tree) |
| Version/manifest metadata files | 53 | VERIFIED (complete set; all sort before `v1_*`) |
| Total `.sql` exports | 2,030 | DOCUMENTED RELATIONSHIP (red team §6.1, CONFIRMED) + arithmetically forced by the VERIFIED prefix |
| Hashed `v1_<64hex>.sql` exports | 2,024 | DOCUMENTED RELATIONSHIP (RESEARCH_NOTES §6 and red team §6.1); consistent with prefix (947 of first 1,000; remaining 1,083 tail = 1,077 hashed + 6 named) |
| Named `.sql` exports | 6 | VERIFIED this session (§4.2) |

The package-level statement "2,024 hashed SQLite tables vs 2,030 SQL export files" in the candidate's `PHASE_B_STATUS.md` is therefore the same fact seen from both sides: 2,030 exports = 2,024 hashed + 6 named. The discrepancy to investigate at reconciliation time is only the **6 named exports** (§4.2), not a count error.

### 4.2 The six named SQL export files — `VERIFIED` (full content inspected)

Each file was fetched in full and contains one `CREATE TABLE` followed by one `INSERT INTO` statement per row. Row counts below were counted from complete file contents and independently match the red-team report (§6.1 of `Coneshell_V3_Independent_RedTeam_Validation.md`).

| Export file (pinned commit) | Rows | Columns / schema (VERIFIED) | Links |
|---|---:|---|---|
| `visual_customize.sql` | 38 | 10 cols; PK(`id`); all `INTEGER NOT NULL` except `start_time`,`end_time` `TEXT NOT NULL` | [file](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/visual_customize.sql) |
| `voice_group.sql` | 390 | 7 cols; PK(`group_id`) | [file](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/voice_group.sql) |
| `voice_group_chara.sql` | 311 | 12 cols; PK(`group_unit_id`) | [file](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/voice_group_chara.sql) |
| `vote_data.sql` | 1 | 7 cols; PK(`vote_id`); row dated 2019-02-08..2019-02-28 | [file](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/vote_data.sql) |
| `vote_info.sql` | 3 | 4 cols; composite PK(`vote_id`,`vote_help_index`); Japanese `vote_title`/`vote_help` text | [file](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/vote_info.sql) |
| `vote_unit.sql` | 55 | 3 cols; composite PK(`vote_id`,`unit_id`) | [file](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/vote_unit.sql) |

Total named-export rows: 798 across 6 tables.

Verbatim `CREATE TABLE` statements (recorded as schema fingerprints):

```sql
CREATE TABLE 'vote_data' ('vote_id' INTEGER NOT NULL, 'vote_start_time' TEXT NOT NULL, 'vote_end_time' TEXT NOT NULL, 'result_start_time' TEXT NOT NULL, 'result_end_time' TEXT NOT NULL, 'start_story_id' INTEGER NOT NULL, 'result_story_id' INTEGER NOT NULL, PRIMARY KEY('vote_id'));
CREATE TABLE 'vote_info' ('vote_id' INTEGER NOT NULL, 'vote_help_index' INTEGER NOT NULL, 'vote_title' TEXT NOT NULL, 'vote_help' TEXT NOT NULL, PRIMARY KEY('vote_id','vote_help_index'));
CREATE TABLE 'vote_unit' ('vote_id' INTEGER NOT NULL, 'unit_id' INTEGER NOT NULL, 'unit_rarity' INTEGER NOT NULL, PRIMARY KEY('vote_id','unit_id'));
CREATE TABLE 'visual_customize' ('id' INTEGER NOT NULL, 'title_prefab' INTEGER NOT NULL, 'title_movie' INTEGER NOT NULL, 'title_voice' INTEGER NOT NULL, 'story_top_movie' INTEGER NOT NULL, 'quest_top_movie' INTEGER NOT NULL, 'profile_logo' INTEGER NOT NULL, 'watched_story_id' INTEGER NOT NULL, 'start_time' TEXT NOT NULL, 'end_time' TEXT NOT NULL, PRIMARY KEY('id'));
```

(`voice_group` and `voice_group_chara` CREATE statements were also captured in full; they follow the same pattern with `group_id`/`group_unit_id` keys.)

Key negative observations in the named exports: no `CREATE INDEX`, `CREATE VIEW`, `CREATE TRIGGER`, or `BEGIN`/`COMMIT` statements exist in any fully inspected file, and none were observed in any truncation window. `PRIMARY KEY` constraints are declared inline in `CREATE TABLE`.

### 4.3 The five known hashed text-table exports — partially `VERIFIED`

Existence, exact filenames, and leading schema were verified directly; full row counts were **not** re-verified because each file exceeds the content-fetch window. Prior researcher row/column counts are retained as RESEARCHER-REPORTED.

| Semantic label (content-matched, RESEARCHER-REPORTED) | Export file @ pinned commit | Rows / cols | Verified this session |
|---|---|---:|---|
| `unit_comments` | [`v1_2d3c80210d1a2d394afce49dd350281d0753b0a4275637e20abf6c34b27b5fff.sql`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_2d3c80210d1a2d394afce49dd350281d0753b0a4275637e20abf6c34b27b5fff.sql) (blob `2434e146d1c669f9a7bf05c5fb6790700fa6fbdf` — matches the blob hash cited by Qwen1) | 4,659 / 16 (RESEARCHER-REPORTED) | Filename, leading `CREATE TABLE` (hashed column names, declared types incl. leading `REAL NOT NULL`), table name inside the file equals the filename stem |
| `room_unit_comments` | [`v1_4277ab78772940d1077ab778228c21e6ad649b0d02b869eaed13ba88cdadc5db.sql`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_4277ab78772940d1077ab778228c21e6ad649b0d02b869eaed13ba88cdadc5db.sql) | 9,373 / 9 (RESEARCHER-REPORTED) | 9 columns VERIFIED in `CREATE TABLE`; composite `PRIMARY KEY` of 3 hashed columns; sample row `VALUES (1, 1, 0, 0, 1, 1, 1, 100101, "ここに困ってる人は\nいないよね…？\nよかった♪")` matches the record cited in RESEARCH_NOTES §6 |
| `skill_data` | [`v1_252418e9934d816798f32c28d29587a68f9b34003ccbaca9494d252b1669fe51.sql`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_252418e9934d816798f32c28d29587a68f9b34003ccbaca9494d252b1669fe51.sql) | 8,192 / 48 (RESEARCHER-REPORTED) | Leading `CREATE TABLE` VERIFIED; column 3 is `TEXT` **without** `NOT NULL` (nullability is preserved in exports; relevant to Q6) |
| `skill_action` | [`v1_24a9312c7e971f8f6f2875ac8905a3947de09f104a05003207d9dc5514fe941b.sql`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_24a9312c7e971f8f6f2875ac8905a3947de09f104a05003207d9dc5514fe941b.sql) | 24,925 / 21 (RESEARCHER-REPORTED) | Leading `CREATE TABLE` VERIFIED (first column `REAL NOT NULL`); row counts from truncated windows were discarded, not reported |
| `unit_enemy_data` | [`v1_6765820aa815dae20c20c2c16a97cf9b6cd77574e674348ff3d246385b82b63e.sql`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/v1_6765820aa815dae20c20c2c16a97cf9b6cd77574e674348ff3d246385b82b63e.sql) | 2,482 / 13 (RESEARCHER-REPORTED) | 13-column `CREATE TABLE` with hashed names/types VERIFIED; sample row `VALUES (800, 0, 200100, "ウキキー", "【物理】遠距離攻撃…", 0, 200100, 3.5, 0, 270, 0, 0, 1)` matches the RESEARCH_NOTES §6 record |

Structural finding (VERIFIED): the table name inside each hashed export equals the export filename stem, and column names are hashed the same way. Therefore **table-name sets and column-name sets can be compared directly between a decrypted CDB SQLite and the export tree with no nameMap and no semantic inference.** Semantic labels (`unit_comments` etc.) are a separate, researcher-reported content-matching layer (from RESEARCH_NOTES §6 / Qwen1 §6 / `3qwen.txt` `INVENTORY`), one per table; `enemy_comment_override` (261 rows in the supplied `master(2).db`) is the sixth tracked semantic table whose export filename remains unidentified.

### 4.4 Export SQL dialect — `VERIFIED`

The exports are **not** `sqlite3 .dump` output. Observed format:

- `CREATE TABLE 'name' (...)`: identifiers in single quotes; `PRIMARY KEY(...)` inline; declared types `INTEGER`/`TEXT`/`REAL`; `NOT NULL` present or absent per column (nullability preserved).
- `INSERT INTO \`name\` VALUES (v1, v2, ...)`: backtick-quoted table name, **no column list** (positional), one statement per row.
- Named (semantic) exports carry per-value column-name annotations: `VALUES (/*vote_id*/1, /*vote_start_time*/"2019-02-08 15:00:00", ...)`. The hashed `v1_*` exports observed so far carry **no** `/*col*/` annotations.
- String literals are double-quoted with backslash escapes: `\\n` for newlines, `\\"` for quotes; REAL values rendered as decimals (`3.5`); timestamps as `"YYYY-MM-DD HH:MM:SS"` strings.
- No transaction wrappers, no index/view/trigger statements observed anywhere.

Reconciliation impact: the comparison procedure must strip only the demonstrably serialization-only elements (backtick quoting, `/*…*/` annotations, backslash-escape decoding) and must **not** normalize anything else. In particular, export column ORDER differs between the decrypted DB and the exports per Qwen2's only full-table comparison, so columns must be matched by name set, not position.

### 4.5 Decrypted CDB side — `RESEARCHER-REPORTED`, not reproducible here

All decrypted-side facts below come from Qwen1/Qwen2 reports preserved in `2Qwen.txt`/`3qwen.txt` and the research synthesis. None were re-executed in this session; the exact Windows sample and its decoded output (SHA-256 `e953afdb…`) are not available here.

- 2,024 `v1_<64hex>` tables + `sqlite_stat1` (2,310 rows of planner statistics); `quick_check=ok`; `page_size=4096`; 27,376 pages; `freelist_count=0`.
- Full-table equality claimed for exactly one table: the decrypted `v1_2d3c802…` vs export `v1_2d3c802….sql` — 4,659 rows both sides, "equal by column name (column ORDER differs; name SET identical)".
- Row-count matches reported for 13 evidence tables (unit_data 465, unit_comments 4,659, room_unit_comments 9,373, unit_skill_data 2,782, unit_skill_data_rf 72, skill_data 8,192, skill_action 24,925, unit_enemy_data 2,482, enemy_comment_override 261, unit_profile 362, unit_background 356, story_detail 3,051, still 2,905), with the honest caveat that some counts collide between table pairs.
- Decoy/twin hypothesis: grouping the 2,024 tables by `(row_count, column_count)` yields 766 groups, 647 of exactly 2 tables, 119 with >2, 0 singletons — i.e. **every** hashed table has at least one same-shape twin, so a name-level match does not by itself prove the export corresponds to the *original* (non-decoy) table instance; content must decide.

### 4.6 Hash-derivation probe — `VERIFIED` negative result

Question: is `v1_<hash>` a plain SHA-256 of the semantic table name (which would make the mapping deterministic without content matching)?

Method: independent pure SHA-256 implementation, sanity-checked against the standard `sha256("abc")` vector; all five known filename↔label pairs tested, plus ten simple textual variants for `unit_comments` (with `v1_` prefix, trailing newline, NUL, space, comma, upper-case, and quoted/backticked/sqlite_master-quoted forms).

Result: **no match in any case.** Computed example: SHA-256(`unit_comments`) = `56fe40c3bd8d77bca5456e7f163444eba07ac37c01714d06e998345801e717bd`, target `2d3c80210d1a2d394afce49dd350281d0753b0a4275637e20abf6c34b27b5fff`. The derivation is therefore keyed/salted or otherwise transformed; it is **UNRESOLVED**. Mapping must be established by content (as esterTion's `db-remap.php` approach does) or by future reverse-engineering of the game's obfuscation. The old `nameMap.json` (2024-02-20) does not map the 10071800 names (RESEARCH_NOTES §6).

## 5. Findings, mapped to the assigned research questions

| # | Question | Finding | Evidence level |
|---|---|---|---|
| 1 | Are the schemas identical? | **Undetermined.** Export-side schemas VERIFIED for the 6 named exports and partially for 5 hashed exports; DB-side schemas are RESEARCHER-REPORTED only. For the single fully compared table (`unit_comments`), Qwen2 reports column-name SET equality but column ORDER difference — i.e. schema is NOT literally identical; ordered-fingerprint equality is unproven. | UNRESOLVED |
| 2 | Table names and column definitions identical? | Table names are directly comparable (identical `v1_<64hex>` naming on both sides; 2,024 hashed exports vs 2,024 reported tables). Column definitions (order, nullability, declared types) are only name-set-verified for one table, researcher-reported. | UNRESOLVED (name layer: DOCUMENTED RELATIONSHIP) |
| 3 | PKs, indexes, constraints, field types preserved? | Exports carry inline `PRIMARY KEY` and per-column declared types/nullability (VERIFIED). No index statements exist in exports, so export-side index equality is vacuous; whether the DB side's indexes (which feed `sqlite_stat1`) match "the game's" indexes is out of export scope. DB-side PK/type fidelity is RESEARCHER-REPORTED. | UNRESOLVED |
| 4 | All rows equal after normalization? | **NOT EXECUTED.** Only `unit_comments` has a researcher-reported full-table equality claim (4,659 rows). 2,023 hashed tables + 6 named exports have had no row-multiset comparison. | UNRESOLVED |
| 5 | Missing/extra/duplicated rows? | No row-level comparison performed. Qwen2 reports every DB table has a `(rowcount, ncols)` twin (decoy hypothesis), so even table-count agreement cannot exclude swapped/duplicated content. | UNRESOLVED |
| 6 | NULLs, empty strings, binary fields, numerics consistent? | Export format preserves declared nullability and SQL storage classes textually (VERIFIED: nullable `TEXT` column in `skill_data` export; `REAL` decimals; escaped strings). DB-side storage-class fidelity is unverified. The procedure in §7 preserves storage classes and prohibits type coercion so any inconsistency will surface as a discrepancy instead of being normalized away. | UNRESOLVED (format layer: VERIFIED) |
| 7 | Do exports omit records or combine multiple DB tables? | No evidence of combining: each export = exactly one table (VERIFIED for 11 of 11 identified exports). Record omission is untested. The named exports' data being 2019-era suggests stable legacy tables; whether the current CDB DB contains them at all is the open discrepancy (Q8). | Export structure: VERIFIED; record completeness: UNRESOLVED |
| 8 | Tables/columns with no export counterpart, or vice versa? | Yes, on the export side: the **six named exports have no reported counterpart** among Qwen's 2,024 `v1_` tables + `sqlite_stat1`. Either the decrypted DB does contain 6 additionally named tables (and the reported inventory was incomplete), or the DB genuinely lacks them (and the exporter sources them elsewhere) — this is the discrepancy the red team flagged and it remains open. On the DB side, whether every one of the 2,024 `v1_` tables has an export twin is unverified; the decoy/twin hypothesis predicts many same-shape exports. | UNRESOLVED (discrepancy confirmed to exist) |
| 9 | Can the five text exports and all other named exports be reconciled without relying on counts? | The **procedure** exists (§7) and the export side is fully pinned and largely VERIFIED. The comparison itself requires the decoded SQLite output of the exact Windows sample (input SHA-256 `6d93bf48…`, output SHA-256 `e953afdb…`). No substitute source was used. | BLOCKED (§9) |

## 6. Per-table comparison status (11 identified exports)

Schema fingerprint = ordered (name, type, notnull) + PK columns. "DB row count" is Qwen-reported evidence only.

| Export identity | Label | Export rows (evidence) | DB rows (evidence) | Schema fingerprint | Row multiset | Outcome |
|---|---|---|---|---|---|---|
| `v1_2d3c802…fff.sql` | unit_comments | 4,659 (RR) | 4,659 (RR) | Name-set equal (RR); order differs (RR) | Equal (RR, sole full-table claim) | NOT PROVEN — needs replay |
| `v1_4277ab7…5db.sql` | room_unit_comments | 9,373 (RR) | 9,373 (RR) | 9 cols + 3-col PK VERIFIED export-side | Not compared | NOT PROVEN |
| `v1_252418e…e51.sql` | skill_data | 8,192 (RR) | 8,192 (RR) | Leading cols VERIFIED export-side | Not compared | NOT PROVEN |
| `v1_24a9312…41b.sql` | skill_action | 24,925 (RR) | 24,925 (RR) | Leading cols VERIFIED export-side | Not compared | NOT PROVEN |
| `v1_6765820…63e.sql` | unit_enemy_data | 2,482 (RR) | 2,482 (RR) | 13 cols VERIFIED export-side | Not compared | NOT PROVEN |
| `visual_customize.sql` | (named) | 38 VERIFIED | unknown — no reported DB counterpart | Fully VERIFIED export-side | Not compared | NO DB COUNTERPART REPORTED |
| `voice_group.sql` | (named) | 390 VERIFIED | unknown | Fully VERIFIED export-side | Not compared | NO DB COUNTERPART REPORTED |
| `voice_group_chara.sql` | (named) | 311 VERIFIED | unknown | Fully VERIFIED export-side | Not compared | NO DB COUNTERPART REPORTED |
| `vote_data.sql` | (named) | 1 VERIFIED | unknown | Fully VERIFIED export-side | Not compared | NO DB COUNTERPART REPORTED |
| `vote_info.sql` | (named) | 3 VERIFIED | unknown | Fully VERIFIED export-side | Not compared | NO DB COUNTERPART REPORTED |
| `vote_unit.sql` | (named) | 55 VERIFIED | unknown | Fully VERIFIED export-side | Not compared | NO DB COUNTERPART REPORTED |

RR = RESEARCHER-REPORTED (Qwen1/Qwen2, unverified in this session). Additional tracked semantic table `enemy_comment_override` (261 rows RR): export filename UNIDENTIFIED — unresolved mapping.

## 7. Row-multiset reconciliation: dependency and reproducible procedure

**Dependency statement.** Full reconciliation requires the decoded SQLite output of the exact Windows `10071800` `0003.cdb` (expected output SHA-256 `e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d`) produced by an independently replayed reader run, or another independently verified source with the same exact identity. Neither exists in this runtime. Per the task's dependency rules, no unrelated database was substituted and no completion is claimed.

**Normalization policy (the only allowed differences).** Export files are a custom SQL serialization of database tables, so the comparison may neutralize exactly: (a) backtick/quote identifier quoting, (b) `/*column*/` annotations, (c) backslash escape decoding inside string literals (`\\n`, `\\"`, `\\\\`), (d) one-INSERT-per-row statement framing. Everything else — column order, declared types, storage classes, NULL vs empty string, `INTEGER 1` vs `TEXT '1'`, `REAL` formatting, row order, duplicate multiplicity — must compare as data and any difference must be reported, never normalized.

**Procedure.**

1. Stage the decoded SQLite read-only; verify its SHA-256 equals the expected output identity; run `PRAGMA quick_check` (must be `ok`).
2. Enumerate `sqlite_master`: set A = table names. Split into hashed (`v1_<64hex>`), named, and internal (`sqlite_*`). Report the three sets separately; check specifically whether the six named export tables exist in A.
3. Checkout/fetch the export commit `3253b6b8`; set B = `{name : sql file}`. Verify set equality `hashed(A) == hashed(B)`; list missing/extra names on both sides (do not stop at counts).
4. For each matched table, fingerprint schema on both sides: ordered `(name, declared_type, notnull, pk)` tuples from `PRAGMA table_info` (DB) and from the export `CREATE TABLE` parser. Record ordered-fingerprint equality, name-set equality, and order permutation separately.
5. For each matched table, canonicalize rows matched **by column name** (Qwen2 reports order differences): encode each value as `storage_class + canonical value` (`n` for NULL, `i:<int>`, `r:<repr 17-sig>`, `t:<utf8>`), sort the row encodings, and SHA-256 the length-prefixed concatenation → row-multiset hash. Duplicate rows are preserved by the multiset, not collapsed.
6. On mismatch, emit bounded diagnostics: per-column value-difference counters, up to 20 sample missing and extra rows, duplicate counts, NULL-vs-empty-string counters, storage-class histograms per column.
7. Named exports (§4.2): report `NAMED_EXPORT_WITHOUT_DB_TABLE` unless the DB-side inventory contains them; do not treat their absence as an error of the export tree.

**Reference implementation** (research-only; stdlib only; deterministic):

```python
#!/usr/bin/env python3
"""reconcile_cdb_sql.py - deterministic CDB SQLite vs SQL-export reconciliation.
Usage: reconcile_cdb_sql.py --db DECODED.sqlite --exports EXPORT_DIR --out report.json
Exports dir must be a checkout of esterTion/redive_master_db_diff @ 3253b6b8.
Exit 0 = all comparisons ran (regardless of equality); 2 = usage/input error."""
import argparse, hashlib, json, re, sqlite3, sys
from collections import Counter

HEX64 = re.compile(r"^v1_[0-9a-f]{64}$")
CREATE_RE = re.compile(r"^CREATE TABLE '([^']+)' \((.*)\);$")

def unescape(s: str) -> str:
    out, i = [], 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            out.append({"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}.get(s[i+1], "\\" + s[i+1])); i += 2
        else:
            out.append(s[i]); i += 1
    return "".join(out)

def strip_annotations(sql: str) -> str:
    out, i, in_str = [], 0, False
    while i < len(sql):
        ch = sql[i]
        if in_str:
            if ch == "\\":
                out.append(sql[i:i+2]); i += 2; continue
            if ch == '"':
                in_str = False
            out.append(ch)
        elif ch == '"':
            in_str = True; out.append(ch)
        elif ch == "/" and sql[i:i+2] == "/*":
            j = sql.find("*/", i + 2)
            i = len(sql) if j < 0 else j + 2
            continue
        else:
            out.append(ch)
        i += 1
    return "".join(out)

def tokenize_values(s: str):
    """Split a VALUES tuple body into value tokens (string-aware, no nesting)."""
    tok, depth, in_str = [], 0, False
    i = 0
    while i < len(s):
        ch = s[i]
        if in_str:
            if ch == "\\":
                tok.append(s[i:i+2]); i += 2; continue
            if ch == '"':
                in_str = False
            tok.append(ch)
        elif ch == '"':
            in_str = True; tok.append(ch)
        elif ch == "(":
            depth += 1; tok.append(ch)
        elif ch == ")":
            depth -= 1; tok.append(ch)
        elif ch == "," and depth == 0:
            yield "".join(tok).strip(); tok = []
        else:
            tok.append(ch)
        i += 1
    if "".join(tok).strip():
        yield "".join(tok).strip()

def parse_value(tok: str):
    """Return (storage_class, canonical_value). NO type coercion."""
    if tok == "NULL":
        return ("n", None)
    if tok.startswith('"'):
        return ("t", unescape(tok[1:-1]))
    if tok.startswith("'"):
        return ("t", unescape(tok[1:-1]))
    if re.fullmatch(r"[+-]?\d+", tok):
        return ("i", int(tok))
    return ("r", float(tok))  # REAL: canonical binary float round-trip

def parse_create(stmt: str):
    m = CREATE_RE.match(stmt.strip())
    if not m:
        raise ValueError("unparsed CREATE TABLE: %s" % stmt[:120])
    name, body = m.group(1), m.group(2)
    cols, pks, depth, in_str, cur = [], [], 0, False, []
    for ch in body:
        if in_str:
            if ch == "'":
                in_str = False
            cur.append(ch)
        elif ch == "'":
            in_str = True; cur.append(ch)
        elif ch == "(":
            depth += 1; cur.append(ch)
        elif ch == ")":
            depth -= 1; cur.append(ch)
        elif ch == "," and depth == 0:
            cols.append("".join(cur).strip()); cur = []
        else:
            cur.append(ch)
    if cur:
        cols.append("".join(cur).strip())
    for c in cols:
        if c.upper().startswith("PRIMARY KEY"):
            pks = re.findall(r"'([^']+)'", c)
            break
        mm = re.match(r"'([^']+)' (\w+)( NOT NULL)?", c)
        if mm:
            cols_entry = {"name": mm.group(1), "type": mm.group(2), "notnull": bool(mm.group(3))}
            cols[cols.index(c)] = cols_entry
    schema = [c for c in cols if isinstance(c, dict)]
    return name, schema, pks

def row_hash(rows):
    enc = []
    for r in rows:
        enc.append("\x1f".join("%s:%s" % (k, v) for k, v in r).encode("utf-8"))
    enc.sort()
    h = hashlib.sha256()
    for e in enc:
        h.update(len(e).to_bytes(4, "big")); h.update(e)
    return h.hexdigest(), len(enc)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--exports", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    con = sqlite3.connect("file:%s?mode=ro&immutable=1" % a.db, uri=True)
    cur = con.cursor()
    assert cur.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    db_tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    db_hashed = sorted(t for t in db_tables if HEX64.match(t))
    db_named = sorted(t for t in db_tables if not HEX64.match(t) and not t.startswith("sqlite_"))
    db_internal = sorted(t for t in db_tables if t.startswith("sqlite_"))
    export_files = sorted(f[:-4] for f in __import__("os").listdir(a.exports) if f.endswith(".sql"))
    ex_hashed = sorted(n for n in export_files if HEX64.match(n))
    ex_named = sorted(n for n in export_files if not HEX64.match(n))
    report = {"db": {"hashed": len(db_hashed), "named": db_named, "internal": db_internal},
              "exports": {"hashed": len(ex_hashed), "named": ex_named},
              "set_diff": {"exports_only": sorted(set(ex_hashed) - set(db_hashed)),
                            "db_only": sorted(set(db_hashed) - set(ex_hashed)),
                            "named_exports_present_in_db": sorted(set(ex_named) & set(db_named))},
              "tables": []}
    for name in sorted(set(db_hashed) & set(ex_hashed)):
        info = cur.execute('PRAGMA table_info("%s")' % name).fetchall()
        db_cols = [{"name": c[1], "type": c[2], "notnull": bool(c[3]), "pk": c[5]} for c in info]
        text = open("%s/%s.sql" % (a.exports, name), encoding="utf-8").read()
        stmts = [s for s in text.split(";\n") if s.strip()]
        ex_name, ex_schema, ex_pks = parse_create(stmts[0])
        colmap = [c["name"] for c in db_cols]
        rows = []
        for st in stmts[1:]:
            body = st[st.index("VALUES") + 6:].strip().lstrip("(").rstrip(")")
            vals = [parse_value(t) for t in tokenize_values(strip_annotations(body))]
            if len(vals) != len(colmap):
                raise ValueError("%s: row width %d != %d cols" % (name, len(vals), len(colmap)))
            rows.append(dict(zip(colmap, vals)))
        db_rows = []
        for r in cur.execute('SELECT %s FROM "%s"' % (",".join('"%s"' % c for c in colmap), name)):
            db_rows.append({c: (({"n": None, "i": ("i", v), "r": ("r", v), "t": ("t", v)}[
                {None: "n", int: "i", float: "r", str: "t"}[type(v) if not isinstance(v, bytes) else "b"]][0], v)
                for c, v in zip(colmap, r))})
        # NOTE: bytes (BLOB) storage class must be encoded explicitly in production use.
        eh, en = row_hash(rows)
        dh, dn = row_hash(db_rows)
        report["tables"].append({
            "table": name, "db_cols": db_cols, "export_cols": ex_schema,
            "schema_ordered_equal": db_cols == [{ "name": c["name"], "type": c["type"], "notnull": int(c["notnull"]), "pk": 0 } for c in ex_schema],
            "schema_nameset_equal": {c["name"] for c in db_cols} == {c["name"] for c in ex_schema},
            "db_rows": dn, "export_rows": en,
            "db_multiset_sha256": dh, "export_multiset_sha256": eh,
            "equal": (dh == eh) and ({c["name"] for c in db_cols} == {c["name"] for c in ex_schema})})
    json.dump(report, open(a.out, "w"), indent=1, ensure_ascii=False)
    print(json.dumps({"tables_compared": len(report["tables"]), "set_diff": report["set_diff"]}, indent=1))

if __name__ == "__main__":
    sys.exit(main())
```

Implementation notes: BLOB storage classes (class `b`) must be encoded explicitly (`b:<hex>`) before use against real data; the reference version omits it only because no BLOB has been observed in any inspected export. The script never coerces types and never drops duplicates; a NULL and an empty string hash differently by construction.

**Stage-0 inventory check** (runnable today against any future decoded DB, without row data): verify `hashed(sqlite_master) == set of 2,024 export filenames`, and decide the six named exports' presence. This alone closes Phase B gate item 3's inventory half.

**Hash-derivation probe** (already executed, §4.6): compute SHA-256 over the semantic label and ten textual variants; no match, so content-matching (or game-side reverse engineering) remains the only mapping route. Do not re-run as a main objective.

## 8. Negative findings and unresolved questions

1. **`v1_<hash>` derivation is not plain SHA-256 of the table name** (VERIFIED negative; ten variants tested). Mapping from semantic labels to export filenames must remain content-based; treat `3qwen.txt`-style `INVENTORY` entries as RESEARCHER-REPORTED.
2. **The six named exports have no reported counterpart in the decrypted DB.** Open sub-questions: does the decoded DB contain `visual_customize`, `voice_group`, `voice_group_chara`, `vote_data`, `vote_info`, `vote_unit` as named tables (bounded inventory in the hardened reader caps at 50/500 names and could have missed them), or are they genuinely absent from `0003.cdb`'s payload (possibly sourced by the exporter from another database, e.g. a reference/deobfuscated DB such as the `redive_jp.db` mirror)?
3. **`enemy_comment_override` has no identified export filename** among the 2,024 hashed exports; with the decoy/twin structure, row-count matching alone cannot find it (261-row shape may collide).
4. **Column order differs between decrypted DB and exports** for the one compared table (RESEARCHER-REPORTED). Any positional comparison would produce false mismatches; name-set matching is mandatory (built into §7).
5. **Row-count collisions** (13-table evidence set includes colliding shapes; 647 twin pairs) make every prior count-based match a CANDIDATE, not proof.
6. **Duplicate multiplicity in exports is untested** (whether the exporter emits duplicate rows verbatim). The §7 multiset design tolerates either behavior but flags multiplicity differences.
7. The recursion claim "2,024 hashed exports" (RESEARCH_NOTES) and "2,030 exports" (red team, package status) are mutually consistent with the VERIFIED prefix; no count discrepancy remains between the three sources.

## 9. Limitations and access blockers

- The Windows `0003.cdb` sample, its 524-byte tally / 472-byte certificate, and any decoded SQLite output are external to this runtime; the CDN host used by Qwen1 is unreachable from this environment (no direct network tooling here). This is an access limitation, not evidence of absence.
- Export files larger than ~32.7 KB could only be inspected through a truncating web-content window; complete contents were verified only for files below that size (the six named exports plus prefix windows of the five hashed exports). Row counts for the five hashed exports therefore remain RESEARCHER-REPORTED.
- The GitHub contents API caps directory listings at 1,000 entries, so the 2,024/6/53 split for the unobserved 1,083-entry tail rests on the two independent DOCUMENTED sources plus the arithmetic constraint of the VERIFIED prefix, not on a single fresh full enumeration. A one-command full recursive-tree listing (git or GitHub tree API) in a normal network environment would upgrade it to VERIFIED.
- The reconciliation script is provided as a reviewed procedure; it was **not executed** against real game data in this session (no decoded DB available).

## 10. Recommended next action and affected milestone

**Milestone:** M4 — CDB Phase B (gate item 3 of Issue #100 and of `CDB_PHASE_B_STATUS.md`).

1. In the environment that performs the independent Windows `0003.cdb` replay (gate item 2), run the §7 stage-0 inventory and then the full §7 reconciliation immediately after the output SHA-256 `e953afdb…` check passes, using the export checkout of `3253b6b8`. Record per-table verdicts in `RESEARCH_NOTES.md` and update `CDB_PHASE_B_STATUS.md` gate item 3.
2. Resolve the six-named-exports question from the replay's complete (uncapped) `sqlite_master` inventory before any deobfuscation work builds a nameMap.
3. Keep `enemy_comment_override`'s export mapping UNRESOLVED until a content-based match succeeds; do not guess it from the 261-row shape.
4. Do not promote any equality claim beyond: "one table (`v1_2d3c802…`, labelled `unit_comments`) reportedly matched in full (RESEARCHER-REPORTED); export-tree inventory VERIFIED; full reconciliation pending the exact decoded sample."

## 11. Summary suitable for `RESEARCH_NOTES.md`

Task E (10071800 CDB ↔ SQL export reconciliation), 2026-12-04. The public export tree at `esterTion/redive_master_db_diff@3253b6b8` was inventoried: 2,083 files = 53 version/manifest metadata files (VERIFIED complete set: `!TruthVersion.txt` + 52 `+manifest_*.txt`) + 2,030 SQL exports = 2,024 hashed `v1_<64hex>.sql` (DOCUMENTED; consistent with the VERIFIED 1,000-entry prefix of 947 hashed) + 6 named exports (`visual_customize`, `voice_group`, `voice_group_chara`, `vote_data`, `vote_info`, `vote_unit`; row counts 38/390/311/1/3/55 = 798 rows, VERIFIED by full-file inspection, matching the red-team report). Export format VERIFIED: custom serializer (backticks, `/*col*/` annotations on named exports, escaped double-quoted strings, one INSERT per row, inline PKs, preserved nullability, no index/view/trigger statements). Table names inside hashed exports equal their filenames, so decrypted-DB ↔ export comparison needs no nameMap at the hashed-name layer. VERIFIED negative: `v1_<hash>` is not plain SHA-256 of the semantic table name (10 variants tested), so semantic mapping stays content-based; `enemy_comment_override`'s export filename remains unidentified. Decrypted-side facts (2,024 tables + `sqlite_stat1`; one full-table match for `unit_comments`, column order differing; decoy/twin structure with 0 singleton shapes) remain RESEARCHER-REPORTED: the exact Windows sample and its decoded output (SHA-256 `e953afdb…`) were not available in this runtime, and no substitute database was used. Full row-multiset reconciliation is therefore NOT EXECUTED; a deterministic, storage-class-preserving, name-matched reconciliation procedure and reference script are supplied (§7). Phase B gate item 3 stays open; the only confirmed open discrepancy is the six named exports' absence from the reported DB inventory. Phase C remains unauthorized.