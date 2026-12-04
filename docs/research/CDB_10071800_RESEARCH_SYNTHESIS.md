# 4 December 2026 — Parallel research adjudication update

**This section supersedes the earlier Gate 1 / Gate 2 pending statements below.** The original 3 December synthesis remains as a historical record of the evidence available at that time.

- **Gate 1 — VERIFIED:** Task C GPT, Mistral, and Qwen independently produced/reviewed synthetic certificate-to-PEM golden-vector evidence against pinned LukeFZ/LibConeshell source, with separate implementations and cryptographic verification. The synthetic vector proves the transform semantics, not a retail-only certificate. Task D additionally reports the actual Windows certificate-derived public key passing RSA verification in the real sample replay.
- **Gate 2 — VERIFIED for Windows TruthVersion 10071800 0003.cdb:** Task D Qwen reports direct acquisition of the original Windows CDN object and execution through two implementations: the hardened Kyouka-Reference candidate (cryptography 42.0.5) and a separate clean-room port (pycryptodome 3.20.0, raw RSA, independent LZ4). Both report matching input SHA-256, cryptographic parameters, and decoded SQLite SHA-256. RSA and AES-GCM passed separately; SQLite quick_check returned ok. GPT and Mistral could not acquire the binary in their environments and therefore provide no contradictory result. The current maintainer runtime also could not independently fetch the CDN manifest; this update attributes the replay to the Task D report and does not claim a maintainer-side reproduction.
- **Gate 3 — OPEN:** Task E did not execute a real row-multiset reconciliation. The SQL export pipeline is iOS-derived and lossy for some SQLite storage classes. A comparison against the Windows decoded database must be described as cross-platform logical reconciliation, not Windows self-consistency.
- **Gate 4 — OPEN:** a separate independent source/security review of the exact final hardened candidate head is still required.
- **Phase B remains OPEN; Phase C remains NOT AUTHORIZED.** Kyouka Beta still has no CDB reader.

The current consolidated record is [PARALLEL_RESEARCH_RECONCILIATION_2026-12-04.md](PARALLEL_RESEARCH_RECONCILIATION_2026-12-04.md). Keep the original CDB, decoded SQLite, and game-derived tally/certificate external unless redistribution permission is established. Do not infer 0004.cdb or detached .sig support from the 0003 replay.

---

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

**Updated reproducibility status (4 Dec 2026):** A runnable, hardened research candidate is now available in [Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8), including the Python reader, pinned requirements, synthetic fixtures, and tests. This resolves the earlier missing-candidate-script handoff. It does **not** resolve the real-sample gap: the exact Windows CDB and tally/certificate have not been independently replayed, and Qwen's full-table equality was not completed because of CDN throttling/session resets.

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

## 8. Hardened research candidate and exact-head validation (4 Dec 2026)

The hardened candidate is tracked separately from Kyouka Beta in [Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8).

- Exact candidate head: `528bbf3107b657e8790e36c8f819bb2ce73e371c`.
- Exact-head Windows/Ubuntu CI: [workflow 47189613762](https://github.com/ImaterialC/Kyouka-Reference/actions/runs/47189613762).
- Ubuntu: 35 passed. Windows: 34 passed and 1 FIFO-only test skipped because `os.mkfifo` is unavailable on Windows. Compile checks and all seven SHA-256 manifest entries passed on both platforms.
- Four P1 hardening corrections were added:
  1. Hash the actual staged SQLite output after validation and before promotion; expected-output checks target staged bytes.
  2. Preflight a conservative workspace estimate before reading input and again before AES/decompression allocations.
  3. Reject FIFO/non-regular inputs before opening, use no-follow behavior where available, and compare opened-file identity/metadata across the read.
  4. Require expected size, manifest MD5, and input SHA-256 to match before reporting `complete`; incomplete source identity is `partial`.
- The candidate includes regression tests for these cases and a Windows/Ubuntu CI workflow. The Windows FIFO skip is a platform capability limitation, not a reader pass.

The pinned-source comparison is still a **static source review**, not a retail binary replay. It found the V3 header and AES-GCM/RSA preprocessing broadly consistent with the pinned LibConeshell implementation. The reviewed candidate keeps the 316-byte header, 16-byte nonce, 8-byte AAD, 16-byte GCM tag, 256-byte embedded RSA signature, and RSA prehash input as separate format fields. The certificate is 472 bytes; the tally is 524 bytes, with only its first 472 bytes used for certificate derivation. These findings do not establish that the candidate reproduces the exact Windows sample.

The candidate's synthetic certificate fixture is generated through a reverse transform in the same implementation. It is not an independent golden vector and cannot close the certificate-verification gate.

## 9. Remaining Phase B gates

Phase B remains **OPEN**. Phase C is **NOT AUTHORIZED**. All of the following remain required:

1. **Independent certificate/PEM golden vector** generated by the pinned C# source or a genuinely independent implementation.
2. **Independent real Windows sample replay** of TruthVersion `10071800` `0003.cdb` using the actual CDB and 524-byte tally / 472-byte certificate. Verify input size, manifest MD5, input SHA-256, RSA verification, AES-GCM authentication, SQLite `quick_check`, and output SHA-256 separately. Qwen's reported identity remains unverified by the maintainer:
   - Size: 30,506,739 bytes
   - MD5: `94cbee8de322e37c14764107de642741`
   - Input SHA-256: `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473`
   - Output SHA-256: `e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d`
3. **Full SQL export reconciliation:** compare 2,024 hashed SQLite tables against 2,024 hashed SQL exports and six named exports, including schema and row-multiset comparisons that preserve NULLs, SQLite storage classes, and duplicate rows.
4. **Separate independent review** of the exact final candidate head after evidence and CI are complete.

Do not commit proprietary game CDB/SQLite bytes, proprietary DLLs, or game-derived tally material unless redistribution permission is established. Keep iOS, Android, and Windows sample identities separate. A failed CDN/DNS fetch is an access limitation, not proof that an entry or resource is absent.

No candidate code or dependency has been added to Kyouka Beta. No CDB writer, signer, rebuilder, repacker, game/runtime acceptance, or Apply/Replace path is established. `0004.cdb` and `.sig` remain opaque.

**Current conclusion:** The Coneshell V3 `0003` route has pinned source support and a hardened research-only reader candidate with passing synthetic Windows/Ubuntu CI. The exact Windows 10071800 binary result remains **RESEARCHER-REPORTED** until independently replayed. Phase B remains open, Phase C is not authorized, and Kyouka Beta still has no CDB reader capability.
