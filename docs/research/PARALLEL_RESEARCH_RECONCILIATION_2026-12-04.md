# Parallel Research Reconciliation — 2026-12-04

**Repository:** ImaterialC/Kyouka-Asset-Explorer-Beta  
**Research set:** Tasks A–F, each independently investigated by GPT, Mistral, and Qwen  
**Purpose:** Adjudicate cross-agent agreements, disagreements, platform/provenance errors, and remaining evidence gates.  
**Scope:** Documentation and evidence reconciliation only. No Kyouka application behavior or CDB capability is added by this report.

## Executive decision

The six research tracks produced useful new evidence, but several early conclusions were based on mismatched platform manifests or different tool-access capabilities. The strongest adjudicated conclusions are:

1. **The three repository Story samples are Windows JP TruthVersion 10071800 assets.** Task A Qwen compared the files against the live Windows CDN manifest and re-acquired 1001012. Its byte-level comparison also showed that the corresponding iOS 1001012 bundle differs by one Unity target-platform byte while the Story payload itself is byte-identical. Earlier GPT/Mistral interpretations that treated the esterTion snapshot as a newer/older Story content revision are superseded: that snapshot is iOS, while the Kyouka/PAE path is Windows.
2. **Story parser coverage is broader than the aggregate acceptance totals show, but still incomplete.** Task A Mistral recorded 45 distinct command IDs in 1236001, including VO, CHOICE, TAG, and MULTI_LIPSYNC. INSERT_STORY was not present in that sample. Current Parser Lab summaries do not persist a command-ID histogram, so the merged three-sample CI cannot establish which variants were exercised.
3. **Monster text remains Master DB-sourced on the evidence examined.** The Task B reports agree on the DB role and find no dedicated enemy-text manifest family. However, Qwen's Task B manifest source was esterTion/redive_master_db_diff, whose manifest snapshots are iOS. The report labels the task Windows, but the four pool tokens were selected from that iOS snapshot; the raw four-bundle negative is therefore iOS-platform evidence, not proof about Windows. Task F Qwen later acquired and parsed the actual Windows consttext object, but its exact Monster fingerprint rerun was not recorded. Keep the Master DB source map; do not claim an exhaustive cross-platform negative.
4. **Task C supplies independent certificate-transform golden-vector evidence.** GPT, Mistral, and Qwen independently checked the 472-byte certificate transform against pinned LibConeshell source using synthetic vectors and separate implementations/crypto tooling. This verifies the transform semantics and synthetic certificate-to-PEM path. It does not by itself prove every retail certificate or every CDB version.
5. **Task D reports a successful real Windows 10071800 0003.cdb replay using two implementations.** Qwen reports a live Windows manifest fetch, original CDN acquisition, matching size/MD5/SHA-256, separate RSA and AES-GCM success, SQLite quick_check=ok, and matching output SHA-256. GPT and Mistral were blocked before acquisition because their research environments lacked CDN/binary access; they did not produce contradictory cryptographic results. This is sufficient to record the named sample replay as VERIFIED by the Task D dual-implementation report, while clearly recording that this assistant could not independently fetch the CDN object in its current runtime.
6. **Task E did not complete real database reconciliation.** The SQL export inventory is 2,030 files: 2,024 hashed exports plus six ordinary named exports. The exporter is iOS-derived and lossy for some SQLite storage classes. The decoded Windows SQLite output was not available to Task E, so no full schema/row-multiset equality claim is justified.
7. **Task F establishes a new direct CDN text family for UI/system constants, not duplicate dialogue.** The Windows consttext bundle contains 10,092 constant-text entries. The selected unit_chara_serif bundle is a texture resource, not a text resource. Existing Homescreen/Guildhouse/Skill source classifications remain unchanged.

**Milestone decision:** Task C's synthetic certificate-vector requirement and Task D's exact Windows 0003 sample replay now have strong completed evidence. CDB Phase B nevertheless remains OPEN because full SQL reconciliation and the separate final candidate security review are still outstanding. Phase C remains NOT AUTHORIZED. Kyouka Beta still has no CDB reader.

## 1. Repository and evidence baseline

The research reports inspected an earlier live baseline at commit 275eb01ec434fbe5f70ea047c54c9b35a6a42494 (application 1.0.77). The current repository main has since advanced to deaca05f513f8d7d6a8626725e410b9d824bd3a6, which only removes the obsolete root RnD.txt task brief. The six task reports remain under docs/research. No open PRs were present at reconciliation time.

