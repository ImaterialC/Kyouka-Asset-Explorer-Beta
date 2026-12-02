# Active Maintainer Audit — Recovery Handoff

**Last updated:** 2026-12-02  
**Repository:** `ImaterialC/Kyouka-Asset-Explorer-Beta`  
**Scope:** Independent verification of the five external AI audits and corrective work for PR #39 / #40.  
**Authority:** Current source, tests, GitHub PR heads, and exact-head CI. This document is a navigation and continuation record, not a substitute for source inspection.

## 1. Mandatory restart instructions

A new AI agent must:

1. Read `AGENTS.md` and `AI_INDEX.md`.
2. Read this file, then inspect the live PR #39 and #40 metadata. Do not assume the SHAs below are still current.
3. Read `LEDGER.md` Section 27 for the PR #39 candidate behavior and Section 26 for the merged CDN-root filter contract.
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

## 4. PR #40 — independent blocking finding

In the audited head, `_start_master_db_update()` defined a custom `_error(exc)` handler but omitted `on_error=_error` in its `_run_in_background()` call. This prevented failure/cancel cleanup and status refresh.

The rebased PR #40 correction now:
- Keeps the PR #40 cache reset before `ensure_latest()` so Windows can replace `master.db`.
- Connects `on_error=_error` to the worker.
- Adds a failure-path test which forces `ensure_latest()` to fail and asserts the custom handler is called, the cached Dataminer is cleared, database status is refreshed, and an error dialog is shown.

The branch was rebased as a two-parent merge on corrected PR #39 head `de3d3c80884b2e2c589ba504d2311d6950553db0`; the current PR #40 head is `cd6bdaf616faa1990f90bb2d31a42b43ddb7efeb`. GitHub Actions run #46929571659 passed on Ubuntu and Windows for that exact head. Manual Windows checks remain required for success and failure paths after Metadata has opened the database.
 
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
- Exact-head run [#46931069227](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/46931069227): Ubuntu passed; Windows was still running at the time this handoff was updated. **Do not call PR #42 validated until Windows also passes.**

### Ordering and merge policy

- PR #39 and #40 remain a stacked pair; PR #41 and #42 are separate PRs based on main.
- Keep each PR focused. Do not merge automatically because CI passes; manual Windows GUI acceptance is still required for #39/#40.
- No application version bump is appropriate for these unreleased bug fixes, and no PR in this audit has been merged by this work.

## 6. Other verified findings to schedule after #39/#40

These are separate backlog items; they are not fixed merely by merging the current stack.

| Priority | Finding | Evidence / next action |
|---|---|---|
| High | Preset CDN root can be lost on save/load | `_save_current_preset()` writes `cdn_path_filter`; `preset_store._normalize_preset()` currently does not retain it; `_apply_saved_preset()` defaults missing field to `*`. Add persistence regression tests before changing behavior. |
| High | AssetBundle retry record loses content MD5 | `AssetBundle.content_md5` is not included by `_failed_record_for_target()` / download failure record and reconstruction in retry. Preserve MD5 separately from the pool hash; add migration-safe tests. |
| High | Downloader has no streaming byte ceiling | `src/downloader.py::download()` validates expected size only after streaming has already written the response. Add bounded streaming and cleanup tests. Master DB updater also reads until EOF without a hard ceiling. |
| High | Story parser can return partial commands on malformed/truncated input | `src/story_deserializer.py::deserialize_story_raw()` breaks on invalid lengths without always signalling parse failure. Add binary fixtures for truncation and invalid lengths before deciding strict/fallback behavior. |
| Medium | UI queue can drop control events | `_queue_ui_event()` drops the oldest event indiscriminately, including `done` / `error`. Separate reliable control events from lossy progress/log events and test a saturated queue. |
| Medium | UI queue poll can stop after callback failure | `_drain_queue()` catches `queue.Empty`, but callback errors can escape before the next `root.after()` call. Add a robust finally/reschedule strategy and tests. |
| Medium | Spine default base cache is not reset with Master DB | `Dataminer.reset_database_cache()` resets `_unit_class_data` but not `Cysp2Skel._default_base` and its counters. Add explicit reset API / cache key by output root and tests. |
| Medium | Delta translation export aborts whole export on one missing table | `export_changed_master_translation_entries()` returns failure immediately if one queued record's table is missing. Decide per-record skip vs fatal consistency with explicit reporting and tests. |
| Medium | Master DB updater redirect/size trust boundary | Review HTTPS-to-HTTP redirects, host changes, private IPs, and hard size limits; enforce policy before reading bytes. Do not claim SSRF or downgrade exploitability without reproducing actual redirect behavior. |
| Medium | CSV/TSV formula injection | Review exported user-controlled Japanese/English/context fields for spreadsheet formula prefixes; add a safe, documented export policy and tests. |

Potential findings that are **not yet confirmed**: AWB multi-subsong overwrite collisions, SerializedFile path-ID collisions in Unity inventory, incorrect local-converter base paths, and SQLite cursor races through legacy raw-cursor consumers. Reproduce against focused fixtures/call-sites before opening fixes.

## 7. External AI reports to cross-check (hypotheses, not authority)

- [Gemini report](https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Gemini.md)
- [Grok report](https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Grox.md)
- [Perplexity report](https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Perplexity.md)
- [Qwen report](https://github.com/ImaterialC/Kyouka-Reference/blob/main/beta/1Qwen.md)

The prior audit published maintainer comments on PR #39 and #40. Those were issue-thread comments, not formal GitHub `REQUEST_CHANGES` reviews, because GitHub rejects requesting changes on the authenticated PR owner's own pull request.

## 8. Exact continuation checklist

1. Fetch the live PR #39 metadata and head SHA. Confirm it still points to `fix/manifest-delta-help-ux`.
2. Inspect the corrective diff and run:
   - `python -m unittest tests.test_metadata_asset_links -v` (or the repository's supported unittest invocation if module discovery requires it).
   - `python -m unittest tests.test_gui_settings_and_presets -v`.
   - `python -m unittest discover -s tests -v`.
   - `python -m compileall -q src assets pae_gui.py priconne_asset_extractor.py kyouka_asset_explorer.py`.
3. Check GitHub Actions for the exact latest PR #39 SHA on Ubuntu and Windows. Read failed job logs; do not infer success from a previous commit.
4. Update PR #39 description with the new explicit-profile API contract and added tests. Keep Draft until manual GUI acceptance and exact-head CI are complete.
5. PR #40 was rebased with `on_error=_error` and a forced-failure regression test. Its compare against the updated PR #39 base contains only the reliability audit files, and exact-head Ubuntu/Windows CI passed in run #46929571659. Manual GUI acceptance remains outstanding.
6. Inspect the stacked PR compare after the base branch advances. Confirm PR #40 contains only its own reliability changes beyond the updated PR #39 base.
7. Continue with the independent high-priority backlog in Section 5 as separate focused changes/PRs.
8. Do not merge, release, delete branches, or bump the application version without a new evidence-based gate. No version bump is appropriate for these unreleased bug fixes unless project policy explicitly requires a release commit.

## 9. User-facing working languages

- Discussion and audit explanations to the user: Bahasa Indonesia.
- Code, GitHub PR text, engineering documentation, and handoff instructions: English.
