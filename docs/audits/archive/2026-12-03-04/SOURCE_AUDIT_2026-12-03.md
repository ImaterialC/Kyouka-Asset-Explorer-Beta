# Source Audit Report — 2026-12-03

## Audit identity

- Repository: [ImaterialC/Kyouka-Asset-Explorer-Beta](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta)
- Reviewed source baseline: `main` at `20359c6f6011480fbd0b380a764c10cd72c5f7b5` (application 1.0.45)
- Scope: read-only source review of the download, conversion, retry, Master DB update, path validation, Unity parsing, and relevant test paths.
- Report type: findings and remediation guidance only. This report PR does not change application behavior.

## Executive summary

| ID | Priority | Finding | State |
| :--- | :--- | :--- | :--- |
| F-01 | P1 | Partial audio/video converter output can suppress retries and clear the failed-task record | Confirmed by control-flow review |
| F-02 | P2 | Master DB downloads have no absolute byte ceiling when no positive size is declared | Known, unresolved hardening gap |
| F-03 | P2 | Concurrent Master DB updates share fixed staging filenames | Fixed by PR #101; exact-head Windows and Ubuntu CI passed |

No production dead-code candidate was proven during this review. No code was removed.

---

## F-01 — P1: Partial converter output can suppress retries and clear the failed-task record

### Affected code

