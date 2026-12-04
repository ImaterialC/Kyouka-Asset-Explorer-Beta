# Active Maintainer Handoff

**Last refreshed:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
**Verified main:** application **1.0.84**, merge commit `eeafcad1a9266763a8943049242b026a8e6188c6`  
**Recently merged:** PR #128 — report incomplete Story scans when UnityPy cannot safely classify potentially oversized TextAssets.  
**Current candidate:** add real UnityPy acceptance for the sample-specific Master DB ↔ Story payload match of Story 1236001; proposed version **1.0.85**.

## Current GitHub state

- PR #128 is merged; main contains application version 1.0.84.
- PR #128 exact-head Windows and Ubuntu checks passed (run [47288327427](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47288327427)).
- Post-merge workflow [47304641783](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47304641783): Ubuntu passed; Windows was still running at last check. Repository backup [47304641764](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47304641764) was also running.
- No other open PRs were present when this candidate began.
- Current candidate branch: `test/story-1236001-db-payload-reconciliation`; exact-head Windows and Ubuntu checks are required before merge.

## Product boundaries

Kyouka is the original-source datamining stage: discover changed/new CDN resources, preview and selectively acquire exact raw bytes, inspect/index them, and produce optional parser/conversion derivatives with provenance. Never download the entire CDN implicitly.

Misora-Editor is the separate Story-only editor. PriconneRe-TL is the downstream translation/runtime and asset-swap project. Kyouka must not add CAT, Story editing, generic repacking, Apply/Replace, or game deployment.

## Active priorities

1. **Story parser coverage and bounded inspection:** preserve unknown numeric IDs and valid zero-argument commands; report per-ID counts; cap aggregate Parser Lab Story payload decoding at 64 MiB; preflight oversized objects and skip later Story payloads before full reads using UnityPy `peek_name()`. The Story stage reports `partial` when a potentially oversized TextAsset cannot be safely classified. Three committed manifest-pinned samples pass integrated Parser Lab + Unity inventory acceptance; the new candidate adds exact TITLE/SITUATION comparison for sample 1236001.
2. **Issue #96 — source-aware DB → CDN map:** preserve distinctions between Master DB text, direct CDN content, supporting media, filename candidate, and unresolved. For Story 1236001, the supplied DB row is now text-matched against the decoded bundle; DB TruthVersion remains unauthenticated. Preserve table/key/field, platform/TruthVersion, manifest/path, pool token, expected size, manifest MD5, local hashes, and Unity object/field/Path ID.
3. **Issue #100 — CDB research gate:** Phase B Gate 3 (full SQL reconciliation) and Gate 4 (independent security review) remain open. Phase C is not authorized; no CDB reader integration or dependency in Kyouka Beta.
4. **Downstream provenance handoff:** stable source records and exact raw-resource handoff; no automatic writes into downstream repositories.
5. **Measured UX/performance:** deferred until source/evidence behavior is stable.

## Engineering rules

- Read `AGENTS.md` and `AI_INDEX.md`; verify source/tests and live GitHub state.
- Work on a branch and open a focused PR.
- Increment the patch version once per merged PR; update `src/__init__.py`, README, and LEDGER together.
- Add regression tests for behavior changes. Do not claim tests passed until exact-head CI reports success.
- Preserve raw files on parser/converter failure. Keep reports bounded and inputs read-only.
- A failed fetch is an access limitation, not proof a resource does not exist.
- Do not infer semantic DB↔CDN relationships from numeric/filename coincidences.
- Do not integrate CDB support until Issue #100 Gates 3 and 4 pass and Phase C is explicitly authorized.
- Refresh this handoff when the active baseline or next action materially changes.
