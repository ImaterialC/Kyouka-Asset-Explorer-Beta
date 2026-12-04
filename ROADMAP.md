# Kyouka Asset Explorer — Active Roadmap

**Reviewed baseline:** application 1.0.88 · proposed 1.0.89 · `main` `7bc0df1beb77dd37e8123a9bf2f475de1eefcd8e`  
**Checkpoint:** 4 December 2026

This file contains only the approved order of unfinished work. It is not a wishlist, audit archive, or feature catalogue. Current capabilities belong in [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md); research evidence belongs in [the Active Research Register](docs/research/RESEARCH_SUMMARY_2026-12-04.md).

## Product objective

Kyouka is the **original-source CDN datamining stage**. It identifies new/changed resources, helps the user resolve exact candidates, previews a bounded target set, acquires selected original raw bytes, inspects/indexes supported formats, and preserves provenance. The raw file remains the source of truth; parsers and converters create optional derivatives.

Do not replace actual CDN mining with SQL exports, spreadsheet dumps, filename/ID matching, or a database-only shortcut. These are supporting evidence, not the acquired original resource. Do not blanket-download the CDN.

Downstream boundaries remain fixed:
- **Misora-Editor:** dedicated Story editing.
- **PriconneRe-TL:** translation/runtime and downstream asset-swap application.
- **Kyouka:** discovery, raw acquisition, inspection, indexing, supported parsing/conversion, and provenance only. No CAT, Story editing, generic asset editing/repacking, Apply/Replace, or game deployment.

## Ordered active work

### 1. Accept Stage A against the live CDN

**Status:** implementation complete in merged PR #130 (1.0.86); M4A live acquisition is VERIFIED for Windows TruthVersion 10071800 at acquisition/hash scope only.

Run the current Master Data preset on a network-capable JP Windows environment and record:
- the live TruthVersion, platform, exact asset-manifest name, CDN raw path, and pool token;
- expected size and field-2 content MD5;
- actual downloaded size, MD5, and SHA-256;
- proof that the acquired raw file is unchanged after provenance/report generation.

Use normal integrity-verifying Skip behavior. Keep `.cdb` and `.sig` opaque to UnityPy and Parser Lab. Do not commit proprietary game binaries.

**Exit:** one reproducible Kyouka-generated acquisition report with complete manifest and local-byte identity. A researcher-reported hash or a manually placed local file is not a Kyouka live-acquisition pass.

### 2. Continue Issue #96 — source-aware DB → CDN mapping

**Status:** partially implemented; typed candidates, Story manifest scoping, Unity object inventory, and exact sample cross-check exist. Full source map remains open.

Next bounded work:
1. Re-resolve the current live Windows TruthVersion and manifests before using historical candidate rows.
2. Complete the exact Guildhouse and Skill fingerprint checks against the acquired Windows `consttext` sample, if the remaining fingerprints are still relevant. Stop once the evidence identifies the resource role; do not turn this into a broad bundle scan.
3. Keep the Monster conclusion bounded: Master DB remains the established text source in the examined data. Only run another small candidate set when it has exact Windows manifest provenance and a concrete unanswered question.
4. Preserve the evidence classes separately: Master DB text, direct CDN text/content, supporting audio/visual asset, candidate only, and unresolved.

**Exit:** each investigated family has a defensible source classification and complete provenance, or remains explicitly unresolved. Do not infer ownership from numeric or filename similarity.

### 3. Expand real Story coverage selectively

**Status:** integrated acceptance complete for the three repository samples (1001012, 1209003, 1236001); broader Story family/TruthVersion/command semantics remain partial.

Next:
- Select one additional distinct Windows Story family/ID (5222005 is a reported candidate, not a committed CI fixture).
- Run the same UnityPy → raw Story decoder → inventory acceptance with exact manifest identity, hashes, TextAsset/object name, Path ID, parser stage outcomes, and raw-byte preservation.
- Add command-specific regressions only for behaviors observed in real samples. Preserve unknown numeric command IDs and valid zero-argument commands; do not claim full semantics from command-ID presence alone.

**Exit:** a named additional sample has reproducible acceptance and clear boundaries. Do not add raw game assets to the repository without separate redistribution approval.

### 4. Complete Issue #100 — CDB Phase B research gate

**Status:** OPEN. Phase C is NOT AUTHORIZED. Kyouka Beta has no CDB reader.

