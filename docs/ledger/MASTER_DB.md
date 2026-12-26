# Master DB Lifecycle and Schema

## Master DB validation, schema, and source relationships

### Database lifecycle

**src/db_updater.py** obtains and maintains the deobfuscated Master DB for the active provider (`DatabaseUpdater.for_settings` supports `official_cdb` — `Official Direct CDN (0003.cdb)` — as the default for new/unconfigured installations, alongside `robo_ninon` and `custom` direct HTTPS URLs, while non-destructively preserving existing configs explicitly set to `robo_ninon` or `custom`). When `official_cdb` is active, it inspects JP `TruthVersion` / `masterdata_assetmanifest` for `masterdata_master_0003.cdb` (reusing a verified local `0003.cdb` matching manifest size and field-2 MD5 when present, otherwise downloading via verified Stage A acquisition) and builds the isolated derived real-table cache `master_cdb_derived.db` via `src/cdb_master_adapter.py` (leaving any `robo_ninon` `master.db` untouched). Before activation, it validates:
- SQLite 3 file header and minimum plausible file size;
- `PRAGMA quick_check`;
- minimum expected table count (`MIN_DERIVED_TABLES = 15` for derived caches; `MIN_EXPECTED_TABLES = 50` for full provider/custom/adopted `master.db` files);
- required columns for `unit_data` and `unit_enemy_data`;
- core metadata table coverage through `validate_metadata_connection`.

The updater keeps local metadata/backup information and installs a validated database atomically. Cached read-only SQLite handles are closed before replacing `master.db` so Windows replacement succeeds cleanly. It may adopt an existing or bundled versioned database candidate where appropriate. A failed validation must not replace the current working DB. When no local Master DB is installed, dependent Metadata controls in the GUI are disabled while CDN, manifest, local conversion, and local Unity inventory functions remain available.

### Headless Master DB update contract

`DatabaseUpdater.ensure_latest_detailed()` returns a frozen `MasterDbUpdateResult` with status, update flag, provider and path, prior/current TruthVersion and SHA-256, adapter schema and contract fingerprint, table count, signature/authentication status, warnings, and an optional error. Its `to_json_dict()` adds schema version 1 and the application version. The existing `ensure_latest()` remains a `Path`-returning compatibility wrapper.

`_master_db_update_lock(path, cancel_event, timeout=...)` combines a process-local thread lock with an OS file lock. A finite positive timeout bounds acquisition and raises `DatabaseUpdateError` on timeout; `None` waits without a deadline. `ensure_latest_detailed()` passes its optional timeout through the same lock. Check-only mode leaves the database and metadata/provenance/backup sidecars unchanged.

The CLI accepts `--update-master-db` to check freshness and optionally update the configured database, then exit. `--json` emits exactly one schema-version-1 JSON object on stdout and sends progress logs to stderr. `--force` requests a re-fetch or local rebuild and cannot be combined with `--check-only`. `--check-only` reports freshness without writing update files. `--lock-timeout SECONDS` sets a positive finite lock wait limit (default 30 seconds). These options require `--update-master-db`; JSON mode requires no GUI or Unity runtime imports.

**Active database integrity:** When metadata sidecars contain source and derived database SHA-256 digests, `DatabaseUpdater._needs_update()` verifies the active database bytes before accepting the local DB as current. For the derived `official_cdb` provider it requires `adapter_schema_version = ADAPTER_SCHEMA_VERSION = 2` and the current `adapter_contract_sha256` in both `cdb_master_provenance.json` and `.meta.json`; malformed, missing, or mismatched contract metadata, read errors, or digest mismatches require refresh. If the CDN is unavailable and the cached contract is stale, the updater rebuilds locally only when a verified raw `0003.cdb` matches recorded provenance/metadata, and fails closed otherwise. `src/delta_update.py` applies the same derived-cache contract checks before using the active DB as a baseline. Legacy sidecars without a digest remain compatible for other providers.

**Update concurrency and activation:** `DatabaseUpdater.ensure_latest()` holds a per-canonical-database cross-process lock across local validation/adoption, provider checks, download, validation, backup, and activation. Direct `download_and_install()` calls use the same lock. A process-local thread lock complements the OS lock: Windows uses a byte-range lock through `msvcrt`; POSIX uses `flock`. Lock acquisition polls so a waiting operation can still observe cancellation. The persistent `.<database-name>.update.lock` file is intentional and must not be deleted while the application may be running.

DB downloads, local snapshot adoption, and metadata sidecars use exclusive unique staging files in the destination directory. Each attempt cleans up only the paths it created; it never unlinks a legacy/shared fixed staging path. New metadata is fully written before DB activation. If the metadata sidecar cannot be atomically promoted after the DB file is promoted, the updater restores the previous DB from its backup using a fresh rollback staging file (or removes the newly installed DB when no prior DB existed). This prevents competing updater attempts from mixing one process's DB with another process's sidecar. The two final file renames are still separate filesystem operations, not a single multi-file atomic transaction; external readers that do not participate in the updater lock should not use the sidecar as a cross-file transaction marker during an active update.

