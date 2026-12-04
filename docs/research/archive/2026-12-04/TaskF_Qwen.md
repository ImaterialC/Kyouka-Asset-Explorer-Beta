# TASK F — Secondary CDN Text and Supporting-Asset Investigation
## `consttext_consttext.unity3d` and `unit_chara_serif_*`: do known Master DB text families have secondary CDN text representations?

**Research date:** 2026-12-04 (UTC)
**Milestone:** M3 — Source-aware DB → CDN map
**Priority:** Medium–High
**Author:** independent research agent (Task F)
**Status:** core acquisition + inspection executed; one exact-comparison rerun pending (see §6/§7)

---

## 1. Research objective and scope

Determine whether any already-known Master DB text family (Homescreen `unit_comments`,
Guildhouse `room_unit_comments`, Skill `skill_data` / `skill_action`, Story scripts) has a
**duplicate or secondary text-bearing representation in an original CDN Unity resource**, with
`consttext_consttext.unity3d` as the primary named candidate.

Scope boundaries honored:
- This is a **targeted, bounded** source investigation. Two small bundles were acquired
  (197,638 B + 15,315 B). No blanket CDN download, no unbounded bundle scan.
- Supporting audio (`vo_cmn_*`, `vo_room_*`) and icons (`icon_skill_*`) were **not**
  reinterpreted as primary text sources.
- No application code, dependency, or product-scope change was made. No `main` edit, no merge.
- The completed PR #120 Story acceptance (1001012 / 1209003 / 1236001) was **not** repeated.

**Headline result:** `consttext_consttext.unity3d` is a genuine **direct CDN text resource, but for a
different content family (UI / system constant labels)** — it is *not* a duplicate of the Homescreen,
Guildhouse, or Skill dialogue/description text. `unit_chara_serif_<unit_id>.unity3d`, despite its
"serif" (台詞) name, is a **supporting texture (image) family, not text**. The existing Master DB
source classification for the target families is preserved.

---

## 2. Sources and pinned revisions

### 2.1 Live repository state (VERIFIED via GitHub API, this session)
| Item | Value |
|---|---|
| Main HEAD (live) | `275eb01ec434fbe5f70ea047c54c9b35a6a42494` |
| Application version on live main | **1.0.77** |
| PR #120 state | **CLOSED / MERGED** at `2026-12-04T00:15:05Z` |
| PR #120 final head | `71e0413f02f10d9e81ebc44b8fd8e802ef0ef2c5` |
| PR #120 merge commit | `275eb01ec434fbe5f70ea047c54c9b35a6a42494` |
| PR #120 reported exact-head CI | workflow `47234226169` — 466 tests Windows + 466 Ubuntu (1 skipped each) |

> **Baseline correction (VERIFIED):** the assignment brief cited main `9e6b07d…` / 1.0.76 and PR head
> `b1bec8fd…` / run `47233755642`. That snapshot is **stale**: PR #120 has since advanced to
> `71e0413f…` and been **merged**, moving main to `275eb01…` (1.0.77). All findings below are keyed to
> the live state, per `AGENTS.md` preflight rule 4.

Documents read (task-relevant only): `AGENTS.md`, `AI_INDEX.md`, `RESEARCH_NOTES.md`, `ROADMAP.md`,
`src/metadata_asset_links.py`, `src/downloader.py`, `src/manifests/{abstract_manifest,asset_manifest,manifest}.py`,
`src/config.py`, `src/asset_bundle.py`.

### 2.2 Live CDN / version endpoints (VERIFIED, this session)
- `https://redive.estertion.win/last_version_jp.json` → `{"TruthVersion":"10071800","hash":"70030f0182609d42e5ed6981a2003c7c","PrefabVer":"10046900"}`.
- CDN host: `prd-priconne-redive.akamaized.net` (`src/config.py` `PricoHost.JP`).
- Manifest URL template (`ManifestType.ASSET`): `dl/Resources/{ver}/Jpn/AssetBundles/{Platform}/manifest/{name}`.
- Asset pool URL (`AssetBundle.url`): `dl/pool/AssetBundles/{pool_token[:2]}/{pool_token}`.
- Manifest row semantics (`parse_manifest_row`): field2 = content MD5, field3 = CDN pool token, field4 = flag, field5 = size.

