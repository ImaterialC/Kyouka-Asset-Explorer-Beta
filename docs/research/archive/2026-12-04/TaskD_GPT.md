# M4 — Independent Windows TruthVersion 10071800 `0003.cdb` Replay Report

**Research date:** 2026-12-04  
**Repository:** `ImaterialC/Kyouka-Asset-Explorer-Beta`  
**Task:** Independent replay of Windows `10071800` `0003.cdb` acquisition, RSA verification, AES-GCM authentication, decryption, and SQLite validation  
**Disposition:** **BLOCKED AT CDN MANIFEST / RAW ACQUISITION — NOT INDEPENDENTLY REPRODUCED**  
**Milestone:** M4 — CDB Phase B; Issue #100 remains open

## 1. Executive conclusion

This attempt independently confirmed the live JP `TruthVersion` endpoint currently reports `10071800`. It did **not** independently resolve the Windows `masterdata_assetmanifest` row or acquire the Windows `0003.cdb` pool object. The exact CDN manifest and object URLs were inaccessible from the research tools; the local Linux runtime also could not resolve the CDN hostname (`Temporary failure in name resolution`). No raw CDB, 524-byte tally, or 472-byte certificate was present in the accessible workspace or either inspected repository tree.

Consequently, no input size, input MD5, input SHA-256, RSA signature, AES-GCM authentication, decrypted SQLite result, `PRAGMA quick_check`, or output SHA-256 was independently tested. Qwen's reported input and output identities remain **RESEARCHER-REPORTED**. This is an access blocker before cryptographic processing, **not** evidence that the resource is absent or that the format is invalid.

**First incomplete gate:** Gate 1 — the live TruthVersion was resolved, but the exact Windows manifest row and a pinned manifest revision were not obtained. The first hard runtime failure was CDN name resolution / inability to retrieve the manifest. Gate 2 (raw CDB acquisition) was therefore also blocked. No claim of partial decryption or signature verification is made.

## 2. Research objective and scope

The objective was to reproduce the exact Windows-platform target for TruthVersion `10071800`:

- Original resource path: `a/masterdata_master_0003.cdb`
- Manifest name: `masterdata_assetmanifest`
- Qwen-reported pool token: `d2bfbf1836a4f5bb`
- Qwen-reported expected input size: `30,506,739` bytes
- Qwen-reported manifest field-2 content MD5: `94cbee8de322e37c14764107de642741`
- Qwen-reported input SHA-256: `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473`
- Qwen-reported decrypted SQLite size: `112,132,096` bytes
- Qwen-reported decrypted SQLite SHA-256: `e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d`

The exact 524-byte tally (or its 472-byte VFS certificate) is also required for the RSA publisher-signature gate. The task remained read-only: no application changes, no CDB writer/signer/repacker, no public SQLite mirror substitution, and no use of `0004.cdb` or its detached `.sig`.

## 3. Sources and pinned revisions inspected

### Kyouka Asset Explorer Beta

