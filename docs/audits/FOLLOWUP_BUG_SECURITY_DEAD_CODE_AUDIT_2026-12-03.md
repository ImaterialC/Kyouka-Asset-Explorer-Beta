# Follow-up Bug, Security, and Dead-Code Audit — 2026-12-03

## Audit identity and baseline

- Repository: [ImaterialC/Kyouka-Asset-Explorer-Beta](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta)
- Reviewed baseline: `b6fe5f4340bb5557fd1a1c745e31fe543807be31` — `main`, application version **1.0.46**.
- Previous audit reports: PR #79 (F-01 through F-03) and PR #80 (KSA-01 through KSA-07). This report uses a separate `KSB-*` namespace and avoids repeating those findings.
- Review mode: focused, read-only source/test inspection. No production code, tests, version metadata, or project ledgers are modified.
- The live `main` ref was checked before creating this report branch and still pointed to the reviewed SHA above.

## Executive summary

Three additional source-level issues were identified:

| ID | Severity | Classification | Summary |
|---|---|---|---|
| KSB-01 | S3 | VERIFIED BY SOURCE | Master DB values used as CYSP filenames can escape the intended Spine asset directory |
| KSB-02 | S3 | VERIFIED BY SOURCE | TruthVersion detection does not promptly honor cancellation and GUI completion can report Ready after cancellation |
| KSB-03 | S3 | VERIFIED BY SOURCE; performance impact microbenchmarked | Storydata PRINT text is accumulated through repeated immutable-string concatenation, creating quadratic work for fragmented text |

**Severity distribution:** S0: 0 · S1: 0 · S2: 0 · S3: 3.

No remote-code execution, arbitrary write, or general unrestricted local-file read is established by these findings. KSB-01 is constrained by constructed CYSP filename suffixes and the CYSP structure reader; KSB-02 is a cancellation/lifecycle correctness issue; KSB-03 requires a pathological or unusually fragmented Storydata payload.

## Method and scope

The follow-up expanded into CYSP assembly, custom Master DB validation, startup/version detection, Storydata parsing, and internal symbol-use checks. It also revisited adjacent paths to avoid duplicating the earlier findings.

The source evidence is pinned to the commit above. Existing tests were inspected for the relevant gaps. A small local microbenchmark measured the exact repeated-string-concatenation expression used by the Storydata parser; this is not a benchmark of a full game Storydata asset or the complete parser.

This remains a focused audit, not a formal proof over all runtime behavior, all third-party data, or every external consumer of importable symbols.

## Findings

### KSB-01 — S3: Master DB values used as CYSP filenames can escape the Spine asset directory

**Current adjudication (2026-12-04):** RESOLVED in PR #86 (release 1.0.51, merge `986f9f007c9ab42207e8fac0269cf2abdcf31c29`). CYSP path components derived from Master DB are restricted to expected identifiers, then resolved and checked beneath the allowed asset root. Regression tests cover traversal components and a symlink escape.

**Evidence classification:** VERIFIED BY SOURCE  
**Confidence:** High that unvalidated database strings reach path construction and file opening. The availability of a usable external CYSP-shaped file depends on the host filesystem and input database.

**Exact source locations**