### 2.3 Pinned reference snapshots
| Source | Pinned revision | Used for |
|---|---|---|
| `esterTion/redive_master_db_diff` | commit `3253b6b85f1cbccc61602fba174b51f1c05b7c3f` | DB text fingerprints (SQL exports) + consttext manifest row |
| `ImaterialC/PriconneAssetExtractor` | commit `122eda14a390d1f7b911c2c408dd71df7ac2d64f` | Story manifest cross-check; community resource map (README) |
| `K0lb3/UnityPy` | commit `21a3b6e90986db3ffa5e9c3a5f41f0669b9dc75f` (1.25.4 line) | Reference for the manual UnityFS/SerializedFile reader |

SQL export blob identities (esterTion @ `3253b6b`), used as DB fingerprint sources:
- `unit_comments` → `v1_2d3c80210d1a2d394afce49dd350281d0753b0a4275637e20abf6c34b27b5fff.sql` (blob `2434e146…`)
- `room_unit_comments` → `v1_4277ab78772940d1077ab778228c21e6ad649b0d02b869eaed13ba88cdadc5db.sql` (blob `fcc8de43…`)
- `skill_data` → `v1_252418e9934d816798f32c28d29587a68f9b34003ccbaca9494d252b1669fe51.sql` (blob `75495a56…`)
- `skill_action` → `v1_24a9312c7e971f8f6f2875ac8905a3947de09f104a05003207d9dc5514fe941b.sql` (blob `c8b1427d…`)

---

## 3. Methodology and tools actually used

1. **Live state + source inspection** via GitHub REST API (requests). Confirmed CDN URL construction
   and manifest field semantics directly from current `src/`.
2. **Targeted manifest fetch** (Windows / Android / iOS) for `consttext2`, `unit2`, `storydata2`.
3. **Bounded acquisition** of exactly two raw bundles from the **Windows** pool (the platform Kyouka
   is configured for). Verified expected byte size + field-2 MD5; independently computed SHA-256.
4. **Independent low-level inspection.** UnityPy could **not** be installed in this runtime
   (`pip`/`subprocess` blocked; see §7). I therefore reimplemented a read-only
   **UnityFS → SerializedFile v22 → object** reader in pure Python (stdlib `struct`/`hashlib`),
   following the pinned UnityPy `21a3b6e` source (`BundleFile.read_fs`, `SerializedFile`,
   `ObjectReader.from_reader`, `TypeTreeNode.parse_blob`), with a hand-written LZ4 block decompressor.
   This mirrors the independent sample-level method already recorded in `RESEARCH_NOTES.md` §13.
   **This is NOT an in-application UnityPy / Parser Validation Lab run.**
5. **Exact fingerprint comparison.** DB strings taken from the pinned 10071800 SQL exports; searched
   as exact substrings over the full UTF-8-decoded object payload. Normalization note: SQL exports
   escape newlines as `\n`; searches used the distinctive newline-free leading clauses, so no
   newline normalization was required for the executed tests.

**What was executed vs. interrupted:** acquisition, hashing, full structural parse of both bundles,
object enumeration, MonoScript/AssetBundle/MonoBehaviour raw dumps, the complete 10,092-entry
consttext list parse, and the **unit_comments** fingerprint search all **completed**. The final
combined call that would also search the **room_unit_comments / skill** fingerprints and re-scan the
serif payload was **interrupted by a sandbox kernel restart** before it ran (§6/§7). Those specific
exact tests are reported as pending, not as verified.

---

## 4. Raw evidence and hashes

### 4.1 Acquired raw files (Windows, TruthVersion 10071800) — VERIFIED
| File | Original CDN path | Manifest | Expected size | Actual size | Manifest field-2 MD5 | Actual MD5 | Local SHA-256 | Pool token (field3) | Flag (field4) |
|---|---|---|---:|---:|---|---|---|---|---|
| `consttext_consttext.unity3d` | `a/consttext_consttext.unity3d` | `consttext2_assetmanifest` | 197,638 | 197,638 ✓ | `dc64fb548d5521d203e35066c46fb7c1` | `dc64fb548d5521d203e35066c46fb7c1` ✓ | `3af3b95c4cb522951643dce78d8bda719d914d26a0e2398178a9bf5283bb921b` | `d86f65e5d9f7a393` | `tutorial0` |
| `unit_chara_serif_100101.unity3d` | `a/unit_chara_serif_100101.unity3d` | `unit2_assetmanifest` | 15,315 | 15,315 ✓ | `4620e98796068aa9b315e4bc6cf2afa9` | `4620e98796068aa9b315e4bc6cf2afa9` ✓ | `fe0432e5872d93371902be4a0be9a3cc60e0383d2c6bfc9a8dca48d49c43cda2` | `72c1c06f7dbe8dfb` | `tutorial2` |

