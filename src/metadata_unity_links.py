from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable, Mapping

from .metadata_asset_links import MetadataAssetMatch
from .translation_export import contains_japanese_text


_SKILL_SOURCE_TABLES = {
    "unit_data": "unit_data",
    "base_skill_data": "skill_data",
    "active_skill_data": "skill_data",
    "unit_skill_data_rf": "unit_skill_data_rf",
    "skill_action_records": "skill_action",
}

_RELATED_KEY_COLUMNS = {
    "unit_data": ("unit_id",),
    "skill_data": ("skill_id",),
    "unit_skill_data_rf": ("skill_id", "min_lv", "max_lv"),
    "skill_action": ("action_id",),
}


@dataclass(frozen=True)
class MetadataJapaneseTextReference:
    """One Japanese string and its location in the selected master.db result."""

    source_table: str
    record_key: str
    field_path: str
    source_text: str
    record_title: str = ""


def _related_record_key(
    source_table: str,
    values: Mapping[str, Any],
    fallback: str,
) -> str:
    columns = _RELATED_KEY_COLUMNS.get(source_table, ())
    parts = [
        f"{column}={values[column]}"
        for column in columns
        if values.get(column) not in (None, "", 0, "0")
    ]
    if parts:
        return "; ".join(parts)
    return fallback


def collect_metadata_japanese_texts(
    result: Any,
    *,
    limit: int = 150,
) -> tuple[MetadataJapaneseTextReference, ...]:
    """Collect exact Japanese scalar strings from a selected metadata search row.

    Only the result's source values are traversed. Derived display annotations are
    intentionally excluded because they may contain explanations rather than DB
    fields. Nested skill result records retain their source table labels.
    """
    table_name = str(getattr(result, "table_name", "") or "")
    fallback_key = str(getattr(result, "key", "") or "")
    title = str(getattr(result, "title", "") or "")
    values = getattr(result, "values", {}) or {}
    if not isinstance(values, Mapping):
        return ()

    active_limit = max(1, min(1000, int(limit)))
    references: list[MetadataJapaneseTextReference] = []
    seen: set[tuple[str, str, str, str]] = set()

    def visit(
        value: Any,
        *,
        source_table: str,
        record_key: str,
        field_path: str,
    ) -> None:
        if len(references) >= active_limit:
            return
        if isinstance(value, str):
            if not value.strip() or not contains_japanese_text(value):
                return
            identity = (source_table, record_key, field_path, value)
            if identity in seen:
                return
            seen.add(identity)
            references.append(
                MetadataJapaneseTextReference(
                    source_table=source_table,
                    record_key=record_key,
                    field_path=field_path,
                    source_text=value,
                    record_title=title,
                )
            )
            return
        if isinstance(value, Mapping):
            for key, child in value.items():
                visit(
                    child,
                    source_table=source_table,
                    record_key=record_key,
                    field_path=f"{field_path}.{key}",
                )
                if len(references) >= active_limit:
                    return
            return
        if isinstance(value, (list, tuple)):
            for index, child in enumerate(value):
                child_record_key = (
                    _related_record_key(source_table, child, record_key)
                    if isinstance(child, Mapping)
                    else record_key
                )
                visit(
                    child,
                    source_table=source_table,
                    record_key=child_record_key,
                    field_path=f"{field_path}[{index}]",
                )
                if len(references) >= active_limit:
                    return

    is_skill_result = table_name == "unit_skill_data → skill_data → skill_action"
    for field_name, value in values.items():
        source_table = (
            _SKILL_SOURCE_TABLES.get(str(field_name), table_name)
            if is_skill_result
            else table_name
        )
        record_key = (
            _related_record_key(source_table, value, fallback_key)
            if isinstance(value, Mapping)
            else fallback_key
        )
        if source_table == "skill_action" and isinstance(value, (list, tuple)):
            for index, row in enumerate(value):
                row_key = (
                    _related_record_key(source_table, row, fallback_key)
                    if isinstance(row, Mapping)
                    else fallback_key
                )
                visit(
                    row,
                    source_table=source_table,
                    record_key=row_key,
                    field_path=f"values.{field_name}[{index}]",
                )
        else:
            visit(
                value,
                source_table=source_table,
                record_key=record_key,
                field_path=f"values.{field_name}",
            )
        if len(references) >= active_limit:
            break

    return tuple(references)


def _normalise_bundle_identity(
    manifest_name: Any,
    path: Any,
    content_hash: Any,
) -> tuple[str, str, str]:
    return (
        str(manifest_name or "").strip().casefold(),
        str(path or "").replace("\\", "/").strip("/").casefold(),
        str(content_hash or "").strip().casefold(),
    )


