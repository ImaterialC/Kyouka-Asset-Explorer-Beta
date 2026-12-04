# CDB 10071800 — SQL Export Inventory and Reconciliation Research

**Research date:** 4 December 2026  
**Milestone:** M4 — CDB Phase B  
**Repository:** `ImaterialC/Kyouka-Asset-Explorer-Beta`  
**Result:** **PARTIAL — export inventory verified; full SQLite schema/row reconciliation remains blocked by the missing exact decoded database.**  
**Scope boundary:** read-only research. No application code, dependencies, or repository branches were changed.

## 1. Executive conclusion

This research verified the exact SQL-export repository revision for TruthVersion `10071800` and inspected the export-tree inventory. At pinned commit `3253b6b85f1cbccc61602fba174b51f1c05b7c3f`, the export tree contains **2,030 `.sql` files**: **2,024 hash-named `v1_<64-hex>.sql` files** plus **six ordinary named SQL files**. The six ordinary files are:

1. `visual_customize.sql`
2. `voice_group.sql`
3. `voice_group_chara.sql`
4. `vote_data.sql`
5. `vote_info.sql`
6. `vote_unit.sql`

This establishes the SQL-side file inventory and resolves the six ordinary filenames; it does **not** establish that these six map one-to-one to six extra tables in the Windows CDB-derived SQLite database.

The exact proprietary Windows `10071800` `0003.cdb`, its actual 524-byte tally / 472-byte certificate, and the independently hash-verified decoded SQLite output were not available in this research runtime. The separate hardened Coneshell candidate package explicitly excludes those files. Consequently, no source-vs-export schema comparison, row multiset, primary-key comparison, duplicate check, or discrepancy count against the actual SQLite database was executed in this task. The hashes previously attributed to the decoded SQLite remain **RESEARCHER-REPORTED**, not independently verified here.

**Conclusion:** the existence, revision, file count, and six named SQL export identities are **VERIFIED**. The 2,024 SQLite table inventory, mappings to exports, schema equivalence, and row equality are **UNRESOLVED** pending the exact decoded SQLite payload. The CDB Phase B gate stays open; no Phase C integration is authorized.

## 2. Research objective and scope

Determine whether the Windows TruthVersion `10071800` `a/masterdata_master_0003.cdb` decrypted SQLite payload is consistent with the pinned SQL exports, without equating table counts with data equality.

The intended full comparison must cover:

- all 2,024 hash-named export scripts and the actual SQLite tables;
- all six ordinary named SQL export scripts;
- table names and mappings, columns, storage types, nullability, defaults, primary keys, indexes, foreign keys, and other table constraints;
- exact row multisets, including duplicate multiplicity;
- SQLite storage-class differences (`NULL`, `TEXT`, `BLOB`, `INTEGER`, `REAL`), empty text, and binary values;
- missing, extra, or duplicate rows, missing or extra tables, and any export that contains multiple tables or no exact SQLite counterpart.

No CDN resource was replaced by an SQL export. The original CDN CDB remains the authoritative resource for Kyouka's acquisition and provenance objective. This report is limited to comparing the export artifacts as supporting research evidence.

## 3. Sources and pinned identities

### 3.1 Kyouka Asset Explorer Beta

| Source | Identity | Finding |
|---|---|---|
| `AGENTS.md` | main blob `21dc2b776ed305db635b15579ed26af194f7bddf` | Read before research; establishes evidence and product-scope rules |
| `AI_INDEX.md` | main blob `2c0b7bef40a1b8a860524f0b4ed26ff197084084` | Routes CDB work through the current status and synthesis documents |
| `CDB_PHASE_B_STATUS.md` | main blob `ab01c10736ac7ab58a6ff36b20235ac015430a5a` | Phase B OPEN; Kyouka CDB reader NOT IMPLEMENTED |
| `docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md` | main blob `8fbcb456a898821abf349f943c5b74b4092829c4` | Consolidated CDB research, platform identities, reported sample results, and blockers |
| Issue #100 | https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100 | Full independent reproduction and SQL reconciliation are acceptance gates |

Live repository state was checked rather than relying on the supplied handoff:

