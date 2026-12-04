# Task D — Independent Replay of Windows TruthVersion `10071800` `0003.cdb`

**Milestone:** M4 — CDB Phase B
**Priority:** Critical blocker
**Report date:** 2026-12-04
**Reporter:** Independent research agent (Task D)
**Outcome headline:** Reproduction **not completed**. The replay failed at Stage 1 (CDN acquisition) because the research runtime has no binary-capable CDN access and no crypto/SQLite tooling. **No validation gate passed.** Qwen's Windows `0003.cdb` identities therefore remain **RESEARCHER-REPORTED**, and Phase B stays open.

---

## 1. Research objective and scope

Independently reproduce the reported Windows CDB acquisition, authentication, decryption, and SQLite validation for the exact target:

| Field | Expected identity (Qwen-reported, not independently confirmed) |
|---|---|
| Resource | `a/masterdata_master_0003.cdb` (Windows, TruthVersion `10071800`) |
| Input size | 30,506,739 bytes |
| Input MD5 (manifest field 2) | `94cbee8de322e37c14764107de642741` |
| Pool token (manifest field 3) | `d2bfbf1836a4f5bb` |
| Input SHA-256 | `6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473` |
| Decrypted SQLite SHA-256 | `e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d` |

The ten required gates were to be recorded independently, with RSA verification and AES-GCM authentication kept as separate gates. Scope limits observed: no `0004.cdb` substitution, no public SQLite mirror substitution, no writer/signer implementation, no blanket CDN download, raw CDB kept unchanged (in fact, no bytes were obtained at all).

## 2. Sources and pinned revisions

