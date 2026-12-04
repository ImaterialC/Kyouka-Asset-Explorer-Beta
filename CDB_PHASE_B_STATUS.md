# CDB / Coneshell Phase B — Current Status

**Last updated:** 4 December 2026  
**Project:** Kyouka Asset Explorer Beta  
**Gate:** [Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100)  
**Full evidence:** [CDB 10071800 research synthesis](docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md)  
**Parallel-agent adjudication:** [Parallel research reconciliation](docs/research/PARALLEL_RESEARCH_RECONCILIATION_2026-12-04.md)

> AI agents working on Master DB, CDB, Coneshell, or CDN source discovery must read this file first. Do not rely on chat history or the separate Kyouka-Reference repository as the only handoff.

## Product objective — preserve the actual mining task

Kyouka's job is to discover and acquire the **original game resources from the CDN**, retain their raw bytes, inspect them, and establish reliable provenance for downstream translation and asset-swap work.

Do not replace that objective with:
- a static SQL/database dump or table export instead of acquiring the original CDN CDB;
- spreadsheet-style ID/filename matching presented as proof of source ownership;
- a search/export-only shortcut that loses the original resource, its bytes, or its provenance.

SQL exports, public database mirrors, and filename matches may be useful comparison evidence. They are not substitutes for proving what the actual CDN resource contains. Keep manifest identity, CDN pool token, content MD5, downloaded-file hashes, and decoded-output hashes distinct.

## Current Kyouka status

**Stage A — raw CDB acquisition is implemented in merged PR #130 (application 1.0.86).** Kyouka resolves current asset-manifest rows for the masterdata CDB naming family and matching .cdb.sig companions, previews a bounded set, downloads original bytes with exact declared-size + field-2 content-MD5 verification, and records SHA-256 + provenance atomically. Exact-head Windows/Ubuntu CI passed. This is acquisition only: no CDB dependency, decryption, SQLite parser, signature verification, or UnityPy dispatch. **Real-world acceptance remains pending:** no Kyouka-run live acquisition report and actual CDN binary SHA-256 have been recorded here. Do not confuse Stage A implementation/CI with proof of a successful live download.

**Reader/writer boundary remains unchanged.** A future, separately gated Stage B read-only reader may decrypt and verify; Kyouka still stops before editing/repacking/signature generation. Those write functions belong to a separate downstream CDB CAT/editor. Runtime CDB signature verification and the proposed replacement-swap path remain unresolved until real game/binary evidence exists.

**CDB reader: NOT IMPLEMENTED in Kyouka Beta.** No CDB reader, writer, signer, rebuilder, edit/repack path, or runtime asset-swap acceptance has been integrated. Stage A is permitted because it only acquires raw files via the existing asset-manifest downloader; the reader research gate remains separate. Never route CDB through UnityPy.

0003.cdb and 0004.cdb are separate investigations. Do not infer a protocol version from the filename. 0004.cdb and its detached .sig remain opaque; no support is established.

**Pinned-row conflict requiring live resolution:** this handoff also supplies a JP 10071800 snapshot for a/masterdata_master_0003.cdb as 30,409,188 bytes / MD5 `70030f0182609d42e5ed6981a2003c7c` / pool token `09a0933e0a0055cd`. The Task D report below records a Windows row for the same filename/version as 30,506,739 bytes / MD5 `94cbee8de322e37c14764107de642741` / pool token `d2bfbf1836a4f5bb`. These identities conflict and must not be silently reconciled or treated as one binary. Stage A must record the actual live manifest name, platform, TruthVersion, field-2 MD5, pool token, size, and downloaded SHA-256; use the actual row returned by the live index. The 0004 and .sig identities also require live confirmation.


## Research-only Coneshell V3 candidate

The hardened candidate is isolated in [Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8), not in this application repository.

