# CDB 10071800 — Current Research Gate Brief

**Status snapshot:** 4 December 2026  
**Application:** Kyouka Asset Explorer Beta 1.0.87  
**Canonical active gate:** [Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100)  
**First read:** [CDB_PHASE_B_STATUS.md](../../CDB_PHASE_B_STATUS.md)

This file is a short CDB-specific entry point, not a second full research notebook. Use the root status file for current gate decisions; use the linked historical source synthesis only when a source-level detail or prior experiment must be revisited.

## Current findings

- **Stage A in Kyouka Beta:** raw manifest-backed `.cdb` and matching `.cdb.sig` acquisition is implemented by merged PR #130 (1.0.86). It preserves raw bytes, verifies declared size and manifest field-2 MD5, and writes SHA-256 provenance. Kyouka-run live CDN acquisition acceptance is still pending. CDB remains opaque to Parser Lab.
- **Platform identity:** the JP iOS 10071800 `0003.cdb` row reported by Qwen (30,409,188 bytes, MD5 `70030f0182609d42e5ed6981a2003c7c`, pool `09a0933e0a0055cd`) and the Windows row used in Task D (30,506,739 bytes, MD5 `94cbee8de322e37c14764107de642741`, pool `d2bfbf1836a4f5bb`) are different platform-specific objects, not conflicting identities. Never use one platform's hash to validate another.
- **Gate 1 — algorithm/vector:** independently corroborated synthetic certificate-to-PEM transform evidence exists from Task C. It proves the stated transform semantics, not universal retail certificate compatibility. The Qwen candidate's own reverse-transform fixture is not an independent golden vector by itself.
- **Gate 2 — Windows 0003 sample:** Task D Qwen reports a direct CDN acquisition and two implementations with matching raw input/output identities, separate RSA and AES-GCM outcomes, and SQLite `quick_check=ok`. This remains **researcher-reported**: GPT/Mistral were blocked before acquisition and the maintainer has not independently rerun the exact binary through the hardened candidate.
- **Gate 3 — full SQL reconciliation:** OPEN. Compare the exact decoded Windows SQLite against the 2,024 hashed exports and six named SQL exports. Exports are iOS-derived and can lose SQLite type distinctions; preserve NULL, TEXT, BLOB, INTEGER, REAL, and duplicate multiplicity.
- **Gate 4 — final security review:** OPEN. Independently review the exact final candidate head, not a superseded draft or synthetic test result.

**Decision:** Phase B remains OPEN. Phase C is NOT AUTHORIZED. Kyouka Beta has no CDB reader, writer, signer, editor, rebuilder, repacker, or runtime asset-swap acceptance.

## Research-only candidate

[Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8) remains open and unmerged at `528bbf3107b657e8790e36c8f819bb2ce73e371c`. Its synthetic Windows/Ubuntu CI passed 34 Windows tests (one FIFO-only skip) and 35 Ubuntu tests. It adds fail-closed identity checks, staged-output hash verification, conservative workspace preflight, and regular-file/identity checks. These are candidate-level results only: they do not close Gate 2, Gate 3, or Gate 4 and do not add a Beta capability.

## Read deeper only when needed

- [Legacy CDB source synthesis and prior evidence](archive/2026-12-04/CDB_10071800_RESEARCH_SYNTHESIS_LEGACY_2026-12-03.md)
- [Immutable Task C–E source reports](archive/2026-12-04/)
- [Root Phase B gate/status and exact acceptance conditions](../../CDB_PHASE_B_STATUS.md)
