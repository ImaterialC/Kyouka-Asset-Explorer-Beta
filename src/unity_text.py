from __future__ import annotations

import hashlib
import inspect
import json
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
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
    json_error: str = ""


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


def safe_parse_json_text(decoded: str, *, max_depth: int) -> tuple[Any, str]:
    """Leave shallow truncation to the walker, but bound decoder recursion separately."""
    cap = min(256, max(64, int(max_depth) + 8))
    depth = 0
    quoted = escaped = False
    for char in decoded:
        if escaped:
            escaped = False
        elif quoted and char == "\\":
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif not quoted:
            if char in "[{":
                depth += 1
                if depth > cap:
                    return None, "json_depth_limit"
            elif char in "]}":
                depth -= 1
    try:
        return json.loads(decoded), ""
    except (RecursionError, MemoryError):
        return None, "json_depth_limit"
    except ValueError:
        return None, "malformed_json"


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
    error = ""
    if decoded.lstrip().startswith(("{", "[")):
        payload, error = safe_parse_json_text(decoded, max_depth=bounds.max_depth)
        if isinstance(payload, (Mapping, list, tuple)):
            json_result = extract_japanese_text_fields_detailed(
                payload,
                root_path="m_Script",
                bounds=bounds,
                include_non_japanese=include_non_japanese,
            )
            if json_result.fields or json_result.truncated or not contains_japanese_text(decoded):
                return json_result
    result = extract_japanese_text_fields_detailed(
        {"m_Script": decoded},
        bounds=bounds,
        include_non_japanese=include_non_japanese,
    )
    if error == "json_depth_limit":
        return replace(
            result, truncated=True, json_error=error,
            truncation_reasons=(*result.truncation_reasons, error),
        )
    return replace(result, json_error=error) if error else result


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


class TypeTreeAlignmentError(ValueError):
    """Raised when a generated MonoBehaviour TypeTree fails m_Script header alignment."""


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


def _extract_child_nodes(nodes: Any) -> Sequence[Any] | None:
    if isinstance(nodes, Sequence) and not isinstance(nodes, (str, bytes, bytearray, memoryview)):
        return nodes
    for attr_name in ("m_Nodes", "m_Children", "children"):
        nested = getattr(nodes, attr_name, None)
        if isinstance(nested, Sequence) and not isinstance(nested, (str, bytes, bytearray, memoryview)):
            return nested
    return None


def _is_generic_monobehaviour_header_node(nodes: Any) -> bool:
    """Return True if a TypeTree node structure contains only the 4 Unity MonoBehaviour base fields."""
    children = _extract_child_nodes(nodes)
    if children is None:
        return False
    if not children:
        return True

    discovered_fields: set[str] = set()
    saw_generic_root = _node_name(nodes) in _GENERIC_MONOBEHAVIOUR_ROOT_NAMES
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


def _generated_tree_has_monobehaviour_header(nodes: Any) -> bool:
    """Verify generated MonoBehaviour nodes define the m_Script header before custom fields."""
    children = _extract_child_nodes(nodes)
    if not children:
        return False
    top_level_names: list[str] = []
    for item in children:
        name = _node_name(item)
        if not name:
            continue
        level = _node_level(item)
        if level == 0 and name in _GENERIC_MONOBEHAVIOUR_ROOT_NAMES:
            continue
        if level is None or level == 1:
            top_level_names.append(name)
    saw_custom_field = False
    for name in top_level_names:
        if name == "m_Script":
            return not saw_custom_field
        if name not in _GENERIC_MONOBEHAVIOUR_BASE_FIELDS:
            saw_custom_field = True
    return False


def resolve_generated_monobehaviour_nodes(
    obj: Any,
    environment: Any,
    *,
    script_name: str = "",
    script_namespace: str = "",
    script_assembly: str = "",
) -> Any | None:
    """Return provider-generated TypeTree nodes when obj lacks a game-specific embedded tree."""
    serialized_type = getattr(obj, "serialized_type", None)
    nodes = getattr(serialized_type, "node", None)
    if nodes and not _is_generic_monobehaviour_header_node(nodes):
        return None

    clean_name = str(script_name or "").strip()
    clean_ns = str(script_namespace or "").strip()
    clean_assembly = str(script_assembly or "").strip()
    if not clean_name or not clean_assembly:
        return None

    generator = getattr(environment, "typetree_generator", None)
    get_nodes_up = getattr(generator, "get_nodes_up", None)
    if not callable(get_nodes_up):
        return None

    full_name = f"{clean_ns}.{clean_name}" if clean_ns else clean_name
    try:
        generated = get_nodes_up(clean_assembly, full_name)
    except Exception:
        return None
    if not generated or _is_generic_monobehaviour_header_node(generated):
        return None
    if not _generated_tree_has_monobehaviour_header(generated):
        return None
    return generated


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
    return (
        resolve_generated_monobehaviour_nodes(
            obj,
            environment,
            script_name=script_name,
            script_namespace=script_namespace,
            script_assembly=script_assembly,
        )
        is not None
    )


