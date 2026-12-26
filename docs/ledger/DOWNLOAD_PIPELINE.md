# CDN Manifest and Download Pipeline

## Download and manifest pipeline

### Manifest types

The CDN has separate manifest roots for:
- AssetBundles (.unity3d).
- Sound assets (.awb).
- Movie/cutscene assets (.usm).
- Opaque Master Data CDB and detached signature-companion resources (raw acquisition only).

Manifest classes:
- **src/manifests/abstract_manifest.py** — generic manifest lifecycle, shared `parse_manifest_row()` validation, and downloader binding.
- **src/manifests/asset_manifest.py** — asset manifest wrapper; the top-level `manifest_assetmanifest` index parser validates row width, non-empty path, and non-negative integer size, logging and skipping malformed rows individually so later valid rows remain available.
- **src/manifests/manifest.py** — AssetBundle entries plus explicit opaque CDB raw-target classification.
- **src/files/cdb_file.py** — manifest-backed .cdb / .cdb.sig raw targets; never a Unity AssetBundle.
- **src/manifests/sound_manifest.py** — audio targets.
- **src/manifests/movie_manifest.py** — video targets.

Each target should retain its original manifest-relative path, original filename, **content MD5**, **CDN pool path token**, expected size, kind, and active TruthVersion where available. These hash-like values must not be conflated.

For JP AssetBundle manifest rows in the currently inspected five/six-column format:
- Field 2 (`content_md5` in the current `src/manifests/manifest.py`) is the full 32-hex content MD5.
- Field 3 (`pool_token` in the current `src/manifests/manifest.py`) is the CDN pool path token used in `/pool/AssetBundles/{token[:2]}/{token}`; this is not the full content MD5.
- The independent `esterTion/unity-texture-toolkit` updater verifies both expected byte size and field-2 MD5 after fetching via field 3.

**Current implementation:** `src/manifests/manifest.py` retains field 2 as `AssetBundle.content_md5` and field 3 as `AssetBundle.hash`. `AssetBundle.hash` remains the CDN pool URL token. `AbstractManifestFile.download()` passes the optional `content_md5` to `RobustDownloader`; the downloader validates exact size and a streaming MD5 before atomically replacing the destination. Normal `DownloadMode.SKIP` hashes an existing same-size file when a content MD5 is available. When neither a positive expected size nor a content MD5 is available (the current sound/movie manifest case), normal `SKIP` re-downloads rather than accepting an unverifiable non-empty cache. `DownloadMode.SKIP_ANY` intentionally preserves its speed-first contract and accepts any existing non-empty file without validating bytes. Unknown-size media transfers now receive a configurable per-kind absolute byte ceiling (see below); this does not create or imply a byte-level content digest.

**Inventory and content-cache boundary:** `AssetInventory` retains the CDN pool token separately from manifest field-2 MD5 and measured local MD5/SHA-256. The `BundleContentIndex` JSON cache (format v3) keys classifications by pool token + normalized raw path + manifest content MD5; when the manifest MD5 is absent, it requires the exact local SHA-256 instead. Pool token and expected size alone are never sufficient cache identity. Format-v2 entries are intentionally invalidated and rebuilt once because they lack a trustworthy freshness digest. Cache persistence is serialized with a persistent cross-process lock; each writer merges only its pending keys into the latest on-disk snapshot and uses a unique same-directory temporary file before atomic replacement, preventing concurrent instances from overwriting one another's entries. Before inspecting a local bundle, Kyouka streams and verifies its expected size/manifest MD5 (or obtains its local SHA-256); it verifies the same bytes again after inspection before updating the profile cache. A refreshed Unity text scan replaces an older classification. If the bytes cannot be verified or change during inspection, no new profile is promoted and the raw bundle is retained.

A bundle downloaded in normal Skip mode with a valid manifest MD5 can be reported as size-and-MD5 verified. A file deliberately accepted under Skip Any must not be described as integrity-verified. For research samples, keep the manifest snapshot and independently recorded file identity alongside the verification result.

### Filters: do not conflate their scope