**Network boundary:** Master DB HEAD/GET and each HTTPS redirect hop validate destination A/AAAA addresses and reject non-public, scoped, transition, and supported NAT64 ranges. Connections are pinned to validated addresses while TLS SNI/certificate verification uses the original hostname. HTTP downgrade and URL userinfo are rejected. Environment/system proxies are intentionally refused for this path. Transfers have a provider-independent **512 MiB (`MAX_MASTER_DB_DOWNLOAD_BYTES`) hard ceiling**: oversized remote/GET size declarations are rejected before staging, and every streamed chunk is checked before it is written even when `Content-Length` is missing. The ceiling is about 4.8× the 112,132,096-byte public mirror size recorded for the 10071800 research snapshot; increase it only after a verified upstream size review.

**src/mdb.py** opens SQLite read-only, serializes connection access with a lock, supports bounded `iter_batches()`, and closes cursors/connections.

### MetadataCatalog

**src/metadata_catalog.py** is schema-aware. It:
- lists table names and `PRAGMA table_info` columns;
- audits expected tables/columns;
- discovers likely comment fields by column names;
- scans actual text values to discover Japanese-bearing columns, including uncurated fields;
- caches Japanese field inventory by database object and clears it on DB replacement;
- searches categories and returns `MetadataSearchResult` objects (within a `MetadataSearchResults` list carrying optional `alias_resolution`) with source table, record key, title, preview, full values, and derived annotations;
- exports Japanese-bearing text records in bounded batches;
- resolves Unit → skill slot → `skill_data` → `skill_action` relations;
- resolves active level-based replacement rows through `unit_skill_data_rf`;
- calculates known action formula patterns while preserving raw values for unsupported action types;
- builds a live Unit name/ID picker from the current `unit_data` table;
- browses records for a selected Unit through known source relationships.

**Category translation corpus export** is implemented by `src/master_db_translation.py`. It streams all Japanese-bearing cells from the selected category's actual tables rather than exporting only the GUI's first 250 search hits. `All Japanese text` remains database-wide; curated categories scan only their own tables. Skill entries preserve explicit `unit_skill_data` slot → `skill_data.skill_id` → `skill_data.action_N`/`depend_action_N` links, and RF replacement mappings remain explicitly labeled. `enemy_comment_override` context is enriched only when `enemy_comment_override.enemy_id = enemy_parameter.enemy_id` matches exactly; unmatched overrides remain exported and are marked as unmatched. The `Specific Unit (ID)` view is relationship-derived and should be exported from its selected search results, not treated as a table category.

### Important Master DB source tables

| Data purpose | Main table(s) | Important columns/relationships |
| :--- | :--- | :--- |
| Homescreen dialogue | unit_comments | id, unit_id, description/comment |
| Unit-to-skill slots | unit_skill_data | unit_id and slots such as union_burst, main_skill_1, ex_skill_1 |
| Skill metadata | skill_data | skill_id, names/descriptions, action_N and depend_action_N references |
| Skill actions | skill_action | action_id, action_type, descriptions, raw action values/target fields |
| Level replacements | unit_skill_data_rf | skill_id, rf_skill_id, min_lv, max_lv |
| Guildhouse chirps | room_unit_comments / room_unit_comment | voice_id, time, trigger, unit_id, description/comment |
| Monster description | unit_enemy_data | unit_id, unit_name, prefab_id, comment/description |
| Monster overrides | enemy_comment_override | enemy_id, comment |
| Character/Main/Guild/Special/Anniversary stories | story_detail | story_id, title, requirement_id where present |
| Legacy event story | event_story_detail | story_id, title |
| Newer seven-year event story | seven_story_data | story_id, title |
| Dear/intimacy story | dear_story_detail | story_id, title |
| Luna Tower story | tower_story_detail | story_id, title |
| My Page still links | still | story_id, still_id, my_page_flag, unit_id_1 |

Table existence and columns vary by DB release. Introspect schema and only query a relation after checking table/column availability.

### Story ID namespaces

Current story prefix routing in `src/metadata_catalog.py`:
- 0 — system/other;
- 1 — character story;
- 2 — main story;
- 3 — guild story;
- 4 — special story;
- 5 — event story (checks both `event_story_detail` and `seven_story_data`);
- 6 — Dear/intimacy story;
- 7 — Luna Tower story;
- 9 — anniversary/raid story.

Prefix 5 intentionally checks both legacy and post-seven-year event tables. Do not generalize character-only relations to all story types.

### Unit relationships

