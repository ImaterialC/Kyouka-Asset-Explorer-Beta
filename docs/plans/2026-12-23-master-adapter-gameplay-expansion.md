# Master DB Adapter Expansion Plan — Resilient Optional Isolation & Verified Gameplay/Glossary/Tower Tables

**Date:** 2026-12-23  
**Status:** Approved for Phased Execution (durable plan in main repository; consolidates verified research in `ImaterialC/A` `0d413257` & `3ec0dddf`)  
**Baseline:** `main` @ `5f1eed060a1473734bfa3652dc39a438e97ff158` (`v1.0.133`, 51 tables in `MASTER_ADAPTER_ANCHOR_SPECS`)  
**Read-only evidence inputs:**
- `masterdata_master_0003.cdb` SHA-256: `cbdde085fc62128fa3e12192463e33b26be936ce9125a7c93d7149131d3ef019`
- Decoded SQLite SHA-256: `71031e77480cc43342b89dd097f58e397a88ec46d71eb2bcce6be35500228edf` (2,024 `v1_*` tables)
- Local reference `master.db` SHA-256: `63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e` (998 tables; offline research reference only — never bundled or required at runtime/CI)

---

## 1. Objectives & Guardrails

1. **Isolate optional-table failures in the Master DB adapter (`ADAPTER_SCHEMA_VERSION = 3`):**
   - Keep existing strict defaults intact for required tables, standalone `cdb_anchor_map` / `cdb_full_extract` callers, and strict snapshot acceptance.
   - Add an explicit adapter-only policy for newly added optional domain specs: resolve in a single schema scan, record structured per-spec outcomes (`optional_table_issues` alongside `optional_missing_tables` in `cdb_master_provenance.json`), and wrap each optional projection (including DDL) in a SQLite savepoint so local absence, ambiguity, divergent twins, or field mismatch omits only that affected projection with a sanitized reason code instead of aborting the entire `master_cdb_derived.db` build.
   - Abort and preserve the last healthy DB + sidecars on shared corruption, cancellation, required-table failure, unexpected exceptions, or publication errors.
   - Bump `ADAPTER_SCHEMA_VERSION` to `3` and include effective per-spec policy in `compute_adapter_contract_sha256` so 51-table caches invalidate and rebuild cleanly.
2. **Modular flat anchor layout:**
   - Keep `src/cdb_adapter_anchors.py` as deterministic composition over domain anchor modules (e.g., `src/cdb_enemy_anchors.py`, `src/cdb_labyrinth_anchors.py`, `src/cdb_travel_anchors.py`, `src/cdb_mission_anchors.py`, `src/cdb_battle_anchors.py`, `src/cdb_lore_tower_anchors.py`), importing only from `src/cdb_anchor_specs.py`.
   - Keep `DEFAULT_ANCHOR_SPECS`, `src/cdb_export_anchors.py`, and `src/cdb_full_extract.py` unchanged.
   - Enforce strict zero-JP source/test/report hygiene across all new modules, tests, warnings, and provenance files.
3. **Quarantined / deferred items (do NOT register without independent evidence):**
   - `labyrinth_relic_mark_series` (4 physical tables match identically with `invasion_relic_mark_series`; retain as negative ambiguity test fixture only).
   - `skip_monster_data` (7,424 rows; distinct from `abyss_quest_data` 90 rows).
   - `srt_action` (non-integer string PK; requires separate typed-key design).
   - Alternate-shape tables such as `gacha_data` (reference `40/23/17` vs physical `42/25/17`) require per-field verification in a later phase.

---

## 2. Phased Delivery Sequence

### PR 1 (`v1.0.134`) — Optional-Table Isolation Policy + First Priority Batch (51 -> 68 Tables)
Combine the adapter-only optional-isolation foundation with the first 17 verified text tables so PR 1 delivers immediate value to Kyouka and downstream Mimi:
- **Foundation:** Adapter-only optional isolation (`src/cdb_anchor_map.py`, `src/cdb_master_adapter.py`), `ADAPTER_SCHEMA_VERSION = 3`, `optional_table_issues` provenance, savepoint-per-projection, and legacy `master_db_translation.py` alias for `enemy_parameter.name_jp` when `name` is absent.
- **Enemy / Boss (2):**
  - `enemy_parameter` (`enemy_id`, `name_jp`; 25,576 rows)
  - `enemy_m_parts` (`enemy_id`, `name`; 1,267 rows)
