# Kyouka Asset Explorer — Roadmap

Proposed work only; nothing here is an implementation claim.

## Product operating model — confirmed pipeline

Kyouka is the **datamining stage**, not the translator or asset-swap applicator. After a game/CDN update, Kyouka identifies changed/new resources, lets the user preview and selectively download them, preserves exact raw originals, and optionally produces parser text/JSON or supported conversions. Story content acquired through Kyouka is edited separately in Misora-Editor, which is dedicated to Story. Prepared content is then integrated into PriconneRe-TL, the downstream BepInEx/XUnity.AutoTranslator environment where the user's asset-swap plugin operates. CAT/translation automation is also external to Kyouka.

**Do not add CAT, Story editing, generic asset editing/repacking, Apply/Replace, or game deployment to Kyouka.** Kyouka should make downstream work possible through reliable raw files, optional parsed/converted derivatives, provenance, and stable handoff information. A parser/converter failure must never destroy a successful raw download.

## Execution milestones — authoritative order (checkpoint: 2026-12-04)

The sequence below is the current execution order. The thematic research tracks below remain useful references, but they do not override this order. Kyouka's success criterion remains **finding, downloading, verifying, inspecting, and extracting the original CDN source**. A database record or filename match alone never completes a mining task.

| Milestone | Current state | Exit condition |
| :--- | :--- | :--- |
| **M0 — Baseline and handoff integrity** | Last verified pre-sync `main` baseline: 1.0.87 at `7bc0df1beb77dd37e8123a9bf2f475de1eefcd8e`. PR #132 restored the Story 1236001 payload/DB row-value comparison; PR #130 Stage A remains implemented. The Project Lead's seven-path history purge is verified on `main`; exact path-scoped ignore guards and this status/version sync are proposed as 1.0.88. | Version, merged PRs, exact main baseline, purge scope, and current CI are accurately reflected; exact-head CI passes before merge. |
| **M1 — Raw-data and state integrity** | **Complete for KDB-01 and KDB-03.** KDB-02 stays conditional. PR #120's Windows lock initialization-race follow-up is merged. | Delta transactions cannot lose concurrent updates; stale content classification cannot discard an unverified raw bundle; case-sensitive CDN identity is changed only with real collision evidence and migration analysis. |
| **M2 — Real Story parser acceptance** | **Integrated acceptance complete for the three repository samples.** Task A Qwen confirms their live Windows 10071800 manifest identities. Broader command-family coverage remains partial. | Add a distinct Story family/sample and command telemetry; preserve exact hashes, platform, manifest, UnityPy version, object identities, Path IDs, and parser outcomes. Do not infer universal support from three samples. |
| **M3 — Source-aware DB → CDN map** | **In progress — Issue #96.** Task F establishes Windows consttext as a direct UI/system text resource and unit_chara_serif as a supporting texture. Monster text remains Master DB-sourced on bounded evidence. The decoded TITLE/SITUATION fields in the exact Story 1236001 bundle match pinned values transcribed from `story_detail.story_id=1236001` in the supplied hashed DB copy. CI uses a frozen row-value oracle, not the DB binary; the DB has no authenticated TruthVersion. This closes only the sample-level text comparison; broader Story IDs and source families remain open. | Each target family is classified as Master DB text, direct CDN content, supporting asset, candidate only, or unresolved, with exact manifest/resource evidence and no guessed semantic joins. |
| **M4A — Raw Master Data CDB acquisition (Stage A)** | **Implemented in merged PR #130 (1.0.86); live acquisition acceptance pending.** Live-manifest discovery, bounded preview, opaque raw targets, exact size/MD5 verification, Skip cache revalidation, and atomic SHA-256 provenance are integrated. No Kyouka-run live CDN acquisition hash is recorded yet. | Acquire only matching live manifest rows for .cdb/.cdb.sig; retain original bytes and independent identities. No UnityPy, decryption, SQLite parsing, or writer. A network-capable run must record actual SHA-256 for the current TruthVersion/platform. |
| **M4 — CDB Phase B research gate** | **Open — Issue #100.** Gates 1 and 2 have verified evidence for the synthetic certificate vector and exact Windows 10071800 0003 sample. Gates 3 (full SQL reconciliation) and 4 (independent final security review) remain open. No CDB reader is implemented in Beta. | Complete real Windows↔iOS-derived-export schema/row reconciliation with storage-class fidelity and independent security review of the exact final candidate. Phase C still requires explicit authorization. |
| **M5 — Provenance and downstream handoff** | Not started as a separate acceptance milestone. | Emit compact, reproducible source records/reports and exact raw-resource handoff while preserving original bytes. No automatic writes into Misora, PriconneRe-TL, or game deployment paths. |
| **M6 — Measured UX and performance** | Deferred until the source/evidence model is stable. | Optimize from measured real workloads; no broad UI redesign or search feature may displace unresolved CDN source mining. |

