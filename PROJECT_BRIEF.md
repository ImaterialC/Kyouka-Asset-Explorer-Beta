# Kyouka Asset Explorer — Project Brief and User Intent

**Status:** Project intent / product direction. This file describes what the user wants, not what is already implemented.  
**Current application version:** 1.0.16 candidate (PR #33; pending CI/review)

## 1. Project identity

Kyouka Asset Explorer is an independent datamining and asset-research tool for Princess Connect! Re:Dive. Its present foundation connects three independently sourced domains:

1. Current game CDN manifests and downloadable assets.
2. A deobfuscated Master DB (SQLite).
3. Locally available Unity AssetBundles and their serialized objects.

The immediate utility is discovery, safe download, local inspection, extraction, indexing, and source correlation. The longer-term direction is to make that foundation useful for an **asset-swap workflow**.

## 2. Primary user priority

The user's primary translation/replacement method is **asset swapping**: identify the real source asset/data record, replace the intended content while preserving the surrounding resource, then produce a valid game-consumable asset.

XUnityAutoTranslate-style search/replace is a secondary method, not the central product objective.

The project must not drift into treating spreadsheet export or a generic translation list as the final outcome. DB corpus export is useful for analysis, preparation, and fingerprinting, but it is not equivalent to replacing the game's actual asset/data source.

## 3. Intended end-to-end workflow

The desired workflow is:

1. **Discover the content target.** Let the user choose a content intent such as Homescreen lines, Unit Skills, Guildhouse chirps, Monster descriptions, or Story text.
2. **Identify the true storage source.** Determine whether each item is stored in Master DB-derived data, a CDN `.unity3d` bundle, a `.cdb`/other packed file, an audio resource, or a generated/runtime structure. Do not assume every target is a Unity AssetBundle.
3. **Trace relationships with provenance.** Connect the DB row/field to exact CDN manifest/path/hash/size and, after download, to Unity Path ID/object type/serialized field path. Keep candidate and verified relationships separate.
4. **Preview and acquire safely.** Show exact candidate resources and size estimates, permit per-target selection, preserve the original raw file, and avoid an implicit full-CDN download.
5. **Inspect and decode.** Identify container and object types, script metadata/TypeTrees, text payload encoding, and any game-specific format.
6. **Replace only the intended value.** Preserve encoding, serialization details, object identity, unknown fields, and unrelated bytes wherever the format permits.
7. **Rebuild and validate.** Repack the original container format, compare non-target data, validate output structure and hashes, and report any lossy or unsupported operation.
8. **Verify in the game or a trustworthy runtime harness.** A parser round-trip alone is not proof that the game accepts the result.

This is a target workflow, not a statement that Kyouka currently performs all these steps.

## 4. Priority data families

The supplied Master DB sample and the user's previous research identify these important Japanese text families:

| User-facing content | Master DB source family | Current research direction |
| :--- | :--- | :--- |
| Homescreen dialogue | `unit_comments` | Find the actual game-loaded data source; `vo_cmn_<unit_id>` is associated voice, not the dialogue text |
| Unit Skills | `unit_skill_data` → `skill_data` → `skill_action`; level overrides in `unit_skill_data_rf` | Resolve skill/action text storage and distinguish definitions from supporting icons/visual bundles |
| Guildhouse chirps | `room_unit_comments` (or singular schema alias) | Find the actual text source; `vo_room_<unit_id>` is associated voice, not the chirp text |
| Monster descriptions | `unit_enemy_data`, `enemy_comment_override` | Determine if any CDN-packed copy exists; no direct text-asset mapping is proven yet |
| Stories | Story metadata tables plus `storydata_<story_id>` bundle family | Validate object-level extraction and a future lossless edit/repack path |

Table names and fields must be checked against the active DB schema. Counts in a supplied DB are snapshot data, not permanent constants.

## 5. Important distinction: database text versus asset text

The Master DB is a valuable source of original Japanese strings and their relationships. It is not automatically the file that the game client loads at runtime, nor does a DB table name identify a matching `.unity3d` file.

Possible storage outcomes include:

- The game loads a packed data asset such as a current master-data `.cdb`.
- A text bundle duplicates or transforms some Master DB values.
- The DB is a source/reference dataset while another server/client data pipeline delivers the runtime values.
- A Unity bundle contains only supporting art/audio/prefab resources and no copy of the target text.

The actual storage source must be demonstrated per content family before designing replacement code. Never build a guessed filename-to-table mapping into the application.

## 6. Scope boundaries

### In scope

- Datamine and safely inspect relevant CDN assets.
- Build an auditable DB → CDN → Unity/data-object evidence graph.
- Discover unknown text-bearing objects and containers.
- Develop format-specific, loss-aware asset replacement/rebuild support after a real sample validates the format.
- Keep raw sources, backups, provenance, and validation reports.
- Keep workflows beginner-friendly and avoid misleading presets or unsupported claims.

### Not the primary objective

- Making CSV/TSV translation export the end product.
- Treating XUnityAutoTranslate search/replace as the main solution.
- Downloading every CDN bundle without a target preview and user decision.
- Guessing relationships from a matching integer, basename, or generic string.
- Claiming a universal Unity parser/editor can modify every MonoBehaviour or ScriptableObject.

## 7. Repository boundaries

Kyouka is the discovery/datamining and asset-inspection repository. `Misora-Editor` is a separate project with its own scope and implementation state. Its existing story-specific editing behavior must not be described as a Kyouka capability or assumed to support generic assets. Any future integration must have an explicit design and a separately verified interface.

## 8. Success criteria for the longer-term direction

The project will have made meaningful progress when a user can select one of the target content families and receive:

- the authoritative source location or a clear "not yet found" result;
- exact candidate resources, evidence level, and reason for each match;
- a narrow download/inspection plan with predictable cost;
- object-level extraction results with parser-stage diagnostics;
- a proven, format-specific edit/rebuild route where possible;
- output validation that proves unrelated resources were not unintentionally changed.

A result that only exports DB strings or finds a similarly numbered bundle does not satisfy the asset-swap goal.
