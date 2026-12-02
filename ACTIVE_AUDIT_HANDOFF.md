# Active Maintainer Audit — Recovery Handoff

> **LIVE OVERRIDE — checked 2026-12-03.** This block is the authoritative current snapshot. Older per-PR SHA/CI notes below are historical; re-query GitHub before relying on them.

## Current live repository and PR snapshot

- `main` is still `70476bd7304d1393ac38a40ee9f61de09aba31ac` (PR #38 merge), and `src/__init__.py` reports **1.0.19**.
- No PR #39–#57 is merged. All are currently open Drafts.
- PR #39: `fix/manifest-delta-help-ux`, head `e9155e4b02c66d374ec4f62b155bf9e5f9ea7a83`, base `main`; candidate version **1.0.20**.
- PR #40: `audit/reliability-path-safety`, head `8c49083b31ae1d270cf98d3f64895bbbbb4d80ed`, base PR #39 head `e9155e4b02c66d374ec4f62b155bf9e5f9ea7a83`; candidate version **1.0.21**.
- PR #41–#54 are parallel branches still based on the current main SHA `70476bd7304d1393ac38a40ee9f61de09aba31ac`. Their live heads are:
  - #41 `12dfe261f9c3b2f8bb198e9540f62aa02ebde317`
  - #42 `d42e6b22478054091747319f177687f4a7c764bb`
  - #43 `565c6ff38221ae965ddd512c5f6d13c66c86385f`
  - #44 `b97a88600c4eb70d3183077a6d5cda78cf87d40f`
  - #45 `94c0f637e3f7bc833d7cef969176cde4534d9405`
  - #46 `5502b9e06d780637f3e777718c129d02d5ef920b`
  - #47 `a2912deec3b5460f40c5700a8ff6bb43754299a0`
  - #48 `c2c7ec27b5d418446ba9f1c14688ab9012373efb`
  - #49 `6f32318e6c53347ceea9a5b122b615820b3b7f2f`
  - #50 `674aba47a9fe66759268f0d72e632e7dbd7773f0`
  - #51 `2814666fe8c3e44deaa6f0bc7c00edde2cb3300c`
  - #52 `fb4fe30e314d73ef4c2113fba6095468fbd9264d`
  - #53 `6741974d0ea80956fff8507e2024b492b58de585`
  - #54 `bf1dfba82bc961ab239039edd7e46e231b45ef96`
- PR #55: `fix/lazy-unity-object-metadata`, base PR #40 head `8c49083b31ae1d270cf98d3f64895bbbbb4d80ed`; Draft, no version reserved. The lazy-path safety test correction is commit `0e3ea6633212f8b3f9e1b57ca84baef6aa88b3cc`; the code/test state subsequently passed Ubuntu and Windows CI. Re-query live head before promotion; it inherits PR #40's candidate source version.
- PR #57: `fix/windows-output-path-safety`, base PR #55 branch head `0fd940f7fb5dcd16bbc28ae8d58604a5a11cc695`; Draft, no version reserved. It rejects Windows-invalid and reserved-device path components both in the shared resolver and for Unity object fallback filenames without container metadata.

### PR #55 CI failure and correction

- CI on the prior PR #55 head `378a048239b53fd6b5a1e704ea6a8c300573a670` failed on both Ubuntu and Windows. Compile, GUI import, and UnityPy setup passed; 312/313 tests passed.
- The only failure was `test_unity_container_path_cannot_escape_output_root` at `tests/test_path_safety.py:90`: it expected `BundleFile(...)` construction to raise. That expectation was obsolete after PR #55 made construction lazy. The safety check is intentionally performed when `BundleFile.path` is requested, before extraction creates/writes the destination.
- Corrected the test to instantiate the lazy wrapper and assert that reading `bundle_file.path` raises `ValueError`. Commit: `0e3ea6633212f8b3f9e1b57ca84baef6aa88b3cc`.
- The `0e3ea663` path-test correction is included in the branch. Push workflow [#46952381588](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46952381588) for code/test state `97c8c8c` passed on Ubuntu and Windows, with 313 tests on each platform. Later handoff-only updates do not alter production/test code; re-query the live branch before promotion.
- Still required before merge: profile a representative large game AssetBundle, verify UnityPy container-index/peek-name behavior across supported versions (retain fallback), and manually confirm extraction paths and corrupted-object handling.

### PR #56 — Harden CYSP animation count parsing and bounds

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/56
- Branch `fix/spine-animation-count-overflow`, head `e7e2d1851cbdce7daf6bfc7aae7bc82b99c8a7f2`; base PR #45 branch `fix/spine-base-cache-scope`, head `94c0f637e3f7bc833d7cef969176cde4534d9405`. Draft, mergeable, and stacked.
- Evidence: the [Princess Connect CYSP-to-Skel Q&A, Section 05](https://github.com/IZH318/Priconne_cysp_To_skel/blob/main/Priconne%20cysp%20To%20skel%20QNA.md) documents a one-byte 0–255 animation allocation limit and warns that groups above 255 fail, while noting that exact behavior beyond the boundary was not fully characterized.
- Both former `& 0xFF` write sites are replaced with checked encoding. The count reader rejects truncated varints, a continuation bit on byte five, 32-bit overflow, and decoded negative counts; malformed file-level errors identify the .cysp filename.
- Tests cover base and combined counts at 255/256, malformed/truncated/overlong varints, negative counts, and source-file diagnostics.
- Exact-head push workflow [#46953141505](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46953141505) passed on Ubuntu and Windows; each job ran 296 tests. Keep Draft until #45 is merged, the branch is synchronized to main, CI reruns, and generated output from a real game CYSP set opens in the target viewer/runtime.

### PR #57 — Reject Windows-invalid output path components

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/57
- Branch `fix/windows-output-path-safety`, validated code/test head `1931635e68a8f7ea082d27817c1ba840450bab32` (later branch commits only update this handoff); base PR #55 branch `fix/lazy-unity-object-metadata`, head `0fd940f7fb5dcd16bbc28ae8d58604a5a11cc695`. Draft and mergeable at last check.
- The shared path resolver now validates every Windows path component and rejects reserved device names (including extensions and superscript COM/LPT variants), trailing ASCII dot/space, invalid Windows filename/control characters, and ADS colons. It no longer strips the entire path string.
- A follow-up code review found that `BundleFile.path` had a no-container fallback which bypassed the shared resolver. This PR also adds `validate_output_path_component()` and checks the fallback filename without changing its established parent path; explicitly selected local inputs remain unaffected.
- Tests cover unsafe/safe components plus both branches of Unity output naming: a no-container `CON` asset is rejected and an ordinary name retains its expected output path.
- Exact code/test head [#1931635](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/commit/1931635e68a8f7ea082d27817c1ba840450bab32) passed push and pull_request workflow [#46954803879](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46954803879) on Ubuntu and Windows; both platforms ran 318 tests, including the fallback-name tests. Subsequent commits in this branch only record the already-passing CI result in LEDGER/handoff; no production code or tests changed.
- Keep Draft until exact-head CI and representative GUI/CLI checks pass. PR #57 is stacked on #55 and must be synchronized after #55 merges. No patch version is reserved.

### PR #49 — HTTPS redirect policy and declared-size Master DB streaming

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/49
- Branch `fix/master-db-https-redirects`, latest head `6f32318e6c53347ceea9a5b122b615820b3b7f2f`, base `main`; Draft and mergeable at last check. The code change is commit `cd0b3ff498db310cea7ec9b99af2226db04bf8a0`, regression tests are `3cd9efd84e78ce1cbfdc0a58090e252dc8b45776`, and final branch commit `6f32318e` adds only `LEDGER.md` documentation.
- HTTPS policy: validates direct and redirect URLs as HTTPS with a hostname and no URL userinfo; rejects HTTPS→HTTP downgrade while preserving cross-host HTTPS redirects for signed provider/CDN URLs.
- Streaming size correction: `download_and_install()` previously wrote all response bytes, then compared the total to Content-Length. It now calculates the cumulative size before each write and aborts if the next chunk would exceed the declared size. Expected size comes from HEAD metadata when present, otherwise GET Content-Length. The existing end-of-stream short-download check remains.
- Regression test covers both HEAD-declared and GET-only Content-Length. It verifies the original valid local master.db remains byte-for-byte unchanged, and no temporary download or backup file is left after an overrun.
- Exact code/test push workflow [#46956343048](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46956343048) passed Ubuntu and Windows, 290 tests per OS. Latest head `6f32318e` is one docs-only commit after the tested code/test head; compare confirmed only `LEDGER.md` changed after `3cd9efd`.
- Residual size risk: when neither HEAD nor GET supplies a positive declared size, the stream still has no absolute cap. Do not set an arbitrary cap; first establish a realistic legitimate database size envelope from actual provider snapshots.
- Residual SSRF: HTTPS downgrade is blocked, but any HTTPS hostname/port is accepted, including loopback/private destinations and hostnames resolving internally. The updater sends only User-Agent (no auth/cookie credentials), so this is conditional blind SSRF/reachability if the selected custom provider or default provider redirect is malicious/compromised. User-selected private custom endpoints may be intentional.
- Do not add a string hostname/IP blacklist: DNS rebinding can change the address between validation and connection. A complete fix requires per-hop destination validation and connecting to the exact vetted IP while preserving TLS SNI/hostname/certificate validation. See OWASP SSRF guidance: https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html
- No SSRF destination-pinning change is included in PR #49. Keep Draft until the merge candidate is synchronized/retested, manual GUI/provider acceptance is completed, and the policy for custom private endpoints is explicit. No patch version reserved.

### Patch-version policy

- Every merged PR increments the patch component by exactly one (`1.0.x`), including docs/research-only PRs.
- Calculate the next patch from live `main` immediately before promoting the next PR to a final merge candidate; never reserve patch numbers on parallel Drafts.
- Update `src/__init__.py`, the README version header, and the `LEDGER.md` preamble together in that PR. Merge candidates sequentially and synchronize/retest the next branch after each merge.
- With main still at 1.0.19, #39's candidate is 1.0.20 and the currently stacked #40 candidate is 1.0.21. Recalculate if the merge order or main changes.


**Last updated:** 2026-12-03  
**Repository:** `ImaterialC/Kyouka-Asset-Explorer-Beta`  
**Scope:** Independent verification of Gemini, Grox, Perplexity, and Qwen reports plus GPT's PRs; corrective implementation and recovery handoff across PRs #39–#57.  
**Authority:** Current source, tests, GitHub PR heads, and exact-head CI. This document is a navigation and continuation record, not a substitute for source inspection.

## 1. Mandatory restart instructions

A new AI agent must:

1. Read `AGENTS.md` and `AI_INDEX.md`.
2. Read this file, then inspect the live PR #39–#49 metadata and head SHAs. Do not assume the SHAs below are still current.
3. Read the relevant `LEDGER.md` sections: Section 27 (PR #39/Delta profile), Section 28 (PR #40 reliability), and Sections 29–33 (PR #41–#49 follow-up fixes). Check the actual headings if sections have been renumbered.
4. Inspect the current code and tests named below. Do not rely on this conversation or earlier AI reports as evidence.
5. Never merge a PR simply because its CI is green. Manual Windows acceptance remains an explicit gate.

## 2. PR dependency and verified Git state at handoff

- `main` base for PR #39: `70476bd7304d1393ac38a40ee9f61de09aba31ac` (PR #38 merge; application 1.0.19).
- PR #39: [Fix manifest CDN handoff, add Delta review, and simplify Help](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/39)
  - Head branch: `fix/manifest-delta-help-ux`
  - Audited starting head: `3d34b5987a5149510ebb7ab8530d83117ffbb638`
  - Corrective commit: `de3d3c80884b2e2c589ba504d2311d6950553db0`
  - Exact-head Actions run [#46928412342](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46928412342): Ubuntu and Windows passed.
  - Base: `main`
  - State at inspection: open, Draft, not merged.
- PR #40: [Audit and harden path handling, Delta identities, and DB refresh](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/40)
  - Head branch: `audit/reliability-path-safety`
  - Audited pre-rebase head: `9e27c156520dae00356c97ef3c6b709e5840d8c4`
  - Rebase target: corrected PR #39 head `de3d3c80884b2e2c589ba504d2311d6950553db0`.
  - Current rebased head: `cd6bdaf616faa1990f90bb2d31a42b43ddb7efeb`.
  - Exact-head Actions run [#46929571659](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46929571659): Ubuntu and Windows both passed.
  - Base: `fix/manifest-delta-help-ux` (PR #39 branch)
  - State at inspection: open, Draft, not merged.

**Review order is fixed: #39 first, then #40.** PR #40 is intentionally stacked on #39. Inspect the current live compare after each PR #39 update. Do not retarget or merge either PR without re-evaluating the stack.

## 3. Corrective work recorded by this handoff

### PR #39 — Delta exact-target content profile

The audited starting code contained two connected defects:

1. `src/gui.py::_download_delta_selection()` referenced `BundleContentProfile.TEXT_STORY`, but the actual enum is `BundleContentProfile.TEXT_AND_STORY = "text_story"`. Confirmed in `src/bundle_content_index.py`.
2. After correcting that name, `Dataminer.download_cdn_assets()` still forced `BundleContentProfile.ALL` and passed `ALL` to `_run_pipeline()`. That silently discarded the Delta caller's translation-oriented profile.

The intended compatible contract is:

- A Metadata exact-target call that omits `content_profile` continues to use `ALL`, matching historical behavior for an explicit Metadata bundle selection.
- A caller may pass a validated `BundleContentProfile` enum or a valid profile string.
- Delta explicitly passes `BundleContentProfile.TEXT_AND_STORY` through both the unchanged-target and changed-target download legs.
- The effective profile is applied to a copy of RuntimeSettings; do not mutate the saved settings object.
- Unknown profile values fail before network access.

The corrective change was committed to the existing PR #39 head branch at `de3d3c80884b2e2c589ba504d2311d6950553db0`; Delta Review does not exist on main. Exact-head Ubuntu and Windows CI passed. Manual Windows GUI acceptance remains outstanding.

### Required regression tests

- `tests/test_metadata_asset_links.py`
  - Existing `test_download_api_routes_exact_objects_and_bypasses_unrelated_profile` must continue proving the omitted/default API profile is `ALL`.
  - New API test proves explicit `TEXT_AND_STORY` reaches both `settings.asset_content_profile` and `_run_pipeline(content_profile=...)`.
  - New invalid-profile test proves an unsupported profile is rejected before network access.
- `tests/test_gui_settings_and_presets.py`
  - New GUI handoff test executes the background task and asserts both Delta target paths hand the `text_story` profile to `Dataminer.download_cdn_assets()`.

### Validation state

The corrected PR #39 head `de3d3c80884b2e2c589ba504d2311d6950553db0` passed GitHub Actions run #46928412342 on Ubuntu and Windows (Python 3.12, UnityPy import, compileall, GUI import, and full unittest discovery). The added Dataminer API and GUI-handoff tests are included in that exact tested commit.

**Automated validation is green.** Manual Windows GUI acceptance is still required before merge.

## 4. PR #40 — reliability and path-safety audit, stacked on PR #39

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/40
- Branch: `audit/reliability-path-safety`.
- Base: `fix/manifest-delta-help-ux` (PR #39). This PR is intentionally stacked and must be reviewed after #39.
- Audited pre-rebase head: `9e27c156520dae00356c97ef3c6b709e5840d8c4`.
- Code/test merge commit: `cd6bdaf616faa1990f90bb2d31a42b43ddb7efeb`; first parent corrected PR #39 head `de3d3c80884b2e2c589ba504d2311d6950553db0`, second parent original PR #40 head.
- Fixes retained: Sound/Movie Delta targets prefer original `raw_path`; Master DB cached readers are closed before Windows file replacement; `_start_master_db_update()` connects `on_error=_error`; path containment covers untrusted manifest/container paths; VersionFinder sessions are worker-local.
- Failure-path test forces `DatabaseUpdater.ensure_latest()` to raise and verifies cleanup/status/error reporting.
- Current live PR #40 head: `acf3f38b964853e6c5cae0ae356dda6b46c56213`.
- Exact-head CI run [#46933879641](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46933879641) passed Ubuntu and Windows for that head, including documentation/handoff changes.
- Manual Windows acceptance remains required: successful and failed Master DB updates after Metadata has opened the DB; asset/audio/movie Manifest handoff; nested Unity extraction destinations; and Delta review.

## 5. Additional verified fixes opened after the PR #39 / #40 stack

### PR #41 — Preserve CDN Path in saved presets

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/41
- Branch: `fix/preset-cdn-path-persistence`
- Current exact head at this handoff: `12dfe261f9c3b2f8bb198e9540f62aa02ebde317`
- Base: `main`; PR remains Draft and unmerged.
- Confirmed defect: GUI saved `cdn_path_filter`, but `preset_store._normalize_preset()` discarded it. Reloading therefore invoked GUI fallback `*`, potentially broadening a user's intended CDN root.
- Fix: persist/normalize the field; accept only values exposed by the GUI (`*`, each supported root, and `v/|b/|s/`); legacy records without the field default to `*`; reject unsupported values instead of widening scope.
- Tests: single-root, combined-audio, legacy compatibility, and invalid-root rejection.
- Exact-head CI run [#46930163445](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46930163445) passed on Ubuntu and Windows.

### PR #42 — Preserve AssetBundle MD5 across failed retries

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/42
- Branch: `fix/assetbundle-retry-md5`
- Current exact head at this handoff: `a4869d67556bde16102a1068dda46eb6ddd7a50f`
- Base: `main`; PR remains Draft and unmerged.
- Confirmed defect: AssetBundle byte-level `content_md5` was used for initial downloads but was omitted from failed-task records and lost when retry logic reconstructed AssetBundle instances. The CDN pool token in `hash` is a different value and must never be treated as the byte-level MD5.
- Fix: retain `content_md5` in download/conversion failure records, and restore it through all AssetBundle retry constructors (failed download retry, conversion-only retry, and conversion fallback when the local raw file is absent/stale). Legacy records without the field remain compatible by using an empty digest.
- Tests: download-failure persistence + retry, conversion-fallback persistence + retry, and conversion-failure record persistence.
- Validation: initial exact head `b7671c9f6bd90fe9f20b71678f89b932a2a01ee3` failed two new tests because those tests called a fixture helper from another test class. This was a test-fixture defect, not a product-code failure. It was corrected in `a4869d67556bde16102a1068dda46eb6ddd7a50f` by writing the two JSON fixtures locally.
- Exact-head run [#46931069227](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46931069227): Ubuntu and Windows both passed (Python 3.12, UnityPy import, compileall, GUI import, and all unit tests).

### PR #43 — GUI control-event queue reliability

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/43
- Branch: `fix/gui-control-event-queue`
- Exact head: `565c6ff38221ae965ddd512c5f6d13c66c86385f`; base `main`; Draft/open/unmerged.
- Confirmed issues: the bounded activity queue could evict `done`/`error`/`version` control messages; a callback exception could prevent the next Tk poll from being scheduled.
- Fix: separate reliable control events into `queue.SimpleQueue`, keep bounded activity/log/progress events lossy, drain control last so completion/error state wins, isolate event exceptions, and reschedule polling in `finally`.
- Tests: saturated activity queue cannot evict completion, completion overrides stale progress, callback exception does not stop polling.
- Exact-head CI run [#46931679547](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46931679547) passed Ubuntu and Windows.

### PR #44 — Declared-size streaming guards

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/44
- Branch: `fix/streaming-download-size-guards`
- Exact head: `b97a88600c4eb70d3183077a6d5cda78cf87d40f`; base `main`; Draft/open/unmerged.
- Fix: check cumulative bytes before each file write in both the CDN downloader and Master DB updater; reject a chunk before writing if it would exceed a positive manifest/remote-declared size. Keep final exact-size checks, hash checks, atomic replacement, and temp cleanup.
- Tests: CDN and DB responses that exceed declared size are stopped before the over-limit chunk is written; prior destinations and temporary-file cleanup are checked.
- Exact-head CI run [#46932106572](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46932106572) passed Ubuntu and Windows.
- Residual: no absolute cap is enforced when there is no positive trusted size. A configurable per-kind hard limit remains a policy choice; do not invent one without reviewing legitimate large Unity bundles and Master DB sizes.

### PR #45 — Spine default-base cache scope

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/45
- Branch: `fix/spine-base-cache-scope`
- Exact head: `94c0f637e3f7bc833d7cef969176cde4534d9405`; base `main`; Draft/open/unmerged.
- Fix: move default-base buffer and animation counters from class-level storage to instance slots, preventing a new `Cysp2Skel` output-directory instance from inheriting another instance's bytes/counters. Keep unit metadata class cache as-is; its DB invalidation contract remains separate.
- Test: distinct output-directory instances get distinct default-base bytes and counters; repeat use within an instance rewinds/reuses its cached buffer.
- Exact-head CI run [#46932345796](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46932345796) passed Ubuntu and Windows.
- Residual: files changed inside the same output directory are not automatically revalidated while the same `Cysp2Skel` instance remains alive. Real Spine sample/extraction acceptance remains required.

### PR #46 — Reject truncated positive Story argument lengths

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/46
- Branch: `fix/story-parser-truncated-arguments`
- Current exact head: `5502b9e06d780637f3e777718c129d02d5ef920b`; base `main`; Draft/open/unmerged.
- Fix: preserve non-positive terminator behavior, but raise contextual `ValueError` when a positive command argument length exceeds the remaining buffer. This routes corrupt Story data through the existing `.raw` preservation/error path instead of allowing apparently successful partial JSON.
- Tests: truncated positive PRINT argument raises from raw and high-level deserialization; valid argument plus zero-length terminator remains accepted. Existing test now asserts the malformed `00 06 00 00 00 FF` payload is rejected.
- Previous failures were fixture mistakes: the first regression update over-escaped byte and regex literals, causing it to send ASCII `\\x00` instead of actual NUL bytes. Current head corrects both. Do not revert the intended strict malformed-length behavior.
- Exact-head run [#46932910171](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46932910171): Ubuntu passed; Windows was still running when this handoff was updated. Do not call PR #46 validated until Windows passes.
- Evidence boundary: only impossible positive lengths are covered; command layouts, speaker/TAG semantics, and real game Story binary compatibility remain unverified.

### PR #47 — Unity image-format path validation

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/47
- Branch: `fix/image-format-path-validation`
- Exact head: `5b7c63dcc64d72b6ace6f6af9d7e8a14c1c48fa7`; base `main`; Draft/open/unmerged.
- Confirmed issue: GUI had an allowlist, but CLI/config/API paths only added a leading dot. `BundleFile.name/path` appended the extension directly, so malformed values such as `.png/../../../outside` could add path components.
- Fix: shared `normalize_image_format()` accepts only `.png`, `.webp`, and `.jpg`; used at config load/save, CLI, GUI Settings, and final `BundleFile.extention` boundary. Invalid legacy config falls back only that field to PNG, preserving other settings; save/direct invalid use fails closed.
- Tests: malformed config preserves other settings, save rejects invalid format before write, supported/case-normalized values accepted and traversal/unsupported suffixes rejected.
- Exact-head CI run [#46932779184](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46932779184) passed Ubuntu and Windows.
- Manual UI/CLI conversion using PNG/WebP/JPG remains required.

### PR #48 — Mitigate spreadsheet formula injection in translation CSV/TSV

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/48
- Branch: `fix/translation-csv-formula-injection`
- Exact head: `c2c7ec27b5d418446ba9f1c14688ab9012373efb`; base `main`; Draft/open/unmerged.
- Confirmed issue: translation CSV/TSV writer sent user-controlled strings directly to `csv.DictWriter`. CSV quoting does not prevent spreadsheet programs from interpreting formula-like cell values.
- Fix: prefix string cells with an apostrophe when leading whitespace/control bytes or a BOM are followed by `=`, `+`, `-`, or `@`. Preserve numeric values, normal Japanese text, caller-owned source dictionaries, and JSON translation files.
- Tests: formula-like strings and leading whitespace/control/BOM variants in CSV/TSV; numeric and normal Japanese values unchanged.
- Exact-head CI run [#46933395554](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46933395554) passed Ubuntu and Windows.
- Residual: apostrophe-prefix is a spreadsheet-import mitigation, not a guarantee for every spreadsheet product/version. Test opening/importing in the spreadsheets actually used by the workflow.

### PR #49 — Reject HTTPS downgrade redirects for Master DB downloads

- PR: https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/49
- Branch: `fix/master-db-https-redirects`
- Exact head: `e7840b97ef471e37371075b2f1cc59cc513abedf`; base `main`; Draft/open/unmerged.
- Confirmed defect: settings required an HTTPS initial URL, but the standard urllib redirect policy could follow a redirect to HTTP. Direct `DatabaseUpdater(remote_url=...)` construction also bypassed settings-level validation.
- Fix: validate initial endpoints and redirect targets as HTTPS with host/no URL userinfo; use a redirect handler for both HEAD and GET which blocks non-HTTPS targets before following them, while still allowing cross-host HTTPS/CDN redirects.
- Tests: downgrade rejected, cross-host HTTPS allowed, direct HTTP construction rejected.
- Exact-head CI run [#46933678824](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46933678824) passed Ubuntu and Windows.
- Residual: this does not prevent a user-configured HTTPS hostname from resolving to a private address or DNS rebinding. Do not claim general SSRF prevention; private-IP policy is a separate decision.


- PR #39 and #40 remain a stacked pair; PR #41–#47 are separate PRs based on `main`.
- All nine PRs #39–#47 are still Draft/open/unmerged at the latest verified status. Do not merge automatically because CI passes.
- Manual Windows GUI acceptance is required for #39/#40 and #43; PNG/WebP/JPG manual conversion for #47; real Spine asset acceptance for #45; and real Story sample compatibility for #46.
- PR #46 is the only current PR in this set with an incomplete exact-head CI result at this handoff: Ubuntu passed; Windows still running.
- No PR in this audit has been merged yet. The user requires every merged PR to increment the 1.0.x patch version exactly once; see the sequential release-candidate policy below.

### Ordering and merge policy

- PR #39 and #40 remain a stacked pair; PR #41–#49 are separate PRs based on `main`.
- All eleven PRs #39–#49 are Draft/open/unmerged. No PR in this work has been merged, and no release or version bump has been made.
- Exact-head Ubuntu and Windows CI passes for all current PR heads #39–#49 as listed in this handoff.
- Manual acceptance is still required: PR #39/#40 manifest, Delta, nested-path and Master DB GUI workflows; PR #41 saved-preset round-trip; PR #42 actual failed/corrupt AssetBundle retry; PR #43 GUI completion/error/cancel behavior; PR #45 real Spine assets; PR #46 real Story samples; PR #47 PNG/WebP/JPG GUI/CLI conversions; PR #48 import/open in target spreadsheet applications.
- Never merge solely because CI is green. Keep PRs Draft until manual gates relevant to each change are satisfied.

## 6. Remaining verified and unverified backlog

The following issues are not fixed merely by merging PR #39–#47.

| Priority | Finding | Current status / next action |
|---|---|---|
| Medium | Delta translation export with a missing table | Current behavior is fail-closed, not a confirmed data-loss bug: exporter returns `(0, None)` before replacing the output, and GUI does not resolve pending rows when the path is `None`. Keep this behavior unless selective per-record resolution is designed. Add a regression test proving the existing file and all pending rows remain intact when one table is absent. |
| Medium | Master DB updater redirect/size trust boundary | PR #44 guards positive declared size and PR #49 blocks HTTPS-to-HTTP redirects, while allowing HTTPS CDN redirects. Still review private IPs/DNS rebinding, HEAD/GET metadata disagreement, and no-size responses. Reproduce before claiming general SSRF exploitability. |
| Medium | CSV/TSV formula injection | Mitigation implemented in PR #48: string cells beginning with formula markers after whitespace/control/BOM are apostrophe-prefixed in CSV/TSV only; numeric values and JSON exports remain unchanged. Actual spreadsheet application compatibility still needs manual checks. |
| Medium | Same-directory Spine cache file changes | PR #45 fixes cross-instance/output-directory cache reuse. It does not detect replacement of base files inside the same output directory while the same instance stays alive. Decide whether file signatures or explicit invalidation are needed. |
| Low/Medium | Absolute size cap for unknown-size CDN/DB responses | PR #44 guards declared sizes only. Any hard cap must be type/source-configurable and evidence-based; inspect genuine Unity bundle and Master DB size distributions before selecting values. |

Potential findings that are not yet confirmed: AWB multi-subsong overwrite collisions, SerializedFile path-ID collisions in Unity inventory, incorrect local-converter base paths, and SQLite cursor races through legacy raw-cursor consumers. Reproduce against focused fixtures/call-sites before opening fixes.

## 7. External AI reports to cross-check (hypotheses, not authority)

- [Gemini report](https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Gemini.md)
- [Grok report](https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Grox.md)
- [Perplexity report](https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Perplexity.md)
- [Qwen report](https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Qwen.md)

The prior audit published maintainer comments on PR #39 and #40. Those were issue-thread comments, not formal GitHub `REQUEST_CHANGES` reviews, because GitHub rejects requesting changes on the authenticated PR owner's own pull request.

## 8. Exact continuation checklist

1. Fetch the live PR #39–#49 metadata and current head SHAs. Do not assume the recorded hashes remain current.
2. For any PR with incomplete/failed CI, inspect both job status and full unit-test logs before changing code. At this handoff all current heads #39–#49 have passing Ubuntu and Windows CI.
3. PR #39 exact-head CI passed on Ubuntu and Windows; the explicit Delta content-profile contract is covered by API and GUI-handoff tests. Keep Draft pending manual Windows manifest/audio/movie handoff and Delta selection tests.
4. PR #40 exact-head CI passed on current head `acf3f38b964853e6c5cae0ae356dda6b46c56213`; verify its base remains PR #39 and its diff remains limited to reliability changes. Manual Windows DB update success/failure after Metadata opened the DB is still required.
5. PR #41–#49 each have passing exact-head CI on Ubuntu and Windows, as recorded above. Keep all Draft pending relevant manual acceptance; do not merge merely because checks are green.
6. PR #46's first run failed because the test fixture was over-escaped. The corrected head `5502b9e06d780637f3e777718c129d02d5ef920b` passed exact-head CI on Ubuntu and Windows. The PR body and this handoff now record the corrected state.
7. Run actual game-sample acceptance for Story parsing and Spine extraction before claiming those formats are comprehensively validated.
8. PR #46 exact-head run [#46932910171](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46932910171) passed Ubuntu and Windows. PR #48 run [#46933395554](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46933395554) and PR #49 run [#46933678824](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46933678824) also passed Ubuntu and Windows.
9. Continue only from the remaining backlog in Section 6. Treat the unconfirmed items as hypotheses until a focused reproduction exists.
10. Do not merge without the evidence gates. Every merged PR, including documentation-only PRs, must increment the 1.0.x patch exactly once. Calculate the next patch from live main immediately before merge, bump `src/__init__.py`, README header and LEDGER preamble in that PR, then merge sequentially and rebase/synchronize the next PR.

## 9. User-facing working languages

- Discussion and audit explanations to the user: Bahasa Indonesia.
- Code, GitHub PR text, engineering documentation, and handoff instructions: English.


---

## 8. Audit continuation — 2026-12-03 (authoritative current status)

### Baseline and release policy

- Live main is application **1.0.19**. PR #38 is merged; its UX work is part of the shipped baseline.
- The old ledger preamble saying main is 1.0.17 / PR #38 unreleased was stale. PR #39 and PR #40 branches now correct their README/LEDGER baseline text.
- Repository policy: every merged PR, including docs-only/research-only PRs, increments the patch version by exactly one. Unmerged/closed PRs consume no version number. PR #39 is candidate 1.0.20 and PR #40 (stacked on #39) is candidate 1.0.21. PR #41 onward receives the next available patch only when promoted after the previous merge; do not assign or reserve duplicate versions on parallel branches.
- No PR has been merged as part of this continuation.

### Current PR heads and validation

| PR | Current head | State | Exact-head CI status |
|---|---|---|---|
| #39 | e9155e4b02c66d374ec4f62b155bf9e5f9ea7a83 | Draft/open | Version 1.0.20 candidate; no exact-head CI run surfaced after the version/policy commits |
| #40 | 8c49083b31ae1d270cf98d3f64895bbbbb4d80ed | Draft/open, stacked on #39 | Version 1.0.21 candidate; no exact-head CI run surfaced after version-cache, documentation, and stack-sync commits |
| #41 | 12dfe261f9c3b2f8bb198e9540f62aa02ebde317 | Draft/open | Passed Ubuntu + Windows |
| #42 | d42e6b22478054091747319f177687f4a7c764bb | Draft/open | Earlier head a4869d6 passed Ubuntu + Windows; provenance and corrupt-queue commits need fresh CI |
| #43 | 565c6ff38221ae965ddd512c5f6d13c66c86385f | Draft/open | Passed Ubuntu + Windows |
| #44 | b97a88600c4eb70d3183077a6d5cda78cf87d40f | Draft/open | Passed Ubuntu + Windows |
| #45 | 94c0f637e3f7bc833d7cef969176cde4534d9405 | Draft/open | Passed Ubuntu + Windows |
| #46 | 5502b9e06d780637f3e777718c129d02d5ef920b | Draft/open | Passed Ubuntu + Windows |
| #47 | a2912deec3b5460f40c5700a8ff6bb43754299a0 | Draft/open | Earlier head 5b7c63d passed Ubuntu + Windows; malformed-config hardening commits need fresh CI |
| #48 | c2c7ec27b5d418446ba9f1c14688ab9012373efb | Draft/open | Passed Ubuntu + Windows |
| #49 | e7840b97ef471e37371075b2f1cc59cc513abedf | Draft/open | Passed Ubuntu + Windows |
| #50 | 674aba47a9fe66759268f0d72e632e7dbd7773f0 | Draft/open | No exact-head workflow run surfaced |
| #51 | 2814666fe8c3e44deaa6f0bc7c00edde2cb3300c | Draft/open | No exact-head workflow run surfaced |
| #52 | fb4fe30e314d73ef4c2113fba6095468fbd9264d | Draft/open | No exact-head workflow run surfaced |
| #53 | 6741974d0ea80956fff8507e2024b492b58de585 | Draft/open | No exact-head workflow run surfaced |
| #54 | bf1dfba82bc961ab239039edd7e46e231b45ef96 | Draft/open | No exact-head workflow run surfaced |
| #55 | 367aa042705e537f332074a0c8de01f042c9f23d | Draft/open, stacked on #40 | No exact-head workflow run surfaced; requires new real-bundle profiling |

Treat earlier successful runs as evidence only for the exact commit they tested. They do not validate later commits.

### Sequential patch-version queue

- Baseline main: 1.0.19.
- PR #39: release candidate 1.0.20.
- PR #40: release candidate 1.0.21, stacked on #39.
- PR #41 onward: calculate from current main at promotion time; do not preassign.
- Every PR must update `src/__init__.py`, README version header, and `LEDGER.md` preamble together. The merge order is the version order. A closed or rejected PR consumes no patch number.
- CI must be rerun on the exact version-bumped head; pre-bump CI does not validate the release candidate.

### Independent corrective PRs created during this audit

#### PR #50 — Metadata CDN identity
- Branch: audit/metadata-cdn-identity
- Separates MetadataAssetMatch.path (local output-relative path used for exact download) from raw_path (original CDN identity used for cross-evidence matching).
- Fixes the path-namespace mismatch that prevented real AssetBundle candidates from reaching combined / identifier_and_object_match evidence despite equal manifest and hash.
- Regression test exercises the actual manifest-candidate iterator with distinct local/CDN paths, checks combined evidence, and checks selected-bundle target path preservation.
- Manual cross-reference against a real indexed AssetBundle remains required.

#### PR #51 — Persist stale Unity inventory re-index
- Branch: audit/inventory-rescan-version
- Preview and pipeline now persist a new index_bundle() transaction when an existing bundle's text scanner version is stale, not only when the bundle row is absent.
- Regression test covers current/stale and present/missing inventory decision states.
- Manual check with a database created by an older scanner remains required.

#### PR #52 — Preserve AWB subsongs
- Branch: fix/awb-subsong-output-collision
- vgmstream output names voice;1.wav, voice;2.wav, ... now map to voice.wav, voice_1.wav, ... instead of all collapsing to voice.wav.
- Removes a duplicated output-filter pass.
- Regression test emits three distinct mock subsongs and checks all payloads survive.
- Validate with a real multi-subsong AWB before merge.

#### PR #53 — Preserve Delta state and tolerate retired tables
- Branch: fix/delta-state-preservation
- Corrupt/invalid/unsupported Delta state now fails closed instead of becoming an empty queue that is later overwritten.
- Missing optional/retired Master DB tables are skipped per record so one absent table does not abort other valid translation exports.
- Regression tests assert corrupt state remains byte-for-byte unchanged, valid rows still export when another table is absent, and a newly changed old key is retained in the bounded recent-master tail.
- Review user-facing error handling before merge.

### Additional corrections folded into existing PRs

#### PR #40
- Added validated versions.json loading: only a JSON object of positive integer versions is accepted; null/list roots and invalid values are ignored.
- Added lock-protected merge and atomic replacement to avoid partial writes and cross-host lost updates.
- Atomic temp-file naming uses the imported threading get_ident function (verified in the latest branch).
- Added regression tests for malformed cache roots/values.
- Prevented an unverified built-in default from being persisted when both the fallback endpoint and CDN probes fail.
- Corrected README/LEDGER baseline to state PR #38 is merged and main is 1.0.19.
- Current branch head is the live PR head; it needs fresh exact-head CI. The branch is now synchronized with the latest PR #39 head (compare: ahead 22, behind 0). After #39 merges, retarget #40 to main and recheck the diff.

#### PR #42
- Failed AssetBundle records now retain manifest_name and truth_version in addition to content_md5 and the CDN pool token.
- Both download retry and conversion-fallback retry restore that provenance when rebuilding AssetBundle objects; retry identity includes manifest/version.
- Corrupt or non-list failed_tasks.json now raises a recovery error rather than being treated as empty and overwritten.
- Tests cover download-failure metadata, retry restoration, and byte-for-byte preservation of malformed queues.
- Current head is d42e6b2; it needs fresh exact-head CI.

#### PR #47
- In addition to image-format normalization, malformed config JSON roots and individual field types are now sanitized independently.
- Invalid string paths, boolean flags, integer worker/time settings, and pinned versions fall back per field instead of crashing startup or discarding unrelated valid preferences.
- Direct output/tool path resolvers tolerate non-string values.
- Current head a2912de needs fresh exact-head Ubuntu and Windows CI; the earlier successful run was for the pre-hardening head.

#### PR #54 — Unity inventory object ordinals
- Branch: fix/unity-inventory-object-ordinal
- Replaces the schema v3 uniqueness assumption (bundle_id + path_id + object_type) with schema v4 identity (bundle_id + object_index).
- Path ID and type remain metadata; the original UnityPy object order provides a per-bundle ordinal, and Japanese text rows are attached by that ordinal.
- v1–v3 migration rebuilds object/text tables while preserving object IDs, text IDs, rows, and foreign keys; search indexes are recreated.
- Regression tests cover duplicate Path ID 0 objects with separate Japanese text, v1 migration, and v3 migration preserving existing Japanese text rows.
- Current head bf1dfba needs exact-head Ubuntu + Windows CI and a real multi-SerializedFile AssetBundle check.

#### PR #55 — Defer Unity object payload reads
- Branch: fix/lazy-unity-object-metadata (stacked on PR #40 head 8c49083).
- Removes constructor-time `self.name` / `self.path` evaluation that forced `obj.read()` for every supported Unity object.
- Uses optional UnityPy `ObjectReader.peek_name()` for metadata lookup without full payload parsing. Objects/UnityPy versions without a usable peek node retain a lazy full-read fallback.
- Captures container metadata separately and only parses full image/TextAsset payloads after extraction selects the object.
- Defers unreadable-object warnings until selection, then logs and skips the object without leaving an empty output directory.
- Regression tests cover wrapper creation, peek-only name/path lookup, the no-peek fallback, payload read exactly on demand, and unreadable-object skip behavior.
- Upstream API evidence: UnityPy README documents deferred object parsing and recommends `peek_name()`; see the source links in PR #55.
- No patch number is reserved while parallel PRs #41–#54 remain open. Calculate the next patch from live main immediately before #55 becomes the merge candidate.
- Current head 367aa04 has no exact-head CI run surfaced; profile a representative large game AssetBundle before merge.

### Findings verified but not yet fixed or fully closed

1. **AssetInventory object identity collision:** implementation is addressed by PR #54 schema v4 per-bundle ordinals. It remains unverified until exact-head CI and a real multi-SerializedFile AssetBundle test pass; do not merge on synthetic tests alone.
2. **BundleFile eager object reads:** implementation is addressed by PR #55 through UnityPy `peek_name()` and deferred payload reads. It remains unverified until exact-head CI and real large-bundle profiling pass; verify fallback behavior on the project's minimum supported UnityPy version.
3. **Spine animation count encoding:** merged count is written with a single byte (count & 0xFF). Counts above the format's one-byte range may corrupt the output; verify the actual CYSP/Spine encoding and real counts before changing the serializer.
4. **Spine malformed varints:** truncated input can bubble low-level unpack errors; improve contextual validation after establishing fixtures.
5. **Config type validation:** PR #47 now covers non-object JSON roots and malformed string, boolean, integer, and pinned-version fields in addition to image_format. Fresh CI is required; review remaining direct API settings paths for any unvalidated fields.
6. **PR #44 residual size risk:** a response with no positive declared size still has no absolute cap. Do not choose a cap without measuring legitimate large bundle/DB sizes.
7. **PR #45 residual cache risk:** same-instance files changed in place are not revalidated automatically; concurrent access to one instance's shared readers also needs review.
8. **PR #46 residual Story semantics:** positive truncated lengths are rejected, but zero-argument command semantics, speaker/TAG grouping, and real game Story fixtures remain unverified.
9. **PR #49 residual redirect SSRF:** HTTPS-to-HTTP downgrade and URL credentials are blocked, but the redirect handler allows any HTTPS hostname/port, including loopback/private literals and names that resolve to internal addresses. Both HEAD inspection and later GET download follow these redirects. The app sends no authorization/cookie credentials, and the custom provider URL is user-selected, so exploitability depends on a compromised/hostile selected endpoint or default-provider redirect. This remains a conditional blind-SSRF risk. Do not add a hostname/IP string blacklist alone: DNS rebinding can change the address between validation and connect. A complete fix must validate every redirect destination and make the transport connect to the exact vetted IP while preserving TLS SNI/hostname validation; see the OWASP SSRF guidance linked in the detailed section below.
10. **Version probe offline UX:** PR #40 now avoids caching an unverified built-in default when both fallback and CDN probes fail, but it still returns that default for the current run. The UI should clearly mark this as an unverified/degraded version rather than presenting it as a confirmed latest TruthVersion.
12. **Local converter output layout:** AssetBundle.from_local() uses the source file's parent as base directory while container paths may include transformed CDN prefixes. Verify whether this duplicates output subdirectories against the intended UI contract before changing it.
13. **Windows reserved path components:** path containment is improved, but Windows device names (CON, NUL, AUX, COM1...) and trailing-dot/space behavior need explicit tests.
14. **GUI shutdown:** closing the window while conversion/process-pool work is active may exit before workers/subprocesses finish. Confirm child-process cleanup and data integrity on Windows.
15. **Story parser command handling:** PR #46 addresses impossible positive lengths only. Do not assume zero-argument commands are valid or invalid without game-format evidence.

### Findings to reject or downgrade

- The claim that separate SQLite cursors necessarily cancel each other on a shared connection is not established by the current code: MDB creates independent cursors and serializes connection fetch operations. Do not label it a confirmed race without a reproducible test.
- Do not implement blanket except BaseException around worker tasks. It would swallow KeyboardInterrupt / SystemExit; use structured cleanup and narrower exception handling.
- Unused locals and duplicate code are cleanup findings, not equivalent in severity to data loss, path escape, or silent no-op behavior.

### Integration and merge gates

- PR #40 is stacked on PR #39 and has been synchronized with PR #39 head 96f91babfcaebf1e86e7c5faaa00c0f521cf8cca (ahead 22, behind 0 at the time of verification). After #39 merges, retarget #40 to main and recheck the diff; any new #39 commit requires another sync.
- PR #41–#49 were independently based on the old main commit. Some overlap in files/tests (notably #40/#42/#51 dataminer, #39/#43 GUI, #39/#40/#52 SoundFile, #40/#47/#55 BundleFile, #40/#53 Delta updater, #44/#49 DB updater, #51/#54 asset-inventory tests). Rebase and rerun tests after each integration; do not assume they can be merged in any order without conflicts.
- PR #41 and #43 both append a similarly numbered LEDGER section from the same base. Resolve/renumber the ledger during integration rather than accepting duplicate section numbers.
- No PR #39–#55 has been merged by this audit.
- Before merging any behavior-changing PR: exact-head Ubuntu + Windows CI, required manual Windows acceptance, branch synchronization, ledger consistency, and the next patch-version increment are all required.
- Do not close or merge another AI's PR as duplicate until its fix is compared against the current candidate and the original issue is demonstrably covered.