### M1 — Data integrity: completed decisions

- **KDB-01: fixed in merged PR #117 (1.0.74), with the Windows initialization-race follow-up merged in PR #120 (1.0.77).** Delta state transactions are locked across processes; temporary state files are unique and atomically promoted. A full-suite Windows run exposed concurrent writes to the persistent lockfile initialization byte; PR #120 removes the initialization write and relies on the documented Windows byte-range lock beyond EOF. The multiprocessing regression now asserts the lockfile stays empty. Latest PR #120 exact-head Windows/Ubuntu CI passed 466 tests on each platform (one skipped each).
- **KDB-03: fixed in merged PR #118 (1.0.75).** Content-profile cache identity uses manifest field-2 MD5 or a local SHA-256 fallback; the local bundle is integrity-checked around inspection; a newly downloaded raw bundle is retained when classification is stale or uncertain.
- **KDB-02: conditional.** The inspected 49-manifest / 113,428-row snapshot had no case-insensitive CDN-path collision groups. That negative scan does not justify changing the path identity rule. Wait for an actual pinned collision and analyze persisted-state migration before changing it.

### M2 — Exact Story sample acceptance

**Status: integrated acceptance complete for the three raw files currently committed in the repository.** This closes the previous “re-attach exact sample files” blocker for this specific set. It does not establish universal Story format or all-TruthVersion support.

The current acceptance files are:

| Repository file | Original CDN path | Size | Manifest MD5 | Pool token | Story payload | Commands / Japanese-bearing commands |
| :--- | :--- | ---: | --- | --- | ---: | ---: |
| `1001012.unity3d` | `a/storydata_1001012.unity3d` | 21,354 | `12feafa5793939ebd679dc9d85968964` | `189ed01f9f9a9035` | 72,464 bytes | 2,156 / 506 |
| `1209003.unity3d` | `a/storydata_1209003.unity3d` | 24,482 | `f6513c0822d16f6c9768f24bf8d64edb` | `391d0622e8e226ba` | 78,034 bytes | 2,243 / 686 |
| `1236001.unity3d` | `a/storydata_1236001.unity3d` | 19,623 | `4eae5c720b427b775882fadfd55a3b59` | `ac567b92b639e3c4` | 56,198 bytes | 1,688 / 455 |