The Unit picker is built dynamically from the active Master DB's `unit_data` table, using available names from `unit_name`, `unit_name_jp`, and `kana`. Each choice displays the name(s) and Unit ID. The uploaded sample DB contained 465 `unit_data` rows at the time inspected; this is a snapshot observation, not a permanent roster size.

The Specific Unit (ID) category browses known related source rows:
- `unit_data` and `unit_profile`;
- `unit_comments` and Guildhouse comment tables;
- Unit background rows;
- selected progression/equipment/role tables when direct Unit ID columns exist;
- `voice_group_chara` `unit_id_01`..`unit_id_10` where available;
- skills through `unit_skill_data` slot mappings and the existing skill resolver;
- character story rows through `story_detail.requirement_id` only for story IDs in the character-story prefix (1);
- My Page still records reached from those character stories through `still.story_id` and `my_page_flag=1`.

No static Unit ID catalogue should be introduced. Master DB changes invalidate and rebuild the Unit choices. If an old selected Unit ID is absent in the new DB, do not silently select a different Unit.

---

## Translation export

**src/translation_export.py**:
- detects Hiragana, Katakana, CJK ideographs, compatibility ideographs, supplementary ideographs, and half-width Katakana;
- creates stable entry IDs based on source provenance/content;
- creates translation context from related ID/name-like fields;
- flattens nested metadata search results into source cells with field paths;
- retains an empty translation field for translators.

Master DB export and Unity export are independent:
- Export All Japanese Text / Export Translation Entries operate on Master DB rows.
- Export Indexed Unity Text operates on the local Unity inventory.
- Cross-reference JSON records observations; it is not a translation merge.

### Spreadsheet output formats

The GUI's **Export Category Corpus** action supports three output formats:

- **CSV** (UTF-8 with BOM) for spreadsheet applications that expect a UTF-8 signature when opening Japanese text.
- **TSV** (UTF-8 with BOM) when tabs are preferable as field separators.
- **JSON** remains available as the structured interchange format.

CSV/TSV columns retain the stable `entry_id`, source/target language, source table, record key, record title, field path, exact Japanese `source_text`, and blank `translation`. Nested DB relationship context is preserved in `context_json` as compact Unicode JSON rather than discarded or expanded into ambiguous columns. The table writer consumes an iterable and does not materialize the full corpus. Scalar CSV/TSV columns neutralize ASCII/full-width formula markers (`=`, `+`, `-`, `@`, `＝`, `＋`, `－`, `＠`) and leading control prefixes with an apostrophe while leaving numeric values, `context_json`, caller dictionaries, and JSON output unchanged.

Regression coverage: `tests/test_translation_export_formats.py` checks CSV/TSV round trips, formula/control hardening, Japanese text, embedded delimiters/newlines, context preservation, streaming counts, and rejected delimiters.

---

## Read-only Coneshell V3 CDB Inspection (`src/coneshell_v3.py`)

**src/coneshell_v3.py** provides a strictly read-only, bounded reader for Coneshell V3 containers (`V3_MAGIC = 0x03007ADA`, little-endian header bytes `DA 7A 00 03`; algorithm reference `LukeFZ/LibConeshell` commit `d73320b1183b6e6b7c5535734f0498bbcc7dc0e1` per `THIRD_PARTY_NOTICES.md`). It contains no CDB writer, signer, repacker, SQLite-to-CDB rebuild, `0004.cdb` (`76 4E 6F B8`) parser, or `.sig` verifier, and never routes inputs through `UnityPy`.

### Stage & Fail-Closed Hardening Contract

