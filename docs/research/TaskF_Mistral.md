# Secondary CDN Text and Supporting-Asset Investigation (Task F)

**Research date:** 2026-12-04
**Milestone:** M3 — Source-aware DB → CDN map
**Priority:** Medium–High
**Proposed repository home:** `docs/research/SECONDARY_CDN_TEXT_INVESTIGATION_2026-12-04.md`
**Main baseline inspected:** `9e6b07dddcd58527043f98237669414ac8de100a` (application 1.0.76); active PR #120 head `b1bec8fd761e0d58cb12254f515e2c70a4f1c265` (documentation/source-role sync, application 1.0.77) was checked and contains no consttext or serif work.

---

## 1. Research objective and scope

Investigate whether any already-known Master DB text families (Homescreen `unit_comments`, Guildhouse `room_unit_comments`, Skill `skill_data`/`skill_action`, Story scripts) have duplicate or secondary text-bearing representations in original CDN resources, with `consttext_consttext.unity3d` as the primary candidate and a small, defensible set of other text-named manifest families as secondary candidates.

This is a source investigation, not a blanket CDN scan. The existing source map (Master DB is the text source; `vo_cmn_*`/`vo_room_*` are supporting audio; `icon_skill_*` is a supporting icon; `storydata_*` is the Story bundle family) is preserved unless raw evidence forces a change.

## 2. Sources and pinned revisions

| Source | Pinned revision | Used for |
| :--- | :--- | :--- |
| `esterTion/redive_master_db_diff` | commit `3253b6b85f1cbccc61602fba174b51f1c05b7c3f` (TruthVersion 10071800 snapshot, previously pinned in `RESEARCH_NOTES.md` Section 6) | `+manifest_consttext2.txt`, `+manifest_unit2.txt`, `+manifest_howtoplay2.txt`, `+manifest_room2.txt`, root manifest inventory |
| `ImaterialC/PriconneAssetExtractor` | commit `122eda14a390d1f7b911c2c408dd71df7ac2d64f` (2026-11-30) | second consttext manifest revision; README resource-map section (re-read; unchanged from the documented map) |
| `KiruyaMomochi/RediveExtract` | head `3fde424aded5551dd88ad78f684c6c9bcb4c80f3` | `ConstTextResource.cs` decoder and generated `TextId.cs` enum |
| `cc004/PCRCalculator` | commit `8dfb8221512fc6a6101b57940ffa2905c134962b` (2026-11-29, previously pinned) | decompiled JP game code: `eBundleId.cs`, `eResourceId.cs` |
| `cca2878/OpenPCR` | head `0c013674d363d4077e9bc6f8a47d55d0d6237930` | reimplemented engine: `eTextId.cs`, `eResourceId.cs`, `CustomUILabel.cs`, `ViewManager.cs`, `UnitUiCtrl.cs` |
| Kyouka repository | main `9e6b07d…`, PR #120 | `AGENTS.md`, `AI_INDEX.md`, `RESEARCH_NOTES.md`, `ROADMAP.md`; code search for `consttext`/`serif` |

License notes carried from prior research: PCRCalculator uses a custom noncommercial source-sharing license and decompiled client code; RediveExtract and OpenPCR were read as references only. No third-party source was copied into Kyouka.

## 3. Methodology and tools actually used

1. Read `AGENTS.md` and `AI_INDEX.md` at the pinned main baseline; re-read `RESEARCH_NOTES.md` Sections 3, 6, 8, 9 and the M3 roadmap section.
2. Re-verified the consttext manifest row at the pinned 10071800 snapshot and at the PriconneAssetExtractor snapshot (two independent manifest revisions).
3. Attempted a bounded acquisition of exactly one CDN file (the consttext bundle) through the public pool endpoint used by prior research. The retrieval environment refused automated access to the binary endpoint; **no raw bytes were obtained and no experiment on the bundle payload was executed**. All payload-level statements below come from pinned third-party source code, not from this run's execution.
4. Enumerated all 55 manifest families in the pinned snapshot and grepped `+manifest_unit2.txt` (5,466 rows) and `+manifest_room2.txt` (2,655 rows) for text-named families.
5. Inspected pinned third-party decoder and engine code for the consttext payload structure and TextId semantics, and grepped the generated TextId enums (6,248 and 9,855 entries) for any identifier matching the four DB families.
6. Code-searched the Kyouka repository and `PriconneAssetExtractor` for `consttext`, `serif`, `howtoplay`: zero hits in both.