- All manifest sizes, field-2 MD5s, and field-3 pool tokens match the PAE Story manifest snapshot pinned at `122eda14a390d1f7b911c2c408dd71df7ac2d64f`. Task A Qwen additionally fetched the live Windows TruthVersion 10071800 manifest: all three repository sample rows match that Windows manifest. The 1001012 Windows CDN object was re-acquired and is byte-identical to the repository sample by SHA-256. The esterTion redive_master_db_diff snapshot is iOS; its one-byte targetPlatform difference for 1001012 must not be misread as a Story content-version change.
- The integrated Parser Validation Lab and `AssetBundle.inspect_bundle_details()` both parsed each internal `storydata_<id>` TextAsset. A temporary SQLite `AssetInventory` indexed all four Unity objects in each sample and returned matching manifest/local hash provenance, Path ID, parser status, and Japanese text counts.
- UnityPy was 1.25.4. Each bundle exposed one SerializedFile, four Unity objects, and one target Story TextAsset. The first file's Path ID is negative; Unity Path IDs are signed 64-bit integers, so nonzero negative IDs are valid and preserved.
- Raw bytes remained unchanged before/after inspection. Exact-head CI [47233313231](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47233313231) passed 466 tests on Windows and 466 on Ubuntu (one skipped each).
- The older Library sample `storydata_5222005.unity3d` is a separate fourth sample, not a substitute for repository file `1236001.unity3d`. Task A Qwen matched its MD5 to the live Windows 10071800 manifest row (pool token `5606bb502729706d`, 17,169 bytes), resolving its Windows CDN manifest provenance. Its DB text relationship remains sample-specific.

**Remaining scope:** extend evidence across more Story IDs and families. Task A Mistral observed 45 command IDs in 1236001, including VO, CHOICE, TAG, and MULTI_LIPSYNC; INSERT_STORY was not present. PR #123 added bounded per-command-ID telemetry and preserves unrecognized numeric IDs instead of collapsing them; PR #124 preserves zero-argument commands with valid terminators. This follow-up caps Parser Lab Story payload parsing at 64 MiB aggregate and reports partial results rather than parsing beyond the budget. Strict Base64/UTF-8 policy and broader malformed-input coverage remain separate follow-up work. Do not call this a general Story parser acceptance for all game content, and do not add Story editing/export to Kyouka.


### M3 — Source-map order and evidence rules

1. **Story first:** expand IDs/variants and TruthVersions using `storydata2_assetmanifest`; verify each acquired bundle's internal TextAsset and parser output. Keep filename candidate, object/token observation, text occurrence, and semantic ownership as separate evidence levels.
2. **Homescreen and Guildhouse:** report the Japanese strings as Master DB text in the inspected snapshot; show `vo_cmn_*` and `vo_room_*` only as supporting audio unless direct text-bearing CDN evidence is found. PR #120 explicitly labels Guildhouse chirp text as Master DB data and the `vo_room_*` lookup as supporting audio.
3. **Skill/action:** report `skill_data` / `skill_action` as Master DB text; `icon_skill_*` is a supporting icon relation, never the description source.
4. **Monster:** keep Monster descriptions/overrides classified as Master DB text on the bounded evidence. The Task B raw negative used an iOS consttext identity despite a Windows label; a Windows-bounded rerun of the small enemy UI/icon candidates is still required before making a Windows-specific negative claim. Do not infer a bundle from matching unit/enemy/prefab numbers.
5. **UI/system constants:** Task F Qwen verified Windows consttext as a direct text-bearing UI/system resource with 10,092 entries. It is distinct from Homescreen/Guildhouse/Skill dialogue. The selected unit_chara_serif bundle is a supporting texture, not text.

All source claims must preserve DB table/key/field, TruthVersion/platform, manifest/path, pool token, expected size, manifest content MD5, actual local size/MD5/SHA-256, and Unity object/field/Path ID where available. Do not blanket-download the CDN. Do not use SQL exports, spreadsheet exports, or a filename-search result as a substitute for the original resource.

### M4 — CDB reader remains gated by Issue #100

Stage A raw CDB acquisition was implemented by merged PR #130 (1.0.86) and remains independent of this reader gate. Do not delay raw acquisition because the write path cannot yet be built. The separate Coneshell V3 candidate in Kyouka-Reference is research material, not a Kyouka Beta reader feature. Task C's independent synthetic certificate-to-PEM vectors and Task D's dual-implementation Windows 10071800 `0003.cdb` replay satisfy the current Gate 1 and Gate 2 evidence requirements for those exact targets. Gate 3 full SQL reconciliation and Gate 4 independent final security review remain open. The SQL exports are iOS-derived and lossy for some SQLite storage classes, so reconciliation must state the cross-platform boundary and preserve NULL/TEXT/BLOB/INTEGER/REAL distinctions. `0004.cdb` and its detached `.sig` remain opaque. No CDB dependency or parser integration is authorized by this roadmap checkpoint.


