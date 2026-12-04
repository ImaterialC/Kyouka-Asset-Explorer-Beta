# TASK C — Independent Certificate / PEM Golden Vector

**Milestone:** M4 — CDB Phase B
**Priority:** Very high
**Research date:** 4 December 2026
**Researcher:** Independent research agent (Task C)
**Status:** Transform-level gate substantially closed with independent evidence; real-sample (game tally) identity remains open.

---

## 1. Research objective and scope

Independently verify the Coneshell V3 certificate-to-PEM derivation and public-key reconstruction, without reusing the research candidate's own generator, and without running the candidate at all. The candidate's synthetic fixture is produced by a reverse transform inside the same implementation, so a round-trip through it cannot be independent proof of the transformation assumptions.

Specific questions:

1. What exact transformation converts the supplied 472-byte certificate into the public-key representation?
2. How does the 524-byte tally participate?
3. What byte ordering, offsets, padding, and integer representation are required?
4. What is the exact relationship between the reconstructed public key and the pinned upstream implementation?
5. Can a deterministic golden vector be created independently of the current Python generator?
6. Can the resulting PEM be independently parsed and used to verify a known test signature?
7. Are there differences between the upstream C# implementation and the Python research candidate?

Scope boundaries honored: no application code was modified, no dependency was added to Kyouka Beta, no CDB code was written into Kyouka, Phase C is not authorized, and no game-derived private or tally material was accessed, exposed, or redistributed.

## 2. Sources and pinned revisions

| Source | Identity | Role |
| :--- | :--- | :--- |
| LukeFZ/LibConeshell, commit `d73320b1183b6e6b7c5535734f0498bbcc7dc0e1` | `LibConeshell/ConeshellV2.cs` blob `156e8a6e60d363fcfc2218a3b9ff06b2db6b2a1f`; `LibConeshell/ConeshellV3.cs` blob `98e91366655b9c0de6da7644313305ca1f6ee959`; `LibConeshell/Coneshell.cs` blob `afa1e3868d69d31e1eb523d34944daef63a98345`; `LibConeshell.Test/ConeshellV2Tests.cs`, `ConeshellV3Tests.cs` | Primary pinned upstream. Read in full. MIT licensed. |
| KurenaiRyu/ConeshellKt, `src/main/kotlin/moe/kurenai/coneshell/ConeshellV2.kt`, `ConeshellV3.kt` | `src/main` tree sha `97ba7c81b02dd72a8cf5d09f2675d297822da189` | Second implementation used only to cross-check constants and default seed/add values. |
| ImaterialC/Kyouka-Reference PR #8, head `528bbf3107b657e8790e36c8f819bb2ce73e371c` | `Coneshell_V3_Hardened_Research_Package/coneshell_v3.py`, `test_coneshell_v3.py` | Research-only candidate. Inspected at source level only. Never executed. |
| ImaterialC/Kyouka-Reference, `Coneshell_V3_Qwen2_Code_Audit.md` (main) | Source-level audit of the earlier prototype | Prior parity finding used for comparison. |
| ImaterialC/Kyouka-Asset-Explorer-Beta, baseline `9e6b07dddcd58527043f98237669414ac8de100a` (v1.0.76) | `AGENTS.md`, `AI_INDEX.md`, `CDB_PHASE_B_STATUS.md`, `docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md` | Project rules, evidence vocabulary, Phase B gate definitions. |
| PR #120 head `b1bec8fd761e0d58cb12254f515e2c70a4f1c265` | Context only; no overlap with this task's files | Confirmed active PR state; not modified. |

## 3. Methodology and tools actually used

