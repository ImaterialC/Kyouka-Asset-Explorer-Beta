# CDB / Coneshell Phase B — Current Status

**Reviewed:** 5 December 2026  
**Issue:** [#100 — Coneshell V3 Phase B gate](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100)  
**Detailed research entry:** [CDB 10071800 research gate brief](docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md)

> Read this file only for CDB/Coneshell work. Do not load the historical source reports or legacy synthesis unless a specific evidence question requires them.

## Product boundary

Kyouka's job is original-source CDN datamining: discover exact manifest rows, preview a bounded set, download the original bytes, inspect supported formats, and retain provenance for downstream work. SQL exports, public mirrors, filename matches, and numeric correlations are comparison evidence; they do not replace acquisition and inspection of the original CDN resource.

Kyouka must not replace this goal with a static DB dump/export shortcut. It also must not grow a CDB writer, signer, edit/repack, Apply/Replace, or game-deployment path. Story editing remains in Misora-Editor; translation/runtime and asset-swap application remain downstream in PriconneRe-TL.

## Current Kyouka capability

**Stage A — raw CDB acquisition is implemented** in merged PR #130 (application 1.0.86). The application:
- discovers manifest-backed `.cdb` targets and matching `.cdb.sig` companions;
- previews a bounded target set;
- downloads original bytes with exact declared-size and manifest field-2 content-MD5 verification (the field-3 pool token remains separate);
- records actual local size, MD5, SHA-256, and manifest provenance atomically;
- keeps CDB/.sig opaque and does not dispatch them to UnityPy or Parser Lab.

**Live acceptance remains pending:** record a Kyouka-run live download against a current platform/TruthVersion manifest, including the exact manifest name/path, pool token, expected size/MD5, actual size/MD5/SHA-256, and byte preservation. CI and Qwen's separate download report are not substitutes for this Kyouka acceptance run.

**CDB Phase C1 — read-only Coneshell V3 reader integrated (1.0.97, authorized 2026-12-05):** `src/coneshell_v3.py` (with `THIRD_PARTY_NOTICES.md` for `LukeFZ/LibConeshell` commit `d73320b1`) is integrated into Parser Lab (`src/parser_lab.py`) and CLI (`src/cli.py` `--inspect-cdb` / `--validate-sample`), including all five Gate-4 P2 hardening fixes (`QWEN-G4-01`..`05`) and lazy `cryptography` import. `0004.cdb` (`76 4E 6F B8`), V2 (`0x02007ADA`), detached `.sig`, and any CDB writer, signer, repacker, or SQLite-to-CDB rebuild remain **NOT IMPLEMENTED / UNSUPPORTED**.

## Platform identities — keep separate

Qwen's reported JP 10071800 platform rows differ:

| Platform | `0003.cdb` size | Manifest MD5 | Pool token |
|---|---:|---|---|
| iOS | 30,409,188 | `70030f0182609d42e5ed6981a2003c7c` | `09a0933e0a0055cd` |
| Windows | 30,506,739 | `94cbee8de322e37c14764107de642741` | `d2bfbf1836a4f5bb` |

These are different platform-specific resources, not an unresolved conflict. Never use iOS/Android hashes to validate a Windows download. Resolve each identity from the actual live manifest before accepting a new run.

`0004.cdb` and its detached `.sig` are separate opaque investigations. Do not infer protocol version from filename suffix; do not route any CDB through UnityPy.

## Phase B gates — adjudicated evidence

| Gate | Current status | What is established / what remains |
|---|---|---|
| 1. Certificate-to-PEM algorithm/vector | **VERIFIED at research/vector level** | Task C GPT, Mistral, and Qwen independently checked the synthetic 472-byte certificate transform / 451-byte PEM semantics against pinned source using separate implementations and cryptographic checks. This is algorithm-level synthetic evidence, not universal retail-certificate compatibility. The candidate package's own reverse-transform round-trip fixture is not an independent golden vector by itself. |
| 2. Exact Windows 10071800 `0003.cdb` replay | **RESEARCHER-REPORTED (pending maintainer replay)** | Task D Qwen reports original Windows CDN acquisition, matching input/output identities, separate RSA and AES-GCM success, and SQLite `quick_check=ok`. GPT/Mistral could not acquire the binary; the maintainer has not independently replayed the exact binary through the hardened candidate. Keep the result researcher-reported until that independent run exists. |
| 3. Full SQL reconciliation | **OPEN** | No full schema and duplicate-aware row-multiset comparison against the exact decoded Windows SQLite. The published SQL exports are iOS-derived and lose some SQLite storage-class distinctions. |
| 4. Independent final security review | **OPEN** | An independent reviewer must audit the exact final hardened candidate head after evidence and CI are complete. |

**Phase B Gate disposition (2026-12-05):** Owner formally authorized Phase C1 (`1.0.97`) on `2026-12-05` after Gate 3 and Gate 4 completion. Read-only Coneshell V3 (`0x03007ADA` / `DA 7A 00 03`) integration is implemented in `1.0.97` with `QWEN-G4-01`..`05` hardening. No CDB writer, signer, repacker, `0004.cdb` parser, or `.sig` verifier is authorized or implemented.

## Research-only candidate

The hardened Coneshell candidate was merged by PR #8 into [Kyouka-Reference `sandbox/coneshell-v3/`](https://github.com/ImaterialC/Kyouka-Reference/tree/ceb660cb6ad6fea183a8176bcbf4f081a3a7d8f7/sandbox/coneshell-v3). Synchronized exact-head synthetic CI [47431118988](https://github.com/ImaterialC/Kyouka-Reference/actions/runs/47431118988) passed Windows and Ubuntu; it remains research-only and is not integrated into Beta. The candidate includes:
- staged SQLite output hashing before promotion;
- conservative workspace preflight;
- rejection of non-regular/FIFO inputs and changed file identity;
- a complete-result requirement for expected size, manifest MD5, and input SHA-256.

These synthetic checks validate the candidate's tested safety behaviors, not the retail Windows CDB replay or Kyouka Beta integration. The exact Task D Windows sample still needs independent maintainer reproduction; Gate 3 and Gate 4 remain open.

## Gate 3 comparison constraints

Task E identified 2,030 SQL export files (2,024 hash-named and six ordinary named exports). The exports are iOS-derived; the exporter can lose distinctions such as NULL vs empty text, integral REAL vs INTEGER, numeric-looking TEXT, embedded quotes, and BLOB handling. A proper comparison must:
- state explicitly that it compares Windows-decoded SQLite with iOS-derived SQL exports;
- preserve NULL, TEXT, BLOB, INTEGER, REAL and duplicate-row multiplicity;
- separate genuine data mismatch from known exporter serialization loss;
- report unresolved tables rather than inferring coverage from file/table counts.

Keep original CDB/SQLite bytes, proprietary DLLs, and game-derived tally/certificate material external unless redistribution permission is established.

## Required read order

1. This file.
2. [Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100) for current acceptance wording.
3. [Current CDB research gate brief](docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md).
4. [Legacy detailed source synthesis](docs/research/archive/2026-12-04/CDB_10071800_RESEARCH_SYNTHESIS_LEGACY_2026-12-03.md) only for source-level historical evidence.
5. [Original Task C–E reports](docs/research/archive/2026-12-04/) only when resolving a specific report-level claim.


## Sprint 0 evidence refresh (2026-12-05)

M4A live acquisition is **VERIFIED for Windows JP TruthVersion 10071800 at raw-acquisition/hash scope only**. The [2026-12-04 operator report](https://github.com/ImaterialC/Kyouka-Reference/blob/ceb660cb6ad6fea183a8176bcbf4f081a3a7d8f7/comms/2026-12-04/2026-12-04_Operator_CDB-Acquisition-Stage-A.md) records:
- `0003.cdb` SHA-256: `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473`
- `0004.cdb` SHA-256: `7411135dc23b90f6a5edf45c7678360ddc6c89b354aec4978480e2db6f0bd1b0`
- detached `0004.cdb.sig` SHA-256: `2830bebdcac6fcef426979c6b0a82d229fc4cb835cd7bca790420f9deb684e60`

This proves acquisition and byte identity only, not CDB decoding, RSA/GCM acceptance, SQLite validity, `0004` semantics or game/runtime acceptance.

**Phase C1 status (1.0.97):** Read-only Coneshell V3 (`0x03007ADA`) reader integrated in Beta (`src/coneshell_v3.py`, `src/parser_lab.py`, `src/cli.py`). `0004.cdb` (`76 4E 6F B8`) and detached `.sig` remain **UNSUPPORTED** (only structural header/paging observations exist; no decoder or writer).
