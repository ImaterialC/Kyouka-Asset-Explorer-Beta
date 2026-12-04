# CDB Phase B — Independent Certificate-to-PEM Golden Vector

**Research date:** 2026-12-04  
**Task:** C — Independent Certificate / PEM Golden Vector  
**Milestone:** M4 — CDB Phase B  
**Research outcome:** **Synthetic independent vector PASS; retail/game vector and full Phase B remain unresolved.**  
**Repository changes:** None. No application code, dependency, `main`, or PR was modified.

---

## 1. Objective and scope

Independently inspect the 472-byte Coneshell V3 certificate transform used to reconstruct the RSA publisher public key, explain the 524-byte tally layout, compare the current research-only Python candidate against the pinned C# implementation, and verify a known RSA test signature using implementations independent of the candidate.

This report deliberately distinguishes two results:

- **Algorithm-level synthetic verification:** completed using a separately implemented C11 forward transform, an OpenSSL-generated RSA public key/signature, OpenSSL parsing/verification, and Go standard-library parsing/verification.
- **Real-game verification:** not completed. The inspected repositories and relevant research artifacts did not provide the actual game-derived 472-byte certificate / 524-byte tally or the exact Windows `0003.cdb` bytes. The synthetic vector therefore does not prove that the unavailable retail certificate produces the same key reported by Qwen or that the real CDB signature verifies.

No game-derived private material was requested, generated, or redistributed. The throwaway private key used only to make the synthetic test signature is not included in the support package.

## 2. Live repository state and pinned sources

### Kyouka main and PR #120

