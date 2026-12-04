# Active Maintainer Handoff

**Last refreshed:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
**Verified main:** application **1.0.81**, commit `6b018297c6e5e6c6a75381e8f8f7c12ba5896f64`  
**Merged immediately before this handoff:** PR #124 — preserve valid zero-argument Story commands and count them in Parser Lab.  
**Current candidate:** bound Parser Lab Story TextAsset parsing to the same 64 MiB raw-payload ceiling used by Unity inventory; proposed version **1.0.82**.

## Current GitHub state

- Main is at `6b018297c6e5e6c6a75381e8f8f7c12ba5896f64`; PR #124 has been merged.
- Post-merge Python quality checks passed on Windows and Ubuntu.
- No open PRs were present after PR #124 merged.
- Work for the next change is isolated on branch `fix/parser-lab-story-payload-budget`; do not edit main directly.
- Recheck the live branch, open PRs, and exact-head CI before merging.

## Product boundaries

Kyouka is the original-source datamining stage: discover changed/new CDN resources, preview and selectively acquire exact raw bytes, inspect/index them, and produce optional parser/conversion derivatives with provenance. Do not replace source mining with DB-only exports, filename matches, or guessed numeric relationships. Never download the entire CDN implicitly.

Misora-Editor is the separate Story-only editor. PriconneRe-TL is the downstream translation/runtime and asset-swap project. Kyouka must not add CAT, Story editing, generic repacking, Apply/Replace, or game deployment.

## Active priorities

1. **Story parser coverage:** retain unknown numeric command IDs, report per-ID counts, preserve valid zero-argument commands, and enforce the 64 MiB Parser Lab Story payload budget. Three raw samples were recovered from the Library and their recorded byte hashes were verified; integrated UnityPy Parser Lab acceptance remains pending because UnityPy is not installed in the local runtime. Three current samples do not establish universal compatibility.
2. **Issue #96 — source-aware DB → CDN map:** preserve the distinctions between Master DB text, direct CDN content, supporting media, filename candidate, and unresolved. A numeric/filename match is not semantic proof. Preserve DB table/key/field, platform/TruthVersion, manifest/path, pool token, expected size, manifest MD5, local hashes, and Unity object/field/Path ID.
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