The current repository instructions remain authoritative:
- AGENTS.md requires current-source/test inspection, evidence labels, focused PRs, exact-head CI, no routine direct-main edits, and a patch-version increment for every merged PR, including documentation-only PRs.
- AI_INDEX.md routes CDB work through CDB_PHASE_B_STATUS.md and the detailed research synthesis.
- Current source/tests determine behavior; a report or roadmap item is not an implementation claim.

The research baseline is not the current repository HEAD. The new reconciliation and any status updates must use the current main commit, not the older baseline repeated in the task reports.

## 2. Task A — Story coverage and Master DB correlation

### 2.1 Platform disagreement adjudication

The key disagreement was between:
- GPT/Mistral reports that compared the PAE Story manifest with the esterTion redive_master_db_diff snapshot and initially interpreted different hashes as a TruthVersion/content difference.
- Qwen's direct acquisition and byte-level comparison, which identified the manifest-source platform difference.

Adjudicated evidence from TaskA_Qwen.txt:
- PAE Story manifest snapshot is the Windows-side reference used by Kyouka.
- The esterTion redive_master_db_diff snapshot at commit 3253b6b85f1cbccc61602fba174b51f1c05b7c3f is iOS.
- The live Windows 10071800 Story manifest lists the same field-2 MD5, pool token, and size as the three committed repository samples:
  - 1001012: MD5 12feafa5793939ebd679dc9d85968964; pool 189ed01f9f9a9035; 21,354 bytes.
  - 1209003: MD5 f6513c0822d16f6c9768f24bf8d64edb; pool 391d0622e8e226ba; 24,482 bytes.
  - 1236001: MD5 4eae5c720b427b775882fadfd55a3b59; pool ac567b92b639e3c4; 19,623 bytes.
- Qwen re-acquired 1001012 from Windows CDN. Its SHA-256 matched the repository sample. The corresponding iOS object differed by one byte at the Unity SerializedFile targetPlatform field; the 72,464-byte Story m_Script payload was byte-identical.
- The Windows 10071800 manifest also lists 5222005 with MD5 285341cf0691e190527225975a54f44a, pool 5606bb502729706d, and size 17,169 bytes. This matches the older Library sample's MD5, resolving the earlier claim that its CDN provenance was unknown.
- The PAE manifest snapshot has fewer rows than the live Windows 10071800 manifest. The exact historical TruthVersion represented by the PAE snapshot is not established solely by its row count; do not infer it from the iOS manifest.

**Adjudication:** the three repository sample files are correctly identified as Windows 10071800 objects by their live manifest rows and local MD5s. The earlier claim that they were 10071600 samples is superseded. Keep the original sample SHA-256 values and integrated PR #120 acceptance results unchanged.

### 2.2 Story DB mapping

- Current Kyouka source documents prefix-1 Character Story routing to story_detail.story_id.
- For 1236001, this gives a documented table/key route, but no agent completed a direct query of the exact 10071800 story_detail row and its title/requirement_id.
- Mistral's code-search absence is not proof that the row is missing; the relevant hashed SQL export may be too large or not indexed.
- Therefore 1236001 remains DOCUMENTED RELATIONSHIP for table/key routing; the actual row values and exact semantic title match remain UNRESOLVED.

### 2.3 Actual command coverage and parser gaps

Task A Mistral decoded 1236001 and recorded 45 distinct CommandId values among 1,688 commands. Actual examples include:
- VO: 94 occurrences.
- CHOICE: 15 occurrences.
- TAG: 15 occurrences.
- MULTI_LIPSYNC: 1 occurrence.
- INSERT_STORY: absent from this sample; 65 of the 110 ordinary enum IDs did not occur.

The aggregate command totals from PR #120 do not provide per-ID coverage. Parser Lab does not persist a command-ID histogram or per-command argument-shape summary. Therefore, a parsed status means the stream was decoded without a parser exception; it does not prove all command semantics were understood.

Source-level weaknesses independently identified in Task A:
- Unknown numeric command IDs collapse to CommandId.UNKNOWN, losing the original numeric ID.
- Base64 decoding uses permissive defaults and UTF-8 replacement decoding; malformed text can be accepted lossily without a parse failure.
- deserialize_story_raw omits commands with no decoded arguments.
- A non-positive argument length terminates the current command argument list; whether zero-length arguments are valid in retail data remains unresolved.
- The higher-level deserialize_story normalizer handles only a subset of command types. Raw command records should remain the evidence-preserving representation.

These are concrete robustness/observability gaps, not proof that any of the three accepted sample files is corrupted.