- Live `main` at inspection: [`275eb01ec434fbe5f70ea047c54c9b35a6a42494`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/commit/275eb01ec434fbe5f70ea047c54c9b35a6a42494), application version `1.0.77` (`src/__init__.py`). This is newer than the supplied `9e6b07d...` baseline.
- `AGENTS.md` blob: `21dc2b776ed305db635b15579ed26af194f7bddf`.
- `AI_INDEX.md` blob: `2c0b7bef40a1b8a860524f0b4ed26ff197084084`.
- [`CDB_PHASE_B_STATUS.md`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/CDB_PHASE_B_STATUS.md), blob `ab01c10736ac7ab58a6ff36b20235ac015430a5a`.
- [`docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md`](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md), blob `8fbcb456a898821abf349f943c5b74b4092829c4`.
- Issue [#100 — Phase B gate](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100) was checked live and remains open.

### PR #120 and live repository state

- PR [#120](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/120) is no longer active: it was merged on 2026-12-04 at `00:15:05Z`.
- The supplied head `b1bec8fd761e0d58cb12254f515e2c70a4f1c265` did pass run [47233755642](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47233755642), which GitHub reports was for that exact head.
- The final PR head was `71e0413f02f10d9e81ebc44b8fd8e802ef0ef2c5`; final exact-head run [47234226169](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47234226169) completed successfully with 466 tests on Windows and 466 on Ubuntu (one skip on each). The squash/merge commit is current `main` `275eb01...`.
- These are Story / Delta validation results and are **not evidence for CDB acquisition or parsing**.

### Kyouka-Reference Coneshell candidate

- PR [#8](https://github.com/ImaterialC/Kyouka-Reference/pull/8) remains open and unmerged at head `528bbf3107b657e8790e36c8f819bb2ce73e371c`.
- Candidate source: `Coneshell_V3_Hardened_Research_Package/coneshell_v3.py`, Git blob `a95802b1bf305e865586e66cd48c41813c832971`; package `SHA256SUMS.txt` records source SHA-256 `ac400e71ca4cbecaf0b136908b8e34f8b95a8e46ef7b5ff9c9f099dc872f7235`.
- Runtime dependency: `cryptography==46.0.4`; development dependency: `pytest==9.0.2`. CI logs show transitive `cffi==2.1.1` and `pycparser==3.12`.
- Workflow: [`.github/workflows/coneshell-v3-research.yml`](https://github.com/ImaterialC/Kyouka-Reference/blob/528bbf3107b657e8790e36c8f819bb2ce73e371c/.github/workflows/coneshell-v3-research.yml), blob `e659996fe0fd6267e8351452be7d56bac48f094e`; matrix is Ubuntu/Windows, Python 3.13.
- Exact-head synthetic CI: [run 47189613762](https://github.com/ImaterialC/Kyouka-Reference/actions/runs/47189613762). Retrieved job logs show Ubuntu Python `3.13.18`, 35 passed; Windows Python `3.13.17`, 34 passed and 1 skipped (FIFO-only test, because `os.mkfifo` is unavailable on Windows). Package SHA-256 checks and compile checks passed on both platforms.
- The candidate package explicitly contains no retail CDB, decrypted DB, tally, VFS certificate, private key, or proprietary DLL. Its synthetic CI is not a real-file replay.

### Upstream source and manifest false lead

- Static source reference: [`LukeFZ/LibConeshell`](https://github.com/LukeFZ/LibConeshell/tree/d73320b1183b6e6b7c5535734f0498bbcc7dc0e1) pinned at `d73320b1183b6e6b7c5535734f0498bbcc7dc0e1`.
- Qwen2 static audit: [`Coneshell_V3_Qwen2_Code_Audit.md`](https://github.com/ImaterialC/Kyouka-Reference/blob/main/Coneshell_V3_Qwen2_Code_Audit.md), blob `fd0890bb3542da98fa14b71109905c627a869936`. It explicitly records that its reviewer did not perform an exact-binary reproduction.
- An older tracked manifest was inspected only to reject it as a target source: `ImaterialC/PriconneAssetExtractor` commit `3613f2e81a8191c873613fceee8b9931a7617f7e` (2026-11-17); `manifest/masterdata_assetmanifest` blob `e024d35de33a300b176cc14b7a01b0b6b24f8b20`. Its sole 0003 row is `a/masterdata_master_0003.cdb,cf3753a16e88ae15dd0af4eb65eefe40,124b52edb7bc97a8,every,14944321,`. This does not match the reported 10071800 Windows target and has no platform/TruthVersion pin; it was not used as a substitute.

## 4. Methodology and tools actually used

1. Read repository `AGENTS.md` and `AI_INDEX.md`, then the routed CDB status, CDB research synthesis, and Issue #100 acceptance gate.
2. Rechecked current `main`, PR #120 and its two relevant CI heads, Issue #100, Kyouka-Reference PR #8, its changed-file list, candidate source, dependency pins, workflow, package checksums, and exact-head CI job logs.
3. Inspected current Kyouka source URL construction:
   - `src/config.py` defines the JP host `prd-priconne-redive.akamaized.net` and Windows asset manifest template `dl/Resources/{TruthVersion}/Jpn/AssetBundles/Windows/manifest/{manifest_name}`.
   - `src/asset_bundle.py` builds the pool URL as `dl/pool/AssetBundles/{pool_token[:2]}/{pool_token}`.
4. Fetched the live JP version JSON endpoint and obtained `TruthVersion=10071800`, `hash=70030f0182609d42e5ed6981a2003c7c`, `PrefabVer=10046900`.
5. Attempted to open the derived Windows manifest URL and Qwen-reported pool-object URL. Both were inaccessible via the browser retrieval tool; no HTTP status or response body was obtained.
6. Tested CDN hostname resolution from the local Linux runtime. Both `urllib` retrieval and `socket.getaddrinfo` failed with `Temporary failure in name resolution`.
7. Inspected recursive Git trees for current Kyouka Beta `main` and Kyouka-Reference PR #8. Neither tree contains `.cdb`, `.db`, SQLite, tally, or certificate files. `/mnt/data` and the inspected temporary workspace also contained no target input or tally/certificate.

No candidate parser command, RSA verification, AES-GCM decryption, SQLite open, or hash computation over a CDB input was executed. No repository file or branch was modified.

### Local research environment

| Component | Observed value |
|---|---|
| OS / kernel | Linux x86_64, kernel `6.18.64`, glibc `2.41` |
| Python | `3.13.5` |
| SQLite library | `3.46.1` |
| `cryptography` installed in research runtime | `46.0.4` |
| `requests` installed in research runtime | `2.32.5` |

This was not a Windows runtime. The Windows CI above exercised synthetic fixtures only.

### Network commands and results

The local network probe used:

```python
import urllib.request
url = "https://prd-priconne-redive.akamaized.net/"
urllib.request.urlopen(url, timeout=12)
```

Result: `URLError: <urlopen error [Errno -3] Temporary failure in name resolution>`.

A separate `socket.getaddrinfo("prd-priconne-redive.akamaized.net", 443, type=socket.SOCK_STREAM)` returned `gaierror: [Errno -3] Temporary failure in name resolution`.

The candidate CI commands (verified from the workflow and logs, **not run against the retail sample in this research attempt**) were:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
python -m compileall -q coneshell_v3.py test_coneshell_v3.py
python -m pytest -q
```

Those commands validate the candidate package and synthetic tests only.

## 5. Raw target identity and hash record

All values below are separated into reported expectations and independently observed values. The expected identifiers are copied from the repository's CDB synthesis / Kyouka-Reference candidate README, which preserve Qwen's report; they are not promoted to verified facts by this attempt.

| Evidence field | Target / expected value | Independent result | Classification |
|---|---|---|---|
| Platform | Windows | Target platform specified in Qwen report and candidate invocation; Windows manifest not acquired | `UNRESOLVED` |
| TruthVersion | `10071800` | Live JP version endpoint returned `10071800` | `VERIFIED` |
| Endpoint `hash` | `70030f0182609d42e5ed6981a2003c7c` | Live endpoint returned this value; repository synthesis says it matches the iOS 0003 field-2 MD5, not Windows | `VERIFIED` as endpoint value; **not** a Windows digest |
| Manifest name | `masterdata_assetmanifest` | Named by candidate README / Qwen replay command | `DOCUMENTED RELATIONSHIP` |
| Pinned Windows manifest revision | Not supplied | Current Windows manifest not fetched; no blob hash, ETag, or manifest SHA-256 available | `UNRESOLVED` |
| Original CDN path | `a/masterdata_master_0003.cdb` | Qwen-reported path; not independently read from live Windows manifest | `UNRESOLVED` |
| Pool token | `d2bfbf1836a4f5bb` | Qwen-reported; pool URL not fetched | `UNRESOLVED` |
| Manifest field-2 content MD5 | `94cbee8de322e37c14764107de642741` | Expected value only; no current Windows manifest row or local input | `UNRESOLVED` |
| Expected input size | `30,506,739` bytes | Expected value only; no input file | `UNRESOLVED` |
| Actual local input size | — | Not available / not measured | `UNRESOLVED` |
| Actual input MD5 | — | Not computed | `UNRESOLVED` |
| Expected input SHA-256 | `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473` | Qwen-reported only | `UNRESOLVED` — `RESEARCHER-REPORTED` |
| Actual input SHA-256 | — | Not computed | `UNRESOLVED` |
| Tally / certificate | 524-byte tally or 472-byte VFS certificate | Required sizes are documented by the candidate; actual bytes unavailable | `UNRESOLVED` |
| Expected decrypted output size | `112,132,096` bytes | Qwen-reported only | `UNRESOLVED` — `RESEARCHER-REPORTED` |
| Expected output SHA-256 | `e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d` | Qwen-reported only | `UNRESOLVED` — `RESEARCHER-REPORTED` |
| Actual output SHA-256 | — | No output produced | `UNRESOLVED` |
| Unity internal object / Path ID | Not applicable to this CDB task | No UnityPy path used | `UNRESOLVED` / not applicable |
| Master DB table/key/field | Not examined | No SQLite database available | `UNRESOLVED` |

### Derived request URLs (not successfully fetched)

Based on the current Kyouka URL templates and the candidate's reported identifiers, the intended Windows manifest request is:

```text
https://prd-priconne-redive.akamaized.net/dl/Resources/10071800/Jpn/AssetBundles/Windows/manifest/masterdata_assetmanifest
```

The intended pool-object request, **conditional on the unverified Qwen pool token**, is:

```text
https://prd-priconne-redive.akamaized.net/dl/pool/AssetBundles/d2/d2bfbf1836a4f5bb
```

Neither URL yielded bytes in this environment. These are derived request targets, not proof that the manifest row or object was fetched.

## 6. Validation gates — each recorded separately

| # | Required gate | Result | Reason |
|---:|---|---|---|
| 1 | Resolve live TruthVersion and exact Windows manifest row | **PARTIAL / BLOCKED** | TruthVersion `10071800` verified. Exact Windows manifest row and pinned manifest revision not obtained. |
| 2 | Acquire original raw Windows `0003.cdb` | **BLOCKED** | CDN hostname resolution / browser access failed before bytes were received. No local copy exists in the inspected workspace or repository trees. |
| 3 | Verify input byte size | **NOT RUN** | No input file. `30,506,739` remains expected/reported only. |
| 4 | Verify manifest field-2 content MD5 | **NOT RUN** | No current Windows manifest row and no input file. |
| 5 | Compute actual input SHA-256 | **NOT RUN** | No input bytes. Qwen's `6d93bf...` remains researcher-reported. |
| 6 | Verify embedded RSA publisher signature | **NOT RUN** | No CDB signature bytes and no actual tally/certificate. RSA must remain a distinct gate. |
| 7 | Verify AES-GCM authentication | **NOT RUN** | No CDB header/ciphertext. AES-GCM must remain distinct from RSA. |
| 8 | Validate decrypted SQLite database | **NOT RUN** | No plaintext output. |
| 9 | Run SQLite `PRAGMA quick_check` | **NOT RUN** | No plaintext SQLite file. Qwen's `ok` is not independently reproduced. |
| 10 | Compute decrypted output SHA-256 | **NOT RUN** | No output file was produced. Qwen's `e953af...` remains researcher-reported. |

No gate from 3 through 10 is a pass. The candidate's synthetic tests do not alter these statuses.

## 7. Findings and evidence classifications

1. **`VERIFIED` — current TruthVersion.** The live JP endpoint returned `10071800` on 2026-12-04. The associated `hash` value is `70030f0182609d42e5ed6981a2003c7c`; the repository synthesis identifies that value as the iOS 0003 content MD5. It must not be substituted for the Windows digest.
2. **`UNRESOLVED` — exact Windows manifest row.** The Windows manifest URL could not be retrieved. The expected Windows row values (size, field-2 MD5, path and pool token) remain Qwen-reported. No manifest revision can currently be pinned.
3. **`UNRESOLVED` — original raw CDB and authentication material.** No CDB, tally, or certificate was available. No cryptographic or SQLite claim can be upgraded.
4. **`VERIFIED` — research-runtime access limitation.** The local Linux runtime could not resolve `prd-priconne-redive.akamaized.net`; the browser retrieval tool also reported the exact manifest and object URLs inaccessible. No HTTP status was received. This is an access limitation, not proof of resource absence.
5. **`VERIFIED` — older manifest snapshot is not the target row.** The inspected `PriconneAssetExtractor` file contains a different MD5, pool token, and size and is not pinned to Windows TruthVersion `10071800`. It was rejected as evidence for this task.
6. **`VERIFIED` — candidate CI is synthetic only.** Kyouka-Reference PR #8 passes its pinned-source package checks, compile step, and synthetic test matrix on Windows and Ubuntu. No real retail CDB/tally was used, so these results do not verify the requested sample.
7. **`VERIFIED` — Kyouka Beta remains without CDB reader integration.** Current `main` documents the CDB reader as not implemented. A recursive tree inspection found no CDB/SQLite/tally/certificate artifact in current Beta `main` or the PR #8 head.

## 8. Negative findings and unresolved questions

- No actual input/output hash comparison was possible; therefore there is no discrepancy result against the Qwen hashes.
- The live Windows manifest row is still missing. Its current content MD5 and pool token need fresh retrieval; a stale repository snapshot cannot substitute.
- The source and origin of the exact 524-byte tally / 472-byte certificate were not available in the inspected files. Its provenance and byte identity remain unresolved.
- RSA publisher verification and AES-GCM authentication have **not** been executed. A future report must not collapse them into one “signature/decryption passed” result.
- SQLite `quick_check` and output SHA-256 have **not** been executed.
- The separate Phase B gates for an independent certificate/PEM golden vector, the full 2,024-table versus SQL-export row-multiset reconciliation, and a separate source/security review remain open in Issue #100. They are outside this replay attempt but continue to block Phase B closure.
- `0004.cdb` and its detached `.sig` were not accessed or used.

## 9. Limitations and access blockers

- This research runtime is Linux, not Windows, and its DNS resolver cannot resolve the JP CDN hostname. A successful Windows synthetic CI job does not imply the CI runner had the sample or ran the real replay.
- The browser tool could retrieve the version JSON endpoint but not the CDN manifest or pool object. It returned no HTTP status code; do not describe the failure as HTTP 403 or a server-side not-found response.
- The raw CDB and tally/certificate were not attached to this task and were absent from the inspected repository trees and workspace.
- The candidate package source was inspected, but its CLI was not invoked in this attempt. No real CDB command, decryption, or SQLite validation was run.
- Actual CDB/tally material remains external, as required; no proprietary bytes were committed or redistributed.

## 10. Recommended next action and affected milestone

**M4 / CDB Phase B remains OPEN — critical acquisition blocker. Phase C is NOT AUTHORIZED.**

The next useful action is to repeat the acquisition step from a network-capable Windows host with access to the JP CDN:

1. Fetch the exact Windows `masterdata_assetmanifest` for TruthVersion `10071800`; preserve the manifest itself or record its SHA-256/ETag and retrieval timestamp so the manifest revision can be pinned.
2. Read and record the exact `a/masterdata_master_0003.cdb` row: field-2 content MD5, field-3 pool token, expected size, platform, and original path. Do not reuse the endpoint's iOS `hash` value or an older manifest.
3. Acquire only the one referenced pool object. Preserve the original bytes unchanged; record actual byte size, MD5 and SHA-256 before processing.
4. Obtain the exact 524-byte tally or 472-byte certificate with its provenance; keep it external unless redistribution permission is established.
5. Run the read-only candidate from Kyouka-Reference PR #8 at exact head `528bbf3107b657e8790e36c8f819bb2ce73e371c`, with pinned `cryptography==46.0.4` and `pytest==9.0.2` where tests are run. Record the exact OS/Python/dependency versions and command line.
6. Record RSA signature verification and AES-GCM authentication as separate outcomes; then validate SQLite, run `PRAGMA quick_check`, and hash the staged decrypted output. Preserve all intermediate failure statuses and do not report completion if any required gate fails.

Do not add the candidate to Kyouka Beta or change product scope as part of this research. Do not use a public SQLite mirror to stand in for the original CDN CDB.

## 11. Concise summary for `RESEARCH_NOTES.md`

**2026-12-04 — Independent Windows 10071800 `0003.cdb` replay attempt:** The live JP version endpoint was independently read and returned TruthVersion `10071800`, but the exact Windows `masterdata_assetmanifest` row and referenced pool object could not be retrieved from this runtime. The CDN hostname failed local DNS resolution and the browser tool could not access the manifest/object URLs; no HTTP status was returned. No raw CDB or 524-byte tally / 472-byte certificate was available in the workspace or inspected repositories. Consequently input size/MD5/SHA-256, RSA verification, AES-GCM authentication, SQLite validation/`PRAGMA quick_check`, and decrypted output SHA-256 were **not run**. Qwen's Windows identities remain **RESEARCHER-REPORTED**. The older `PriconneAssetExtractor` manifest snapshot has conflicting row values and was not used. Kyouka-Reference PR #8's Windows/Ubuntu CI verifies synthetic tests only. **M4 Phase B remains open; Phase C is not authorized.**

## 12. Supporting references

- [Live JP TruthVersion JSON](https://redive.estertion.win/last_version_jp.json)
- [Kyouka Beta current main commit](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/commit/275eb01ec434fbe5f70ea047c54c9b35a6a42494)
- [CDB Phase B status](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/CDB_PHASE_B_STATUS.md)
- [CDB research synthesis](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/275eb01ec434fbe5f70ea047c54c9b35a6a42494/docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md)
- [Issue #100 acceptance gate](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100)
- [Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8)
- [PR #8 exact-head synthetic CI run](https://github.com/ImaterialC/Kyouka-Reference/actions/runs/47189613762)
- [Pinned LibConeshell source](https://github.com/LukeFZ/LibConeshell/tree/d73320b1183b6e6b7c5535734f0498bbcc7dc0e1)
- [Older manifest source commit](https://github.com/ImaterialC/PriconneAssetExtractor/commit/3613f2e81a8191c873613fceee8b9931a7617f7e)