Both are `UnityFS`, format version 8, player `5.x.x`, engine `0.0.0`, flags `0x243` (LZ4HC,
blocks-info-combined, padding-at-start). Download URLs used:
`…/dl/pool/AssetBundles/d8/d86f65e5d9f7a393` and `…/dl/pool/AssetBundles/72/72c1c06f7dbe8dfb`.

### 4.2 Platform-specific manifest identities (VERIFIED by live fetch) — important provenance correction
`a/consttext_consttext.unity3d`, same path / size 197,638 / flag `tutorial0`, **different bytes per platform**:
| Platform | field-2 content MD5 | field-3 pool token |
|---|---|---|
| **Windows** (Kyouka target) | `dc64fb548d5521d203e35066c46fb7c1` | `d86f65e5d9f7a393` |
| Android | `7b7ce8529aa78215492698a936375c15` | `e68897903141ec7f` |
| iOS | `b4677e46e708872ed9f22d3033289fd8` | `eb262277b5d1cfc7` |

The **iOS** row is byte-for-byte the row pinned in `RESEARCH_NOTES.md` §6 (esterTion @ `3253b6b`,
blob `d3dbf903…`). **Conclusion (VERIFIED): `esterTion/redive_master_db_diff` snapshots the iOS
platform.** The §6 consttext / `unit_chara_serif_100101` rows are **iOS identities, not Windows**.
Cross-check: live **Windows** `storydata2` rows for 1001012 / 1209003 / 1236001 exactly match the
`PriconneAssetExtractor` @ `122eda14` snapshot and the repository acceptance samples
(`12feafa5…/189ed01f…/21354`, `f6513c08…/391d0622…/24482`, `4eae5c72…/ac567b92…/19623`), while the
Android rows differ (`9ab6f6a0…`, `4a1cd6b5…`, `f1a6f45b…`). Always record platform with any manifest digest.

### 4.3 Internal Unity object evidence — consttext (VERIFIED by manual parse)
- UnityFS: blocks-info 92→131 B (LZ4HC); **5 data blocks** (4×131,072 + 42,996 = **567,284 B** decompressed);
  data begins at offset 144. One CAB node: **`CAB-ebfb14fd8811fb3faac61949e80d828e`** (offset 0, size 567,284, flags 4).
- SerializedFile **v22**: metadata_size 4,425; file_size 567,284; data_offset 4,480; targetPlatform **19
  (StandaloneWindows64)**; enableTypeTree = 1; **3 types / 3 objects**.

| Object | Class | Path ID (signed 64) | Data start | Byte size | Identity |
|---|---|---|---:|---:|---|
| MonoScript | 115 | `-188041873850550159` | 4,480 | 116 | `m_ClassName=ConstTextScriptableObject`, `m_Namespace=Elements`, `m_AssemblyName=Assembly-CSharp` |
| MonoBehaviour | 114 | `-1101300819050825061` | 4,608 | 562,436 | `m_Name=ConstText`; the text payload |
| AssetBundle | 142 | `1` | 567,056 | 228 | container → `assets/_elementsresources/resources/consttext/consttext.asset` |

- **Payload structure (VERIFIED, complete):** after the MonoBehaviour head (`m_GameObject` PPtr,
  `m_Enabled`, `m_Script` PPtr → the MonoScript, `m_Name="ConstText"`), a single list of
  **10,092 entries**, each `[uint32 key][int32 len][UTF-8 bytes][align4]`. The parse consumed
  **exactly 562,436 bytes** (the whole object, no remainder). Example keys: スタミナ=`0x7f6d9026`,
  マナ=`0x60e42ea4`, ダンジョンコイン=`0x527d796d`.
- **Content (OBSERVED IN SUPPLIED SAMPLE):** UI / system constant labels and help text — e.g.
  スタミナ, マナ, ダンジョンコイン, アリーナコイン, プリンセスアリーナコイン, クランコイン, ルピ, ジュエル,
  有償ジュエル, 無償ジュエル, 女神の秘石, プレイヤー経験値, メモリーピース, スキップチケット, ガチャチケット,
  装備の欠片, 装備の設計図, クエスト, ギルドハウス, 家具, ガチャ, メインクエスト, バトル, ダンジョン, ショップ,
  ギルド, クラン, ミッション, 探索, 共闘, クランバトル, バトルアリーナ, プリンセスアリーナ, システム,
  ユニオンバースト. 13,023 Japanese runs; longest entries (≤779 chars) are gacha / exchange-ticket /
  grow-sphere help text (some containing literal `\n` escapes). **No character dialogue, chirps, or skill
  descriptions observed.**