def _candidate_matches_bundle(
    candidate: Mapping[str, Any],
    bundle: Mapping[str, Any],
) -> bool:
    candidate_manifest, candidate_path, candidate_hash = _normalise_bundle_identity(
        candidate.get("manifest_name"),
        candidate.get("path"),
        candidate.get("hash"),
    )
    bundle_manifest, bundle_path, bundle_hash = _normalise_bundle_identity(
        bundle.get("manifest_name"),
        bundle.get("raw_path", bundle.get("path")),
        bundle.get("content_hash", bundle.get("hash")),
    )
    if not candidate_manifest or not candidate_path:
        return False
    if (candidate_manifest, candidate_path) != (bundle_manifest, bundle_path):
        return False
    # Only call the cross-evidence "combined" when both sources carry the
    # same non-empty manifest hash. A path match without hash provenance remains
    # two separate observations rather than an assumed content identity.
    return bool(candidate_hash and bundle_hash and candidate_hash == bundle_hash)


def build_metadata_unity_link_rows(
    references: Iterable[MetadataJapaneseTextReference],
    indexed_text_matches: Iterable[Mapping[str, Any]],
    cdn_candidates: Iterable[Any] = (),
) -> list[dict[str, Any]]:
    """Combine exact DB/Unity text equality with separately identified CDN candidates.

    Three evidence labels are deliberately kept distinct:
      * identifier_candidate: filename/ID relationship only;
      * exact_text_match: an exact Japanese string occurs in an indexed Unity object;
      * combined: both facts apply to the same manifest/path/hash identity.

    None of these labels claims semantic ownership or a verified script reference.
    """
    refs = tuple(references)
    references_by_text: dict[str, list[MetadataJapaneseTextReference]] = {}
    for reference in refs:
        references_by_text.setdefault(reference.source_text, []).append(reference)

    links: list[dict[str, Any]] = []
    by_bundle: dict[tuple[str, str, str], dict[str, Any]] = {}

    for hit in indexed_text_matches:
        source_text = str(hit.get("source_text", "") or "")
        matched_sources = references_by_text.get(source_text, ())
        if not matched_sources:
            continue
        identity = _normalise_bundle_identity(
            hit.get("manifest_name"),
            hit.get("raw_path"),
            hit.get("content_hash"),
        )
        link = by_bundle.get(identity)
        if link is None:
            link = {
                "manifest_name": str(hit.get("manifest_name", "") or ""),
                "asset_name": str(hit.get("original_name", "") or ""),
                "kind": "asset_bundle",
                "path": str(hit.get("raw_path", "") or ""),
                "hash": str(hit.get("content_hash", "") or ""),
                "truth_version": hit.get("truth_version"),
                "local_path": str(hit.get("local_path", "") or ""),
                "evidence_level": "exact_text_match",
                "evidence_label": "Exact Japanese text",
                "matched_queries": [],
                "match_roles": [],
                "match_evidence": [],
                "metadata_fields": [],
                "unity_text_matches": [],
            }
            by_bundle[identity] = link
            links.append(link)

        for source in matched_sources:
            source_dict = asdict(source)
            if source_dict not in link["metadata_fields"]:
                link["metadata_fields"].append(source_dict)

        unity_match = {
            "source_text": source_text,
            "field_path": str(hit.get("field_path", "") or ""),
            "path_id": hit.get("path_id"),
            "object_type": str(hit.get("object_type", "") or ""),
            "object_name": str(hit.get("object_name", "") or ""),
            "container": str(hit.get("container", "") or ""),
            "script_name": str(hit.get("script_name", "") or ""),
            "script_namespace": str(hit.get("script_namespace", "") or ""),
            "script_assembly": str(hit.get("script_assembly", "") or ""),
            "metadata_fields": [asdict(item) for item in matched_sources],
        }
        if unity_match not in link["unity_text_matches"]:
            link["unity_text_matches"].append(unity_match)

    candidates: list[dict[str, Any]] = []
    for candidate in cdn_candidates:
        if hasattr(candidate, "manifest_name"):
            item = {
                "manifest_name": str(candidate.manifest_name),
                "asset_name": str(candidate.asset_name),
                "kind": str(candidate.kind),
                "size": int(candidate.size or 0),
                "path": str(candidate.path or ""),
                "hash": str(candidate.hash or ""),
                "matched_queries": list(candidate.matched_queries),
                "match_roles": list(candidate.match_roles),
                "match_evidence": list(candidate.match_evidence),
            }
        else:
            item = dict(candidate)
        candidates.append(item)

    for candidate in candidates:
        existing = next(
            (
                link
                for link in links
                if _candidate_matches_bundle(candidate, link)
            ),
            None,
        )
        if existing is None:
            identity = _normalise_bundle_identity(
                candidate.get("manifest_name"),
                candidate.get("path"),
                candidate.get("hash"),
            )
            existing = by_bundle.get(identity)
        if existing is None:
            existing = {
                "manifest_name": str(candidate.get("manifest_name", "") or ""),
                "asset_name": str(candidate.get("asset_name", "") or ""),
                "kind": str(candidate.get("kind", "") or ""),
                "path": str(candidate.get("path", "") or ""),
                "hash": str(candidate.get("hash", "") or ""),
                "truth_version": None,
                "local_path": "",
                "evidence_level": "identifier_candidate",
                "evidence_label": "Identifier / filename candidate only",
                "matched_queries": [],
                "match_roles": [],
                "match_evidence": [],
                "metadata_fields": [],
                "unity_text_matches": [],
            }
            links.append(existing)
        else:
            existing["evidence_level"] = "combined"
            existing["evidence_label"] = "CDN identifier + exact Japanese text"

        for key in ("matched_queries", "match_roles", "match_evidence"):
            for value in candidate.get(key, ()) or ():
                if value not in existing[key]:
                    existing[key].append(value)
        if not existing.get("asset_name"):
            existing["asset_name"] = str(candidate.get("asset_name", "") or "")
        existing["cdn_size"] = int(candidate.get("size", 0) or 0)

    evidence_order = {
        "combined": 0,
        "exact_text_match": 1,
        "identifier_candidate": 2,
    }
    links.sort(
        key=lambda item: (
            evidence_order.get(str(item.get("evidence_level", "")), 9),
            str(item.get("manifest_name", "")).casefold(),
            str(item.get("path", "")).casefold(),
            str(item.get("asset_name", "")).casefold(),
        )
    )
    for link in links:
        link["matched_text_count"] = len(link["unity_text_matches"])
        link["matched_field_count"] = len(link["metadata_fields"])
        link["evidence_note"] = {
            "combined": (
                "The exact CDN manifest/path candidate is linked to this metadata result by its DB-derived identifier, "
                "and at least one Japanese source string from the selected DB result was found character-for-character identical "
                "as a serialized string in this indexed Unity bundle. This is strong cross-evidence, not proof that "
                "the object implements or owns the DB record."
            ),
            "exact_text_match": (
                "At least one Japanese string from the selected DB result is exactly equal to a serialized string "
                "in this indexed Unity bundle. No matching DB-derived CDN filename candidate was established."
            ),
            "identifier_candidate": (
                "The bundle/audio/video filename matches a DB-derived identifier or documented filename convention. "
                "No exact Japanese text match was found in this local Unity inventory."
            ),
        }[link["evidence_level"]]

    return links