- `main` HEAD: `275eb01ec434fbe5f70ea047c54c9b35a6a42494`.
- PR #120 is merged at that commit; it is no longer an active PR. Its merged head was `71e0413f02f10d9e81ebc44b8fd8e802ef0ef2c5`.
- `src/__init__.py` on current main reports application version `1.0.77`.
- Post-merge push run `47234658714` completed successfully on Windows and Ubuntu. This validates the current application revision's CI, not CDB reader support or SQL reconciliation.
- Issue #100 remains open. CDB Phase B remains OPEN and Phase C is NOT AUTHORIZED.
- The isolated Kyouka-Reference PR #8 remains open/unmerged at head `528bbf3107b657e8790e36c8f819bb2ce73e371c`; exact-head synthetic CI run `47189613762` reported Ubuntu 35 passed and Windows 34 passed / 1 FIFO-only skip.

### 3.2 Windows CDB / decoded SQLite identity

The following Windows identity is documented in the current CDB status, synthesis, Issue #100, and candidate instructions. It is **RESEARCHER-REPORTED**, not independently replayed by this task:

| Field | Reported identity | Evidence state |
|---|---|---|
| TruthVersion | `10071800` | DOCUMENTED RELATIONSHIP; current status/synthesis |
| Platform | Windows | DOCUMENTED RELATIONSHIP; platform-specific manifest row |
| Manifest name | `masterdata_assetmanifest` | DOCUMENTED RELATIONSHIP |
| Manifest revision / manifest blob hash | Not recorded in the available handoff | UNRESOLVED |
| Original CDN path | `a/masterdata_master_0003.cdb` | DOCUMENTED RELATIONSHIP |
| Pool token | `d2bfbf1836a4f5bb` | RESEARCHER-REPORTED |
| Expected CDB byte size | `30,506,739` | RESEARCHER-REPORTED |
| Manifest field-2 content MD5 | `94cbee8de322e37c14764107de642741` | RESEARCHER-REPORTED |
| Reported CDB SHA-256 | `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473` | RESEARCHER-REPORTED |
| Tally / certificate | 524-byte tally / 472-byte certificate | DOCUMENTED RELATIONSHIP; actual bytes absent |
| Reported decoded SQLite size | `112,132,096` bytes | RESEARCHER-REPORTED |
| Reported decoded SQLite SHA-256 | `e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d` | RESEARCHER-REPORTED |
| Reported SQLite validation | `PRAGMA quick_check = ok` | RESEARCHER-REPORTED |
| Reported schema inventory | 2,024 `v1_` tables plus `sqlite_stat1` | RESEARCHER-REPORTED; not reproduced here |

Do not use the iOS hash or pool token in place of the Windows row. The synthesis explicitly records platform-specific CDB identity values.

### 3.3 SQL export source

| Field | Pinned value |
|---|---|
| Repository | `esterTion/redive_master_db_diff` |
| Commit | `3253b6b85f1cbccc61602fba174b51f1c05b7c3f` |
| Commit date | 30 November 2026 03:02:49 UTC |
| Tree SHA | `1cd51f752df73b153cdd2864fcc35f738a32572e` |
| `!TruthVersion.txt` blob | `7100d6ad8c01dd1084377fc4062fceb3e33182e7` |
| `!TruthVersion.txt` contents | `10071800` |
| Recursive tree response | Not truncated; 2,083 blobs |
| `.sql` file count | 2,030 |
| Hash-named `v1_<64-hex>.sql` file count | 2,024 |
| Other named `.sql` file count | 6 |

The GitHub commit API reported a valid commit signature. Git blob SHA-1 values below are exact Git object identities, not SHA-256 values of the raw files.

## 4. Methodology and tools actually used

