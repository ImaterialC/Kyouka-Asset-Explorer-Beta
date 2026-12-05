# Active findings and residual risks

**Reviewed baseline:** Kyouka 1.0.97 · `main` `372e63e8d7f0d82a46c456466af10480e6353a7d` (after PRs #137–#143)  
**Review date:** 5 December 2026

This is the current disposition of findings from the 3–4 December source/security audits. It replaces the old reports as the actionable index. The full reports remain unchanged in [archive](archive/2026-12-03-04/).

## Current actionable findings

**Confirmed unresolved P1/P2 findings from the archived reports:** none.

## Residual risks and conditional monitors

The following entries are documented limitations or conditional monitoring notes, not actionable defects:

| Item | Current classification | Evidence / next action |
|---|---|---|
| KDB-02 — case-folded CDN path identity | **Conditional monitor only** | The checked snapshot covered 49 manifests / 113,428 rows and found no case-insensitive collisions. Do not change stored identity or migration rules unless a real, platform-pinned collision is found. |
| KSA-07 — UnityPy internal memory use | **Known boundary; not a reproduced defect** | PR #94 added application-level object/text/payload budgets and bounded inspection concurrency. UnityPy's initial load, internal decompression/page caches, and one TypeTree materialization are outside those application-level budgets. Only reopen with representative real-bundle RSS/time evidence. |
| Story parser breadth | **Partial capability / planned validation** | Three committed Windows JP Story samples pass integrated UnityPy, parser, and inventory acceptance. This does not prove every command semantic or Story family. Track additional samples and command-specific behavior under the active source-map work, not as an old audit bug. |

## Resolved findings

| Finding | Resolution | Current disposition |
|---|---|---|
| PRESET-01 — cross-process User Preset read/modify/write race | PR #137 (1.0.91) | Resolved: persistent OS-backed transaction locking now serializes preset read/modify/write operations across processes; spawn-based regression coverage. |
| MANIFEST-01 — malformed top-level asset-manifest row aborts parsing | PR #138 (1.0.92) | Resolved: malformed, negative-size, short, and empty-path rows are logged/skipped individually; valid rows remain loadable. |
| VERSION-01 — decimal CDN version cache values are silently truncated | PR #139 (1.0.93) | Resolved: version cache accepts positive JSON integers or digit-only strings and rejects booleans, floats, null, and malformed values. |
| DB-01 — Master DB sidecar SHA-256 is not checked before update decisions | PR #140 (1.0.94) | Resolved: active database bytes are verified against a recorded sidecar digest; malformed digests, read failures, and mismatches require refresh, while legacy no-digest sidecars remain supported. |
| INV-01 — Asset Inventory accepts stale local bundle index after same-size byte changes | PR #141 (1.0.95) | Resolved: production inventory-reuse checks compare the current local SHA-256; same-size bundle replacement invalidates the object/text scan, including when manifest MD5 is absent. |\n| INV-02 — metadata-only inventory scan could commit worker results against changed local bytes | PR #144 (1.0.99) | Resolved: the metadata-only path compares pre/post inspection integrity, and `index_bundle` enforces the pre-inspection SHA-256 again at commit time; regression tests cover same-size replacement during the worker and digest mismatch before commit. |
| CACHE-01 — concurrent BundleContentIndex writers collide and lose cache entries | PR #142 (1.0.96) | Resolved: cache writes use a persistent inter-process lock, merge pending entries into the latest snapshot, and atomically replace from a unique temporary file. |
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