## Priority 0 — Master Data CDB: Stage A acquisition first, reader gate separately

**Stage A is implemented in merged PR #130 (1.0.86).** It discovers .cdb and .cdb.sig rows from the current asset-manifest index, previews the bounded target set, downloads original CDN bytes with exact declared size and field-2 MD5 verification, and persists atomic provenance including local SHA-256. These files remain opaque: no UnityPy, conversion, or parser dispatch. Exact-head Windows/Ubuntu CI passed. A Kyouka-run live acquisition and its actual SHA-256 are still required for real-world acceptance; do not substitute a researcher-reported hash or a manually placed file.

**Stage B+ (separately gated reader research):** Issue #100 still gates integration of any CDB reader. **Current research status:** Task C's independent synthetic certificate-to-PEM vectors satisfy CDB Phase B Gate 1. Task D Qwen reports a clean-room replay of the original Windows 10071800 0003.cdb through two implementations, with matching input/output hashes, separate RSA and AES-GCM success, and SQLite quick_check=ok; this satisfies Gate 2 for that exact sample. GPT/Mistral could not acquire the binary in their environments, and the current maintainer runtime also could not independently fetch it. Gate 3 full SQL reconciliation and Gate 4 independent final security review remain open, so Phase B remains open and Phase C is not authorized. This is research evidence, not a Kyouka feature. The SQL export set is iOS-derived and lossy for some SQLite storage classes; see CDB_PHASE_B_STATUS.md and docs/research/PARALLEL_RESEARCH_RECONCILIATION_2026-12-04.md.

### Responsibility boundary

Kyouka owns raw CDB acquisition, read-only decryption/verification when separately approved, identity proof against Master DB, and provenance/format documentation. A future downstream CDB CAT/editor owns row editing, rebuilding, re-encryption, signature handling, and swap-ready output. Kyouka must not gain a writer/repack/signature-generation path.

### Reader-only implementation boundary

An independent JP tool source, `esterTion/unity-texture-toolkit/redive/Coneshell_call/main.cpp`, implements only `-cdb <input> <output>`. It loads an external Cygames `coneshell.dll`, invokes `OpenCustomVFS`, and writes the plaintext MDB payload. It declares a `Pack` function pointer but does not call it in the CDB path; no CDB output/repack/signature path exists in the inspected source. The wrapper source is MIT-licensed, but that does not license the proprietary DLL. See `RESEARCH_NOTES.md` Section 7 for line-level evidence.

Priority 0 may validate a **read-only** reader and the identity/schema of current Master Data. Reader success improves Kyouka's datamining coverage; it does not imply that Kyouka should write, edit, repack, or apply the data. Writer/signature work is outside Kyouka's responsibility.

### Parser Validation Lab — initial CLI implementation (partial)

The first read-only CLI implementation now exists in `src/parser_lab.py` and is exposed through `src/cli.py`. It is a diagnostic harness, not a new format parser. Its synthetic fixtures test stage bookkeeping; real-file acceptance is established only for the exact named Story samples and parser stages documented in `IMPLEMENTATION_STATUS.md` and `RESEARCH_NOTES.md`.