**Next bounded Story work:**
1. Add non-destructive per-command-ID counts and argument-shape diagnostics to Parser Lab.
2. Preserve unknown numeric command IDs in raw output/report metadata.
3. Add explicit tests for zero-argument commands, zero-length arguments, invalid Base64, invalid UTF-8, and strict-vs-lossy decoding status.
4. Acquire and run integrated acceptance on a different Story family. The current Windows 10071800 5222005 sample is the smallest already-identified event-story target; 0000011 is a 3,148-byte tutorial candidate. A tower sample such as 7003001 is a later candidate if it adds a distinct layout.
5. Query story_detail.story_id=1236001 from a pinned, permitted Master DB source before asserting the row title.

Do not re-run the three PR #120 acceptance files as though their integrated acceptance were still blocked.

## 3. Task B — Monster text source investigation

### 3.1 Master DB relationships

The 10071800 SQL export inspected by Qwen has 2,482 unit_enemy_data rows and 13 columns. The text-relevant mapping is:
- Column 7: unit_id / primary key.
- Column 4: unit_name.
- Column 5: comment.
- Column 3: prefab_id is a supporting-visual candidate, not a text ownership key.

The supplied deobfuscated DB sample contains 261 enemy_comment_override rows. Current Kyouka source joins this table to enemy_parameter only by exact equality:
enemy_comment_override.enemy_id = enemy_parameter.enemy_id.
No implemented join to unit_enemy_data is established. The current 10071800 SQL export filename for enemy_comment_override remains unresolved.

### 3.2 CDN findings and platform caveat

GPT and Mistral source/manifest research found no dedicated enemy-text manifest family. Enemy-named entries were icons, UI prefabs, or Spine/visual resources; the sound manifest had no per-enemy description voice family.

Qwen acquired four candidate bundles and searched their full decompressed UnityFS payloads for exact Monster name/comment fingerprints. It reported zero hits. However, the consttext row used in Task B was MD5 b4677e46e708872ed9f22d3033289fd8 with pool eb262277b5d1cfc7. Task F later establishes that this is the iOS consttext identity, not the Windows identity. Task B's four-bundle result must therefore not be described as a Windows-only negative. The custom reader was also container/block-level, not UnityPy object/Path-ID acceptance.

Task F Qwen separately acquired the Windows consttext object (MD5 dc64fb548d5521d203e35066c46fb7c1; pool d86f65e5d9f7a393) and parsed its 10,092-entry UI/system constant dictionary. This confirms that consttext is a direct text-bearing CDN resource, but its exact Monster comment fingerprints were not explicitly rerun in that Windows report.

**Adjudication:** keep Monster names/descriptions and overrides classified as Master DB text for the inspected dataset. No direct Monster-description CDN source has been established. Phrase the negative as bounded to the investigated candidates/platform identities; do not claim an exhaustive proof that no CDN resource contains any Monster string.

**Next bounded Monster check:** use the live Windows 10071800 manifest to resolve Windows pool tokens for the same small icon/UI candidate set, acquire only those files, verify size/field-2 MD5/SHA-256, then run the integrated UnityPy Parser Validation Lab and exact fingerprints. Do not broaden into a blanket CDN scan.

## 4. Task C — Independent certificate-to-PEM vector

GPT, Mistral, and Qwen independently inspected the pinned LukeFZ/LibConeshell source and converged on the 472-byte certificate layout and transform:
- 4-byte prefix skipped by the transform.
- Big-endian 64-bit c1 and c2 values at offsets 4 and 12.
- 113 little-endian 32-bit words from offset 20.
- 64-bit state arithmetic and the pinned transform constant.
- 452 transformed bytes with the final byte removed, yielding a 451-byte PEM.
- The reconstructed RSA-2048 public key is used for publisher-signature verification.
- The RSA operation consumes the 20-byte tag || LE32(ciphertext_length - 4) value as the prehashed SHA-1 input; it must not be hashed a second time.

Independent synthetic vector evidence includes separate forward implementations and verification tooling:
- GPT: standalone C11 forward transform, OpenSSL PEM/DER comparison and signature verification, plus Go standard-library parsing/verification.
- Mistral: independent transform/crypto implementation, real V2 public-key anchor, synthetic V3 vector, and candidate-source parity comparison.
- Qwen: independently constructed deterministic vectors and explicit comparison of source/candidate semantics.