The user-supplied snapshot (`9e6b07dddcd58527043f98237669414ac8de100a`, application `1.0.76`, PR #120 active) was the pre-merge state. Rechecking GitHub showed:

| Item | Live state on research date |
|---|---|
| Kyouka `main` | `275eb01ec434fbe5f70ea047c54c9b35a6a42494` |
| Application version | `1.0.77` |
| PR #120 | Closed and merged at `2026-12-04T00:15:05Z` |
| PR #120 exact head | `71e0413f02f10d9e81ebc44b8fd8e802ef0ef2c5` |
| PR #120 exact-head CI | Run `47234226169`, Windows and Ubuntu each passed 466 tests (one skipped on each) |
| Current main push CI | Run `47234658714`, completed successfully |
| Issue #100 | Open; Phase B gate remains unresolved |

References: [Kyouka main](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/tree/main), [PR #120](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/120), [Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100).

### Current Phase B candidate

The research-only candidate remains isolated in [Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8):

- PR state: open, not merged.
- Exact candidate head: `528bbf3107b657e8790e36c8f819bb2ce73e371c`.
- Exact-head push CI: run `47189613762`, success.
- Exact-head pull-request CI: run `47189624857`, success.
- The candidate CI validates its synthetic package/tests; it is not evidence of a real retail CDB replay.

The separate Kyouka-Reference `main` head observed during this review was `213cc58b169b1900dd80b2d7917c1529ecb0b158`; do not describe the candidate PR head as merged `main` code.

### Pinned upstream implementation

The source of truth inspected was `LukeFZ/LibConeshell` at exactly:

`d73320b1183b6e6b7c5535734f0498bbcc7dc0e1`

Relevant source locations:

- [`ConeshellV3.cs`](https://github.com/LukeFZ/LibConeshell/blob/d73320b1183b6e6b7c5535734f0498bbcc7dc0e1/LibConeshell/ConeshellV3.cs), `FromTally()` lines 18–28; VFS certificate parsing / transform-state setup lines 101–140.
- [`ConeshellV2.cs`](https://github.com/LukeFZ/LibConeshell/blob/d73320b1183b6e6b7c5535734f0498bbcc7dc0e1/LibConeshell/ConeshellV2.cs), shared signature verification lines 298–332; `DeriveVfsPublicKey()` lines 364–385.
- [Upstream pinned commit](https://github.com/LukeFZ/LibConeshell/commit/d73320b1183b6e6b7c5535734f0498bbcc7dc0e1).

Relevant Kyouka artifacts inspected:

- `AGENTS.md` and `AI_INDEX.md` from current Kyouka `main`.
- `CDB_PHASE_B_STATUS.md`, `ROADMAP.md`, and `docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md` from current Kyouka `main`.
- `Coneshell_V3_Hardened_Research_Package/coneshell_v3.py` and `test_coneshell_v3.py` at candidate head `528bbf3107b657e8790e36c8f819bb2ce73e371c`.
- `Coneshell_V3_Qwen2_Code_Audit.md` and `Coneshell_V3_Independent_RedTeam_Validation.md` from Kyouka-Reference `main`.

Useful exact candidate references: [`coneshell_v3.py`](https://github.com/ImaterialC/Kyouka-Reference/blob/528bbf3107b657e8790e36c8f819bb2ce73e371c/Coneshell_V3_Hardened_Research_Package/coneshell_v3.py#L201-L274) and [`test_coneshell_v3.py`](https://github.com/ImaterialC/Kyouka-Reference/blob/528bbf3107b657e8790e36c8f819bb2ce73e371c/Coneshell_V3_Hardened_Research_Package/test_coneshell_v3.py#L24-L155).

## 3. Methodology and tools actually used

1. Read repository agent rules and the navigation index before opening task-relevant documents.
2. Rechecked live Kyouka `main`, PR #120, its merge commit and CI, current Issue #100, the isolated candidate PR #8, its exact head and CI.
3. Read the pinned C# source directly at the required commit and compared its certificate transform and RSA verification operations with the exact current candidate source.
4. Implemented the forward certificate transform independently in C11 (`derive_cert.c`) rather than importing or calling the candidate Python module.
5. Generated a synthetic RSA-2048 public key using OpenSSL. A separate fixture-only encoder built a 472-byte certificate input that should reconstruct that known PEM. The expected PEM therefore existed independently before the C forward transform ran.
6. Ran the C transform and required byte-for-byte equality with the original OpenSSL-generated PEM (`cmp`).
7. Parsed the derived PEM and checked normalized SubjectPublicKeyInfo DER with OpenSSL; then verified a 256-byte PKCS#1 v1.5 test signature with OpenSSL `pkeyutl`.
8. Repeated public-key parsing and signature verification with Go's standard-library PEM/X.509/RSA implementation. A candidate-equivalent isolated Python formula check and Python `cryptography` verification were additional cross-checks.
9. Packaged the synthetic binary inputs, outputs, independent C implementation, fixture-construction script, Go verifier, reproduction commands, and SHA-256 manifest.

Environment actually used:

- GCC `14.2.0` (C11 build, `-O2 -Wall -Wextra -Werror`).
- OpenSSL `3.5.5`.
- Go `1.23.2` standard library.
- Python `3.13.5`, `cryptography 46.0.4`.

**Execution limitation:** a .NET SDK/runtime, `csc`, and Mono were not present. The pinned C# source was inspected line-by-line, and a separate C implementation was written from its operations, but the upstream C# assembly itself was not compiled or executed in this environment. This limitation is not hidden or described as a C# runtime pass.

## 4. Source-derived certificate and tally layout

### 4.1 The 524-byte tally is three distinct fields

`ConeshellV3.FromTally()` checks for exactly 524 bytes and partitions the input as follows:

| Tally range | Length | Upstream treatment | Relevance to VFS public-key reconstruction |
|---|---:|---|---|
| `[0x000, 0x1D8)` | 472 bytes | Passed as `_vfsCert` | **Used** to derive the RSA public key |
| `[0x1D8, 0x1F8)` | 32 bytes | Reversed, then parsed as `X25519PublicKeyParameters` | **Not used** by the VFS certificate transform |
| `[0x1F8, 0x20C)` | 20 bytes | Stored as `_versionKey` | **Not used** by the VFS certificate transform |

The 32-byte X25519 key and 20-byte version key belong to the separate Coneshell message/request protocol. `DecryptVfs()` does not call the message `DeriveDeviceSecret()` path or use those 52 bytes to reconstruct the VFS RSA key.

The VFS AES-GCM key is a separate derivation from transform constants in the V3 CDB header. It is not derived from the tally's X25519 key or version key.

**Finding — `VERIFIED`:** only tally bytes `[0:472]` are the VFS certificate input. The remaining 52 bytes are other protocol material and must not be conflated with the VFS certificate or CDB AES key.

### 4.2 Exact 472-byte certificate layout

The pinned code skips the certificate's first four bytes, reads two big-endian 64-bit constants, then reads 113 little-endian 32-bit words:

| Certificate offset | Length | Interpretation | Byte order |
|---|---:|---|---|
| `0x000–0x003` | 4 | Skipped by upstream transform; no semantic validation in this method | Raw / ignored here |
| `0x004–0x00B` | 8 | `C1` | Unsigned 64-bit, big-endian |
| `0x00C–0x013` | 8 | `C2` | Unsigned 64-bit, big-endian |
| `0x014–0x1D7` | 452 | 113 encoded words | 113 × unsigned 32-bit, little-endian |

The transform constant is:

`TC = 0x5851F42D4C957F2D`

All 64-bit state operations are unchecked / modulo `2^64`. From the certificate constants, the V3 caller computes:

```text
add  = (2 * C2) | 1
seed = add + TC * (add + C1)       (mod 2^64)
```

It passes the 113 words, `seed`, and `add` to the shared `DeriveVfsPublicKey()` routine.

For each index `i` from 0 through 112:

```text
rg        = (state XOR (state >> 18)) >> 27
rotated   = ROTR32(low32(rg), low5(state >> 59))
plainWord = rotated XOR encodedWord[i]
output[i] = plainWord as little-endian UInt32
state     = TC * state + add       (mod 2^64)
```

The 113 output words fill a 452-byte buffer. Upstream returns `Encoding.UTF8.GetString(result[..^1])`: the final byte is removed before UTF-8 decoding, yielding a **451-byte PEM** in the RSA-2048 SubjectPublicKeyInfo case. There is no extra padding stage in this word transform. RSA PKCS#1 v1.5 padding is used later for signature verification, not for certificate deobfuscation.

**Finding — `VERIFIED BY SOURCE`:** offsets, endianness, 64-bit wraparound, word count, rotate/XOR operation, output ordering, and final-byte removal are explicit in the pinned implementation.

## 5. Relationship to upstream RSA verification

The V3 caller derives the public key using the `seed` and `add` calculated from the first 20 certificate bytes. It then calls the shared VFS decryptor, which:

1. Reads the 16-byte GCM tag and 256-byte embedded RSA signature from the normalized VFS header.
2. Calculates `encryptedLength` as the remaining encrypted-data byte count after the normalized header.
3. Builds a 20-byte value:

   `signedData = gcmTag[16] || LE32(encryptedLength - 4)`

4. Imports the reconstructed PEM using `.NET RSA.ImportFromPem()`.
5. Calls `RSA.VerifyHash(signedData, signature, HashAlgorithmName.SHA1, RSASignaturePadding.Pkcs1)`.

The source passes the 20-byte `tag || length` value directly to the `VerifyHash` API's SHA-1 hash slot. It does **not** first compute `SHA1(tag || length)` and then pass that result. The matching Python API is `utils.Prehashed(hashes.SHA1())`; the candidate's use of `Prehashed(SHA1)` is correct for this source contract. Do not describe the source operation as an ordinary second SHA-1 hash of the 20-byte value.

For the V3 offset accounting, the raw VFS file begins with a 4-byte magic. `PreprocessVfs()` returns the bytes after that magic; the common decoder is called with `headerOffset: 4`. Its computed ciphertext length therefore corresponds to the raw file suffix beginning at byte 316. The four-byte value appended to the 16-byte tag is that remaining ciphertext length minus four, in little-endian order on the target Windows runtime.

**Finding — `VERIFIED BY SOURCE`:** reconstructed PEM is the RSA public key used for publisher-signature verification. The 20-byte signed value and its little-endian length component are consistent with the current candidate's `tag || LE32(ciphertext_length - 4)` representation.

## 6. Independent synthetic golden-vector experiment

### 6.1 Why this is independent of the existing candidate test

The candidate's current `test_coneshell_v3.py` contains `make_certificate()`, a reverse transform that constructs a synthetic 472-byte certificate from a test public PEM. Its certificate-transform test then calls the candidate's own `derive_v3_public_key_pem()` and verifies with the candidate's Python cryptography helper. This is useful synthetic coverage, but as the existing audit already noted, the generator and validator share the same transform assumptions.

This research adds a separate forward implementation:

- The expected RSA-2048 public PEM was created first by OpenSSL and kept as a separate control file.
- A standalone fixture-only Python script produced the synthetic certificate from that known PEM.
- A separate C11 program reconstructed the PEM from the 472-byte certificate. It does not import or invoke the candidate Python code.
- The derived PEM was compared byte-for-byte with the independently created OpenSSL PEM.
- OpenSSL and Go standard-library implementations independently parsed and verified the result.

The reverse fixture encoder still uses the mathematical inverse of the documented transform; it is not claimed to be an independent source for the transform's specification. Independence is provided by the separate forward C implementation, the pre-existing expected OpenSSL PEM, and separate RSA verification with OpenSSL and Go.

### 6.2 Exact synthetic vector identities

The test certificate uses deliberately synthetic constants:

- Prefix: `KYO1` (arbitrary; upstream skips these four bytes; it is not claimed to be a real certificate marker).
- `C1`: `0x0123456789ABCDEF`.
- `C2`: `0x0FEDCBA987654321`.
- Remaining 452 bytes: encoded representation of the OpenSSL-generated 451-byte RSA public PEM plus a final NUL byte.

| Vector file | Size | SHA-256 |
|---|---:|---|
| Synthetic certificate input | 472 bytes | `1256f32d5b9b616dcc4d4791832f82fbb005f6c8905e3c6691453becc59d32f8` |
| Synthetic tally input | 524 bytes | `cdebe07f16b5eea99c1f87d9432cb5ea5589ff8477d875ea6d43cf6b4200a509` |
| Expected public PEM | 451 bytes | `30a2e538ea3842733aea26e854518b01d6e356b77f7e7ea279afacd3f76f8af5` |
| C-derived public PEM | 451 bytes | `30a2e538ea3842733aea26e854518b01d6e356b77f7e7ea279afacd3f76f8af5` |
| Expected SubjectPublicKeyInfo DER | 294 bytes | `fb5251af2240e97ca6bc96c70baeb1ca8f372e747c924febab0b3d156a40ede0` |
| C-derived SubjectPublicKeyInfo DER | 294 bytes | `fb5251af2240e97ca6bc96c70baeb1ca8f372e747c924febab0b3d156a40ede0` |
| 20-byte signature prehash slot | 20 bytes | `a4f2266bb02cfac1f4d6b718f07a65571f7d8affee3de3aec47b18a249408ab5` |
| Synthetic RSA test signature | 256 bytes | `b9f37adac18657638e24b2db9a3ffeca8942423751c5f868f3fe66c42259be6c` |

The 524-byte test tally is the 472-byte certificate plus synthetic 32-byte X25519 and 20-byte version-key slots. Those trailing bytes are only layout fillers for this vector and are not game data.

The 20-byte signature input is exactly:

`00112233445566778899aabbccddeeff78563412`

This is a 16-byte test tag followed by little-endian `0x12345678`. A throwaway synthetic RSA-2048 private key generated the 256-byte test signature; the private key is intentionally not included. No real game private material is present.

### 6.3 Results

| Check | Result | Evidence classification |
|---|---|---|
| C11 transform compiled with GCC 14.2.0 | Passed with `-Wall -Wextra -Werror` | `VERIFIED` |
| C11 transform output equals expected PEM byte-for-byte | Passed (`cmp`); both 451 bytes and same SHA-256 | `VERIFIED` |
| Expected PEM and C-derived PEM parse as RSA-2048 | OpenSSL 3.5.5 parsing succeeded | `VERIFIED` |
| Normalized SubjectPublicKeyInfo DER equality | Passed (`cmp`); 294 bytes and same SHA-256 | `VERIFIED` |
| OpenSSL PKCS#1 v1.5 / prehashed SHA-1 test signature verification | `Signature Verified Successfully` | `VERIFIED` |
| Go 1.23.2 PEM/X.509 parsing | Parsed as RSA-2048 | `VERIFIED` |
| Go `rsa.VerifyPKCS1v15(..., crypto.SHA1, digest, signature)` | Passed with the exact 20-byte prehash input | `VERIFIED` |
| Candidate-equivalent Python transform formula vs C output | Byte-identical output in an isolated formula cross-check | `VERIFIED` for this synthetic vector |
| Python `cryptography` PEM parse and `Prehashed(SHA1)` verification | Passed | `VERIFIED` for this synthetic vector |

The OpenSSL and Go verifiers both accepted the same 20-byte input as the already-computed SHA-1 digest value used in the RSA PKCS#1 v1.5 operation. This cross-check supports the interpretation that the 20-byte value must not be hashed again.

### 6.4 Reproduction package

The supporting archive contains:

- `certificate472.bin`, `tally524.bin`;
- `expected_public.pem`, `expected_public.der`;
- `rsa_prehash20.bin`, `test_signature256.bin`;
- independent `derive_cert.c` C11 forward transform;
- `make_synthetic_fixture.py` (fixture construction only);
- `verify_go.go` (separate Go parser/verifier);
- `reproduce.sh`, `README.md`, and `SHA256SUMS.txt`.

Run `./reproduce.sh` on a system with GCC, OpenSSL 3.x, Go 1.23+, and Python 3.10+. The reproduction script checks fixture regeneration, C-to-PEM byte equality, OpenSSL parsing and SPKI equality, OpenSSL signature verification, and Go signature verification.

## 7. Cross-check against the current Python candidate

The candidate at PR head `528bbf3107b657e8790e36c8f819bb2ce73e371c` currently:

- reads `C1` and `C2` as big-endian 64-bit values at certificate offsets 4 and 12;
- reads 113 little-endian 32-bit words from offset 20;
- derives `add` and `seed` using the pinned multiplier and 64-bit mask;
- applies the rotate/XOR transform and advances the state modulo `2^64`;
- returns `bytes(output[:-1])`, i.e. 451 bytes, matching the upstream `result[..^1]` behavior;
- parses the PEM as RSA-2048 and verifies the signature with `PKCS1v15()` and `Prehashed(SHA1)`.

The isolated current-candidate-equivalent formula produced the same 451 bytes as the separate C forward transform for this vector. The candidate source's byte trimming is therefore aligned with the pinned C# implementation.

A historical discrepancy remains relevant: the earlier Qwen implementation reviewed in `Coneshell_V3_Qwen2_Code_Audit.md` decoded all 452 transformed bytes, while pinned C# discards the final byte. The current PR #8 candidate corrects this by trimming the last byte. Do not attribute the old mismatch to the current candidate.

**Important boundary:** the current candidate's own synthetic test still uses its local inverse fixture and its own Python verifier. The new C/Go/OpenSSL experiment independently cross-checks the *algorithm* on a synthetic certificate. It does not make the candidate's own test generator independent and does not validate a retail tally or CDB.

## 8. Negative findings and unresolved questions

1. **No actual game certificate/tally was available in the inspected artifacts.** The current status/synthesis, candidate package, and audit documents describe the 472/524-byte sizes and report Qwen's result, but do not provide the actual 472-byte certificate or 524-byte tally bytes for independent replay. Exact retail PEM bytes/fingerprint therefore remain `UNRESOLVED`.
2. **No actual Windows `10071800` `0003.cdb` was available for this task.** Qwen's input/output SHA-256, RSA result, AES-GCM result, and SQLite `quick_check` remain researcher-reported until exact bytes are independently replayed.
3. **The pinned C# assembly was not executed.** The C implementation follows the directly inspected C# source, but no .NET runtime was available for a compiled upstream-vs-C byte comparison.
4. **The 4-byte certificate prefix is not interpreted by the inspected method.** The source skips it; the synthetic `KYO1` prefix must not be generalized as a real certificate marker.
5. **A synthetic RSA signature is not the retail publisher signature.** It proves that the reconstructed public key can be parsed and that the source-defined signature operation is correctly represented, not that a game-derived public key/signature pair has been verified.
6. **The 52-byte tally tail was not cryptographically validated.** Its source roles are clear from `FromTally()`, but this experiment uses test-only bytes and does not perform message-protocol key exchange.
7. **No `0004.cdb` or detached `.sig` behavior is established.** They remain separate opaque investigations; this certificate experiment does not imply support.

Evidence classification summary:

- Pinned source offsets, tally slices, and transform semantics: `VERIFIED` by direct source inspection.
- C11 / OpenSSL / Go synthetic result: `OBSERVED IN SUPPLIED SAMPLE` (`certificate472.bin` and `tally524.bin`) and reproducibly `VERIFIED` by the attached commands.
- Current candidate formula parity: `VERIFIED` for the named synthetic vector only.
- Retail certificate identity, retail signature verification, and full real Windows CDB replay: `UNRESOLVED`.

## 9. Limitations and access blockers

- The missing game-derived certificate/tally and CDB bytes are the decisive data blocker. Their hashes or reported lengths cannot substitute for the bytes in an independent cryptographic experiment.
- No blanket CDN download was attempted. The scope was limited to the specific certificate transform and a synthetic verification vector.
- No application changes, dependency changes, or GitHub writes were made.
- The local support package contains only synthetic public certificate material and a synthetic test signature; it contains no CDB, no actual tally, and no private key.

## 10. Recommended next action and affected milestone

**M4 — CDB Phase B remains OPEN.** This work supplies an independently implemented synthetic certificate-to-PEM vector and independently verified test signature. The Project Lead should review whether it satisfies the certificate-vector sub-gate of Issue #100. Do not treat it as closing the separate real Windows sample replay or the Phase B milestone.

Next, obtain the exact game-derived 472-byte public certificate or 524-byte tally through the authorized research environment, keeping it external to the repository. Record its provenance and SHA-256, derive the PEM with both the independent C implementation and the candidate, then compare PEM bytes / SubjectPublicKeyInfo DER fingerprints. For full gate closure, independently reacquire and replay the exact Windows TruthVersion `10071800` `0003.cdb` with the matching certificate/tally and record these stages separately: manifest identity, input size/MD5/SHA-256, RSA signature, AES-GCM authentication, SQLite `quick_check`, decoded output SHA-256, and complete schema/row-multiset reconciliation. Then obtain the separate independent security review required by Issue #100.

**No Phase C authorization is given.** No CDB parser/dependency/integration is to be added to Kyouka as a result of this report. `0004.cdb`, its detached `.sig`, writer/signing, editing/repacking, and Apply/Replace remain outside the verified scope.

## 11. Summary for `RESEARCH_NOTES.md`

> **VERIFIED — synthetic Coneshell V3 certificate vector (2026-12-04):** Pinned `LukeFZ/LibConeshell` commit `d73320b1183b6e6b7c5535734f0498bbcc7dc0e1` shows `FromTally()` partitions 524 bytes into a 472-byte VFS certificate, a reversed 32-byte X25519 public-key field, and a 20-byte version key. Only the first 472 bytes feed RSA public-key reconstruction; the remaining fields belong to the separate message protocol, and the VFS AES key is derived from the CDB header. The certificate transform reads two big-endian u64 constants at offsets 4/12, then 113 little-endian u32 words at offset 20; it advances a 64-bit state with multiplier `0x5851F42D4C957F2D`, rotates/XORs each word, writes little-endian output, and removes the last byte from the 452-byte output buffer to return the 451-byte PEM. An independent C11 forward implementation reproduced an OpenSSL-generated RSA-2048 public PEM byte-for-byte from a synthetic 472-byte certificate. OpenSSL and Go standard-library PEM/RSA implementations both parsed the key and verified a known 256-byte PKCS#1 v1.5 signature over the exact 20-byte `tag || LE32(length-4)` prehash slot. Current Kyouka-Reference PR #8 candidate output matches this synthetic vector and now trims the final byte like C#. This does not validate a retail certificate/tally or Qwen's real Windows `0003.cdb`: actual game-derived bytes were not available; no .NET runtime replay or real CDB replay was performed. Issue #100 / M4 remain open; Phase C is not authorized.