def read_monobehaviour_header_safe(obj: Any) -> Any:
    """Read the generic MonoBehaviour header without invoking generated TypeTrees."""
    parse_head = getattr(obj, "parse_monobehaviour_head", None)
    if callable(parse_head):
        return parse_head()

    assets_file = getattr(obj, "assets_file", None)
    env = getattr(assets_file, "environment", None) if assets_file is not None else None
    sentinel = object()
    saved_ttg = getattr(env, "typetree_generator", sentinel) if env is not None else sentinel
    cleared = False
    if env is not None and saved_ttg is not sentinel and saved_ttg is not None:
        try:
            setattr(env, "typetree_generator", None)
            cleared = True
        except Exception:
            cleared = False
    try:
        return obj.read(check_read=False)
    finally:
        if cleared and env is not None:
            try:
                setattr(env, "typetree_generator", saved_ttg)
            except Exception:
                pass


def _extract_pptr_pair(pptr: Any) -> tuple[int, int] | None:
    if pptr is None:
        return None
    if isinstance(pptr, Mapping):
        raw_fid = pptr.get("m_FileID", pptr.get("file_id"))
        raw_pid = pptr.get("m_PathID", pptr.get("path_id"))
    else:
        raw_fid = getattr(pptr, "m_FileID", getattr(pptr, "file_id", None))
        raw_pid = getattr(pptr, "m_PathID", getattr(pptr, "path_id", None))
    if raw_fid is None and raw_pid is None:
        return None
    if isinstance(raw_fid, bool) or isinstance(raw_pid, bool):
        return None
    try:
        fid = int(raw_fid if raw_fid is not None else 0)
        pid = int(raw_pid if raw_pid is not None else 0)
    except (TypeError, ValueError, OverflowError):
        return None
    return (fid, pid)


def _validate_generated_header_alignment(
    base_data: Any,
    parsed_tree: Mapping[str, Any],
) -> None:
    """Guard against UnityPy #388 misalignment by checking m_Script, m_GameObject, and m_Name headers."""
    if base_data is None:
        raise TypeTreeAlignmentError(
            "MonoBehaviour header base_data is required to validate generated TypeTree alignment."
        )
    base_script = (
        base_data.get("m_Script")
        if isinstance(base_data, Mapping)
        else getattr(base_data, "m_Script", None)
    )
    if base_script is not None:
        if "m_Script" not in parsed_tree:
            raise TypeTreeAlignmentError(
                "Generated MonoBehaviour TypeTree omitted m_Script header."
            )
        base_script_pair = _extract_pptr_pair(base_script)
        tree_script_pair = _extract_pptr_pair(parsed_tree.get("m_Script"))
        if base_script_pair is not None:
            if tree_script_pair is None or tree_script_pair != base_script_pair:
                raise TypeTreeAlignmentError(
                    "Generated MonoBehaviour TypeTree m_Script header misaligned "
                    f"(expected {base_script_pair}, got {tree_script_pair})."
                )

    base_go = (
        base_data.get("m_GameObject")
        if isinstance(base_data, Mapping)
        else getattr(base_data, "m_GameObject", None)
    )
    if base_go is not None:
        base_go_pair = _extract_pptr_pair(base_go)
        if base_go_pair is not None:
            if "m_GameObject" not in parsed_tree:
                raise TypeTreeAlignmentError(
                    "Generated MonoBehaviour TypeTree omitted m_GameObject header."
                )
            tree_go_pair = _extract_pptr_pair(parsed_tree.get("m_GameObject"))
            if tree_go_pair != base_go_pair:
                raise TypeTreeAlignmentError(
                    "Generated MonoBehaviour TypeTree m_GameObject header misaligned "
                    f"(expected {base_go_pair}, got {tree_go_pair})."
                )

    has_base_name = (
        "m_Name" in base_data
        if isinstance(base_data, Mapping)
        else hasattr(base_data, "m_Name")
    )
    if has_base_name:
        base_name_raw = (
            base_data.get("m_Name")
            if isinstance(base_data, Mapping)
            else getattr(base_data, "m_Name", None)
        )
        if base_name_raw is not None:
            if "m_Name" not in parsed_tree:
                raise TypeTreeAlignmentError(
                    "Generated MonoBehaviour TypeTree omitted m_Name header."
                )
            tree_name_raw = parsed_tree.get("m_Name")
            if str(tree_name_raw if tree_name_raw is not None else "") != str(base_name_raw):
                raise TypeTreeAlignmentError(
                    "Generated MonoBehaviour TypeTree m_Name header misaligned "
                    f"(expected {base_name_raw!r}, got {tree_name_raw!r})."
                )


_READER_SIG_CACHE_LOCK = threading.RLock()
_READER_SIG_CACHE: dict[tuple[Any, str], tuple[bool, bool]] = {}