1. Read `AGENTS.md` and `AI_INDEX.md`, then the task-routed `CDB_PHASE_B_STATUS.md` and `docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md`.
2. Queried live GitHub metadata for current `main`, PR #120, Issue #100, current main CI, and the separate research-only Kyouka-Reference PR #8.
3. Inspected the pinned SQL export repository commit and its recursive Git tree. Counted `.sql` paths and applied the exact filename rule `^v1_[0-9a-f]{64}\.sql$` to distinguish hashed from ordinary named SQL exports.
4. Fetched and inspected full content for the six ordinary named SQL files and the five hashed SQL files referenced by the prior semantic-mapping inventory. Inspected their `CREATE TABLE` definitions and counted `INSERT INTO` statements. These counts are statement counts, not a claim about SQLite row totals.
5. Inspected the research-only Coneshell candidate's README, Phase B status, reader source, tests, SHA256 manifest, and recorded exact-head CI. This established that it can perform bounded SQLite schema inventory but contains no retail CDB, decoded SQLite, tally, or certificate.
6. Wrote a companion, standard-library-only deterministic reconciliation script. Ran `py_compile` and synthetic self-checks for SQL import, strict schema fingerprinting, row-multiset equality/mismatch, duplicate preservation, and distinction among `NULL`, empty `TEXT`, empty `BLOB`, `INTEGER`, and `REAL`.

**Not performed:** no original CDN CDB download, no CDB decryption, no actual Windows tally/certificate verification, no SQLite open on the reported 112,132,096-byte database, and no SQL-export-to-real-SQLite row comparison. The helper's synthetic self-check is not a real sample acceptance test.

## 5. Verified SQL export inventory

### 5.1 Exact six ordinary named SQL export files

All six file paths exist at the pinned export commit. Their table DDL and INSERT statement count were inspected directly.

| SQL file / declared table | Git blob SHA-1 | Bytes | Columns | Types (`INTEGER / REAL / TEXT / BLOB`) | Primary key | INSERT statements |
|---|---|---:|---:|---|---|---:|
| `visual_customize.sql` / `visual_customize` | `68cdd86fd7c8ed450196ff2bab89fcd40a8fde22` | 10,807 | 10 | 8 / 0 / 2 / 0 | `id` | 38 |
| `voice_group.sql` / `voice_group` | `8324ebd3465de7f9021fa8a51f13a1f3dc611d0e` | 97,007 | 7 | 6 / 0 / 1 / 0 | `group_id` | 390 |
| `voice_group_chara.sql` / `voice_group_chara` | `c61f6d3b7e81f533878f79a71d504be13793ff45` | 100,645 | 12 | 11 / 0 / 1 / 0 | `group_unit_id` | 311 |
| `vote_data.sql` / `vote_data` | `66191cb8e36b9717502824c3add0c6a589349d3e` | 544 | 7 | 3 / 0 / 4 / 0 | `vote_id` | 1 |
| `vote_info.sql` / `vote_info` | `50202846f84a55bfd09515f1258d9bd99d2c7e8d` | 1,388 | 4 | 2 / 0 / 2 / 0 | (`vote_id`, `vote_help_index`) | 3 |
| `vote_unit.sql` / `vote_unit` | `aed396b5c7fe3801d0e8e1b989571aadb7df609b` | 4,769 | 3 | 3 / 0 / 0 / 0 | (`vote_id`, `unit_id`) | 55 |

Column names are directly visible in these DDLs:

- `visual_customize`: `id`, `title_prefab`, `title_movie`, `title_voice`, `story_top_movie`, `quest_top_movie`, `profile_logo`, `watched_story_id`, `start_time`, `end_time`.
- `voice_group`: `group_id`, `group_id_comment`, `group_unit_id_01` through `group_unit_id_05`.
- `voice_group_chara`: `group_unit_id`, `group_unit_id_comment`, `unit_id_01` through `unit_id_10`.
- `vote_data`: `vote_id`, `vote_start_time`, `vote_end_time`, `result_start_time`, `result_end_time`, `start_story_id`, `result_story_id`.
- `vote_info`: `vote_id`, `vote_help_index`, `vote_title`, `vote_help`.
- `vote_unit`: `vote_id`, `unit_id`, `unit_rarity`.

**Interpretation:** these are six independently named relational tables in the SQL export source. Their presence is VERIFIED. Whether the Windows decoded SQLite contains these exact table names and definitions is UNRESOLVED until that database is available.

### 5.2 Five hashed SQL exports with prior semantic labels

