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
    pool_token: Any,
) -> tuple[str, str, str]:
    return (
        str(manifest_name or "").strip().casefold(),
        str(path or "").replace("\\", "/").strip("/").casefold(),
        str(pool_token or "").strip().casefold(),
    )


def _bundle_pool_token(bundle: Mapping[str, Any]) -> str:
    """Read the explicit CDN pool token, with compatibility for schema-v4 rows."""
    return str(
        bundle.get("pool_token")
        or bundle.get("content_hash")
        or bundle.get("hash")
        or ""
    ).strip().casefold()


def _manifest_md5(bundle: Mapping[str, Any]) -> str:
    return str(
        bundle.get("manifest_content_md5")
        or bundle.get("content_md5")
        or ""
    ).strip().casefold()


def _candidate_matches_bundle(
    candidate: Mapping[str, Any],
    bundle: Mapping[str, Any],
) -> bool:
    candidate_manifest, candidate_path, candidate_token = _normalise_bundle_identity(
        candidate.get("manifest_name"),
        candidate.get("raw_path") or candidate.get("path"),
        _bundle_pool_token(candidate),
    )
    bundle_manifest, bundle_path, bundle_token = _normalise_bundle_identity(
        bundle.get("manifest_name"),
        bundle.get("raw_path", bundle.get("path")),
        _bundle_pool_token(bundle),
    )
    if not candidate_manifest or not candidate_path:
        return False
    if (candidate_manifest, candidate_path) != (bundle_manifest, bundle_path):
        return False
    # The token is a CDN pool URL identity, not a byte-level digest. Require it
    # to agree for this exact manifest/path. Where both observations also carry
    # manifest field-2 MD5, require that independent digest to agree as well.
    if not candidate_token or not bundle_token or candidate_token != bundle_token:
        return False
    candidate_md5 = _manifest_md5(candidate)
    bundle_md5 = _manifest_md5(bundle)
    return not (candidate_md5 and bundle_md5 and candidate_md5 != bundle_md5)


