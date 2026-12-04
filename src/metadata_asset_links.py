from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


@dataclass(frozen=True)
class MetadataAssetQuery:
    """One typed identifier lookup with an explicit provenance and manifest scope."""

    value: str
    role: str
    manifest_kinds: tuple[str, ...] = ("asset_bundle",)
    evidence: str = ""
    manifest_names: tuple[str, ...] = ()


@dataclass(frozen=True)
class MetadataAssetSearchPlan:
    query: str
    entity_label: str
    explanation: str
    alternate_queries: tuple[str, ...] = ()
    asset_queries: tuple[MetadataAssetQuery, ...] = ()

    @property
    def search_queries(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys((self.query, *self.alternate_queries)))

    @property
    def typed_queries(self) -> tuple[MetadataAssetQuery, ...]:
        if self.asset_queries:
            return self.asset_queries
        # Backward-compatible fallback for plans created by older callers.
        return tuple(
            MetadataAssetQuery(
                value=value,
                role="unclassified_identifier",
                manifest_kinds=("asset_bundle", "sound", "movie"),
                evidence="Unclassified numeric/text identifier; filename matches are candidates only.",
            )
            for value in self.search_queries
        )


@dataclass(frozen=True)
class MetadataAssetMatch:
    manifest_name: str
    asset_name: str
    kind: str
    size: int
    path: str
    hash: str = ""
    matched_queries: tuple[str, ...] = ()
    match_roles: tuple[str, ...] = ()
    match_evidence: tuple[str, ...] = ()
    # Exact CDN/manifest identity; path remains the local output-relative path.
    raw_path: str = ""
    # Manifest field-2 digest, distinct from hash (the CDN pool URL token).
    content_md5: str = ""

    @property
    def pool_token(self) -> str:
        """Return the CDN pool URL token (legacy public field: hash)."""
        return self.hash


def _nonempty_identifier(values: dict[str, Any], names: Iterable[str]) -> str:
    for name in names:
        value = values.get(name)
        if value not in (None, '', 0, '0'):
            return str(value).strip()
    return ''


def _positive_identifier(values: dict[str, Any], names: Iterable[str]) -> str:
    """Return the first non-empty, positive numeric or string identifier."""
    for name in names:
        value = values.get(name)
        if value in (None, "", 0, "0"):
            continue
        text = str(value).strip()
        if not text:
            continue
        try:
            if int(text) <= 0:
                continue
        except ValueError:
            pass
        return text
    return ""


_EXPLICIT_STORY_TABLE_COLUMNS: dict[str, str] = {
    "event_top_adv": "story_id",
    "empress_sfc_special_adv": "princess_select_story_id",
    "tower_schedule": "opening_story_id",
}

_VISUAL_AND_STORY_TABLE_COLUMNS: dict[str, tuple[tuple[str, str], ...]] = {
    "still": (
        ("still_id", "still_id"),
        ("unit_id", "unit_id"),
        ("unit_id_1", "still_unit_id"),
    ),
    "space_top_data": (
        ("still_id", "still_id"),
        ("bg_id", "bg_id"),
        ("prefab_id", "prefab_id"),
        ("unit_id", "unit_id"),
    ),
}


def _story_bundle_query(story_id: str, source_desc: str) -> MetadataAssetQuery:
    """Build a storydata2_assetmanifest-scoped query for storydata_<story_id>."""
    bundle_name = f"storydata_{story_id}"
    return MetadataAssetQuery(
        bundle_name,
        "story_id",
        ("asset_bundle",),
        (
            f"Story ID from {source_desc}={story_id}; the filename match must still "
            "be checked against the bundle's internal TextAsset/container content."
        ),
        ("storydata2_assetmanifest",),
    )