| Source | Revision / state | How it was used |
|---|---|---|
| [AGENTS.md](https://raw.githubusercontent.com/ImaterialC/Kyouka-Asset-Explorer-Beta/main/AGENTS.md) | `main` at inspection | Read first, per preflight |
| [AI_INDEX.md](https://raw.githubusercontent.com/ImaterialC/Kyouka-Asset-Explorer-Beta/main/AI_INDEX.md) | `main` at inspection | Routing; directed CDB work to `CDB_PHASE_B_STATUS.md` + synthesis |
| [CDB_PHASE_B_STATUS.md](https://raw.githubusercontent.com/ImaterialC/Kyouka-Asset-Explorer-Beta/main/CDB_PHASE_B_STATUS.md) | `main` at inspection | Phase B gate definitions, exact expected identities |
| [CDB_10071800_RESEARCH_SYNTHESIS.md](https://raw.githubusercontent.com/ImaterialC/Kyouka-Asset-Explorer-Beta/main/docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md) | `main` at inspection | Qwen-reported platform table, pinned upstream sources |
| [Kyouka-Asset-Explorer-Beta `main` HEAD](https://api.github.com/repos/ImaterialC/Kyouka-Asset-Explorer-Beta/commits/main) | `275eb01ec434fbe5f70ea047c54c9b35a6a42494`, committed 2026-12-04T00:15:05Z | Live-state check |
| [`src/__init__.py`](https://raw.githubusercontent.com/ImaterialC/Kyouka-Asset-Explorer-Beta/main/src/__init__.py) | `main` | Version confirmation: `1.0.77` |
| [PR #120](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/pull/120) | State `closed` (merged into `main` as 1.0.77) | Live-state check |
| [CI run 47233755642](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/actions/runs/47233755642) | head `b1bec8fd761e0d58cb12254f515e2c70a4f1c265`, conclusion `success` | Exact-head CI confirmation (observed on the "Python quality checks" workflow) |
| [Kyouka-Reference `main` tree](https://api.github.com/repos/ImaterialC/Kyouka-Reference/git/trees/main) | tree `213cc58b169b1900dd80b2d7917c1529ecb0b158` | Located `Coneshell_V3_Hardened_Research_Package/` (incl. `coneshell_v3.py`, `SHA256SUMS.txt`) and Qwen report transcripts |
| [2Qwen.txt (Kyouka-Reference)](https://raw.githubusercontent.com/ImaterialC/Kyouka-Reference/main/2Qwen.txt) | `main` | Extracted the documented CDN URL construction and `fetch_sample.py` methodology |
| [Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8) | head `528bbf3107b657e8790e36c8f819bb2ce73e371c` (cited, not checked out) | Hardened reader candidate; execution was not possible in this runtime |

**Live-state discrepancy vs. the task brief:** the brief described `main` at `9e6b07d…` (1.0.76) with PR #120 active. Live inspection shows PR #120 has since **merged**: `main` is now `275eb01e…`, version `1.0.77`. CI run `47233755642` on PR head `b1bec8fd…` reports `success`, matching the brief. This does not affect the CDB gates (no CDB code was merged), but the Project Lead's baseline references are stale.

## 3. Methodology and tools actually used

- Document reads over HTTPS (`raw.githubusercontent.com`) of `AGENTS.md`, `AI_INDEX.md`, `CDB_PHASE_B_STATUS.md`, `docs/research/CDB_10071800_RESEARCH_SYNTHESIS.md`, and the Qwen report transcript `2Qwen.txt`.
- GitHub REST API queries (commit, PR, Actions run, tree listings) to confirm live repository state.
- Two bounded CDN probes (manifest URL, then the exact target pool URL) through the runtime's only HTTP fetch tool, which returns page text and cannot save binary responses.
- An environment capability inventory executed locally, to determine whether the cryptographic and SQLite gates could be run at all:

| Tool | Available in this runtime |
|---|---|
| `sha256sum`, `md5sum`, `base64` | Yes |
| `openssl` | **No** |
| `sqlite3` | **No** |
| `python3` / `python` | **No** |
| `node` | **No** |
| `curl` / `wget` | **No** |
| `xxd`, `gpg`, `uname` | **No** |

Consequence: even if raw bytes had been obtainable, RSA signature verification, AES-GCM authentication, and SQLite `PRAGMA quick_check` could not have been executed in this runtime. No experiment beyond the probes and inventory was executed. Nothing was implemented, and no application code or dependency was touched.

## 4. Raw evidence and hashes

### 4.1 CDN probe — Windows masterdata manifest (Gate 1 attempt)

Requested URL (the exact documented pattern from `2Qwen.txt`):

```
https://prd-priconne-redive.akamaized.net/dl/Resources/10071800/Jpn/AssetBundles/Windows/manifest/masterdata_assetmanifest
```

Result: fetch refused. The fetch tool returned, verbatim:

> "This page could not be read: the site does not allow automated access or returned no readable content. Do not retry this URL, and do not try to get this page through mirrors, archives, caches or proxies; if you can't continue your task without this page's content, inform the user it could not be opened."

No manifest bytes were obtained; no manifest row was independently read.

### 4.2 CDN probe — exact target pool object (Gate 2 attempt)

Requested URL (constructed exactly as documented in `2Qwen.txt`, Windows pool token `d2bfbf1836a4f5bb`):

```
https://prd-priconne-redive.akamaized.net/dl/pool/AssetBundles/d2/d2bfbf1836a4f5bb
```

Result: same refusal message, verbatim identical. The tool returned no saved file (`saved: null`) and no bytes. The raw `0003.cdb` was **not acquired**.

Per the task restrictions and `CDB_PHASE_B_STATUS.md`: this is recorded as an **access limitation**, not as evidence that the manifest row or pool object does not exist.

### 4.3 Environment capability inventory (executed)

Executed as a shell loop over candidate tools; output recorded in Section 3. This is the only locally executed check.

### 4.4 Live repository state (executed)

- `main` HEAD: `275eb01ec434fbe5f70ea047c54c9b35a6a42494` (merge commit "[FIX] Integrate real Story sample acceptance and harden Delta Windows lock (1.0.77)", 2026-12-04T00:15:05Z).
- `src/__init__.py` on `main`: `__version__ = "1.0.77"`.
- PR #120: `state: closed`, title "[FIX] Integrate real Story sample acceptance and harden Delta Windows lock (1.0.77)".
- CI run `47233755642`: `head_sha b1bec8fd761e0d58cb12254f515e2c70a4f1c265`, `conclusion: success` (workflow "Python quality checks", `.github/workflows/quality.yml`).

### 4.5 Documented (not re-fetched) manifest identity

From `2Qwen.txt` at [Kyouka-Reference](https://raw.githubusercontent.com/ImaterialC/Kyouka-Reference/main/2Qwen.txt), the documented manifest row is:

```
a/masterdata_master_0003.cdb,94cbee8de322e37c14764107de642741,d2bfbf1836a4f5bb,every,30506739,
```

This is Qwen-reported data preserved in the reference repository. It was **not** independently re-fetched from the CDN in this session. No local byte size, MD5, SHA-256, Unity object identity, or SQLite result exists in this report because no bytes were obtained. No values were invented.

## 5. Findings with explicit evidence classifications

| # | Finding | Classification |
|---|---|---|
| F1 | Live `main` is `275eb01e…` at version `1.0.77`; PR #120 is merged; PR-head CI run `47233755642` (`b1bec8fd…`) reports success | `VERIFIED` (GitHub API, executed 2026-12-04) |
| F2 | The CDN URL construction used by the research (Resources manifest path; `dl/pool/AssetBundles/<token[:2]>/<token>`) is documented in `2Qwen.txt` and matches the synthesis' field semantics (field 2 = content MD5, field 3 = pool token) | `VERIFIED` as documentation; the URLs themselves are `UNRESOLVED` live |
| F3 | Windows manifest row for `0003.cdb` at TruthVersion `10071800` (size 30,506,739; MD5 `94cbee…`; pool token `d2bfbf…`) | `RESEARCHER-REPORTED` — CDN probe blocked; not independently confirmed |
| F4 | Input SHA-256 `6d93bf…` and decrypted-output SHA-256 `e953af…` | `RESEARCHER-REPORTED` — not reproduced; no bytes acquired |
| F5 | RSA-2048 embedded signature validity and AES-GCM authentication success (separate gates) | `RESEARCHER-REPORTED` — not executed in this runtime |
| F6 | SQLite validity (`quick_check=ok`, page size 4096, 27,376 pages, 2,024 `v1_<hash>` tables + `sqlite_stat1`) | `RESEARCHER-REPORTED` — not executed in this runtime |
| F7 | The mirror `redive_jp.db.br` listed size (18,623,597 B) corresponds to the reported decrypted size (112,132,096 B uncompressed); size equality is correlation only | `DOCUMENTED RELATIONSHIP`, per the synthesis; explicitly not proof of byte equality or provenance |
| F8 | This runtime cannot perform binary CDN acquisition (text-only fetch tool, host refuses automated access) nor RSA/AES-GCM/SQLite validation (no OpenSSL, Python, Node, or SQLite available) | `VERIFIED` (executed probes and inventory) |
| F9 | Phase B gate 2 (real Windows sample replay) remains open; no Kyouka Beta code or dependency was added | `VERIFIED` (no writes made; gate definitions re-read from `CDB_PHASE_B_STATUS.md`) |

## 6. Negative findings and unresolved questions

- **Negative finding:** an independent replay was **not** achieved. The first precise failed stage is **Stage 1 (CDN acquisition)**: the manifest fetch itself was refused, so not even the manifest row could be read, let alone the pool object. Nothing downstream was attempted, and no partial verification is claimed.
- Unresolved questions carried forward unchanged from Phase B:
  1. Do the Qwen-reported input size/MD5/SHA-256 match the actual live Windows manifest row and pool object?
  2. Does the embedded RSA-2048 signature verify against independently derived certificate material (the candidate's self-generated fixture is not independent proof)?
  3. Does AES-GCM authentication succeed as a separately recorded gate?
  4. Does the decrypted output hash to `e953af…` and pass `PRAGMA quick_check` with the reported schema?
  5. The independent certificate/PEM golden vector (Phase B gate 1) remains unproduced.
  6. Full SQL reconciliation of 2,024 tables (Phase B gate 3) remains unstarted.

## 7. Limitations and access blockers

1. **CDN automated access denied.** Both bounded probes to `prd-priconne-redive.akamaized.net` were refused by the runtime's fetch tool with an explicit no-retry directive. Per instructions this is an access limitation, not proof of absence.
2. **No binary-capable HTTP tool.** The only fetch tool returns extracted page text; it cannot deliver a 30,506,739-byte binary intact, and it saved no file. Binary identity verification through it is impossible.
3. **No crypto/SQLite tooling.** No OpenSSL, Python, Node.js, curl/wget, or sqlite3 in the runtime; the sandboxed TypeScript environment has no network I/O. RSA verification, AES-GCM authentication, and SQLite `quick_check` are therefore unexecutable here. This includes being unable to run the pinned Kyouka-Reference candidate (`fetch_sample.py` + `coneshell_v3.py`), which is Python-based.
4. **No repository write access used.** No `main` edits, no merges, no dependency additions — consistent with the research-only mandate.

## 8. Recommended next action and affected milestone

**Milestone:** M4 — CDB Phase B (gate 2: real Windows sample replay).

Recommended next action: rerun this exact replay on a workstation with direct network access and Python, using the pinned hardened candidate head `528bbf3107b657e8790e36c8f819bb2ce73e371c` in [Kyouka-Reference PR #8](https://github.com/ImaterialC/Kyouka-Reference/pull/8):

1. Fetch the Windows manifest at `https://prd-priconne-redive.akamaized.net/dl/Resources/10071800/Jpn/AssetBundles/Windows/manifest/masterdata_assetmanifest` and record the raw `a/masterdata_master_0003.cdb` row (field 2 MD5, field 3 pool token, field 5 size).
2. Download the pool object `dl/pool/AssetBundles/d2/d2bfbf1836a4f5bb` once, preserve raw bytes, and record size, MD5, SHA-256.
3. Execute RSA signature verification and AES-GCM authentication as **separately recorded** gates, then SQLite `quick_check`, then the decrypted-output SHA-256, comparing each against Qwen's reported identities.
4. In parallel or afterward, produce the independent certificate/PEM golden vector (Phase B gate 1) so signature verification rests on independent key material.
5. Keep game bytes and tally material external; record results in `RESEARCH_NOTES.md` and update `CDB_PHASE_B_STATUS.md` gate state only with independently executed evidence.

## 9. Summary for `RESEARCH_NOTES.md`

> **2026-12-04 — Task D replay attempt (Windows 10071800 0003.cdb): NOT COMPLETED.** An independent replay from a restricted research runtime failed at Stage 1: CDN automated access to `prd-priconne-redive.akamaized.net` was refused for both the Windows `masterdata_assetmanifest` and the target pool object, and the runtime lacks OpenSSL, Python, Node, and SQLite, so RSA, AES-GCM, and `quick_check` gates were unexecutable. No CDB bytes were acquired; no validation gate passed; nothing was verified beyond live repository state (`main` `275eb01e…`, version 1.0.77, PR #120 merged, PR-head CI `47233755642` success on `b1bec8fd…`) and the documented CDN URL construction in Kyouka-Reference `2Qwen.txt`. Qwen's Windows identities (size 30,506,739; MD5 `94cbee…`; input SHA-256 `6d93bf…`; output SHA-256 `e953af…`) remain **RESEARCHER-REPORTED**. The block is an access limitation, not evidence of absence. Replay must be rerun on a network-capable Python host using the pinned Kyouka-Reference head `528bbf31…`. Phase B gate 2 remains open; Phase C remains unauthorized.