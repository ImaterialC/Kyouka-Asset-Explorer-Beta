# Source Audit — Delta State Concurrency and CDN Path Identity (2026-12-04)

## Audit identity

- Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta
- Exact source baseline: `main` at `7306c37f990087d761cdc1d26c08eb1842c3c4b3`, application version **1.0.68**.
- Scope: Delta Update state persistence, manifest target identity/deduplication, and their regression tests.
- Method: read-only source and test inspection. No application code was changed and no runtime reproduction or test suite was run for this documentation-only audit.
- Evidence labels distinguish source-proven behavior from a conditional risk that still needs a real CDN sample.

## Executive summary

| ID | Severity | Evidence | Finding |
|---|---:|---|---|
| KDB-01 | S2 | VERIFIED BY SOURCE | Delta state read/modify/write is protected only between threads in one process; concurrent Kyouka instances can overwrite each other's pending work. |
| KDB-02 | S3 | CONDITIONAL / NEEDS REAL CDN REPRODUCTION | Delta identity case-folds original CDN paths, so distinct case-sensitive CDN objects can collapse into one target. |

No claim is made that these are the only defects in the application. This is a focused follow-up to the 2026-12-03 audits. Earlier KSA/KSB findings were checked against their recorded resolutions and were not repeated here.

---

## KDB-01 — S2: Delta state has no cross-process transaction lock

**Evidence classification:** VERIFIED BY SOURCE  
**Confidence:** High for the missing cross-process coordination and read/modify/write race. Actual occurrence depends on two application processes using the same output directory concurrently.

### Affected code

- `src/delta_update.py:21` — `_STATE_LOCK = threading.RLock()`
- `src/delta_update.py:772-782` — `_save_state()` writes a temporary file and atomically replaces the state file.
- `src/delta_update.py:785-806` — `prepare_delta_plan()` builds current snapshots, then enters the process-local lock and reads persisted state.
- `src/delta_update.py:1088-1089` — the new combined state is saved.
- `src/delta_update.py:1113-1146` — successful translation export resolves queued Master DB translation records.
- `src/delta_update.py:1150-1180` — successful target processing removes entries from the pending CDN target queue.
- Related test file: `tests/test_delta_update.py`. It covers state validation, retention, queue behavior, and target resolution, but contains no multiprocessing regression test for competing state writers.

### Why this is a defect

The lock is a `threading.RLock`. It coordinates threads that share the same Python process; it does not coordinate two separately launched Kyouka processes.

All three state mutation paths perform read/modify/write operations:

1. Load the current JSON state.
2. Derive a new state or remove selected queue entries.
3. Replace the state file.

Atomic `Path.replace()` prevents readers from seeing a half-written JSON file, but it does not serialize independent transactions. The temporary filename is also derived from `threading.get_ident()`; it is not a cross-process lock or a reliable transaction identity.

### Reproduction scenario

1. Launch two Kyouka instances and configure both to use the same output directory.
2. Both start Delta Update close together and read the same previous `.kyouka_delta_state.json`.
3. Instance A discovers CDN target A and saves a state containing A.
4. Instance B, still working from its earlier snapshot, discovers target B and saves its own state.
5. The last replacement wins. The earlier process's pending target can disappear from the persisted queue.

A similar race exists between `prepare_delta_plan()` adding work and `resolve_delta_targets()` or `resolve_master_translation_records()` removing work. One process can persist a stale view over another process's newer pending entries.

### Impact

- A newly discovered CDN change can disappear from the pending Delta queue before it is selected or downloaded.
- A pending Master DB translation row can be lost from the persistent queue.
- A successful action in one instance can overwrite pending work discovered by another.
- The raw CDN files already downloaded are not necessarily deleted; the defect is loss of durable discovery/retry state and therefore missed datamining work.

### Recommended remediation

- Add a cross-process lock keyed by the canonical resolved state-file path. Use the same cross-platform locking discipline already used for Master DB updates and the failed-task queue.
- Hold the lock for the complete transaction, including snapshot generation in `prepare_delta_plan()`, state load, merge, and save. Locking only `_save_state()` is insufficient because stale state can still overwrite newer state.
- Use exclusive unique temporary files in the same directory, then atomically replace the state file.
- Add multiprocessing regression tests with two independent processes and synchronization barriers. Verify that disjoint pending targets and translation records both survive; also test concurrent resolution against newly added work.
- Keep failed or cancelled work pending. Do not resolve a queue entry merely because another process wrote a newer state file.

---

## KDB-02 — S3: Case-folded Delta identity can collapse distinct CDN paths

**Evidence classification:** CONDITIONAL / NEEDS REAL CDN REPRODUCTION  
**Confidence:** High that the implementation is case-insensitive; unknown whether the live Princess Connect CDN currently contains two distinct entries that differ only by case.

### Affected code