def _build_movie_search_plan(values: dict[str, Any]) -> MetadataAssetSearchPlan | None:
    """Build manifest-scoped subtitle, supporting video, and story queries for movie rows."""
    movie_id = _positive_identifier(values, ("movie_id",))
    story_id = _positive_identifier(values, ("story_id",))
    if not movie_id and not story_id:
        return None

    queries: list[MetadataAssetQuery] = []
    search_ids: list[str] = []
    label_parts: list[str] = []
    if movie_id:
        subtitle_name = f"storydata_movie_{movie_id}"
        search_ids.append(subtitle_name)
        queries.append(
            MetadataAssetQuery(
                subtitle_name,
                "movie_subtitle_filename",
                ("asset_bundle",),
                (
                    f"master.db movie.movie_id={movie_id} maps to the direct CDN subtitle "
                    f"MonoBehaviour candidate {subtitle_name} (Elements.SubtitleData) in "
                    "storydata2_assetmanifest; inspect the bundle before classifying its contents."
                ),
                ("storydata2_assetmanifest",),
            )
        )
        search_ids.append(movie_id)
        queries.append(
            MetadataAssetQuery(
                movie_id,
                "supporting_movie_filename",
                ("movie",),
                (
                    f"master.db movie.movie_id={movie_id} searches movie2manifest for "
                    "supporting video (.usm) media only, not text or subtitle source."
                ),
                ("movie2manifest",),
            )
        )
        label_parts.append(f"Movie {movie_id}")
    if story_id:
        story_query = _story_bundle_query(story_id, "movie.story_id")
        search_ids.append(story_query.value)
        queries.append(story_query)
        label_parts.append(f"Story {story_id}")

    return MetadataAssetSearchPlan(
        search_ids[0],
        "Movie · " + " · ".join(label_parts),
        (
            "Search storydata2_assetmanifest for the direct CDN subtitle MonoBehaviour "
            "candidate (storydata_movie_<movie_id>) and optional storydata_<story_id>, "
            "and search movie2manifest separately for supporting video media only (not text source)."
        ),
        tuple(search_ids[1:]),
        tuple(queries),
    )


def _build_visual_and_story_plan(
    table: str,
    values: dict[str, Any],
    visual_columns: tuple[tuple[str, str], ...],
) -> MetadataAssetSearchPlan | None:
    """Build visual/still queries alongside a manifest-scoped storydata_<story_id> query."""
    visual_queries: list[MetadataAssetQuery] = []
    seen_values: set[str] = set()
    for column, role in visual_columns:
        identifier = _positive_identifier(values, (column,))
        if not identifier or identifier in seen_values:
            continue
        seen_values.add(identifier)
        visual_queries.append(
            MetadataAssetQuery(
                identifier,
                role,
                ("asset_bundle",),
                (
                    f"master.db {table}.{column}={identifier} is a supporting visual/still "
                    "asset candidate; inspect the bundle before classifying its contents."
                ),
            )
        )

    story_id = _positive_identifier(values, ("story_id",))
    story_queries = (
        (_story_bundle_query(story_id, f"{table}.story_id"),) if story_id else ()
    )

    ordered_queries = (
        (*visual_queries, *story_queries)
        if table == "still"
        else (*story_queries, *visual_queries)
    )
    if not ordered_queries:
        return None

    search_ids = tuple(dict.fromkeys(item.value for item in ordered_queries))
    label = (
        f"Still · {search_ids[0]}"
        if table == "still"
        else f"{table} · {search_ids[0]}"
    )
    explanation = (
        "Search AssetBundle manifests for supporting visual/still assets and search "
        "storydata2_assetmanifest for the linked storydata_<story_id> candidate where present."
    )
    return MetadataAssetSearchPlan(
        search_ids[0],
        label,
        explanation,
        search_ids[1:],
        ordered_queries,
    )


def _identifier_from_record_key(result: Any) -> tuple[str, str]:
    """Use a row's actual SQLite primary-key label when its column is not curated."""
    record_key = str(getattr(result, "key", "") or "")
    for part in re.split(r"[;,]", record_key):
        if "=" not in part:
            continue
        name, value = (piece.strip() for piece in part.split("=", 1))
        if name.casefold().endswith("_id") and value not in ("", "0"):
            return value, name
    return "", ""


