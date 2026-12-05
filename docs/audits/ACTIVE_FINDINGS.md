# Active findings and residual risks

**Reviewed baseline:** Kyouka 1.0.96 · `main` `f50f46387db6501afbb4da62b8e4e5aeed92a02e` (stacked after PR #137)  
**Review date:** 5 December 2026

This is the current disposition of findings from the 3–4 December source/security audits. It replaces the old reports as the actionable index. The full reports remain unchanged in [archive](archive/2026-12-03-04/).

## Current actionable findings

**Confirmed unresolved P1/P2 findings from the archived reports:** none.

| Item | Current classification | Evidence / next action |
|---|---|---|
| PRESET-01 — cross-process User Preset read/modify/write race | **Confirmed P2; fix proposed in PR #137** | `src/preset_store.py` protected save/delete only with a process-local `threading.RLock`; concurrent instances could silently overwrite each other's changes. PR #137 adds a persistent OS-backed transaction lock and a spawn-based regression test. |
| MANIFEST-01 — malformed top-level asset-manifest row aborts parsing | **Confirmed P2; fix proposed in stacked PR** | `src/manifests/asset_manifest.py` converted the size field using bare `int(size)`, unlike the shared `parse_manifest_row` path used by asset/sound/movie manifests. A single non-numeric size raised `ValueError` and aborted loading the entire manifest index. The proposed fix logs and skips malformed/negative-size/empty-path rows and retains valid rows. |
| INV-01 — Asset Inventory accepts stale local bundle index after same-size byte changes | **Confirmed P2; fix proposed in stacked PR** | `src/dataminer.py` passed local SHA-256 to the content-profile cache but not to `AssetInventory.contains_bundle` / `has_current_text_scan`. Without manifest MD5, a same-size local replacement could leave Unity object and Japanese-text search results marked current. The fix compares the measured local SHA-256 at every inventory reuse decision; legacy rows without a digest are re-indexed. |
| DB-01 — Master DB sidecar SHA-256 is not checked before update decisions | **Confirmed P2; fix proposed in stacked PR** | `src/db_updater.py::_needs_update` previously compared version, ETag, and file size but ignored the SHA-256 written at installation. A valid SQLite file modified in place without changing its size could therefore be treated as current when remote metadata was unchanged. The proposed fix verifies the recorded digest before accepting the local database as current. |
| VERSION-01 — decimal CDN version cache values are silently truncated | **Confirmed P3; fix proposed in stacked PR** | `src/version_finder.py::_load_version_cache` previously called `int(value)` for every non-boolean JSON value. A malformed decimal such as `10070000.9` became `10070000` and could be trusted as a cached CDN version while offline. The fix accepts only native integers or digit-only strings and keeps positive-value validation. |
| CACHE-01 — concurrent BundleContentIndex writers collide and lose cache entries | **Confirmed P3; fix proposed in PR** | `src/bundle_content_index.py::save` used one fixed `.tmp` path and replaced the entire JSON snapshot from each instance's stale in-memory copy. Concurrent Kyouka processes could collide on the temporary file or silently discard another process's newly indexed cache entries. The proposed fix adds a persistent inter-process lock, unique temporary files, merge-on-write of pending keys, and a spawn-based regression test. |

| Item | Current classification | Evidence / next action |
|---|---|---|
| PRESET-01 — cross-process User Preset read/modify/write race | **Confirmed P2; fix proposed in PR** | `src/preset_store.py` protected save/delete only with a process-local `threading.RLock`. Two Kyouka instances could read the same snapshot and atomically replace the file in succession, silently dropping the other instance's saved or deleted preset. The proposed fix adds a persistent OS-backed transaction lock and a spawn-based regression test. |

No confirmed, unresolved P1/P2 defect from the archived audit set is currently being carried as an open bug. A separate current-main source review identified the actionable issue below. The remaining items are limitations or conditional monitoring notes, not confirmed defects:

| Item | Current classification | Evidence / next action |
|---|---|---|
| KDB-02 — case-folded CDN path identity | **Conditional monitor only** | The checked snapshot covered 49 manifests / 113,428 rows and found no case-insensitive collisions. Do not change stored identity or migration rules unless a real, platform-pinned collision is found. |
| KSA-07 — UnityPy internal memory use | **Known boundary; not a reproduced defect** | PR #94 added application-level object/text/payload budgets and bounded inspection concurrency. UnityPy's initial load, internal decompression/page caches, and one TypeTree materialization are outside those application-level budgets. Only reopen with representative real-bundle RSS/time evidence. |
| Story parser breadth | **Partial capability / planned validation** | Three committed Windows JP Story samples pass integrated UnityPy, parser, and inventory acceptance. This does not prove every command semantic or Story family. Track additional samples and command-specific behavior under the active source-map work, not as an old audit bug. |

## Resolved findings

| Finding | Resolution | Current disposition |
|---|---|---|
| F-01 — partial converter outputs could suppress retry state | PR #92 (1.0.57) | Resolved: converter outputs are staged and promoted only after success; partial outputs are discarded on failure/cancellation. |
| F-02 — Master DB download lacked a hard size ceiling | PR #90 (1.0.56) | Resolved: 512 MiB application ceiling, enforced on declared and streamed size. |
| F-03 — concurrent Master DB updates shared staging names | PR #101 (1.0.61) | Resolved: per-path process lock and unique staging; promotion/rollback protected. |
| KSA-01 — CLI could report success after conversion failure/cancellation | PR #84 (1.0.48) | Resolved: failures return non-zero; cancellation returns 130. |
| KSA-02 — unknown-size media cache/transfer integrity | PR #89 (1.0.54) + PR #95 (1.0.60) | Resolved at the application transfer layer: normal Skip re-fetches unverifiable unknown-size/no-digest cache entries; sound/movie transfers have bounded configurable ceilings. |
| KSA-03 — AWB glob patterns misread literal filename brackets | PR #85 (1.0.49) | Resolved: output discovery uses literal prefix/suffix matching. |
| KSA-04 — cancellation did not stop active converters | PR #92 (1.0.57) | Resolved: cancellation reaches active process trees; partial output is staged and discarded safely. |
| KSA-05 — failed-task queue could lose concurrent updates | PR #91 (1.0.55) | Resolved: cross-process queue transaction lock. |
| KSA-06 — inventory migration materialized all old rows | PR #93 (1.0.58) | Resolved: bounded streaming batches. |
| KSA-07 — ordinary inspection accumulated unbounded application records | PR #94 (1.0.59) | Application-level mitigation implemented; UnityPy-internal allocation boundary remains as above. |
| KSB-01 — DB-derived CYSP paths could escape the asset root | PR #86 (1.0.51) | Resolved: identifier validation and resolved-path containment checks. |
| KSB-02 — TruthVersion detection did not promptly honor cancellation | PR #88 (1.0.53) | Resolved: bounded cancellable probes and truthful GUI cancellation outcome. |
| KSB-03 — Story PRINT concatenation had quadratic cost | PR #87 (1.0.52) | Resolved: fragments are accumulated and joined once per block. |
| KDB-01 — Delta state transactions were not process-serialized | PR #117 (1.0.74) + PR #120 (1.0.77) | Resolved: cross-process transaction lock; Windows initialization race removed. |
| KDB-03 — content-profile cache ignored changed payload identity | PR #118 (1.0.75) | Resolved: cache identity uses manifest content MD5 or local SHA-256; raw assets are retained when classification is uncertain. |
| H-01 — Quick Guide construction failed on a tuple label padding value | PR #83 (1.0.47) | Resolved: classic `tk.Label` receives scalar padding; spacing is applied by layout manager. |

## Deferred idea, not a bug

- **P-HELP-01 — external editable Quick Guide:** an optional content-maintenance proposal, not a confirmed defect or current roadmap commitment. Its original proposal is archived. Reopen only if the Project Lead prioritizes externalized/localized guide content.

## Audit rule

Before adding a new finding:
1. Reproduce or source-verify it against current `main`.
2. Check whether an existing PR already resolved it.
3. State evidence, affected versions, impact, and the smallest regression test.
4. Add only unresolved, actionable work here. When fixed, record the resolving PR and leave the full original report in the archive.
