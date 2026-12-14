# Unity Inspection and Extraction Pipeline

## Content-aware Unity inspection and extraction

### Unity object inspection

**src/asset_bundle.py** uses UnityPy.load on a local bundle. `inspect_bundle_details` collects supported serialized object metadata and content summaries. Supported categories include TextAsset, Texture2D, Sprite, MonoBehaviour, and ScriptableObject. The inventory stores metadata and Japanese text fields, not raw object payloads.

Ordinary extraction (`AssetBundle._read`) and metadata inspection reject bundles above 100,000 serialized objects before building an unbounded wrapper/record list. Metadata inspection also caps 100,000 Japanese fields, 64 MiB of raw TextAsset payloads, and 64 MiB of extracted Japanese UTF-8 text per bundle. Content/inventory inspection is limited to two concurrent workers; each result is indexed immediately and released. Over-budget scans fail visibly without persisting partial results. These are application-layer limits; UnityPy's initial bundle load and individual TypeTree materialization remain outside a hard process-RSS ceiling.

Bundle profiles are implemented in **src/bundle_content_index.py** (`INDEX_FORMAT_VERSION = 4`). Current source defines selectable profiles for all supported content, text/story, storydata, text assets, image assets, and Spine-related content (`Spine (.cysp/.skel)`). `classify_text_asset_name()` uses strict suffix matching (`.cysp`, `.skel`, `.skel.bytes`) evaluated before the `storydata` bundle fallback, while keeping `.atlas`/`.atlas.txt` classified as text. Consult `BundleContentProfile.choices()` and `label()` for exact current labels. Unknown/unreadable bundles must be handled conservatively; do not classify an unreadable script as empty or as confirmed text-free.

### Unity TypeTree and TextAsset parsing

**src/unity_text.py** provides:
- `extract_japanese_text_fields` — bounded recursive scan of readable mappings/sequences;
- `decode_text_asset_payload` — strict UTF-8 / UTF-8 BOM decode; no speculative encoding guess;
- `extract_text_asset_fields` — JSON payload flattening into individual field paths, including escaped Unicode;
- `has_game_specific_typetree` — distinguishes custom game TypeTree nodes from a generic MonoBehaviour header;
- `read_monoscript_metadata` — reads available script class, namespace, and assembly metadata.

Default extraction limits:
- maximum nesting depth: 12;
- maximum visited nodes: 20,000;
- maximum extracted fields: 200;
- maximum text length: 20,000 characters.

A JSON TextAsset is flattened into paths such as `m_Data.labels[0].text`. A non-JSON UTF-8 TextAsset remains one source field. A TypeTree may be missing or generic; the script object is explicitly kept unparsed instead of being marked as successfully parsed.

### Binary Story TextAsset inventory parsing

During local AssetBundle inspection, TextAssets classified as Story data are passed through the existing `deserialize_story_raw()` command decoder. The decoded command IDs and raw string arguments are traversed with `extract_japanese_text_fields()`; this path intentionally avoids display cleanup (`{0}` replacement, escaped newline/quote normalization) so the inventory retains the source argument text for exact cross-reference.

The inventory records parser identity `story_deserializer_raw_v1`, parse status (`parsed`, `no_commands`, or `failed`), and a bounded error message. Parsed Japanese-bearing arguments are stored as field paths such as `story.commands[0].arguments[1]`. A malformed payload is reported on its object record without aborting the rest of the bundle inspection or changing the raw bundle bytes. Story ID object-token matches can return the parsed fields and parser result to the DB↔Unity report.

UnityPy's `TextAsset.m_Script` is exposed as `str`; its `read_aligned_string()` decodes using UTF-8 with `surrogateescape`. The inspection path therefore re-encodes string payloads with the same `surrogateescape` handler before binary Story parsing. This preserves undecodable source bytes exactly; `errors="replace"` would corrupt binary command data and can miscount the original byte budget. Plain bytes and memoryviews continue to pass through unchanged. The selected raw bundle is never modified.