- Record the exact input path/name, byte size, SHA-256, computed MD5, optional manifest expected size/content MD5, application/parser versions, operating system, and UTC test time.
- Current Unity diagnostic stages are: input read/hash → optional manifest integrity check → format dispatch → UnityPy load → SerializedFile inventory → object enumeration → supported object/payload read → UTF-8/Japanese text decoding/extraction. UnityPy performs container/block processing behind its public load API; this lab explicitly does **not** claim separate visibility into every compressed block or low-level decompressor step. VFS/decryption, signatures, rebuild, and game acceptance remain separate future stages.
- For Unity AssetBundles (`.unity3d`/`.asset`), reuse the current UnityPy and text-inspection helpers; report UnityPy version, SerializedFile count, object counts/types, unreadable objects, unsupported/unparsed game TypeTrees, Japanese text-field counts, and the first failed stage. Image objects are counted but their heavy pixel payloads are not decoded in this text-focused first version.
- For CDB, distinguish format/header observations from successful VFS decryption, SQLite validation, and publisher-signature verification. Kyouka's potential CDB capability is read-only datamining; writer/repack/edit stages are outside its scope. The application has no CDB reader today; report unsupported stages explicitly rather than faking a parser result.
- Emit a machine-readable JSON report and concise terminal summary, including sample SHA-256, actual MD5, optional expected manifest size/MD5, application and UnityPy versions, UTC time, OS/Python, stage outcomes, and bounded text samples. Defaults are 100,000 Unity objects and 20 text samples; hard caps are 1,000,000 objects and 100 samples. Never modify/download the input sample. The optional JSON report is written atomically to a separate destination; full payloads are never dumped.
- Synthetic fixtures may verify stage bookkeeping, integrity checks, and failure reporting. The current tests exercise the CLI contract, manifest mismatch short-circuit, UnityPy load/iteration/object failures, TypeTree gaps, invalid UTF-8, image-only skips, scan limits, CDB unsupported status, and atomic report output. A real-file success claim still requires the exact input SHA-256 and demonstrated completion of corresponding parser stages.

The committed `1236001.unity3d` sample has passed UnityPy object-level extraction, raw Story command decoding, and the integrated sample acceptance test. Its decoded TITLE/SITUATION values match the frozen values from the identified, hashed `story_detail.story_id=1236001` DB row. CI does not open the SQLite DB; TruthVersion is unauthenticated, so this remains sample-level evidence only. Kyouka-run live CDB acquisition is still unverified, and `.cdb`/`.sig` remain unsupported by Parser Lab.

### Remaining Parser Validation Lab tasks

1. Extend integrated real-file acceptance to additional Story IDs, command families, and TruthVersions. Preserve each exact bundle's size, MD5/SHA-256, manifest identity, UnityPy version, object/Path ID, and parser-stage outcomes.
2. Add any missing format-specific Unity diagnostics only when a real sample demonstrates the need. Do not infer a block/decompression stage that UnityPy does not expose.
3. Consider GUI invocation only after the CLI report is accepted; keep it optional and non-destructive.
4. Do not register a CDB parser until a compatible, licensed reader and exact binary access are available. Preserve the unsupported status meanwhile.

### CDB research tasks

1. Re-resolve the live TruthVersion before each new research snapshot. The current recorded snapshot is `10071800`; it is not a permanent constant.
2. Acquire only the two exact Master Data CDB entries listed in `RESEARCH_NOTES.md` Section 6:
   - `a/masterdata_master_0003.cdb`, expected 30,409,188 bytes, content MD5 `70030f0182609d42e5ed6981a2003c7c`, pool token `09a0933e0a0055cd`.
   - `a/masterdata_master_0004.cdb`, expected 112,844,800 bytes, content MD5 `cb9938046b2f08303502fe1a3f177168`, pool token `857a740bd1113507`.
   Also preserve and inspect the 256-byte `masterdata_master_0004.cdb.sig` companion (content MD5 `3b049863334904e9cc6bfe7998eb768b`, pool token `30abb23d2457dca9`); do not infer its role from its extension.
   **Integrity handling:** the merged AssetBundle path now retains manifest field-2 content MD5 separately from the field-3 pool token. Use normal `DownloadMode.SKIP` (not `SKIP_ANY`) when the manifest digest is available; it verifies expected size and MD5 for downloads and cached files. Independently record SHA-256 for research provenance. Do not infer CDB decryption or signature validity from a successful download.