- [sound_file.py, existing-output short circuit](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/files/sound_file.py#L97-L140)
- [movie_file.py, existing-output short circuit](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/files/movie_file.py#L68-L130)
- [dataminer.py, conversion worker result classification](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/dataminer.py#L276-L335)
- [dataminer.py, conversion retry resolution](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/dataminer.py#L1963-L2004)
- [dataminer.py, failed-record persistence](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/dataminer.py#L3069-L3103)

### Evidence

1. Audio conversion returns `skipped` as soon as any candidate WAV output exists (`sound_file.py:108`). It does not check that the output is complete or valid before taking this path.
2. Video conversion similarly returns `skipped` when the expected MP4 path merely exists (`movie_file.py:81`). It does not require a non-empty file or validate the media.
3. If vgmstream or UsmToolkit exits unsuccessfully, the converter raises an exception (`sound_file.py:133-137`, `movie_file.py:124-129`). The failure path does not remove output files the converter may already have created.
4. The worker classifies every non-`converted` status as a skip, not an error (`dataminer.py:311-324`). During conversion-only retry, a result with no worker errors is added to `resolved_records` even when its skipped count is non-zero (`dataminer.py:1985-2001`). The persistence routine then removes the matching failed-task identity (`dataminer.py:3074-3103`).

### Reproduction scenario

1. Start with a valid raw `.awb` or `.usm` file and no converted output.
2. Run the converter so it creates a partial `.wav` or `.mp4`, then exits non-zero or times out.
3. The first attempt correctly reports a conversion failure and records it in `failed_tasks.json`.
4. Retry the conversion without overwrite. The existence check returns `skipped` before the converter is run again.
5. The worker reports no error; the retry logic marks the original record resolved and removes it from the failed-task queue.

### Impact

The raw source remains on disk, but an incomplete converted output can be left in place and the application can silently stop retrying it. The user may interpret the skip as a successful prior conversion, while the failed-task recovery path no longer exposes the failure.

### Existing test coverage gap

[The converter tests](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/tests/test_download_reliability.py#L523-L579) cover missing tools and a successful exit that produces no output. [The later tests](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/tests/test_download_reliability.py#L605-L706) cover multi-track output, collisions, existing tracks, and stale-output overwrite detection. They do not cover a converter that writes a partial output and then exits non-zero, followed by a retry that should remain pending.

### Recommended remediation

- Generate converter output in a per-task temporary location; promote it to the final path only after successful exit and validation.
- On converter error or timeout, remove only the temporary artifacts created by that attempt, never the raw source or unrelated existing outputs.
- Do not treat arbitrary existing output as proof of completed conversion. At minimum, reject empty files and retain a retryable failure when output validation is inconclusive.
- Add regression tests for both audio and video: partial output + non-zero exit, then retry; assert the converter runs again and the failure record is not removed.

---

## F-02 — P2: Master DB download has no absolute byte ceiling when size metadata is absent

### Affected code

- [db_updater.py, streamed download and size checks](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/db_updater.py#L660-L720)
- [IMPLEMENTATION_STATUS.md, Master DB validation status](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/IMPLEMENTATION_STATUS.md)

### Evidence

- The effective expected size is taken from `remote.size_bytes` or the GET response's parsed `Content-Length` (`db_updater.py:687`).
- The streaming loop rejects a body that exceeds that value only when `expected_size` is truthy (`db_updater.py:695-703`). When both sources are absent or zero, there is no byte-count ceiling.
- SQLite validation happens after the response has finished downloading (`db_updater.py:706-710`), so it cannot prevent disk exhaustion during the transfer.
- The repository already records this as unresolved: the Master DB row in `IMPLEMENTATION_STATUS.md` explicitly says responses without a trusted positive declared size have no absolute byte cap. This is an existing known risk, not a newly introduced regression.

### Impact

A selected custom HTTPS provider, compromised provider, or malfunctioning endpoint can stream an arbitrarily large response when it omits a positive size declaration. Public-IP validation and TLS pinning protect the network destination, but do not bound the amount of local disk consumed by the response.

### Recommended remediation

- Introduce an explicit application-level maximum Master DB size.
- Reject declared sizes above the ceiling before writing, and enforce the same ceiling incrementally for every streamed chunk, including responses with no `Content-Length`.
- Add tests for missing/zero size, an oversized declared size, and a chunked response that crosses the ceiling. Confirm that the previous valid database remains untouched.

---

## F-03 — P2: Concurrent Master DB updates share fixed staging filenames

### Affected code

- [db_updater.py, database staging path](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/db_updater.py#L660-L705)
- [db_updater.py, metadata staging path](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/20359c6f6011480fbd0b380a764c10cd72c5f7b5/src/db_updater.py#L740-L758)

### Evidence

- Every updater instance targeting the same database constructs the same temporary path, `<db name>.downloading`, and unlinks it before opening it for writing (`db_updater.py:672-688`).
- The metadata sidecar similarly uses the fixed `<meta name>.tmp` path (`db_updater.py:747-755`).
- There is no per-database process lock or exclusive unique staging-file allocation around the download/install sequence.

### Reproduction scenario

Run two independent application/CLI processes, or two updater calls, against the same `master.db` path at the same time. Each process can unlink or open the same staging path while the other still has an active download. On POSIX systems, unlinking an open file can detach the first writer's inode while a second file is created at the same pathname; later validation or replacement can then act on the other writer's file. On Windows, the second process may instead fail when it tries to unlink or open a staging file held by the first. The fixed metadata temporary path has the same cross-process collision risk.

### Impact

Concurrent updates can fail nondeterministically, validate or promote another process's staging file, or leave the installed database and its metadata sidecar out of sync. The existing atomic replace protects the final path from an ordinary partial write, but it does not make a shared staging pathname safe for concurrent writers.

### Recommended remediation

- Serialize updates per canonical database path with a cross-process lock.
- Use exclusive, unique staging files in the destination directory (for both the database and metadata sidecar).
- Bind the final database and metadata to the same update attempt and clean up only that attempt's staging files.
- Add a concurrency regression test with two updater instances targeting the same database path.

### Resolution — PR #101 (release 1.0.61)

The PR adds a per-canonical-path thread/process lock around both the complete `ensure_latest()` lifecycle and direct downloads. It replaces fixed download, adoption, and sidecar temporary names with exclusive unique staging files. Metadata is staged before DB promotion; a sidecar promotion failure restores the previous DB from its last-good backup (or removes the newly installed DB when there was no prior DB). Regression tests spawn two independent processes through the real `download_and_install()` API and assert serialization plus DB/sidecar SHA-256/version agreement, and inject a metadata-promotion failure to verify rollback.

**Resolution evidence:** exact-head commit `5f94d8995d7b2f8221e8995eb42c981f4f016566` passed the Windows and Ubuntu validation jobs in [workflow 47177918080](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47177918080), with 443 tests passing on each platform (one GUI-display skip each). PR #101 carries this fix into release 1.0.61; recheck its merge state against live GitHub before treating the main branch as updated.

---

## Dead-code assessment

No production module or function was proven dead in the reviewed execution paths, so this PR proposes no deletion. The repository's engineering history also records a prior launcher/compatibility review that retained `priconne_asset_extractor.py`, `kyouka_asset_explorer.py`, `pae_gui.py`, `example.py`, and the listed launch scripts because none had been proven dead.

This is not a claim that a complete whole-program dead-code proof has been performed. Tkinter callback wiring, package exports, compatibility APIs, and dynamic imports make simple text-reference counts insufficient. A future dedicated pass should run AST-aware unused-symbol tooling with an explicit allowlist for public APIs, GUI callbacks, entry points, and compatibility modules, then verify candidates against tests and launch workflows before deletion.

---

## Existing safeguards observed

The reviewed paths already contain useful protections that should be preserved:

- The regular asset downloader uses bounded retries/timeouts, unique temporary files, declared-size and optional MD5 checks, and atomic replacement.
- Manifest-derived output paths are checked for traversal and resolved symlink escapes.
- Master DB requests require HTTPS, reject embedded credentials and non-public DNS destinations, pin the validated address, preserve TLS hostname verification, and re-check redirect targets.
- Downloaded Master DB files are checked as SQLite databases and validated against required tables/columns before activation.
- Unity text traversal and parser diagnostics apply explicit depth/node/sample bounds.

These controls do not mitigate the three findings above.

## Validation and limitations

- Source review baseline: `main` commit `20359c6f6011480fbd0b380a764c10cd72c5f7b5`.
- The latest main validation workflow completed successfully on both `windows-latest` and `ubuntu-latest` in [run 47035605162](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47035605162). This is baseline CI, not a test run of this report branch.
- Local test execution was not possible in this session: the runtime could not resolve `github.com` for a repository clone. No claim is made that the test suite was run locally or that the partial-output scenario was dynamically reproduced.
- No real game asset or Master DB sample was downloaded or modified during this read-only review.
- The audit focused on the data-safety paths and relevant callers/tests. It is not a line-by-line review of every GUI and metadata-catalog function across the entire repository.
- This report PR changes documentation/version metadata only; application source and runtime behavior are unchanged. The PR's exact-head GitHub Actions results must be checked before merge.
