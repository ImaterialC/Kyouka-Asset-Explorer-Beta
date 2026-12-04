# Source Audit — CDN Content-Index Cache Freshness (2026-12-04)

## Audit identity

- Repository: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta
- Exact source baseline: `main` at `fa19eb52e7907dc53beb1f9e5351226df32bda79`, application version **1.0.70**.
- Scope: CDN manifest identity, the persistent Unity content-classification cache, preview-time reinspection, download-time classification, and relevant regression coverage.
- Method: read-only source/test inspection. No application code was changed; no live CDN manifest reproduction or UnityPy runtime test was performed.
- This is a focused audit, not a claim that the whole application is defect-free.

## Executive summary

| ID | Severity | Evidence | Finding |
|---|---:|---|---|
| KDB-03 | S2 | SOURCE-VERIFIED DESIGN GAPS; LIVE TRIGGER CONDITIONAL | Preview could inspect a stale same-size local bundle without verifying manifest MD5 and cache its old classification before inventory integrity rejected it. Separately, the content-cache key omitted manifest MD5, so an existing classification could survive a changed manifest identity. | Implemented in [PR #118](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/118), merged as 1.0.75. Exact-head Windows/Ubuntu CI passed 464 tests on each platform (one skipped each); post-merge main CI passed on both platforms. A pinned real CDN trigger remains unverified. |

The dangerous outcome is not merely a stale label. In the content-filter pipeline, a stale non-matching cache entry can cause a newly downloaded raw bundle to be deleted.

## KDB-03 — S2: Content-classification cache can outlive a changed CDN payload

**Evidence classification:** Both unsafe source paths are verified directly in source. Production impact requires a manifest update whose payload differs while the old local file still has the same expected size; the additional cache-key collision path requires the same path, pool token, and size with changed manifest MD5. A pinned real manifest sample is still needed to establish occurrence.

### Affected code

- `src/bundle_content_index.py:109-115` — `BundleContentIndex._key()` identifies an entry using the case-folded pool token and case-folded raw path; it receives no manifest content MD5.
- `src/bundle_content_index.py:137-146` — `lookup()` validates only the stored size after resolving that key.
- `src/bundle_content_index.py:165-181` — `store()` persists the classification under the same key, with size and summary but no manifest MD5.
- `src/dataminer.py:1455` — preview reads the content cache using only pool token, size, and raw path.
- `src/dataminer.py:1461-1470` — the separate AssetInventory lookup does include manifest content MD5, so it can correctly recognize a changed manifest identity even when the content cache does not.
- `src/dataminer.py:1495-1514` — preview treats an existing local bundle as current when its size matches the manifest size; it does not verify the manifest MD5 before inspection.
- `src/dataminer.py:1515-1533` — preview stores the newly inspected content summary before `AssetInventory.index_bundle()` performs its local MD5 verification. If inventory indexing then rejects stale bytes, the already assigned content summary is not rolled back.
- `src/dataminer.py:1505-1533` — when an older content-cache entry exists, the freshly inspected classification is not used to replace it because assignment is guarded by `if content is None`.
- `src/dataminer.py:2731` and `2859-2938` — the download pipeline repeats the same cache lookup and uses that result to decide whether the selected bundle matches the requested content profile.
- `src/dataminer.py:2953-2966` — a newly downloaded bundle classified as non-matching is removed from the output directory.
- Relevant tests: `tests/test_dataminer_content_preview.py` covers stale inventory scanner versions and stale local-size handling, but has no regression for a changed manifest content MD5 with an unchanged content-cache key.

### Why the identity is insufficient

Kyouka deliberately stores three different values:

1. CDN pool token — used to construct the CDN URL.
2. Manifest field-2 content MD5 — expected byte-level digest supplied by the manifest.
3. Actual local MD5/SHA-256 — measured from the downloaded file.

The content cache currently uses only the first value plus the raw path and expected size. It therefore does not have the same freshness boundary as AssetInventory, which checks the manifest MD5.

A size match is not proof that two payloads are identical. If the CDN keeps the same path and pool token while publishing a different same-size payload, the old content summary can be returned for the new manifest row.

### Triggering scenarios

**A. Stale local file is inspected during preview, even when the content cache is empty**

1. A local bundle from the previous CDN version has size `N` and bytes with MD5 `M1`.
2. A later manifest entry has the same expected size `N` but a different content MD5 `M2` (the pool token may change or remain the same).
3. Preview has no valid content-cache entry, or the inventory says the current manifest identity/text scan is missing. `local_is_current` checks only `stat().st_size == bundle.size`, so it treats the old local bytes as current.
4. Preview inspects the stale local bytes and stores their classification in `BundleContentIndex` before `AssetInventory.index_bundle()` validates the local MD5. The inventory call then rejects the stale bytes, but the content-cache write and in-memory `content` value are not rolled back.
5. The filter decision can therefore be made from the previous CDN version's classification and omit the newly relevant bundle from the preview.

**B. Existing content-cache entry survives a changed manifest MD5**

1. A previous manifest entry has path `a/example.unity3d`, pool token `T`, size `N`, and content MD5 `M1`. Its cached Unity classification says it does not contain Story/Text content.
2. A later manifest still reports the same path, pool token `T`, and size `N`, but reports content MD5 `M2` and the payload now contains a relevant Story/TextAsset.
3. `BundleContentIndex.lookup(T, N, path)` returns the old classification because its key and size still match.
4. AssetInventory can detect that `M2` is not the previously indexed manifest identity and request a rescan. However, preview only replaces the content-cache value when the old lookup was `None`; the old non-`None` summary remains authoritative.
5. In the full content-filter pipeline, the new raw file can be downloaded and inspected, but the later cache lookup still returns the old summary. The fresh `scan_result` is likewise only stored when `content is None`.
6. If the old summary says the bundle does not match the selected profile, the pipeline can delete the just-downloaded raw file at `src/dataminer.py:2953-2966`.

### Impact

- Preview can inspect previous-version local bytes as though they were current when only the file size matches, and can omit a newly relevant CDN resource from the selectable target list.
- Content-profile filtering can use an obsolete classification even after the inventory scanner has re-inspected the bundle.
- A current raw CDN file can be removed because a stale cache says it has no relevant content.
- This can directly undermine Kyouka's primary responsibility: reliably discovering and retaining the original CDN source for downstream asset-swap preparation.

### Recommended remediation

- Verify the local file's manifest MD5 before any preview-time Unity inspection. A size match alone must never authorize classifying or indexing a local file as the current CDN object.
- Extend the content-cache identity and stored entry with manifest field-2 content MD5. Make `lookup()` reject an entry when the current manifest MD5 differs. Keep pool token, manifest MD5, and locally measured hashes semantically separate.
- When inventory freshness requires reinspection, replace the cached classification with the fresh scan result regardless of whether an older cache entry existed. Only persist the new classification after the inspected bytes have passed current-manifest integrity verification; roll back or discard the classification if verification fails.
- When manifest MD5 is absent, use a verified local digest as a cache freshness signal; do not treat size alone as content identity.
- Do not delete a newly downloaded raw bundle based on a classification whose identity has not been validated against the current manifest entry and exact local bytes. Prefer retaining the raw file and reporting an uncertain classification.
- Add regression tests for: same path/token/size with changed MD5; stale cache says non-match but current scan says Story/Text; preview includes the changed target; pipeline retains the current raw file; and a failed integrity check never promotes stale local bytes into the current cache.
- Run focused tests, full suite, and exact-head Windows/Ubuntu CI after implementation.

### Related identity note

`BundleContentIndex._key()` also case-folds the raw CDN path. This is another use of the same path-normalization risk recorded as KDB-02 in [PR #111](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/111): case-distinct CDN paths can share a local cache key. The real-manifest condition remains unverified. The new KDB-03 finding is separate: even with an identical exact path, a changed manifest MD5 is not part of the cache identity.

## Validation and limitations

- Inspected current `main`, relevant source functions, and targeted tests at the exact baseline above.
- Verified that AssetInventory's freshness check accepts manifest MD5 while BundleContentIndex's key/lookup do not.
- Verified the control flow that can retain an old non-matching summary after a rescan and remove a newly downloaded bundle.
- No live CDN row proving the same pool token/path/size with a changed MD5 was available in this audit. Do not claim this exact trigger has been observed in production.
- No UnityPy runtime scan or application test suite was executed. This PR is documentation-only and does not fix KDB-03.


## KDB-03 remediation follow-up — PR #118 merged

The source findings above remain the historical 1.0.70 audit baseline. Candidate PR #118 addresses both unsafe paths while preserving the distinction between CDN pool token, manifest field-2 MD5, and measured local bytes:

- `BundleContentIndex` format v3 includes manifest content MD5 in the cache identity. When that field is absent, lookup/store require the exact local SHA-256. Pool token + path + size alone can no longer create or hit a profile entry.
- Existing format-v2 cache files are ignored and rebuilt. Their entries lack a trustworthy content-freshness digest, so silently migrating them would preserve the original flaw.
- Preview and download-time inspection verify local size and manifest MD5 before scanning, then verify the same size/MD5/SHA-256 tuple again after scanning. A changed file or failed verification cannot promote a classification.
- A successful fresh scan replaces an older classification even when the old entry was non-matching. Inventory indexing is completed before the refreshed cache entry is stored.
- If inspection or integrity verification is uncertain, the raw bundle is retained and is not deleted based on an unverified classification.
- Regression coverage includes changed manifest MD5 with unchanged path/token/size, same-size stale local bytes, cache identity without manifest MD5, scanner refresh replacing an image-only classification with text content, and a newly downloaded raw bundle remaining present after that refresh.

This follow-up records the merged implementation in PR #118. No pinned production CDN row demonstrating the conditional live trigger has been added; do not upgrade the production-occurrence claim.