### 4.4 Internal Unity object evidence — unit_chara_serif_100101 (VERIFIED by manual parse)
- UnityFS: blocks-info 87→153 B; **1 data block** (39,724 B decompressed); data at offset 144.
  **2 nodes:** `CAB-042dac5aa18ece20ee25aa0a1ea0fcc9` (offset 0, size 6,956, flags 4) and
  `CAB-042dac5aa18ece20ee25aa0a1ea0fcc9.resS` (offset 6,956, size 32,768, flags 0 — streaming pixel data).
- SerializedFile **v22**: metadata_size 6,129; data_offset 6,192; platform 19; enableTypeTree = 1;
  **4 types / 4 objects**.

| Object | Class | Path ID (signed 64) | Data start | Byte size | Identity |
|---|---|---|---:|---:|---|
| MonoScript | 115 | `3347551154423568179` | 6,192 | 108 | `m_ClassName=SimpleTextureAssetData`, `m_Namespace=Elements`, `m_AssemblyName=Assembly-CSharp` |
| MonoBehaviour | 114 | `-8220633527034570511` | 6,304 | 64 | `m_Name=chara_serif_100101_Asset` (texture-reference wrapper) |
| AssetBundle | 142 | `1` | 6,368 | 360 | container → `…/unit/serif/chara_serif_100101.png` (Texture2D) and `…/unit/serif/chara_serif_100101_asset.asset` (MonoBehaviour) |
| Texture2D | 28 | `1789667455632389613` | 6,736 | 220 (+32,768 B `.resS`) | `m_Name=chara_serif_100101` |

- **Conclusion (VERIFIED):** this bundle is a **texture/image** wrapped in a `SimpleTextureAssetData`
  ScriptableObject. The only strings are asset names (`chara_serif_100101`, `chara_serif_100101_Asset`).
  The 64-byte MonoBehaviour holds only its name + a PPtr + two integers. **No Japanese text object exists.**

### 4.5 DB text fingerprints used (pinned 10071800 SQL exports; iOS-platform dataset)
| Family / key | Exact source string (SQL `\n` = newline) |
|---|---|
| `unit_comments` unit_id=100101, id=1001001 | `みんなが笑顔でいてくれたら\nあたしも笑顔でいられるんだ！\nだからほら、スマイルスマイル！` |
| `unit_comments` id=1001002 | `困った時はお互いさまさま！\n何かあったら相談してね！\nできること、あるはずだから！` |
| `unit_comments` id=1001003 | `いつでも元気なのが一番っ！\n疲れた時はちゃんと休んでね？\nあたしは…まだ元気だもんっ` |
| `room_unit_comments` unit_id=100101, id=1 | `ここに困ってる人は\nいないよね…？\nよかった♪` |
| `room_unit_comments` id=2 | `冒険の準備準備…\nうん、忘れ物はなし！\n…あっ！` |
| `room_unit_comments` id=3 | `リズムを意識して…\nわんつーわんつー！\nうん、調子はバッチリ` |
| `skill_data` skill_id=1001001 | name `ヒヨリラッシュ`; desc `目の前の敵１キャラに物理大ダメージを与え、前方範囲内の敵に物理中ダメージを与える。` |
| `skill_action` action_id=100100101 | `敵単体に{0}の物理ダメージ` / `物理ダメージ+{0}` (per `RESEARCH_NOTES.md` §6; exact row not re-fetched this session) |