| Filter | Asset manifest | Sound/movie manifest |
| :--- | :--- | :--- |
| CDN Path | Selects original manifest CDN root (`a/`, `v/`, `b/`, `s/`, `v/|b/|s/`, `m/`, or `*`). | Same original-path root filter. |
| Manifest Filter | Selects manifest indexes. | Selects sound/movie manifest indexes. |
| AssetBundle Filter | Chooses .unity3d files before download. | Not applicable. |
| File Filter | Chooses Unity objects inside downloaded bundles; does not reduce bundle network downloads. | Chooses .awb/.usm filenames before download. |
| Except | Excludes downloadable filenames containing listed terms. | Same exclusion concept. |

**src/files/file_container.py** provides literal/regex filter compilation and filename exclusion parsing.

### Preset resolution

**src/cli.py** owns preset definitions. **src/preset_resolver.py** validates preset patterns against the active TruthVersion and actual target entries. It returns exact manifest-name filters only where at least one matching downloadable file exists. A missing match should leave current filters unchanged and explain whether the manifest pattern or target pattern failed.

Presets are discovery shortcuts, not guaranteed CDN names.

### Master Data CDB raw acquisition (Stage A)

The Master Data quick preset discovers the relevant asset manifest from the current manifest index and matches only basenames shaped like masterdata_master_*.cdb or the corresponding .cdb.sig companion. The preset resolver inspects real entries and emits exact manifest-name filters only for manifests with at least one matching CdbFile; a guessed or stale manifest name is never accepted as proof. A zero-target result is an explicit no-match, not a successful empty download.

Manifest._read() creates CdbFile for these exact CDB name families and retains all raw CDN identity fields: original path, live manifest name, TruthVersion, field-2 content MD5, field-3 pool token, and positive declared size. CdbFile uses AbstractManifestFile and the same asset-pool downloader contract, but is distinct from AssetBundle; it is not routed through UnityPy, content-profile inspection, extraction, or conversion. The bounded Preview workflow lists CDB and companion targets before acquisition.

CDB downloads always enforce a positive exact manifest size and field-2 content MD5. Normal Skip validates cached bytes; CDB deliberately overrides global Skip Any to normal Skip so this high-priority research data cannot bypass cached-file verification. A deterministic declared-size or MD5 mismatch raises a non-retryable integrity error, removes the temporary part file, and never replaces an existing destination. Other network/transient transport failures retain the ordinary downloader's bounded retry behavior. Output paths pass through path_safety.resolve_output_path().

After each CDB acquisition batch, an atomic JSON report under reports/cdb-acquisition/ records active TruthVersion/platform/CDN host/application version and per-target manifest name, original raw CDN path, pool token, expected size/content MD5, actual local size/MD5/SHA-256, retrieval UTC, status, and any integrity error. The report hashes local bytes again; it does not infer decryption, database validity, or the meaning of the .sig extension. Raw CDB bytes remain unchanged.

Parser Validation Lab continues to mark both .cdb and .sig as explicitly unsupported; Stage A adds no reader or parser. Read-only decryption/SQLite verification is a separately gated future milestone. Rebuild/re-encrypt/signature generation belongs to a downstream CDB CAT/editor, never this application.


### Local naming convention

The actual CDN filename prefix remains part of the basename. Example:

- CDN raw path: a/storydata_0000011.unity3d
- Local category path: a/storydata/assetbundle/storydata_0000011.unity3d

Keep these concepts separate:
- original CDN filename;
- manifest-relative CDN path;
- local path.

Do not strip the prefix from the stored basename. Older files using historical naming may remain on disk; new logic should not silently rename or delete them.

### Output path containment

**src/path_safety.py** validates every component of untrusted manifest-backed output paths and Unity container-derived extraction paths before resolving them beneath the configured output root:
- rejects parent traversal (`..`), absolute POSIX paths, Windows drive-qualified and UNC paths, and symlink escapes;
- rejects Windows reserved device names (`CON`, `PRN`, `AUX`, `NUL`, `CONIN$`, `CONOUT$`, `COM1`–`COM9`, `LPT1`–`LPT9`, and superscript variants), including when paired with extensions or used as directory components;
- rejects trailing ASCII spaces/periods, Win32-invalid punctuation/control characters, and Alternate Data Stream (`:`) syntax;
- validates Unity no-container internal fallback filenames in `src/files/bundle_file.py` while preserving the established parent directory and explicit user-selected `from_local()` inputs.