A separate research inventory in `Kyouka-Reference/3qwen.txt` calls out five hashed `v1_` exports using semantic labels. That document explicitly labels the semantic names as researcher-reported content matches, not assumed relationships. The five files exist at the pinned export commit and their DDL/INSERT statements were inspected:

| Prior semantic label (CANDIDATE) | Exact hashed SQL filename | Git blob SHA-1 | Bytes | Columns | Types (`INTEGER / REAL / TEXT / BLOB`) | Primary-key columns | INSERT statements |
|---|---|---|---:|---:|---|---:|---:|
| `unit_comments` | `v1_2d3c80210d1a2d394afce49dd350281d0753b0a4275637e20abf6c34b27b5fff.sql` | `2434e146d1c669f9a7bf05c5fb6790700fa6fbdf` | 1,396,269 | 16 | 12 / 3 / 1 / 0 | 1 | 4,659 |
| `room_unit_comments` | `v1_4277ab78772940d1077ab778228c21e6ad649b0d02b869eaed13ba88cdadc5db.sql` | `fcc8de43d5beeb0061badca64c163378a9a31d1d` | 1,989,790 | 9 | 8 / 0 / 1 / 0 | 4 | 9,373 |
| `skill_data` | `v1_252418e9934d816798f32c28d29587a68f9b34003ccbaca9494d252b1669fe51.sql` | `75495a563b4b2907b69f3ea028e0762e1d6209c2` | 2,833,987 | 48 | 44 / 2 / 2 / 0 | 1 | 8,192 |
| `skill_action` | `v1_24a9312c7e971f8f6f2875ac8905a3947de09f104a05003207d9dc5514fe941b.sql` | `c8b1427d2db0b29e4960145fc28be3cfe907f2e7` | 4,811,030 | 21 | 12 / 7 / 2 / 0 | 1 | 24,925 |
| `unit_enemy_data` | `v1_6765820aa815dae20c20c2c16a97cf9b6cd77574e674348ff3d246385b82b63e.sql` | `424cf13c4ee81250b3ae0fb8d40a328524087eee` | 1,759,990 | 13 | 10 / 1 / 2 / 0 | 1 | 2,482 |

The five `v1_` table identifiers above are exact export identities. The semantic labels are **CANDIDATE** because the mapping source itself says they are prior content matches and the present task did not verify them against the actual decoded SQLite.

That same inventory lists a sixth semantic family, `enemy_comment_override`, but explicitly gives no export filename. Its SQL-export counterpart is **UNRESOLVED**; no filename is inferred.

### 5.3 Do not conflate the two six-item sets

There are two different lists in the research handoff:

- The **six ordinary named export files** in §5.1 are verified non-hash SQL files in the pinned repository tree.
- The **six semantic inventory labels** in §5.2 are five labels provisionally associated with hash-named `v1_` files plus `enemy_comment_override`, for which no filename was identified.

They are not interchangeable and do not constitute proof of table mappings. The fact that 2,024 hashed files plus six ordinary named files equals 2,030 total SQL files is a verified export-tree arithmetic identity only. It is not proof that the 2,024 or 2,030 export tables are identical to, or map one-to-one to, SQLite tables.

## 6. Findings and evidence classifications

### VERIFIED

1. The current Kyouka `main` head is `275eb01ec434fbe5f70ea047c54c9b35a6a42494`; PR #120 is merged and application version is 1.0.77.
2. Issue #100 is still open; the repository status still marks the Kyouka CDB reader NOT IMPLEMENTED and Phase B OPEN.
3. At the exact upstream SQL commit/tree pinned in §3.3, there are 2,030 `.sql` paths: 2,024 hash-named `v1_` exports and six ordinary named exports.
4. The six ordinary named files and five hashed candidate files listed in §5 exist at that revision. Their file sizes, Git blob SHA-1 identities, DDL column counts/type families/primary-key declarations, and INSERT statement counts are directly verified from the export files.
5. The companion reconciliation helper compiles and passed synthetic checks for duplicate-sensitive row multiset comparison and storage-class preservation. This verifies the helper's narrow synthetic behavior, not its execution against game data.

### DOCUMENTED RELATIONSHIP