SQLite staged outputs bind file identity across validation, hashing, and promotion; the validated on-disk bytes must match the decoded digest. The input CDB digest is checked against the initially measured source bytes independently of manifest checks. Temporary backups retain their descriptor through flush and sync before the backup link is replaced. Adapter SQL preserves typeless BLOB affinity and literal `v1_` matching while retaining all 380 adapter table contracts.
- **Lazy optional dependency (`cryptography>=42.0.0`):** `verify_v3_rsa_signature` and `decrypt_v3_aes_gcm` lazy-import `cryptography` via `_load_cryptography_crypto()` so GUI/Unity workflows remain unaffected if `cryptography` is absent, while V3 crypto stages fail cleanly with `missing_dependency`.
- **Independent RSA & AES-GCM verification (`QWEN-G4-03`):** `verify_v3_rsa_signature` enforces an exact **RSA-2048** SubjectPublicKeyInfo key derived from the 472-byte VFS certificate (or first 472 bytes of a 524-byte tally) and rejects any non-2048-bit or invalid key. RSA verification and AES-128-GCM authentication are evaluated independently; missing/invalid RSA blocks output promotion (`outcome="failed"`, exit `1`) unless `skip_signature=True` (`outcome="partial"`, exit `2`).
- **Bounded LZ4 & exact length (`QWEN-G4-03`):** `decode_v3_payload` and `lz4_block_decode_bounded` preflight signed output size, expansion ratio (`<= 64` default), and workspace budget before expanding, and require exact decoded byte length (`len(output) == expected_size`).
- **Bounded read-only SQLite validation (`QWEN-G4-05`):** `validate_obfuscated_sqlite` opens staged SQLite with `?mode=ro&immutable=1`, sets `PRAGMA query_only = ON`, enforces a bounded `set_progress_handler` VM tick ceiling (`max_sqlite_progress_ticks`), runs `PRAGMA quick_check` (requiring exactly `["ok"]`), and bounds schema object count (`max_schema_objects`), aggregate object/table name bytes (`max_schema_name_bytes`), and aggregate SQL bytes (`max_schema_sql_bytes`).
- **Atomic staging & promotion (`QWEN-G4-02`, `QWEN-G4-05`):** Output is staged in the destination directory, SQLite-validated, and SHA-256 hashed from disk (`_hash_staged_file`) before `_atomic_promote()`. `_atomic_promote()` re-verifies staged file identity (`lstat`/`samestat`, size, timestamps) immediately before promotion; when `overwrite=False` and a regular single-link destination SQLite already exists, its SHA-256 is compared against the validated staged file: byte-identical files are reused cleanly (`reused_identical=True`) without clobbering, while differing files fail cleanly at `atomic_output_write`. Otherwise `os.link(..., follow_symlinks=False)` prevents clobbering, and a post-link `unlink()` failure records a non-fatal cleanup warning instead of failing a promoted output. If JSON report persistence fails after valid promotion, `report_write_error` and `stages["report_write"]` preserve the ancillary error without invalidating the promoted SQLite output.
- **Exit codes:** `0` (`complete` — RSA verified + AES-GCM authenticated + SQLite `quick_check=ok` + complete size/MD5/SHA-256 source identity), `1` (`failed`), `2` (`partial` — `--cdb-skip-signature` or incomplete source identity), `3` (`unsupported` — `0004.cdb`, V2, `.sig`, unknown magic).

---

### Shared anchor declarations

`src/cdb_anchor_specs.py` owns the frozen anchor types and uniqueness and optional-column validation. `src/cdb_base_anchors.py` owns the shared Phase C2/C3 tuple. `src/cdb_export_anchors.py` owns Option A, the default registry assembly and export category order. `src/cdb_adapter_anchors.py` builds the 34 Master adapter specs independently from the base, skill anchors and adapter additions. It shares 15 objects with the 39 export specs and supplies distinct definitions for seven more shared names. `src/cdb_anchor_map.py` re-exports the declarations and retains resolution and export. The adapter patch seam remains in `src/cdb_master_adapter.py`.

## Standalone CDB Non-Story Text Extraction (`src/cdb_anchor_map.py`)

**src/cdb_anchor_map.py** locates and exports 38 verified non-Story text tables across 12 categories, plus `unit_data` for optional `unit_name` enrichment, inside obfuscated `v1_<hash>` SQLite databases decoded from Coneshell V3 `0003.cdb` — without Robo Ninon and resilient to `v1_<hash>` salt rotations.

