# CDB 10071800 — Research synthesis and red-team assessment

**Audit date:** 3 December 2026  
**Repository:** ImaterialC/Kyouka-Asset-Explorer-Beta  
**Purpose:** Preserve the combined Qwen binary report, independent GPT source-level red-team review, and maintainer-side verification without conflating their evidence levels.

## 1. Executive conclusion

The Coneshell V3 0003.cdb reader route is now supported by three distinct strands:

1. Pinned public source code implements VFS/CDB V2 and V3 decryption, including separate embedded RSA publisher-signature verification and AES-GCM authenticated decryption.
2. Qwen1 reports a successful real Windows TruthVersion 10071800 0003.cdb download, V3 decryption, SQLite quick_check=ok, and embedded RSA signature verification.
3. An independent GPT red-team review confirms the source-level interpretation and explicitly states it did not independently run the current 0003 or 0004 binaries.

The project lead independently inspected the cited source code and re-opened the live JP version endpoint. The project lead's direct download attempts for the binary and database mirror failed in this runtime. Therefore, Qwen's binary result remains **researcher-reported pending a rerunnable script and independent replay**. This is not yet a Kyouka capability.

0004.cdb and 0004.cdb.sig remain opaque. No public writer/rebuilder or game-consumable rebuild path has been demonstrated. The retail client's enforcement behavior for modified CDB files remains unknown until tested.

## 2. Current live metadata

The live JP endpoint, opened 3-Dec-2026, returns:

- TruthVersion: 10071800
- hash: 70030f0182609d42e5ed6981a2003c7c
- PrefabVer: 10046900

The endpoint hash matches the iOS 0003 field-2 content MD5 in Qwen's platform table. Do not reuse it as a Windows or Android checksum.

The live public DB directory was rechecked on 3-Dec-2026:

- redive_jp.db: modified 30-Nov-2026 11:01; listed size 112,132,096 bytes.
- redive_jp.db.br: modified 30-Nov-2026 11:02; listed size 18,623,597 bytes.

The uncompressed mirror size equals the size of Qwen's reported decrypted Windows SQLite output. The mirror bytes could not be downloaded and hashed in the project-lead runtime. Equal file size is correlation, not proof of byte equality or provenance.

Qwen's later-version probes returned HTTP 403. That response alone does not prove the probed versions do not exist; it can also reflect access-control or CDN behavior. The live version endpoint value is the reliable observation recorded here.

## 3. Platform-specific manifest identity reported by Qwen

Qwen reports distinct manifest content hashes and pool tokens for each platform at the same TruthVersion. The following values come from Qwen1's manifest retrieval and have not been independently re-fetched by the project lead.

| Platform | Resource | Expected bytes | Content MD5 (field 2) | Pool token (field 3) |
| :--- | :--- | ---: | :--- | :--- |
| iOS | 0003.cdb | 30,409,188 | 70030f0182609d42e5ed6981a2003c7c | 09a0933e0a0055cd |
| Android | 0003.cdb | 30,314,331 | b04b748d619f27e66825974a0e1e1eb8 | b1c77abb1f19337b |
| Windows | 0003.cdb | 30,506,739 | 94cbee8de322e37c14764107de642741 | d2bfbf1836a4f5bb |
| iOS | 0004.cdb | 112,844,800 | cb9938046b2f08303502fe1a3f177168 | 857a740bd1113507 |
| Android | 0004.cdb | 112,844,800 | 1ca69e3296c02400959c430e1991f9b0 | be11bf76daced614 |
| Windows | 0004.cdb | 112,844,800 | e765d259971a0a11e0a21588a90b2c2c | 4c9166bd3ce53d0e |
| iOS | 0004.cdb.sig | 256 | 3b049863334904e9cc6bfe7998eb768b | 30abb23d2457dca9 |
| Android | 0004.cdb.sig | 256 | 4583132ef8133e544f60d55fc8bf7255 | b4e6ccca565ded1e |
| Windows | 0004.cdb.sig | 256 | d6846173542abd47ac4d50be88b6d9de | 9b3db2c03eff28d1 |

