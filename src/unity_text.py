from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .asset_inventory import UnityTextField
from .translation_export import contains_japanese_text


DEFAULT_MAX_DEPTH = 12
DEFAULT_MAX_NODES = 20000
DEFAULT_MAX_FIELDS = 200
DEFAULT_MAX_TEXT_LENGTH = 20000

_GENERIC_MONOBEHAVIOUR_BASE_FIELDS = frozenset(
    {"m_GameObject", "m_Enabled", "m_Script", "m_Name"}
)
_GENERIC_MONOBEHAVIOUR_ROOT_NAMES = frozenset({"Base", "MonoBehaviour"})


@dataclass(frozen=True)
class TextExtractionBounds:
    """Explicit traversal and size bounds for Unity text extraction."""

    max_depth: int
    max_nodes: int
    max_fields: int
    max_text_length: int


PREVIEW_EXTRACTION_BOUNDS = TextExtractionBounds(
    max_depth=DEFAULT_MAX_DEPTH,
    max_nodes=DEFAULT_MAX_NODES,
    max_fields=DEFAULT_MAX_FIELDS,
    max_text_length=DEFAULT_MAX_TEXT_LENGTH,
)

CORPUS_EXTRACTION_BOUNDS = TextExtractionBounds(
    max_depth=32,
    max_nodes=500_000,
    max_fields=100_000,
    max_text_length=1_048_576,
)


@dataclass(frozen=True)
class TextExtractionResult:
    """Detailed result of Unity text extraction with honest truncation telemetry."""

    fields: tuple[UnityTextField, ...]
    truncated: bool = False
    truncation_reasons: tuple[str, ...] = ()
    visited_nodes: int = 0
    oversized_text_count: int = 0
    depth_truncated_count: int = 0


def bounded_field_path(path: str, max_len: int = 600) -> str:
    """Return a collision-free bounded representation of a deep field path."""
    text = str(path or "").strip() or "$"
    limit = max(32, int(max_len))
    if len(text) <= limit:
        return text
    digest = hashlib.sha256(text.encode("utf-8", errors="surrogateescape")).hexdigest()[:16]
    prefix_len = limit - len(digest) - 2
    return f"{text[:prefix_len]}~#{digest}"


def extract_japanese_text_fields_detailed(
    value: Any,
    *,
    root_path: str = "",
    bounds: TextExtractionBounds | None = None,
    max_depth: int = DEFAULT_MAX_DEPTH,
    max_nodes: int = DEFAULT_MAX_NODES,
    max_fields: int = DEFAULT_MAX_FIELDS,
    max_text_length: int = DEFAULT_MAX_TEXT_LENGTH,
    include_non_japanese: bool = False,
) -> TextExtractionResult:
    """Flatten matching string values from a Unity serialized TypeTree with truncation telemetry.

    Computes deduplication identity from the full untruncated ``field_path``.
    Exact count == limit with no further matching candidates reports
    ``truncated=False``; exceeding any bound sets ``truncated=True`` with exact
    ``truncation_reasons``.
    """
    if bounds is not None:
        depth_limit = max(1, int(bounds.max_depth))
        node_limit = max(1, int(bounds.max_nodes))
        field_limit = max(1, int(bounds.max_fields))
        text_limit = max(1, int(bounds.max_text_length))
    else:
        depth_limit = max(1, int(max_depth))
        node_limit = max(1, int(max_nodes))
        field_limit = max(1, int(max_fields))
        text_limit = max(1, int(max_text_length))

    results: list[UnityTextField] = []
    seen: set[tuple[str, str]] = set()
    reasons: set[str] = set()
    visited = 0
    oversized_text_count = 0
    depth_truncated_count = 0
    stopped_by_field_limit = False

    def visit(item: Any, path: str, depth: int) -> None:
        nonlocal visited, oversized_text_count, depth_truncated_count, stopped_by_field_limit
        if stopped_by_field_limit:
            return
        if depth > depth_limit:
            depth_truncated_count += 1
            reasons.add("max_depth")
            return
        if visited >= node_limit:
            reasons.add("max_nodes")
            return
        visited += 1

        if isinstance(item, str):
            matches = (
                bool(item) if include_non_japanese else contains_japanese_text(item)
            )
            if not matches:
                return
            if len(item) > text_limit:
                oversized_text_count += 1
                reasons.add("max_text_length")
                return
            full_path = path or "$"
            identity = (full_path, item)
            if identity in seen:
                return
            if len(results) >= field_limit:
                reasons.add("max_fields")
                stopped_by_field_limit = True
                return
            seen.add(identity)
            results.append(UnityTextField(full_path, item))
            return

        if isinstance(item, Mapping):
            for key, child in item.items():
                if stopped_by_field_limit:
                    break
                if visited >= node_limit:
                    reasons.add("max_nodes")
                    break
                child_key = str(key)
                child_path = f"{path}.{child_key}" if path else child_key
                visit(child, child_path, depth + 1)
            return

        if isinstance(item, Sequence) and not isinstance(
            item, (str, bytes, bytearray, memoryview)
        ):
            for index, child in enumerate(item):
                if stopped_by_field_limit:
                    break
                if visited >= node_limit:
                    reasons.add("max_nodes")
                    break
                visit(child, f"{path}[{index}]", depth + 1)

    visit(value, root_path, 0)
    return TextExtractionResult(
        fields=tuple(results),
        truncated=bool(reasons),
        truncation_reasons=tuple(sorted(reasons)),
        visited_nodes=visited,
        oversized_text_count=oversized_text_count,
        depth_truncated_count=depth_truncated_count,
    )