3. The project lead's direct download attempt from this runtime still fails at CDN/network access; Qwen separately reports a successful Windows 0003 download. Reproduce from a network-capable machine and match the exact SHA-256 before accepting the result independently. A network error is not a file failure.
4. Obtain the exact clean-room Python script behind Qwen's reported Windows 0003 experiment, then independently reacquire that platform-specific manifest target and reproduce it. PCRCalculator uses ConeshellV3.FromTally(...).DecryptVfs(); Coneshell_call calls OpenCustomVFS() through a proprietary DLL. Both are reader paths only. Respect each repository's license; do not copy PCRCalculator code or bundle proprietary Cygames DLLs.
5. Inspect `0004` independently. Neither inspected JP reader implementation references it, so do not assume it is another V3-decryptable Master DB until its header and structure are checked. Never confuse filename suffix `0004` with Coneshell protocol V4.
6. Decode the current CDB payload to SQLite (or record the precise failure stage). Record actual input SHA-256, actual size, manifest identity, header fields, exact tool/commit version, VFS version, AES-GCM authentication result, publisher-signature verification result, SQLite `quick_check`, tables, and columns. Distinguish "decrypted with signature verification skipped" from "signature fully verified".
7. Compare the extracted current SQLite schema and target rows with the five 10071800 SQL exports and with the supplied `master(2).db`. Prove or disprove the CDB → SQLite → SQL-export chain; do not infer full-table equality from matching table counts and a few records.
8. Determine whether `enemy_comment_override` appears as a separate current-version table/export. The core Monster description table `unit_enemy_data` is already confirmed at SQL-export level; the override table is not yet mapped.
9. Test `consttext_consttext.unity3d` independently only to determine whether it contains duplicated or secondary text. It is not needed to establish the already confirmed Master Data SQL records.
10. Keep Unit/Room/Icon voice and visual bundles separate from the text-source evidence. Inspect them only for a specific supporting-asset task; filename matches alone remain candidates.
11. Revisit the public redive_jp.db mirror as a separate comparison source. The index rechecked on 3-Dec-2026 reports 30-Nov-2026 11:01 and 112,132,096 bytes (compressed .br: 18,623,597 bytes). This equals Qwen's reported decrypted 0003 output length but has not been byte-compared. Fetch into a controlled workspace, record SHA-256, SQLite metadata, and retrieval time, then compare tables/rows. Do not treat size or modification date as proof of CDB provenance.
12. Keep Story bundle validation separate from CDB reader research. Story 1236001 object extraction and sample-level TITLE/SITUATION comparison are covered; do not use that result as evidence for CDB decryption or format support.

### Exit criteria

- Current CDB files are acquired with exact manifest identity, verified actual size, manifest content MD5, and an independently recorded SHA-256.
- The current `0003` CDB is decrypted and its SQLite payload is compared against the 10071800 SQL exports, or a precise parser/access failure stage is recorded.
- `0004` and the 256-byte `.sig` companion are independently classified.
- The five matching SQL exports remain labelled **confirmed dataset-level text evidence**; do not overstate this as direct raw-CDB parsing until that path has been reproduced.
- The read-only CDB acquisition/decryption/validation result is independently reproducible, or its exact failed stage is recorded. Publisher-signature verification and AES-GCM authentication remain distinct gates.
- No CDB writer, signature generation, or game-compatibility/edit claim is required from Kyouka. Kyouka's deliverable is a verified raw/parsed datamining result and provenance.

**Reference:** `RESEARCH_NOTES.md` Sections 2–10; `IMPLEMENTATION_STATUS.md`.
 

## Priority 1 — Expand read-only parsing and datamining coverage

Only add a parser when a real sample and a named format provide enough evidence to implement and validate it. The objective is to expose data for inspection and downstream translation, not to edit the source container.

### Candidate tracks