Record platform, TruthVersion, manifest path, expected size, field-2 content MD5, field-3 pool token, and downloaded SHA-256 separately for every sample. A matching filename or TruthVersion does not identify identical bytes across platforms.

## 4. Qwen-reported Windows 0003.cdb experiment

Qwen1 reports the following exact results for Windows 10071800 a/masterdata_master_0003.cdb:

| Stage | Qwen-reported result |
| :--- | :--- |
| Downloaded size | 30,506,739 bytes |
| Input MD5 | 94cbee8de322e37c14764107de642741 |
| Input SHA-256 | 6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473 |
| Header magic | DA 7A 00 03 (Coneshell V3) |
| Decrypted size | 112,132,096 bytes |
| Output SHA-256 | e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d |
| SQLite | Header present; PRAGMA quick_check=ok; page size 4096; 27,376 pages |
| Schema | 2,024 obfuscated v1_<hash> tables plus sqlite_stat1 |
| Embedded signature | RSA-2048 PKCS#1 v1.5 / SHA-1 verification reported valid |
| Table comparison | unit_comments 4,659 rows; 13 table row-count matches reported; full-table equality not completed |

Qwen reports the Windows input size and MD5 match its Windows manifest row. Its decryption implementation is described as a clean-room Python port using V3 preprocessing, derived AES-128-GCM parameters, LZ4 block decompression, and embedded RSA verification.

**Reproducibility gap:** Qwen1 did not include the exact executable Python script as a checked-in or independently rerunnable artifact. Obtain the script, pinned dependency versions, complete command line, intermediate values, and test vectors before treating this as a production conformance baseline. The Qwen report states full-table equality was not completed because of CDN throttling/session resets.

Do not commit proprietary game CDB/SQLite bytes, proprietary DLLs, or game-derived tally material solely to make a test convenient. Keep actual game samples external and identify them by manifest metadata and cryptographic hashes.

## 5. 0004.cdb and .sig: separate opaque investigation

Qwen reports that the first 4 KiB of Windows 0004.cdb begins with 76 4E 6F B8, not Coneshell V2/V3 VFS magic. The remaining structure, cipher, key derivation, and semantic role are unknown. Do not route it through a V2/V3 decoder or infer Coneshell V4 from its filename.

Qwen reports the Windows companion .sig is 256 bytes, MD5 d6846173542abd47ac4d50be88b6d9de, and high entropy. This is consistent with a signature-sized binary but does not prove its algorithm, key, signed payload, or relationship to 0004. The retail client's use of this companion remains unknown. Preserve the original bytes and metadata; do not discard or regenerate them.

## 6. Independent source-level red-team comparison

The independent GPT red-team report agrees with the source-level conclusions below. It explicitly says it did not execute the current 0003/0004 binaries, so this is corroboration of source interpretation, not independent verification of Qwen's output hashes.

### 6.1 LukeFZ/LibConeshell