def extract_japanese_text_fields(
    value: Any,
    *,
    root_path: str = "",
    bounds: TextExtractionBounds | None = None,
    max_depth: int = DEFAULT_MAX_DEPTH,
    max_nodes: int = DEFAULT_MAX_NODES,
    max_fields: int = DEFAULT_MAX_FIELDS,
    max_text_length: int = DEFAULT_MAX_TEXT_LENGTH,
) -> tuple[UnityTextField, ...]:
    """Flatten Japanese-bearing string values from a Unity serialized TypeTree.

    Backward-compatible tuple-returning wrapper around
    ``extract_japanese_text_fields_detailed()``.
    """
    return extract_japanese_text_fields_detailed(
        value,
        root_path=root_path,
        bounds=bounds,
        max_depth=max_depth,
        max_nodes=max_nodes,
        max_fields=max_fields,
        max_text_length=max_text_length,
    ).fields


def decode_text_asset_payload(value: Any) -> str | None:
    """Decode a TextAsset string payload without guessing binary encodings."""
    if isinstance(value, str):
        try:
            value.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            return None
        return value[1:] if value.startswith("\ufeff") else value
    if not isinstance(value, (bytes, bytearray, memoryview)):
        return None
    raw = bytes(value)
    if not raw:
        return ""
    for encoding in ("utf-8-sig", "utf-8"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None


def extract_text_asset_fields_detailed(
    value: Any,
    *,
    bounds: TextExtractionBounds = PREVIEW_EXTRACTION_BOUNDS,
    include_non_japanese: bool = False,
) -> TextExtractionResult:
    """Extract strings from a UTF-8 TextAsset payload with truncation telemetry."""
    decoded = decode_text_asset_payload(value)
    if not decoded:
        return TextExtractionResult(fields=())
    stripped = decoded.lstrip()
    if stripped.startswith(("{", "[")):
        try:
            payload = json.loads(decoded)
        except (json.JSONDecodeError, UnicodeError, ValueError):
            payload = None
        if isinstance(payload, (Mapping, list, tuple)):
            json_result = extract_japanese_text_fields_detailed(
                payload,
                root_path="m_Script",
                bounds=bounds,
                include_non_japanese=include_non_japanese,
            )
            if json_result.fields or json_result.truncated or not contains_japanese_text(decoded):
                return json_result
    return extract_japanese_text_fields_detailed(
        {"m_Script": decoded},
        bounds=bounds,
        include_non_japanese=include_non_japanese,
    )


def extract_text_asset_fields(
    value: Any,
    *,
    bounds: TextExtractionBounds = PREVIEW_EXTRACTION_BOUNDS,
) -> tuple[UnityTextField, ...]:
    """Extract Japanese strings from a UTF-8 TextAsset payload.

    Backward-compatible tuple-returning wrapper around
    ``extract_text_asset_fields_detailed()``.
    """
    return extract_text_asset_fields_detailed(value, bounds=bounds).fields


def _node_name(item: Any) -> str:
    if isinstance(item, Mapping):
        raw = item.get("m_Name")
        if raw is None:
            raw = item.get("name")
        return str(raw or "").strip()
    raw = getattr(item, "m_Name", None)
    if raw is None:
        raw = getattr(item, "name", None)
    return str(raw or "").strip()


def _node_level(item: Any) -> int | None:
    if isinstance(item, Mapping):
        raw = item.get("m_Level")
        if raw is None:
            raw = item.get("level")
    else:
        raw = getattr(item, "m_Level", None)
        if raw is None:
            raw = getattr(item, "level", None)
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _is_generic_monobehaviour_header_node(nodes: Any) -> bool:
    """Return True if a TypeTree node structure contains only the 4 Unity MonoBehaviour base fields."""
    children: Sequence[Any] | None = None
    if isinstance(nodes, Sequence) and not isinstance(nodes, (str, bytes, bytearray, memoryview)):
        children = nodes
    else:
        nested = getattr(nodes, "m_Nodes", None)
        if nested is None:
            nested = getattr(nodes, "children", None)
        if isinstance(nested, Sequence) and not isinstance(nested, (str, bytes, bytearray, memoryview)):
            children = nested

    if children is None:
        return False
    if not children:
        return True

    discovered_fields: set[str] = set()
    saw_generic_root = False
    for item in children:
        name = _node_name(item)
        if not name:
            continue
        level = _node_level(item)
        if level == 0 and name in _GENERIC_MONOBEHAVIOUR_ROOT_NAMES:
            saw_generic_root = True
            continue
        if level is not None and level > 1:
            # Nested fields inside m_GameObject/m_Script PPtrs (e.g. m_FileID, m_PathID)
            # are part of the base header subtrees, not top-level custom fields.
            continue
        discovered_fields.add(name)

    if not discovered_fields:
        return saw_generic_root
    return discovered_fields.issubset(_GENERIC_MONOBEHAVIOUR_BASE_FIELDS)


def has_game_specific_typetree(
    obj: Any,
    environment: Any,
    *,
    script_name: str = "",
    script_namespace: str = "",
    script_assembly: str = "",
) -> bool:
    """Return whether the object has a game-specific serialized TypeTree.

    A generic 4-field Unity MonoBehaviour base header (m_GameObject, m_Enabled,
    m_Script, m_Name) is rejected even when ``serialized_type.node`` is truthy.
    Empty-assembly generator lookups remain fail-closed.
    """
    serialized_type = getattr(obj, "serialized_type", None)
    nodes = getattr(serialized_type, "node", None)
    if nodes and not _is_generic_monobehaviour_header_node(nodes):
        return True

    if not script_name:
        return False
    generator = getattr(environment, "typetree_generator", None)
    get_nodes_up = getattr(generator, "get_nodes_up", None)
    if not callable(get_nodes_up) or not script_assembly:
        return False

    full_name = (
        f"{script_namespace}.{script_name}"
        if script_namespace
        else script_name
    )
    try:
        generated = get_nodes_up(script_assembly, full_name)
    except Exception:
        return False
    return bool(generated) and not _is_generic_monobehaviour_header_node(generated)


def read_monoscript_metadata(data: Any) -> tuple[str, str, str]:
    """Resolve a MonoBehaviour m_Script pointer to class, namespace, and assembly.

    UnityPy exposes PPtr.read() as a legacy alias for deref_parse_as_object().
    Both forms are attempted for compatibility. Unavailable script references
    return empty metadata rather than aborting bundle inspection.
    """
    reference = (
        data.get("m_Script")
        if isinstance(data, Mapping)
        else getattr(data, "m_Script", None)
    )
    if reference is None:
        return "", "", ""

    script = None
    for method_name in ("deref_parse_as_object", "read"):
        method = getattr(reference, method_name, None)
        if callable(method):
            try:
                script = method()
            except Exception:
                script = None
            if script is not None:
                break

    if script is None:
        return "", "", ""

    if isinstance(script, Mapping):
        class_name = str(script.get("m_ClassName", "") or "").strip()
        namespace = str(script.get("m_Namespace", "") or "").strip()
        assembly = str(script.get("m_AssemblyName", "") or "").strip()
    else:
        class_name = str(getattr(script, "m_ClassName", "") or "").strip()
        namespace = str(getattr(script, "m_Namespace", "") or "").strip()
        assembly = str(getattr(script, "m_AssemblyName", "") or "").strip()
    return class_name, namespace, assembly


__all__ = [
    "CORPUS_EXTRACTION_BOUNDS",
    "DEFAULT_MAX_DEPTH",
    "DEFAULT_MAX_FIELDS",
    "DEFAULT_MAX_NODES",
    "DEFAULT_MAX_TEXT_LENGTH",
    "PREVIEW_EXTRACTION_BOUNDS",
    "TextExtractionBounds",
    "TextExtractionResult",
    "bounded_field_path",
    "decode_text_asset_payload",
    "extract_japanese_text_fields",
    "extract_japanese_text_fields_detailed",
    "extract_text_asset_fields",
    "extract_text_asset_fields_detailed",
    "has_game_specific_typetree",
    "read_monoscript_metadata",
]