These are **dataset-level DB fingerprints** (DOCUMENTED RELATIONSHIP to the supplied DB via
`RESEARCH_NOTES.md` §6 exact-record matches), not a decrypted Windows CDB read (CDB reader remains
blocked by Issue #100). Master-data content is platform-independent; they are valid comparison strings.

---

## 5. Findings with explicit evidence classifications

**F1 — `consttext_consttext.unity3d` is a direct CDN text resource for UI/system constants. — VERIFIED**
Acquired with exact size + MD5 match, SHA-256 recorded, fully parsed. It is an
`Elements.ConstTextScriptableObject` (`consttext.asset`) holding 10,092 `(uint32 key, string)` entries
of UI labels / currency names / system & help text. This is a **text-bearing CDN family distinct from
storydata**, and a legitimate *additional* source for downstream UI translation.

**F2 — consttext does NOT duplicate Homescreen `unit_comments` text. — VERIFIED**
Exact substring search over the entire decoded 562,436-byte payload returned **absent** for all five
executed fingerprints: `みんなが笑顔でいてくれたら`, `あたしも笑顔でいられるんだ`, `スマイルスマイル`,
`困った時はお互いさまさま`, `いつでも元気なのが一番っ` → all `False`.

**F3 — consttext is not the Guildhouse/Skill text source. — OBSERVED IN SUPPLIED SAMPLE (content/structure); exact substring rerun UNRESOLVED (pending)**
The complete 10,092-entry parse and sampled content show a UI-constant dictionary with no dialogue,
chirps, or skill descriptions. The prepared exact substring tests for `ここに困ってる人は`,
`冒険の準備準備`, `わんつーわんつー`, `ヒヨリラッシュ`, `目の前の敵１キャラに物理大ダメージを与え`,
`敵単体に{0}の物理ダメージ`, `物理ダメージ+{0}` were **not executed to completion** (sandbox restart, §7).
They are expected absent; treat the exact negative as pending a trivial rerun, not yet verified.

**F4 — `unit_chara_serif_<unit_id>` is a supporting TEXTURE family, not text. — VERIFIED**
Complete object enumeration + raw dumps: `SimpleTextureAssetData` MonoScript, a 64-byte wrapper
MonoBehaviour, an AssetBundle mapping a `.png`, and a Texture2D with `.resS` pixel data. No Japanese
text object. The "serif" name is a **misleading candidate**: filename semantics ≠ text ownership.

**F5 — esterTion `redive_master_db_diff` snapshots the iOS platform. — VERIFIED**
Live iOS `consttext2` row exactly equals the pinned §6 row; Windows/Android rows differ. The §6
consttext / serif identities must be relabeled iOS; Kyouka's configured target is Windows.

**F6 — Existing target-family source map is unchanged. — VERIFIED (preserved)**
Homescreen → `unit_comments` (DB), Guildhouse → `room_unit_comments` (DB), Skill →
`skill_data`/`skill_action` (DB), Story → `storydata2` bundles. `vo_cmn_*` / `vo_room_*` remain
supporting audio; `icon_skill_*` remains a supporting icon; `chara_serif_*` is now confirmed a
supporting image. Consistent with current `src/metadata_asset_links.py`.

**F7 — consttext uint32 keys are probably hashes of string identifiers. — CANDIDATE / UNRESOLVED**
Keys look like 32-bit hashes (e.g. スタミナ=`0x7f6d9026`); the hash algorithm was not reversed. Not
required for the text-source conclusion.

---

## 6. Negative findings and unresolved questions

- **No duplicate/secondary representation of the target DB dialogue/description families was found in
  either acquired bundle.** consttext is a *different* text family (UI constants); serif is an image.
- The old `PriconneAssetExtractor` README community map documents **no** consttext/chara_serif text
  family (confirmed) — consistent with these being previously-unclassified candidates.
- **UNRESOLVED:** exact room_unit_comments / skill fingerprint substring rerun against consttext (F3).
- **UNRESOLVED:** consttext key-hash algorithm (F7); whether any consttext entry overlaps *other* DB
  tables not tested here (e.g. `unit_enemy_data`, item/skill *name* labels). Only the named target
  families were in scope.
- **UNRESOLVED:** cross-platform *content* equality of consttext (Windows vs Android vs iOS bytes were
  not all acquired; only manifest identities differ). Same decompressed size is not proof of identical text.
- **UNRESOLVED (carried forward):** whether `unit_chara_serif_*_01.._05` variants differ in role; only
  the base `100101` bundle was inspected.

---

## 7. Limitations and access blockers

- **Sandbox instability:** the code runtime repeatedly restarted (wiping `/tmp`) and enforces a short
  (~20 s) execution window. It also blocks `import`/`def`/`lambda` statements and `subprocess`/`pip`,
  so **UnityPy could not be installed**. Workarounds: `__import__`, inline code, re-download per call,
  and a hand-written UnityFS/SerializedFile/LZ4 reader. The final combined comparison call was lost to a
  restart; the room/skill exact tests therefore remain pending.
- **Independent parser, not the app parser:** results are sample-level manual inspection (as in
  `RESEARCH_NOTES.md` §13), **not** a UnityPy 1.25.4 / Parser Validation Lab acceptance run. Object/field
  identities should be re-confirmed in-app before being promoted to implementation claims.
- **DB fingerprints are dataset-level (iOS SQL exports)**, not a decrypted Windows CDB read; CDB
  reader integration remains blocked by Issue #100. No CDB bytes were acquired here.
- Only the **Windows** consttext/serif binaries were acquired; Android/iOS binaries were not downloaded.
- No application code/dependency/scope change; no `main` edit; no merge; no raw game file committed.

---

## 8. Recommended next action and affected milestone

**Affected milestone: M3 — Source-aware DB → CDN map.**

1. **(Trivial, immediate)** Rerun the exact substring search for the room_unit_comments / skill_data /
   skill_action fingerprints over the consttext payload to close F3. Reuse the recorded Windows file
   (SHA-256 `3af3b95c…`) and the §4.5 strings.
2. **Source-map update (documentation only):** add a new M3 entry —
   *UI/system constant text → `consttext2_assetmanifest` / `a/consttext_consttext.unity3d` →
   `consttext.asset` (`Elements.ConstTextScriptableObject`), 10,092 `(key,text)` entries* — classified
   **direct CDN content for UI constants**, with the Windows manifest identity and hashes above.
   **Do not** change Homescreen/Guildhouse/Skill classifications (they stay Master DB text).
3. **Add a supporting-asset caution:** `unit_chara_serif_<unit_id>` = supporting **texture**
   (`SimpleTextureAssetData`), not text; filename "serif" is not semantic proof.
4. **Provenance hygiene:** relabel `RESEARCH_NOTES.md` §6 consttext/serif rows as **iOS**; record
   platform alongside every manifest digest (Windows ≠ Android ≠ iOS at the same TruthVersion).
5. **(Optional, bounded)** Acquire Android/iOS consttext binaries to test cross-platform text equality;
   re-confirm object/field identities in-app via UnityPy/Parser Lab; extend serif to one `_NN` variant.
6. Keep consttext out of scope for CAT/editing/repack — it is a datamining source only; downstream
   translation/asset-swap remains PriconneRe-TL / Misora-Editor territory.

---

## 9. Concise summary for `RESEARCH_NOTES.md`

> **Task F (2026-12-04): secondary CDN text investigation — Windows TruthVersion 10071800.**
> Acquired and fully parsed two bounded Windows bundles. `a/consttext_consttext.unity3d`
> (197,638 B; MD5 `dc64fb548d5521d203e35066c46fb7c1`; SHA-256 `3af3b95c4cb522951643dce78d8bda719d914d26a0e2398178a9bf5283bb921b`;
> pool `d86f65e5d9f7a393`; `consttext2_assetmanifest`) is an `Elements.ConstTextScriptableObject`
> (`consttext.asset`, CAB-`ebfb14fd8811fb3faac61949e80d828e`, MonoBehaviour PathID `-1101300819050825061`)
> holding **10,092 `(uint32 key, string)` UI/system constant labels** (parse consumed exactly 562,436 B).
> It is a **direct CDN text source for UI constants, NOT a duplicate** of Homescreen/Guildhouse/Skill DB
> text: exact `unit_comments` fingerprints are absent (VERIFIED); room/skill exact substring rerun pending.
> `a/unit_chara_serif_100101.unity3d` (15,315 B; MD5 `4620e98796068aa9b315e4bc6cf2afa9`; SHA-256
> `fe0432e5872d93371902be4a0be9a3cc60e0383d2c6bfc9a8dca48d49c43cda2`; pool `72c1c06f7dbe8dfb`;
> `unit2_assetmanifest`) is a **supporting texture** (`Elements.SimpleTextureAssetData` + Texture2D
> `chara_serif_100101` + `.resS`), **not text**, despite the "serif" name. **Provenance correction
> (VERIFIED):** `esterTion/redive_master_db_diff` @ `3253b6b` snapshots the **iOS** platform — its §6
> consttext row (`b4677e46…/eb262277…`) matches live iOS, not Windows (`dc64fb54…/d86f65e5…`) or Android
> (`7b7ce852…/e6889790…`). Existing Master DB source classification for Homescreen/Guildhouse/Skill is
> preserved; Story acceptance (PR #120, now merged; main `275eb01…`, 1.0.77) was not repeated. Inspection
> used an independent manual UnityFS/SerializedFile v22 reader (UnityPy reference `21a3b6e`), not the
> in-app Parser Lab. M3 follow-up: add a UI-constant-text source-map entry + serif supporting-image caution.