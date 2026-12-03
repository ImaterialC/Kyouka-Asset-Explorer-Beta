# Kyouka Asset Explorer — Roadmap

Proposed work only; nothing here is an implementation claim.

## Priority 0 — Verify the current Master Data CDB binary chain

**Current research status:** The target Japanese text exists in the 10071800 SQL exports, with exact source-record matches for Homescreen, Guildhouse, Skill definition/action, and Monster. Qwen1 now reports a successful Windows 10071800 0003.cdb download, Coneshell V3 decryption, SQLite quick_check=ok, and embedded RSA signature verification. An independent GPT red-team review corroborates the source-level reader/authentication analysis but did not execute the current binaries. The project lead independently checked the pinned source and live JP version endpoint but could not download the binary in this runtime. Treat the binary result as **researcher-reported pending a rerunnable script and independent replay**, not as a Kyouka capability. The live public DB mirror index lists a 112,132,096-byte redive_jp.db (30-Nov-2026), equal to Qwen's reported decrypted output length; the mirror bytes have not been hashed or compared. Platform-specific manifest digests reportedly differ at the same TruthVersion. Full details: RESEARCH_NOTES.md Section 12 and docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md.

### Reader-only implementation boundary

An independent JP tool source, `esterTion/unity-texture-toolkit/redive/Coneshell_call/main.cpp`, implements only `-cdb <input> <output>`. It loads an external Cygames `coneshell.dll`, invokes `OpenCustomVFS`, and writes the plaintext MDB payload. It declares a `Pack` function pointer but does not call it in the CDB path; no CDB output/repack/signature path exists in the inspected source. The wrapper source is MIT-licensed, but that does not license the proprietary DLL. See `RESEARCH_NOTES.md` Section 7 for line-level evidence.

Priority 0 may validate a reader and the identity/schema of current Master Data, but **reader success is not asset-swap readiness**. Priority 1 must independently prove a writer and signature-compatible round trip before text replacement is implemented.

### Parser Validation Lab — initial CLI implementation (partial)

The first read-only CLI implementation now exists in `src/parser_lab.py` and is exposed through `src/cli.py`. It is a diagnostic harness, not a new format parser or a claim that supplied real samples already work. It reports the first failed/blocked stage and preserves enough provenance for another developer to reproduce the result. Its test fixtures are synthetic; real-file acceptance remains open.

- Record the exact input path/name, byte size, SHA-256, computed MD5, optional manifest expected size/content MD5, application/parser versions, operating system, and UTC test time.
- Current Unity diagnostic stages are: input read/hash → optional manifest integrity check → format dispatch → UnityPy load → SerializedFile inventory → object enumeration → supported object/payload read → UTF-8/Japanese text decoding/extraction. UnityPy performs container/block processing behind its public load API; this lab explicitly does **not** claim separate visibility into every compressed block or low-level decompressor step. VFS/decryption, signatures, rebuild, and game acceptance remain separate future stages.
- For Unity AssetBundles (`.unity3d`/`.asset`), reuse the current UnityPy and text-inspection helpers; report UnityPy version, SerializedFile count, object counts/types, unreadable objects, unsupported/unparsed game TypeTrees, Japanese text-field counts, and the first failed stage. Image objects are counted but their heavy pixel payloads are not decoded in this text-focused first version.
- For CDB, distinguish format/header observations from successful VFS decryption, SQLite validation, publisher-signature verification, and writer/repack. The application has no CDB reader/writer today; report unsupported stages explicitly rather than faking a parser result.
- Emit a machine-readable JSON report and concise terminal summary, including sample SHA-256, actual MD5, optional expected manifest size/MD5, application and UnityPy versions, UTC time, OS/Python, stage outcomes, and bounded text samples. Defaults are 100,000 Unity objects and 20 text samples; hard caps are 1,000,000 objects and 100 samples. Never modify/download the input sample. The optional JSON report is written atomically to a separate destination; full payloads are never dumped.
- Synthetic fixtures may verify stage bookkeeping, integrity checks, and failure reporting. The current tests exercise the CLI contract, manifest mismatch short-circuit, UnityPy load/iteration/object failures, TypeTree gaps, invalid UTF-8, image-only skips, scan limits, CDB unsupported status, and atomic report output. A real-file success claim still requires the exact input SHA-256 and demonstrated completion of corresponding parser stages.

The supplied `1236001.unity3d` currently has only container/SerializedFile-header evidence; UnityPy object-level extraction remains unverified. No copy of that sample was available in the accessible repository/library during this implementation session. Current CDB binaries have not been acquired here and `.cdb`/`.sig` are explicitly unsupported by the lab. Do not mark real-file validation complete until the actual sample is supplied or acquired in a network-capable environment.

