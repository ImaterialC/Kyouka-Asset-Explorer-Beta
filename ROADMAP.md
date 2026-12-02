# Kyouka Asset Explorer — Roadmap

Proposed work only; nothing here is an implementation claim.

## Priority 0 — Establish the actual runtime source of target text

**Current research status:** JP TruthVersion `10071800` has been resolved and its Master Data, const-text, Unit, Room, Icon, and Story manifest candidates have been enumerated. A JP client/tool implementation committed on 2026-11-29 uses Coneshell V3 decryption for `masterdata_master_0003.cdb`, and decompiled game code routes that resource name to `manifest/master.mdb`. This is strong evidence for the `0003` → Master DB path. However, the exact 10071800 CDB binaries have not been acquired or parsed in this environment; `0004` handling is unknown; the supplied `master(2).db` has no embedded TruthVersion marker; and no CDB writer/signature-generation path is proven. Whether the four target text families are present in the exact current runtime payload and can be replaced is not yet conclusively answered.

### Tasks

1. Re-resolve the live TruthVersion before each new research snapshot. The current recorded snapshot is `10071800`; it is not a permanent constant.
2. Acquire only the exact two Master Data CDB entries listed in `RESEARCH_NOTES.md` Section 6:
   - `a/masterdata_master_0003.cdb`, expected 30,409,188 bytes, content MD5 `70030f0182609d42e5ed6981a2003c7c`, pool token `09a0933e0a0055cd`.
   - `a/masterdata_master_0004.cdb`, expected 112,844,800 bytes, content MD5 `cb9938046b2f08303502fe1a3f177168`, pool token `857a740bd1113507`.
   Also preserve and inspect the 256-byte `masterdata_master_0004.cdb.sig` companion (content MD5 `3b049863334904e9cc6bfe7998eb768b`, pool token `30abb23d2457dca9`); do not infer its role from its extension.
   **Important:** Kyouka currently stores the pool token but discards field-2 content MD5 and verifies expected size only. For this experiment, independently verify both actual byte size and full content MD5. Do not treat a size-only download as integrity-verified.
3. The prior download attempt from this execution environment failed at DNS resolution. Repeat from a network environment with access to the JP CDN. A network error is not a file failure.
4. For `0003`, test the recent JP V3 reader path documented in `RESEARCH_NOTES.md` using the exact current manifest bytes. The 2026-11-29 PCRCalculator source uses `ConeshellV3.FromTally(...).DecryptVfs()`; use this as evidence, not as code to copy (that repository has a custom noncommercial/source-sharing license).
5. Inspect `0004` independently. The inspected recent JP implementation does not reference it, so do not assume it is another V3-decryptable master DB until its header and structure are checked. Never confuse filename suffix `0004` with Coneshell protocol V4.
6. Decode each current CDB and establish whether the output is standard SQLite. Record actual input SHA-256, size, manifest identity, header fields, exact tool/commit version, VFS version, AES-GCM authentication result, publisher-signature verification result, SQLite `quick_check`, tables, and columns. Distinguish "decrypted with signature verification skipped" from "signature fully verified".
7. Compare the extracted current DB with the supplied deobfuscated `master(2).db`. Its `user_version=0` and `application_id=0` do not establish a TruthVersion. Do not assume the sample is 10071800.
8. Confirm whether current SQLite contains the target tables and Japanese text:
   - Homescreen: `unit_comments`.
   - Guildhouse: `room_unit_comments` / singular alias.
   - Skills: `unit_skill_data` → `skill_data` → `skill_action`, plus `unit_skill_data_rf`.
   - Monsters: `unit_enemy_data` and `enemy_comment_override`.
9. Test `consttext_consttext.unity3d` independently with UnityPy; it is a separate candidate, not a substitute for examining the CDB.
10. For Unit/Room/Icon bundles, inspect a small, user-scoped sample set and record exact object/field evidence; filename names alone remain candidates.
11. Keep story bundle parsing separate: the supplied `1236001.unity3d` is size-matched to the current story manifest entry, but UnityPy object-level extraction remains unverified.
12. Only after target records and source format are identified, design a narrow, evidence-backed replacement plan.

### Exit criteria

- Current CDB files are acquired with exact manifest identity, verified actual size, manifest content MD5, and an independently recorded SHA-256.
- The current CDB header/version is identified and its payload is extracted, or a precise failure stage is recorded.
- The extracted SQLite schema and target text rows are checked against the expected families.
- The source relationship is labelled direct/current, inferred from historical protocol, or unresolved. No claim of current table correspondence without current binary/DB evidence.
- AssetBundle download integrity records both the pool path token and full content MD5 separately; size-only verification is not accepted as a complete integrity check.
- `0004` is independently classified; its relationship to `0003` and the 256-byte `.sig` companion is supported by binary or protocol evidence, not filename inference.
- Reader and writer/repack are evaluated separately. A valid write path must account for CDB encryption, compression, authentication, publisher signature/certificate requirements, and any companion files. Skipping signature verification is not an acceptable game-compatibility result.
- A read-only SQLite extraction is not asset-swap support. Priority 0 is complete only when the data source is confirmed and the requirements for a valid writer are known; a successful writer round trip remains Priority 1 work.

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