### Anchor Fingerprinting & Twin-Pair Contract
- **Strictly read-only SQLite access:** opens decoded SQLite exclusively via `file:<uri>?mode=ro&immutable=1` with `PRAGMA query_only = ON` and a bounded `set_progress_handler` VM tick ceiling (`ReadLimits.max_sqlite_progress_ticks`).
- **Cryptographic SHA-256 anchors only:** `DEFAULT_ANCHOR_SPECS` stores zero raw Japanese dialogue; single-key `(key_col, text_col)` anchors store 3 deterministic `AnchorDigestPair(key_int, sha256(f"{key_int}|{text_val}"))` pairs, and composite-PK tables (`room_item_detail` and `unit_role_mastery_slot_data`, both `pk_arity=2`) store 3 `CompositeAnchorDigestPair((k1, k2), sha256(f"{k1}|{k2}|{text_val}"))` pairs evaluated across PK column permutations. `value_column_anchors` include `caravan_buddy.unit_id`.
- **Decoupled anchor contracts:** `DEFAULT_ANCHOR_SPECS` contains 39 specs (17 required + 22 optional: 38 text tables across 12 export categories plus `unit_data` enrichment). Option A adds `talent_knight` and `abyss_deep` and expands `caravan`. `_validate_unique_anchor_specs()` checks spec identity. Cross-spec `physical_table_collision` is enforced across active `scoped_specs` (the full 39-spec export or 34-spec derived DB contract by default, and only the selected category scope when `categories=...` is supplied per `149-F5`). Unconfigured requested categories and missing explicit `required_tables` fail closed. `MASTER_ADAPTER_ANCHOR_SPECS` is a separate lean 34-table contract for the derived Master DB; it does not inherit all standalone export specs or their optional flags. Composite primary keys follow canonical `spec.pk_columns` order, including `(slot_level, mastery_id)` for `unit_role_mastery_slot_data` even when physical SQLite PK order differs.
- **Target logical tables & 12 categories:**
  - `homescreen` *(C2)*: `unit_comments` (`id`, `unit_id`, `description`)
  - `guildhouse` *(C2)*: `room_unit_comments` (`id`, `unit_id`, `description`; 4-col composite PK)
  - `skill` *(C2)*: `skill_data` (`skill_id`, `name`, `description`), `skill_action` (`action_id`, `level_up_disp`, `description`)
  - `monster` *(C2)*: `unit_enemy_data` (`unit_id`, `unit_name`, `comment`), `enemy_comment_override` (`enemy_id`, `comment`)
  - `item` *(C3)*: `item_data` (`item_id`, `item_name`, `description`)
  - `equipment` *(C3)*: `equipment_data` (`equipment_id`, `equipment_name`, `description`), `unique_equipment_data` (`equipment_id`, `equipment_name`, `description`)
  - `ex_equipment` *(C3, `optional=True`)*: `ex_equipment_data` (`ex_equipment_id`, `name`, `description`), `ex_equipment_category` (`category`, `category_name`, `category_base`, `outline`)
  - `furniture` *(C3)*: `room_item` (`id`, `name`), `room_item_detail` (`(room_item_id, level)` composite PK, `item_detail`)
  - `caravan` *(C3 / M-04A, `optional=True`)*: `caravan_dish` (`dish_id`, `name`, `new_line_name`, `description`, `effect_description`, `sub_effect_description`), `caravan_buddy`, `caravan_buff_disp`, `caravan_treasure`, `caravan_navi_comment`, `caravan_event_effect`, `caravan_rival_bonus`
  - `profile_ui` *(C3)*: `unit_profile` (`unit_id`, `unit_name` [16-col `0003.cdb` schema without `unit_name_jp`], `catch_copy`, `self_text`, `guild`, `favorite`, `voice`, `race`, `age`, `height`, `weight`, `blood_type`, `birth_month`, `birth_day`), `emblem_data` (`emblem_id`, `emblem_name`), `tips` (`id`, `title`), `quest_data` (`quest_id`, `quest_name`), `quest_area_data` (`area_id`, `area_name`, `area_display_name`), `daily_mission_data` (`daily_mission_id`, `description`)
  - `talent_knight` *(Option A, `optional=True`)*: `talent`, `talent_quest_data`, `talent_quest_battle_effect`, `talent_quest_enemy_parameter`, `knight_mission_data`, `unit_role_type`, `unit_role_mastery_slot_data`
  - `abyss_deep` *(Option A, `optional=True`)*: `abyss_schedule`, `abyss_quest_data`, `abyss_battle_effect`, `abyss_enemy_parameter`, `tdf_battle_effect`
  - `enrichment` (`optional=True`): `unit_data` (`unit_id`, `unit_name`)
- **Category-scoped & optional-table isolation (`149-F5`):** `resolve_cdb_anchor_map(..., categories=...)` restricts probing to requested categories (plus `unit_data` only when a requested table sets `unit_id_column`). Version-gated `optional=True` tables/categories cover `ex_equipment_data`, `ex_equipment_category`, expanded `caravan` tables, `talent_knight`, and `abyss_deep`; missing supported optional tables record `optional_missing` + warnings in `table_statuses`, `category_statuses`, `cdb_text_export_provenance.json`, `format_cdb_export_summary()`, `DatamineSummary.cdb_post_summary`, and `DownloadCompleteDialog` without failing the run. Missing required tables, ambiguous twin/column matches, unconfigured requested categories, or missing explicit `required_tables` fail closed (`outcome="failed"`, `exit_code=1`).
- **Structural + anchor resolution:** filters `v1_*` tables by `col_count >= min_cols` (tolerating future column additions), `INTEGER`/`TEXT` counts, and `pk_arity`, then requires `>= 2` distinct anchor key hits per anchor and bijective column mapping.
- **Twin-pair deduplication:** records all matching `v1_<hash>` twin table names, verifies row counts and mapped content agree, and deterministically selects `sorted(matched)[0]` as canonical so rows are never duplicated. Row-count or mapped-content divergence fails closed with `reason="divergent_twins"` and `status="failed"`.

