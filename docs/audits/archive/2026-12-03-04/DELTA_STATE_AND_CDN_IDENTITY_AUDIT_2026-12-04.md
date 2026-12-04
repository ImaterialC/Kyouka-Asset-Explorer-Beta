# Source Audit — Delta State Concurrency and CDN Path Identity (2026-12-04)

## Audit identity

- Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta
- Exact source baseline: `main` at `4a9423ea95f525e0dbfa874b9f6adda32b440b56`, application version **1.0.71**.
- Scope: Delta Update state persistence, manifest target identity/deduplication, and their regression tests.
- Method: read-only source and test inspection. No application code was changed and no multiprocessing runtime reproduction or test suite was run for this documentation port.
- The findings below are retained from the earlier PR #111 audit and rechecked against the current source baseline. KDB-02 remains conditional; KDB-01 is source-verified.

## Executive summary

| ID | Severity | Evidence | Finding | Current disposition |
|---|---:|---|---|---|
| KDB-01 | S2 | VERIFIED BY CURRENT SOURCE AT AUDIT BASELINE | Delta state read/modify/write was protected only between threads in one process. | Fixed in [PR #117](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/117), merged as 1.0.74: cross-process transaction lock, unique atomic temp files, and a spawn-based multiprocessing regression; exact-head and post-merge CI passed 457 tests on Windows and Ubuntu (one skipped each). |
| KDB-02 | S3 | CONDITIONAL / NEEDS REAL CDN REPRODUCTION | Delta identity case-folds original CDN paths, so distinct case-sensitive CDN objects could collapse into one target. | Keep conditional; KDB-03 audit also records case-folded path identity in the content-index path. A scan of the available 49-manifest snapshot at PriconneAssetExtractor commit `3613f2e81a8191c873613fceee8b9931a7617f7e` found no case-insensitive path collisions across 113,428 rows. |

This is a focused audit, not a claim that the whole application is defect-free.

## KDB-01 — S2: Delta state has no cross-process transaction lock

**Evidence classification:** VERIFIED BY CURRENT SOURCE. Confidence is high for the missing cross-process coordination and read/modify/write race. Actual occurrence depends on two application processes using the same output directory concurrently.

### Affected code

- `src/delta_update.py:21` — `_STATE_LOCK = threading.RLock()`; this coordinates threads in one process only.
- `src/delta_update.py:772-782` — `_save_state()` writes a temporary file and atomically replaces the state file.
- `src/delta_update.py:785-805` — `prepare_delta_plan()` builds the current Master DB snapshot before entering the process-local lock, then reads persisted state.
- `src/delta_update.py:1089` — the merged state is persisted.
- `src/delta_update.py:1113-1146` — successful translation export resolves queued Master DB translation records.
- `src/delta_update.py:1150-1180` — successful target processing removes entries from the pending CDN target queue.
- Related tests: `tests/test_delta_update.py`. Existing tests cover state validation, retention, queue behavior, and target resolution, but do not exercise competing independent processes.

### Why this is a defect

The lock is a `threading.RLock`. It does not coordinate two separately launched Kyouka processes. The state mutation paths perform read/modify/write transactions:

1. Load the current JSON state.
2. Derive a new state or remove selected queue entries.
3. Replace the state file.

Atomic `Path.replace()` prevents readers from seeing a partially written JSON document, but it does not serialize independent transactions. The temporary filename is derived from `threading.get_ident()`; it is not a cross-process lock or a globally unique transaction identity.

### Reproduction scenario

1. Launch two Kyouka instances using the same output directory.
2. Both start Delta Update close together and read the same previous `.kyouka_delta_state.json`.
3. Instance A discovers CDN target A and saves a state containing A.
4. Instance B, still working from its earlier snapshot, discovers target B and saves its own state.
5. The last replacement wins. The earlier process's pending target can disappear from the persisted queue.

A similar race exists between `prepare_delta_plan()` adding work and `resolve_delta_targets()` or `resolve_master_translation_records()` removing work. One process can persist a stale view over another process's newer pending entries.

### Impact

- A newly discovered CDN change can disappear from the pending Delta queue before it is selected or downloaded.
- A pending Master DB translation row can be lost from the persistent queue.
- A successful action in one instance can overwrite pending work discovered by another.
- The defect concerns durable discovery/retry state; it does not by itself prove that already-downloaded raw CDN files are deleted.

### Recommended remediation

- Add a cross-process lock keyed by the canonical resolved state-file path. Use a cross-platform locking implementation and retain the existing in-process lock for threads.
- Hold the lock for the complete transaction, including snapshot generation in `prepare_delta_plan()`, state load, merge, and save. Locking only `_save_state()` is insufficient because stale state can still overwrite newer state.
- Use exclusive unique temporary files in the same directory, then atomically replace the state file. Do not delete a persistent lock file after use; doing so can introduce inode/path races.
- Add multiprocessing regression tests using independent processes and synchronization barriers. Verify that disjoint pending targets and translation records both survive, and test concurrent resolution against newly added work.
- Keep failed or cancelled work pending. Do not resolve a queue entry merely because another process wrote a newer state file.

## KDB-02 — S3: Case-folded Delta identity can collapse distinct CDN paths

**Evidence classification:** CONDITIONAL / NEEDS REAL CDN REPRODUCTION. The implementation's case-insensitive identity is directly visible; whether the live CDN currently contains two distinct entries differing only by case is not established.

### Affected code

- `src/delta_update.py` — `ManifestTarget.identity` case-folds manifest name and original CDN path.
- `build_manifest_targets()` deduplicates targets through that identity.
- `diff_manifest_targets()` builds old/current dictionaries using the same identity.
- `src/metadata_unity_links.py` also case-folds original CDN paths when correlating a DB-derived CDN candidate with indexed local Unity evidence.

### Why this matters

HTTP URL paths can be case-sensitive at the origin. For example, `a/Story/Voice` and `a/story/voice` may identify different CDN objects. Case-folding makes them share one Delta identity, potentially hiding one object from additions, removals, or hash-change tracking.

On Windows, corresponding local paths may also collide on a case-insensitive filesystem. That is a separate local storage collision and should be surfaced explicitly, not treated as proof that the CDN resources are identical.

### Reproduction and remediation

- Create a synthetic manifest with two entries whose original raw CDN paths differ only by case and whose hashes or sizes differ; record the current builder behavior.
- Inspect representative pinned live CDN manifests before treating this as a production defect.
- If confirmed, preserve exact original CDN path spelling in source identity and Delta state keys.
- If local output paths collide on the active filesystem, report an explicit local-path collision and require safe resolution rather than merging source identities.
- Review migration implications for existing Delta state before changing identity semantics.

The related [KDB-03 content-index cache audit](CDN_CONTENT_INDEX_CACHE_AUDIT_2026-12-04.md) also records case-folded CDN path identity in the content-index path. That does not establish a real CDN case collision.

## AI-authored PR drift handling

PR #111's original branch was based on application 1.0.68 and has diverged from current main. It is retained as historical evidence; this report revalidates its findings against the 1.0.71 source baseline rather than merging the stale branch.

For future AI-authored PRs:

1. Freeze PR number, author, base/head SHAs, changed files, and exact-head CI.
2. Compare the branch against live main and record merge-base plus ahead/behind counts.
3. Review actual changed files and commits against current source, tests, and product boundaries.
4. Never merge a stale branch wholesale. Port only still-valid atomic changes to a fresh branch from current main.
5. Require Windows and Ubuntu CI on the exact new PR head.
6. Preserve the original PR as the discussion trail; close it as superseded only after the replacement contains the retained material.
7. Recalculate the next patch version from live main for every merge.

This separates finding acceptance from implementation acceptance. This report retains KDB-01/KDB-02; it does not claim either finding is fixed.

## Validation and limitations

- Current source and relevant test files were inspected at main `4a9423ea95f525e0dbfa874b9f6adda32b440b56`.
- No multiprocessing race was dynamically reproduced and no test suite was run specifically for this documentation port.
- At this 1.0.71 audit baseline, KDB-01 remained an implementation follow-up; see the merged PR #117 remediation section below. KDB-02 remains conditional pending a pinned real manifest example.
- Do not treat this report or documentation CI as evidence that either issue is fixed.


## KDB-01 remediation follow-up — PR #117 merged

PR #117 is merged as application 1.0.74 at main commit `362d72677817612729f5606fd8b3b972df30cacf`.

- Complete Delta state read/modify/write transactions now use a persistent per-state cross-process lock: `msvcrt.locking` on Windows and `fcntl.flock` on POSIX, while retaining the in-process `threading.RLock`.
- The lock covers Master DB snapshot construction and the full state load/merge/save or queue-resolution transaction.
- State writes use unique same-directory temporary files followed by `os.replace()`.
- A Windows-spawn-compatible multiprocessing regression confirms independent processes do not lose concurrent state updates.
- Exact-head workflow [47214748849](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47214748849) and post-merge main workflow [47215145471](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47215145471) passed 457 tests on Windows and Ubuntu (one skipped each).

## KDB-02 manifest snapshot cross-check — 2026-12-04

A read-only scan was performed against the available public [PriconneAssetExtractor](https://github.com/ImaterialC/PriconneAssetExtractor) manifest snapshot at commit `3613f2e81a8191c873613fceee8b9931a7617f7e`:

- 49 manifest files, 113,428 rows total.
- Zero malformed rows in the path field.
- Zero case-insensitive path-collision groups across all 49 manifests.
- `storydata2_assetmanifest` contains 19,384 rows and zero case-insensitive path collisions.

The 39-character commit identifier `122eda14a3901d7f911c2c408dd71df7ac2d64f` recorded in Issue #96 does not resolve as a Git commit. The scan is therefore pinned to the repository's actual available `3613f2e...` commit, not attributed to that invalid identifier.

**Disposition:** KDB-02 remains conditional. This snapshot does not reproduce two distinct original CDN paths that collapse under case-folding. It does not prove that no later or other TruthVersion manifest can contain such a collision. Preserve exact source identity and do not change case-folding behavior without a pinned real collision example and an explicit migration plan for existing Delta state.


## Windows lockfile initialization follow-up — PR #120 candidate (2026-12-04)

The first real-sample full-suite Windows run after the PR #120 Story acceptance was added exposed a separate issue in the already-merged KDB-01 helper: two processes could open the persistent lock file concurrently and race while writing/flushing an initialization byte, causing `PermissionError` before the protected transaction started.

PR #120 removes that write. Python's documented `msvcrt.locking()` contract permits locking a byte-range extending beyond EOF, so the Windows path now seeks to byte zero and locks it without modifying the persistent file. The multiprocessing regression asserts the new lock file stays at zero bytes while two spawned processes preserve all 40 increments. Existing non-empty lock files from earlier versions remain compatible because the implementation does not rewrite or truncate them.

Exact-head workflow [47233755642](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47233755642) passed 466 tests on Windows and Ubuntu (one skipped each). This is a Windows lock initialization hardening follow-up, not a new claim about the KDB-02 path identity risk.