- `src/delta_update.py:104-109` — `ManifestTarget.identity` case-folds both manifest name and original CDN path.
- `src/delta_update.py:218-259` — `build_manifest_targets()` deduplicates targets through that identity.
- `src/delta_update.py:266-288` — `diff_manifest_targets()` builds old/current dictionaries using the same identity.
- `src/metadata_unity_links.py:166-207` — `_normalise_bundle_identity()` also case-folds the original CDN path before correlating a DB-derived CDN candidate with an indexed local Unity bundle.
- `src/metadata_unity_links.py:443-445` — final link de-duplication case-folds the path again.
- `tests/test_delta_update.py` — tests cover path identity and hash/size changes, but do not establish behavior for two case-distinct raw CDN paths.

### Why this matters

HTTP URL paths are generally case-sensitive at the origin. For example, `a/Story/Voice` and `a/story/voice` may identify different CDN objects.

The Delta identity converts both to the same case-folded key. If a manifest contains both entries:

- `build_manifest_targets()` silently drops whichever entry is encountered second.
- Delta comparison cannot independently track additions, removals, or hash changes for the two objects.
- Metadata ↔ Unity evidence correlation also treats the two case-distinct paths as the same path. In a collision, this can associate a DB-derived candidate with indexed evidence from a different CDN object if the other identity fields also match.
- The application may fail to present one real CDN source to the user or overstate that two observations refer to the same bundle.

On Windows, the corresponding local paths may collide on a case-insensitive filesystem. That is a separate storage collision which should be surfaced explicitly, not silently treated as proof that the CDN resources are identical.

### Reproduction needed

Create a synthetic manifest with two entries in the same manifest whose original raw CDN paths differ only by case and whose hashes or sizes differ. Confirm that the current target builder returns one target. Then inspect representative live CDN manifests to establish whether this case occurs in production.

### Recommended remediation

- Preserve exact original CDN path spelling in source identity and Delta state keys.
- If local output paths collide on the active filesystem, report an explicit local-path collision and require a safe resolution; do not merge the source identities.
- Add tests for case-distinct paths, case-distinct manifest names if those are valid upstream, and Windows local-path collision reporting.
- Do not change identity semantics until a real manifest sample and migration implications for existing Delta state have been reviewed.

---

## AI-authored PR drift: triage procedure

The live repository was checked at the audit baseline:

- Current `main`: `7306c37f990087d761cdc1d26c08eb1842c3c4b3`, version **1.0.68**.
- Only open PR found by the repository's open-PR listing: [#104](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/104), “Document Qwen2 Coneshell audit and Phase B gate (1.0.62)”.
- PR #104 was created against `207c641657f3ca5b03d4b467b98472c2217efbd2` (1.0.61), not current main. Its head is `3bedb7a6222c853bf237cffd0c5344deb19f5038`. Comparing its branch to current main reports **86 commits ahead / 9 behind**, diverged, and GitHub reports it is not mergeable.
- Main has since advanced through PR #110, which surfaced the current CDB Phase B status. PR #104 must therefore be re-reviewed for unique, still-missing content; it must not be merged as-is merely to clear the open-PR list.

### Required handling for every AI PR

1. **Freeze provenance:** record PR number, author/AI, purpose, base SHA, head SHA, claimed app version, changed files, and exact-head CI links. The PR branch's version string is not proof of freshness.
2. **Classify against live main:** Fresh (base is current ancestor), Behind (main advanced), Diverged (both sides changed), Superseded/Duplicate, or Obsolete. Record the merge-base and ahead/behind counts.
3. **Review the delta, not the title:** inspect each changed file and commit against current source, tests, and current product boundaries. Re-evaluate findings already fixed by later PRs.
4. **Never merge a stale branch wholesale:** create a new branch from current main and port only the still-valid, atomic changes. Use cherry-pick only when the commit is self-contained; otherwise reapply the minimal change manually.
5. **Revalidate after porting:** run focused tests, full tests and import/compile checks as practical, then require Windows and Ubuntu CI on the exact new PR head. Old CI from the stale head does not validate the port.
6. **Preserve the trail:** keep the original PR and its discussion as historical evidence. Mark it superseded/closed only after the replacement PR links back to it and records what was retained or rejected.
7. **Version only from live main:** every merged PR increments the patch version once. Recalculate the next version when preparing a promotion and never allocate the same candidate version to parallel PRs.

This procedure intentionally separates **finding acceptance** from **implementation acceptance**. An audit report can be valid even when its original fix PR is stale; the finding is retained by its stable ID, while any fix is independently ported and tested against current main.

## Validation and limitations

- Source and test files were inspected at the exact baseline stated above.
- No runtime exploit, live CDN case-collision sample, or multiprocessing race test was executed during this documentation-only audit.
- No application fix is included. KDB-01 is ready for a focused implementation PR after owner review; KDB-02 remains a conditional finding until a real manifest sample confirms it.
- Do not treat this report or its documentation CI as evidence that either issue is fixed.
