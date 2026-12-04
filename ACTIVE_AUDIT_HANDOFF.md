# Active Maintainer Handoff

**Last refreshed:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
**Verified main:** application **1.0.83**, merge commit `168f12bf824cc31f4293ffc94c8b2028f692d425`  
**Recently merged:** PR #126 — preflight oversized Story TextAssets and skip later Story payload reads before full materialization.  
**Current candidate:** ensure a Story scan is marked `partial` when an oversized TextAsset cannot be safely identified by UnityPy name peeking; proposed version **1.0.84**.

## Current GitHub state

- PR #126 is merged; main contains application version 1.0.83 at `168f12bf824cc31f4293ffc94c8b2028f692d425`.
- PR #126 exact-head Windows and Ubuntu checks passed; the Windows run recorded 481 tests with one skipped. The three committed real Story samples passed integrated UnityPy 1.25.4 Parser Lab and SQLite inventory acceptance.
- Duplicate documentation PR #127 was closed after its unique Story 1236001 research was consolidated into #126.
- PR #128 is the current open candidate on branch `fix/parser-lab-report-incomplete-story-scan`; exact-head Windows and Ubuntu checks are required before merge.
- Recheck the live main SHA, open PRs, and exact-head CI before merging.
- Recheck the live branch, open PRs, main SHA, and exact-head CI before merge.

## Product boundaries

Kyouka is the original-source datamining stage: discover changed/new CDN resources, preview and selectively acquire exact raw bytes, inspect/index them, and produce optional parser/conversion derivatives with provenance. Never download the entire CDN implicitly.

Misora-Editor is the separate Story-only editor. PriconneRe-TL is the downstream translation/runtime and asset-swap project. Kyouka must not add CAT, Story editing, generic repacking, Apply/Replace, or game deployment.

## Active priorities

1. **Story parser coverage and bounded inspection:** preserve unknown numeric IDs and valid zero-argument commands; report per-ID counts; cap aggregate Parser Lab Story payload decoding at 64 MiB; preflight oversized objects and skip later Story payloads before full reads using UnityPy `peek_name()`. Three committed manifest-pinned Story samples have real UnityPy Parser Lab and SQLite inventory acceptance tests. Broader command-family and TruthVersion coverage remains incomplete.
2. **Issue #96 — source-aware DB → CDN map:** preserve the distinctions between Master DB text, direct CDN content, supporting media, filename candidate, and unresolved. A read-only lookup found `story_detail.story_id=1236001` in the supplied 52,756,480-byte database (SHA-256 `63e814c8…f3c288e`), with `requirement_id=123601`, title `トモ（ハロウィン） 第1話`, and subtitle `仮装少女の人助け`. The DB reports `user_version=0` and `application_id=0`, so its TruthVersion is not authenticated; the decoded bundle title/subtitle comparison remains a separate evidence step. Preserve DB table/key/field, platform/TruthVersion, manifest/path, pool token, expected size, manifest MD5, local hashes, and Unity object/field/Path ID.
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
- Parser Lab's Story payload budget limits aggregate bytes re-encoded and decoded by its Story command parser. After exhaustion, use UnityPy's name-only peek to avoid calling `obj.read()` for later Story TextAssets; the object-payload-read stage is partial whenever the budget is exhausted; if peeking fails, skip conservatively and record a bounded read failure.
- Refresh this handoff when the active baseline or next action materially changes.