- Exact candidate head: 528bbf3107b657e8790e36c8f819bb2ce73e371c.
- Exact-head synthetic CI: [run 47189613762](https://github.com/ImaterialC/Kyouka-Reference/actions/runs/47189613762).
- Ubuntu: 35 tests passed. Windows: 34 tests passed, 1 FIFO-only test skipped because os.mkfifo is unavailable there. Compile and all seven package SHA-256 checks passed on both platforms.
- Four P1 hardening fixes: verify staged output bytes before promotion; preflight conservative workspace allocation; reject non-regular/FIFO and changed-identity inputs; require size + manifest MD5 + input SHA-256 before reporting a complete extraction.

These CI results validate the **synthetic research candidate and its cross-platform test suite**. They do not establish a Kyouka feature. The Task D real-sample replay below is a separate sample-specific result.

### Task C — independent certificate vector

**Gate 1: VERIFIED for the independent synthetic certificate-to-PEM golden-vector requirement.**

The three Task C reports independently agree with pinned LukeFZ/LibConeshell source on the 472-byte certificate transform, the 451-byte PEM output, and the RSA prehash semantics. Separate implementations and verification tooling were used, including C11/OpenSSL/Go and independent Python/cryptographic implementations. The synthetic vector is not a retail certificate; it proves the transform and test-signature path, not universal retail compatibility.

### Task D — real Windows 10071800 0003.cdb replay

**Gate 2: VERIFIED for this exact Windows sample by the Task D Qwen dual-implementation replay report.**

The report records:
- Windows manifest row: a/masterdata_master_0003.cdb, size 30,506,739 bytes, field-2 MD5 94cbee8de322e37c14764107de642741, pool token d2bfbf1836a4f5bb.
- Input SHA-256: 6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473.
- Decrypted SQLite size: 112,132,096 bytes; output SHA-256 e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d.
- RSA-2048 PKCS#1 v1.5/SHA-1 verification and AES-128-GCM authentication passed as separate checks.
- SQLite PRAGMA quick_check returned ok; page size 4096; page count 27,376; 2,024 hashed v1_ tables plus sqlite_stat1.
- Two implementations reportedly processed the same original CDN bytes: the hardened candidate using cryptography 42.0.5 and a separate clean-room port using pycryptodome 3.20.0, raw RSA modular exponentiation, and an independent raw-LZ4 decoder. Their cryptographic parameters and decoded output hash matched.

GPT and Mistral Task D runs were blocked before acquisition by their runtime access/tool limitations. They did not produce contradictory results. The current maintainer runtime also could not independently retrieve the CDN manifest through its available web retrieval path; no maintainer-side replay is claimed here. The original CDB and game-derived tally/certificate remain external and were not committed.

The reported candidate run used cryptography 42.0.5 although the candidate package pins 46.0.4. Preserve this environment deviation in any rerun.

## Phase B gate table — current adjudication

| Gate | Status | Evidence / remaining boundary |
|---|---|---|
| 1. Independent certificate-to-PEM vector | **VERIFIED** | Task C independent synthetic vectors, pinned-source parity, and separate PEM/RSA verification. Retail certificate bytes are covered by Task D's real sample verification, not by the synthetic fixture. |
| 2. Real Windows 10071800 0003.cdb replay | **VERIFIED** | Task D Qwen reports original CDN acquisition and two implementations with matching input/output identities, RSA, AES-GCM, and SQLite checks. No second GPT/Mistral replay due access blockers. |
| 3. Full SQL export reconciliation | **OPEN** | No real schema and row-multiset reconciliation against the exact decoded Windows SQLite output. The pinned SQL exports are iOS-derived and lossy for some SQLite storage classes. |
| 4. Independent final candidate security review | **OPEN** | Review the exact final hardened candidate head after all evidence and CI are complete; do not treat the real-sample replay as a substitute for a security audit. |

**Phase B remains OPEN. Phase C is NOT AUTHORIZED.** Gates 1 and 2 have evidence for the stated vector/sample. Gates 3 and 4 remain mandatory before Phase B can close.

## Gate 3 — SQL export reconciliation constraints

Task E established 2,030 SQL export files: 2,024 hash-named exports and six ordinary named exports. The six names are not proven to correspond one-to-one with six additional SQLite tables.

The exporter source fetches an iOS Master Data manifest and serializes SQLite values lossily in some cases, including NULL-to-empty-string collapse, integral REAL to integer literals, numeric-looking TEXT emitted unquoted, unescaped embedded quotes, and BLOB serialization as quoted text. sqlite_stat1 is skipped. Therefore:
- a full comparison must state that it is Windows-decoded SQLite versus iOS-derived SQL exports;
- a mismatch may reflect platform divergence or export serialization loss, not necessarily a decryption defect;
- NULL, TEXT, BLOB, INTEGER, REAL, and duplicate multiplicity must not be silently normalized;
- synthetic helper validation is not real database reconciliation.

The exact decoded SQLite output must be made available to a controlled reconciliation run by its SHA-256 identity. Keep the original CDB, decoded SQLite, and game-derived tally material external unless redistribution permission is established.

## Required read order

1. This file.
2. [Parallel research reconciliation](docs/research/PARALLEL_RESEARCH_RECONCILIATION_2026-12-04.md).
3. [Full CDB 10071800 research synthesis](docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md).
4. [Issue #100 acceptance gates](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100).
5. Review [Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8) and the linked Qwen2 audit only when examining the isolated candidate. Their existence does not authorize copying it into Kyouka Beta.

**Decision:** Continue read-only research and independent security/reconciliation work. Do not start Phase C, add CDB reader code/dependencies to Kyouka Beta, or imply writer/repack/runtime support.
