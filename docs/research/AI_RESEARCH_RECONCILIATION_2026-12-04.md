# Three-Agent Research Reconciliation — 4 December 2026

**Repository baseline reviewed:** `main` at `deaca05f513f8d7d6a8626725e410b9d824bd3a6`  
**Application version at review:** `1.0.77`  
**Scope:** independent reports for Tasks A–F in this directory (GPT, Mistral, and Qwen), checked against the current Kyouka source where relevant.  
**Disposition:** research reconciliation only. No application behavior or capability is changed by these findings.

## 1. How to read this reconciliation

The six task groups each have three reports. A report's self-assigned `VERIFIED` label describes what that researcher says it executed; this synthesis does not pretend that the project maintainer independently repeated every network acquisition or binary parse. The distinctions below are deliberate:

- **Cross-agent agreement:** at least two reports reach compatible conclusions, or independent reports support different parts of the same conclusion.
- **Single-agent execution:** one report claims an executed experiment while the other agents were blocked or did not execute the same experiment.
- **Source-verified:** the current Kyouka source/tests establish the behavior or limitation.
- **Unresolved:** the required raw bytes, same-platform comparison, full row comparison, or independent review is still missing.

The detailed raw evidence remains in the individual task files. This file reconciles it; it is not a replacement for the source reports.

## 2. Executive decision

1. **Story M2 remains complete for the three repository-committed files** `1001012`, `1209003`, and `1236001`. Task A improves their platform/version provenance: the pinned PriconneAssetExtractor commit is Windows `10071600`, while Task A–Qwen reports that the same three manifest rows also occur in the live Windows `10071800` manifest with the exact same MD5, pool token, and size. Do not relabel the pinned commit itself as `10071800`.
2. **The three-agent Story research is not broad format acceptance.** The existing parser has source-confirmed edge cases, and the only new command-family census is from the existing `1236001` sample. No new diverse Story ID was integrated through Parser Lab in Tasks A–F.
3. **Monster descriptions remain Master DB-backed in the evidence examined.** Four bounded bundles were reportedly acquired and searched by Task B–Qwen, but their platform provenance is not uniformly established as Windows. Task F separately acquired and parsed Windows `consttext` and a Windows `unit_chara_serif` sample. This supports a new UI-constant text family, not a second source for Monster or character-dialogue text.
4. **The certificate-to-PEM algorithm now has substantially stronger independent golden-vector evidence.** Task C's GPT, Mistral, and Qwen reports use separate implementations and an upstream V2 anchor. This satisfies the algorithm-level synthetic-vector objective; it does not by itself close all CDB Phase B gates.
5. **Task D–Qwen reports a full Windows `10071800` `0003.cdb` replay using two implementations and matching input/output identities.** GPT and Mistral could not reach the binary from their environments. Record this as a strong, two-implementation researcher reproduction, not three-agent consensus or an independent rerun by a second successful researcher.
6. **CDB Phase B remains OPEN; Phase C is NOT AUTHORIZED.** The real Windows replay has a successful task report, but full SQL schema/row-multiset reconciliation and a separate security review of the exact final candidate head remain outstanding. Kyouka Beta still has no CDB reader.

## 3. Task A — Story coverage, source provenance, and DB correlation

### 3.1 Resolve the apparent manifest disagreement

The reports compared different platform and version snapshots:

- The valid PriconneAssetExtractor commit is `122eda14a390d1f7b911c2c408dd71df7ac2d64f`. Its `versions.json` maps the JP host to **Windows TruthVersion `10071600`**.
- The 40-character spelling above is valid. The 39-character typo `122eda14a3901d7f911c2c408dd71df7ac2d64f` is invalid and appears in the earlier acceptance-test comment / roadmap references; it must not be cited as a real commit.
- Task A–Qwen reports that it separately fetched the live Windows TruthVersion `10071800` Story manifest and found the same three repository sample rows and exact size/MD5/pool-token identities. Therefore the three current raw files are reported to be valid Windows `10071800` assets too; that does **not** change the version mapping of the older PriconneAssetExtractor commit.
- The `esterTion/redive_master_db_diff` commit `3253b6b85f1cbccc61602fba174b51f1c05b7c3f` contains iOS manifest identities. Its field-2 hashes and field-3 pool tokens must not be copied into Windows asset provenance. For `storydata_1001012`, Task A–Qwen reports a direct Windows/iOS comparison: same size and byte-identical `m_Script` payload, with one whole-file byte differing at the Unity target-platform field (Windows 19 vs iOS 9). This demonstrates a platform metadata difference for that one sample, not a universal rule for all Story assets.