Independent real-sample validation (2026-12-04) located the expected Story TextAsset and decoded command streams from three user-supplied raw bundles: 1001012 (2,156 non-empty commands), 1209003 (2,243), and 5222005 (1,411). Their initial TITLE/SITUATION values matched the corresponding `story_detail` or `seven_story_data` Master DB fields. The 1001012 and 1209003 local bytes also matched exact size and field-2 MD5 rows in a pinned Story manifest snapshot. The full in-application UnityPy inspection path was not executable in that research environment; candidate 1.0.70 adds a regression for UnityPy's actual `str`/`surrogateescape` return contract.

This is an inspection/indexing path, not the Story editing/export workflow. The existing `BundleFile` Story extraction remains separate. Sample-level matches establish ownership for those exact records only; do not generalize them to every Story ID, command layout, or TruthVersion.

### Spine

Spine support is not equivalent to parsing all Unity scripts. CYSP assets and dependencies are handled by **src/cysp2skel.py** and the Spine workflow in `src/dataminer.py` and `src/gui.py`. A `.skel` builder depends on actual CYSP resources and Master DB Unit/prefab mappings. Do not infer skeleton membership from filename alone.

---

## Story, Spine, glossary, and conversion components

- **src/story_deserializer.py** defines command IDs and decodes the binary story command stream into text-bearing command records. Non-positive lengths act as terminators, while positive declared lengths exceeding remaining bytes raise a contextual `ValueError`; `BundleFile._extract_text()` preserves original TextAsset bytes as a `.raw` recovery file rather than emitting partial Story JSON.
- **src/cysp2skel.py** builds a Spine skeleton buffer/file using CYSP data and Master DB Unit mappings/dependencies. Default-base cache buffers are scoped per `Cysp2Skel` instance; animation counts are bounded to 0–255 without byte-wrapping, malformed/overflowing varints are rejected, and declared animation-table offsets are checked against source file length before seeking.
- **src/glossary.py** explains Cygames asset prefixes/codenames and decodes common Story ID / Unit ID conventions.
- **src/files/bundle_file.py** represents supported objects inside a Unity bundle (`BundleType`: `Texture2D`, `Sprite`, `TextAsset`) and handles story/TextAsset/image extraction. Payload reads are deferred until extraction (`peek_name()` and container metadata handle naming/path resolution, Skip avoids full reads, unreadable selected objects skip before creating output directories, and image suffixes enforce the canonical `.png`/`.webp`/`.jpg` allowlist). `.skel.bytes` strips trailing `.bytes`; `.skel`-named payloads apply a bounded `<=64`-byte binary/JSON header sniff (`sniff_skel_payload_extension` -> `.skel` / `.json` / `.txt` with warning) without mutating `m_Script` bytes, and honor transitional union gating (`convert_spine or convert_text`).
- **src/monobehaviour_extractors.py** provides decoupled, bounded, fail-safe structured exporters invoked from `AssetBundle.extract_matching()` without adding `MonoBehaviour` to `BundleType` or `BundleFile`:
  - **NGUI `UIAtlas` (`<AtlasName>.atlas.json`, Schema v1):** Detects `MonoBehaviour` with `script_name == "UIAtlas"` and readable TypeTree containing `mSprites` (`<= 8192` sprites, string fields `<= 512` chars; never dumps `material.instanceID`). Resolves `(texture_name, texture_width, texture_height)` via `material._MainTex` or bundle `Texture2D` match (emitting `null` + bounded warning if unresolved), deduplicates identical atlases per bundle by `(atlas_name.casefold(), canonical_sprite_digest)` (and deterministically disambiguates distinct atlases sharing a name), sorts `sprites[]` by `name`, preserves exact `mSprites` top-left pixel fields, and emits nested Unity bottom-left `derived_uv` (`{u, v, w, h}` or `null`). Gated by `enable_convert and (convert_images or convert_text)` and `ALL`/`IMAGES_ONLY` content profiles. Missing/stripped/unreadable TypeTrees log a bounded warning and never fail raw downloads or `Texture2D` extraction.
  - **`Elements.SubtitleData` (`<m_Name>.subtitle.json`, Schema v1):** Detects `MonoBehaviour` with `script_name == "SubtitleData"` and (`script_namespace == "Elements"` or valid `recordList` `{startTime, endTime, text}` items; capped at `10000` records). Gated by `enable_convert and (convert_storydata or convert_text)` and `ALL`/`TEXT_AND_STORY`/`STORY_ONLY`/`TEXT_ONLY` content profiles.
  - Both exporters route output paths through `src/derivative_layout.py` (honoring `flatten_extracted_output`, `prefix_extracted_filenames`, Windows 260-char safety, atomic temp-file writes, and Skip/Overwrite).