### Remaining Parser Validation Lab tasks

1. Run the lab against the exact supplied `1236001.unity3d` sample when it is made available; compare its recorded byte size/MD5/SHA-256 with `RESEARCH_NOTES.md`, then record the first actual object/payload stage reached.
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
12. Keep story bundle validation separate: the supplied `1236001.unity3d` is size-matched to the story manifest entry, but UnityPy object-level extraction remains unverified.

### Exit criteria

- Current CDB files are acquired with exact manifest identity, verified actual size, manifest content MD5, and an independently recorded SHA-256.
- The current `0003` CDB is decrypted and its SQLite payload is compared against the 10071800 SQL exports, or a precise parser/access failure stage is recorded.
- `0004` and the 256-byte `.sig` companion are independently classified.
- The five matching SQL exports remain labelled **confirmed dataset-level text evidence**; do not overstate this as direct raw-CDB parsing until that path has been reproduced.
- A valid write path is identified for CDB encryption, compression, authentication, publisher signature/certificate requirements, and companion files. Skipping signature verification is not an acceptable game-compatibility result.
- A read-only SQLite extraction is not asset-swap support. Priority 0 covers binary-source provenance and writer feasibility; a successful edit/rebuild round trip and game/runtime acceptance remain Priority 1 work.

**Reference:** `RESEARCH_NOTES.md` Sections 2–10; `IMPLEMENTATION_STATUS.md`.
 

## Priority 1 — Prove a format-specific edit/rebuild round trip

Only start for a data format that Priority 0 has positively identified.

### Candidate tracks

- **Unity TextAsset:** preserve original bytes/encoding, replace one targeted payload, rebuild the container, and compare all unrelated serialized objects.
- **MonoBehaviour/ScriptableObject:** require a usable game TypeTree or a documented custom parser/serializer. Never rewrite unknown serialized fields blindly.
- **Master-data `.cdb`:** the historic SQLite-VFS extraction route is now documented, but current CDB version compatibility must first be proven. The inspected LibConeshell source offers VFS decryption for V2/V3 but no `EncryptVfs()` writer. Do not assume it can rebuild an edited CDB; identify or implement a correct writer/signing path before modifying game data.
- **Other packed formats:** create a format-specific reader/writer only after a real sample and round-trip evidence exist.

### Exit criteria

- One known Japanese field can be changed and written back.
- Reopening the result with an independent reader succeeds.
- Non-target object/record data is preserved or every intentional change is reported.
- Rebuild output is deterministic where the format permits it.
- Original bytes are backed up and output hash/size/parser versions are recorded.
- Game/runtime acceptance is tested separately from parser round-trip.

## Priority 2 — Asset-swap workflow in Kyouka

After a format-specific writer is proven:

- Let the user select a content family and exact record.
- Show its true source record and verified candidate asset(s).
- Preview evidence, raw size, current/local status, and intended replacement scope.
- Keep source acquisition and replacement as separate explicit actions.
- Provide dry-run, backup, cancellation, per-target result, and rollback.
- Do not allow a weak filename-only candidate to enter a destructive replacement operation.
- Keep extraction, conversion, editing, and repacking stages separately reported.

## Priority 3 — Improve discovery and performance based on measurement

- Validate Quick Target Presets against real current TruthVersion workflows and user feedback; a code-level manifest match is not the same as a successful user workflow.
- Benchmark Delta Update with realistic DB/manifests and synthetic 1k/10k/100k target sets. Examine peak memory, scan duration, pending target behavior, and partial success.
- Test multi-process parsing at 1/2/4/8 workers on representative real bundles before considering a higher cap.
- Audit tooltip coverage for dynamically created dialogs and future menus.
- Prototype two separate lazy-loaded folder trees: the CDN tree from active TruthVersion manifest paths, and the Master DB tree from the validated SQLite schema and verified relationships. Both should expose counts and bounded detail previews and hand off to existing Download/Metadata workflows without automatically downloading assets or scanning whole tables.
- Benchmark tree population, expansion latency, memory, and usability on realistic large manifests/databases. Keep the compact filter-based workflow as a direct fallback.
- Avoid a large GUI rewrite before the data-source and parser model is proven.

## Explicitly do not do yet

- Do not implement generic asset swapping against guessed DB-to-filename links.
- Do not treat `.cdb` as a Unity AssetBundle without format proof.
- Do not download every current CDN bundle to search for text.
- Do not increase the conversion worker cap based on hardware core count alone.
- Do not make CSV/TSV export the project's terminal objective.
- Do not promote XUnityAutoTranslate-style replacement above the user's stated asset-swap priority.