1. Read `AGENTS.md`, `AI_INDEX.md`, `CDB_PHASE_B_STATUS.md`, and the full CDB 10071800 research synthesis from the pinned main baseline.
2. Fetched and read the pinned upstream C# sources in full (`Coneshell.cs`, `ConeshellV2.cs`, `ConeshellV3.cs`, and both test files).
3. Fetched and read the candidate `coneshell_v3.py` and `test_coneshell_v3.py` at the exact PR #8 head, and the Qwen2 audit's certificate-parity section.
4. Wrote a from-scratch TypeScript implementation of the certificate transform, deriving semantics only from the pinned C# source. The Python candidate was not executed and its code was not copied.
5. Executed the implementation in a sandbox with these experiments:
   - **V2 anchor vector:** extracted the 113 hardcoded `VfsCertConstants` words programmatically from the fetched C# text (no manual transcription), then ran `DeriveVfsPublicKey(constants)` with the upstream default seed `0x8BE53A46A921AF07` and add `0x031D7038E3C2AB8B`.
   - **PEM/DER parsing:** base64-decoded the recovered PEM, parsed the DER SubjectPublicKeyInfo by hand, and verified the structure.
   - **V3 synthetic golden vector:** deterministic RSA-2048 key generation (fixed-seed LCG, trial division plus 8-round Miller-Rabin, self-tested against 561, 2^61-1, and a 1024-bit composite), PEM construction, independent inverse-transform fixture construction with researcher-chosen constants, forward-transform round-trip, PKCS#1 v1.5 / SHA-1 (Prehashed) signature creation with the private key, and signature verification through the parsed-PEM public-key path, including a tampered-input negative test.
6. Cross-checked the 113 constants and default seed/add against the independent Kotlin port.

## 4. Raw evidence and hashes

### 4.1 V2 anchor vector (real embedded publisher key)

Input: the pinned upstream's own 113 V2 certificate constants, seed `0x8BE53A46A921AF07`, add `0x031D7038E3C2AB8B` (both from `ConeshellV2.cs` at the pinned commit; byte-identical in `ConeshellKt`).

Output of my independent implementation:

- 452 bytes produced; byte 452 (the byte dropped by `result[..^1]`) is `0x00`.
- The remaining 451 bytes are a complete, valid PEM:

```
-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAqCHtU6PHegKcEIlswGXz
2zV0RiFZpWUTq17uzvg7X/bfem5lpXzFyGfTewOc1vF0wT87I5bWKK81qFT346BM
YCZVHOl6S589AF0INHpKTdVcx/GP5oSS0jf4VbWNVnziV2YmY2P82DpHNE7GivKj
fAZ1WC2HF0tdf/rB32pI2TFCzOZHHqhOArm2xrvGkIxu4hAhUWe77hNGHDvYizku
Bqvv5UR6lruAMzL6NKXqk+niAeRLFKo1rKz70mTmXzVlGYHJPBhf/wtoIZoNXIcY
IzLAS+XxA5KLcjkVLO8HjGQkS0dnOR2g7Ep1AEOEjt9P6FkxlCFjTb8gkaWPXL0T
uwIDAQAB
-----END PUBLIC KEY-----
```

- SHA-256 of the 451-byte PEM: `992829a4085610461b261e3a4e15299913448d70084c1d4a36170baada599c88`
- DER SPKI: 294 bytes, OID `1.2.840.113549.1.1.1` (rsaEncryption), modulus exactly 2048 bits, exponent 65537.
- SHA-256 of the DER SPKI: `8341da6b704d511c762bd95ac1df3514cb5c06d0cd050ab0289e2560083d1272`
- Modulus starts `a821ed53a3c77a02...`, ends `...2091a58f5cbd13bb`.

This is a genuine golden vector: only a correct implementation of the pinned transform can turn those 113 constants into a structurally valid, base64-clean, correctly sized RSA-2048 SPKI PEM. Random output cannot.

### 4.2 V3 synthetic golden vector (independent of the Python candidate)