- **src/derivative_layout.py** implements opt-in derivative-only `flatten_extracted_output` and `prefix_extracted_filenames` (`<bundle_stem>__<filename>`), locked deterministic collision disambiguation (`.kyouka_derivative_layout.json`), per-bundle claim batching (`DerivativeLayoutSession` / `batch_derivative_claims` wired through `AssetBundle.extract_matching()` so `.kyouka_derivative_layout.json` is merged and written atomically at most once per bundle under `_layout_transaction_lock`), Windows reserved device/traversal enforcement, and 260-char path ceiling truncation (including temp-file and `.raw` fallback overhead). Raw CDN targets (`.unity3d`, `.awb`, `.usm`, `.cdb`, `.sig`), Skip-mode revalidation, Delta `ManifestTarget.local_path`, and `AssetInventory` raw identities remain canonical.
- **src/files/sound_file.py** and **src/files/movie_file.py** wrap raw audio/video targets and optional conversion. AWB vgmstream subsongs map to distinct WAV outputs (`name.wav`, `name_1.wav`, ...); duplicate destination mappings fail before any rename, and Skip detects later-numbered partial outputs. Active vgmstream/UsmToolkit processes now observe the dataminer cancellation event through the spawned-worker initializer. Cancellation stops the process tree (POSIX process group with graceful/forced termination; Windows taskkill tree); converter output is written into a private per-file staging directory and promoted only on success, so cancelled partial outputs cannot be mistaken for completed files. GUI Close keeps the window alive until the cancelled worker has drained.
- Optional converter binaries are external dependencies and must be detected/configured, not assumed to exist. `RuntimeSettings.resolve_usmtoolkit_adx_vgmstream_path()` and `usmtoolkit_adx_test_exe_path()` check whether `vgmstream/test.exe` exists beside `UsmToolkit.exe` without copying or mutating files inside external tool folders; `MovieFile.convert()` recognizes ADX missing-file failures and reports a concise remediation explaining the `vgmstream-cli.exe` → `vgmstream\test.exe` requirement alongside the underlying error.

### Streaming 3-stage pipeline (`src/dataminer.py`)

`Dataminer._run_pipeline()` overlaps **Stage 1 (Download)**, **Stage 2 (Bundle inspection & inventory)**, and **Stage 3 (Conversion/extraction)** concurrently via a single parent-coordinator `wait(..., timeout=0.1, return_when=FIRST_COMPLETED)` loop over bounded in-flight futures and bounded staging queues:

