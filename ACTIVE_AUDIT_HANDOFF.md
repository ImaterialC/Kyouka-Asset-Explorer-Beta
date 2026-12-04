# Active Maintainer Handoff

**Last source verification:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
**Verified code baseline:** application **1.0.76**, commit `9e6b07dddcd58527043f98237669414ac8de100a`  
**Proposed PR #120:** Guildhouse source-role clarification, real Story sample acceptance, Story-specific Parser Lab reporting, Windows Delta lock initialization hardening, and roadmap/status synchronization; patch release to application version **1.0.77**. Re-check exact-head CI and live main before merge.

## Current repository state

- Default branch: `main`; verified code baseline: `9e6b07dddcd58527043f98237669414ac8de100a` (application 1.0.76). User-uploaded Story raw samples were added to this main snapshot.
- PR #119 is merged. It records KDB-02's bounded manifest scan and updates the 1.0.76 documentation/version homes; it contains no application-code change.
- No other open pull requests were present on main immediately before PR #120 was created.
- Main quality workflow [47219395870](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47219395870) passed on the verified main commit.
- Repository backup workflow [47219396027](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47219396027) succeeded.
- The connected GitHub account has repository admin/push permissions; work is performed on a branch and proposed through a PR, not by direct edits to `main`.
- **Current open PR:** [#120](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/120), candidate application 1.0.77. It contains the Story sample acceptance, the Windows lock initialization follow-up, and current handoff/status updates.

## Product identity — non-negotiable

Kyouka is the **original-source datamining stage** for Princess Connect! Re:Dive JP. Its job is to discover exact CDN resources, selectively acquire the original raw bytes, inspect them, index them, and preserve evidence/provenance for downstream translation and asset-swap work.

**Do not replace CDN source mining with a database-only shortcut.** Master DB tables, SQL exports, spreadsheets, public mirrors, filename matches, and ID correlations are supporting evidence; they are not substitutes for finding, downloading, verifying, and inspecting the original CDN resource. A filename/ID hit is a candidate, not proof of semantic ownership. Do not blanket-download the CDN.

Kyouka owns discovery, raw acquisition, inspection, indexing, supported parsing/conversion, and provenance. Story editing belongs to [Misora-Editor](https://github.com/ImaterialC/Misora-Editor). Downstream translation/runtime and asset-swap application belongs to [PriconneRe-TL](https://github.com/ImaterialC/PriconneRe-TL). CAT, generic asset editing/repacking, Apply/Replace, and game deployment are not Kyouka features.

## Verified integrity fixes

- **KDB-01 — fixed by PR #117 (application 1.0.74).** Complete Delta state transactions are serialized across processes using platform-native file locks; state replacement uses unique atomic temporary files. Exact-head and post-merge Windows/Ubuntu CI each passed 457 tests (one skipped per platform). Main regression includes Windows-spawn multiprocessing.
- **KDB-03 — fixed by PR #118 (application 1.0.75).** Content-profile summaries are keyed by manifest field-2 MD5, or exact local SHA-256 when that digest is unavailable. Local integrity is checked before/after inspection and before a newly downloaded raw bundle may be discarded based on its content profile. Stale classifications are refreshed. Exact-head CI passed 464 tests on Windows and Ubuntu; post-merge main CI [47218088742](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47218088742) passed 464 tests on both platforms.
- **KDB-02 — conditional, do not change identity rules yet.** The available pinned manifest scan covered 49 manifests and 113,428 rows with zero case-insensitive path-collision groups. This is negative evidence for that snapshot only, not proof that all future/platform manifests are collision-free. Keep the current identity behavior until a real, pinned collision example and migration analysis justify a change. See [the KDB audit](docs/audits/DELTA_STATE_AND_CDN_IDENTITY_AUDIT_2026-12-04.md).

## Active work gates

### Issue #96 — source-aware Master DB → CDN datamining map

The code already supports typed DB-ID filename candidates, scoped Story manifest discovery, local Unity object/text inventory, and provenance-aware DB↔Unity comparison. It does **not** provide remote CDN object-payload search, and a filename match is not proof of content ownership.

Continue with these evidence classes kept distinct: Master DB text; direct CDN content resource; supporting audio/visual asset; candidate only; unresolved. Preserve DB table/key/field, TruthVersion/platform, manifest, exact original CDN path, pool token, expected size, manifest content MD5, local size/MD5/SHA-256, and inspected Unity object/field/Path ID when available.

Known boundaries:
- Homescreen `unit_comments` and Guildhouse `room_unit_comments` are Master DB text in the inspected snapshot; `vo_cmn_*` and `vo_room_*` are supporting voice resources.
- Skill/action descriptions are Master DB text; the `icon_skill_*` manifest relation is a supporting icon, not the description source.
- Story `story_id` candidates are scoped to `storydata2_assetmanifest`; acquired bytes and internal TextAsset evidence are still required.
- No direct CDN text source for Monster descriptions is established. Do not invent one from similar numeric IDs.

Three raw Story files are now committed at the repository root by the user's upload: `1001012.unity3d`, `1209003.unity3d`, and `1236001.unity3d`. PR #120 adds real-file acceptance coverage for these exact files. Integrated Parser Validation Lab + UnityPy 1.25.4 + AssetInventory acceptance passed on Windows and Ubuntu in workflow [47233313231](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47233313231): 466 tests passed per platform, one skipped each. All three bundles matched pinned Story-manifest size/field-2 MD5/pool token, exposed one SerializedFile/four Unity objects/one target TextAsset, produced parsed Story command streams and indexed SQLite metadata, and retained identical raw SHA-256 before and after inspection. The exact Path IDs and payload/command counts are in `RESEARCH_NOTES.md` Section 13. The earlier Library `storydata_5222005.unity3d` remains a distinct historical sample and is not the repository's third file. Do not overgeneralize beyond these three inputs or assume 1236001 has a DB semantic match. PR #120 also hardens the Windows Delta lock initialization race found by this full suite. Exact-head Windows/Ubuntu CI [47233755642](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47233755642) passed 466 tests on each platform (one skipped each).

### Issue #100 — Coneshell V3/CDB Phase B gate

CDB reader status in Kyouka Beta remains **NOT IMPLEMENTED**. The research-only candidate is isolated in [Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8), which remains open and unmerged at last verification. Synthetic CI is not real-file reproduction.

Required before any Phase C proposal: independent certificate/PEM golden vector; independent replay of the exact Windows TruthVersion 10071800 `0003.cdb` with separate RSA, AES-GCM, SQLite, and input/output hash results; full schema and row-multiset reconciliation across all relevant SQLite tables and SQL exports; independent security review. `0004.cdb` and its detached `.sig` remain opaque. No CDB dependency, parser, writer, signer, repacker, or runtime asset-swap path may be added to Beta before Issue #100 gates and explicit Phase C authorization pass.

## Execution order

1. **M0 — baseline/documentation sync:** refresh current version, merged PR state, CI state, and handoff. This is the purpose of the current documentation PR.
2. **M1 — data-integrity blockers:** complete. KDB-01 and KDB-03 are merged and verified. KDB-02 remains conditional.
3. **M2 — real Story Parser Lab acceptance:** next concrete acceptance run, blocked only by access to the exact three raw samples. Run the integrated CLI/lab and inventory on those exact bytes; record UnityPy version, manifest identity, SHA-256/MD5, object names, Path IDs, payload sizes, parser outcomes, and exact DB comparisons. Never mutate or commit game binaries.
4. **M3 — source-aware DB→CDN map:** continue Issue #96 using actual source roles and provenance. Resolve broader Story variants/TruthVersions, then supporting-resource families, and leave unresolved families explicitly unresolved.
5. **M4 — CDB research gate:** continue Issue #100 independently. Keep all CDB work read-only and outside Beta until every Phase B gate passes and Phase C is explicitly authorized.
6. **M5 — downstream-ready provenance handoff:** after M2/M3 evidence, produce stable compact source records/reports and exact raw-resource handoff; no automatic writes into downstream projects.
7. **M6 — measured usability/performance:** only after source model and evidence are stable. Profile actual workloads before redesigning UI or optimizing. Do not make an unproven search/GUI feature the new project objective.

## Working rules for the next AI

- Re-read `AGENTS.md`, this file, `IMPLEMENTATION_STATUS.md`, `ROADMAP.md`, Issue #96, and `CDB_PHASE_B_STATUS.md` before proposing changes.
- Verify current `main`, open PRs/issues, app version, and exact-head CI at the start of each task. This file is a handoff, not permanent authority.
- Prefer one focused PR per independently testable code change. Do not repeat already-merged KDB-01/KDB-03 work.
- Use exact manifest path + TruthVersion/platform + expected size + content MD5 + downloaded hashes. Keep the CDN pool token separate from the content MD5.
- A failed CDN/DNS request is an access limitation, not proof the resource does not exist.
- Keep raw game resources immutable; parser/converter outputs are derivatives.
- Do not commit raw game binaries, extracted payload dumps, or private game material. Store hashes, bounded reports, and reproducible evidence only.
- Never claim broad family support from one sample; label evidence scope and unresolved cases.