def build_metadata_unity_link_rows(
    references: Iterable[MetadataJapaneseTextReference],
    indexed_text_matches: Iterable[Mapping[str, Any]],
    cdn_candidates: Iterable[Any] = (),
    indexed_object_identifier_matches: Iterable[Mapping[str, Any]] = (),
) -> list[dict[str, Any]]:
    """Combine independent Master DB, Unity text, object-token, and CDN observations.

    Evidence labels:
      * identifier_candidate: DB-derived CDN filename candidate only;
      * exact_text_match: an exact Japanese source string occurs in a Unity field;
      * unity_object_identifier: a typed DB ID occurs as a complete token in an
        indexed Unity object name or container;
      * identifier_and_object_match: a CDN candidate and an internal object token
        occur in the same exact manifest/path/pool-token bundle;
      * combined: a CDN candidate and exact Japanese text match the same bundle.

    Neither object-token matches nor the combined label proves semantic ownership.
    """
    refs = tuple(references)
    references_by_text: dict[str, list[MetadataJapaneseTextReference]] = {}
    for reference in refs:
        references_by_text.setdefault(reference.source_text, []).append(reference)

    links: list[dict[str, Any]] = []
    by_bundle: dict[tuple[str, str, str], dict[str, Any]] = {}

    def _new_bundle_link(
        hit: Mapping[str, Any],
        *,
        evidence_level: str,
        evidence_label: str,
    ) -> dict[str, Any]:
        link = {
            "manifest_name": str(hit.get("manifest_name", "") or ""),
            "asset_name": str(hit.get("original_name", hit.get("asset_name", "")) or ""),
            "kind": "asset_bundle",
            "path": str(hit.get("raw_path", hit.get("path", "")) or ""),
            "raw_path": str(hit.get("raw_path", hit.get("path", "")) or ""),
            "pool_token": _bundle_pool_token(hit),
            "hash": _bundle_pool_token(hit),
            "manifest_content_md5": _manifest_md5(hit),
            "actual_size": hit.get("actual_size", 0),
            "local_md5": str(hit.get("local_md5", "") or ""),
            "local_sha256": str(hit.get("local_sha256", "") or ""),
            "truth_version": hit.get("truth_version"),
            "local_path": str(hit.get("local_path", "") or ""),
            "evidence_level": evidence_level,
            "evidence_label": evidence_label,
            "matched_queries": [],
            "match_roles": [],
            "match_evidence": [],
            "metadata_fields": [],
            "unity_text_matches": [],
            "unity_identifier_matches": [],
        }
        return link

    for hit in indexed_text_matches:
        source_text = str(hit.get("source_text", "") or "")
        matched_sources = references_by_text.get(source_text, ())
        if not matched_sources:
            continue
        identity = _normalise_bundle_identity(
            hit.get("manifest_name"),
            hit.get("raw_path"),
            _bundle_pool_token(hit),
        )
        if not identity[0] or not identity[1]:
            continue
        link = by_bundle.get(identity)
        if link is None:
            link = _new_bundle_link(
                hit,
                evidence_level="exact_text_match",
                evidence_label="Exact Japanese text",
            )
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
            "content_parser": str(hit.get("content_parser", "") or ""),
            "content_parse_status": str(hit.get("content_parse_status", "") or ""),
            "content_parse_error": str(hit.get("content_parse_error", "") or ""),
            "metadata_fields": [asdict(item) for item in matched_sources],
        }
        if unity_match not in link["unity_text_matches"]:
            link["unity_text_matches"].append(unity_match)

    for hit in indexed_object_identifier_matches:
        identity = _normalise_bundle_identity(
            hit.get("manifest_name"),
            hit.get("raw_path"),
            _bundle_pool_token(hit),
        )
        if not identity[0] or not identity[1]:
            continue
        link = by_bundle.get(identity)
        if link is None:
            link = _new_bundle_link(
                hit,
                evidence_level="unity_object_identifier",
                evidence_label="Unity object identifier only",
            )
            by_bundle[identity] = link
            links.append(link)

        identifier_match = {
            "matched_query": str(hit.get("matched_query", "") or ""),
            "match_role": str(hit.get("match_role", "") or "unclassified_identifier"),
            "match_evidence": str(hit.get("match_evidence", "") or ""),
            "matched_field": str(hit.get("matched_field", "") or ""),
            "matched_value": str(hit.get("matched_value", "") or ""),
            "path_id": hit.get("path_id"),
            "object_type": str(hit.get("object_type", "") or ""),
            "object_name": str(hit.get("object_name", "") or ""),
            "container": str(hit.get("container", "") or ""),
            "script_name": str(hit.get("script_name", "") or ""),
            "script_namespace": str(hit.get("script_namespace", "") or ""),
            "script_assembly": str(hit.get("script_assembly", "") or ""),
            "content_parser": str(hit.get("content_parser", "") or ""),
            "content_parse_status": str(hit.get("content_parse_status", "") or ""),
            "content_parse_error": str(hit.get("content_parse_error", "") or ""),
            "japanese_text_fields": list(hit.get("japanese_text_fields", ()) or ())[:50],
        }
        if identifier_match not in link["unity_identifier_matches"]:
            link["unity_identifier_matches"].append(identifier_match)

    candidates: list[dict[str, Any]] = []
    for candidate in cdn_candidates:
        if hasattr(candidate, "manifest_name"):
            item = {
                "manifest_name": str(candidate.manifest_name),
                "asset_name": str(candidate.asset_name),
                "kind": str(candidate.kind),
                "size": int(candidate.size or 0),
                "path": str(candidate.path or ""),
                "raw_path": str(getattr(candidate, "raw_path", "") or ""),
                "pool_token": str(candidate.pool_token or ""),
                "hash": str(candidate.pool_token or ""),
                "manifest_content_md5": str(candidate.content_md5 or ""),
                "matched_queries": list(candidate.matched_queries),
                "match_roles": list(candidate.match_roles),
                "match_evidence": list(candidate.match_evidence),
            }
        else:
            item = dict(candidate)
        candidates.append(item)

    for candidate in candidates:
        # Do not fall back to path-only or blank-token identity here. A CDN
        # manifest candidate merges with local Unity evidence only when both
        # sources expose the same non-empty pool token for the same path, and
        # any manifest MD5 available on both sides agrees.
        existing = next(
            (
                link
                for link in links
                if _candidate_matches_bundle(candidate, link)
            ),
            None,
        )
        if existing is None:
            existing = {
                "manifest_name": str(candidate.get("manifest_name", "") or ""),
                "asset_name": str(candidate.get("asset_name", "") or ""),
                "kind": str(candidate.get("kind", "") or ""),
                "path": str(candidate.get("path", "") or ""),
                "raw_path": str(candidate.get("raw_path", "") or ""),
                "pool_token": _bundle_pool_token(candidate),
                "hash": _bundle_pool_token(candidate),
                "manifest_content_md5": _manifest_md5(candidate),
                "actual_size": 0,
                "local_md5": "",
                "local_sha256": "",
                "truth_version": None,
                "local_path": "",
                "evidence_level": "identifier_candidate",
                "evidence_label": "Identifier / filename candidate only",
                "matched_queries": [],
                "match_roles": [],
                "match_evidence": [],
                "metadata_fields": [],
                "unity_text_matches": [],
                "unity_identifier_matches": [],
            }
            links.append(existing)
        elif existing["unity_text_matches"]:
            existing["evidence_level"] = "combined"
            existing["evidence_label"] = "CDN identifier + exact Japanese text"
        elif existing["unity_identifier_matches"]:
            existing["evidence_level"] = "identifier_and_object_match"
            existing["evidence_label"] = "CDN identifier + Unity object ID token"

        for key in ("matched_queries", "match_roles", "match_evidence"):
            for value in candidate.get(key, ()) or ():
                if value not in existing[key]:
                    existing[key].append(value)
        if not existing.get("asset_name"):
            existing["asset_name"] = str(candidate.get("asset_name", "") or "")
        existing["cdn_size"] = int(candidate.get("size", 0) or 0)

    evidence_order = {
        "combined": 0,
        "identifier_and_object_match": 1,
        "exact_text_match": 2,
        "unity_object_identifier": 3,
        "identifier_candidate": 4,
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
        link["matched_identifier_count"] = len(link["unity_identifier_matches"])
        link["matched_field_count"] = len(link["metadata_fields"])
        link["evidence_note"] = {
            "combined": (
                "The DB-derived CDN candidate and an exact Japanese source string both match this same indexed bundle "
                "by manifest, path, and equal non-empty CDN pool token; manifest MD5 also agrees where available. "
                + (
                    "Typed DB identifier tokens were also found in Unity object names/containers; "
                    "these are supporting observations, not proof of semantic ownership. "
                    if link["unity_identifier_matches"] else ""
                )
                + "This is strong cross-evidence, not proof that a Unity object implements or owns the DB record."
            ),
            "identifier_and_object_match": (
                "A DB-derived CDN filename candidate and one or more typed DB identifier tokens were observed in "
                "the same indexed Unity bundle, with matching manifest/path and equal non-empty CDN pool token. "
                "The token occurs in an object name or container only. It does not prove what the object represents, "
                "and numeric namespaces may collide (for example, a skill_id can share digits with a story_id)."
            ),
            "exact_text_match": (
                "At least one Japanese string from the selected DB result is exactly equal to a serialized string "
                "in this indexed Unity bundle. No matching DB-derived CDN filename candidate was established."
                + (
                    " Typed identifier tokens were also observed in object names/containers, but do not establish ownership."
                    if link["unity_identifier_matches"] else ""
                )
            ),
            "unity_object_identifier": (
                "A typed DB identifier occurs as a complete token in this Unity object's name or container. "
                "This is internal identifier evidence only, not proof of semantic ownership or that the matching "
                "role is the object's data type. Numeric ID namespaces may overlap."
            ),
            "identifier_candidate": (
                "The bundle/audio/video filename matches a DB-derived identifier or documented filename convention. "
                "No exact Japanese text or internal Unity object-token match was found in this local inventory."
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
        raw_path=str(link.get("raw_path", "") or "").replace("\\", "/").strip(),
    )


__all__ = [
    "MetadataJapaneseTextReference",
    "build_metadata_unity_link_rows",
    "build_unity_inspection_target",
    "collect_metadata_japanese_texts",
]