Deterministic inputs (researcher-chosen, deliberately different from the candidate's fixture constants `0x123456789ABCDEF0` / `0x0FEDCBA987654321`):

- c1 = `0x1111111122222222`, c2 = `0x3333333344444444`
- Certificate bytes 0..3: `49 4E 44 50` (`INDP`; ignored by the transform, chosen to differ from the candidate's `CERT` marker)
- Test key: deterministic RSA-2048, e = 65537, modulus SHA-identifiable as starts `d5e8af613420e60f`, ends `...3dc5c47740d552c9`; DER SPKI SHA-256 `18e4eef7e753ba920d24dfc230c10999fa4ed8a27795d306eff0687e9fedb0a8`. This is a throwaway research key, published here for reproducibility; it is not game material.

Certificate fixture (472 bytes, hex):

```
494e44501111111122222222333333334444444434e6ec1154681f615ba2e481
9bb54a7783ab0b032a9f54e66f00e0fb79888a73445f3330068d3d01f337fd61
739ac567f12bc7e354e070ce3acfcc0baa21536c3b976f1951e6a88302260394
533ad9dd44666895ef77587753f06cec2f529269243255387ac89c6faf69fbaf
48d0a5b0ce7039ec9801f988473f444bce01e1be55b5712447b861e1717525e1
b8c79a5243534eb18605a6d284564d743bc98726f118bfef214f47294acc213f
10a037c462b11d5072590423b361eee752707aad52ef91d8bb2c1729798472e9
bf7f7a5cc36a3a1a25a295b36d36854878b88b8c0ae418d2688d7271cc43f0e3
9bcd45255c53f2d4059d8de60dbb76f17c641098fc90122daebc359911ed8973
5be1f41eb2f663e615ca83df80414507db0db7602cced993d7e80f1a5c79e583
fbdf6b8d1a7484e7b320b626ce5e63d0eec6320152ee7bcbf8e02de46c081461
881004b4117643bd1c660afe94fe766b0314980b852fe909e4042fc8fa56f5ba
7d19d60f03385f6acedacae2fdb46e1a84d2aee69ba377de54530378c058cfb7
710dcacee46542f1ae59cba090aae903dcea60f51fabd6ac4c8c66e9faf8922f
7fc15b4005c478217bacb1bf99ac52fcefe83d59b722c7ad
```

- SHA-256 of the 472-byte certificate fixture: `2aa33b432811cf5ab57fbdbf60d7bb65ca57ce43d699241f63bd78cedb4696e0`
- Forward transform of the fixture reproduced the original 451-byte PEM exactly (`roundTripOk: true`), dropped byte `0x00`.
- Test signature: PKCS#1 v1.5 with a SHA-1 DigestInfo over the fixed 20-byte prehash input `4b594f554b412d54455354564543544f522d3031` (ASCII `KYOUKA-TESTVECTOR-01`), treated as an already-computed digest (the `.NET VerifyHash` / `Prehashed(SHA1)` semantic):

```
868322c4ab24eb6e9e91fd09c4a288ba29548d412b4ceec01edef955eb76013c
e2f05bfa282cae92a5132b3f97216ef4f6b84f39667e158465d22ff414cac181
69446afff5cf49bca1512772c895bd33d42e714d94f75adb432f7160177d71f9
b039d88abf6d28c2917dedac77fa417accb8f06caa15b6c16d700a9b8cd059f9
d4220f527769bb0f8c06d67a3bc9afda827af200d39a6b67f900e74c30e0e981
3f4d63e08b4709861f3d7b17a2fa127dd66a57d084f9b31e45590e731a482820
73e490e1498afa36ad24f6316f846deacf1980cb0aa58be1af98640cd00d6d42
7d4f30553517d9bd36b3696a54959ac545a31afb32409d5fd3b293c0a0dfa38f
```

- Verification result through the parsed-PEM path (PEM text, then base64, then DER, then modulus/exponent, then s^e mod n, then padding check): `true`.
- Negative test (one bit flipped in the prehash): verification returns `false`, as required.

### 4.3 Why this verification is independent

1. **Different source of truth.** The transform was derived only from the pinned C# sources at commit `d73320b1183b6e6b7c5535734f0498bbcc7dc0e1`. The Python candidate was read afterward for the parity comparison in Section 6 but was never run and its code was not reused.
2. **Different language and implementation.** Hand-written TypeScript using native BigInt; no shared code with either the C# or the Python implementation.
3. **A real-world anchor the candidate cannot self-produce.** The V2 experiment in Section 4.1 validates the shared keystream transform against a real publisher key embedded by the game, which is external ground truth, not a fixture built by any implementation under test.
4. **Independent cryptographic machinery.** SHA-256, base64, DER encode/parse, modular exponentiation, Miller-Rabin, and PKCS#1 v1.5 padding were all implemented from scratch in-sandbox, with positive and negative self-tests (Carmichael 561 rejected, 2^61-1 accepted, 1024-bit composite rejected).
5. **Constant fidelity was machine-checked, not transcribed.** The 113 constants were regex-extracted from the fetched C# text inside the same execution, and confirmed byte-identical against the independent Kotlin port.

## 5. Findings

### 5.1 Exact certificate-to-PEM transformation (VERIFIED)

Certificate layout, 472 bytes:

| Offset | Size | Field |
| :--- | :--- | :--- |
| 0x000 | 4 | Prefix, skipped by the transform; semantic role unknown |
| 0x004 | 8 | `c1`, big-endian uint64 |
| 0x00C | 8 | `c2`, big-endian uint64 |
| 0x014 | 452 | 113 little-endian uint32 encrypted words |

Derivation (all arithmetic mod 2^64 unless noted):

1. `add = (2 * c2) | 1`
2. `round = add + TransformConstant * (add + c1)`, where `TransformConstant = 0x5851F42D4C957F2D`
3. For each i in 0..112: `rk = LE32(certificate, 20 + 4i)`; `rg = (round ^ (round >> 18)) >> 27`; `rv = rotr32((uint32)rg, (int)(round >> 59)) ^ rk`; write `rv` as little-endian uint32; `round = TransformConstant * round + add`.
4. The 452 output bytes are an ASCII string; the final byte is discarded (`result[..^1]`), leaving the 451-byte PEM. In the V2 real case the discarded byte is `0x00`, so the embedded plaintext is PEM + NUL terminator.

Properties worth recording:

- The rotation amount `round >> 59` is always in 0..31, so no masking ambiguity arises in practice.
- `rg` is 37 bits wide and must be truncated to 32 bits before rotation; C# does this with a `(uint)` cast.
- The keystream word i does not depend on any `rk`; modifying encrypted word i of the certificate changes exactly output word i. The transform provides no integrity by itself; integrity comes from the RSA signature check over the GCM tag and length, not from the certificate.

### 5.2 The 524-byte tally (VERIFIED at source level, DOCUMENTED RELATIONSHIP for game bytes)

From `ConeshellV3.FromTally` in the pinned C#:

| Offset | Size | Field | Use |
| :--- | :--- | :--- | :--- |
| 0x000 | 472 | VFS certificate | Feeds Section 5.1; only part used for VFS key derivation |
| 0x1D8 | 32 | X25519 server public key, byte-reversed (`tally[0x1d8..0x1f8].Reverse()`) | Message-protocol key exchange, not VFS decryption |
| 0x1F8 | 20 | Version key | V3 message-protocol device-secret derivation, not VFS decryption |

The Python candidate consumes only `tally[:472]`, which is correct for VFS certificate derivation. The X25519 and version-key fields exist in the candidate only as unused remainder; the candidate implements no message-protocol path. For Kyouka's CDB decryption purpose this is complete; the other 52 bytes matter only if message-protocol work is ever researched.

### 5.3 Relationship to the pinned upstream (VERIFIED)

The transformation is exactly `ConeshellV2.DeriveVfsPublicKey` (shared V2/V3 base) parameterized by the V3 caller in `ConeshellV3.DecryptVfs`, which derives seed and add from the certificate's own big-endian constants at offsets 4 and 12 instead of using the V2 defaults. The upstream then calls `DecryptVfsInternal` with `headerOffset = 4` and the derived PEM string, and verifies the embedded 256-byte signature with `RSA.VerifyHash(signedData, signature, SHA1, PKCS1)` where `signedData = gcmTag(16) || LE32(encryptedLength - 4)` (20 bytes, used directly as the digest). My independent implementation reproduces all of these behaviors, evidenced by the V2 anchor vector of Section 4.1.

### 5.4 Independent deterministic golden vector (VERIFIED)

Yes, see Section 4.2. The vector is fully reproducible from published constants, a published throwaway RSA-2048 key, and a published algorithm, with no game bytes and no dependency on the candidate.

### 5.5 PEM parsing and signature verification (VERIFIED)

The recovered PEM parses as an RSA-2048 SubjectPublicKeyInfo (294-byte DER, rsaEncryption OID, exponent 65537) in both the real V2 case and the synthetic V3 case, and a test signature created under the synthetic private key verifies through the parsed public key, while a tampered prehash fails verification (Section 4.2).

### 5.6 Differences between upstream C# and the Python candidate (VERIFIED at source level)

Parity was compared between `coneshell_v3.py` at candidate head `528bbf3107b657e8790e36c8f819bb2ce73e371c` and the pinned C#.

Confirmed parity:

- Byte offsets, endianness (big-endian u64 constants, little-endian u32 words), the 2^64 and 2^32 masking, the `rotr32` 32-bit truncation of `rg` and 5-bit rotation count, and the `TC * round + add` state update all match.
- The 452-byte output with final byte dropped matches: the candidate returns `output[:-1]`, asserts a 451-byte PEM, and its fixture appends `b"\x00"` as the 452nd byte. This resolves the 452-vs-451 parity gap that the Qwen2 audit reported against the earlier prototype; the hardened head has fixed it.
- The RSA verification semantic matches: the candidate uses `Prehashed(hashes.SHA1())` over the raw 20-byte prehash (`tag + struct.pack("<I", len(ciphertext) - 4)`), which is the same no-rehash semantics as upstream `.NET `RSA.VerifyHash`` with a 20-byte digest.
- The candidate adds a UTF-8 strict decode and an RSA-2048 key-size assertion that upstream does not have. Upstream `.NET `Encoding.UTF8.GetString`` silently replaces invalid sequences, while the candidate raises. For a correct certificate both succeed; the candidate is stricter, which is acceptable and arguably safer, but it is a behavioral difference.

Residual parity notes:

- The candidate's fixture assumption that the dropped 452nd byte is `0x00` matches the observed V2 real case, but the corresponding byte of the real Windows V3 certificate has not been observed; see Section 7.
- The candidate requires the PEM loader to accept its output; upstream does not parse the PEM at all beyond handing the string to `rsa.ImportFromPem`, which is stricter than `Encoding.UTF8.GetString` but looser than the candidate's strict UTF-8 plus `load_pem_public_key` chain. No contradiction was found between the two at the source level.

## 6. Negative findings

1. **The pinned upstream test suite contains no certificate or tally golden vector.** `ConeshellV2Tests.cs` and `ConeshellV3Tests.cs` at the pinned commit cover only message-protocol round-trips and two V2 message vectors against official client traffic. There is no 472-byte certificate, no 524-byte tally, and no expected PEM output anywhere in the upstream tests. An independent vector therefore cannot be quoted from upstream tests; it must be derived, which is what Section 4 does.
2. **The candidate's synthetic fixture remains non-independent by construction.** Its `make_certificate` builds the certificate through the inverse of its own forward transform. My round-trip in Section 4.2 uses a separately written implementation, different constants, and different fixture markers, and additionally anchors the shared transform to the real V2 publisher key of Section 4.1.
3. **No real game-derived certificate or tally bytes were available.** See Section 7.
4. **The transform is not a checksum.** Flipping certificate word i corrupts exactly PEM word i; the transform cannot detect tampering on its own.

## 7. Limitations and access blockers

1. **No CDN access in this runtime.** The exact TruthVersion `10071800` Windows `0003.cdb`, 524-byte tally, and 472-byte certificate could not be fetched, and per project rules game-derived tally material must stay external anyway. The real-sample certificate golden vector therefore remains UNRESOLVED. This report closes the transform-level half of Phase B gate 1 only.
2. **The pinned C# was not compiled or executed.** No .NET runtime was available. Independence rests on a faithful hand derivation plus the real-key anchor, not on executing upstream code. A reviewer with dotnet can close this residual by running `DeriveVfsPublicKey(VfsCertConstants)` and comparing against Section 4.1.
3. **The Python candidate was not executed.** Parity claims about it are source-level only, against head `528bbf3107b657e8790e36c8f819bb2ce73e371c`.
4. **RSA primality testing was probabilistic.** The synthetic key used 8-round Miller-Rabin with trial division and published self-tests; adequate for a research vector, not a certified prime generator.
5. **Unknown fields.** The role of certificate bytes 0..3 is unknown; the value of the real V3 certificate's 452nd byte is unobserved. Neither affects the verified transformation, but both belong in the real-sample replay checklist.

## 8. Recommended next action and affected milestone

Milestone M4, CDB Phase B, gate 1 (independent certificate vector): the algorithm-level requirement is now supported by an independently implemented, reproducible derivation anchored to a real publisher key. The remaining work for gate 1 closure is sample identity, not algorithm:

1. In a runtime with CDN access, perform the bounded targeted acquisition of the Windows `10071800` `0003.cdb` companion tally/certificate (or obtain it from the Project Lead's runtime), recording TruthVersion, platform, manifest name, manifest field-2 MD5, pool token, expected size, and local SHA-256 of the tally file itself.
2. Run the Section 5.1 derivation on the real 472 bytes with any two independent implementations (this report's TypeScript procedure and the candidate, or the pinned C# compiled with dotnet) and record: derived PEM bytes, PEM SHA-256, DER SPKI SHA-256, modulus bit length, exponent, and the value of the dropped 452nd byte.
3. Feed the real certificate through the candidate's reader path and compare its `public_key_der_sha256` report field against step 2.
4. Keep gate 2 (real Windows sample replay) and gate 3 (full SQL reconciliation) untouched and open.

Phase C remains NOT AUTHORIZED. No CDB code, dependency, or writer path belongs in Kyouka Beta as a result of this report.

## 9. Summary for `RESEARCH_NOTES.md`

Task C (M4/Phase B gate 1): The Coneshell V3 certificate-to-PEM derivation was independently re-derived from pinned LibConeshell C# (commit `d73320b1183b6e6b7c5535734f0498bbcc7dc0e1`) in a from-scratch TypeScript implementation, without executing the Python research candidate. VERIFIED: the 472-byte certificate is 4 skipped bytes, two big-endian u64 constants (offset 4 and 12), and 113 little-endian u32 words; PCG-XSH-RR-style state (`TransformConstant = 0x5851F42D4C957F2D`, `add = (2*c2)|1`, seed from the constants) produces a 452-byte ASCII PEM whose final byte is dropped, leaving a 451-byte RSA-2048 SubjectPublicKeyInfo PEM. VERIFIED anchor: feeding the pinned upstream's own 113 V2 constants and default seed `0x8BE53A46A921AF07` / add `0x031D7038E3C2AB8B` yields a valid real publisher key, PEM SHA-256 `992829a4085610461b261e3a4e15299913448d70084c1d4a36170baada599c88`, DER SPKI SHA-256 `8341da6b704d511c762bd95ac1df3514cb5c06d0cd050ab0289e2560083d1272`, 2048-bit modulus, exponent 65537; the dropped byte is `0x00`, and constants are byte-identical in the independent ConeshellKt port. VERIFIED synthetic V3 vector: deterministic fixture certificate (SHA-256 `2aa33b432811cf5ab57fbdbf60d7bb65ca57ce43d699241f63bd78cedb4696e0`, constants `0x1111111122222222`/`0x3333333344444444`) round-trips exactly, its PEM parses, and a PKCS#1 v1.5 SHA-1 (Prehashed, 20-byte input) test signature verifies through the parsed key and fails on tampering. PARITY: candidate head `528bbf3107b657e8790e36c8f819bb2ce73e371c` matches the pinned transform including the 452-then-drop-451 handling, closing the 452-vs-451 gap the Qwen2 audit reported for the earlier prototype; the candidate is stricter (strict UTF-8, RSA-2048 assertion). TALLY: first 472 bytes are the VFS certificate; bytes 0x1D8..0x1F8 byte-reversed are the X25519 server public key; the final 20 bytes are the version key; only the first 472 bytes participate in VFS key derivation. UNRESOLVED: the real-sample golden vector, because the Windows `10071800` tally/certificate was not obtainable in this runtime and game-derived material stays external. Negative finding: the pinned upstream test suite contains no certificate/PEM golden vector at all. Phase B stays open; gates 2 through 4 untouched; Phase C not authorized; no CDB code added to Kyouka Beta.