- **Story .unity3d / TextAsset:** schema-v6 inventory and local Story-ID manifest scope shipped in 1.0.69. The three committed repository samples (1001012, 1209003, 1236001) have integrated UnityPy, Story parser, and inventory acceptance. For 1236001, decoded TITLE/SITUATION also match frozen row values from the supplied hashed Master DB copy; CI does not query the DB and its TruthVersion is unauthenticated. The separate Library sample 5222005 remains a historical sample, not a repository fixture. Remaining: broaden sample coverage across Story types/TruthVersions and preserve exact per-sample manifest/local hash provenance. Keep Story editing in Misora-Editor.
- **Master-data .cdb:** Stage A raw CDN acquisition is implemented in Kyouka 1.0.86. Any later read-only decryption/SQLite inspection remains separately gated by Issue #100. Preserve raw CDB/signature inputs unchanged; do not create a writer or repack workflow.
- **MonoBehaviour/ScriptableObject:** inspect only with a usable TypeTree or a documented read-only parser. Unknown serialized fields must remain untouched and clearly reported.
- **Other packed/media formats:** add format-specific readers or supported conversions only after exact real samples demonstrate the need. Preserve the original download.

### Exit criteria

- A named real sample has exact input size/hash and a reproducible parser version/environment.
- Parser stages report success, partial support, unsupported content, and the first failure precisely.
- Where text is supported, optional text and/or JSON outputs preserve stable source identifiers and provenance.
- Original raw bytes remain available and unchanged after parsing/conversion.
- Conversion outputs are separate derivatives with converter/tool version and per-file result.
- Synthetic tests are not presented as proof that an untested real game sample is supported.

## Priority 2 — Improve update discovery and downstream-ready handoff

- Continue Issue #96 as the source-aware Master DB → CDN datamining evidence map. Resolve exact table/key/field relationships and classify direct content, supporting media, candidates, and unresolved resources.
- Keep each new or changed CDN target linked to TruthVersion/platform, manifest, CDN path, pool token, expected size/content MD5, local hashes, and inspection results.
- Validate Delta Update and Quick Target Presets against real post-update workflows. A manifest diff or filename match alone does not prove that the resource contains the desired text.
- Keep Story storydata discovery/acquisition separate from Story editing. Supply Misora-Editor with exact original files and provenance; do not embed Misora editing/repacking into Kyouka.
- Make outputs easy to hand off: raw original path, optional text/JSON parser output, optional converted assets, stable source identifiers, and a compact provenance manifest/report. Do not make Kyouka write directly into PriconneRe-TL or game directories.
- For content families with no proven CDN text relation, report that Master DB is the text source or that the CDN source is unresolved. Do not force every DB string into a bundle.

## Priority 3 — Improve performance and datamining usability based on measurement

- Validate Quick Target Presets against real current TruthVersion workflows and user feedback; a code-level manifest match is not the same as a successful user workflow.
- Benchmark Delta Update with realistic DB/manifests and synthetic 1k/10k/100k target sets. Examine peak memory, scan duration, pending target behavior, and partial success.
- Test multi-process parsing at 1/2/4/8 workers on representative real bundles before considering a higher cap.
- Audit tooltip coverage for dynamically created dialogs and future menus.
- Prototype two separate lazy-loaded folder trees: the CDN tree from active TruthVersion manifest paths, and the Master DB tree from the validated SQLite schema and verified relationships. Both should expose counts and bounded detail previews and hand off to existing Download/Metadata workflows without automatically downloading assets or scanning whole tables.
- Benchmark tree population, expansion latency, memory, and usability on realistic large manifests/databases. Keep the compact filter-based workflow as a direct fallback.
- Avoid a large GUI rewrite before the data-source and parser model is proven.

## Explicitly do not do yet

- Do not implement CAT, Story editing, generic asset editing/repacking, Apply/Replace, asset-swap application, or game deployment inside Kyouka.
- Do not treat `.cdb` as a Unity AssetBundle without format proof.
- Do not download every current CDN bundle to search for text.
- Do not increase the conversion worker cap based on hardware core count alone.
- Do not make CSV/TSV export the project's terminal objective.
- Do not duplicate Misora-Editor or PriconneRe-TL responsibilities; link to them as downstream stages instead.
