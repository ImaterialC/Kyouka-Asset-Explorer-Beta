# Kyouka — Active Research Register

**Evidence snapshot:** 5 December 2026  
**Current implementation baseline:** Kyouka 1.0.88 · `main` `fcf78317bdf5fa139b38a30c85746e42083f9024`  
**Purpose:** This is the short, current research record. Read this first; open a detailed synthesis or archived source report only when the task requires it.

## 1. Product objective and evidence rule

Kyouka is the original-source datamining stage. Its success is discovering the actual CDN resource, previewing a bounded target set, acquiring the selected raw bytes, inspecting/indexing them, and preserving provenance for downstream use. A Master DB row, filename hit, ID correlation, SQL export, or public mirror is not a substitute for the original CDN source.

Keep these evidence levels separate: **DB relationship**, **manifest candidate**, **raw file acquired**, **object/text inspected**, and **semantic source confirmed**. Preserve TruthVersion/platform, manifest, raw CDN path, pool token, manifest content MD5, local size/MD5/SHA-256, Unity object/field/Path ID, and parser version as applicable.

## 2. Adjudicated source map

| Content | Current evidence-based source | Boundary |
|---|---|---|
| Homescreen dialogue | Master DB `unit_comments` | `vo_cmn_*` files are supporting audio, not the dialogue source. |
| Guildhouse dialogue | Master DB `room_unit_comments` | `vo_room_*` files are supporting audio. Exact Windows consttext fingerprint rerun remains pending. |
| Skill definitions/actions | Master DB `skill_data` / `skill_action` | `icon_skill_*` is a supporting icon relation, not skill text. Exact Windows consttext fingerprint rerun remains pending. |
| Monster names/descriptions | Master DB `unit_enemy_data` and related records in the examined dataset | No direct Monster-description CDN resource has been established. Earlier four-bundle negative used iOS manifest identities and is not a Windows-wide negative. |
| Story scripts | CDN `storydata2_assetmanifest` / `storydata_<id>.unity3d` | A filename candidate is not semantic proof; acquire and inspect the exact object. |
| UI/system constants | Direct CDN family `consttext_consttext.unity3d` | Qwen Task F reports 10,092 key/string entries in the Windows 10071800 sample. Five selected Homescreen fingerprints were absent; Guildhouse/Skill checks were interrupted. |
| Unit/character serif texture | Supporting visual asset | The inspected `unit_chara_serif_100101` sample is a texture/image resource, not a text source. |

## 3. Story sample evidence

The three repository Story samples have integrated Windows/Ubuntu UnityPy, raw Story parser, and inventory acceptance. Their manifest identities are pinned in `tests/test_story_sample_acceptance.py`.

For Story `1236001`, PR #132 restored a sample-level comparison:
- Story bundle: 19,623 bytes; MD5 `4eae5c720b427b775882fadfd55a3b59`; SHA-256 `25904609e52a037e1306dc36154223b9466950827c4f9cbaa1853b19fe1ae05c`.
- DB evidence source: supplied `PriconneMasterDatabase_10071800.db`, 52,756,480 bytes; SHA-256 `63e814c87a842bfd940687f965fc962f0a018e867113c8a410978d039f3c288e`.
- Row `story_detail.story_id=1236001`: `requirement_id=123601`, `story_group_id=1236`, title `トモ（ハロウィン） 第1話`, subtitle `仮装少女の人助け`.

**Automation boundary:** CI loads and decodes the committed Unity sample and compares TITLE/SITUATION against frozen values transcribed from the identified DB row. CI does not contain or query the SQLite database. The database reports `quick_check=ok`, `user_version=0`, and `application_id=0`; it does not authenticate its TruthVersion. This is a reproducible sample-level semantic match, not a universal DB↔CDN mapping.

Task A Mistral observed 45 command IDs in sample 1236001, including VO, CHOICE, TAG, and MULTI_LIPSYNC; INSERT_STORY was not present. Presence of an ID is not proof that all semantics for that command are implemented. More Story families/TruthVersions and command-specific acceptance remain open.

## 4. Master Data CDB / Coneshell

**Kyouka Beta:** Stage A raw `.cdb` / matching `.cdb.sig` acquisition is implemented by merged PR #130 (1.0.86). It discovers live manifest rows, previews bounded targets, downloads original bytes with exact size + field-2 content-MD5 verification, and stores SHA-256 provenance. M4A live acquisition is VERIFIED for Windows TruthVersion 10071800 at acquisition/hash scope only; exact byte digests are recorded below. Parser Lab treats CDB and .sig as unsupported/opaque.

**Platform identities are different, not conflicting:** Qwen reports the iOS 10071800 `0003.cdb` row as 30,409,188 bytes / MD5 `70030f0182609d42e5ed6981a2003c7c` / pool `09a0933e0a0055cd`; the Windows row used for Task D is 30,506,739 bytes / MD5 `94cbee8de322e37c14764107de642741` / pool `d2bfbf1836a4f5bb`. Never mix platform hashes.