1. The export repository commit contains `!TruthVersion.txt = 10071800`. This links the SQL export snapshot to that version string, but does not by itself prove that the exports derive from the Windows CDB bytes.
2. Earlier Qwen notes report a Windows 0003 CDB decode yielding a 112,132,096-byte SQLite file, 2,024 `v1_` tables plus `sqlite_stat1`, and `quick_check=ok`. Those values remain researcher-reported pending independent reproduction.
3. Earlier Qwen notes report `unit_comments` matching 4,659 rows plus a fingerprint and report 13 tables with matching row counts. This task did not reproduce either comparison. They are prior research claims, not full-table equality evidence.

### CANDIDATE

1. The five semantic labels in §5.2 are plausible names for the five hash-named exports; the mapping has not been proven through the exact decoded Windows SQLite payload in this task.
2. The six ordinary named SQL tables may be present in, absent from, or represented differently in the decoded CDB SQLite. No ownership or one-to-one mapping is assumed.

### UNRESOLVED

1. Whether all 2,024 reported hashed SQLite tables exist in the exact Windows decoded SQLite payload.
2. Whether any of the six ordinary named SQL exports has an exact table counterpart, and whether a table is split across exports, combined, missing, or extra.
3. Schema equality for any of the 2,030 export table scripts against the target SQLite database.
4. Equality of rows, primary-key values, duplicate multiplicities, NULL values, empty strings, BLOBs, INTEGER/REAL values, or numeric representations.
5. Per-table missing/extra/duplicate row counts and canonical hash comparisons.
6. Whether the 2,024 hashed table/file count corresponds one-to-one to the 2,024 SQLite tables; count coincidence is insufficient.
7. The original CDB download's reproducible hash and manifest revision, exact 524-byte tally and 472-byte certificate hashes, and the decoded SQLite output identity, all independently reproduced together.
8. The SQL-export counterpart of `enemy_comment_override`.

## 7. Per-table reconciliation status

No source/export table received an actual schema or row-equality verdict because the SQLite input was unavailable. The following status applies to all export files at the pinned commit:

| Population | Count | Schema comparison | Row-multiset comparison | Outcome |
|---|---:|---|---|---|
| Hash-named `v1_` SQL export scripts | 2,024 | UNRESOLVED | UNRESOLVED | Not run against target SQLite |
| Ordinary named SQL export scripts | 6 | UNRESOLVED | UNRESOLVED | Not run against target SQLite |
| Total SQL export scripts | 2,030 | UNRESOLVED | UNRESOLVED | Export inventory only |
| SQLite tables | 2,024 reported, not reproduced | UNRESOLVED | UNRESOLVED | Exact decoded payload unavailable |

Therefore this task produces **no claim** that the SQL schema is identical, that rows are equal, or that missing/extra/duplicate rows are absent.

## 8. Deterministic reconciliation procedure

The companion `cdb_sql_reconcile.py` (SHA-256 `3ca61108c593ec18c0dc244d06b57f6b8c2324f8a009f1b7f27b46685e5b0dc7`) is a standard-library-only, read-only comparison utility. It does not decrypt CDB resources or create a writer. It is deliberately gated on the exact TruthVersion, Windows platform, the decoded SQLite SHA-256, and the exact pinned export Git commit.

### 8.1 Inputs

- Original CDN Windows `0003.cdb` bytes retained separately; if supplied, record and check size, MD5, and SHA-256 against manifest/source identity.
- Exact decoded SQLite output, read through SQLite immutable/read-only mode.
- A local checkout of `esterTion/redive_master_db_diff` at `3253b6b85f1cbccc61602fba174b51f1c05b7c3f`.
- The SQL export directory from that checkout.

The script's default decoded SQLite SHA-256 is the Qwen-reported value `e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d`. Because that value is not independently verified, the script will reject any other file by default. Override it only when the exact decoded payload has a separately documented, verified identity.

### 8.2 Comparison rules

