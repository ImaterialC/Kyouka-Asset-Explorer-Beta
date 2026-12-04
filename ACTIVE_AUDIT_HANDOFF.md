# Active Maintainer Handoff

**Last refreshed:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
**Verified main:** application **1.0.82**, commit `c087badb5c80fa3ec92251f14d073e0a7ccc1e42`  
**Merged immediately before this handoff:** PR #125 — cap aggregate Parser Lab Story TextAsset decoding at 64 MiB. PR #124's zero-argument command fix is also merged.  
**Current work:** refresh repository status and continue Issue #96 source-aware mapping; next application version is **1.0.83** for this documentation/status refresh.

## Current GitHub state

- Main is at `c087badb5c80fa3ec92251f14d073e0a7ccc1e42`; PR #125 has been merged.
- Post-merge Python quality checks passed on Windows and Ubuntu (run [47285301171](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47285301171)); repository backup workflow [47285301156](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47285301156) succeeded.
- No open PRs were present when this refresh began; this documentation/version refresh is on branch `docs/refresh-1-0-82-maintainer-handoff`.
- PR #125 exact-head and post-merge CI both passed on Windows and Ubuntu.
- Recheck the live branch, open PRs, and exact-head CI before merging.

## Product boundaries

Kyouka is the original-source datamining stage: discover changed/new CDN resources, preview and selectively acquire exact raw bytes, inspect/index them, and produce optional parser/conversion derivatives with provenance. Do not replace source mining with DB-only exports, filename matches, or guessed numeric relationships. Never download the entire CDN implicitly.

Misora-Editor is the separate Story-only editor. PriconneRe-TL is the downstream translation/runtime and asset-swap project. Kyouka must not add CAT, Story editing, generic repacking, Apply/Replace, or game deployment.

## Active priorities

1. **Story parser coverage:** retain unknown numeric command IDs, report per-ID counts, preserve valid zero-argument commands, and enforce the 64 MiB Parser Lab Story payload budget. Three committed repository samples (`1001012`, `1209003`, `1236001`) have integrated Parser Lab + Unity inventory + SQLite acceptance coverage in `tests/test_story_sample_acceptance.py`; exact-head Windows/Ubuntu CI passed. Additional Library files were byte/hash-checked, but the distinct 21,471-byte `1001012.unity3d` is not the manifest-pinned 21,354-byte sample. The additional `storydata_5222005.unity3d` remains separate from the three committed acceptance fixtures. Broader command-family and TruthVersion coverage remains incomplete.
2. **Issue #96 — source-aware DB → CDN map:** preserve the distinctions between Master DB text, direct CDN content, supporting media, filename candidate, and unresolved. A read-only lookup found `story_detail.story_id=1236001` in the supplied 52,756,480-byte database (SHA-256 `63e814c8…f3c288e`), with `requirement_id=123601`, title `トモ（ハロウィン） 第1話`, and subtitle `仮装少女の人助け`. The DB reports `user_version=0` and `application_id=0`, so its TruthVersion is not authenticated; compare the decoded bundle text before calling this a semantic match. Preserve DB table/key/field, platform/TruthVersion, manifest/path, pool token, expected size, manifest MD5, local hashes, and Unity object/field/Path ID.
3. **Issue #100 — CDB research gate:** Phase B Gate 3 (full SQL reconciliation) and Gate 4 (independent security review) remain open. Phase C is not authorized. No CDB reader integration or dependency in Kyouka Beta.
4. **Downstream provenance handoff:** stable source records and exact raw-resource handoff; no automatic writes into downstream repositories.
5. **Measured UX/performance:** only after source/evidence behavior is stable.

## Engineering rules

- Read `AGENTS.md` and `AI_INDEX.md`; verify source/tests and live GitHub state.
- Work on a branch and open a focused PR.
- Increment the patch version once per merged PR; update `src/__init__.py`, README, and LEDGER together.
- Add regression tests for behavior changes. Run focused tests and full suite where practical; do not claim tests passed until exact-head CI reports success.
- Preserve raw files on parser/converter failure. Keep reports bounded and inputs read-only.
- A failed fetch is an access limitation, not proof a resource does not exist.
- The raw Story decoder accepts a zero-argument command only when its non-positive length terminator is present; argument-bearing legacy records retain their existing tolerance for a missing trailing marker.
- The normal Unity inventory enforces a 64 MiB aggregate raw TextAsset payload budget. This PR brings Parser Lab Story decoding under the same budget and reports partial results when the cap is reached.
- Refresh this handoff when the active baseline or next action materially changes.