### Standalone Export & CLI (`--export-cdb-text`)
- `export_cdb_nonstory_texts(...)` accepts either a V3 `.cdb` (decoded via `inspect_cdb_v3` into a cleaned-up temporary directory unless `--cdb-output` is given) or an already-decoded `.sqlite` file.
- Streams non-empty text cells into `<category>.{csv,tsv,json}` using `CDB_EXPORT_TABLE_FIELDS` (`entry_id`, `category`, `source_table`, `obfuscated_table`, `record_key`, `unit_id`, `unit_name`, `field`, `source_text`, `translation`), reusing `spreadsheet_safe_cell` from `src/translation_export.py` for CSV/TSV formula/control-prefix hardening. Composite-PK tables read all PK columns in `_canonical_pk_columns()` order: strictly by `spec.pk_columns` when declared and fully mapped, falling back to SQLite `PRAGMA table_info` `pk` index `1..N` when `spec.pk_columns` is empty (such as `room_unit_comments`). The full PK tuple drives unique deterministic `entry_id`/`record_key` (preserving `<table>:<pk>:<field>` / `<col>=<pk>` for single-PK tables) and `ORDER BY <full_pk_cols> ASC`.
- `resolve_default_cdb_export_dir()` handles implicit default `<output_dir>/cdb_nonstory_export` reruns when `overwrite=False`: if target files or `cdb_text_export_provenance.json` already exist, it writes to a clean `run_YYYYMMDD_HHMMSS` subfolder (with suffix counter if needed), whereas explicit user-chosen occupied directories fail cleanly at `export_write`.
- Atomically writes `cdb_text_export_provenance.json` recording input metadata/hashes, CDB RSA & AES-GCM statuses (`partial` preserved when `--cdb-skip-signature` is used), decoded SQLite SHA-256, resolved twin-pair table names & column hashes, exported row/entry counts, and output file SHA-256s.
- Exposed via `src/cli.py` (`--export-cdb-text`, `--export-dir`, `--export-format`, `--export-categories` supporting all 12 categories or `all`, plus existing `--cdb-*` and `--expected-*` flags), independent of `RuntimeSettings` and never touching `UnityPy` or `src/gui.py`. Regression coverage: `tests/test_cdb_anchor_map.py`.

## Schema-Agnostic Full CDB JP Text Extraction (M-04B)

**`src/cdb_full_extract.py` (`1.0.119`)** adds read-only extraction of Japanese-bearing runtime SQLite `TEXT` cells without requiring anchor specs. The scope contract, exposed through `src/cli.py --export-scope {tier1,tier1_plus_residual,full_jp}`, is:

- `tier1` (default): preserve the curated category export described above.
- `tier1_plus_residual`: keep Tier 1 rows and add residual cells from physical table/column pairs not covered by the selected Tier 1 export across verified twins. The additional files use `unmapped_jp` as their stem.
- `full_jp`: anchor-free extraction across ordinary runtime tables. The files use the `all_jp` stem; this scope cannot be combined with category selection.

CSV, TSV, JSON, or all three formats can be selected. M-04B output rows use `CDB_FULL_EXPORT_FIELDS` (`entry_id`, `scope`, `source_table`, `obfuscated_table`, `twin_status`, `twin_count`, `record_key`, `field`, `declared_type`, `text_sha256`, `source_text`, `translation`). Rows are streamed in bounded batches. Raw input bytes are never rewritten.

The pipeline has four stages. Stage 1 inventories ordinary tables and discovers JP-bearing `TEXT` columns. Where supported, `PRAGMA table_list` distinguishes ordinary, virtual, and shadow tables; virtual and shadow names are excluded and reported in `skipped_virtual_tables` and `skipped_shadow_tables` (older SQLite versions use the `sqlite_master` fallback). Stage 2 forms structural candidate buckets using BLAKE2b-256 cell signatures. Stage 3 compares row multisets within each clique and directly compares canonical primary-key values where available; its global column-permutation search is capped at 24. Candidates are classified as exact twins, divergent peers, ambiguous peers, or singletons. Stage 4 streams canonical rows into the selected export format. Every JP-bearing classification is retained, including divergent, ambiguous, unexpected-name, and singleton tables.

Canonical row comparison uses a bounded external merge-sort, with in-memory chunks limited by both row count and encoded-byte size. This also handles tables whose `rowid` aliases are shadowed by user columns and that have no primary key, without loading the entire table into memory. Export `entry_id` components percent-escape `%` and `:` so the `table:primary-key:column` form is injective; repeated primary-key tokens receive deterministic `#occN` suffixes.

`tier1_plus_residual` and `full_jp` also emit `cdb_jp_coverage.json`. The recursive sanitizer keeps this report free of Japanese text while retaining structural inventory, including skipped shadow tables, classification counts, exported table/column/cell totals, and unique-string tracking. Unique-string tracking is capped at 500,000 values and stores 16-byte SHA-256 prefixes; once saturated, `unique_jp_strings_at_least` reports the tracked lower bound. A separate `unique_jp_strings` file is not produced.