| Gate | Adjudicated status | Boundary |
|---|---|---|
| 1. Certificate-to-PEM algorithm | **Verified at research/vector level** | GPT, Mistral, and Qwen independently checked the synthetic 472-byte certificate transform and 451-byte PEM semantics against pinned source. The candidate package's own self-generated round-trip fixture is not, by itself, an independent golden vector. |
| 2. Windows 10071800 `0003.cdb` | **RESEARCHER-REPORTED (pending maintainer replay)** | Task D Qwen reports matching input/output identities, separate RSA and AES-GCM success, and SQLite quick_check. GPT/Mistral were blocked before acquisition; maintainer-side replay of the exact sample/candidate is still required by Issue #100. |
| 3. Full SQL reconciliation | **OPEN** | No full schema + row-multiset comparison against the exact decoded Windows SQLite. The 2,024 hashed SQL exports plus six named exports are iOS-derived; the exporter can lose SQLite storage-class distinctions. |
| 4. Independent final security review | **OPEN** | Review the exact final hardened research-candidate head after evidence and CI are complete. |

The hardened reader candidate was merged into Kyouka-Reference `sandbox/coneshell-v3/` by PR #8; synchronized exact-head CI [47431118988](https://github.com/ImaterialC/Kyouka-Reference/actions/runs/47431118988) passed Windows and Ubuntu. It remains research-only and is not integrated into Beta. Issue #100 remains open; Phase B remains open; Phase C is **NOT AUTHORIZED**. `0004.cdb` and detached .sig remain opaque.

## 5. Active research work

1. **Stage A live acceptance:** run Kyouka against a network-capable JP Windows environment; record the actual manifest/platform/TruthVersion, target set, expected size/MD5, downloaded size/MD5/SHA-256, and byte preservation. Do not commit proprietary binaries.
2. **Issue #96 source map:** finish only useful, bounded Windows fingerprint checks (Guildhouse/Skill against consttext; small Monster candidates only where live Windows manifest identities exist). Keep unsupported or unproven sources explicitly unresolved.
3. **Story coverage:** select an additional distinct Windows Story family (5222005 is an identified candidate) and run integrated UnityPy/parser/inventory acceptance. Do not generalize from three samples.
4. **Issue #100:** independently reproduce the exact Windows 0003 sample through the hardened candidate; finish Gate 3 type-preserving, duplicate-aware reconciliation; finish Gate 4 security review. Keep CDB reader out of Beta until the gate and explicit authorization are complete.

## 6. Historical material

- Original Task A–F GPT/Mistral/Qwen reports: [immutable source archive](archive/2026-12-04/).
- Earlier long research notebook: [RESEARCH_NOTES_LEGACY.md](archive/2026-12-04/RESEARCH_NOTES_LEGACY.md).
- Detailed parallel reconciliation: [PARALLEL_RESEARCH_RECONCILIATION_2026-12-04.md](archive/2026-12-04/PARALLEL_RESEARCH_RECONCILIATION_2026-12-04.md).
- CDB-specific detailed source comparison and candidate evidence: [CDB_10071800_RESEARCH_SYNTHESIS.md](CDB_10071800_RESEARCH_SYNTHESIS.md).
- Current Beta capability claims: [IMPLEMENTATION_STATUS.md](../../IMPLEMENTATION_STATUS.md). Technical behavior: [LEDGER.md](../../LEDGER.md).

Do not load the historical notebook or all raw reports by default. Open a source report only to resolve a specific disputed fact or resume an exact experiment.


## Sprint 0 evidence refresh (2026-12-05)

M4A live acquisition is **VERIFIED for Windows JP TruthVersion 10071800 at raw-acquisition/hash scope only**. The [2026-12-04 operator report](https://github.com/ImaterialC/Kyouka-Reference/blob/ceb660cb6ad6fea183a8176bcbf4f081a3a7d8f7/comms/2026-12-04/2026-12-04_Operator_CDB-Acquisition-Stage-A.md) records:
- `0003.cdb` SHA-256: `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473`
- `0004.cdb` SHA-256: `7411135dc23b90f6a5edf45c7678360ddc6c89b354aec4978480e2db6f0bd1b0`
- detached `0004.cdb.sig` SHA-256: `2830bebdcac6fcef426979c6b0a82d229fc4cb835cd7bca790420f9deb684e60`

This proves acquisition and byte identity only, not CDB decoding, RSA/GCM acceptance, SQLite validity, `0004` semantics or game/runtime acceptance.

External Story fixtures resolve via `KYOUKA_STORY_SAMPLE_DIR` or sibling `Kyouka-Reference/sample/`; Beta does not commit raw game `.unity3d` binaries. Antigravity validation: Mode A **498 OK, 8 skipped**; Mode B **4 OK, 0 skipped**; raw SHA-256 preserved. Expanded local ParserLab inspection with UnityPy 1.25.0 parsed 12 Story samples/cases across prefixes `0, 1, 2, 3, 4, 5, 6, 7, 9`. `UNKNOWN_112`: 3× in `9100312`; `UNKNOWN_122`: 23× in `9100312`, 11× in `9500017` (semantics unresolved). `movie_210800901.unity3d` is a direct CDN subtitle MonoBehaviour, `Elements.SubtitleData.recordList`, with 28 Japanese lines and no `TextAsset`.

**Gate status:** Gate 1 = **VERIFIED (synthetic vector only)**; Gate 2 = **RESEARCHER-REPORTED (pending maintainer replay)**; Gates 3 and 4 = **OPEN**; CDB Phase C = **NOT AUTHORIZED**. `0004.cdb`/detached `.sig` have acquired-byte hashes, but format and authenticity semantics remain **UNKNOWN**.
