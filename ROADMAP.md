## Priority 0 — Validate the Master Data CDB chain for the confirmed target tables

**Current research status:** The original question of whether the desired text exists in current JP data is now answered at the **SQL-export level**. TruthVersion `10071800` includes per-table SQL exports with exact matching records and matching row counts for Homescreen (`unit_comments`), Guildhouse (`room_unit_comments`), Skill (`skill_data` and `skill_action`), and Monster (`unit_enemy_data`). See `RESEARCH_NOTES.md` Section 6 for the exact obfuscated SQL filenames and evidence.

A JP implementation committed on 2026-11-29 also uses Coneshell V3 to decrypt `masterdata_master_0003.cdb`, and decompiled JP game code routes the same resource name to `manifest/master.mdb`. This strongly supports the CDB → Master DB path. **The raw 10071800 CDB bytes have not yet been acquired/decrypted in this environment**, so the direct binary provenance from CDB to the published SQL exports has not been independently reproduced. No CDB writer/repack/signature-generation path is proven.

### Reader-only implementation boundary

An independent JP tool source, `esterTion/unity-texture-toolkit/redive/Coneshell_call/main.cpp`, implements only `-cdb <input> <output>`. It loads an external Cygames `coneshell.dll`, invokes `OpenCustomVFS`, and writes the plaintext MDB payload. It declares a `Pack` function pointer but does not call it in the CDB path; there is no CDB output/repack/signature path in the inspected code. The wrapper source is MIT-licensed, but that does not license the proprietary DLL. See `RESEARCH_NOTES.md` Section 7 for the line-by-line findings.

Consequently, Priority 0 can validate a reader and the identity/schema of current Master Data, but **reader success is not asset-swap readiness**. Priority 1 must independently prove a writer and signature-compatible round trip before any text replacement is implemented.

### Tasks

1. Re-resolve the live TruthVersion before each new research snapshot. The current recorded snapshot is `10071800`; it is not a permanent constant.
2. Acquire only the exact two Master Data CDB entries listed in `RESEARCH_NOTES.md` Section 6:
   - `a/masterdata_master_0003.cdb`, expected 30,409,188 bytes, content MD5 `70030f0182609d42e5ed6981a2003c7c`, pool token `09a0933e0a0055cd`.
   - `a/masterdata_master_0004.cdb`, expected 112,844,800 bytes, content MD5 `cb9938046b2f08303502fe1a3f177168`, pool token `857a740bd1113507`.
   Also preserve and inspect the 256-byte `masterdata_master_0004.cdb.sig` companion (content MD5 `3b049863334904e9cc6bfe7998eb768b`, pool token `30abb23d2457dca9`); do not infer its role from its extension.
   **Important:** Kyouka currently stores the pool token but discards field-2 content MD5 and verifies expected size only. Independently verify both actual byte size and full content MD5.
3. The prior download attempt from this execution environment failed at DNS resolution. Repeat from a network environment with access to the JP CDN. A network error is not a file failure.
4. For `0003`, test the recent JP V3 reader paths documented in `RESEARCH_NOTES.md` using the exact current manifest bytes. PCRCalculator uses `ConeshellV3.FromTally(...).DecryptVfs()`; the separate `Coneshell_call` wrapper calls `OpenCustomVFS()` and extracts the MDB payload. These are reader paths only. Respect each repository's license and do not bundle proprietary Cygames DLLs.
5. Inspect `0004` independently. Neither inspected JP reader implementation references it, so do not assume it is another V3-decryptable master DB until its header and structure are checked. Never confuse filename suffix `0004` with Coneshell protocol V4.
6. Decode each current CDB and establish whether the output is standard SQLite. Record actual input SHA-256, size, manifest identity, header fields, exact tool/commit version, VFS version, AES-GCM authentication result, publisher-signature verification result, SQLite `quick_check`, tables, and columns. Clearly distinguish extraction using a reader that bypasses or omits publisher signature verification from full publisher-signature validation. Distinguish "decrypted with signature verification skipped" from "signature fully verified".
7. Compare extracted CDB SQLite tables against the five 10071800 SQL exports in `RESEARCH_NOTES.md` and against the supplied `master(2).db`. Verify whether the SQL dumps are exact exports of the decrypted CDB. Do not infer full-table equality from matching row counts and one exact record.
8. Determine whether `enemy_comment_override` appears as a distinct current-version table/export; its supplied-sample rows are not yet mapped in the 10071800 SQL snapshot.
9. Test `consttext_consttext.unity3d` independently with UnityPy only to look for duplicated/secondary strings; it is not needed to establish the already-confirmed Master Data rows.
10. Keep Unit/Room/Icon visual/voice bundles separate from text source evidence. Inspect them only for a specific supporting-asset task; filename names alone remain candidates.
11. Keep story bundle parsing separate: the supplied `1236001.unity3d` is size-matched to the current story manifest entry, but UnityPy object-level extraction remains unverified.
12. Only after the current CDB chain and a valid writer/signature path are proven, design a narrow asset-swap plan.

### Exit criteria

- The current CDB files are acquired with exact manifest identity, verified actual size, manifest content MD5, and an independently recorded SHA-256.
- The current `0003` CDB is decrypted and its SQLite tables are independently matched to the 10071800 SQL snapshot, or a precise failure stage is recorded.
- `0004` and the 256-byte `.sig` companion are independently classified.
- The five target SQL exports remain recorded as **confirmed dataset-level content evidence**, not as proof that the raw CDB was opened in this environment.
- A valid write path accounts for CDB encryption, compression, authentication, publisher signature/certificate requirements, and companion files. Skipping signature verification is not an acceptable game-compatibility result.
- A read-only SQLite extraction is not asset-swap support. A successful edit/rebuild round trip and game/runtime acceptance remain separate requirements.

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
- Avoid a large GUI rewrite before the data-source and parser model is proven.

## Explicitly do not do yet

- Do not implement generic asset swapping against guessed DB-to-filename links.
- Do not treat `.cdb` as a Unity AssetBundle without format proof.
- Do not download every current CDN bundle to search for text.
- Do not increase the conversion worker cap based on hardware core count alone.
- Do not make CSV/TSV export the project's terminal objective.
- Do not promote XUnityAutoTranslate-style replacement above the user's stated asset-swap priority.