def _get_reader_capabilities(
    method: Any,
    node_param: str,
) -> tuple[bool, bool]:
    """Inspect and cache (accepts_node_param, accepts_check_read) via inspect.signature()."""
    func_obj = getattr(method, "__func__", method)
    cache_key: tuple[Any, str] | None = None
    try:
        hash(func_obj)
        cache_key = (func_obj, node_param)
    except TypeError:
        cache_key = None

    if cache_key is not None:
        with _READER_SIG_CACHE_LOCK:
            cached = _READER_SIG_CACHE.get(cache_key)
            if cached is not None:
                return cached

    try:
        sig = inspect.signature(method)
        params = sig.parameters
        has_varkw = any(
            param.kind == inspect.Parameter.VAR_KEYWORD for param in params.values()
        )
        accepts_node = has_varkw or (node_param in params)
        accepts_check_read = has_varkw or ("check_read" in params)
    except (TypeError, ValueError):
        accepts_node = False
        accepts_check_read = False

    result = (accepts_node, accepts_check_read)
    if cache_key is not None:
        with _READER_SIG_CACHE_LOCK:
            if len(_READER_SIG_CACHE) >= 256 and cache_key not in _READER_SIG_CACHE:
                _READER_SIG_CACHE.clear()
            _READER_SIG_CACHE[cache_key] = result
    return result


def _read_typetree_with_optional_nodes(
    obj: Any,
    nodes: Any | None = None,
    *,
    strict_check_read: bool = False,
) -> dict[str, Any]:
    read_tree = getattr(obj, "read_typetree", None)
    if callable(read_tree):
        reader_fn = read_tree
        node_param = "nodes"
    else:
        parse_tree = getattr(obj, "parse_as_dict", None)
        if not callable(parse_tree):
            raise RuntimeError("UnityPy object exposes no TypeTree reader.")
        reader_fn = parse_tree
        node_param = "node"

    accepts_node, accepts_check_read = _get_reader_capabilities(reader_fn, node_param)
    if strict_check_read:
        if nodes is None or not accepts_node or not accepts_check_read:
            raise TypeError(
                f"UnityPy TypeTree reader {node_param!r} does not support explicit generated "
                "nodes with strict check_read=True; failing closed."
            )
        tree = reader_fn(**{node_param: nodes, "check_read": True})
    else:
        kwargs: dict[str, Any] = {}
        if nodes is not None and accepts_node:
            kwargs[node_param] = nodes
        if accepts_check_read:
            kwargs["check_read"] = False
        tree = reader_fn(**kwargs)

    if not isinstance(tree, Mapping):
        raise TypeError("MonoBehaviour TypeTree did not return a mapping.")
    return dict(tree)


def read_monobehaviour_typetree_checked(
    obj: Any,
    environment: Any,
    *,
    base_data: Any = None,
    script_name: str = "",
    script_namespace: str = "",
    script_assembly: str = "",
) -> dict[str, Any]:
    """Read an embedded or generated MonoBehaviour TypeTree safely.

    Embedded non-generic TypeTrees (present on ``obj.serialized_type.node``)
    are read directly with those embedded nodes. Provider-generated TypeTrees
    for MonoBehaviours require ``base_data``, enforce ``check_read=True``, and
    validate ``m_Script``, ``m_GameObject`` (when present on ``base_data``), and
    ``m_Name`` header alignment before returning custom fields.
    """
    serialized_type = getattr(obj, "serialized_type", None)
    embedded_nodes = getattr(serialized_type, "node", None)
    if embedded_nodes and not _is_generic_monobehaviour_header_node(embedded_nodes):
        return _read_typetree_with_optional_nodes(
            obj,
            nodes=embedded_nodes,
            strict_check_read=False,
        )

    if base_data is None:
        raise TypeTreeAlignmentError(
            "MonoBehaviour header base_data is required for generated TypeTree reads."
        )

    generated = resolve_generated_monobehaviour_nodes(
        obj,
        environment,
        script_name=script_name,
        script_namespace=script_namespace,
        script_assembly=script_assembly,
    )
    if generated is None:
        raise RuntimeError(
            "No game-specific serialized TypeTree or generated class nodes are available."
        )

    tree = _read_typetree_with_optional_nodes(
        obj,
        nodes=generated,
        strict_check_read=True,
    )
    _validate_generated_header_alignment(base_data, tree)
    return tree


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
    "TypeTreeAlignmentError",
    "bounded_field_path",
    "decode_text_asset_payload",
    "extract_japanese_text_fields",
    "extract_japanese_text_fields_detailed",
    "extract_text_asset_fields",
    "extract_text_asset_fields_detailed",
    "has_game_specific_typetree",
    "read_monobehaviour_header_safe",
    "read_monobehaviour_typetree_checked",
    "read_monoscript_metadata",
    "resolve_generated_monobehaviour_nodes",
]