- Each SQL file is imported into an isolated in-memory SQLite database. The importer expects one non-internal table per file and does not silently accept extra views or triggers.
- For each exact-name source/export table pair, compare `PRAGMA table_xinfo`, `index_list`, `index_xinfo`, `foreign_key_list`, table DDL hash, and index DDL. No schema normalization is silently applied.
- Read every row as ordered `typeof(column), column` pairs. Row hashes explicitly encode the storage class and exact value bytes; empty text is not `NULL`, `BLOB` is not `TEXT`, and `INTEGER` is not `REAL`.
- Compute a hash for each full row and compare sorted hash multiplicities (a multiset), preserving repeated rows. Compute primary-key tuple multisets separately where primary keys exist.
- Report missing rows, extra rows, duplicate excess, type counts, empty-text counts, BLOB counts, missing/extra tables, and exact table-name mismatches.
- A strict equality outcome requires exact schema structure + exact CREATE TABLE DDL hash + equal full row multiset + equal primary-key multiset (when applicable).
- Do not normalize floats, strings, line endings inside values, binary fields, NULLs, or duplicate records. SQL literal parsing is delegated to SQLite; the stored data values remain unnormalized.

### 8.3 Example commands

```bash
git clone https://github.com/esterTion/redive_master_db_diff.git
cd redive_master_db_diff
git checkout 3253b6b85f1cbccc61602fba174b51f1c05b7c3f
cd ..

python cdb_sql_reconcile.py \
  --sqlite /path/to/verified-windows-10071800-decoded.sqlite \
  --exports-dir /path/to/redive_master_db_diff \
  --git-repo /path/to/redive_master_db_diff \
  --truth-version 10071800 \
  --platform Windows \
  --source-cdb /path/to/original-windows-0003.cdb \
  --expected-cdb-size 30506739 \
  --expected-cdb-md5 94cbee8de322e37c14764107de642741 \
  --expected-cdb-sha256 6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473 \
  --report /path/to/new-cdb-sql-reconciliation.json \
  --work-db /path/to/new-cdb-row-hashes.sqlite
```

The example CDB identity arguments are prior researcher-reported values. They must not be treated as verified until checked against the actual original bytes and the exact pinned Windows manifest. The script refuses to overwrite an existing report or hash-work database path. The SQLite source itself is opened read-only and immutable; only the separate hash-work database and report are written.

### 8.4 Synthetic helper validation executed in this task

| Test | Result |
|---|---|
| Compile helper with `python -m py_compile` | PASS |
| Import one `CREATE TABLE` + `INSERT` export into isolated SQLite | PASS |
| Strict structural schema fingerprint on equivalent synthetic tables | PASS |
| Equal synthetic row multisets with repeated duplicate rows | PASS; duplicate excess preserved |
| Distinguish `NULL`, empty `TEXT`, empty `BLOB`, `INTEGER`, `REAL` | PASS |
| Detect one removed export row by row multiset | PASS |
| Run against actual 10071800 decoded SQLite | NOT RUN — input unavailable |
| Run against all 2,030 real export files in a local checkout | NOT RUN — no complete local checkout available in this runtime |

The synthetic checks verify comparison mechanics only. They are not substitutes for full sample acceptance.

## 9. Negative findings and limitations

- The current Kyouka repository has no CDB reader integrated. The candidate reader exists only in the separate Kyouka-Reference research repository.
- The Kyouka-Reference PR #8 package explicitly contains no retail CDB, decoded SQLite database, tally, certificate, private key, or proprietary DLL.
- Its exact-head synthetic CI passed Ubuntu 35 tests and Windows 34 tests with one FIFO-only test skipped. That does not establish the actual CDB output hashes or the SQL table content relationship.
- The candidate package itself says the discrepancy between 2,024 hashed SQLite tables and 2,030 SQL export files remains unresolved.
- The earlier research notes say a full CDB re-download failed because of CDN throttling / range timeouts and session resets. That is an access blocker, not proof that the file or export is absent.
- The ordinary named SQL files are not proof of six extra SQLite tables; only the actual decoded SQLite inventory can settle the mapping.
- The five hashed semantic labels are not proof of column or table ownership. No numeric-ID or filename-only mapping has been upgraded to semantic proof.
- The `enemy_comment_override` entry has no identified export filename in the inspected handoff; no filename was fabricated.
- Exact manifest revision and manifest file blob/hash for the Windows CDB were not included in the accessible research handoff. That provenance gap must be closed before calling the CDB chain independently reproduced.
- This task did not perform any CDN download and did not inspect any raw game binary bytes.