- [src/cysp2skel.py:98–122](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31fe543807be31/src/cysp2skel.py#L98-L122)
- [src/cysp2skel.py:130–181](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31fe543807be31/src/cysp2skel.py#L130-L181)
- [src/db_updater.py:374–450](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31fe543807be31/src/db_updater.py#L374-L450)
- [src/config.py:245–260](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/config.py#L245-L260)
- [src/dataminer.py:3160–3184](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/dataminer.py#L3160-L3184)
- [tests/test_cysp2skel.py:116–180](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/tests/test_cysp2skel.py#L116-L180)

**Affected function and execution path**

`Cysp2Skel.get_unit_data()` reads `prefab_id`, `prefab_id_battle`, and `motion_type` from the Master DB and converts each value to a string. `get_skeleton_buffer()` uses `motion_type` to construct a common-battle filename and `prefab_id` to construct a unit-battle filename:

- `f"{motion_type}_COMMON_BATTLE.cysp"` after left-padding with `rjust(2, "0")`;
- `f"{prefab_id}_BATTLE.cysp"`.

Those names are joined directly to `self._cysp_dir`. The method checks `.exists()` and later opens each path. It does not validate the DB values as single numeric filename components and does not resolve/check containment beneath the CYSP directory.

The Master DB validator checks SQLite integrity, expected tables, required column names, and metadata table coverage. It does not validate the row values later used as path components. The application supports a user-selected custom HTTPS Master DB provider, so the source may contain third-party data.

**Trigger / reproduction conditions**

1. Use a Master DB whose `unit_data.prefab_id` or `motion_type` value contains path components such as `../` rather than the expected numeric identifier.
2. Select the corresponding unit and invoke Spine skeleton generation.
3. The resulting `Path(self._cysp_dir) / filename` can resolve outside the intended `a/spine/unitanimation` directory.
4. If the escaped destination exists and contains a CYSP-compatible header/animation table, the code opens it, reads from the animation-table offset, and incorporates the remaining bytes into the generated skeleton buffer.

This finding does **not** establish arbitrary file disclosure for every file on the machine: the requested filename is constrained by the appended `_BATTLE.cysp` or `_COMMON_BATTLE.cysp` suffix, and the content must pass the CYSP table reader. The confirmed defect is the absence of an output-root boundary check for these DB-derived input paths.

**Expected vs actual**

- Expected: identifiers read from a third-party database should be validated as permitted filename components, and every resolved CYSP input should remain beneath the configured CYSP asset directory.
- Actual: arbitrary path separators and parent components in those database strings are accepted into the constructed filenames; file existence and opening follow the escaped path.

**Impact and likelihood**

A malformed or malicious Master DB can cause the Spine conversion path to read an existing CYSP-shaped file from outside its expected asset directory and copy its data into an output skeleton. This is a local file-read boundary issue with a constrained filename shape, not an arbitrary write or code-execution finding.

The prerequisite is a malformed/hostile third-party database and a user action that generates a skeleton for the affected row. The custom-provider setting makes the trust boundary explicit, so this is rated S3 rather than a confirmed remote unauthenticated exploit.

**Existing coverage / gap**

The CYSP tests cover animation-count boundaries, varint validation, and valid numeric `motion_type`/`prefab_id` values. They do not cover traversal strings, absolute paths, reserved names, or symlink escapes in database-provided identifiers. The generic output-path safety helper is tested elsewhere but is not used for these CYSP inputs.

**Suggested remediation**

- Validate `motion_type`, `prefab_id`, and any future DB-derived filename identifier against the exact accepted game-data grammar before path construction.
- Construct each candidate as a single validated component; reject separators, drive prefixes, absolute paths, and dot components.
- Resolve the candidate and assert it remains beneath `self._cysp_dir.resolve()` before opening it. Include symlink containment in the check.
- Add regression tests using path traversal, absolute paths, invalid identifiers, and an in-root valid fixture on Windows and Ubuntu.

---

### KSB-02 — S3: TruthVersion detection does not promptly honor cancellation

**Current adjudication (2026-12-04):** RESOLVED in PR #88 (release 1.0.53, merge `9a18dd0608342a8ac6e3394bbbbb199f583ee759`). TruthVersion probes and fallback honor cancellation; the GUI completion handler rechecks the cancellation event and reports Cancelled/retained cached version instead of transitioning to Ready. Cancellation-specific version-finder tests passed in exact-head Windows/Ubuntu CI.

**Evidence classification:** VERIFIED BY SOURCE  
**Confidence:** High for the cancellation flow and GUI completion behavior. No live network-latency experiment was performed.

**Exact source locations**

- [src/version_finder.py:17–92](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31fe543807be31/src/version_finder.py#L17-L92)
- [src/version_finder.py:128–197](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/version_finder.py#L128-L197)
- [src/gui.py:6940–6960](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/gui.py#L6940-L6960)
- [src/gui.py:7020–7068](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/gui.py#L7020-L7068)

**Affected functions and execution path**

`get_latest_version()` calls `find_version_fallback()` before it enters the cancellable CDN probe. The fallback function performs a synchronous `requests.Session().get()` with a 12-second request timeout and accepts no cancellation event.

The CDN probe uses a `ThreadPoolExecutor` with ten workers and schedules a batch of thirty URLs. `find_version()` checks `cancel_event` at the beginning of each round, but it does not check the event inside `_probe()` or while collecting `list(pool.map(...))`. The executor context waits for running probes to finish before leaving the scope.

The GUI startup worker passes the cancellation event to `get_latest_version()`. However, when the function returns normally, `_run_in_background()` queues a `done` event, and the startup `_done()` callback unconditionally sets `_startup_ready = True` and displays `Ready · TruthVersion ...`. It does not check whether the user requested cancellation.

**Trigger / reproduction conditions**

1. Start GUI TruthVersion detection.
2. Click Cancel while the fallback HTTP request is in progress, or while a thirty-request CDN probe batch is already running.
3. The fallback request is not interrupted by the event. During a CDN batch, the caller waits for the batch collection to finish before it checks cancellation at the next round boundary.
4. In paths where the function returns a version rather than raising, the GUI completion callback can display a successful Ready state even though the cancellation event was set.

The source also permits a pre-set cancellation event to reach the fallback request before the first cancellation check in `find_version()`.

**Expected vs actual**

- Expected: cancellation should stop scheduling new probes, stop or drain in-flight HTTP work under a bounded policy, and produce a distinct cancelled outcome.
- Actual: an active fallback request or probe batch runs to completion; cancellation may be delayed, and a normal return is treated by the GUI as successful version detection.

**Impact and likelihood**

The user-facing impact is a Cancel action that does not stop version detection promptly and can be followed by a misleading Ready status. The delay depends on which HTTP requests are in progress and their configured timeouts. This does not cause an incorrect version to be accepted as verified in every path; the finding is specifically about cancellation semantics and UI outcome reporting.

**Existing coverage / gap**

`tests/test_version_finder.py` covers thread-local session creation/cleanup and version-cache behavior. No focused test cancels during the fallback request or an active probe batch. No GUI test verifies that a cancelled version-detection task avoids the Ready completion callback.

**Suggested remediation**

- Pass `cancel_event` into the fallback function and check it before starting each network operation.
- Check cancellation between HEAD and fallback GET requests.
- Replace the all-at-once `pool.map()` collection with a cancellation-aware scheduling/drain strategy. Ensure executor shutdown does not silently turn cancellation into a successful result.
- Raise or return an explicit `VersionDetectionCancelled` outcome, and have the GUI completion path preserve a Cancelled status rather than setting startup readiness to Ready.
- Add deterministic mocked-network tests for cancellation before fallback, during fallback, and during a probe batch, plus a GUI callback test.

---

### KSB-03 — S3: Storydata PRINT accumulation has quadratic cost for highly fragmented text

**Current adjudication (2026-12-04):** RESOLVED in PR #87 (release 1.0.52, merge `007a0152973f9d31df7748b3b07d5ff33fcad35c`). PRINT fragments are accumulated in lists and joined once per block, avoiding repeated immutable-string concatenation. Fragment-order and many-small-fragment regression tests cover the behavior.

**Evidence classification:** VERIFIED BY SOURCE for the repeated immutable-string concatenation; performance impact microbenchmarked on that exact expression pattern.  
**Confidence:** High for the algorithmic behavior. A full parser stress test using a generated game-format Storydata asset remains outstanding.

**Exact source locations**

- [src/story_deserializer.py:141–174](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31fe543807be31/src/story_deserializer.py#L141-L174)
- [src/story_deserializer.py:176–220](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31fe543807be31/src/story_deserializer.py#L176-L220)
- [src/files/bundle_file.py:270–310](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/files/bundle_file.py#L270-L310)
- [tests/test_story_deserializer.py:1–80](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/tests/test_story_deserializer.py#L1-L80)

**Affected functions and execution path**

`deserialize_story_raw()` walks the complete byte string, retaining all raw command argument byte arrays before decoding them into a second command list. No explicit maximum command count or aggregate decoded-byte budget is enforced.

`deserialize_story()` then combines consecutive PRINT command text fragments in the current story block using:

`cmd["text"] = (cmd.get("text") or "") + clean_text(args[1])`

Each append copies the prior accumulated immutable string. For many small PRINT fragments in the same block, the cumulative copied text grows quadratically with the number of fragments. Storydata TextAssets reach this parser through `BundleFile._extract_text()` when the file is classified as Storydata.

**Trigger / reproduction conditions**

A Storydata TextAsset contains a very large number of short PRINT commands in one block, with no BUSTUP separating the fragments. The parser decodes the commands and repeatedly reconstructs the full accumulated text string. The input can be a malformed or unusually fragmented bundle; a complete real-game sample was not used in this audit.

**Microbenchmark**

A local microbenchmark measured the same dictionary-string append expression used by the parser, using 64-character fragments. The measurement isolates the concatenation hot loop and does not include binary parsing, base64 decoding, or JSON output:

| Fragments | Final text | Append-loop time |
|---:|---:|---:|
| 10,000 | 0.64 MB | 0.099 s |
| 20,000 | 1.28 MB | 0.546 s |
| 40,000 | 2.56 MB | 3.699 s |
| 80,000 | 5.12 MB | 19.097 s |

Doubling fragment count increases runtime by substantially more than 2× at the larger sizes, consistent with quadratic copying. These measurements demonstrate the cost of the source expression; they are not a full parser timing or a claim that normal game Storydata contains this many fragments.

**Expected vs actual**

- Expected: collect PRINT text fragments in a list and join once per block, while applying explicit command-count and total-decoded-text limits.
- Actual: each fragment concatenates the entire accumulated string again; parser command count and aggregate output text are not bounded by application-level limits.

**Impact and likelihood**

A highly fragmented or malformed Storydata asset can monopolize a conversion worker and delay other conversions. The parser also retains raw and decoded command collections during processing, increasing peak memory use. This is a resource-consumption concern; no code execution or path access is involved. It is rated S3 because practical impact depends on an unusually large/pathological asset.

**Existing coverage / gap**

The Storydata tests cover truncated argument rejection and one small valid command. They do not measure parser runtime/memory for thousands of PRINT fragments, stress the total decoded text size, or assert a command-count budget.

**Suggested remediation**

- Accumulate PRINT fragments in a `list[str]` per block and join once when finalizing the block.
- Add a configurable or fixed maximum command count, aggregate decoded-text byte budget, and maximum argument size.
- Consider decoding commands incrementally rather than keeping both complete raw and decoded command lists.
- Add generated stress tests with many PRINT fragments and a clear deterministic resource-limit failure; retain existing truncated-input behavior.

---

## Dead-code and dependency assessment

No additional production function or module was confidently classified as dead during this follow-up. Several initial suspects were confirmed to have active call sites:

- `version_finder.get_cached_version()` is used by GUI startup to show the cached TruthVersion before background detection ([src/gui.py:518](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31fe543807be31/src/gui.py#L518)).
- `deserialize_story()` is used by `BundleFile._extract_text()` for Storydata extraction ([src/files/bundle_file.py:282](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/files/bundle_file.py#L282)).
- The metadata-to-Unity evidence helpers are used by Dataminer's cross-reference path ([src/dataminer.py:795](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/dataminer.py#L795), [src/dataminer.py:892](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/dataminer.py#L892)).
- `Cysp2Skel` is constructed and used by Dataminer, and its class-level unit cache is cleared when the active Master DB is reset ([src/dataminer.py:449–513](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/dataminer.py#L449-L513), [src/dataminer.py:1179–1186](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/dataminer.py#L1179-L1186)).
- The `Extractable` protocol is implemented by `MovieFile` and `SoundFile`; it is not an orphan declaration ([src/files/movie_file.py:21](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/files/movie_file.py#L21), [src/files/sound_file.py:21](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/b6fe5f4340bb5557fd1a1c745e31/src/files/sound_file.py#L21)).

No code is deleted by this report. This is not a formal whole-program dead-code proof: Tkinter callbacks, compatibility entry points, dynamic imports, and external consumers can make text-only reference counts misleading. Any deletion should be preceded by an explicit API/compatibility decision and a separate change with tests.

## Prior-audit overlap boundaries

- KSB-01 concerns DB-derived CYSP filenames and the input-file path boundary. It is separate from the general output-path validation and earlier F/KSA findings.
- KSB-02 concerns startup TruthVersion HTTP detection and its completion state. It is separate from KSA-04, which concerns stopping an already-running audio/video converter subprocess.
- KSB-03 concerns Storydata PRINT text accumulation after a TextAsset is selected for extraction. It is separate from KSA-07, which concerns missing resource ceilings in normal Unity object traversal.
- KSA-01 through KSA-07 and F-01 through F-03 are not duplicated in this report.

## Tests executed, not executed, and limitations

**Executed**
- Read-only inspection of relevant source files, GUI completion flow, and the existing CYSP, version-finder, and Storydata tests.
- Checked internal call sites for several suspected unused helpers and types before classifying them as live or dead-code candidates.
- Ran a local microbenchmark of the exact repeated dictionary-string concatenation pattern used by the Storydata parser, with 64-character fragments at 10k, 20k, 40k, and 80k iterations. Results are recorded in KSB-03.

**Not executed**
- No full repository unit-test suite was run locally; the prior audit session could not resolve `github.com` for a local clone.
- No dynamic malicious-Master-DB/CYSP traversal test was run.
- No live-network test cancelled an active TruthVersion fallback or CDN probe.
- No complete generated binary Storydata payload was passed through the repository's actual deserializer for a full parser timing/memory profile.
- No static-analysis or AST call-graph tool was run over the entire program.

**Limitations**
- KSB-01's impact requires a malformed/hostile Master DB and an existing escaped target with a CYSP-compatible layout.
- KSB-02 is established from the request, future, and GUI callback flow; exact wall-clock cancellation delay depends on network behavior.
- KSB-03's microbenchmark isolates the append expression, not the entire parser; run a full parser stress fixture before choosing a formal size/command threshold.
- The audit does not establish that there is no dead code anywhere. It records no safe dead-code deletion candidate in the reviewed paths.

## Scope and coordination compliance

This PR adds only this report file. It does not modify application source, tests, version metadata, README, LEDGER, AI_INDEX, RESEARCH_NOTES, ROADMAP, IMPLEMENTATION_STATUS, ACTIVE_AUDIT_HANDOFF, or earlier audit reports. No remediation is implemented, and no merge is requested. Please keep this PR in draft for project-lead adjudication.