### 3.2 Sample-level conclusions

| Story ID | What the reports support | Remaining boundary |
|---|---|---|
| `1001012`, `1209003`, `1236001` | Three files already committed to Kyouka passed integrated UnityPy / Parser Lab / inventory acceptance in PR #120. Task A–Qwen reports their exact rows also occur in live Windows `10071800`. | This is three-file acceptance, not coverage of all Story families, TruthVersions, or commands. |
| `5222005` | The older supplied sample has a sample-specific `seven_story_data` relation (`story_id=5222005`, `event_id=10222`, `story_index=6`). Task A–Qwen reports a Windows `10071800` manifest row matching its old size and MD5 (`17,169` bytes; `285341cf0691e190527225975a54f44a`; token `5606bb502729706d`). | That current manifest acquisition is reported by one agent; this file was not added to the repository's three-file integrated acceptance suite. Do not conflate it with `1236001`. |
| `0000011` and other proposed IDs | Manifest/DB-led candidates can broaden sample selection. | A filename or manifest group such as `tutorial0` is not proof of semantic Story family. Acquire and parse a bounded Windows sample before classification. |
| `1236001` DB row | Source routing makes `story_detail.story_id=1236001` a plausible/documented route for a prefix-1 Character Story. | The actual `10071800` DB row/title/requirement values were not fetched and matched in this task set. Do not promote a documented route to an observed row match. |

Task A–Mistral reports 45 distinct command-ID values in the existing `1236001` payload, including observed VO, CHOICE, TAG, and MULTI_LIPSYNC occurrences, and notes a co-resident `lipsync_1236001` object. These are **observations of command IDs in one sample**, not proof that the high-level parser correctly handles every variant. The other two reports also identify the need for per-command coverage and additional IDs.

### 3.3 Source-confirmed parser gaps

Current `src/story_deserializer.py` confirms two preservation risks:

- Unknown numeric command IDs are normalized to `CommandId.UNKNOWN`; the original unknown numeric value is not retained in the command model.
- The raw deserializer only appends commands with argument data, so a valid zero-argument command can be silently dropped.

The high-level story projection also handles only a subset of command families. Before claiming broader compatibility, record a per-command-ID histogram on representative real Windows samples and add bounded tests for unknown IDs, zero-argument commands, VO, CHOICE, TAG grouping, INSERT_STORY, and other observed variants. Do not infer semantic support from a command's presence in the enum.

## 4. Task B and F — Monster, constant text, and supporting assets

### 4.1 Monster descriptions

The three Task B reports support the existing Kyouka distinction:

- `unit_enemy_data` is the core Master DB Monster name/description source in the examined `10071800` export evidence (2,482 rows; Japanese text in the relevant columns).
- Kyouka source implements `enemy_comment_override.enemy_id = enemy_parameter.enemy_id`; it does not implement a join from that override table to `unit_enemy_data`.
- The current export filename for `enemy_comment_override` remains unresolved. Its 261-row count is observed in the previously supplied DB, not proof that the matching current hashed SQL export has been located.
- Task B–Qwen reports exact text-fingerprint absence in four bounded acquired bundle payloads. This negative result applies only to those four exact payload hashes and tested strings. It is not proof that Monster text is absent from every CDN resource.

**Platform correction:** Task B–Qwen labels its four sample set Windows, but its pinned manifest source is the `esterTion/redive_master_db_diff` snapshot, whose manifest files are iOS. Its `consttext` row exactly matches the known iOS row (`b4677e46...` / `eb262277b5d1cfc7`), not the Windows row. The Windows provenance of the other three Task B bundles is not established by the cited row set. Do not use Task B's negative scans as Windows-specific evidence until each file is re-pinned by its own platform-specific manifest identity.

### 4.2 Direct Windows constant-text resource

Task F–Qwen reports a bounded Windows TruthVersion `10071800` acquisition and manual Unity object parse of `a/consttext_consttext.unity3d`:

- 197,638 bytes; manifest MD5 `dc64fb548d5521d203e35066c46fb7c1`; pool token `d86f65e5d9f7a393`; local SHA-256 `3af3b95c4cb522951643dce78d8bda719d914d26a0e2398178a9bf5283bb921b`.
- Unity target platform 19; `Elements.ConstTextScriptableObject` with 10,092 key/string entries (10,092 total).
- Five exact Homescreen `unit_comments` fingerprints were absent from the parsed payload.

This establishes a **direct CDN text family for UI/system constants**, not a duplicate of the tested Homescreen dialogue text. Exact Guildhouse and Skill fingerprint checks were prepared but did not complete, so their result remains unresolved.

Task F–Qwen also reports that Windows `a/unit_chara_serif_100101.unity3d` (15,315 bytes; SHA-256 `fe0432e5872d93371902be4a0be9a3cc60e0383d2c6bfc9a8dca48d49c43cda2`) is a texture/image wrapper with a Texture2D and no Japanese text object. The word `serif` in its resource name is not evidence of a text payload.

**Net source map:** keep Monster descriptions and the tested Homescreen/Guildhouse/Skill text as Master DB-backed in current evidence; keep voice and visual/icon resources as supporting media unless byte-level text evidence establishes otherwise. Add UI/system labels as a separate direct CDN text family.

## 5. Task C and D — Coneshell V3 research evidence

### 5.1 Task C: certificate-to-PEM algorithm

The three Task C reports independently derive and exercise the certificate transform from pinned `LukeFZ/LibConeshell` source using separate implementations (C/C11, TypeScript, and Python). They use the upstream 113-word V2 public-key constants as an external anchor and add synthetic V3 472-byte certificate / PEM vectors with independent parsing and signature-verification controls.

**Reconciled result:** the certificate-to-PEM transform and fixed synthetic golden-vector objective have strong cross-agent support. The synthetic vector is not a real CDB certificate and does not, by itself, prove an acquired game's tally identity. Preserve that boundary.

### 5.2 Task D: Windows `0003.cdb` real-file replay

Task D–Qwen reports a successful direct acquisition of the original Windows TruthVersion `10071800` pool object and replay through two implementations:

| Identity / gate | Task D–Qwen reported value |
|---|---|
| Manifest SHA-256 | `55022880c499d8deb38fe28ba3aca2402d9d2e065a381b8e27d2085132d2ab36` |
| Windows manifest row | `a/masterdata_master_0003.cdb`, MD5 `94cbee8de322e37c14764107de642741`, pool token `d2bfbf1836a4f5bb`, 30,506,739 bytes |
| Raw CDB SHA-256 | `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473` |
| RSA | RSA-2048 PKCS#1 v1.5 / SHA-1 prehash verification reported valid |
| AES-GCM | AES-128-GCM authentication reported successful, separately from RSA |
| Decrypted SQLite | 112,132,096 bytes; `PRAGMA quick_check = ok`; 2,024 `v1_*` tables + `sqlite_stat1` |
| Decrypted output SHA-256 | `e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d` |

The two implementations reportedly use `cryptography` and a clean-room C#-derived port with PyCryptodome / raw RSA modular exponentiation, plus separately implemented raw-LZ4 decoding. They report byte-identical output hashes. Task D–GPT and Task D–Mistral were blocked before raw CDN acquisition (DNS/network access) and did not verify or falsify these results.

**Evidence status:** this is stronger than the earlier single Qwen result and is a named dual-implementation replay report. It is still **one successful researcher/task report**, not three-agent consensus or an independent second successful acquisition by GPT/Mistral. The candidate's pinned `cryptography` version was 46.0.4 while Task D–Qwen used 42.0.5 for Implementation A; record this environment deviation. Keep project-level real-file acceptance pending an independent maintainer/second-researcher replay or a reproducible externally reviewable run artifact. Do not describe a DNS failure as evidence the file is absent.

## 6. Task E — SQL export inventory versus actual decrypted SQLite

The three Task E reports agree that the **full real Windows SQLite-to-export comparison was not executed** in this task set.

Established export-side facts include:

