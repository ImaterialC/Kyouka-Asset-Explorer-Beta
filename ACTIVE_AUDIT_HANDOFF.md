# Active Maintainer Handoff

**Last verified:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta

## Current repository snapshot

- **Main:** `207c641657f3ca5b03d4b467b98472c2217efbd2`
- **Application version:** `1.0.61` (`src/__init__.py`)
- **Latest merged PR:** [#101 — Serialize Master DB updates and isolate per-attempt staging (1.0.61)](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/101)
- **Open development PR:** [#103 — Add manifest-scoped Skill icon candidates (candidate 1.0.62)](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/103), branch `feature/manifest-scoped-skill-icons-1.0.62`, Draft; exact-head CI pending.
- **Canonical source-map issue:** [#96](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/96). Duplicate #97 was closed and consolidated into #96.
- **CDB security/reproduction gate:** [#100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100), open and independent. No CDB reader integration before its mandatory acceptance gates are met.
- **Completed reliability issue:** [#99](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/99) closed after PR #101 and post-merge CI passed.
- **Older Skill icon PR:** [#98](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/98) is based on the 1.0.59 main snapshot and has diverged; use PR #103 as the current port. Do not merge the old branch.
- **Verified CI:** PR #101 final head `902b2c941bfeec427ed674e44cc9be06f769d4ea` passed Windows and Ubuntu in [push run 47178579063](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47178579063) and [pull-request run 47178588013](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47178588013), 443 tests per platform with one expected Tk-display skip. Post-merge main `207c641657f3ca5b03d4b467b98472c2217efbd2` passed Windows and Ubuntu in [run 47179226778](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47179226778).

This is a recovery snapshot, not a permanent technical specification. Recheck live GitHub branch, PR, issue, and CI state before acting.

## Immediate next steps

1. Finish exact-head Windows and Ubuntu CI for PR #103. Review the Skill icon mapping and keep its evidence role distinct from skill text.
2. If exact-head tests pass, verify base/head/mergeability and merge only the verified head; the patch version is 1.0.62.
3. Continue Issue #96 as the broader source-aware discovery graph. Keep the separate CDB reader locked behind Issue #100.

## Product priorities and boundaries

- The long-term goal is a trustworthy source-aware discovery and eventual asset-swap workflow, not simply larger CSV/TSV exports.
- Current Master DB and Unity discovery are partial. Homescreen/Guildhouse dialogue and Skill descriptions/actions are Master DB data; their voice/icon CDN assets are supporting media only.
- Story `storydata_<story_id>.unity3d` names are candidates until the selected bundle is downloaded and its internal TextAsset/object evidence inspected.
- Monster descriptions have no established direct CDN text mapping. Do not invent a source link.
- Skill `skill_data.icon_type` maps to a supporting `icon_skill_<icon_type>` candidate in `icon2_assetmanifest`; this does not locate the skill's text or prove semantic ownership of bundle contents.
- Master-data `.cdb` reader/rebuilder is **not implemented**. The reported Windows 10071800 `0003` output remains researcher-reported until Issue #100 reproduces the exact input/output identities and gates. `0004` and `.sig` remain unclassified.
- Generic Unity TextAsset/MonoBehaviour editing, container rebuilding, and game/runtime acceptance are not implemented. Do not market extraction as asset replacement.
- Keep the Parser Validation Lab read-only until real supplied sample acceptance is recorded.

## Restart procedure

1. Read `AGENTS.md`, then `AI_INDEX.md`.
2. Read the relevant capability row in `IMPLEMENTATION_STATUS.md`.
3. Open only the subsystem file linked from `LEDGER.md` that matches the task.
4. For reverse-engineering work, read only the relevant `RESEARCH_NOTES.md` section and the matching issue.
5. Inspect current source/tests and verify live main, open PRs, and exact-head CI.

Do not load the full technical ledger or historical archive by default. Use `docs/history/ENGINEERING_HISTORY.md` only for a specific historical regression or design decision.

## Version and merge discipline

Every merged PR, including documentation-only PRs, increments the `1.0.x` patch version exactly once. Recalculate from live main before promotion, update `src/__init__.py`, `README.md`, and the `LEDGER.md` revision in the same PR, and never merge a stale branch. Never edit main directly.