- Gate 1 has independent synthetic algorithm/vector evidence from Task C; keep the limit to the stated vector/transform.
- Gate 2 has a Task D Qwen report of a Windows 10071800 `0003.cdb` replay using two implementations, with matching identities and separate RSA/AES-GCM/SQLite results. It remains RESEARCHER-REPORTED (pending maintainer replay) until an independent maintainer replay of the exact hardened candidate is completed.
- Gate 3 remains open: full schema and duplicate-aware row-multiset reconciliation against the exact decoded Windows SQLite, accounting for iOS-export provenance and lossy SQLite serialization.
- Gate 4 remains open: independent final security review of the exact candidate head.

Use [CDB_PHASE_B_STATUS.md](CDB_PHASE_B_STATUS.md) and [Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100) for acceptance details. The Kyouka-Reference candidate is research-only; no CDB code/dependency may be copied into Beta until all gates and explicit authorization are complete. `0004.cdb` and detached `.sig` remain opaque.

## Completed — do not reopen as active tasks

- **Story sample acceptance:** three repository Story samples pass integrated UnityPy/parser/inventory acceptance (PR #120, merged 1.0.77).
- **Story 1236001 DB-row comparison:** decoded TITLE/SITUATION match frozen values from the identified hashed DB row (PR #132, merged 1.0.87). CI does not query the SQLite file; this is sample-level evidence only.
- **Raw CDB Stage A implementation:** merged PR #130 (1.0.86); only live acquisition acceptance remains.
- **Delta cross-process state and content-cache identity:** PRs #117/#120 and #118 merged.
- **Historical audit defects:** see [ACTIVE_FINDINGS.md](docs/audits/ACTIVE_FINDINGS.md). Resolved findings are archived; do not recreate tickets from old reports.

## Explicitly deferred / outside scope

These are not current tasks unless the Project Lead explicitly reprioritizes them:
- A large GUI redesign, hierarchical CDN/DB folder trees, or new search surfaces without measured user need.
- Externalized/reloadable Quick Guide content (the old proposal is archived; the Quick Guide construction defect itself was fixed).
- Blanket CDN crawling or automatic full-resource downloads.
- CDB writing/signing/rebuilding, general asset editing/repacking, Apply/Replace, CAT, and game deployment.

Do not add unapproved ideas to the active queue. A new roadmap item must identify the user problem, evidence, dependency, bounded scope, and measurable exit condition.


## Sprint 0 evidence refresh (2026-12-05)

M4A live acquisition is **VERIFIED for Windows JP TruthVersion 10071800 at raw-acquisition/hash scope only**. The [2026-12-04 operator report](https://github.com/ImaterialC/Kyouka-Reference/blob/ceb660cb6ad6fea183a8176bcbf4f081a3a7d8f7/comms/2026-12-04/2026-12-04_Operator_CDB-Acquisition-Stage-A.md) records:
- `0003.cdb` SHA-256: `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473`
- `0004.cdb` SHA-256: `7411135dc23b90f6a5edf45c7678360ddc6c89b354aec4978480e2db6f0bd1b0`
- detached `0004.cdb.sig` SHA-256: `2830bebdcac6fcef426979c6b0a82d229fc4cb835cd7bca790420f9deb684e60`

This verifies acquisition and byte identity only, not CDB decoding, RSA/GCM acceptance, SQLite validity, `0004` semantics, or game/runtime acceptance.

External Story fixtures resolve through `KYOUKA_STORY_SAMPLE_DIR` or the sibling `Kyouka-Reference/sample/` directory. Beta does not commit raw game `.unity3d` fixture binaries. Antigravity dual-mode results: Mode A **498 OK, 8 skipped**; Mode B **4 OK, 0 skipped**; raw SHA-256 preserved through read-only inspection.

Expanded local ParserLab evidence (UnityPy 1.25.0, 2026-12-05): 12 Story samples/cases across prefixes `0, 1, 2, 3, 4, 5, 6, 7, 9` parsed. `UNKNOWN_112` appears 3 times in `9100312`; `UNKNOWN_122` appears 23 times in `9100312` and 11 times in `9500017`; both remain semantically unresolved. `movie_210800901.unity3d` is a direct CDN subtitle MonoBehaviour (`Elements.SubtitleData`, `recordList`, 28 Japanese lines), with no `TextAsset`; it is not a video asset.

**Gate status:** Gate 1 = **VERIFIED (synthetic vector only)**; Gate 2 = **RESEARCHER-REPORTED (pending maintainer replay)**; Gates 3 and 4 = **OPEN**; CDB Phase C = **NOT AUTHORIZED**. `0004.cdb`/detached `.sig` byte identities are acquired, but format and authenticity semantics remain **UNKNOWN**.