### Unknown-size media transfer ceiling

Sound and movie manifest rows with no positive declared size have no content MD5: the manifest hash is a CDN pool-path token, not a digest of downloaded bytes. Normal `SKIP` therefore re-downloads an unverifiable cached file (PR #89), and new transfers are now bounded separately by media kind (PR #95):

| Media kind | Default ceiling | Largest observed file in the public reference snapshot |
| :--- | ---: | ---: |
| Sound (.acb/.awb) | **512 MiB** | 45,489,318 bytes — `b/bgm_EX.awb` |
| Movie (.usm) | **2 GiB** | 480,564,768 bytes — `m/t/story_221800302.usm` |

The reference sample is the public repository [ImaterialC/PriconneAssetExtractor](https://github.com/ImaterialC/PriconneAssetExtractor) at commit [`122eda14a390d1f7b911c2c408dd71df7ac2d64f`](https://github.com/ImaterialC/PriconneAssetExtractor/commit/122eda14a390d1f7b911c2c408dd71df7ac2d64f), committed 2026-11-30 20:11 UTC. Its checked-in [soundmanifest](https://github.com/ImaterialC/PriconneAssetExtractor/blob/122eda14a390d1f7b911c2c408dd71df7ac2d64f/manifest/soundmanifest) has 30,866 rows (maximum 45,489,318 bytes); its [movie2manifest](https://github.com/ImaterialC/PriconneAssetExtractor/blob/122eda14a390d1f7b911c2c408dd71df7ac2d64f/manifest/movie2manifest) has 3,870 rows (maximum 480,564,768 bytes). The default ceilings provide approximately 11.8× and 4.47× headroom over those observed maxima.

**This is a historical public manifest sample, not a guarantee of the maximum size in the live CDN or every later TruthVersion.** The defaults are intentionally generous and adjustable. In `kyouka_config.json`, advanced users may set `max_unknown_size_sound_bytes` and `max_unknown_size_movie_bytes`; each positive value is clamped to a hard configuration maximum of 16 GiB. Missing, zero, negative, or malformed values fall back to the defaults.

The limit applies only when the target is a SoundFile/MovieFile and its manifest size is not positive. Positive manifest sizes continue to use exact expected-size verification. The downloader rejects an oversized `Content-Length` before reading the body and checks every streamed chunk as a second line of defense if the header is absent, inaccurate, or omitted. A limit error is non-retryable, the temporary `.part` file is removed, and `os.replace` is never reached, so an existing destination is preserved. `SKIP_ANY` can still intentionally reuse an existing non-empty cache, but it does not bypass the ceiling for a new network transfer.

### Robust downloader guarantees

**src/downloader.py** provides:
- thread-local `requests.Session` instances;
- one explicit, bounded retry loop with exponential backoff and cancellation checks; adapter-level retries are disabled to avoid multiplying attempts;
- exclusive per-download temporary files created with `tempfile.mkstemp()` in the destination directory, keeping final replacement on the same filesystem and preventing cross-process filename collisions;
- cleanup of temporary files on success, retry, cancellation, permanent HTTP failure, and exceptional exit paths;
- bounded in-flight scheduling (at most twice the configured worker count in pending futures);
- connect/read timeouts and streaming transfer;
- expected-size validation when manifest size is available, aborting immediately before writing a chunk that would exceed a positive declared size;
- optional streaming content-MD5 validation before atomic replacement;
- normal Skip cache validation against expected size and expected MD5 when supplied;
- Skip Any as an explicit integrity bypass for existing non-empty files;
- separate treatment of transient HTTP statuses (408, 425, 429), permanent HTTP 4xx responses, network failures, integrity/truncation failures, and server-side errors;
- atomic `os.replace()` only after a successful transfer;
- skip, skip-any, and redownload policies.

A partial transfer is never promoted to the final destination. Manifest size/MD5 mismatches are non-retryable integrity failures. The CDN pool token and the full manifest content MD5 remain separate values.

### Download accounting and raw retention (1.0.116)

`DatamineSummary.downloaded_bytes` sums destination sizes observed by `_handle_download_result()` for downloaded targets before inspection or conversion. A failed stat increments unmeasured_downloads and marks Total Size incomplete in the completion dialog. Concurrent external writers can change a destination before measurement. Skips, partial transfers and local conversion contribute zero. Retry and Delta summary merges sum the same field. Deletion never reduces it.

The standard GUI Filter path can pass `delete_raw_after_convert=True` to `datamine()` for one run. The keyword defaults to false. Exact Queue, Delta, CDB, offline conversion, retries and CLI do not grant permission. The separate bundle content-profile exclusion policy is unchanged.

- `RawCleanup` records identity and digest for fresh eligible downloads. Writers record installed derivative paths and file metadata only during tracked conversions. Missing evidence, a zero result, changed files, links, collisions and active retry dependencies prevent removal. Tracking is bounded to 256 outputs per item and 8,192 targets or outputs per run. Exceeding the item limit keeps that input. Exceeding a run limit skips cleanup.
- Worker, inspection, inventory, index or download errors and accepted cancellation veto cleanup. The parent waits for worker shutdown and the failed-task flush. Raw SHA-256 verification runs outside the failed-task locks. Before unlinking, the parent reloads retry dependencies under both queue locks, rechecks file metadata and commits through `RunCancellation`. Close waits if cleanup already committed. A locked file logs a warning without changing conversion success. External writers can still change files between verification and unlink.
- Unreadable selected objects invalidate that conversion’s output evidence without changing skip counts. Malformed retry identities, worker shutdown failures and callers without a RunCancellation gate prevent deletion.

### Dataminer preparation modules

`src/failed_task_store.py` owns failed-record identity, validation, atomic queue merging and cross-process locking. `src/local_convert_planner.py` discovers supported local assets and prepares conversion jobs and telemetry using the selected filter, literal mode, content profile and per-type settings. `src/retry_planner.py` groups retries by scope, validates CDN targets and prepares download, conversion and telemetry plans. Download and conversion retry pairing includes the bundle digest, manifest and TruthVersion. A cached bundle with a recorded MD5 must match it before local conversion. Invalid CDB retry records with a non-positive size are rejected. Dataminer retains worker dispatch and outcome handling.

### Dataminer workers and stage pools

`src/dataminer_workers.py` owns the top-level inspection and conversion workers, process and thread cancellation plumbing, and worker-count policies. `_iter_worker_results` bounds in-flight work and propagates cancellation and worker errors. `_StreamingStagePool` owns lazy pool creation, cancellation signaling and shutdown. Its thread fallback serializes UnityPy access for inspection and asset-bundle conversion while allowing other conversions to proceed independently. Dataminer retains dispatch, outcome handling and teardown when setup fails partway.

### Persistent failed-task queue

`failed_tasks.json` is a retry queue, not a report for only the most recent run.

- Entries distinguish `source` (CDN/local) and `failure_stage` (download/conversion).
- The task identity preserves kind, path/hash, stage, File Filter, literal mode, content profile, and (for AssetBundles) `content_md5`, `manifest_name`, and `truth_version`. Retry grouping must preserve those options; never silently broaden a failed filtered extraction.
- Malformed JSON, non-list roots, non-object entries, and invalid `size` fields raise a recovery error without overwriting the original queue file.
- A new unrelated run must not erase existing failures. An item is removed only when the same source/stage/scope has demonstrably succeeded or the user explicitly clears the list.
- Enabled audio/video conversion with a missing converter, a failing process, or a successful exit that produced no non-empty output is a conversion failure. The raw source remains available.
- Conversion disabled by the user, existing output selected by skip policy, and deliberately unsupported types are not download failures.
- The GUI Failed tab displays source and failed stage separately. Retry Failed covers both CDN and local conversion sources.
- Live and final GUI activity counters report failed downloads and failed conversions separately; the final warning status considers both.
- Queue updates are atomic and preserve unprocessed entries when a run is cancelled.
- Queue mutations are serialized across independent application processes by a persistent per-queue OS lock file (`msvcrt.locking` on Windows, `fcntl.flock` on POSIX), in addition to the in-process RLock. The lock covers the complete read/merge/replace/delete transaction. Writes use unique sibling staging files. Read-only loads rely on atomic replacement and do not take the process lock.

