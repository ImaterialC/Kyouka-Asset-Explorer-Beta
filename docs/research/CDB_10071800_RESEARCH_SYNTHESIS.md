# CDB 10071800 — Current Research Gate Brief

**Status snapshot:** 5 December 2026  
**Application:** Kyouka Asset Explorer Beta 1.0.88 (PR #134 proposes 1.0.89)  
**Canonical active gate:** [Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100)  
**First read:** [CDB_PHASE_B_STATUS.md](../../CDB_PHASE_B_STATUS.md)

This file is a short CDB-specific entry point, not a second full research notebook. Use the root status file for current gate decisions; use the linked historical source synthesis only when a source-level detail or prior experiment must be revisited.

## Current findings

- **Stage A in Kyouka Beta:** raw manifest-backed `.cdb` and matching `.cdb.sig` acquisition is implemented by merged PR #130 (1.0.86). It preserves raw bytes, verifies declared size and manifest field-2 MD5, and writes SHA-256 provenance. M4A Stage A live acquisition is VERIFIED for Windows TruthVersion 10071800 at raw-acquisition/hash scope only; see the hash evidence below. CDB remains opaque to Parser Lab.
- **Platform identity:** the JP iOS 10071800 `0003.cdb` row reported by Qwen (30,409,188 bytes, MD5 `70030f0182609d42e5ed6981a2003c7c`, pool `09a0933e0a0055cd`) and the Windows row used in Task D (30,506,739 bytes, MD5 `94cbee8de322e37c14764107de642741`, pool `d2bfbf1836a4f5bb`) are different platform-specific objects, not conflicting identities. Never use one platform's hash to validate another.
- **Gate 1 — algorithm/vector:** independently corroborated synthetic certificate-to-PEM transform evidence exists from Task C. It proves the stated transform semantics, not universal retail certificate compatibility. The Qwen candidate's own reverse-transform fixture is not an independent golden vector by itself.
- **Gate 2 — Windows 0003 sample:** Task D Qwen reports a direct CDN acquisition and two implementations with matching raw input/output identities, separate RSA and AES-GCM outcomes, and SQLite `quick_check=ok`. This remains **RESEARCHER-REPORTED (pending maintainer replay)**: GPT/Mistral were blocked before acquisition and the maintainer has not independently rerun the exact binary through the hardened candidate.
- **Gate 3 — full SQL reconciliation:** OPEN. Compare the exact decoded Windows SQLite against the 2,024 hashed exports and six named SQL exports. Exports are iOS-derived and can lose SQLite type distinctions; preserve NULL, TEXT, BLOB, INTEGER, REAL, and duplicate multiplicity.
- **Gate 4 — final security review:** OPEN. Independently review the exact final candidate head, not a superseded draft or synthetic test result.

**Decision:** Phase B remains OPEN. Phase C is NOT AUTHORIZED. Kyouka Beta has no CDB reader, writer, signer, editor, rebuilder, repacker, or runtime asset-swap acceptance.

## Research-only candidate

The hardened read-only candidate was merged into Kyouka-Reference `sandbox/coneshell-v3/` by PR #8. Synchronized exact-head CI [47431118988](https://github.com/ImaterialC/Kyouka-Reference/actions/runs/47431118988) passed Windows and Ubuntu. It remains research-only: candidate CI does not close Gate 2, Gate 3, or Gate 4 and adds no Beta capability.

## Read deeper only when needed

- [Legacy CDB source synthesis and prior evidence](archive/2026-12-04/CDB_10071800_RESEARCH_SYNTHESIS_LEGACY_2026-12-03.md)
- [Immutable Task C–E source reports](archive/2026-12-04/)
- [Root Phase B gate/status and exact acceptance conditions](../../CDB_PHASE_B_STATUS.md)


## Sprint 0 evidence refresh (2026-12-05)

M4A live acquisition is **VERIFIED for Windows JP TruthVersion 10071800 at raw-acquisition/hash scope only**. The [2026-12-04 operator report](https://github.com/ImaterialC/Kyouka-Reference/blob/ceb660cb6ad6fea183a8176bcbf4f081a3a7d8f7/comms/2026-12-04/2026-12-04_Operator_CDB-Acquisition-Stage-A.md) records:
- `0003.cdb` SHA-256: `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473`
- `0004.cdb` SHA-256: `7411135dc23b90f6a5edf45c7678360ddc6c89b354aec4978480e2db6f0bd1b0`
- detached `0004.cdb.sig` SHA-256: `2830bebdcac6fcef426979c6b0a82d229fc4cb835cd7bca790420f9deb684e60`

This proves acquisition and byte identity only, not CDB decoding, RSA/GCM acceptance, SQLite validity, `0004` semantics or game/runtime acceptance.

External Story fixtures resolve via `KYOUKA_STORY_SAMPLE_DIR` or sibling `Kyouka-Reference/sample/`; Beta does not commit raw game `.unity3d` binaries. Antigravity validation: Mode A **498 OK, 8 skipped**; Mode B **4 OK, 0 skipped**; raw SHA-256 preserved. Expanded local ParserLab inspection with UnityPy 1.25.0 parsed 12 Story samples/cases across prefixes `0, 1, 2, 3, 4, 5, 6, 7, 9`. `UNKNOWN_112`: 3× in `9100312`; `UNKNOWN_122`: 23× in `9100312`, 11× in `9500017` (semantics unresolved). `movie_210800901.unity3d` is a direct CDN subtitle MonoBehaviour, `Elements.SubtitleData.recordList`, with 28 Japanese lines and no `TextAsset`.

**Gate status:** Gate 1 = **VERIFIED (synthetic vector only)**; Gate 2 = **RESEARCHER-REPORTED (pending maintainer replay)**; Gates 3 and 4 = **OPEN**; CDB Phase C = **NOT AUTHORIZED**. `0004.cdb`/detached `.sig` have acquired-byte hashes, but format and authenticity semantics remain **UNKNOWN**.
