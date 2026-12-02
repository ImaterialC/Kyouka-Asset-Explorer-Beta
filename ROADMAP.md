# Kyouka Asset Explorer — Prioritized Roadmap

**Status:** Research and design priorities. None of the tasks below should be reported as implemented until source, tests, and merge state prove it.  
**Current application version:** 1.0.14  
**Primary direction:** Establish the true storage source for target text, then build format-specific asset swapping.

## Priority 0 — Find the actual runtime source of target text

**Why first:** The Master DB proves that Japanese strings exist in database tables. It does not prove which file the game loads or which CDN asset must be replaced. Implementing an editor before this is known risks creating a polished tool for the wrong format.

### Tasks

1. Resolve and record the current live TruthVersion used for the research.
2. Enumerate current manifest candidates in the master-data, const-text, Unit, room, icon, and story families. Record exact manifest, path, hash, expected size, and category evidence.
3. Re-check the historical leads `a/masterdata_master_0003.cdb` and `a/consttext_consttext.unity3d`; never assume their old TruthVersion paths or sizes are current.
4. Acquire only a small previewed set of candidate files. Do not download entire manifest families by default.
5. Implement or run a **Parser Validation Lab** which records each stage independently:
   - container signature and container-open result;
   - decompression method/result;
   - SerializedFile or other format header result;
   - object count and type distribution;
   - TextAsset name, byte count, decode/encoding result, and extracted fields;
   - MonoBehaviour/ScriptableObject script metadata and TypeTree availability;
   - unparsed/unsupported/corrupt outcomes with exact exception stage;
   - sample SHA-256, UnityPy/parser version, fallback Unity version, and TruthVersion provenance.
6. Search locally inspected contents for exact Japanese fingerprints from the Master DB. Save exact object/field provenance and evidence class.
7. Determine whether each target family actually maps to a candidate file/object/data format. Record "not found" separately from "not tested" and "parse failed".

### Exit criteria

- At least one real current-version sample is identified with exact manifest/path/hash and its actual container format.
- Parser outcomes are reproducible and stage-specific; no container-open success is reported as full object parse.
- A candidate text match has exact Japanese text and object/field provenance, or the report clearly states that no match was found in the tested scope.
- DB → CDN → object relations carry explicit evidence levels and do not depend on numeric coincidence alone.

**Reference:** `RESEARCH_NOTES.md` Sections 2–8; `IMPLEMENTATION_STATUS.md`.

## Priority 1 — Prove a format-specific edit/rebuild round trip

Only start for a data format that Priority 0 has positively identified.

### Candidate tracks

- **Unity TextAsset:** preserve original bytes/encoding, replace one targeted payload, rebuild the container, and compare all unrelated serialized objects.
- **MonoBehaviour/ScriptableObject:** require a usable game TypeTree or a documented custom parser/serializer. Never rewrite unknown serialized fields blindly.
- **Master-data `.cdb`:** first identify header, compression, indexing, record structure, and client-consumption role. Do not route it through UnityPy unless it is proven to be a Unity file.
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
