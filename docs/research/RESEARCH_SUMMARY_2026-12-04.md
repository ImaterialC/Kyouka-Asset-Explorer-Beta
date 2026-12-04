# Research Summary and Adjudicated Findings

**Research set:** Tasks A–F, independently investigated by GPT, Mistral, and Qwen  
**Adjudication date:** 2026-12-04  
**Repository baseline used by the research:** Kyouka 1.0.77 / commit `275eb01ec434fbe5f70ea047c54c9b35a6a42494`  
**Current documentation PR baseline:** main `2e6acac4b96ee36ba3ba63359bc6b13f33871c6d`  
**Scope:** Research synthesis only. These findings do not add application capabilities.

> Start here for the cross-agent conclusions. Use [Research archive index](README.md) to locate the original reports. The full [parallel reconciliation](PARALLEL_RESEARCH_RECONCILIATION_2026-12-04.md) is the detailed adjudication record; original agent reports are preserved unchanged under [archive/2026-12-04](archive/2026-12-04/).

## Executive summary

The six parallel research tracks clarified Story sample provenance, parser coverage, Monster text ownership, Coneshell certificate transformation, one Windows CDB replay, SQL-export limitations, and a separate CDN text family.

The central corrections are:

- The three Story samples committed to this repository are Windows JP TruthVersion `10071800` assets. The earlier mismatch with esterTion's snapshot was a platform mismatch: that snapshot is iOS.
- Story parsing has exercised more command IDs than aggregate acceptance totals reveal, but command-level coverage and malformed-input behavior still need explicit instrumentation and tests.
- Monster names/comments remain Master DB-sourced on the evidence examined. The candidate-bundle negative from Task B was based on iOS manifest identities, so it is not an exhaustive Windows negative.
- The 472-byte Coneshell V3 certificate transform has independent synthetic-vector corroboration.
- Task D reports a successful real Windows `10071800` `0003.cdb` replay using two implementations. This is a researcher-reported, sample-specific result, not a Kyouka Beta feature.
- Full SQL reconciliation and an independent security review of the exact final CDB reader candidate remain open.
- `consttext_consttext.unity3d` is a direct CDN source for UI/system constants; `unit_chara_serif_*` is supporting texture data, not dialogue text.

## Adjudicated findings by task

### Task A — Story coverage and provenance

**Verified**
- The three repository samples map to Windows JP TruthVersion `10071800` manifest entries:
  - `1001012`: MD5 `12feafa5793939ebd679dc9d85968964`, pool `189ed01f9f9a9035`, 21,354 bytes.
  - `1209003`: MD5 `f6513c0822d16f6c9768f24bf8d64edb`, pool `391d0622e8e226ba`, 24,482 bytes.
  - `1236001`: MD5 `4eae5c720b427b775882fadfd55a3b59`, pool `ac567b92b639e3c4`, 19,623 bytes.
- Qwen's byte comparison found the corresponding iOS 1001012 object differs at a Unity target-platform byte while its Story payload is identical.
- Mistral recorded 45 distinct command IDs in sample 1236001 (1,688 commands), including VO, CHOICE, TAG, and MULTI_LIPSYNC. INSERT_STORY was not present in that sample.

**Unresolved / next**
- Parser Lab does not yet persist per-command-ID and argument-shape coverage. A successful parse is not proof that every command semantic is supported.
- Preserve unknown numeric command IDs; test malformed Base64, invalid UTF-8, zero-length arguments, zero-argument commands, and strict-versus-lossy decoding.
- The exact `story_detail.story_id=1236001` row/title mapping was not directly queried.
- Acquire an additional distinct Windows Story family, prioritizing 5222005, then tutorial 0000011 if needed.

### Task B — Monster text source

**Adjudicated**
- The evidence supports Monster names/descriptions and overrides remaining Master DB text.
- No dedicated enemy-description CDN manifest family was established in the investigated sources.
- The four-bundle negative reported by Qwen used iOS manifest identities from esterTion's snapshot, not Windows identities. It must not be presented as a Windows-wide proof.
- Task F later inspected Windows consttext, but did not record an exact rerun of the Monster fingerprints against that Windows object.

**Next**
- Resolve only a small set of candidate bundle identities from the live Windows 10071800 manifest, verify size/MD5/SHA-256, and inspect through the integrated UnityPy Parser Validation Lab before making stronger negative claims.

### Task C — Certificate-to-PEM transform

**Verified for synthetic vectors**
- GPT, Mistral, and Qwen independently checked the 472-byte certificate transformation described by pinned LukeFZ/LibConeshell source.
- Separate implementations and crypto tooling corroborated the transformed 451-byte PEM and RSA-2048 public-key semantics.
- This validates the transform on synthetic test vectors; it does not prove all retail certificates or all CDB versions.

### Task D — Windows 0003.cdb replay

**Reported as verified for the named sample**
- Task D Qwen reports acquisition of Windows TruthVersion 10071800 `a/masterdata_master_0003.cdb`:
  - Size: 30,506,739 bytes.
  - Manifest MD5: `94cbee8de322e37c14764107de642741`.
  - Input SHA-256: `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473`.
  - Decrypted SQLite size: 112,132,096 bytes.
  - Output SHA-256: `e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d`.
