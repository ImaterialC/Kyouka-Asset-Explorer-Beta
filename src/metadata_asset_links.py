from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


@dataclass(frozen=True)
class MetadataAssetSearchPlan:
    query: str
    entity_label: str
    explanation: str
    alternate_queries: tuple[str, ...] = ()

    @property
    def search_queries(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys((self.query, *self.alternate_queries)))


@dataclass(frozen=True)
class MetadataAssetMatch:
    manifest_name: str
    asset_name: str
    kind: str
    size: int
    path: str
    hash: str = ""


def _nonempty_identifier(values: dict[str, Any], names: Iterable[str]) -> str:
    for name in names:
        value = values.get(name)
        if value not in (None, '', 0, '0'):
            return str(value).strip()
    return ''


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
                intro = f"The known Guildhouse voice filename convention is vo_room_{unit_id}."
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
            return MetadataAssetSearchPlan(
                unit_id, entity_label, intro + detail, aliases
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
            return MetadataAssetSearchPlan(
                primary, label, explanation, alternates
            )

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
            return MetadataAssetSearchPlan(
                identifier,
                label,
                "Search the Story ID and its related character assets in the active CDN manifests." + detail,
                alternates,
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
    return MetadataAssetSearchPlan(
        identifier,
        label,
        f"Search actual CDN manifest filenames for identifier {identifier}. "
        "Matches are candidates; review names and sizes before downloading.",
    )

def iter_manifest_asset_matches(manifests: Iterable[Any], query: str, *, limit: int = 500) -> list[MetadataAssetMatch]:
    """Search parsed asset/sound/movie manifests by literal filename text."""
    needle = (query or '').strip()
    if not needle:
        raise ValueError('A metadata identifier is required for CDN asset search.')
    active_limit = max(1, int(limit))
    results: list[MetadataAssetMatch] = []
    seen: set[tuple[str, str, str, str, str]] = set()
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
            key = (manifest_name, asset_name, kind, item_path, item_hash)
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
    'MetadataAssetMatch', 'MetadataAssetSearchPlan', 'build_exact_regex',
    'build_metadata_search_plan', 'iter_manifest_asset_matches',
]