- The pinned SQL-export tree has 2,024 hash-named `v1_<64hex>.sql` files and six ordinary named SQL files: `visual_customize`, `voice_group`, `voice_group_chara`, `vote_data`, `vote_info`, and `vote_unit`.
- Do not confuse those six ordinary filenames with the separate six semantic text-family labels sometimes discussed in prior research (five hashed families plus `enemy_comment_override`, whose export filename is still unknown).
- The accompanying manifest files in the `esterTion/redive_master_db_diff` revision are iOS identities. The SQL export package is a TruthVersion `10071800` supporting dataset, but it has not been established as a Windows export counterpart to the decoded Windows CDB.
- Task E–Qwen reports a prior partial comparison (13 row counts and one `unit_comments` full-table equality claim). Those results are not a complete all-table schema/row-multiset reconciliation and were not reproduced by the Task E GPT/Mistral runs.
- Task E–GPT and Task E–Mistral inspected export-side schemas and the six named files but lacked the decoded Windows SQLite payload. Task E–Qwen validated a deterministic reconciliation procedure on synthetic SQLite/export data only.
- The SQL exporter's serialization may lose SQLite distinctions (for example NULL versus empty text, storage-class distinctions, and BLOB handling). The comparator must preserve original SQLite storage classes and duplicate multiplicity and report exporter-side lossy transforms rather than silently normalizing them.

**Gate 3 remains OPEN.** Counts, selected records, synthetic tests, and public SQL exports do not substitute for the full decoded-Windows-SQLite comparison.

## 7. CDB gate status after Tasks C–E

| Issue #100 gate | Reconciled status |
|---|---|
| Gate 1 — independent certificate/PEM vector | **Algorithm-level vector evidence substantially satisfied** by three separate implementations and an upstream V2 anchor. Preserve the real-game tally/certificate identity as a separate sample-specific claim. |
| Gate 2 — exact Windows `0003.cdb` replay | **Successful dual-implementation replay reported by Task D–Qwen; independent second successful researcher/maintainer replay still pending.** GPT/Mistral were blocked before acquisition. |
| Gate 3 — full SQL reconciliation | **OPEN.** No complete schema + row-multiset comparison against the exact decoded Windows SQLite was run. |
| Gate 4 — separate source/security review | **OPEN.** The transform/vector work is not a substitute for a review of the exact final candidate head and its security properties. |

`0004.cdb` and its detached `.sig` remain a separate opaque investigation. No CDB reader, dependency, writer, signer, rebuilder, or repack path is added to Kyouka Beta. Phase C is not authorized.

## 8. Agreed next actions

1. Extend Story coverage with a small, explicitly selected set of **Windows** `10071800` raw IDs chosen to exercise new Story families. Record exact manifest provenance and parser output; do not commit new raw game files without separate authorization.
2. Add command-level observability and regression tests for unknown IDs and zero-argument commands before broad parser claims. Preserve original command IDs and raw arguments in bounded diagnostic metadata where safe.
3. Re-pin Task B candidate bundle identities against the Windows manifest and rerun only the exact Monster fingerprints that are still useful. Keep the existing four-payload negative result bounded to its measured byte identities.
4. Complete the pending Guildhouse/Skill exact-fingerprint checks against the acquired Windows `consttext` payload, then stop if the evidence already classifies it as UI constants only.
5. Re-run Windows `0003.cdb` acquisition and replay independently from the Task D environment (or produce an exact reproducible package/run artifact for external review), preserving the input/output hashes and separate RSA/GCM outcomes.
6. Run the full schema/row-multiset comparator against the exact decoded Windows SQLite and the pinned SQL exports, explicitly addressing platform provenance and exporter type loss.
7. Obtain a separate security review of the final exact Kyouka-Reference candidate head. Keep Kyouka Beta integration blocked until all Issue #100 gates are accepted.

## 9. Source report index

- [Task A — GPT](TaskA_GPT.md) · [Mistral](TaskA_Mistral.md) · [Qwen](TaskA_Qwen.txt)
- [Task B — GPT](TaskB_GPT.md) · [Mistral](TaskB_Mistral.md) · [Qwen](TaskB_Qwen.txt)
- [Task C — GPT](TaskC_GPT.md) · [Mistral](TaskC_Mistral.md) · [Qwen](TaskC_Qwen.txt)
- [Task D — GPT](TaskD_GPT.md) · [Mistral](TaskD_Mistral.md) · [Qwen](TaskD_Qwen.txt)
- [Task E — GPT](TaskE_GPT.md) · [Mistral](TaskE_Mistral.md) · [Qwen](TaskE_Qwen.txt)
- [Task F — GPT](TaskF_GPT.md) · [Mistral](TaskF_Mistral.md) · [Qwen](TaskF_Qwen.md)