- **Per-bundle lifecycle & parent-only DB commits:** Downloaded/skipped `AssetBundle` targets requiring `BundleContentIndex` (`content_profile != "all"`) or `AssetInventory` (`index_asset_inventory=True`) enter Stage 2 (`<= MAX_BUNDLE_INSPECTION_WORKERS = 2` workers). The parent coordinator re-verifies `_local_file_integrity` before and after worker inspection, commits `AssetInventory.index_bundle(..., expected_local_sha256=...)` and `BundleContentIndex.store(...)` strictly on the parent thread/process, releases `object_records` immediately (`del object_records`), and enforces the `content_profile` retention decision (digest-verified removal of newly downloaded non-matching bundles) **before** scheduling Stage 3 conversion.
- **Direct media & CDB routing:** Verified `sound`/`movie` targets flow directly from Stage 1 into Stage 3 (`<= MAX_CONVERSION_WORKERS = 8` / `available_cpu_count()`). Raw `cdb` targets bypass Stage 2/3 completely; Stage A provenance (`write_cdb_provenance_report`) writes once after downloads finish, and post-download C1/C2 runs once after `_run_pipeline()` returns.
- **Backpressure, cancellation & crash resilience:** Stage 1/2 submissions pause when downstream `inspect_queue` / `convert_queue` reach their `max(4, workers * 2)` bounds, without blocking on `queue.put()` or `Future.result()`. Cooperative cancellation (`cancel_event` + `RobustDownloader.cancel()` + shared process cancel event) drains active pools, terminates external converter trees (`src/process_control.py`), and flushes `failed_tasks.json` incrementally and in `finally`. `BrokenProcessPool` crashes in Stage 2 or Stage 3 mark affected/remaining conversion tasks as failed (or preserve unindexed raw bundles), unblock producers, and keep valid raw files byte-intact. `Config.disable_multiprocessing` runs Stage 2/3 in single-worker threads without spawning child processes.

---

## Parser Validation Lab API and stage specification

### Purpose and current boundary

`src/parser_lab.py` provides a bounded, read-only diagnostic for one local sample. The initial implementation is exposed through `src/cli.py` and is intended to answer: what exact bytes were inspected, what integrity reference (if any) was checked, how far did UnityPy or the Coneshell V3 reader get, and which was the first failed or blocked stage?

It is a diagnostic harness, **not a writer or repacker**. It does not download, modify, convert, or rebuild the selected sample. For `.cdb` inputs, it reads the 4-byte magic header without calling `UnityPy`: Coneshell V3 (`0x03007ADA` / `DA 7A 00 03`) dispatches to `src/coneshell_v3.py`, while `0004.cdb` (`76 4E 6F B8`), V2 (`0x02007ADA`), other non-V3 `.cdb` files, and detached `.sig` companions are explicitly reported as `unsupported` (exit code `3`).

### Public API and command line

- `ParserLabReport` — structured sample identity, runtime/parser versions, stage outcomes, object counts, bounded Japanese-text sample list, and bounded Story TextAsset payload/command diagnostics, including capped per-numeric-command-ID counts and a truncation indicator.
- `ParserLabStage` — one named stage with status `passed | partial | failed | skipped | unsupported`, a concise explanation, bounded metrics, and bounded error excerpts.
- `run_parser_lab(path, expected_size=None, expected_md5="", expected_sha256="", expected_output_sha256="", max_objects=100000, max_text_samples=20, certificate_path=None, tally_path=None, skip_signature=False, output_sqlite_path=None, overwrite=False)` — performs the diagnostic (UnityPy for `.unity3d`/`.asset`, or `src/coneshell_v3.py` for V3 `.cdb`) and returns a report.
- `save_parser_lab_report(report, destination)` — writes JSON to a temporary sibling and atomically replaces the report destination; it refuses to overwrite the sample input.
- `format_parser_lab_summary(report)` — produces the concise terminal view.

CLI examples:

```bash
python kyouka_asset_explorer.py --validate-sample path/to/sample.unity3d
python kyouka_asset_explorer.py --inspect-cdb path/to/masterdata_master_0003.cdb --cdb-cert cert.bin --cdb-output decoded.sqlite --expected-size N --expected-md5 HEX --expected-sha256 HEX
python kyouka_asset_explorer.py --validate-sample path/to/sample.unity3d --expected-size 123456 --expected-md5 0123456789abcdef0123456789abcdef --report-json reports/sample.json
python kyouka_asset_explorer.py --validate-sample path/to/sample.unity3d --max-objects 50000 --max-text-samples 10
```

`--expected-md5` expects the full manifest content MD5 (field 2), not the CDN pool token (field 3). Supplying the 16-character pool token is rejected as an invalid expected digest.

### Stage model

