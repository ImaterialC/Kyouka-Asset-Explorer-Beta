# Active Maintainer Handoff

**Last verified main:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta

## Current main baseline

- **Main:** `ae0d7a411987731badfdbb8ea4761c19f3c6724f`
- **Application version:** 1.0.69.
- **Latest merged PR:** [#112 — Index raw Story TextAsset content and scope local Story ID matches](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/112), merged as `ae0d7a411987731badfdbb8ea4761c19f3c6724f`.
- **PR #112 exact-head CI:** [workflow 47201490091](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47201490091) passed **455 tests on Windows and 455 on Ubuntu**.
- **PR #112 post-merge quality:** [workflow 47202116871](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47202116871) succeeded.
- **PR #112 repository backup:** [workflow 47202116839](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47202116839) succeeded.
- **Previous docs PR:** [#110](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/110), release 1.0.68; exact-head CI, post-merge quality, and backup all passed.
- **Other open work:** PR #111 (Delta state concurrency/CDN path audit) and PR #104 (CDB Phase B docs) are independent. Do not rewrite, close, or merge them as part of Story work.
- **Canonical datamining map issue:** [#96](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/96), open. It now tracks the Story ID scopes, schema-v6 inventory, and real sample evidence.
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

## Current functional candidate — Story TextAsset byte restoration (1.0.70)

- Branch: `fix/story-textasset-surrogateescape-1.0.70`, based on main `ae0d7a411987731badfdbb8ea4761c19f3c6724f`.
- **Open PR:** [#113 — Restore UnityPy Story TextAsset bytes with surrogateescape](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/113). Last validated code-bearing head `69db6399c3a4c126c2e251a0b20ca4af9fb6e8ef`; exact-head PR workflow [47206670889](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47206670889) and push workflow [47206659089](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47206659089) both passed **456 tests on Windows and 456 on Ubuntu**. Recheck the live head because this handoff edit itself creates a new commit and reruns CI. The candidate restores UnityPy's `TextAsset.m_Script` str values to original bytes using UTF-8/`surrogateescape` before Story parsing. The cumulative raw payload byte budget uses the same reversible encoding.
- New regression simulates UnityPy's actual `read_aligned_string()` contract, including high bytes, and verifies the byte-perfect round trip, Title/Print text, placeholders, byte ceiling, parser status, and unchanged raw bundle.
- Three user-supplied Story samples were independently inspected (details and hashes in `RESEARCH_NOTES.md` Section 13):
  - `1001012(1).unity3d`: 21,354 bytes, MD5 `12feafa5793939ebd679dc9d85968964`, SHA-256 `c7b14c38892f811398e4a249661cff827322ff499db819c67a2c55adc031dd3a`; 2,156 commands; TITLE/SITUATION matched `story_detail.story_id=1001012`. Exact manifest path, size, MD5, and pool token match.
  - `1209003.unity3d`: 24,482 bytes, MD5 `f6513c0822d16f6c9768f24bf8d64edb`, SHA-256 `fe121177c8bda3f92df9fdec6e07d9c06a325b556c907ee257c65742805589ef`; 2,243 commands; TITLE/SITUATION matched `story_detail.story_id=1209003`. Exact manifest path, size, MD5, and pool token match.
  - `storydata_5222005.unity3d`: 17,169 bytes, MD5 `285341cf0691e190527225975a54f44a`, SHA-256 `bd0bea28e191de3d98c8d85d56d0c3e017c2028e8b1a7300fa6e36c86b605569`; 1,411 commands; TITLE/SITUATION matched `seven_story_data.story_id=5222005`. Exact row in the pinned CDN manifest snapshot was not found, so its CDN token/path provenance remains unresolved.
- The second Library file `1001012.unity3d` is not the manifest-listed sample: it is 21,471 bytes, MD5 `a08c107eb1da2d1ca0a81e746be774e0`. Do not conflate it with `1001012(1).unity3d`.
- The supplied Master DB SHA-256 is `63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e`; read-only `quick_check=ok`, but SQLite version pragmas do not identify its TruthVersion.
- **Critical limitation:** the current execution environment does not have UnityPy. The samples were manually opened with a read-only UnityFS/SerializedFile v22 parser and then decoded with Kyouka's Story command algorithm. This proves sample content/DB matches at that level, not a complete Kyouka+UnityPy integration run. The new 1.0.70 automated regression simulates UnityPy's upstream str/surrogateescape behavior; run the integrated Parser Validation Lab in a normal UnityPy-enabled environment before treating that as closed.
- Do not commit raw game files or decoded payloads. Retain only hashes, compact outcomes, and pinned manifest/source evidence.

## Immediate next steps

1. Finish PR #113 with exact-head Windows/Ubuntu CI, verify current base/head/mergeability, and merge only the tested final head. Patch release must remain 1.0.70.
2. After merge, verify post-merge main quality and repository backup; update Issue #96 with the PR and final checks.
3. Run the integrated Kyouka Parser Validation Lab / UnityPy inventory path against the exact three samples in an environment with the pinned UnityPy dependency. Confirm object names, Path IDs, raw payload byte counts, manifest identity, and hashes via the application.
4. Continue Issue #96 by checking broader Story IDs, command variants, and TruthVersions. Treat each exact sample as its own evidence; do not extrapolate to all Story assets.
5. Keep Issue #100 as the mandatory read-only CDB reader/security reproduction gate. Read [CDB_PHASE_B_STATUS.md](CDB_PHASE_B_STATUS.md) and the linked full synthesis; do not add CDB integration before all independent Phase B gates pass.
6. Preserve the product boundary: Kyouka handles discovery/acquisition/inspection/indexing/provenance; Misora handles Story editing; PriconneRe-TL handles downstream integration/runtime. Do not add CAT, generic editing/repacking, asset swap, or game deployment to Kyouka.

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
