# Active Maintainer Handoff

**Last verified main:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta

## Current main baseline

- **Main:** 98c323c7b81f5d9ccbddd651c0204ddf8034ae38
- **Application version:** 1.0.66
- **Latest merged PR:** [#108 — Scope Story ID CDN candidates to the Story manifest](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/108)
- **Previous documentation release:** [#107](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/107), release 1.0.65.
- **Previous integrity feature release:** [#106](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/106), release 1.0.64.
- **Exact-head CI:** PR workflow [47187757713](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47187757713) passed Windows and Ubuntu; each platform passed 449 unit tests. Push workflow [47187741725](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47187741725) also passed Windows and Ubuntu.
- **Post-merge validation:** Python quality workflow [47188213626](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47188213626) passed on Windows and Ubuntu with **449 unit tests per platform**. Repository backup workflow [47188213771](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47188213771) also passed.
- **Story discovery:** merged PR #108 scopes typed Story ID filename searches to storydata2_assetmanifest without forcing related Unit/prefab/background/still queries into that manifest.
- **Canonical datamining map issue:** [#96](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/96), open. It includes the PR #106 provenance milestone and PR #108 Story manifest-scope progress.
- **CDB reader validation gate:** [#100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100), open. It remains a read-only parser/security reproduction gate.
- **Completed Master DB update race issue:** [#99](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/99), closed.
- **Duplicate issue:** #97 closed as duplicate of #96.
- **Superseded Skill icon PR:** [#98](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/98) closed/superseded by merged [#103](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/103).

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

1. Continue Issue #96: build the source-aware Master DB → CDN datamining map. Distinguish direct text source, supporting media, candidate, acquired raw file, inspected object, and verified semantic ownership.
2. Keep Story filename matches as candidates until an acquired raw bundle is inspected for internal TextAsset/object evidence; the manifest allowlist narrows discovery only.
3. Keep Issue #100 as the mandatory read-only CDB reader/security reproduction gate. Do not add CDB integration before its exact input/output identity and security acceptance requirements are independently met.
4. Expand other content-family coverage based on evidence and real samples, not numeric ID guesses.
5. Keep outputs downstream-ready through raw paths, optional parsed/converted derivatives, stable identifiers, and provenance reports. Do not add CAT, Story editing, asset swap, or game deployment to Kyouka.

## Evidence boundaries to preserve

- Homescreen/Guildhouse dialogue and Skill descriptions/actions are Master DB text in current research; voice/icon CDN files are supporting resources only.
- skill_data.icon_type yields a manifest-scoped icon_skill_<icon_type> candidate in icon2_assetmanifest. This is a supporting icon relation, not skill text.
- Story story_id candidates are scoped to storydata2_assetmanifest; this narrows filename discovery but does not prove content. The downloaded bundle must still be inspected. Kyouka's Story datamining path must not be conflated with Misora editing.
- Monster descriptions have no established direct CDN text mapping.
- The CDB reader is not implemented. Issue #100's reported Windows 10071800 0003 result remains researcher-reported until the exact sample and script are independently reproduced. 0004 and .sig remain unclassified.
- Unity inventory provenance semantics: CDN pool token, manifest field-2 content MD5, and actual local file MD5/SHA-256 are separate values. Never label the pool token as the byte-level digest.

## Restart procedure

1. Read AGENTS.md, then AI_INDEX.md.
2. Read PROJECT_BRIEF.md to understand Kyouka/Misora/PriconneRe-TL responsibilities.
3. Read the relevant capability row in IMPLEMENTATION_STATUS.md.
4. Open only the relevant subsystem file linked from LEDGER.md.
5. For reverse-engineering work, read only the relevant RESEARCH_NOTES.md section and matching issue.
6. Verify live main, open PRs, and exact-head CI before acting.

Do not load the full technical ledger or historical archive by default. Use docs/history/ENGINEERING_HISTORY.md only for a specific historical regression or design decision.

## Version and merge discipline

Every merged PR, including documentation-only PRs, increments the 1.0.x patch version exactly once. Recalculate from live main before promotion, update src/__init__.py, README.md, and LEDGER.md in the same PR, and never merge a stale branch. Never edit main directly.