**Gate 1 decision:** VERIFIED for the independent synthetic certificate-to-PEM golden-vector requirement and source transform semantics. The synthetic prefix/bytes are not retail game certificate material. The real Windows certificate was also exercised as part of Task D's real sample replay; no private signing material is included.

Residual boundary: the pinned C# binary itself was not executed in the GPT report, and the 52-byte tally tail is message-protocol material outside VFS certificate derivation. Do not infer 0004 support.

## 5. Task D — Real Windows 10071800 0003.cdb replay

Task D Qwen reports a clean-room replay against the original Windows CDN object, not a mirror:
- Windows manifest fetched from the official CDN, 284 bytes; manifest SHA-256 55022880c499d8deb38fe28ba3aca2402d9d2e065a381b8e27d2085132d2ab36.
- Target row: a/masterdata_master_0003.cdb; expected size 30,506,739; MD5 94cbee8de322e37c14764107de642741; pool token d2bfbf1836a4f5bb.
- Input SHA-256: 6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473.
- Decrypted SQLite size: 112,132,096 bytes; output SHA-256 e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d.
- RSA-2048 PKCS#1 v1.5/SHA-1 signature verification passed.
- AES-128-GCM authentication passed separately.
- SQLite PRAGMA quick_check returned ok; page size 4096; page count 27,376; 2,024 hashed v1_ tables plus sqlite_stat1.
- Two implementations were reportedly run against the same CDN bytes: the hardened Kyouka-Reference candidate using cryptography 42.0.5, and a separate clean-room port using pycryptodome 3.20.0, raw RSA modular exponentiation, and an independent raw-LZ4 decoder. Both produced matching cryptographic parameters and output SHA-256.

GPT and Mistral Task D attempts stopped before acquisition because their research runtimes could not retrieve the CDN binary and lacked the required binary/crypto/SQLite execution path. These are access blockers, not contradictory test outcomes. The current assistant runtime also could not open the official CDN manifest through its web retrieval path; no independent local replay is claimed here.

**Gate 2 decision:** VERIFIED for the exact Windows 10071800 0003.cdb sample based on the Task D Qwen report's two-implementation reproduction and recorded raw identities. The original CDB and game-derived tally remain external and are not committed. This does not establish universal CDB support, 0004 support, or a Kyouka Beta feature.

Reproducibility note: the reported candidate run used cryptography 42.0.5 although the candidate package pins 46.0.4. The second implementation used pycryptodome 3.20.0 and a separate raw RSA/LZ4 path. Preserve that deviation in any rerun.

## 6. Task E — SQL export inventory and reconciliation

GPT and Mistral reports establish the export-side inventory at esterTion/redive_master_db_diff commit 3253b6b85f1cbccc61602fba174b51f1c05b7c3f:
- 2,030 SQL export files total.
- 2,024 hash-named v1_<64-hex>.sql exports.
- Six ordinary named exports: visual_customize.sql, voice_group.sql, voice_group_chara.sql, vote_data.sql, vote_info.sql, and vote_unit.sql.
- The six named files are not proven to map one-to-one to six extra tables in the decoded Windows SQLite database.
- sqlite_stat1 has no SQL export counterpart in the described exporter path.

Qwen's Task E source review found that the SQL export pipeline fetches the iOS Master Data manifest and exports tables from that iOS-derived database. The exporter is lossy for several SQLite storage classes:
- NULL can collapse to an empty quoted string.
- Integral REAL values can be emitted as integer literals.
- Numeric-looking TEXT can be emitted unquoted and re-import as numeric.
- Embedded double quotes are not escaped.
- BLOB values are serialized as quoted text and are not binary-safe.
- sqlite_stat1 is skipped.

The synthetic reconciliation helper detects these discrepancies and preserves SQLite storage classes and duplicate multiplicity. This validates the method only, not a real game-data comparison.

**Gate 3 remains OPEN.** No task completed a full schema and row-multiset comparison against the exact decoded Windows SQLite output. Any future comparison must explicitly state that the SQL export source is iOS-derived; a perfect match would demonstrate cross-platform logical equivalence for the compared fields, not Windows self-consistency. A mismatch may reflect platform divergence or lossy export serialization rather than a CDB decryption defect.

Required next step: make the externally retained, hash-verified decoded SQLite output available to a controlled reconciliation run, then compare all hashed exports and named exports without coercing NULL/TEXT/BLOB/INTEGER/REAL or duplicate rows. Keep game-derived bytes external.

## 7. Task F — Secondary CDN text and supporting assets

