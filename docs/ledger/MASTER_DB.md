# Master DB Lifecycle and Schema

## Master DB validation, schema, and source relationships

### Database lifecycle

**src/db_updater.py** downloads the deobfuscated Master DB from the selected provider (`DatabaseUpdater.for_settings` supports Robo Ninon by default or a custom direct HTTPS URL). Before activation, it validates:
- SQLite 3 file header and minimum plausible file size;
- `PRAGMA quick_check`;
- minimum expected full-database table count;
- required columns for `unit_data` and `unit_enemy_data`;
- core metadata table coverage through `validate_metadata_connection`.

The updater keeps local metadata/backup information and installs a validated database atomically. Cached read-only SQLite handles are closed before replacing `master.db` so Windows replacement succeeds cleanly. It may adopt an existing or bundled versioned database candidate where appropriate. A failed validation must not replace the current working DB. When no local Master DB is installed, dependent Metadata controls in the GUI are disabled while CDN, manifest, local conversion, and local Unity inventory functions remain available.

**Active database integrity:** When the metadata sidecar contains a SHA-256 digest, `DatabaseUpdater._needs_update()` verifies the active database bytes against it before accepting the local DB as current. Malformed digests, read errors, or mismatches require refresh; legacy sidecars without a digest remain compatible.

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
- searches categories and returns `MetadataSearchResult` objects with source table, record key, title, preview, full values, and derived annotations;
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