def build_unity_inspection_target(link: Mapping[str, Any]) -> MetadataAssetMatch:
    """Build an exact download target from an identifier-only AssetBundle candidate.

    A report row is eligible only before an exact local text match exists. Audio,
    video, exact-text rows, and combined-evidence rows are intentionally rejected.
    The existing downloader revalidates manifest, filename, path, size, and hash
    against the current manifest before it queues any bytes.
    """
    if str(link.get("evidence_level", "")) != "identifier_candidate":
        raise ValueError(
            "Only an uninspected identifier/filename candidate can be sent for Unity inspection."
        )
    if str(link.get("kind", "")) != "asset_bundle":
        raise ValueError(
            "Only Unity AssetBundle candidates can be inspected for serialized text; audio/video are not bundles."
        )

    manifest_name = str(link.get("manifest_name", "") or "").strip()
    asset_name = str(link.get("asset_name", "") or "").strip()
    path = str(link.get("path", "") or "").replace("\\", "/").strip()
    if not manifest_name or not asset_name or not path:
        raise ValueError(
            "The selected CDN candidate is missing its exact manifest, filename, or relative path."
        )
    try:
        size = max(0, int(link.get("cdn_size", link.get("size", 0)) or 0))
    except (TypeError, ValueError):
        size = 0

    def _string_tuple(name: str) -> tuple[str, ...]:
        values = link.get(name, ()) or ()
        if isinstance(values, str):
            values = (values,)
        return tuple(str(value) for value in values if str(value))

    return MetadataAssetMatch(
        manifest_name=manifest_name,
        asset_name=asset_name,
        kind="asset_bundle",
        size=size,
        path=path,
        hash=str(link.get("hash", "") or "").strip(),
        matched_queries=_string_tuple("matched_queries"),
        match_roles=_string_tuple("match_roles"),
        match_evidence=_string_tuple("match_evidence"),
    )


__all__ = [
    "MetadataJapaneseTextReference",
    "build_metadata_unity_link_rows",
    "build_unity_inspection_target",
    "collect_metadata_japanese_texts",
]