def _related_unit_search_ids(result: Any, unit_id: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Collect DB-backed prefab, homepage background, and My Page still identifiers."""
    derived = dict(getattr(result, 'derived', {}) or {})
    candidates: list[str] = []
    notes: list[str] = []

    unit_data = dict(derived.get('Related unit data for CDN search', {}) or {})
    if not unit_data and str(getattr(result, 'table_name', '')).casefold() == 'unit_data':
        unit_data = dict(getattr(result, 'values', {}) or {})
    prefab_ids = [
        str(unit_data[name]).strip()
        for name in ('prefab_id', 'prefab_id_battle')
        if unit_data.get(name) not in (None, '', 0, '0')
    ]
    for value in prefab_ids:
        if value != unit_id and value not in candidates:
            candidates.append(value)
    if prefab_ids:
        notes.append('prefab ID(s): ' + ', '.join(prefab_ids))

    background = dict(derived.get('Related homepage background for CDN search', {}) or {})
    bg_id = _nonempty_identifier(background, ('bg_id',))
    if bg_id:
        if bg_id != unit_id and bg_id not in candidates:
            candidates.append(bg_id)
        notes.append(f"homepage background bg_id={bg_id}")

    my_page_stills = derived.get('My Page still assets for CDN search', ()) or ()
    still_ids: list[str] = []
    still_character_ids: list[str] = []
    for item in my_page_stills:
        row = dict(item or {})
        still_id = _nonempty_identifier(row, ('still_id',))
        if still_id:
            still_ids.append(still_id)
            if still_id != unit_id and still_id not in candidates:
                candidates.append(still_id)
        internal_unit_id = _nonempty_identifier(row, ('unit_id_1',))
        if internal_unit_id:
            still_character_ids.append(internal_unit_id)
            if internal_unit_id != unit_id and internal_unit_id not in candidates:
                candidates.append(internal_unit_id)
    if still_ids:
        notes.append('My Page still ID(s): ' + ', '.join(dict.fromkeys(still_ids)))
    if still_character_ids:
        notes.append('My Page still character ID(s): ' + ', '.join(dict.fromkeys(still_character_ids)))
    return tuple(candidates), tuple(notes)

def _related_unit_asset_queries(
    result: Any,
    unit_id: str,
) -> tuple[MetadataAssetQuery, ...]:
    """Build typed CDN candidates from optional, schema-checked DB relationships."""
    derived = dict(getattr(result, "derived", {}) or {})
    candidates: list[MetadataAssetQuery] = []

    unit_data = dict(derived.get("Related unit data for CDN search", {}) or {})
    if not unit_data and str(getattr(result, "table_name", "")).casefold() == "unit_data":
        unit_data = dict(getattr(result, "values", {}) or {})
    for column in ("prefab_id", "prefab_id_battle"):
        value = _nonempty_identifier(unit_data, (column,))
        if value and value != unit_id:
            candidates.append(
                MetadataAssetQuery(
                    value,
                    column,
                    ("asset_bundle",),
                    f"master.db unit_data.{column} is linked to unit_id={unit_id}; bundle filename hit is still a candidate.",
                )
            )

    background = dict(derived.get("Related homepage background for CDN search", {}) or {})
    bg_id = _nonempty_identifier(background, ("bg_id",))
    if bg_id and bg_id != unit_id:
        candidates.append(
            MetadataAssetQuery(
                bg_id,
                "bg_id",
                ("asset_bundle",),
                f"master.db unit_background links bg_id={bg_id} to unit_id={unit_id}.",
            )
        )

    for item in derived.get("My Page still assets for CDN search", ()) or ():
        row = dict(item or {})
        still_id = _nonempty_identifier(row, ("still_id",))
        if still_id and still_id != unit_id:
            candidates.append(
                MetadataAssetQuery(
                    still_id,
                    "still_id",
                    ("asset_bundle",),
                    f"master.db still row links still_id={still_id} to character unit_id={unit_id}.",
                )
            )
        related_unit = _nonempty_identifier(row, ("unit_id_1",))
        if related_unit and related_unit != unit_id:
            candidates.append(
                MetadataAssetQuery(
                    related_unit,
                    "still_unit_id",
                    ("asset_bundle",),
                    f"master.db still row for unit_id={unit_id} references unit_id_1={related_unit}.",
                )
            )

    seen: set[tuple[str, str]] = set()
    unique: list[MetadataAssetQuery] = []
    for candidate in candidates:
        key = (candidate.value, candidate.role)
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return tuple(unique)


def build_metadata_search_plan(result: Any) -> MetadataAssetSearchPlan:
    """Create a DB-backed, identifier-only CDN search plan from a selected row."""
    table = str(getattr(result, "table_name", "")).casefold()
    values = dict(getattr(result, "values", {}) or {})

    if table in {
        "unit_comments",
        "room_unit_comments",
        "room_unit_comment",
        "unit_profile",
        "unit_data",
    }:
        unit_id = _nonempty_identifier(values, ("unit_id",))
        if unit_id:
            aliases, alias_notes = _related_unit_search_ids(result, unit_id)
            if table == "unit_comments":
                entity_label = f"Homescreen dialogue · Unit {unit_id}"
                intro = (
                    f"The known homescreen voice filename convention is vo_cmn_{unit_id}; "
                    "the dialogue text itself is already stored in master.db."
                )
            elif table in {"room_unit_comments", "room_unit_comment"}:
                entity_label = f"Guildhouse dialogue · Unit {unit_id}"
                intro = (
                    f"The known Guildhouse voice filename convention is vo_room_{unit_id}; "
                    "the chirp text itself is already stored in master.db. This query finds "
                    "supporting audio, not the text source."
                )
            elif table == "unit_profile":
                entity_label = f"Character profile · Unit {unit_id}"
                intro = "Search the character, background, and My Page still references linked by master.db."
            else:
                entity_label = f"Character assets · Unit {unit_id}"
                intro = "Search the character, background, and My Page references linked by master.db."
            detail = (
                " Related DB-backed IDs also searched: " + "; ".join(alias_notes) + "."
                if alias_notes
                else ""
            )
            voice_query = (
                MetadataAssetQuery(
                    f"vo_cmn_{unit_id}",
                    "homescreen_voice_filename",
                    ("sound",),
                    "Known homescreen voice filename convention vo_cmn_<unit_id>; this finds supporting audio, not the DB dialogue text.",
                ),
            ) if table == "unit_comments" else (
                MetadataAssetQuery(
                    f"vo_room_{unit_id}",
                    "guildhouse_voice_filename",
                    ("sound",),
                    "Known Guildhouse voice filename convention vo_room_<unit_id>; this finds supporting audio, not the DB chirp text.",
                ),
            ) if table in {"room_unit_comments", "room_unit_comment"} else ()
            unit_query = MetadataAssetQuery(
                unit_id,
                "unit_id",
                ("asset_bundle",),
                f"master.db {table}.unit_id identifies the character; a filename hit is only a supporting-resource candidate.",
            )
            related_queries = _related_unit_asset_queries(result, unit_id)
            return MetadataAssetSearchPlan(
                unit_id,
                entity_label,
                intro + detail,
                aliases,
                (*voice_query, unit_query, *related_queries),
            )

    if table == "unit_skill_data → skill_data → skill_action":
        unit_data = dict(values.get("unit_data") or {})
        active_skill = dict(values.get("active_skill_data") or {})
        base_skill = dict(values.get("base_skill_data") or {})
        action_records = values.get("skill_action_records") or ()

        unit_id = _nonempty_identifier(unit_data, ("unit_id",))
        prefab_ids = [
            _nonempty_identifier(unit_data, (column,))
            for column in ("prefab_id", "prefab_id_battle")
        ]
        skill_ids = [
            _nonempty_identifier(active_skill, ("skill_id",)),
            _nonempty_identifier(base_skill, ("skill_id",)),
        ]
        action_ids = [
            _nonempty_identifier(dict(action or {}), ("action_id",))
            for action in action_records
        ]
        icon_type_sources = (
            ("active skill", _nonempty_identifier(active_skill, ("icon_type",))),
            ("base skill", _nonempty_identifier(base_skill, ("icon_type",))),
        )
        ordered_ids = tuple(
            dict.fromkeys(
                value for value in (*prefab_ids, *skill_ids, *action_ids)
                if value and value != unit_id
            )
        )
        primary = unit_id or next(iter(ordered_ids), "")
        alternates = tuple(value for value in ordered_ids if value != primary)
        if primary:
            title = str(getattr(result, "title", "") or "Unit skill").strip()
            label = f"{title} · Unit {unit_id}" if unit_id else f"{title} · Skill {primary}"
            explanation = (
                "Search CDN manifests for this skill's owning Unit ID and database-linked "
                "prefab, skill, and action IDs. These are filename candidates, not proof "
                "that a bundle contains the skill definition."
            )
            query_specs: list[MetadataAssetQuery] = []
            if unit_id:
                query_specs.append(
                    MetadataAssetQuery(
                        unit_id,
                        "unit_id",
                        ("asset_bundle",),
                        "The owning unit is linked through unit_skill_data; a filename hit does not prove the bundle contains skill text.",
                    )
                )
            for column, value in zip(("prefab_id", "prefab_id_battle"), prefab_ids):
                if value and value != unit_id:
                    query_specs.append(
                        MetadataAssetQuery(
                            value,
                            column,
                            ("asset_bundle",),
                            "The prefab ID is linked from unit_data; inspect indexed Unity objects before treating the bundle as a skill resource.",
                        )
                    )
            for value in dict.fromkeys(skill_ids):
                if value:
                    query_specs.append(
                        MetadataAssetQuery(
                            value,
                            "skill_id",
                            ("asset_bundle",),
                            "Numeric skill ID from skill_data; ID namespaces can collide (for example, 1209003 is also a story_id), so this is an unverified filename candidate.",
                        )
                    )
            for value in dict.fromkeys(action_ids):
                if value:
                    query_specs.append(
                        MetadataAssetQuery(
                            value,
                            "action_id",
                            ("asset_bundle",),
                            "Numeric action_id referenced by skill_data; no direct CDN path is established by this reference alone.",
                        )
                    )
            # Documented JP resource mapping: skill_data.icon_type resolves only
            # a supporting icon in icon2_assetmanifest, never skill description text.
            seen_icon_types: set[str] = set()
            for source_label, icon_type in icon_type_sources:
                if not icon_type or icon_type in seen_icon_types:
                    continue
                seen_icon_types.add(icon_type)
                query_specs.append(
                    MetadataAssetQuery(
                        f"icon_skill_{icon_type}",
                        "skill_icon_filename",
                        ("asset_bundle",),
                        (
                            f"master.db skill_data.icon_type={icon_type} from the {source_label} "
                            "row maps to the documented skill-icon filename family. This is "
                            "the supporting icon asset, not the skill description text."
                        ),
                        ("icon2_assetmanifest",),
                    )
                )
            return MetadataAssetSearchPlan(
                primary, label, explanation, alternates, tuple(query_specs)
            )

    if table == "movie":
        movie_plan = _build_movie_search_plan(values)
        if movie_plan is not None:
            return movie_plan

    explicit_story_column = _EXPLICIT_STORY_TABLE_COLUMNS.get(table)
    if explicit_story_column:
        story_id = _positive_identifier(values, (explicit_story_column,))
        if story_id:
            story_query = _story_bundle_query(
                story_id, f"{table}.{explicit_story_column}"
            )
            return MetadataAssetSearchPlan(
                story_query.value,
                f"Story ID {story_id}",
                (
                    f"Search storydata2_assetmanifest for Story candidate {story_query.value} "
                    f"from {table}.{explicit_story_column}. Inspect the bundle's internal "
                    "TextAsset/container names before classifying its contents."
                ),
                (),
                (story_query,),
            )

    visual_columns = _VISUAL_AND_STORY_TABLE_COLUMNS.get(table)
    if visual_columns is not None:
        visual_story_plan = _build_visual_and_story_plan(table, values, visual_columns)
        if visual_story_plan is not None:
            return visual_story_plan

    if "story" in table:
        identifier = _nonempty_identifier(values, ("story_id",))
        key_label = "story_id"
        if not identifier:
            identifier, key_label = _identifier_from_record_key(result)
        label = f"Story ID {identifier}" if identifier else "Story metadata"
        requirement_id = _nonempty_identifier(values, ("requirement_id",))
        if (
            identifier
            and table == "story_detail"
            and len(identifier) == 7
            and identifier.startswith("1")
            and requirement_id
        ):
            related_ids, related_notes = _related_unit_search_ids(result, requirement_id)
            alternates = tuple(dict.fromkeys((requirement_id, *related_ids)))
            detail = (
                " The character-story requirement Unit ID and its DB-linked prefab, "
                "homepage background, and My Page still IDs are also searched where present."
            )
            if related_notes:
                detail += " Related DB-backed IDs: " + "; ".join(related_notes) + "."
            story_queries = [
                MetadataAssetQuery(
                    identifier,
                    "story_id",
                    ("asset_bundle",),
                    "Story ID from story_detail; verify the bundle's internal TextAsset/container name before classifying it.",
                    ("storydata2_assetmanifest",),
                )
            ]
            story_queries.append(
                MetadataAssetQuery(
                    requirement_id,
                    "requirement_unit_id",
                    ("asset_bundle",),
                    "story_detail.requirement_id identifies the character requirement for this character-story row.",
                )
            )
            story_queries.extend(_related_unit_asset_queries(result, requirement_id))
            return MetadataAssetSearchPlan(
                identifier,
                label,
                "Search the Story ID and its related character assets in the active CDN manifests." + detail,
                alternates,
                tuple(story_queries),
            )
        if identifier:
            return MetadataAssetSearchPlan(
                identifier,
                label,
                "Search the story ID only in Unity AssetBundle manifests. Inspect the bundle's internal TextAsset/container names before classifying its contents.",
                (),
                (
                    MetadataAssetQuery(
                        identifier,
                        "story_id",
                        ("asset_bundle",),
                        "Story ID from the story_id column of a story metadata table; the filename match must still be checked against the bundle's internal content.",
                        ("storydata2_assetmanifest",),
                    ),
                ),
            )
    elif "skill" in table:
        identifier = _nonempty_identifier(values, ("skill_id", "action_id"))
        if not identifier:
            identifier, _key_label = _identifier_from_record_key(result)
        label = f"Skill/action ID {identifier}" if identifier else "Skill metadata"
    else:
        identifier = _nonempty_identifier(
            values,
            (
                "unit_id",
                "story_id",
                "skill_id",
                "action_id",
                "comment_id",
                "enemy_id",
                "group_unit_id",
                "group_id",
                "voice_id",
                "id",
            ),
        )
        key_label = ""
        if not identifier:
            identifier, key_label = _identifier_from_record_key(result)
        if not identifier:
            for column, value in values.items():
                if str(column).casefold().endswith("_id") and value not in (None, "", 0, "0"):
                    identifier = str(value).strip()
                    key_label = str(column)
                    break
        label = (
            f"{table or 'Metadata'} · {key_label}={identifier}"
            if identifier and key_label
            else f"{table or 'Metadata'} · {identifier}" if identifier
            else "Metadata row"
        )
    if not identifier:
        raise ValueError(
            "The selected row has no supported Unit, Story, Skill, Action, Comment, "
            "Enemy, or Voice Group ID."
        )
    if table == "unit_enemy_data":
        enemy_queries = [
            MetadataAssetQuery(
                identifier,
                "enemy_unit_id",
                ("asset_bundle",),
                "unit_enemy_data.unit_id identifies the master enemy row; the description itself is already in master.db.",
            )
        ]
        prefab_id = _nonempty_identifier(values, ("prefab_id",))
        if prefab_id and prefab_id != identifier:
            enemy_queries.append(
                MetadataAssetQuery(
                    prefab_id,
                    "enemy_prefab_id",
                    ("asset_bundle",),
                    "unit_enemy_data.prefab_id is a DB-backed visual-resource candidate; verify the Unity object before treating it as the matching monster.",
                )
            )
        return MetadataAssetSearchPlan(
            identifier,
            label,
            "The monster description is stored in master.db. Search CDN only for possible supporting visual bundles; unit_id/prefab_id filename hits are not semantic proof.",
            tuple(item.value for item in enemy_queries[1:]),
            tuple(enemy_queries),
        )

    if table == "enemy_comment_override":
        return MetadataAssetSearchPlan(
            identifier,
            label,
            "This override description is already stored in master.db. Search Unity AssetBundle filenames only for possible supporting monster resources.",
            (),
            (
                MetadataAssetQuery(
                    identifier,
                    "enemy_id",
                    ("asset_bundle",),
                    "enemy_comment_override.enemy_id is an override-record identifier; no direct CDN mapping is established by that row.",
                ),
            ),
        )

    if "skill" in table:
        return MetadataAssetSearchPlan(
            identifier,
            label,
            f"Search actual CDN manifest filenames for identifier {identifier}. "
            "This numeric skill/action ID is only a candidate; the Master DB remains the source of the skill description.",
            (),
            (
                MetadataAssetQuery(
                    identifier,
                    "skill_or_action_id",
                    ("asset_bundle",),
                    "Numeric skill/action ID; no direct CDN path is proven by the DB row and IDs may overlap other namespaces.",
                ),
            ),
        )

    return MetadataAssetSearchPlan(
        identifier,
        label,
        f"Search actual CDN manifest filenames for identifier {identifier}. "
        "Matches are candidates; review names and sizes before downloading.",
        (),
        (
            MetadataAssetQuery(
                identifier,
                key_label or "metadata_identifier",
                ("asset_bundle", "sound", "movie"),
                "Generic ID/primary-key filename candidate; inspect its source and container before assigning a semantic category.",
            ),
        ),
    )

def iter_manifest_asset_matches(
    manifests: Iterable[Any],
    query: str,
    *,
    limit: int = 500,
    query_role: str = "unclassified_identifier",
    query_evidence: str = "",
    allowed_kinds: Iterable[str] | None = None,
) -> list[MetadataAssetMatch]:
    """Search manifest filenames and retain the exact DB query that found a match."""
    needle = (query or '').strip()
    if not needle:
        raise ValueError('A metadata identifier is required for CDN asset search.')
    active_limit = max(1, int(limit))
    results: list[MetadataAssetMatch] = []
    seen: set[tuple[str, str, str, str, str, str]] = set()
    allowed = None if allowed_kinds is None else {str(value) for value in allowed_kinds}
    for manifest in manifests:
        manifest_name = str(getattr(manifest, 'name', ''))
        class_name = type(manifest).__name__
        if class_name == 'Manifest':
            kind = 'asset_bundle'
        elif class_name == 'SoundManifest':
            kind = 'sound'
        elif class_name == 'MovieManifest':
            kind = 'movie'
        else:
            continue
        if allowed is not None and kind not in allowed:
            continue
        for item in manifest.get_files(needle, literal=True):
            asset_name = str(getattr(item, 'name', ''))
            raw_item_path = getattr(item, 'path', '')
            item_path = ""
            if raw_item_path:
                item_path_obj = Path(raw_item_path)
                base_dir = getattr(manifest, "_base_dir", None)
                try:
                    item_path = (
                        item_path_obj.relative_to(Path(base_dir)).as_posix()
                        if base_dir is not None
                        else item_path_obj.as_posix()
                    )
                except ValueError:
                    item_path = item_path_obj.as_posix()
            item_hash = str(getattr(item, "hash", "") or "")
            item_cdn_path = str(getattr(item, "raw_path", "") or "")
            key = (manifest_name, asset_name, kind, item_path, item_hash, item_cdn_path)
            if key in seen:
                continue
            seen.add(key)
            results.append(MetadataAssetMatch(
                manifest_name,
                asset_name,
                kind,
                max(0, int(getattr(item, 'size', 0) or 0)),
                item_path,
                item_hash,
                (needle,),
                (query_role,),
                (query_evidence,),
                item_cdn_path,
                str(getattr(item, "content_md5", "") or "").strip().casefold(),
            ))
            if len(results) >= active_limit:
                return results
    return results


def build_exact_regex(values: Iterable[str]) -> str:
    """Build an anchored regex that matches only the supplied distinct values."""
    unique = sorted({str(value) for value in values if str(value)})
    if not unique:
        return ''
    return '^(?:' + '|'.join(re.escape(value) for value in unique) + ')$'


__all__ = [
    'MetadataAssetMatch', 'MetadataAssetQuery', 'MetadataAssetSearchPlan',
    'build_exact_regex', 'build_metadata_search_plan', 'iter_manifest_asset_matches',
]
