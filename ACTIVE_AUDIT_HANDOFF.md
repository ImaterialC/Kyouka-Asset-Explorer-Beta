> **Historical archive notice:** This handoff is a pre-v1.0.121 snapshot; its historical body is retained unchanged.
> For live v1.0.121+ status, consult [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md), [ROADMAP.md](ROADMAP.md), and [GitHub Issue #170](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/170).

# Active Maintainer Handoff

**Verified main:** application 1.0.88 · 70246bb459f02ee12bf248c0463bf4958c2fec0c · 7bc0df1beb77dd37e8123a9bf2f475de1eefcd8e  
**Last completed integration:** PR #135 — external Story fixtures and post-purge hygiene  
**Current issues:** [#96 source-aware DB→CDN map](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/96) · [#100 CDB Phase B gate](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100)

## Current state

- **PR #130 merged (1.0.86):** Stage A raw Master Data CDB/.sig acquisition is implemented. M4A live acquisition is VERIFIED for Windows TruthVersion 10071800 at acquisition/hash scope only.
- **PR #132 merged (1.0.87):** Story 1236001 regression loads the exact committed Unity sample, decodes raw TITLE/SITUATION, and compares with frozen values from a hashed Master DB row. CI does not ship/open/query the SQLite database. This is sample-level semantic evidence, not a universal DB↔CDN mapping or authenticated TruthVersion relation.
- **Story acceptance:** 1001012, 1209003, and 1236001 pass integrated UnityPy, Story parser, and local inventory tests. Broader Story variants/TruthVersions and command semantics remain partial.
- **CDB reader:** not implemented in Beta. Issue #100 Phase B is open; Phase C is not authorized.
- **Audit backlog:** no confirmed unresolved P1/P2 defects remain from the archived 3–4 December audit reports. See docs/audits/ACTIVE_FINDINGS.md; do not reactivate old findings without new evidence.

## Product workflow

1. Resolve the target content and exact source role from Master DB/CDN/Unity evidence.
2. Inspect the current platform/TruthVersion manifest and derive a bounded candidate list.
3. Preview exact targets; user chooses what to download.
4. Acquire original raw CDN bytes with available manifest integrity checks.
5. Inspect/index the local raw file; parsers/converters create optional derivatives without replacing the original.
6. Hand off original source and provenance to the appropriate downstream project.

Kyouka is the datamining stage. Misora-Editor owns Story editing. PriconneRe-TL owns translation/runtime and downstream asset-swap application. No CAT, generic editing/repacking, Apply/Replace, or game deployment belongs in Kyouka.

## Active next work

1. **Stage A live acceptance:** perform a Kyouka-run Windows JP acquisition and record platform, TruthVersion, exact manifest, CDN raw path, pool token, expected size/MD5, actual size/MD5/SHA-256, and byte preservation.
2. **Issue #96:** complete only the still-useful bounded Windows source fingerprints and preserve Master DB/direct CDN/supporting asset/candidate/unresolved distinctions.
3. **Story:** acquire and accept one additional distinct Windows Story sample; 5222005 is a reported candidate, not yet a committed integrated fixture.
4. **Issue #100:** independently reproduce the exact Windows 0003 sample through the hardened research candidate; complete full SQLite/export reconciliation and independent security review. Keep all CDB reader work out of Beta until the gate and explicit authorization pass.

## Documentation map

- AI start/routing: AGENTS.md → AI_INDEX.md.
- Human quick-start: README.md.
- Capability state: IMPLEMENTATION_STATUS.md.
- AI/maintainer technical contracts: LEDGER.md and one relevant docs/ledger subsystem file.
- Current data-source/research conclusions: RESEARCH_NOTES.md and docs/research/RESEARCH_SUMMARY_2026-12-04.md.
- CDB-specific gate: CDB_PHASE_B_STATUS.md.
- Approved next work: ROADMAP.md.
- Current audit disposition: docs/audits/ACTIVE_FINDINGS.md.
- Historical PR decisions: docs/history/ENGINEERING_HISTORY.md, only when a specific decision matters.

Raw Task A–F reports and historical audits are preserved under dated archive folders. Do not load them for routine work.

## Detached AI workstream disposition

These detached branches were checked against the current main. They are not drop-in merge candidates:

- `docs/execute-roadmap-milestones-2026-12-04` is 23 commits behind main. Its Delta and metadata-asset-link source files are byte-identical to main; its Parser Lab and Story acceptance snapshots are older and omit later accepted behavior. Do not cherry-pick the branch wholesale.
- Qwen2's old documentation branch is 140 commits behind main; PR #104 was closed without merge. Its useful security findings are reflected in the current CDB gate summary. The revised reader candidate remains isolated in Kyouka-Reference PR #8; no candidate code is integrated into Beta.
- `docs/reconcile-three-ai-research-2026-12-04` and `docs/reconcile-parallel-research-2026-12-04` are older adjudication branches. The three-agent report is retained in the dated research archive; the parallel report is also archived unchanged. Use the current research register for current conclusions.
- `docs/research-archive-and-ai-index` duplicates source reports already present in the current archive. `docs/record-confirmed-10071800-masterdata-text-sources` is far behind main and is not an integration baseline.
- No authorship is inferred for these branches. A branch name or tool name is not proof that a specific AI created a change.

Only recover a branch change when it introduces a current, independently verified result that is still absent from main. Inspect the exact patch, tests, dependencies, and baseline first.

## Engineering reminders

- Read the current source and tests before claiming implementation.
- Preserve exact platform-specific manifest identities. Field-2 content MD5 and field-3 pool token are different values.
- A failed CDN/DNS request is an access limitation, not proof that a resource is absent.
- Never blanket-download the CDN. Never commit proprietary game binaries without explicit redistribution permission.
- Work on focused branches/PRs. Verify Windows and Ubuntu CI for the exact PR head before merge.
- Every merged PR, including docs-only work, increments the patch version once and synchronizes app, README, and ledger metadata.


## Sprint 0 evidence refresh (2026-12-05)

M4A live acquisition is **VERIFIED for Windows JP TruthVersion 10071800 at raw-acquisition/hash scope only**. The [2026-12-04 operator report](https://github.com/ImaterialC/Kyouka-Reference/blob/ceb660cb6ad6fea183a8176bcbf4f081a3a7d8f7/comms/2026-12-04/2026-12-04_Operator_CDB-Acquisition-Stage-A.md) records:
- `0003.cdb` SHA-256: `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473`
- `0004.cdb` SHA-256: `7411135dc23b90f6a5edf45c7678360ddc6c89b354aec4978480e2db6f0bd1b0`
- detached `0004.cdb.sig` SHA-256: `2830bebdcac6fcef426979c6b0a82d229fc4cb835cd7bca790420f9deb684e60`

This verifies acquisition and byte identity only, not CDB decoding, RSA/GCM acceptance, SQLite validity, `0004` semantics, or game/runtime acceptance.

External Story fixtures resolve through `KYOUKA_STORY_SAMPLE_DIR` or the sibling `Kyouka-Reference/sample/` directory. Beta does not commit raw game `.unity3d` fixture binaries. Antigravity dual-mode results: Mode A **498 OK, 8 skipped**; Mode B **4 OK, 0 skipped**; raw SHA-256 preserved through read-only inspection.

Expanded local ParserLab evidence (UnityPy 1.25.0, 2026-12-05): 12 Story samples/cases across prefixes `0, 1, 2, 3, 4, 5, 6, 7, 9` parsed. `UNKNOWN_112` appears 3 times in `9100312`; `UNKNOWN_122` appears 23 times in `9100312` and 11 times in `9500017`; both remain semantically unresolved. `movie_210800901.unity3d` is a direct CDN subtitle MonoBehaviour (`Elements.SubtitleData`, `recordList`, 28 Japanese lines), with no `TextAsset`; it is not a video asset.

**Gate status:** Gate 1 = **VERIFIED (synthetic vector only)**; Gate 2 = **RESEARCHER-REPORTED (pending maintainer replay)**; Gates 3 and 4 = **OPEN**; CDB Phase C = **NOT AUTHORIZED**. `0004.cdb`/detached `.sig` byte identities are acquired, but format and authenticity semantics remain **UNKNOWN**.