## 10. Recommended next action and milestone impact

**Next action — M4 / CDB Phase B:** provide the exact Windows TruthVersion `10071800` `0003.cdb`, its actual 524-byte tally/472-byte certificate, and the independently decoded SQLite output, all kept external unless redistribution permission is established. Attach the exact Windows manifest identity/revision, original CDN path, pool token, expected byte size, field-2 MD5, actual CDB SHA-256, and decoded SQLite SHA-256. Then run the companion deterministic comparison over the pinned 2,030-export tree and preserve the full JSON output.

The reconciliation must report every table mapping and discrepancy. It must not infer that `2,024 + 6` means one-to-one correspondence. Where a table mapping is not exact, leave it unresolved or support it with a deterministic data/schema fingerprint; do not coerce names or numeric identifiers.

Phase B remains OPEN until:

1. the exact Windows binary replay and source identity are independently reproduced;
2. the independent certificate golden vector is complete;
3. all 2,024 hashed exports and six named exports have explicit per-table schema and row-multiset outcomes, including discrepancies and unresolved mappings;
4. the separate independent source/security review is completed.

Do not add a CDB reader dependency or integration to Kyouka, and do not authorize Phase C based on this partial export inventory.

## 11. Summary for `RESEARCH_NOTES.md`

> **2026-12-04 — CDB 10071800 SQL export inventory (PARTIAL; M4 remains open).** Inspected the pinned `esterTion/redive_master_db_diff` commit `3253b6b85f1cbccc61602fba174b51f1c05b7c3f` (`!TruthVersion.txt = 10071800`; tree `1cd51f752df73b153cdd2864fcc35f738a32572e`). Its recursive tree contains 2,030 `.sql` files: 2,024 hash-named `v1_` exports plus six ordinary named exports (`visual_customize`, `voice_group`, `voice_group_chara`, `vote_data`, `vote_info`, `vote_unit`). Verified the six filenames, their DDL/table columns/types/primary keys, and INSERT statement counts; separately inspected five hashed `v1_` exports that prior research tentatively labels as `unit_comments`, `room_unit_comments`, `skill_data`, `skill_action`, and `unit_enemy_data`. The prior mapping source labels these semantic associations researcher-reported, and `enemy_comment_override` has no identified export filename. This inventory does not establish correspondence with the Windows CDB-derived SQLite. The actual Windows `0003.cdb`, 524-byte tally/472-byte certificate, and independently hash-verified decoded SQLite were unavailable, so no full schema or row-multiset reconciliation was performed; Qwen's 2,024-table and decoded-output hashes remain RESEARCHER-REPORTED. A standard-library deterministic comparator was prepared and passed synthetic checks only. Phase B remains OPEN; Phase C is not authorized.

## 12. Supporting references

- Kyouka Beta `AGENTS.md`: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/main/AGENTS.md
- Kyouka Beta `AI_INDEX.md`: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/main/AI_INDEX.md
- Kyouka Beta `CDB_PHASE_B_STATUS.md`: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/main/CDB_PHASE_B_STATUS.md
- Kyouka Beta CDB synthesis: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/main/docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md
- Issue #100 acceptance gate: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100
- Current main commit: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/commit/275eb01ec434fbe5f70ea047c54c9b35a6a42494
- Separate research candidate PR #8: https://github.com/ImaterialC/Kyouka-Reference/pull/8
- Candidate source package: https://github.com/ImaterialC/Kyouka-Reference/tree/review/coneshell-v3-phase-b-gpt6-r1/Coneshell_V3_Hardened_Research_Package
- Pinned SQL export repository commit: https://github.com/esterTion/redive_master_db_diff/tree/3253b6b85f1cbccc61602fba174b51f1c05b7c3f
- Prior semantic export inventory: https://github.com/ImaterialC/Kyouka-Reference/blob/main/3qwen.txt
- Prior Qwen CDB report: https://github.com/ImaterialC/Kyouka-Reference/blob/main/Qwen1.txt