- The report describes two implementations producing matching results, separate RSA and AES-GCM success, and SQLite `PRAGMA quick_check=ok`.
- GPT and Mistral could not acquire the binary in their environments; this is an access limitation, not contradictory evidence.

**Boundary**
- This is a report-backed, exact-sample result. It does not establish general CDB support, 0004 support, or a Kyouka Beta capability. The maintainer runtime did not independently reproduce the CDN acquisition.

### Task E — SQL export inventory and reconciliation

**Verified inventory / open comparison**
- The iOS-derived SQL export set contains 2,030 files: 2,024 hash-named exports and six ordinary named exports.
- The exporter can lose SQLite storage-class distinctions (including NULL, TEXT, BLOB, INTEGER, and REAL) and does not preserve every value safely.
- Synthetic reconciliation tests validate a comparison method only.

**Gate remains OPEN**
- No full schema and row-multiset comparison against the exact decoded Windows SQLite output was completed.
- Any future match is cross-platform logical reconciliation (iOS-derived SQL exports versus Windows decoded DB), not Windows self-consistency.
- Preserve NULLs, SQLite storage classes, and duplicate row multiplicity. Do not commit proprietary game DB bytes.

### Task F — Secondary CDN text and supporting assets

**Verified in the inspected Windows 10071800 samples**
- `consttext_consttext.unity3d`: 197,638 bytes; MD5 `dc64fb548d5521d203e35066c46fb7c1`; SHA-256 `3af3b95c4cb522951643dce78d8bda719d914d26a0e2398178a9bf5283bb921b`; pool `d86f65e5d9f7a393`.
- It contains 10,092 key/string UI and system constant entries. Five selected Homescreen fingerprints were absent.
- Exact Guildhouse and Skill fingerprint reruns were interrupted and remain pending.
- `unit_chara_serif_100101.unity3d` is a supporting texture/image bundle, not text.

**Preserve existing source map**
- Homescreen: Master DB `unit_comments`; `vo_cmn_*` is supporting audio.
- Guildhouse: Master DB `room_unit_comments`; `vo_room_*` is supporting audio.
- Skill/action: Master DB `skill_data` / `skill_action`; `icon_skill_*` is supporting icon.
- Story: `storydata2` CDN bundles.
- UI/system constants: `consttext_consttext.unity3d` is a separate direct CDN text family.
- `unit_chara_serif_*`: supporting texture/image, not text.

## Consolidated status and gates

| Area | Status | What the status means |
|---|---|---|
| Three repository Story samples | COMPLETE | Integrated acceptance exists and sample provenance is corrected to Windows 10071800 |
| Story parser command coverage | IN PROGRESS | More diagnostics and edge-case tests are needed |
| Monster text source map | BOUNDED | Master DB source remains; investigated CDN negative is not exhaustive |
| CDB certificate transform | VERIFIED | Independent synthetic vectors; not universal retail proof |
| Windows 0003.cdb replay | REPORTED VERIFIED | Task D dual-implementation report for one exact sample |
| CDB Phase B Gate 3: full SQL reconciliation | OPEN | No real full schema/row-multiset comparison |
| CDB Phase B Gate 4: independent final security review | OPEN | Exact final hardened candidate head still requires separate review |
| CDB Phase C | NOT AUTHORIZED | Do not begin until Phase B is closed and authorization is explicit |
| Kyouka Beta CDB reader | NOT IMPLEMENTED | Research results are not integrated application capability |

## Priority next actions

1. Add Parser Lab per-command-ID counts, argument-shape diagnostics, and preservation of unknown numeric IDs; add malformed/edge-case tests.
2. Acquire one additional Windows Story family (5222005 first) and record exact manifest provenance.
3. Rerun exact Monster and Guildhouse/Skill fingerprints against the Windows consttext sample; keep candidate bundle checks bounded.
4. Complete Gate 3 against the externally retained decoded SQLite output using a type-preserving, duplicate-aware comparator.
5. Complete Gate 4 as an independent review of the exact final hardened Kyouka-Reference candidate head.
6. Keep Phase C unauthorized and do not integrate a CDB reader into Kyouka Beta while Phase B gates remain open.

## Evidence and interpretation rules

- Always record platform, TruthVersion, manifest path, expected size, field-2 MD5, field-3 pool token, and local SHA-256 together.
- A filename, numeric ID, or matching size is a candidate/correlation, not semantic proof.
- A failed CDN fetch is an access limitation, not proof that a resource does not exist.
- Separate source-code review, synthetic tests, sample-level observation, researcher-reported replay, and application integration.
- Current source/tests and live GitHub state remain authoritative for implementation and merge status.
- Keep proprietary game CDB/SQLite bytes, proprietary DLLs, and game-derived tally/certificate material external unless redistribution permission is established.

## Primary references

- [Detailed parallel reconciliation](PARALLEL_RESEARCH_RECONCILIATION_2026-12-04.md)
- [CDB 10071800 research synthesis](CDB_10071800_RESEARCH_SYNTHESIS.md)
- [Task A–F original reports](archive/2026-12-04/)
- [Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8) — research-only candidate, separate repository
- [Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100) — current CDB integration blocker