Tier 1, residual/all-JP data files, and coverage are prepared in a unified staging set. Promotion rolls back newly created outputs and restores replaced outputs on failure for both `overwrite=False` and `overwrite=True`; `coverage_report_path` is included in the result only after promotion succeeds. The `MASTER_ADAPTER_ANCHOR_SPECS` used by the derived read-only Master DB remain a separate contract and were unchanged by M-04B (it later reuses the 17 optional Option A specs; see below). Regression coverage: `tests/test_cdb_full_extract.py` and the integrated export cases in `tests/test_cdb_anchor_map.py`.

---

## Derived Read-Only `0003.cdb` SQLite Adapter (`src/cdb_master_adapter.py`)

**src/cdb_master_adapter.py** (zero GUI/Tkinter/UnityPy imports) promotes `official_cdb` (`masterdata_master_0003.cdb`) to a first-class Master DB provider (`149-F7`, `149-F8`) without introducing any CDB writer/repacker or modifying raw game files:
- **Adapter contract and cache invalidation:** The adapter uses `ADAPTER_SCHEMA_VERSION = 3` and computes `adapter_contract_sha256` over the active 380-table `MASTER_ADAPTER_ANCHOR_SPECS`, including ordered PK columns. `cdb_master_provenance.json` records `adapter_schema_version`, `adapter_contract_sha256`, and `derived_db_filename`; `.meta.json` mirrors the adapter schema version and contract fingerprint. `_can_reuse_existing()` requires matching schema version, contract hash, and source digest before reusing outputs. `DatabaseUpdater._needs_update()` validates the same contract metadata in both sidecars before treating the derived database as current, so contract changes invalidate adapter reuse and updater caches.
- **Strictly read-only input handling & SHA-256 immutability:** accepts either a Coneshell V3 `0003.cdb` (decoded into a cleaned temporary file via `inspect_cdb_v3(..., skip_signature=...)`) or an already-decoded `.sqlite`, opens decoded SQLite exclusively via `?mode=ro&immutable=1` + `PRAGMA query_only = ON` + bounded `set_progress_handler`, and preserves byte-identical input SHA-256 digests across every run.
- **Real tables with declared `PRIMARY KEY`s (`149-F8`):** uses `MASTER_ADAPTER_ANCHOR_SPECS` (51 baseline anchored logical tables: 34 adapter-owned tables covering `DatabaseUpdater.validate_database_file()`, `MetadataCatalog`, `AliasCatalog`, `Delta Update`, and `Cysp2Skel`, plus the 17 version-gated `optional=True` `OPTION_A_ANCHOR_SPECS` talent_knight/abyss_deep/caravan tables reused verbatim, excluding `caravan_navi_comment` which keeps the adapter's required spec with `character_id`/`voice_id` anchors; Option A tables materialize only their anchored PK/text/value columns; includes `value_column_anchors` for columns like `unit_data.kana`, `prefab_id`, `motion_type`, `skill_data.action_*`/`depend_action_*`, and `skill_action.action_type`/`action_detail_*`/`action_value_*`), deduplicates obfuscated `v1_<hash>` twin pairs (`sorted(matched)[0]`), and materializes **real** SQLite tables (`CREATE TABLE "<logical_name>" (..., PRIMARY KEY (...))` — zero SQLite `VIEW`s) in a staged temp file validated by `PRAGMA quick_check` and `DatabaseUpdater.validate_database_file()` before atomic promotion to `<output_dir>/master_cdb_derived.db` (configured via `get_master_db_path()`).
- **Honest provenance sidecar (`cdb_master_provenance.json`):** atomically records `provider="official_cdb"`, `adapter_schema_version`, `adapter_contract_sha256`, `derived_db_filename`, `truth_version`, `source_cdb_sha256`, `decoded_sqlite_sha256`, `derived_db_sha256`, distinct `rsa_signature_status` (`"skipped_by_config"` when `skip_signature=True` vs `"verified"`) and `aes_gcm_status` (`"authenticated"` for AES-GCM V3 containers), `resolved_tables`, `optional_missing_tables`, `warnings`, and `built_at_utc`; `.meta.json` records the adapter schema version and contract fingerprint for cache validation.
- **Option A Wave 1:** The registry adds 301 exact-shape projections to the 51 baseline tables. The resolver indexes physical schemas once. Adapter-only optional projections use savepoints covering DDL and rows, and report local failures in `optional_table_issues` alongside `optional_missing_tables`. Required and shared failures remain fatal. Three candidates, `talent_quest_area_data`, `training_quest_data`, and `zodiac_area_setting`, are deferred for mapping review.
- **Option A Wave 2:** The 380-table registry combines 51 baseline, 301 Wave 1, and 28 Wave 2 tables. Typed `StrKeyAnchorDigestPair` and `anchor_digest_str_key` support string primary keys. Monster description joins use the `enemy_parameter.name_jp` to `name` fallback. Five indistinguishable tables remain quarantined.
- **Fail-closed safety & cache isolation (`149-F7`, `149-F8`):** anchor or validation failures never overwrite an existing healthy derived DB, and `src/delta_update.py` guards against unresolved/invalid derived DBs (`master_snapshot_available=False` + visible warning, preserving prior baselines). GUI Settings exposes `("Official Direct CDN (0003.cdb)", "Third-Party Mirror", "Custom URL")` (mapping `"Third-Party Mirror"` back to the preserved `"robo_ninon"` key), surfaces honest badge details (`OK (0003.cdb, partial/GCM)` vs `OK (0003.cdb, RSA/GCM)` vs `OK (Third-Party Mirror)`), and calls `Dataminer.reset_database_cache()` on provider changes. Regression coverage: `tests/test_cdb_master_adapter.py`.

---

## Stage 1 Synonym, Alias & Romaji Catalog (`src/alias_catalog.py`)

**src/alias_catalog.py** + **config/aliases.json** implement three deterministic, stdlib-only resolution layers for English/Romaji/variant/feature search without modifying `src/gui.py` layout:
1. **Layer 1 (dynamic syllabary-to-Romaji index):** `kana_to_romaji` and `normalize_romaji` perform NFKC width normalization, Hiragana and Katakana digraph handling, geminate-consonant and long-vowel normalization, nasal-consonant handling, and Hepburn/Kunrei folding (`ou`/`oo`/`o`, `uu`/`u`, `shi`/`si`, `chi`/`ti`, `tsu`/`tu`, `fu`/`hu`, `ji`/`zi`) over live `unit_data` rows loaded read-only via `load_units_from_mdb` or `load_units_from_sqlite` (supporting both `master.db` and obfuscated `v1_<hash>` decoded `0003.cdb` SQLite). Ambiguous Romaji collisions preserve all surviving `unit_id`s and mark `ambiguous=True`.
2. **Layer 2 (Curated & user-overridable aliases):** packaged defaults (`config/aliases.json`, `schema_version=1`) merged with optional `runtime_state_path("user_aliases.json")` (user-over-packaged precedence, bounded schema, persistent cross-process lock, atomic replacement, read-only fallback with warnings on malformed JSON, and refusal + `.corrupt.*.bak` preservation before mutation). Supports delimiter-bounded composite variant queries (`s.kyouka`, `ny peco`, `summer karyl`, `p.kokkoro`, `6* kokkoro`), longest-phrase-first parsing, and strict short-token/standalone-variant guards (`s`, `ny`, `p.`, `v.`, `o.`, `w.`, `6*` do not expand alone).
3. **Layer 3 (Feature/table/CDN synonyms):** maps `homescreen`/`lobby`/`mypage`, `guildhouse`/`dorm`, `monster`/`boss`/`enemy`, `skill`/`ub`, `event`, `side story`, `subtitle`, etc. to canonical DB tables and CDN prefixes while bridging `src/glossary.py` vocabulary.

### `MetadataCatalog.search()` & CLI Integration
- On the ordinary-category path, `MetadataCatalog.search()` always executes the literal/numeric-ID SQL query first, then appends bounded alias-expanded hits strictly afterward, deduplicated by `(table_name, record_key)`.
- Enforces shared ceilings (`MAX_ALIAS_EXPANSIONS = 4`, `MAX_ALIAS_TABLE_PROBES = 64`, shared `limit` cap up to `max_results=250`) with bound `?` parameters and `LIKE ? ESCAPE '!'` escaping.
- Preserves the `list[MetadataSearchResult]` contract via `MetadataSearchResults` carrying `.alias_resolution` (also stored on `MetadataCatalog.last_alias_resolution`), including on zero-hit searches.
- Read-only CLI inspection helper `--resolve-alias QUERY` (with optional `--alias-db PATH`) runs independently of `RuntimeSettings` and never touches `UnityPy`. Regression coverage: `tests/test_alias_catalog.py`, `tests/test_metadata_catalog.py`.

## M-SKILL-01 Slice 0

The derived adapter maps additional skill actions, dependencies, action values and unit skill links. Sparse action and value fields may be omitted with provenance warnings when no unique match exists. Required unit links and consistent twin content are mandatory. The unused unit columns are recorded per copy and changes to the expected zero census require mapping review. The adapter contract fingerprint invalidates older caches; Wave 1 uses schema version 3.

### Baseline anchor resilience (1.0.136)

The 10071910 seven_navi_comment character_id edit invalidated the original anchor rows. The adapter uses replacement rows shared by 10071800, 10071810 and 10071910. Eleven non-core baseline tables are optional and 16 remain mandatory. Eight story/navigation tables tolerate unavailable secondary value columns with warnings and provenance. Ambiguous mappings and divergent twins still fail closed.
