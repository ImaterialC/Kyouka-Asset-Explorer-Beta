# Active Maintainer Handoff

**Last verified main:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta

## Current main baseline

- **Main:** `a2f71004209e042cfdeeda592815e4cda7c04284`
- **Application version:** 1.0.72.
- **Latest merged PR:** [#115 — Port Delta state concurrency findings and retain Qwen2 CDB gate](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/115), merged on 2026-12-04 as `a2f71004209e042cfdeeda592815e4cda7c04284`.
- **PR #115 exact-head CI:** [workflow 47211257687](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47211257687) passed on Windows and Ubuntu.
- **PR #114 exact-head CI:** [workflow 47210332764](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47210332764) passed on Windows and Ubuntu.
- **PR #113 exact-head CI:** workflows [47206670889](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47206670889) and [47206659089](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47206659089) passed **456 tests on Windows and 456 on Ubuntu**.
- **Open PRs:** none. PR #111 and PR #104 are closed as superseded; their still-valid findings/evidence are retained in the current-main audit and CDB status documents. KDB-01 is not fixed yet; see the immediate next steps.
- **Canonical datamining map issue:** [#96](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/96), open. It tracks Story ID scopes, schema-v6 inventory, and real sample evidence.
- **CDB reader validation gate:** [#100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100), open. It remains a separate read-only security/reproduction gate. No CDB reader is integrated in Kyouka Beta.

This snapshot is a recovery aid, not permanent authority. Recheck live main, open PRs, issues, and exact-head CI before continuing.

## Product identity — do not lose this context

Kyouka is the **datamining stage** in a larger Princess Connect! Re:Dive translation workflow:

1. The game updates and CDN manifests/resources change.
2. The user uses Kyouka to discover new/changed resources, inspect candidates, preview the exact target set, and selectively download assets.
3. Kyouka preserves the original raw files. Text stays raw by default; supported parsers may additionally produce text/JSON. Other asset types may be converted through supported converters. Parser/converter outputs are derivatives; raw data remains intact.
4. For the current Story path, Kyouka datamines storydata. The user then uses [Misora-Editor](https://github.com/ImaterialC/Misora-Editor), the separate Story-only editor, to inspect/edit Story content.
5. Prepared assets are integrated into [PriconneRe-TL](https://github.com/ImaterialC/PriconneRe-TL), the downstream translator/runtime project using BepInEx and XUnity.AutoTranslator. The user's asset-swap plugin operates at this downstream stage.
6. CAT/translation automation, Story editing, asset-swap application, and game deployment are not Kyouka features.

Kyouka owns discovery, datamining, raw acquisition, inspection, indexing, parsing where supported, conversion where supported, and evidence/provenance. It does not own CAT, Story editing, generic asset editing/repacking, Apply/Replace, or in-game deployment.

## Latest merged PRs — current audit status and Story byte restoration

- PR #115 is merged as 1.0.72. It ports KDB-01/KDB-02 into a current-main audit, adds the Qwen2 source/security audit route to the CDB status page, and closes the stale PRs #111 and #104 as superseded. Exact-head CI run [47211257687](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47211257687) passed on Windows and Ubuntu. KDB-01 remains an open implementation follow-up; the report does not claim it is fixed.
- PR #114 is merged as 1.0.71 and records KDB-03: stale same-size local Unity bundles and a content-index cache key that omits manifest MD5 can preserve a stale classification. Exact-head CI run [47210332764](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47210332764) passed on Windows and Ubuntu. This was a documentation-only audit; it does not fix KDB-03.
- PR #113 remains the latest application behavior fix. It restores UnityPy Story TextAsset string payloads to original bytes using UTF-8 with `surrogateescape` before Story parsing. Exact-head Windows/Ubuntu CI passed 456 tests on each platform.
- Three supplied Story samples and their provenance limits remain documented in `RESEARCH_NOTES.md` Section 13. Do not conflate the manifest-listed `1001012(1).unity3d` with the separate `1001012.unity3d` Library file.
- The automated regression simulates UnityPy's upstream string contract; the integrated Parser Validation Lab should still be run with the pinned UnityPy dependency against the exact samples.
- Do not commit raw game files or decoded payloads. Retain hashes, compact outcomes, and pinned manifest/source evidence.

## Immediate next steps

1. Review [KDB-01/KDB-02](docs/audits/DELTA_STATE_AND_CDN_IDENTITY_AUDIT_2026-12-04.md): plan a focused cross-process Delta state transaction fix and multiprocessing regression tests; keep case-collision claims conditional pending a pinned live manifest.
2. Review [KDB-03](docs/audits/CDN_CONTENT_INDEX_CACHE_AUDIT_2026-12-04.md): reproduce the same path/pool token/size with changed manifest MD5 using a synthetic regression, then seek a pinned real CDN example before claiming production occurrence.
3. Implement KDB-01 in a focused code PR: cross-process lock around complete Delta state read/modify/write transactions, unique atomic temp files, and multiprocessing regression tests on Windows and Ubuntu. Recheck exact current main and next patch version first.
4. Run the integrated Kyouka Parser Validation Lab / UnityPy inventory path against the exact three Story samples in an environment with the pinned UnityPy dependency. Confirm object names, Path IDs, raw payload byte counts, manifest identity, and hashes via the application.
5. Continue Issue #96 by checking broader Story IDs, command variants, and TruthVersions. Treat each exact sample as its own evidence; do not extrapolate to all Story assets.
6. Keep Issue #100 as the mandatory read-only CDB reader/security reproduction gate. Read [CDB_PHASE_B_STATUS.md](CDB_PHASE_B_STATUS.md) and the linked full synthesis; do not add CDB integration before all independent Phase B gates pass.
7. Preserve the product boundary: Kyouka handles discovery/acquisition/inspection/indexing/provenance; Misora handles Story editing; PriconneRe-TL handles downstream integration/runtime. Do not add CAT, generic editing/repacking, asset swap, or game deployment to Kyouka.

## Evidence boundaries to preserve

- Homescreen/Guildhouse dialogue and Skill descriptions/actions are Master DB text in current research; voice/icon CDN files are supporting resources only.
- skill_data.icon_type yields a manifest-scoped icon_skill_<icon_type> candidate in icon2_assetmanifest. This is a supporting icon relation, not skill text.
- Story story_id candidates are scoped to storydata2_assetmanifest; this narrows filename discovery but does not prove content. The downloaded bundle must still be inspected. Kyouka's Story datamining path must not be conflated with Misora editing.
- Monster descriptions have no established direct CDN text mapping.
- The CDB reader is not implemented. A hardened research-only V3 candidate in Kyouka-Reference PR #8 passed synthetic Windows/Ubuntu CI, but the Qwen Windows 10071800 0003 identity remains researcher-reported until the actual CDB+tally replay is independently reproduced. The independent certificate vector, full SQL export reconciliation, and separate exact-head review remain open. 0004 and .sig remain opaque. See CDB_PHASE_B_STATUS.md.
- Unity inventory provenance semantics: CDN pool token, manifest field-2 content MD5, and actual local file MD5/SHA-256 are separate values. Never label the pool token as the byte-level digest.

## Restart procedure

1. Read AGENTS.md, then AI_INDEX.md.
2. Read PROJECT_BRIEF.md to understand Kyouka/Misora/PriconneRe-TL responsibilities.
3. Read the relevant capability row in IMPLEMENTATION_STATUS.md.
4. Open only the relevant subsystem file linked from LEDGER.md.
5. For Master DB CDB/Coneshell work, read root-level CDB_PHASE_B_STATUS.md first, then only the relevant research synthesis section and matching issue. Other reverse-engineering work should read only its relevant RESEARCH_NOTES.md section.
6. Verify live main, open PRs, and exact-head CI before acting.

Do not load the full technical ledger or historical archive by default. Use docs/history/ENGINEERING_HISTORY.md only for a specific historical regression or design decision.

## Version and merge discipline

Every merged PR, including documentation-only PRs, increments the 1.0.x patch version exactly once. Recalculate from live main before promotion, update src/__init__.py, README.md, and LEDGER.md in the same PR, and never merge a stale branch. Never edit main directly.
