# Independent Bug & Security Audit — 2026-12-03

## Audit identity and baseline

- Repository: [ImaterialC/Kyouka-Asset-Explorer-Beta](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta)
- Requested source baseline: **20359c6f6011480fbd0b380a764c10cd72c5f7b5** — main, application **1.0.45**.
- Live PR base at branch creation: **b6fe5f4340bb5557fd1a1c745e31fe543807be31** — application **1.0.46**.
- The live-main advance is the merge of the preceding source-audit report (PR #79). A compare of the two commits shows documentation and version metadata only; no application source changed. Findings below are pinned to the requested 1.0.45 source baseline and remain applicable to the live PR base.
- Review mode: read-only source and test inspection. No runtime fixes or application code changes are included.

## Executive summary

Seven additional findings are recorded. They are intentionally separate from the three findings in the preceding report, now merged as PR #79.

| ID | Severity | Classification | Summary |
|---|---|---|---|
| KSA-01 | S2 | VERIFIED BY SOURCE | CLI returns exit code 0 when conversion failed or a run was cancelled |
| KSA-02 | S2 | VERIFIED BY SOURCE | Zero-size media manifest entries bypass normal cache integrity checks and have no download byte ceiling |
| KSA-03 | S3 | VERIFIED BY SOURCE | AWB output glob patterns interpret literal square brackets as wildcard syntax |
| KSA-04 | S2 | VERIFIED BY SOURCE | Cancellation cannot interrupt an already-running converter subprocess |
| KSA-05 | S2 | STRONG HYPOTHESIS | Separate app processes can overwrite each other's failed-task queue updates |
| KSA-06 | S2 | STRONG HYPOTHESIS | Asset-inventory v3-to-v4 migration loads all legacy object/text rows into memory at once |
| KSA-07 | S3 | NEEDS REPRODUCTION | Normal Unity bundle traversal has no explicit object or aggregate text-memory ceiling |

**Severity distribution:** S0: 0 · S1: 0 · S2: 5 · S3: 2.

No remote-code-execution vulnerability or confirmed path-traversal bypass was identified in this review. The S2/S3 findings concern operational correctness, integrity, concurrency, cancellation, and resource exhaustion under specific inputs or workloads.

## Method and scope

The review read the repository engineering instructions and navigation index first, checked the live branch and PR state, then inspected relevant implementation and test paths. The areas examined included CLI result reporting, media manifest parsing and downloading, converter output discovery, worker cancellation, failed-task persistence, SQLite inventory migration, and Unity bundle traversal. Related coverage in the downloader, manifest-integrity, conversion, GUI, inventory, Delta, and path-safety tests was checked.

This is a focused independent review of the requested risk areas, not a line-by-line proof over every function and GUI callback. Findings are not described as dynamically reproduced unless the report says so.

## Findings

### KSA-01 — S2: CLI reports success after conversion failure or cancellation

**Evidence classification:** VERIFIED BY SOURCE  
**Confidence:** High

**Exact source locations**

- [src/cli.py:772–785](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/cli.py#L772-L785)
- [src/cli.py:906–935](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/cli.py#L906-L935)
- [src/dataminer.py:96–114](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/dataminer.py#L96-L114)

**Affected function and execution path**

src.cli._run_noninteractive() handles both --retry-failed and --manifest. DatamineSummary separately exposes failed_downloads, failed_converts, and cancelled. The CLI currently decides the process exit code using failed_downloads alone in both branches. main() forwards that return value to sys.exit().

**Trigger / reproduction**

1. Run a manifest download with conversion enabled and a valid raw asset.
2. Make the configured audio/video converter unavailable, or have it return a non-zero exit code.
3. The pipeline records failed_converts > 0, while failed_downloads == 0.
4. Run the same scenario through --retry-failed for an existing conversion failure.
5. In either path, the CLI returns exit code 0. The same return logic also ignores summary.cancelled.

This can be demonstrated without a live CDN by passing a synthetic summary with failed_downloads=0, failed_converts=1, or cancelled=True through the corresponding return expression.

**Expected vs actual**

- Expected: any failed conversion or cancelled operation that makes the requested task incomplete should produce a non-zero CLI exit status.
- Actual: both command paths return success whenever failed_downloads == 0, regardless of conversion failures or cancellation.

**Impact and likelihood**

Shell scripts, CI jobs, scheduled downloads, and users relying on process exit status can treat an incomplete conversion run as successful. Likelihood is high whenever conversion is enabled and a converter fails; it is not limited to a specific operating system.

**Existing coverage / gap**

DatamineSummary includes all three status fields, but there is no tests/test_cli_exit_codes.py in the repository and no focused test for CLI exit codes with failed_converts > 0 or cancelled=True. Existing conversion tests verify worker outcomes, not the CLI's final process status.

**Suggested remediation**

Centralize the exit-code decision and return non-zero when failed_downloads > 0, failed_converts > 0, or cancelled is true. Decide explicitly whether inventory/indexing failures should also affect the exit status. Add tests for manifest mode and retry mode covering download failure, conversion failure, cancellation, and complete success.

---

### KSA-02 — S2: Zero-size media entries bypass normal cache integrity checks and have no absolute download ceiling

**Evidence classification:** VERIFIED BY SOURCE  
**Confidence:** High for the observed branch behavior; the frequency of zero-size production media entries is not established.

**Exact source locations**

- [src/manifests/abstract_manifest.py:16–48](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/manifests/abstract_manifest.py#L16-L48)
- [src/manifests/sound_manifest.py:25–48](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/manifests/sound_manifest.py#L25-L48)
- [src/manifests/movie_manifest.py:25–48](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/manifests/movie_manifest.py#L25-L48)
- [src/abc/abstract_manifest_file.py:45–66](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/abc/abstract_manifest_file.py#L45-L66)
- [src/downloader.py:155–180](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/downloader.py#L155-L180)
- [src/downloader.py:213–250](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/downloader.py#L213-L250)

**Affected functions and execution path**

parse_manifest_row() accepts a size of zero. SoundManifest._read() and MovieManifest._read() pass that size into media file objects but do not supply a byte-level content MD5. The media hash is used as a CDN object/pool token, not as a content digest. AbstractManifestFile.download() therefore passes an expected size of zero and an empty expected MD5 to RobustDownloader.download().

In the original audit baseline, normal DownloadMode.SKIP accepted any existing non-empty destination when expected size was not positive and no expected MD5 was available. **Partial mitigation merged in PR #89 (application 1.0.54):** this cache is no longer reused in normal SKIP; it is fetched again because neither size nor digest can establish identity. DownloadMode.SKIP_ANY remains the deliberate opt-in bypass. During a new download, the stream loop still only enforces the expected-size limit when that size is positive; there is no independent absolute byte ceiling for this case, so the resource-boundary half of this finding remains open.

**Trigger / reproduction**

1. Supply a valid-shaped sound or movie manifest row with a size column of 0.
2. Pre-create the corresponding local media file with arbitrary non-empty bytes.
3. Read the manifest and run the target using normal SKIP mode.
4. Before PR #89, should_skip() returned true and reused the unverifiable cache. After PR #89, normal SKIP returns false for this case and fetches the media again; only the explicit SKIP_ANY mode may bypass validation.

For the download-side resource condition, remove the cache and serve a response larger than the intended asset size while the manifest size remains zero. The current stream loop has no maximum total byte check for that transfer.

**Expected vs actual**

- Expected: normal SKIP should not claim integrity when the source has no positive expected size or digest; media downloads should still have an application-level upper bound.
- Actual after PR #89: normal SKIP no longer accepts an unknown-size/no-digest cache and instead re-fetches it. SKIP_ANY can still deliberately accept it. A transfer whose manifest size is zero is still not bounded by an application-level byte ceiling.

**Impact and likelihood**

Normal SKIP no longer silently accepts an unverifiable cached media file after PR #89. The remaining confirmed concern is that a malformed or unexpectedly large response can consume unbounded disk space for a transfer with no positive expected size. The download endpoint is the configured game CDN over HTTPS, so this is not evidence of an arbitrary SSRF or of a malicious remote party being able to choose an arbitrary host. The risk is an integrity/resource-boundary gap. Likelihood depends on whether zero-size media entries or malformed responses occur in practice.

**Existing coverage / gap**

tests/test_manifest_integrity.py now also verifies that a non-empty unknown-size/no-digest cache is re-downloaded in normal SKIP and remains reusable only with explicit SKIP_ANY. It still does not reject zero-size sound/movie manifest entries, and it does not enforce a maximum byte count for unknown-size raw media.

**Suggested remediation**

Do not reject zero-size AWB/USM manifest rows until a real format contract establishes whether zero is valid. The cache-integrity portion is partially mitigated by PR #89: normal SKIP re-downloads when both expected size and content digest are unavailable, while SKIP_ANY remains opt-in. The remaining remediation is an application-level media transfer ceiling, enforced incrementally even when manifest size is zero. Calibrate that ceiling against a representative production media-size sample before choosing defaults; then add tests for oversized streamed responses.

---

### KSA-03 — S3: AWB output glob patterns treat square brackets in filenames as pattern syntax

**Evidence classification:** VERIFIED BY SOURCE  
**Confidence:** High for Python glob semantics; low-to-medium likelihood because it requires a bracketed media basename and a later subsong output.

**Exact source locations**

- [src/files/sound_file.py:90–143](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/files/sound_file.py#L90-L143)
- [src/path_safety.py:8–36](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/path_safety.py#L8-L36)

**Affected function and execution path**

SoundFile.convert() interpolates self.path.stem directly into Path.glob() patterns in _candidate_wave_outputs() and in the post-conversion matched_files search. Square brackets are valid filename characters under the current Windows component validation; they are also valid POSIX filename characters. In a glob expression, however, [1] means a character class, not the literal substring [1].

**Reproduction evidence**

A minimal standard-library reproduction created both voice[1]_2.wav and voice1_2.wav, then evaluated the exact pattern voice[1]_[0-9]*.wav. The glob matched voice1_2.wav and failed to match the literal file voice[1]_2.wav.

The source has explicit fallback checks for the first WAV and _1.wav, so the triggering case is a later subsong (for example _2.wav) or a semicolon-named intermediate output; those later outputs depend on the glob patterns.

**Expected vs actual**

- Expected: output discovery should treat the AWB basename as a literal filename component.
- Actual: glob metacharacters in the basename alter the search pattern. Later tracks may not be detected for skip decisions or may be omitted from the recognized output set.

**Impact and likelihood**

For affected filenames, conversion may run unnecessarily, report an incomplete output set, or leave a later track unrecognized/unrenamed. The issue does not permit path traversal; it is a filename-matching correctness defect. Likelihood is limited to filenames containing glob metacharacters and multi-track AWBs.

**Existing coverage / gap**

tests/test_download_reliability.py covers multiple subsongs, collisions, and later-track skip detection using ordinary alphanumeric filenames. tests/test_path_safety.py confirms Windows-invalid characters are rejected but does not reject square brackets or exercise glob escaping. No test uses a bracketed AWB basename with a third or later subsong.

**Suggested remediation**

Avoid constructing glob patterns from raw filenames, or escape the basename with a helper that follows glob's pattern rules. Prefer directory iteration plus a literal prefix/suffix comparison. Add tests for [, ], and other pattern metacharacters in a basename, including later-track skip and output discovery.

---

### KSA-04 — S2: Cancellation does not interrupt an already-running converter subprocess

**Evidence classification:** VERIFIED BY SOURCE  
**Confidence:** High that active subprocesses are not interrupted by the cancellation event; application shutdown timing was not dynamically measured.

**Exact source locations**

- [src/dataminer.py:337–406](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/dataminer.py#L337-L406)
- [src/files/sound_file.py:120–137](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/files/sound_file.py#L120-L137)
- [src/files/movie_file.py:90–127](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/files/movie_file.py#L90-L127)
- [src/gui.py:7899–7908](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/gui.py#L7899-L7908)

**Affected function and execution path**

_iter_worker_results() checks the cancellation event between submissions and calls future.cancel() on pending futures. A future that is already running cannot be cancelled by that call; the loop continues waiting for pending work to complete, and the ProcessPoolExecutor context manager waits for its workers. Audio/video conversion calls subprocess.run() synchronously with a timeout but does not receive the cancellation event. The GUI close handler sets the event and immediately destroys the root window; it does not join the worker thread or terminate the active converter process.

**Trigger / reproduction**

1. Start a local or CDN conversion with a converter executable that sleeps for longer than a few seconds before writing output.
2. While that converter is running, request Cancel or choose the GUI close option that says to stop the task and exit.
3. The cancellation event is set, but the already-running worker's synchronous subprocess.run() continues until the tool exits or its configured timeout is reached.

**Expected vs actual**

- Expected: cancellation should stop or explicitly drain active work under a documented bounded policy, and the UI should communicate whether a converter is still running.
- Actual: the cancellation event prevents further scheduling but cannot terminate an active converter. The converter may continue up to converter_timeout (default 180 seconds) and may still write output after the user has requested cancellation. The GUI window is destroyed without waiting for or reporting that process.

**Impact and likelihood**

Users can experience a long delay or apparent hang after asking the application to stop, and can observe output files being created after the GUI window has closed. The impact is most visible with slow or stuck third-party tools. This is a cancellation/lifecycle defect, not evidence that the converter can execute arbitrary commands: it is an explicitly configured external executable invoked without a shell.

**Existing coverage / gap**

The GUI tests verify activity/control queue ordering and callback failures. Conversion tests verify process-pool spawning and parallel conversion. There is no regression test that cancels while an external converter is already running, asserts child-process termination or bounded drain behavior, or verifies close-window lifecycle.

**Suggested remediation**

Track active subprocess/process handles and define a cancellation contract. On cancel, stop submitting new work, terminate active converter processes (with a short graceful-termination window and forced kill fallback), wait for process cleanup, and only then declare the task stopped. If the intended policy is to let active conversions finish, keep the window alive and show that the active operation is draining instead of destroying it immediately. Add a deterministic sleeping-converter test on Windows and Ubuntu.

---

### KSA-05 — S2: Concurrent processes can lose failed-task queue updates

**Evidence classification:** STRONG HYPOTHESIS  
**Confidence at original review:** High that the design was not cross-process serialized; exact lost-update timing was not reproduced.

**Status update (PR #90 / candidate 1.0.55):** The read/merge/replace/delete mutation is now serialized with a per-queue OS file lock in addition to the existing in-process RLock. Windows uses `msvcrt.locking`; POSIX uses `fcntl.flock`. Read-only loads retain atomic-snapshot behavior because writers replace the queue atomically. A new spawned-multiprocessing regression starts three independent writers and verifies that all 24 unique records survive.

**Exact source locations**

- [src/dataminer.py:154–168](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/dataminer.py#L154-L168)
- [src/dataminer.py:3069–3103](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/dataminer.py#L3069-L3103)
- Related process-local state-store patterns: [src/preset_store.py:12–16, 126–185](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/preset_store.py#L12-L16) and [src/delta_update.py:19–24, 772–810](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/delta_update.py#L19-L24)

**Affected function and execution path**

Dataminer._save_failed_records() performs a read/merge/write operation on the canonical failed_tasks.json. _FAILED_TASKS_LOCK is a threading.RLock, which serializes threads in one process but does not coordinate separate GUI/CLI processes. Each process can therefore read the same old list and independently write a different merged list. The temporary filename uses the process-local thread identifier and is not a cross-process lock or transaction.

**Trigger / reproduction**

Run two independent Kyouka processes that share the same application root and therefore the same failed_tasks.json. Arrange for both to read an initial queue before either writes, then have each save a distinct failure record. Each process can write a complete list based on the same stale initial snapshot; whichever replacement happens last can overwrite the other process's new record.

**Expected vs actual**

- Expected: all independent failed-task records remain in the shared queue, or a second process is explicitly prevented from mutating it.
- Actual: the read/merge/write sequence has no cross-process serialization; concurrent updates can overwrite one another.

**Impact and likelihood**

A failure record can disappear, leaving a raw download or conversion failure without its retry entry. The risk is relevant when a user runs GUI and CLI concurrently, launches multiple application instances, or schedules overlapping jobs against the same installation. The same process-local locking pattern is present in other JSON state stores, but this finding is scoped to the failed-task queue because losing retry records has the clearest user impact.

**Existing coverage / gap**

tests/test_download_reliability.py verifies sequential merge/removal behavior and now also starts three spawned processes that repeatedly write distinct records to one shared queue; all 24 records must survive. This directly exercises cross-process transaction serialization on Windows and Ubuntu.

**Suggested remediation**

Implemented in PR #90: a per-queue OS file lock now wraps the full read/merge/atomic-replace/delete transaction, while the existing RLock continues to serialize threads inside one process. The multiprocessing regression verifies all records from concurrent writers survive. The queue remains JSON; a SQLite migration is not needed for this focused fix.

---

### KSA-06 — S2: Asset-inventory schema migration materializes all legacy rows in memory

**Evidence classification:** STRONG HYPOTHESIS  
**Confidence:** High that migration memory is proportional to the full legacy tables; actual out-of-memory threshold depends on inventory size and host memory.

**Exact source locations**

- [src/asset_inventory.py:183–196](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/asset_inventory.py#L183-L196)
- [src/asset_inventory.py:207–286](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/asset_inventory.py#L207-L286)

**Affected function and execution path**

AssetInventory._initialize() upgrades an inventory without object_index (the legacy schema) by fetching every row from unity_objects and every row from unity_object_texts into two Python lists. It then copies those rows into the new tables while retaining both original lists. The migration is correctly wrapped in a SQLite transaction, but it is not streamed or bounded by an application-level memory limit.

**Trigger / reproduction**

Create a large legacy v3 inventory containing many Unity objects and Japanese text fields, then open it with the current application so the v4 migration runs. As the row count and stored text grow, Python must hold the full object list and full text list at the same time, in addition to the source SQLite cache and migration structures.

**Expected vs actual**

- Expected: schema migration should process legacy rows in bounded batches while preserving an all-or-nothing SQLite transaction.
- Actual: both tables are materialized in full before the migration copies them. Large caches can cause substantial peak memory growth or MemoryError; the transaction should roll back, but startup/migration can fail.

**Impact and likelihood**

This is most likely on installations that have indexed many large AssetBundles and are upgrading from the legacy inventory schema. It can prevent the inventory from opening until the user frees memory or uses a more capable machine. Likelihood is low for small inventories and higher for extensive local asset libraries.

**Existing coverage / gap**

tests/test_asset_inventory.py covers v1 and v3 migrations, preserved Japanese text, and rollback when a copy fails. These are important correctness tests, but the fixtures are small and do not measure migration peak memory or establish a safe upper bound for large inventories.

**Suggested remediation**

Stream source rows in bounded batches inside the existing migration transaction. Keep only the per-bundle ordinal bookkeeping that is required, and avoid holding both full tables as Python row objects. Add a generated large-inventory stress test that verifies bounded memory behavior and confirms a forced failure leaves the old schema and rows intact.

---

### KSA-07 — S3: Normal Unity traversal has no explicit object-count or aggregate text-memory ceiling

**Evidence classification:** NEEDS REPRODUCTION  
**Confidence:** Medium; the absence of an application-level traversal limit is source-verified, but actual resource exhaustion requires a pathological bundle and a measured run.

**Exact source locations**

- [src/asset_bundle.py:136–163](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/asset_bundle.py#L136-L163)
- [src/asset_bundle.py:165–321](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/asset_bundle.py#L165-L321)
- Contrast: [src/parser_lab.py:541–555](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/parser_lab.py#L541-L555)

**Affected function and execution path**

The ordinary conversion/inspection path calls UnityPy.load() and iterates the full env.objects sequence. _read() retains a BundleFile for every supported object; inspect_bundle_details() retains a UnityObjectRecord for every object and retains extracted Japanese text on those records before indexing. In contrast, the Parser Validation Lab exposes a configurable max_objects limit capped at one million. That diagnostic limit is not applied to ordinary conversion or the inventory-only scan.

**Trigger / reproduction**

Select or download a malformed or unusually large Unity bundle with an extreme serialized-object count or very large text fields, then run ordinary conversion or inventory-only inspection. A stress fixture is required to determine the object count and text volume at which the worker's memory or execution time becomes unsafe.

**Expected vs actual**

- Expected: ordinary parsing of externally supplied or locally selected bundles should have an explicit resource budget, or execute under a documented per-worker memory/time limit.
- Actual: the main path traverses and accumulates records for all objects without an explicit object-count or aggregate text-byte ceiling. Process-pool isolation alone does not impose an RSS or execution-time limit.

**Impact and likelihood**

A pathological bundle can consume excessive memory/CPU in a conversion worker and can degrade the machine or terminate a worker. This is a resource-exhaustion concern, not evidence of code execution or of a confirmed UnityPy vulnerability. The user normally chooses the input or downloads it from the game's CDN, which limits the threat model.

**Existing coverage / gap**

tests/test_parser_lab.py covers diagnostic limits and tests/test_bundle_content_filter.py covers synthetic bundle inspection and filtering. The Parser Lab's cap does not prove that the ordinary AssetBundle conversion path is bounded. No stress test was found for extreme object counts, aggregate Japanese text size, or conversion-worker memory.

**Suggested remediation**

Introduce an ordinary-pipeline object-count ceiling and a total extracted-text byte budget, with an explicit partial/failed result when a budget is exceeded. Consider a worker process memory/time watchdog for parsing. Add synthetic stress fixtures and measure both Windows and Ubuntu behavior before selecting default thresholds.

## Dead code and dependency assessment

**No confirmed dead production code was identified, and no code is deleted by this report.** This is not a claim of formal whole-program proof: dynamic Tkinter callbacks, exported compatibility APIs, and launcher entry points make simple text-reference counting unreliable.

The three declared runtime dependencies in requirements.txt have corresponding use in the reviewed source: Requests for HTTP access, UnityPy for AssetBundle parsing, and Pillow for image handling. No declared runtime dependency was confidently classified as unused.

Names marked as not implemented (for example the reserved local bundle source or alternate host enum value) are not treated as unreachable bugs by themselves. The legacy launcher names and story deserializer were not treated as dead because they remain part of compatibility or import paths.

## Security and cross-platform observations

- No confirmed path traversal or symlink-escape bypass was found in the reviewed output-path boundary. Existing path-safety tests cover traversal, symlink escape where supported, Windows reserved device names, and invalid filename characters.
- The Master DB updater already requires HTTPS, validates every resolved destination as public, pins the validated IP for the TLS connection, and checks redirects. These controls reduce SSRF risk; the unknown-size byte-ceiling issue is separate.
- Converter executables are launched with argument lists rather than through a shell. Their paths are explicit application settings; no shell-injection issue was established.
- The POSIX executable-stub test in tests/test_conversion_parallelism.py is explicitly skipped on Windows. It is a false positive to call that test Windows-incompatible. The baseline quality workflow passed on both Windows and Ubuntu.
- No macOS validation workflow was observed.

## Prior-audit overlap and parallel CDB work

PR #79, now merged into main as commit b6fe5f4340bb5557fd1a1c745e31fe543807be31, contains the earlier findings F-01 through F-03. This report does not duplicate them:

- KSA-02 concerns the raw sound/movie manifest and generic downloader path, not the Master DB stream-size gap in F-02.
- KSA-03 concerns glob-pattern interpretation of bracketed AWB filenames. It is adjacent to the audio-converter area in F-01 but is a separate output-discovery defect.
- KSA-05 concerns lost updates to application state files such as failed_tasks.json; it is separate from the Master DB staging-file collision in F-03.
- KSA-04, KSA-06, and KSA-07 are additional cancellation/resource findings.

The repository also has separate CDB research branches named docs/cdb-reader-only-followup and docs/cdb-research-corroboration-1.0.45. This audit did not inspect or change those branches, did not implement any CDB behavior, and found no conflicting KSA finding IDs. The report uses the KSA-* namespace to remain distinct from the previous F-* IDs.

## Recommended remediation priorities

1. **P1 — Fix outcome visibility and integrity first:** KSA-01 (CLI exit status) and KSA-02 (unknown-size media integrity/resource ceiling). Both can cause an automated workflow to report success or accept an unverified file.
2. **P1 — Preserve retry state:** KSA-05. Add cross-process serialization for the failed-task queue before relying on multiple app instances or overlapping scheduled jobs.
3. **P2 — Make cancellation truthful:** KSA-04. Terminate or visibly drain active converter subprocesses and test close behavior.
4. **P2 — Bound upgrade cost:** KSA-06. Stream legacy inventory migration and test with large fixtures.
5. **P3 — Correct uncommon filename handling:** KSA-03. Escape glob input or replace glob matching with literal comparisons.
6. **P3 — Establish parser resource limits:** KSA-07. Reproduce with adversarial/stress fixtures and then add bounded traversal.

No fixes are implemented in this PR. Each remediation should be delivered in a separate focused fix PR with regression tests.

## Tests executed, not executed, and limitations

**Executed in this audit session**
- Read-only inspection of the repository rules, navigation index, current implementation-status file, relevant implementation modules, and the listed tests.
- Compared requested source baseline 20359c6f6011480fbd0b380a764c10cd72c5f7b5 against live-main commit b6fe5f4340bb5557fd1a1c745e31fe543807be31; the intervening commit changed only audit/documentation/version metadata.
- Ran a minimal Python pathlib.Path.glob() reproduction for KSA-03. With a file named voice[1]_2.wav, the exact interpolated glob pattern voice[1]_[0-9]*.wav did not match that literal filename; it matched a decoy named voice1_2.wav.
- Checked the previous main quality workflow, run [47035605162](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47035605162), which passed its Windows and Ubuntu jobs. This validates that baseline commit only, not these findings or this report branch.

**Not executed**
- The repository unit-test suite was not run locally. A local clone attempt could not resolve github.com from the session runtime.
- No dynamic reproduction was performed for CLI exit codes, zero-size media cache acceptance, converter cancellation, concurrent process writes, large inventory migration, or pathological Unity bundles.
- No real game AWB, USM, AssetBundle, or Master DB sample was downloaded or modified.
- No dependency scanner, full-program AST dead-code analyzer, fuzzing campaign, or OS-level memory profiler was run.

**Known limitations**
- KSA-05 is a source-backed concurrency hypothesis; a deterministic multiprocessing reproduction is still required.
- KSA-06 is a source-backed memory-risk hypothesis; peak memory should be measured against a generated large v3 inventory.
- KSA-07 requires a controlled pathological bundle before severity can be raised.
- Findings are pinned to the requested 1.0.45 source baseline. The live PR base is 1.0.46 because PR #79 was merged during this audit; source comparison showed no code changes between those commits.
- The implementation-status document's header still identifies an older 1.0.43 snapshot. It was read as required but was not modified because this audit's coordination boundaries prohibit editing it.

## Scope and coordination compliance

This PR adds only this findings report. It does not modify application source, tests, version metadata, README, LEDGER, AI_INDEX, RESEARCH_NOTES, ROADMAP, IMPLEMENTATION_STATUS, ACTIVE_AUDIT_HANDOFF, or any CDB research files. It does not implement fixes, does not alter main, and is intended to remain a draft for project-lead adjudication.
