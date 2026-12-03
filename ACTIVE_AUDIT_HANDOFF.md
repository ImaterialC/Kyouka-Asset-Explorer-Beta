# Active Maintainer Handoff

**Last verified main:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta

## Current main baseline

- **Main:** 7306c37f990087d761cdc1d26c08eb1842c3c4b3
- **Application version:** 1.0.68
- **Latest merged PR:** [#110 — Surface current CDB Phase B status to AI agents](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/110), merged as `7306c37f990087d761cdc1d26c08eb1842c3c4b3`.
- **Latest application-behavior PR:** [#108 — Scope Story ID CDN candidates to the Story manifest](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/108), release 1.0.66.
- **PR #109 post-merge quality CI:** [workflow 47191743846](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47191743846) passed on Windows and Ubuntu.
- **Previous documentation release:** [#107](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/107), release 1.0.65.
- **Previous provenance release:** [#106](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/106), release 1.0.64.
- **PR #108 exact-head CI:** workflow [47190103612](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47190103612) passed Windows and Ubuntu with **450 unit tests per platform**. Push workflow [47189933974](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47189933974) also passed both platforms.
- **Post-merge validation:** main quality workflow [47190424709](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47190424709) passed Windows and Ubuntu with **450 tests per platform**; repository backup workflow [47190424302](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47190424302) passed.
- **Canonical datamining map issue:** [#96](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/96), open. It tracks the schema-v5 provenance improvement and Story manifest scoping.
- **CDB reader validation gate:** [#100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100), open. It remains a read-only parser/security reproduction gate; start with [CDB_PHASE_B_STATUS.md](CDB_PHASE_B_STATUS.md) for the current candidate and blockers.
- **Completed Master DB update race issue:** [#99](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/99), closed.
- **Duplicate issue:** #97 closed as duplicate of #96.
- **Superseded Skill icon PR:** [#98](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/98) closed/superseded by merged [#103](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/103).

**Open PR triage:** [#104](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/104) is the only open PR found at this snapshot. It is based on 1.0.61, is 9 commits behind and 86 ahead of current main, diverged, and reported not mergeable. Do not merge it as-is; re-review its unique content against current main 1.0.68. See `docs/audits/DELTA_STATE_AND_CDN_IDENTITY_AUDIT_2026-12-04.md` for the AI-PR drift procedure.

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

## Immediate next steps

1. PR #108 is merged and its manifest-scoped Story lookup passed Windows/Ubuntu validation. Do not reopen it absent a new source-backed defect.
2. Keep Story filename matches as candidates until the acquired raw bundle is inspected for internal TextAsset/object evidence.
3. Continue Issue #96: build the source-aware Master DB → CDN datamining map. Distinguish direct text source, supporting media, candidate, acquired raw file, inspected object, and verified semantic ownership.
4. Keep Issue #100 as the mandatory read-only CDB reader/security reproduction gate. Read [CDB_PHASE_B_STATUS.md](CDB_PHASE_B_STATUS.md) and the linked full synthesis; do not add CDB integration before all independent Phase B gates pass.
5. Keep outputs downstream-ready through raw paths, optional parsed/converted derivatives, stable identifiers, and provenance reports. Do not add CAT, Story editing, asset swap, or game deployment to Kyouka.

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
