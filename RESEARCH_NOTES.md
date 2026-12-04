# Kyouka Research Notes — Quick Index

**Current evidence snapshot:** 4 December 2026.  
**Purpose:** short navigation sheet, not a research notebook or technical specification.

Read [the Active Research Register](docs/research/RESEARCH_SUMMARY_2026-12-04.md) first. It contains the current source map, Story 1236001 sample-level DB comparison, Windows consttext result, CDB/Coneshell gate state, and the remaining bounded research tasks.

## Source map at a glance

- **Master DB text:** Homescreen `unit_comments`, Guildhouse `room_unit_comments`, Skill `skill_data` / `skill_action`, Monster `unit_enemy_data` (on the examined dataset).
- **Direct CDN text:** `consttext_consttext.unity3d` is a UI/system constant dictionary (Qwen Task F: 10,092 key/string entries, Windows JP 10071800 sample).
- **Story CDN assets:** `storydata_<id>.unity3d` in `storydata2_assetmanifest`; three committed samples have integrated acceptance. Story 1236001 TITLE/SITUATION match frozen values from the identified hashed `story_detail` row, with the CI/TruthVersion limitations recorded in the research register.
- **Supporting assets:** Homescreen/Guildhouse voice, Skill icons, and `unit_chara_serif_*` textures are not text-source proof.
- **CDB:** Stage A raw acquisition is implemented. Beta has no CDB reader. Issue #100 Phase B remains open.

## Evidence rules

A filename or numeric ID is a candidate, not semantic ownership. Keep DB relation, manifest row, raw bytes, inspected Unity object, and text match as separate evidence steps. Never mix platform manifest identities. Never replace original CDN-source mining with a database dump or a broad asset download.

## Historical research

The detailed legacy notebook and original multi-agent reports are in [docs/research/archive/2026-12-04](docs/research/archive/2026-12-04/). Do not load them for routine tasks.