No UnityPy run, no local bundle parse, and no DB query were performed in this run. Nothing here repeats the PR #120 Story acceptance tests.

## 4. Raw evidence and manifest identities

### 4.1 Consttext manifest identity — two pinned revisions

`+manifest_consttext2.txt` at the 10071800 snapshot contains **exactly one row** (file blob SHA `d3dbf903d22f225705c7a41b10c2853bd219645b`):

```text
a/consttext_consttext.unity3d,b4677e46e708872ed9f22d3033289fd8,eb262277b5d1cfc7,tutorial0,197638,
```

| Field | Value | Meaning per prior research |
| :--- | :--- | :--- |
| Original CDN path | `a/consttext_consttext.unity3d` | field 1 |
| Content MD5 | `b4677e46e708872ed9f22d3033289fd8` | field 2, byte-level digest |
| CDN pool token | `eb262277b5d1cfc7` | field 3, pool path token (`/dl/pool/AssetBundles/eb/…`) |
| Column-4 tag | `tutorial0` | manifest group/dependency label as observed; semantics unverified |
| Expected size | 197,638 bytes | field 5 |

Pinned row: [`+manifest_consttext2.txt` at 3253b6b8](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_consttext2.txt).

The `ImaterialC/PriconneAssetExtractor` snapshot at `122eda14` (2026-11-30) lists a **different revision** of the same path:

```text
a/consttext_consttext.unity3d,2272955636b180497e5d553594fa1316,880cd3d3914b7e7f,tutorial0,194924,
```

