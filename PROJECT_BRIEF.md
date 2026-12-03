# Kyouka Asset Explorer — Project Brief and End-to-End Pipeline

**Status:** User-confirmed product intent and workflow. This file describes program responsibilities and desired handoffs; it is not a claim that every planned Kyouka capability is already implemented.

## 1. Project identity

Kyouka Asset Explorer is the **datamining and asset-discovery stage** for the Princess Connect! Re:Dive translation workflow.

Its job is to follow game/CDN updates, discover new or changed resources, help the user identify relevant assets, download selected originals, inspect/index them, and expose useful raw or parsed outputs. Kyouka prepares reliable source material for downstream tools; it is not the Story editor, CAT system, translator runtime, or asset-swap deployment tool.

## 2. End-to-end workflow

The intended operational flow is:

1. **The game updates.** The game's CDN manifests/resources may also change. Kyouka must be able to compare the current CDN state against previous known state and identify new, changed, or retired resources.
2. **The user datamines with Kyouka.** The user searches target manifests and data, investigates candidates, reviews bounded target previews, and selects which new/changed assets should be acquired.
3. **Kyouka downloads the selected assets.** The original downloaded file is retained as raw source data. A successful download must remain available even if a parser or converter later fails.
4. **Text resources remain raw by default.** The user may optionally invoke a supported parser to produce readable text and/or JSON. Parsed output is a derivative for inspection and downstream preparation; it must never overwrite or replace the original raw file.
5. **Other resource types may be converted when supported.** Supported audio/video, image, Spine, or Unity extraction/conversion paths can produce derived files. Conversion availability depends on the resource format and installed tools. Preserve the original download and report conversion failures separately.
6. **Story editing is performed with Misora-Editor.** For the current Story workflow, Kyouka's relevant datamining target is the storydata bundle family. The user then opens the acquired Story content in the dedicated Misora-Editor project to inspect/edit Story scripts and produce its supported Story outputs.
7. **Prepared translation assets are integrated into PriconneRe-TL.** The separate translator/runtime project uses BepInEx and XUnity.AutoTranslator. The user's deployment workflow includes an asset-swap plugin in that environment; prepared assets are placed in the appropriate project/game paths and used by that downstream runtime.
8. **The game consumes the deployed translation assets.** The final in-game application/asset-swap stage belongs to the translator/runtime environment, not to Kyouka.

This is a multi-program workflow. A downstream handoff does not make the downstream program's capability a Kyouka capability.

## 3. Responsibility boundaries

### Kyouka Asset Explorer — datamining

Kyouka owns:

- Tracking the active game/CDN TruthVersion and loading relevant manifests.
- Comparing manifest versions and identifying new/changed/retired resources.
- Searching/filtering resource metadata and discovering candidate data relationships.
- Showing an explicit bounded preview before downloads; no implicit full-CDN download.
- Downloading exact selected original files with size/digest validation where available.
- Retaining raw source files unchanged and distinguishing download success from later processing success.
- Inspecting local Unity bundles/objects and supported data formats.
- Indexing results and preserving provenance: TruthVersion/platform, manifest, CDN path, pool token, expected size/content MD5, local hashes, DB table/key/field, Unity object/Path ID/type/field, and evidence level as applicable.
- Providing optional text/JSON parser outputs and supported conversions as separate derived outputs.
- Clearly reporting unsupported formats, parser stage failures, unresolved sources, and candidate-only matches.

Kyouka does **not** own:

- End-to-end CAT/translation generation.
- Editing Story dialogue or general asset content.
- Generic Unity/CDB editing, repacking, or writer functionality.
- Applying translated/replacement assets into the translator project or game.
- Running BepInEx, XUnity.AutoTranslator, or an asset-swap plugin.

### Misora-Editor — Story-only editing

Repository: https://github.com/ImaterialC/Misora-Editor

Misora-Editor is the dedicated Story editor in this workflow. It handles Story script editing for supported Story bundle/script formats. Its editing, serialization, and repacking behavior must not be attributed to Kyouka. Do not assume Misora is a general-purpose editor for all CDN assets or Master DB records.

### PriconneRe-TL — translator/runtime and asset-swap deployment

Repository: https://github.com/ImaterialC/PriconneRe-TL

PriconneRe-TL is the downstream translation/patch project. Its documented runtime stack uses BepInEx and XUnity.AutoTranslator. In the user's workflow, an asset-swap plugin is one of the downstream mechanisms used to apply prepared translation assets. The translator project is where deployment/runtime integration belongs; Kyouka only supplies datamining results and source assets.

### CAT / translation automation

Any CAT or end-to-end translation automation is a separate downstream responsibility. Kyouka must not become a CAT application or claim to translate the content itself. The handoff should make source data and provenance available to the external translation workflow.

## 4. Kyouka output contract

For each selected target, Kyouka should make the following distinctions visible:

| Output | Meaning | Requirement |
| :--- | :--- | :--- |
| Raw download | Exact original CDN file bytes | Preserve unchanged; record manifest identity and integrity metadata |
| Parsed text | Readable text extracted from a supported source | Optional; clearly label parser/version and extraction status |
| Parsed JSON | Structured representation from a supported parser | Optional; preserve source references and stable identifiers |
| Converted resource | Derived media/asset representation created by a supported converter | Optional; retain raw source and report converter/tool version |
| Evidence/provenance | Why the target was selected and where it came from | Keep candidate, acquired, inspected, and verified states distinct |

A filename or numeric ID match is a **candidate**, not proof of semantic ownership. A failed parser/converter must not delete or invalidate a successfully acquired raw file. Where a parser cannot safely decode a resource, Kyouka should preserve the raw file and report the unsupported/failed stage rather than invent output.

## 5. Current Story-specific boundary

The current Story datamining path focuses on storydata resources. Kyouka's task is to locate, acquire, inspect, and expose the Story data it can currently support. Misora-Editor performs the subsequent Story editing. Other content families (Homescreen, Guildhouse, Skills, Monsters, voice, icons, and other bundles) may have different sources and readiness levels; their relationships must be established independently rather than assumed from an ID or filename.

## 6. Product success criteria

Kyouka is successful when, after a game/CDN update, the user can:

- Identify what changed and narrow the new/changed resource set.
- Understand which resources are relevant, why they are candidates, and what evidence supports each match.
- Preview the exact download set and acquire only selected files.
- Keep originals intact while optionally obtaining useful text/JSON parser outputs or supported conversions.
- Inspect and index acquired data with reproducible parser/provenance reports.
- Hand Story data to Misora-Editor and other suitable source data to the downstream translation workflow without confusing program responsibilities.
- Retrieve the raw resource and its identity later, including after a parser/converter failure.

A successful Kyouka task ends at a well-documented datamining handoff. It does not require Kyouka to translate, edit, apply, or launch the game.

## 7. Repository boundaries

- Kyouka Asset Explorer: datamining, resource discovery/acquisition, inspection, indexing, extraction, and evidence.
- Misora-Editor: dedicated Story editing.
- PriconneRe-TL: downstream translation/patch runtime and asset-swap deployment.
- CAT/translation automation: separate external processing where used.

These repositories are complementary stages, not interchangeable implementations. Keep interfaces and handoff contracts explicit and independently verified.