- **Dawn Labyrinth (12):**
  - `labyrinth_enemy_parameter` (`enemy_id`, `name`)
  - `labyrinth_quest_data_display` (`quest_id`, `quest_name`)
  - `labyrinth_ex_quest_data_display` (`quest_id`, `quest_name`)
  - `labyrinth_mission` (`mission_id`, `description`)
  - `labyrinth_relic` (`relic_id`, `name, description, effect_description`)
  - `labyrinth_relic_mark_effect` (`relic_mark_id, trigger_count`, `description`)
  - `labyrinth_difficulty_effect` (`id`, `effect_name, description`)
  - `labyrinth_enhance_information` (`information_id`, `title, description`)
  - `labyrinth_event` (`event_id`, `event_text`)
  - `labyrinth_event_choice` (`choice_id`, `description, unit_comment`)
  - `labyrinth_summon_unit` (`item_id`, `name, description`)
  - `labyrinth_skill_action_replace` (`action_id`, `description`)
- **In-Game Glossary & Luna Tower (3):**
  - `glossary_detail` (`glossary_id`, `title, description`; 81 rows)
  - `tower_enemy_parameter` (`enemy_id`, `name`; 4,717 rows)
  - `tower_story_data` (`story_group_id`, `title`; 30 rows)
- **Catalog & Docs:** Expose new text groups in `src/metadata_catalog.py` (only when tables exist), update `docs/ledger/MASTER_DB.md`, and sync `src/__init__.py`, `README.md`, `LEDGER.md` to `1.0.134`.

### PR 2 (`v1.0.135`) — Dungeon, Travel, Missions/BattlePass, Battle Stadium V2 & Clan Battle (68 -> 86 Tables)
- **Dungeon (1):** `dungeon_area` (`dungeon_area_id`, `dungeon_name, description`; include `dungeon_area_data` decoy rejection test).
- **Adventure / Travel (4):** `travel_area_data`, `travel_quest_data`, `travel_ex_event_data`, `travel_top_event_drama` (`command_id`, `param_01, param_02`).
- **Missions / BattlePass (9):** `bsm_mission`, `battlepass_mission`, `battlepass_limited_mission`, `limited_mission_detail`, `limited_mission_group` (both `notification` keys required), `limited_mission_category` (omit `unknown_14`), `limited_mission_step`, `limited_mission_label_setting`, `limited_mission_move_view`.
- **Battle Stadium V2 / Dome (3):** `dome_battle_effect`, `dome_mission_data`, `dome_quest_challenge_data`.
- **Clan Battle (1):** `clan_battle_period` (`period, clan_battle_id`, `period_detail, period_detail_s`).

### PR 3+ — Remaining Verified Domains & Optional Support Projections
- Additional verified `READY` text domains from the 322-table audit (`hatsune_*`, `shiori_*`, `gacha_data` after alt-shape field verification, `gift_message`, `login_bonus_message_data`, `character_love_rankup_text`, etc.).
- Optional numeric/relational support projections (`dome_*`, `tdf_*`, `clan_battle_*` support tables) if needed by downstream consumers.

---

## 3. Verification Gates (Per PR)

1. Real-program rebuild from read-only `D:\CDN\a\masterdata_master_0003.cdb` into an isolated temp directory: confirm exact table count (`68` in PR 1), empty `optional_missing_tables` / `optional_table_issues` under strict acceptance, unchanged input SHA-256, exact parity on all original 51 tables, and `DatabaseUpdater` cache invalidation from `51 -> 68` tables.
2. Focused regression tests (`test_cdb_anchor_map.py`, `test_cdb_master_adapter.py`, `test_db_updater.py`, `test_delta_update.py`, `test_master_db_translation.py`, `test_metadata_catalog.py`), including optional-table failure isolation (simulated ambiguity/divergent twin omits only the failing optional table while keeping the other 67 intact) and zero-JP source scan.
3. Full hosted Windows + Ubuntu CI green on the exact PR head before merge.
