# Master DB Adapter Expansion Plan — Option A (Data-Driven Bulk Exact-Shape Expansion)

**Date:** 2026-12-24 (supersedes 2026-12-23 17-table staged plan)  
**Status:** Owner-Approved for Direct Execution (Option A — no multi-PR trickle)  
**Baseline:** `main` @ `8ee2aefb21350aca816ed9db1234cc963f15add6` (`v1.0.133`, 51 tables in `MASTER_ADAPTER_ANCHOR_SPECS`)  
**Read-only evidence inputs (local only — never bundled or required at runtime/CI):**
- `masterdata_master_0003.cdb` SHA-256: `cbdde085fc62128fa3e12192463e33b26be936ce9125a7c93d7149131d3ef019`
- Decoded SQLite SHA-256: `71031e77480cc43342b89dd097f58e397a88ec46d71eb2bcce6be35500228edf` (2,024 `v1_*` tables)
- Reference `master.db` SHA-256: `63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e` (998 tables)
- Local audited mapping reports: `full_jp_mapping.json` / `full_jp_mapping_report.md` and `reaudit_verified.json` / `reaudit_verified_report.md`
- Prior research references in `ImaterialC/A`: `Kyouka-Asset-Explorer-Beta/Plans/2026-12-23-master-adapter-gameplay-expansion.md` (`0d413257`) & `2026-12-23-master-adapter-verified-expansion.md` (`3ec0dddf`)

---

## 1. Strategic Shift (Why Option A)

Expanding `MASTER_ADAPTER_ANCHOR_SPECS` 15–20 hand-coded tables at a time across 15+ PRs creates unnecessary boilerplate and review overhead once optional-table isolation is in place. Under **Option A**, expansion is consolidated into **two clean waves**:

- **Wave 1 (`v1.0.134`, Immediate PR):** Ship the resilience/performance foundation + **all verified exact-shape `READY` tables (~280–304 tables beyond the 51 baseline)** in one data-driven zero-JP registry.
- **Wave 2 (`v1.0.135`, Follow-up PR):** Handle the small quarantined/special-case cohort (~12–30 tables: `enemy_parameter` `READY_DRIFT`, `gacha_data` and other alt-shape tables, `srt_action` non-integer PK, and any table auto-deferred by Wave 1's strict parity verifier).

---

## 2. Wave 1 Scope (`v1.0.134`) — Foundation + Full Exact-Shape Bulk Registry

### A. Adapter-Only Optional-Table Isolation (`ADAPTER_SCHEMA_VERSION = 3`)
- Preserve existing strict defaults for required tables, the existing 51-table contracts, standalone `cdb_anchor_map` callers, and `cdb_full_extract.py` (do **not** alter `DEFAULT_ANCHOR_SPECS` or `src/cdb_export_anchors.py`).
- Add an explicit adapter-only isolation policy for newly added optional specs:
  - Record structured per-spec outcomes (`optional_table_issues` alongside `optional_missing_tables`) in `cdb_master_provenance.json` with sanitized, zero-JP reason codes.
  - Wrap each optional projection (including DDL) in a SQLite `SAVEPOINT` so local absence, ambiguity, divergent twins, or column mismatch discards only that affected optional projection instead of aborting the entire `master_cdb_derived.db` rebuild.
  - Abort and preserve the last healthy DB + sidecars on shared corruption, cancellation, required-table failure, unexpected exceptions, or publication errors.
  - Bump `ADAPTER_SCHEMA_VERSION` from `2` to `3` and include effective per-spec policy in `compute_adapter_contract_sha256` so 51-table caches invalidate and rebuild cleanly.

### B. Single-Pass Schema-Shape Indexing (Cold Rebuild Performance)
- Because `v1.0.133` (51 tables) takes ~39.4s on a cold rebuild, index physical `v1_*` table schemas and candidate shapes **once per rebuild** in `cdb_anchor_map` / `cdb_master_adapter`, reuse bounded key lookups, and avoid repeated full-schema scans across 300+ specs.
- Benchmark cold rebuild time and warm cache reuse on real `0003.cdb` (`51` baseline vs. Wave 1 expanded count).

### C. Data-Driven Zero-JP Exact-Shape Registry (~280–304 Verified Tables)
- Store bulk exact-shape anchor definitions in a compact, deterministic, zero-JP data structure (e.g., packaged JSON data file or compact data module loaded by `src/cdb_adapter_anchors.py` into `TableAnchorSpec` instances) rather than thousands of lines of hand-written boilerplate.
- **Automated strict admission gate (zero guesswork):**
  - Start from the audited exact-shape `READY` cohort outside the existing 51 tables (`304` exact-shape candidates in `full_jp_mapping.json`).
  - Verify against the pinned read-only `0003.cdb` (`cbdde085...`) and reference `master.db` (`63e814c8...`) that for every admitted table:
    1. Logical resolution is globally unique across all 2,024 `v1_*` tables (no physical-table collision with the 51 baseline or any sibling spec).
    2. All declared PK columns (including composite PK order) and **all** declared text columns match 100% across both twins and against reference `master.db`.
  - Any candidate that fails full-row / multi-column / composite-key parity or shows ambiguity is **automatically excluded from Wave 1** and recorded in the execution report for Wave 2—never weakened or forced in.
- **Explicitly quarantined from Wave 1 (Wave 2 cohort):**
  - `enemy_parameter` (`READY_DRIFT` — `name_jp` vs legacy `name` alias)
  - 11 alternate-shape tables (including `gacha_data` `42/25/17` vs `40/23/17`, `labyrinth_summon_unit`)
  - 4 `AMBIGUOUS` tables (including `labyrinth_relic_mark_series`)
  - 6 `NO_UNIQUE_ANCHOR_FOUND` tables
  - 7 `ABSENT` tables
  - 1 `NON_INTEGER_PK` table (`srt_action`)
- **Zero-JP hygiene:** Zero raw Japanese text in any source file, data registry, test, warning, provenance file, or doc (only identifiers, column shapes, integer keys/counts, and SHA-256 digests). Extend zero-JP scans to cover every new source/data file.

### D. Downstream / Catalog Compatibility & Docs
- Keep all existing 51 tables byte/row-parity identical for Kyouka (`MetadataCatalog`, `AliasCatalog`, `Delta Update`, `Cysp2Skel`) and downstream Mimi.
- Update `docs/ledger/MASTER_DB.md`, `IMPLEMENTATION_STATUS.md`, `src/__init__.py`, `README.md`, and `LEDGER.md` to `1.0.134`.

---

## 3. Wave 2 Scope (`v1.0.135`) — Special-Case & Quarantined Tables

- `enemy_parameter` (`name_jp` projection + legacy `master_db_translation.py` `name` alias).
- Per-field verified alternate-shape tables (`gacha_data`, `labyrinth_summon_unit`, etc.).
- Typed string-key anchor support for `srt_action` (`NON_INTEGER_PK`).
- Any multi-column or composite-key tables deferred by Wave 1's automated parity gate.

---

## 4. Verification Gates (Wave 1)

1. **Real-program rebuild (`D:\CDN\a\masterdata_master_0003.cdb` in isolated temp dir):**
   - Exact admitted table count materialized (`51 + N`), `optional_missing_tables == []`, `optional_table_issues == []`, unchanged input SHA-256 (`cbdde085...`).
   - Exact parity on all 51 legacy tables vs. `v1.0.133`.
   - `DatabaseUpdater` cache invalidation cleanly rebuilds `51 -> 51 + N` tables.
   - Cold rebuild timing & warm reuse timing recorded.
2. **Isolation & hygiene verification:**
   - Simulated optional-table failure (ambiguity / divergent twin / mismatch) omits only that failing optional table while keeping all other tables intact and recording sanitized `optional_table_issues`.
   - Zero-JP source & data registry scan passes (`0` hits).
3. **CI / Merge gate:** `compileall`, `ruff` (0 added findings), `git diff --check`, focused + full regression suite, and exact-head hosted `Validate (windows-latest)` + `Validate (ubuntu-latest)` PASS.
