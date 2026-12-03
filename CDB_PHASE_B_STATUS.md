# CDB / Coneshell Phase B — Current Status

**Last updated:** 4 December 2026  
**Project:** Kyouka Asset Explorer Beta  
**Gate:** [Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100)  
**Full evidence:** [docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md](docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md)

> AI agents working on Master DB, CDB, Coneshell, or CDN source discovery must read this file first. Do not rely on chat history or the separate Kyouka-Reference repository as the only handoff.

## Product objective — preserve the actual mining task

Kyouka's job is to discover and acquire the **original game resources from the CDN**, retain their raw bytes, inspect them, and establish reliable provenance for downstream translation and asset-swap work.

Do not replace that objective with:
- a static SQL/database dump or table export instead of acquiring the original CDN CDB;
- spreadsheet-style ID/filename matching presented as proof of source ownership;
- a search/export-only shortcut that loses the original resource, its bytes, or its provenance.

SQL exports, public database mirrors, and filename matches may be useful comparison evidence. They are not substitutes for proving what the actual CDN resource contains. Keep manifest identity, CDN pool token, content MD5, downloaded-file hashes, and decoded-output hashes distinct.

## Current Kyouka status

**CDB reader: NOT IMPLEMENTED in Kyouka Beta.** No CDB reader, writer, signer, rebuilder, edit/repack path, or runtime asset-swap acceptance has been integrated. Do not add a CDB dependency or route CDB through UnityPy while Phase B remains open.

`0003.cdb` and `0004.cdb` are separate investigations. Do not infer a protocol version from the filename. `0004.cdb` and its detached `.sig` remain opaque; no support is established.

## Research-only Coneshell V3 candidate

The hardened candidate is isolated in [Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8), not in this application repository.

- Exact candidate head: `528bbf3107b657e8790e36c8f819bb2ce73e371c`.
- Exact-head CI: [run 47189613762](https://github.com/ImaterialC/Kyouka-Reference/actions/runs/47189613762).
- Ubuntu: 35 tests passed. Windows: 34 tests passed, 1 FIFO-only test skipped because `os.mkfifo` is unavailable there. Compile and all seven package SHA-256 checks passed on both platforms.
- Four P1 hardening fixes: verify staged output bytes before promotion; preflight conservative workspace allocation; reject non-regular/FIFO and changed-identity inputs; require size + manifest MD5 + input SHA-256 before reporting a complete extraction.

These results validate the **synthetic research candidate and its cross-platform test suite only**. They do not independently reproduce a retail Windows CDB or establish a Kyouka feature. PR #8 remains separate from Kyouka Beta.

### Qwen2 source/security audit

The separate [Qwen2 Coneshell V3 code audit](https://github.com/ImaterialC/Kyouka-Reference/blob/main/Coneshell_V3_Qwen2_Code_Audit.md) is the detailed source-level review of the prototype. It identified fail-open expected-hash/RSA outcomes, output written before all validation gates, unbounded LZ4 expansion, a signed-prefix mismatch, incomplete path/overwrite protections, and certificate-to-PEM parity gaps. The research candidate later added several hardening fixes, but those synthetic tests do not close the independent certificate-vector or real Windows binary-replay gates below.

## Phase B remains OPEN — Phase C is NOT AUTHORIZED

All gates below must pass before reader integration is proposed:

1. **Independent certificate vector:** produce a fixed certificate/PEM golden vector using the pinned C# source or a genuinely independent implementation. The candidate's self-generated reverse-transform fixture is not independent proof.
2. **Real Windows sample replay:** independently obtain the exact TruthVersion `10071800` Windows `0003.cdb` and its 524-byte tally / 472-byte certificate. Verify input size, manifest MD5, input SHA-256, RSA signature, AES-GCM authentication, SQLite `quick_check`, and decoded-output SHA-256 separately. Qwen's identities remain **RESEARCHER-REPORTED** until reproduced:
   - size: `30,506,739` bytes
   - MD5: `94cbee8de322e37c14764107de642741`
   - input SHA-256: `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473`
   - output SHA-256: `e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d`
3. **Full SQL reconciliation:** compare all 2,024 hashed SQLite tables with the 2,024 hashed SQL exports and six named exports. Compare schema and row multisets, preserving NULLs, SQLite storage classes, and duplicate rows; do not infer equality from row counts.
4. **Independent review:** obtain a separate source/security review of the exact final candidate head after all evidence and CI are complete.

Keep actual game bytes and game-derived tally material external unless redistribution permission is established. A CDN/DNS failure is an access limitation, not proof that a resource is absent.

## Required read order

1. This root-level status file.
2. [Full CDB 10071800 research synthesis](docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md).
3. [Issue #100 acceptance gates](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100).
4. Review [Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8) and the linked Qwen2 audit only when examining the isolated candidate. Their existence does not authorize copying it into Kyouka Beta.

**Decision:** Continue read-only research and independent reproduction. Do not start Phase C, add CDB reader code/dependencies to Kyouka Beta, or imply writer/repack/runtime support.
