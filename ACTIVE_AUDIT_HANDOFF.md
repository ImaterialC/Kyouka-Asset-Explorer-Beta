# Active Maintainer Handoff

**Last verified:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta

## Current repository snapshot

- **Main:** 9883e5dc292a50b1f81f07f274b1c19e09fe9291
- **Application version:** 1.0.62 (src/__init__.py)
- **Latest merged PR:** [#103 — Add manifest-scoped Skill icon candidates (1.0.62)](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/103)
- **Post-merge validation:** Python quality workflow [47180887808](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47180887808) passed Windows and Ubuntu; repository backup workflow [47180887999](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47180887999) passed.
- **Open source-map issue:** [#96](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/96), the canonical source-aware Master DB → CDN datamining map.
- **CDB reader validation gate:** [#100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100), open. It is a read-only parser/security reproduction gate; no CDB reader integration before its acceptance conditions pass.
- **Completed reliability issue:** [#99](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/99) closed after PR #101 and post-merge CI passed.
- **Duplicate issue:** #97 is closed as duplicate of #96.
- **Superseded Skill icon PR:** [#98](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/98) is closed/superseded by #103.

This is a recovery snapshot, not a permanent technical specification. Recheck live GitHub branch, PR, issue, and CI state before acting.

## Product identity — do not lose this context

Kyouka is the **datamining stage** in a larger Princess Connect! Re:Dive translation workflow:

1. The game updates and CDN manifests/resources change.
2. The user uses Kyouka to discover new/changed resources, inspect candidates, preview the exact target set, and selectively download assets.
3. Kyouka preserves the original raw files. Text stays raw by default; supported parsers may additionally produce text/JSON. Other asset types may be converted through supported converters. Parser/converter outputs are derivatives; raw data remains intact.
4. For the current Story path, Kyouka datamines storydata. The user then uses **[Misora-Editor](https://github.com/ImaterialC/Misora-Editor)**, the separate Story-only editor, to inspect/edit Story content.
5. Prepared assets are integrated into **[PriconneRe-TL](https://github.com/ImaterialC/PriconneRe-TL)**, the downstream translator/runtime project using BepInEx and XUnity.AutoTranslator. The user's asset-swap plugin operates at this downstream stage.
6. CAT/translation automation, Story editing, asset-swap application, and game deployment are not Kyouka features.

**Kyouka owns discovery, datamining, raw acquisition, inspection, indexing, parsing where supported, conversion where supported, and evidence/provenance.** It does not own CAT, Story editing, generic asset editing/repacking, Apply/Replace, or in-game deployment. Never attribute Misora's editing/repacking or PriconneRe-TL's runtime/plugin behavior to Kyouka.

## Immediate next steps

1. Continue Issue #96: implement a source-aware datamining evidence map from Master DB records to relevant CDN candidates/resources. Distinguish direct text source, supporting media, candidate, acquired file, inspected object, and verified semantic ownership.
2. Keep Issue #100 as the mandatory read-only CDB reader/security reproduction gate. Do not start CDB integration until its exact input/output identity and security acceptance requirements are independently met.
3. Validate Story storydata inspection against the exact real sample when available; keep raw bundle bytes and offer parser text/JSON only as supported, separate outputs.
4. Expand other content-family coverage based on evidence and real samples, not numeric ID guesses.
5. Keep outputs downstream-ready through raw paths, optional parsed/converted derivatives, stable identifiers, and provenance reports. Do not add a Kyouka deployment or asset-swap writer.

## Evidence boundaries to preserve

- Homescreen/Guildhouse dialogue and Skill descriptions/actions are Master DB text in the current research; voice/icon CDN files are supporting resources only.
- skill_data.icon_type now yields a manifest-scoped icon_skill_<icon_type> candidate in icon2_assetmanifest. This is a supporting icon relation, not skill text.
- Story storydata_<story_id>.unity3d is a candidate until the downloaded contents are inspected. Kyouka's current Story datamining path must not be conflated with Misora editing.
- Monster descriptions have no established direct CDN text mapping.
- The CDB reader is not implemented. Issue #100's reported Windows 10071800 0003 result remains researcher-reported until the exact sample and script are independently reproduced. 0004 and .sig remain unclassified.
- Parser Validation Lab synthetic tests are not proof of real-file compatibility.

## Restart procedure

1. Read AGENTS.md, then AI_INDEX.md.
2. Read PROJECT_BRIEF.md to understand Kyouka/Misora/PriconneRe-TL responsibilities.
3. Read the relevant capability row in IMPLEMENTATION_STATUS.md.
4. Open only the relevant subsystem file linked from LEDGER.md.
5. For reverse-engineering work, read only the relevant RESEARCH_NOTES.md section and matching issue.
6. Verify live main, open PRs, and exact-head CI before acting.

Do not load the full technical ledger or historical archive by default. Use docs/history/ENGINEERING_HISTORY.md only for a specific historical regression or design decision.

## Version and merge discipline

Every merged PR, including documentation-only PRs, increments the 1.0.x patch version exactly once. Recalculate from live main before promotion, update src/__init__.py, README.md, and the LEDGER.md revision in the same PR, and never merge a stale branch. Never edit main directly.
