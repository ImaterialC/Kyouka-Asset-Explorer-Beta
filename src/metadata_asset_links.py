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


def _nonempty_identifier(values: dict[str, Any], names: Iterable[str]) -> str:
    for name in names:
        value = values.get(name)
        if value not in (None, '', 0, '0'):
            return str(value).strip()
    return ''


def build_metadata_search_plan(result: Any) -> MetadataAssetSearchPlan:
    """Create an identifier-only CDN search plan from a selected master.db row."""
    table = str(getattr(result, 'table_name', '')).casefold()
    values = dict(getattr(result, 'values', {}) or {})

    if table == 'unit_comments':
        unit_id = _nonempty_identifier(values, ('unit_id',))
        if unit_id:
            related = dict((getattr(result, 'derived', {}) or {}).get(
                'Related unit data for CDN search', {}
            ) or {})
            prefab_ids = tuple(
                str(related[name]).strip()
                for name in ('prefab_id', 'prefab_id_battle')
                if related.get(name) not in (None, '', 0, '0')
                and str(related[name]).strip() != unit_id
            )
            prefab_note = (
                f' Related prefab IDs also searched: {", ".join(prefab_ids)}.'
                if prefab_ids else ''
            )
            return MetadataAssetSearchPlan(
                unit_id, f'Homescreen dialogue · Unit {unit_id}',
                f'The known homescreen voice filename convention is vo_cmn_{unit_id}; '
                'the dialogue text itself is already stored in master.db.' + prefab_note,
                prefab_ids,
            )
    if table in {'room_unit_comments', 'room_unit_comment'}:
        unit_id = _nonempty_identifier(values, ('unit_id',))
        if unit_id:
            related = dict((getattr(result, 'derived', {}) or {}).get(
                'Related unit data for CDN search', {}
            ) or {})
            prefab_ids = tuple(
                str(related[name]).strip()
                for name in ('prefab_id', 'prefab_id_battle')
                if related.get(name) not in (None, '', 0, '0')
                and str(related[name]).strip() != unit_id
            )
            prefab_note = (
                f' Related prefab IDs also searched: {", ".join(prefab_ids)}.'
                if prefab_ids else ''
            )
            return MetadataAssetSearchPlan(
                unit_id, f'Guildhouse dialogue · Unit {unit_id}',
                f'The known Guildhouse voice filename convention is vo_room_{unit_id}.' + prefab_note,
                prefab_ids,
            )

    if 'story' in table:
        identifier = _nonempty_identifier(values, ('story_id',))
        label = f'Story ID {identifier}' if identifier else 'Story metadata'
    elif 'skill' in table:
        identifier = _nonempty_identifier(values, ('skill_id', 'action_id'))
        label = f'Skill/action ID {identifier}' if identifier else 'Skill metadata'
    else:
        identifier = _nonempty_identifier(
            values, ('unit_id', 'story_id', 'skill_id', 'action_id', 'comment_id', 'enemy_id', 'id')
        )
        label = f'{table or "Metadata"} · {identifier}' if identifier else 'Metadata row'
    if not identifier:
        raise ValueError(
            'The selected row has no supported Unit, Story, Skill, Action, Comment, or Enemy ID.'
        )
    alternates: tuple[str, ...] = ()
    if table == 'unit_data':
        alternates = tuple(
            str(values[name]).strip()
            for name in ('prefab_id', 'prefab_id_battle')
            if values.get(name) not in (None, '', 0, '0')
            and str(values[name]).strip() != identifier
        )
    alias_note = f' Related prefab IDs also searched: {", ".join(alternates)}.' if alternates else ''
    return MetadataAssetSearchPlan(
        identifier, label,
        f'Search actual CDN manifest filenames for identifier {identifier}. '
        'Matches are candidates; review names and sizes before downloading.' + alias_note,
        alternates,
    )


def iter_manifest_asset_matches(manifests: Iterable[Any], query: str, *, limit: int = 500) -> list[MetadataAssetMatch]:
    """Search parsed asset/sound/movie manifests by literal filename text."""
    needle = (query or '').strip()
    if not needle:
        raise ValueError('A metadata identifier is required for CDN asset search.')
    active_limit = max(1, int(limit))
    results: list[MetadataAssetMatch] = []
    seen: set[tuple[str, str, str]] = set()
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
            key = (manifest_name, asset_name, kind)
            if key in seen:
                continue
            seen.add(key)
            item_path = getattr(item, 'path', '')
            results.append(MetadataAssetMatch(
                manifest_name, asset_name, kind,
                max(0, int(getattr(item, 'size', 0) or 0)), str(item_path)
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