Pinned row: [`manifest/consttext2_assetmanifest` at 122eda14](https://github.com/ImaterialC/PriconneAssetExtractor/blob/122eda14a390d1f7b911c2c408dd71df7ac2d64f/manifest/consttext2_assetmanifest).

Additional historical community manifest snapshots inspected via code search show the same single-row family at sizes 71,158 / 100,448 / 104,840 / 108,627 / 146,726 / 148,865 / 152,984 / 157,802 / 177,753 / 183,080 bytes across older manifest formats (older snapshots omit the pool-token column). The bundle therefore **changes with game updates** (growth consistent with an accumulating string table), which reinforces that manifest identity (TruthVersion + revision + field-2 MD5) must be pinned per research run, exactly as the Story samples were.

### 4.2 Acquisition attempt result (negative)

A single targeted retrieval of `https://redive.estertion.win/dl/pool/AssetBundles/eb/eb262277b5d1cfc7` (the field-3 pool token, first two hex characters as prefix, per the verified pool pattern in `RESEARCH_NOTES.md` Section 6) was refused by the retrieval environment ("site does not allow automated access or returned no readable content"). This mirrors the DNS/fetch failures recorded for CDB acquisition in prior sections.

**Consequences:** no actual byte size, MD5, or SHA-256 of any acquired file is available from this run; no internal Unity object, Path ID, or text field of any consttext/serif bundle was inspected; no exact JP text fingerprint comparison was executed. Everything in Section 5 that describes payload content is classified `DOCUMENTED RELATIONSHIP` (pinned third-party decoder/engine source), never `VERIFIED` by this run.

## 5. Findings with evidence classifications

### F1 — The consttext bundle is a keyed UI/system string table, structurally unlike any of the four DB text families — `DOCUMENTED RELATIONSHIP`

The pinned `RediveExtract` decoder documents the payload structure: [`ConstTextResource.cs`](https://github.com/KiruyaMomochi/RediveExtract/blob/3fde424aded5551dd88ad78f684c6c9bcb4c80f3/src/RediveExtract/Resources/ConstTextResource.cs) opens the asset file, takes its `MonoBehaviour`, and reads a `dataArray` field whose elements are `{ TextId: int, TextString: string }` pairs (with `\n` escape normalization on export). Its own doc comment describes the resource as: "Priconne saves strings in an object, and reference them in other places, like a embedded database."

The TextId key space is fully enumerated in two independent sources:

- [`RediveExtract` generated `TextId.cs`](https://github.com/KiruyaMomochi/RediveExtract/blob/3fde424aded5551dd88ad78f684c6c9bcb4c80f3/src/RediveExtract/Generated/TextId.cs) (251,001 bytes, **6,248 entries**): `SYSTEM_TEXT_*`, `SYSTEM_DOWNLOAD_ERROR_*`, `SERVER_ERROR_*`, `SERVER_MAINTENANCE*`, `NOTIF_*`, `DIALOG_*`, `CLAN_BATTLE_*`, `CAMPAIGN_*`, `MY_PARTY_*`, `MINIGAME_*`, `ROOM_ITEM_*`, `PARTY_EDIT_*`, and similar.
- The reimplemented engine's own enum [`OpenPCR` `eTextId.cs`](https://github.com/cca2878/OpenPCR/blob/0c013674d363d4077e9bc6f8a47d55d0d6237930/src/OpenPCR.Engine/Elements/eTextId.cs) (429,903 bytes, **9,855 entries**), which begins with the identical `SYSTEM_TEXT_0004 = 1565398873` entry, confirming the same key space from a second, engine-side source.

Grep of both enums for family-identifying names returned: `UNIT_COMMENT`-pattern **0 hits**, `SERIF`-pattern **0 hits**; the 136/305 "skill"/"story" hits are UI labels (`SKILL_TEXT_DAMAGE`, `EX_SKILL`, `MAIN_SKILL_1`, `STORY_LIST`, `THIRD_LOGIN_BONUS_STORY_TITLE`), i.e., screen captions and menu strings, not skill descriptions or story scripts.

Engine-side consumption confirms the role: the decompiled game code ([`eResourceId.cs`](https://github.com/cc004/PCRCalculator/blob/8dfb8221512fc6a6101b57940ffa2905c134962b/Assets/Scrips/Elements/eResourceId.cs) and [`eBundleId.cs`](https://github.com/cc004/PCRCalculator/blob/8dfb8221512fc6a6101b57940ffa2905c134962b/Assets/Scrips/Elements/eBundleId.cs)) defines `CONST_TEXT = 2132945385` as a first-class engine resource/bundle id, and the reimplemented engine addresses UI label strings by enum key ([`CustomUILabel.cs`](https://github.com/cca2878/OpenPCR/blob/0c013674d363d4077e9bc6f8a47d55d0d6237930/src/OpenPCR.Engine/Elements/CustomUILabel.cs) `SetText(eTextId, …)`, `ViewManager.OpenNoticeWindow(eTextId…)`, `UnitUiCtrl` using `eTextId.DISABLE_SPEED_BUTTON_P_SKILL`).

**Interpretation:** consttext is a **separate authoritative text family** (game UI/system messages), addressed by integer TextId, not by unit_id/skill_id/story_id. It is not a duplicate, mirror, or secondary representation of `unit_comments`, `room_unit_comments`, `skill_data`/`skill_action`, or Story scripts. This matches the manifest's single-row, tutorial-tagged layout: one bundle, no per-unit/per-story partitioning.

### F2 — consttext contains no documented overlap with the four DB text families — `DOCUMENTED RELATIONSHIP` at identifier level, `UNRESOLVED` at string level

At the identifier level, zero TextId names correspond to homescreen comments, guildhouse chirps, skill description rows, or story script identities (F1). At the string level, the exact JP fingerprint comparison required by the task (e.g., `みんなが笑顔でいてくれたら…` from `unit_comments` 100101, `ここに困ってる人は…` from `room_unit_comments` 100101, `ヒヨリラッシュ` from `skill_data`, story TITLE/SITUATION strings) **could not be executed** because no bytes were acquired. The fingerprint set from `RESEARCH_NOTES.md` Sections 2 and 13 remains the correct comparison set for the follow-up in Section 8.

### F3 — `unit_chara_serif_<unit_id>[_NN].unity3d` is the strongest secondary text-bearing candidate — `CANDIDATE`

In `+manifest_unit2.txt` at the pinned snapshot, 5,466 rows partition into `unit_chara_*` (1,638), `unit_icon_*` (2,690), `unit_thumb_*` (1,138); **1,284 rows are `unit_chara_serif_*`** (serif = セリフ, "lines/dialogue"), tagged `tutorial2` in manifest column 4. Example pinned rows (field 2 MD5 / field 3 pool token):

```text
a/unit_chara_serif_100101.unity3d,961f33bb4792b88c1a08f6508d292e66,c39b0efedb5e9f7f,tutorial2,12749,
a/unit_chara_serif_100101_01.unity3d,f1235e538d5558b620efa5c77587e439,bc1fea15c7ee7d4c,tutorial2,14012,
```

Pinned source: [`+manifest_unit2.txt` at 3253b6b8](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_unit2.txt).

Decompiled engine code reserves dedicated resource ids `UNIT_CHARA_SERIF = 1388457329`, `UNIT_CHARA_SERIF_ASSET = 1792813790`, `UNIT_CHARA_SERIF_RARITY = 1677577444`, `UNIT_CHARA_SERIF_RARITY_ASSET = 1786263692` (alongside `UNIT_CHARA_NAME`/`UNIT_CHARA_NAME_ASSET`) in both [PCRCalculator `eResourceId.cs`](https://github.com/cc004/PCRCalculator/blob/8dfb8221512fc6a6101b57940ffa2905c134962b/Assets/Scrips/Elements/eResourceId.cs) and [OpenPCR `eResourceId.cs`](https://github.com/cca2878/OpenPCR/blob/0c013674d363d4077e9bc6f8a47d55d0d6237930/src/OpenPCR.Engine/Elements/eResourceId.cs).

This is filename- and enum-level evidence only. No decoder for the serif payload was found in any inspected repository, no object was inspected, and no string comparison was run. Per the evidence rules, this remains a **candidate**: a per-unit bundle family whose name suggests character display lines, semantically distinct from the DB `unit_comments` homescreen family, and possibly duplicating nothing currently in the DB source map (or duplicating some of it — unproven either way). It must not be relabeled as a text source without raw inspection.

### F4 — Additional text-named manifest families exist but have no text evidence — `CANDIDATE` / `UNRESOLVED`

- `+manifest_howtoplay2.txt` (297 rows at the pinned snapshot), e.g. `a/howtoplay_defeat_tips_11.unity3d,93dd3110a3501e663217e02d0a33ffc9,bfdf689216a14faf,tutorial2,114467,` — how-to-play/defeat-tip panel bundles; plausibly text-bearing UI, payload unverified. Pinned: [`+manifest_howtoplay2.txt`](https://github.com/esterTion/redive_master_db_diff/blob/3253b6b85f1cbccc61602fba174b51f1c05b7c3f/%2Bmanifest_howtoplay2.txt).
- `+manifest_room2.txt` contains small non-visual-named subfamilies (`room_navi_*`, 14 rows) that could carry room-UI text; payload unverified.
- `+manifest_comic2.txt`, `+manifest_font2.txt` are other non-graphic-DB families; no text-role evidence collected in this bounded pass.

### F5 — Kyouka and its sibling extractor currently have zero consttext/serif coverage — `VERIFIED`

GitHub code search over `ImaterialC/Kyouka-Asset-Explorer-Beta` and `ImaterialC/PriconneAssetExtractor` for `consttext`, `unit_chara_serif`, and `howtoplay` returns **no hits** in source, tests, or docs. The existing `metadata_asset_links.py` Homescreen/Guildhouse voice conventions (`vo_cmn_<unit_id>` / `vo_room_<unit_id>` scoped to sound manifests, per `RESEARCH_NOTES.md` Section 3 and the PR #120 test update) are unchanged and remain correct as *supporting audio* links. The documented resource map in the [PriconneAssetExtractor README](https://github.com/ImaterialC/PriconneAssetExtractor/blob/122eda14a390d1f7b911c2c408dd71df7ac2d64f/README.md) likewise documents no consttext or serif relationship.

### F6 — No DB-side representation of the consttext TextId space is currently mapped — `UNRESOLVED`

The 10071800 SQL export set (2,024 hashed `v1_*.sql` files) was previously matched to five semantic tables; none of the matched families corresponds to consttext TextIds, and the supplied `master(2).db` research notes list no table named like `const_text`. Whether any current DB table mirrors the TextId space was **not verified** in this run (the DB was not openable here); a cheap read-only schema check is listed in Section 8.

## 6. Negative findings and unresolved questions

**Negative findings (with classification):**

1. No pinned evidence found anywhere in this run supports that `consttext_consttext.unity3d` duplicates Homescreen, Guildhouse, Skill-description, or Story text — identifier-level negative at `DOCUMENTED RELATIONSHIP` strength, string-level negative untested.
2. No decoder or decoded dump for consttext or serif payloads exists in the searched public repositories (code search for `ExtractConstText`, `consttext_consttext` payload dumps, `SYSTEM_DOWNLOAD_ERROR_TITLE` string dumps found only the enum/decoder sources themselves).
3. Kyouka's current source map needs no correction from this investigation: Master DB remains the text source for all four DB families; audio/icon/story relationships stand as previously documented.

**Unresolved questions:**

1. What object types does `consttext_consttext.unity3d` actually contain (MonoBehaviour with TypeTree? TextAsset?), and do the actual internal strings match the `TextId`/`TextString` structure? (`UNRESOLVED` — needs acquisition + UnityPy inspection.)
2. Do any consttext `TextString` values exactly equal any DB fingerprint string? (Expected no; untested.)
3. What does `unit_chara_serif_*.unity3d` contain, and is any of it identical to DB text? (`UNRESOLVED`.)
4. What is the manifest column-4 tag semantics (`tutorial0` for consttext, `tutorial2` for serif/howtoplay, `common` for storydata)? Observed but not verified; do not build logic on it.
5. Does any current Master DB table mirror the TextId space? (Cheap follow-up.)
6. Why did the consttext bundle grow from ~71 KB to ~198 KB across manifest revisions, and what changed? (Only answerable with two acquired revisions.)

## 7. Limitations and access blockers

- The retrieval environment refused automated access to the CDN pool binary endpoint (single bounded attempt, then stopped per the tool's no-retry guidance). This is an environment/access failure, not evidence that the manifest rows are invalid — same pattern as the CDB acquisition failures recorded in `RESEARCH_NOTES.md` Sections 6 and 11.
- UnityPy was not available in this runtime; no bundle parse of any kind was executed.
- The payload descriptions rest on pinned third-party source (RediveExtract decoder; decompiled enums; OpenPCR reimplementation). PCRCalculator carries a custom noncommercial license and contains decompiled client code; treat all of it as reference evidence only, with no code reuse into Kyouka.
- Older consttext manifest rows were seen through GitHub code search results; their individual repository commits were not each pinned, so they are cited as historical observations, not as primary pinned revisions.

## 8. Recommended next action and affected milestone

**Milestone M3 (Source-aware DB → CDN map).** Recommended next actions, in order:

1. **Bounded two-file acquisition in a UnityPy-enabled environment** (mirrors `RESEARCH_NOTES.md` Section 9 item 6, now with pinned identities):
   - `a/consttext_consttext.unity3d` — 197,638 bytes, MD5 `b4677e46e708872ed9f22d3033289fd8`, pool token `eb262277b5d1cfc7` (verify field-2 MD5 + size during download per the PR #33 integrity path; record SHA-256 additionally).
   - `a/unit_chara_serif_100101.unity3d` — 12,749 bytes, MD5 `961f33bb4792b88c1a08f6508d292e66`, pool token `c39b0efedb5e9f7f`.
2. **Inspect internal objects** (Parser Validation Lab or the same read-only UnityFS/SerializedFile script used for the Story samples): enumerate object names, Path IDs, types; for consttext confirm/refute the `dataArray` → `TextId`/`TextString` structure; for serif record every text-bearing field.
3. **Run the exact JP fingerprint comparison** against the established DB fingerprints (Homescreen 100101 line, Guildhouse 100101 chirp, `skill_data` 1001001 name/description, `story_detail` 1001012 title/sub_title) and against the full consttext TextString set if the structure confirms.
4. **Cheap DB schema check:** confirm read-only whether any current DB table mirrors the TextId space.
5. **Update the source map only with raw evidence.** If F1 confirms, add consttext to the M3 map as its own family ("UI/system constant text, keyed by TextId, separate authoritative source, not a duplicate of any DB text family") — do not attach it to Homescreen/Guildhouse/Skill rows. If the serif bundle yields exact DB matches, reclassify that relationship; otherwise keep it `CANDIDATE`.

Per `ROADMAP.md` M3 guidance, the correct outcome if no CDN text relation is proven is to **preserve the Master DB source classification** for all four families, which this investigation recommends unchanged today.

## 9. Summary suitable for `RESEARCH_NOTES.md`

```markdown
## 14. Secondary CDN text families — consttext and unit_chara_serif (2026-12-04, Task F)

Evidence label: DOCUMENTED RELATIONSHIP (pinned third-party decoder/engine source).
No raw CDN bytes were acquired in this run; all payload-level statements are
source-derived, not executed experiments. Access blocker: CDN pool binary fetch
refused by the retrieval environment.

- `+manifest_consttext2.txt` at 10071800 (commit 3253b6b8) has exactly one row:
  `a/consttext_consttext.unity3d,b4677e46e708872ed9f22d3033289fd8,eb262277b5d1cfc7,tutorial0,197638,`.
  PriconneAssetExtractor snapshot 122eda14 lists a different revision of the same
  path (MD5 2272955636b180497e5d553594fa1316, 194,924 bytes): the bundle changes
  with game updates; pin TruthVersion + revision + field-2 MD5 per run.
- RediveExtract (3fde424) `ConstTextResource.cs` documents the payload as a
  MonoBehaviour `dataArray` of {TextId:int, TextString:string} pairs. Its
  generated `TextId.cs` (6,248 entries) and OpenPCR's engine `eTextId.cs`
  (9,855 entries) enumerate UI/system strings only (SYSTEM_*, SERVER_ERROR_*,
  DIALOG_*, SKILL_TEXT_* labels, ...). Zero TextId names correspond to
  unit_comments / room_unit_comments / skill descriptions / story scripts.
- Decompiled game code (PCRCalculator 8dfb822) defines `CONST_TEXT = 2132945385`
  as an engine resource/bundle id; the reimplemented engine resolves UI labels
  by `eTextId`. Conclusion: consttext is a separate authoritative UI/system
  text family, not a duplicate or secondary source for the four DB families.
  String-level comparison was not executed (no bytes); expected overlap: none.
- `unit_chara_serif_<unit_id>[_NN].unity3d` (1,284 rows in unit2 manifest,
  tagged `tutorial2`) is the strongest remaining secondary text candidate;
  engine code reserves UNIT_CHARA_SERIF/_ASSET/_RARITY ids. Filename+enum
  evidence only: stays CANDIDATE; do not attach it to DB text families.
- Kyouka source/docs and PriconneAssetExtractor contain zero consttext/serif
  references (code-search VERIFIED). Existing Homescreen/Guildhouse/Skill/
  Story source classifications are unchanged and remain correct.
- Next: bounded acquisition of consttext (197,638 B, MD5 b4677e46...) and
  unit_chara_serif_100101 (12,749 B, MD5 961f33bb...) in a UnityPy-enabled
  environment; object inspection; exact JP fingerprint comparison; cheap DB
  schema check for a TextId-mirroring table. Milestone M3.
```