Task F Qwen acquired two Windows TruthVersion 10071800 bundles and verified manifest size/MD5:
- consttext_consttext.unity3d: 197,638 bytes; MD5 dc64fb548d5521d203e35066c46fb7c1; pool d86f65e5d9f7a393; SHA-256 3af3b95c4cb522951643dce78d8bda719d914d26a0e2398178a9bf5283bb921b.
- unit_chara_serif_100101.unity3d: 15,315 bytes; MD5 4620e98796068aa9b315e4bc6cf2afa9; pool 72c1c06f7dbe8dfb; SHA-256 fe0432e5872d93371902be4a0be9a3cc60e0383d2c6bfc9a8dca48d49c43cda2.

The consttext Unity object is an Elements.ConstTextScriptableObject named ConstText, containing 10,092 key/string entries of UI labels, system names, currencies, and help text. Five Homescreen fingerprints were explicitly absent. The exact Guildhouse and Skill fingerprint rerun was interrupted and remains pending; do not claim those exact negative tests passed.

The selected unit_chara_serif bundle contains a SimpleTextureAssetData wrapper, Texture2D, and .resS pixel data. It is a supporting image/texture family, not Japanese dialogue text.

The source map remains:
- Homescreen text: Master DB unit_comments; vo_cmn_* is supporting audio.
- Guildhouse text: Master DB room_unit_comments; vo_room_* is supporting audio.
- Skill/action text: Master DB skill_data / skill_action; icon_skill_* is supporting icon.
- Story text: storydata2 raw CDN bundles.
- UI/system constant labels: consttext_consttext.unity3d is a separate direct CDN text family.
- unit_chara_serif_*: supporting texture/image, not text.

No existing target-family text source should be reclassified on the basis of a filename alone.

## 8. Consolidated gate and milestone status

| Gate / milestone | Adjudicated status | Evidence boundary |
|---|---|---|
| M2: three repository Story samples | COMPLETE | Integrated PR #120 acceptance; now pinned to live Windows 10071800 manifest rows by Task A Qwen |
| M3: source-aware DB → CDN map | IN PROGRESS | Task F adds consttext and confirms serif texture; Monster negative remains bounded; 1236001 DB row unresolved; more Story variants required |
| CDB Phase B Gate 1: independent certificate vector | VERIFIED | Independent synthetic vectors and separate implementations; not a retail-only golden vector |
| CDB Phase B Gate 2: real Windows 0003 replay | VERIFIED | Task D Qwen dual-implementation replay with exact input/output identities |
| CDB Phase B Gate 3: full SQL reconciliation | OPEN | No real decoded Windows SQLite ↔ SQL export schema/row multiset comparison |
| CDB Phase B Gate 4: independent final security review | OPEN | Must review exact final hardened candidate head and incorporate findings |
| CDB Phase C | NOT AUTHORIZED | Requires all Phase B gates and explicit project authorization |

## 9. Immediate next work

1. Update the authoritative research/status documents with this adjudication; keep the raw GPT/Mistral/Qwen reports immutable as independent source records.
2. M3: add Parser Lab command histograms and raw unknown-command identity; test lossy decoding and zero-length/zero-argument cases.
3. M3: acquire one additional Windows Story sample, prioritizing 5222005, then 0000011 if tutorial command coverage is still needed.
4. M3: complete exact Windows consttext Monster fingerprint checks and rerun the small enemy UI/icon candidates only where the live Windows manifest gives defensible identities.
5. M4: run Gate 3 using the exact decoded SQLite SHA-256 recorded by Task D, while preserving the fact that the SQL exports are iOS-derived and lossy.
6. M4: complete a separate security review of the exact final Kyouka-Reference candidate head. Do not integrate the CDB reader into Kyouka Beta until Phase B is closed.

## 10. Source reports

The independent reports are retained in docs/research:
- Task A: TaskA_GPT.md, TaskA_Mistral.md, TaskA_Qwen.txt.
- Task B: TaskB_GPT.md, TaskB_Mistral.md, TaskB_Qwen.txt.
- Task C: TaskC_GPT.md, TaskC_Mistral.md, TaskC_Qwen.txt.
- Task D: TaskD_GPT.md, TaskD_Mistral.md, TaskD_Qwen.txt.
- Task E: TaskE_GPT.md, TaskE_Mistral.md, TaskE_Qwen.txt.
- Task F: TaskF_GPT.md, TaskF_Mistral.md, TaskF_Qwen.md.

This reconciliation is an adjudication layer, not a replacement for the individual reports. Where a report could not acquire bytes, its limitation is preserved rather than treated as a negative result.