1. `input_read` — verify the file exists and is readable; stream byte size, MD5, and SHA-256.
2. `manifest_integrity` — optionally compare expected byte size and full content MD5 before calling any parser.
3. `format_dispatch` — extension selects the UnityPy diagnostic path for `.unity3d`/`.asset`, dispatches Coneshell V3 `.cdb` (`0x03007ADA`) to `src/coneshell_v3.py` without touching `UnityPy`, or explicitly reports `0004.cdb`/V2/`.sig`/unknown formats as `unsupported`.
4. `unitypy_load` — call the existing lazy UnityPy loader and open the file. UnityPy performs container/block processing behind its public API; this implementation does not claim separate visibility into every compressed block.
5. `serialized_file_open` — record whether UnityPy exposes a non-empty SerializedFile inventory.
6. `object_enumeration` — enumerate up to the configured object ceiling and record object-type counts.
7. `object_payload_read` — read TextAsset, MonoBehaviour, and ScriptableObject payloads; count failures and mark missing game-specific TypeTrees as partial evidence.
8. `text_decode_extraction` — decode supported non-Story UTF-8 TextAsset data and extract bounded Japanese-bearing field samples.
9. `story_command_decode` — for TextAssets whose internal name begins `storydata_`, restore UnityPy string payloads to original bytes with UTF-8/`surrogateescape`, call the existing `deserialize_story_raw()`, and report bounded per-TextAsset Path ID/name/payload byte count/command count/Japanese-bearing command count/parser status. The JSON report also records up to 256 distinct numeric command IDs with names/counts, preserves unknown 16-bit IDs as `UNKNOWN_<id>`, and flags when the ID-count map is truncated. Aggregate Story payload decoding is capped at 64 MiB, matching the normal Unity inventory path. Before a full TextAsset read, if its serialized object size exceeds the remaining Story budget, Parser Lab uses UnityPy `peek_name()` and treats that serialized size as a conservative upper bound: an oversized Story asset is recorded as `skipped_limit` without materializing `m_Script`. After the cap is reached, later TextAssets are name-peeked and matching Story assets are likewise skipped without full reads. The object-payload-read stage is marked partial whenever the budget is exhausted or a potentially oversized TextAsset cannot be safely classified. If name peeking fails or is unavailable, the potentially oversized object is conservatively skipped and a bounded read failure is recorded; the Story stage is marked partial even if no Story object could be positively identified. This is the existing Story decoder surfaced as a diagnostic stage; it is not a new Story format parser.

A status of `skipped` means the stage was deliberately not applicable (for example, no TextAsset/script payload exists in an image-only bundle). A status of `partial` means some meaningful work completed but a known gap remains. Unsupported CDB is not a parser failure and must not be described as decryption failure.

### Resource and report limits

- Default object enumeration ceiling: 100,000. Hard ceiling: 1,000,000.
- Default text samples in JSON: 20. Hard ceiling: 100. Full TextAsset payloads are not written to reports.
- Individual error messages are bounded; the report keeps at most 50 error excerpts per stage while preserving total failure counts.
- UnityPy object graph references are released after inspection; the input file remains unchanged.
- Story command summaries retain only bounded per-TextAsset metadata; raw Story payloads and complete command arguments are not written to the report. Aggregate decoded Story payload bytes are capped at 64 MiB. When a UnityPy string exceeds the remaining budget, it is encoded only in bounded chunks and stopped early; its report row uses `payload_bytes: -1` because the complete encoded size was deliberately not materialized. Before `obj.read()`, the serialized object size is checked against the remaining budget; if it exceeds the remaining budget, `peek_name()` identifies Story TextAssets so a single oversized Story object can be skipped before its full `m_Script` is materialized. This is a conservative upper-bound check and may skip an object whose actual script bytes would have fit. After the limit is reached, later Story TextAssets are skipped through `peek_name()` before `obj.read()`. An unavailable/failed name peek on a potentially oversized object causes a conservative skip and a recorded read failure. Image objects are counted but Texture2D/Sprite pixel payloads are not decoded in this text-focused version.
- Normal sample identity includes exact path, file name, byte count, MD5, SHA-256, UTC inspection time, OS, Python version, application version, and UnityPy version when loaded.