Pinned source: [LukeFZ/LibConeshell commit d73320b1183b6e6b7c5535734f0498bbcc7dc0e1](https://github.com/LukeFZ/LibConeshell/tree/d73320b1183b6e6b7c5535734f0498bbcc7dc0e1).

- ConeshellV2.cs implements VFS header magic 0x02007ADA, parses GCM parameters and the embedded 256-byte signature, verifies the publisher RSA signature when enabled, then authenticates/decrypts AES-GCM and applies LZ4 decompression when indicated.
- ConeshellV3.cs checks VFS magic 0x03007ADA, performs V3-specific preprocessing, derives the V3 public key from supplied certificate material when signature verification is enabled, then invokes the shared VFS decoder.
- Message-protocol magic and VFS magic are distinct. Message-protocol documentation alone is not proof of a VFS reader.
- The pinned repository contains LICENSE.txt with an MIT license. Preserve the full notice if code is reused.

### 6.2 PCRCalculator

Pinned source: [cc004/PCRCalculator commit 8dfb8221512fc6a6101b57940ffa2905c134962b](https://github.com/cc004/PCRCalculator/tree/8dfb8221512fc6a6101b57940ffa2905c134962b).

- Its shared V2 VFS RSA verification block is commented out; AES-GCM authentication remains active.
- Its AssetManager.ResolveDatabase() explicitly resolves a/masterdata_master_0003.cdb, constructs ConeshellV3.FromTally(...), then calls DecryptVfs(...).
- This is concrete source evidence for a community 0003 V3 reader workflow, but the inspected code does not establish 0004 handling or standalone .sig use.
- The repository license is MZQ Noncommercial and Source-Sharing 1.0. Treat it as a research reference, not code to copy into Kyouka.

### 6.3 esterTion native wrapper

Pinned source: [esterTion/unity-texture-toolkit commit 138aa6a9bda38a98dc247942cfb4ab1d4026619f](https://github.com/esterTion/unity-texture-toolkit/tree/138aa6a9bda38a98dc247942cfb4ab1d4026619f), redive/Coneshell_call/main.cpp.

- It loads an external Cygames coneshell.dll, performs V3 preprocessing, calls OpenCustomVFS(), and extracts the plaintext MDB.
- It declares a Pack function pointer but the CDB CLI path does not call it. It is not a demonstrated CDB writer.
- The wrapper's MIT license does not grant redistribution rights to the separately identified proprietary Cygames DLL. Do not bundle it.

### 6.4 Other implementations

- KurenaiRyu/ConeshellKt contains a V3 VFS method, but it is a port of LibConeshell rather than independent current-binary proof.
- krulci/ConeshellResponseUnpacker is oriented toward network-response unpacking; a current CDB reader or writer was not established.

## 7. Writer and game-acceptance assessment

- No inspected public implementation demonstrates a complete CDB writer/rebuilder.
- Re-encrypting modified data can, in principle, produce a structurally decryptable AES-GCM-authenticated payload. It does not produce a valid publisher RSA signature without the corresponding signing key.
- Whether the retail client enforces that signature on each CDB load path remains **UNKNOWN** until tested. Do not state unconditional game rejection as an experimentally established fact.
- 0004 and .sig have no established writer/signature protocol.
- Kyouka has no CDB reader, writer, editor, or asset-swap capability today. External research success is not application implementation.

## 8. Required next verification

1. Obtain Qwen's exact clean-room Python script, pinned dependency versions, complete invocation, and intermediate values.
2. Independently reacquire only the Windows 0003 target from a network-capable machine. Verify manifest size, field-2 MD5, and SHA-256; compare the input SHA-256 to Qwen's report.
3. Reproduce V3 decryption and RSA verification separately. Record signature=verified versus signature=not checked. Confirm a one-bit ciphertext/tag change fails AES-GCM authentication.
4. Compare the resulting SQLite with the 10071800 SQL exports at table/column/record level. Separate exact full-table equality from row-count or sample-record matches; investigate sqlite_stat1, freelist/page layout, decoy tables, and SQL dump reconstruction.
5. Download the mutable redive_jp.db mirror from a network-capable environment, record SHA-256 and SQLite metadata, then compare it to Qwen's reported decrypted output. Equal size is not proof of equality.
6. Keep iOS, Android, and Windows samples separate. Determine whether platform-specific ciphertexts yield logically identical databases.
7. Investigate 0004 and .sig independently; do not infer Coneshell V4 from the filename.
8. Do not start production CDB editing/writing or expose Apply/Replace until a verifiable format-specific writer and separate game/runtime acceptance test exist.

**Current conclusion:** The Coneshell V3 0003 reader route is supported by pinned source code, a Qwen-reported Windows 10071800 binary experiment, and an independent source-level red-team review. The maintainer has not independently reproduced the binary run. 0004/.sig remain opaque, and writer/game acceptance remain unproven.


---

## 9. Qwen2 implementation audit — Phase B remains open

**Audit:** [Coneshell_V3_Qwen2_Code_Audit.md](https://github.com/ImaterialC/Kyouka-Reference/blob/main/Coneshell_V3_Qwen2_Code_Audit.md), 2026-12-03.  
**Corrected design:** [2neon.txt](https://github.com/ImaterialC/Kyouka-Reference/blob/main/2neon.txt).  
**Kyouka gate:** [Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100).

The second-pass audit source-checks the Python V3 cryptographic core against pinned LibConeshell: 316-byte raw header, key derived from the four V3 header constants, 16-byte nonce, 8-byte AAD, 16-byte GCM tag, 256-byte signature, ciphertext at byte 316, and the exact 20-byte RSA value tag[16] || LE32(ciphertext_length - 4) through the prehashed SHA-1 API. V3 AES preprocessing does not depend on tally/certificate material. The first 472 bytes of a 524-byte tally are used for RSA certificate derivation; the trailing 52 bytes are not AES inputs.

This source-level match does not make Qwen's current CLI integration-ready. The audit found:
- Expected input/output hash mismatches do not fail closed.
- Missing certificates can silently skip RSA; invalid or explicitly skipped RSA may still return success.
- Output is written before RSA/SQLite validation; non-SQLite or failed SQLite output may be left behind.
- The LZ4 decoder lacks an in-loop output cap and ratio limit; the length prefix is unsigned instead of source-signed Int32.
- File collision, symlink, overwrite, and atomic-promotion controls are incomplete.
- Certificate-to-PEM final-byte parity and transform ordering require direct tests.
- Eight supplied tests were inspected, but the audit did not independently rerun them and they omit most production CLI/security cases.

Qwen's Windows 10071800 0003.cdb measurements (30,506,739 bytes, MD5 94cbee8de322e37c14764107de642741, input SHA-256 6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473, output SHA-256 e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d) remain **RESEARCHER-REPORTED**. The second-pass reviewer did not have the exact binary/tally and did not replay the result. Keep Windows, iOS and Android manifest identities separate.

The reported SQLite inventory is 2,024 hashed v1_* tables plus sqlite_stat1, while the 10071800 SQL export tree has 2,030 files (2,024 hashed plus six named exports). This is an export-file discrepancy, not proof that six tables are missing from 0003 or belong to 0004. Resolve by full schema and row-multiset comparisons, preserving NULLs, storage classes and duplicate multiplicity.

### Separate hardened research prototype

A separate research-only Python reader prototype was prepared outside the Kyouka Beta repository. The package is available as a local deliverable in this conversation; SHA-256: 7b41e6361623a3d155d8457a0276728bd01a1e539d7daed1c561cfc31335f022. It adds fail-closed expected hashes and RSA defaults, bounded LZ4/input/output/workspace limits, SQLite checks and schema inventory, path/overwrite protections, atomic output promotion, and explicit Complete/Failed/Partial/Unsupported outcomes.

Its 31 synthetic tests pass on the Linux development environment (Python 3.13.5, cryptography 46.0.4, SQLite 3.46.1). These tests do **not** constitute Windows acceptance, an independent source/security audit, or reproduction of the retail Windows CDB and certificate/tally. The package is a candidate for the Phase B review, not an approved Phase C implementation and not integrated into Kyouka Beta.

### Phase B acceptance gate

1. Audit the exact revised prototype against pinned LibConeshell, including certificate output ordering and signature behavior.
2. Run the exact test suite on Windows and Linux with pinned dependencies.
3. Independently reacquire the exact Windows 0003.cdb, verify size, manifest MD5 and input SHA-256, and reproduce output SHA-256 with RSA and AES-GCM results reported separately.
4. Validate SQLite and complete schema inventory; reconcile all six named SQL exports against the 2,024 hashed tables.
5. GPT-6 must explicitly authorize Phase C against the then-current Kyouka main SHA and next patch version.

Until those gates pass, Kyouka's CDB reader remains **Not implemented**, .cdb remains unsupported in Parser Validation Lab, 0004.cdb and detached .sig remain opaque, and no CDB writer, editing, repacking or Apply/Replace capability may be claimed.
