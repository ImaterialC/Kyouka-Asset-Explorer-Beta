# **Task B — Monster Text: Original CDN Source Investigation**



PR #120 verified merged

Monster source mapping still under investigation



**Important baseline correction:** the repository's live state differs from the research handoff.

I confirmed that PR #120 was merged on December 4, 2026. Its final merged PR head was `71e0413f02f10d9e81ebc44b8fd8e802ef0ef2c5`, and its merge commit was `275eb01ec434fbe5f70ea047c54c9b35a6a42494`. The supplied baseline `9e6b07d...` was the PR's base, not the latest post-merge state. The PR also updated the application to version `1.0.77`.

Consequently, I am treating the live `main` branch as authoritative and keeping the Monster investigation separate from the already-completed Story acceptance work.

## **1. Preliminary findings**

The existing research contains a strong lead that must not be confused with proof of CDN ownership.

| Question                                                                           | Preliminary result                                                        | Classification                |
| ---------------------------------------------------------------------------------- | ------------------------------------------------------------------------- | ----------------------------- |
| Where is the core Monster description stored?                                      | `unit_enemy_data` in Master DB                                            | `OBSERVED IN SUPPLIED SAMPLE` |
| Is Monster Japanese text present in a published JP SQL dataset?                    | Yes, matching records in the pinned TruthVersion 10071800 export          | `DOCUMENTED RELATIONSHIP`     |
| Does a Monster-specific Unity bundle contain the descriptions?                     | Not established                                                           | `UNRESOLVED`                  |
| Is `enemy_comment_override` a real table?                                          | Present in the supplied DB snapshot and recognized by current Kyouka code | `OBSERVED IN SUPPLIED SAMPLE` |
| Does the override table have a proven relationship to another table?               | Kyouka implements an exact `enemy_id` join to `enemy_parameter`           | `DOCUMENTED RELATIONSHIP`     |
| Is either Monster text source proven to belong to an acquired original CDN bundle? | No                                                                        | `UNRESOLVED`                  |

There is an important distinction here: the existing research already identifies the Master DB as a source of Monster descriptions. That does not prove that no duplicated representation exists elsewhere in the game resources.

**The strongest existing evidence:** the 10071800 JP SQL export contains a 2,482-row, 13-column Monster table mapped to `unit_enemy_data`. The research identifies `unit_id=200100`, the Japanese name `ウキキー`, and its complete Japanese comment as a matching record. The same research explicitly says that `enemy_comment_override` has not yet been mapped to a separate export.

Source: [Pinned 10071800 research snapshot](https://github.com/ImaterialC/Kyouka-Asset-Explorer-Beta/blob/main/RESEARCH_NOTES.md?utm_source=chatgpt.com).

## **2. Actual Kyouka source behavior**

I inspected the current `main` source, particularly:

- `src/metadata_catalog.py`
- `src/metadata_asset_links.py`
- `src/master_db_translation.py`
- `docs/ledger/MASTER_DB.md`
- `docs/ledger/INVENTORY_AND_EVIDENCE.md`

Several findings matter:

**A. Core Monster records**

`metadata_catalog.py` recognizes `unit_enemy_data` as the Monster description table. Its group definition requires `unit_id`, `unit_name`, and either `comment` or `description`.

**B. Visual-resource candidates**

`metadata_asset_links.py` creates two distinct query roles:

- `enemy_unit_id`, derived from `unit_enemy_data.unit_id`.
- `enemy_prefab_id`, derived from `unit_enemy_data.prefab_id`.

The source explicitly describes the prefab lookup as a possible visual-resource candidate. It does not claim that a filename match establishes Monster ownership.

**C. Override records**

`enemy_comment_override` is handled separately. Its `enemy_id` is treated as the override-record identifier, not as proof of a CDN relationship.

**D. Existing relationship logic**

`master_db_translation.py` attempts the exact relationship:

`enemy_comment_override.enemy_id = enemy_parameter.enemy_id`

It preserves unmatched override records and labels their relationship status rather than inventing a join.

These are `VERIFIED` findings about the repository's current source code, not proof of the schema or contents of the latest downloaded game database.