# Active Maintainer Handoff

**Last refreshed:** 2026-12-04 (Asia/Jakarta)  
**Repository:** https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta  
**Verified main:** application **1.0.86**, commit `bd42ab7f835f3706afad03e1d1cb996b337f8e13`  
**Recently merged:** PR #130 — Stage A raw Master Data CDB/.sig acquisition (opaque raw download + provenance only).  
**Current open PR:** #129 — Story 1236001 payload vs pinned Master DB row-value evidence; this PR proposes **1.0.87**.

## Live repository state

- The only open PR at handoff refresh was #129. PR #130 is merged; recheck open PRs and main before each new task.
- Main contains the three committed Story samples, including 1236001.unity3d (19,623 bytes; MD5 `4eae5c720b427b775882fadfd55a3b59`; SHA-256 `25904609e52a037e1306dc36154223b9466950827c4f9cbaa1853b19fe1ae05c`).
- The pinned Master DB copy recorded in RESEARCH_NOTES.md Section 15 is 52,756,480 bytes; SHA-256 `63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e`; SQLite quick_check=ok, user_version=0, application_id=0. Its TruthVersion is not authenticated.
- The PR #129 regression runs UnityPy + deserialize_story_raw() against the committed Story sample and compares decoded TITLE/SITUATION to frozen values transcribed from that DB row. The DB binary is not committed or opened by CI; describe this as a pinned row-value oracle, not an automated SQLite↔Unity integration test.
- The previous PR #129 exact-head check for `0e69a1904c85b28f6073234ff0a4db12768fe2a7` passed 482 tests with one skip on both Ubuntu and Windows. The branch was based on an older main and requires rebase/merge with current main plus new exact-head CI before merge.

## Product boundaries

Kyouka is the original-source datamining stage: discover changed/new CDN resources, preview and selectively acquire exact raw bytes, inspect/index them, and produce optional parser/conversion derivatives with provenance. Never download the entire CDN implicitly.

Misora-Editor is the separate Story-only editor. PriconneRe-TL is the downstream translation/runtime and asset-swap project. Kyouka must not add CAT, Story editing, generic repacking, Apply/Replace, or game deployment.

## Active priorities

1. **Story parser coverage:** three committed raw samples have real UnityPy + Parser Lab/inventory acceptance; broaden command-family and TruthVersion coverage without claiming universal support.
2. **Issue #96 — source-aware DB → CDN map:** Story 1236001 has a sample-specific decoded TITLE/SITUATION match against pinned values from a hashed DB row. The DB TruthVersion is unauthenticated; broader family mapping remains open.
3. **Stage A live acquisition acceptance:** use Kyouka's merged raw CDB preset on a network-capable machine; record actual manifest name/platform/TruthVersion, expected size/MD5, actual local size/MD5/SHA-256, and raw-byte preservation. Reader work remains separately gated.
4. **Issue #100 — CDB reader gate:** Phase B Gate 3 (full SQL reconciliation) and Gate 4 (independent security review) remain open. Phase C is not authorized.
5. **Measured UX/performance:** only after source/evidence behavior is stable.

## Engineering rules

- Read AGENTS.md and AI_INDEX.md; verify live GitHub state, source, tests, and exact-head CI.
- Work on a branch and open a focused PR. Never force-push or modify main directly for routine work.
- Increment the patch version once per merged PR; update src/__init__.py, README, and LEDGER together.
- Add regression tests for behavior changes; do not claim tests passed until the exact head reports success on Windows and Ubuntu.
- Preserve raw files on parser/converter failure. Keep reports bounded and inputs read-only.
- A failed fetch is an access limitation, not proof a resource does not exist.
- Do not infer semantic DB↔CDN relationships from numeric/filename coincidences.
- Keep .cdb/.sig opaque in Parser Lab; no CDB writer/repack/signature-generation path belongs in Kyouka.
- Refresh this handoff when the active baseline or next action materially changes.
