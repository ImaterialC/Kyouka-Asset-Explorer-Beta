# Kyouka Asset Explorer — Roadmap

Proposed work only; nothing here is an implementation claim.

## Priority 0 — Verify the current Master Data CDB binary chain

**Current research status (Qwen2 audit reviewed 2026-12-04):** The 10071800 SQL exports contain exact source-record matches for Homescreen, Guildhouse, Skill definition/action, and Monster. Qwen reports a Windows `masterdata_master_0003.cdb` V3 decrypt with valid RSA, authenticated AES-GCM, and SQLite `quick_check=ok`; its reported input/output hashes remain **RESEARCHER-REPORTED** because the second-pass auditor did not have the CDB bytes or tally and did not independently replay the binary. The Qwen2 code audit source-checks the V3 header, AES-GCM layout, and exact 20-byte RSA prehash against pinned LibConeshell, but rejects the supplied CLI for integration: expected-hash mismatches, missing/invalid/skipped RSA, non-SQLite output, and SQLite failures can still return success or leave output behind; LZ4 is unbounded; signed-prefix and path-safety fixes are missing. Phase B is tracked in [Issue #100](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/issues/100); its gate must close before any CDB code/dependency/implementation branch is added. See [Qwen2 Code Audit](https://github.com/ImaterialC/Kyouka-Reference/blob/main/Coneshell_V3_Qwen2_Code_Audit.md), [corrected Phase A design](https://github.com/ImaterialC/Kyouka-Reference/blob/main/2neon.txt), `RESEARCH_NOTES.md` Section 13, and `docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md`.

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
4. Keep `.cdb` unsupported in Parser Validation Lab until Phase B Issue #100 is fully accepted. Do not add a CDB parser, dependency, source branch, or Unity behavior change during Phase B. Phase C requires the revised Qwen package, independent source/security review, exact Windows binary replay, SQL/export reconciliation, and explicit GPT-6 approval.

### CDB research tasks

1. Re-resolve the live TruthVersion and platform before each snapshot. The recorded research target is JP TruthVersion \`10071800\`; it is not a permanent constant.
2. Keep manifest identities platform-specific. Qwen reports the Windows \`0003.cdb\` target as **30,506,739 bytes**, content MD5 \`94cbee8de322e37c14764107de642741\`, pool token \`d2bfbf1836a4f5bb\`, and input SHA-256 \`6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473\`. These remain researcher-reported until independently fetched and verified. Do not substitute the iOS manifest row (30,409,188 bytes / different MD5 and pool token) or reuse hashes across Windows, Android, and iOS.
3. Obtain the exact revised Qwen Python source, dependency lock/version report, full CLI invocation, synthetic test suite, and intermediate values. Close all P0 findings in the Qwen2 audit: hard-fail expected hashes; require RSA by default; invalid/missing/skipped RSA cannot be complete; stage output and atomic promotion after all gates; signed Int32 prefix; bounded input/output/LZ4 expansion; strict SQLite validation; safe paths and no implicit overwrite.
4. Close P1 parity and validation work: exact 472-byte certificate / 524-byte tally handling; certificate-to-PEM final-byte and output-order parity against pinned source; malformed LZ4/header/SQLite tests; robust SQLite read-only path handling; atomic report/output cleanup; Windows and Linux coverage. Preserve V3 AES preprocessing independence from tally/certificate material and the exact \`tag || LE32(ciphertext_length - 4)\` 20-byte prehashed-SHA1 RSA input.
5. Have an independent reviewer audit the exact revised package against pinned LibConeshell commit \`d73320b1183b6e6b7c5535734f0498bbcc7dc0e1\`. Source parity and security review must precede any Kyouka implementation.
6. Independently acquire and replay the exact Windows \`0003.cdb\` bytes. Verify input size, MD5, SHA-256 and decrypted output SHA-256; report RSA verification and AES-GCM authentication separately; run mutation tests; validate SQLite \`quick_check\`; preserve exact tool/dependency versions and acquisition provenance. Network/DNS failure is an access limitation, not evidence the resource is absent.
7. Inventory every table in the decrypted SQLite. Reconcile the 2,024 \`v1_*.sql\` exports plus six named SQL exports against the reported 2,024 hashed SQLite tables and \`sqlite_stat1\`. Compare schemas and complete row multisets, not just counts or selected records. Keep unresolved mappings unresolved.
8. Compare the independently reproduced SQLite against the public \`redive_jp.db\` mirror only after acquiring and hashing the mirror bytes. Equal file size is not proof of byte identity or provenance.
9. Keep \`0004.cdb\` and its 256-byte \`.sig\` companion opaque and unsupported. Their formats, semantics, platform identities, and client loading path require separate evidence; do not infer V4 from the filename.
10. Do not add a CDB writer, signature generation, edit/repack, or asset Apply/Replace operation from reader success. Writer feasibility and game/runtime acceptance are separate later gates.
### Exit criteria

- The revised reader prototype closes every P0 issue and mandatory regression coverage passes on Windows and Linux; the independent source/security audit passes.
- The exact Windows `0003.cdb` input identity and decrypted output SHA-256 are independently reproduced, with RSA and AES-GCM results reported separately.
- The resulting SQLite passes `quick_check`, has a complete schema inventory, and the six named SQL exports are reconciled against hashed tables or explicitly marked unresolved.
- Platform-specific manifest identity is preserved; iOS/Android hashes are never used to validate the Windows sample.
- `0004` and `.sig` remain unsupported until separately classified.
- Phase C is explicitly approved by GPT-6 against the then-current `main` SHA and next patch version. Until then, Kyouka's CDB reader status remains **Not implemented**.
- Reader success is not asset-swap support. A valid format-specific writer, signature/authentication strategy, edit/rebuild round trip, unrelated-data preservation, and game/runtime acceptance remain separate Priority 1 gates.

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
