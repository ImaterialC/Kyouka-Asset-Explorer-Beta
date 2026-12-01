from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from .asset_inventory import UnityTextField
from .translation_export import contains_japanese_text


DEFAULT_MAX_DEPTH = 12
DEFAULT_MAX_NODES = 20000
DEFAULT_MAX_FIELDS = 200
DEFAULT_MAX_TEXT_LENGTH = 20000


def extract_japanese_text_fields(
    value: Any,
    *,
    root_path: str = "",
    max_depth: int = DEFAULT_MAX_DEPTH,
    max_nodes: int = DEFAULT_MAX_NODES,
    max_fields: int = DEFAULT_MAX_FIELDS,
    max_text_length: int = DEFAULT_MAX_TEXT_LENGTH,
) -> tuple[UnityTextField, ...]:
    """Flatten Japanese-bearing string values from a Unity serialized TypeTree.

    The walker deliberately ignores bytes and arbitrary Python objects, limits
    recursion/work, preserves array indices in field paths, and stores only
    strings that contain Japanese/CJK characters. It never writes or mutates
    Unity objects.
    """
    depth_limit = max(1, int(max_depth))
    node_limit = max(1, int(max_nodes))
    field_limit = max(1, int(max_fields))
    text_limit = max(1, int(max_text_length))

    results: list[UnityTextField] = []
    seen: set[tuple[str, str]] = set()
    visited = 0

    def visit(item: Any, path: str, depth: int) -> None:
        nonlocal visited
        if visited >= node_limit or len(results) >= field_limit or depth > depth_limit:
            return
        visited += 1

        if isinstance(item, str):
            if len(item) > text_limit or not contains_japanese_text(item):
                return
            field_path = (path or "$")[:600]
            identity = (field_path, item)
            if identity not in seen:
                seen.add(identity)
                results.append(UnityTextField(field_path, item))
            return

        if isinstance(item, Mapping):
            for key, child in item.items():
                if visited >= node_limit or len(results) >= field_limit:
                    break
                child_key = str(key)
                child_path = f"{path}.{child_key}" if path else child_key
                visit(child, child_path, depth + 1)
            return

        if isinstance(item, Sequence) and not isinstance(
            item, (str, bytes, bytearray, memoryview)
        ):
            for index, child in enumerate(item):
                if visited >= node_limit or len(results) >= field_limit:
                    break
                visit(child, f"{path}[{index}]", depth + 1)

    visit(value, root_path, 0)
    return tuple(results)


def decode_text_asset_payload(value: Any) -> str | None:
    """Decode a TextAsset string payload without guessing binary encodings."""
    if isinstance(value, str):
        return value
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


def extract_text_asset_fields(value: Any) -> tuple[UnityTextField, ...]:
    """Extract Japanese strings from a UTF-8 TextAsset payload.

    JSON TextAssets are decoded into their nested key/array paths so translation
    rows remain individually addressable. Non-JSON text remains one raw field.
    """
    decoded = decode_text_asset_payload(value)
    if not decoded:
        return ()
    stripped = decoded.lstrip()
    if stripped.startswith(("{", "[")):
        try:
            payload = json.loads(decoded)
        except (json.JSONDecodeError, UnicodeError, ValueError):
            payload = None
        if isinstance(payload, (Mapping, list, tuple)):
            fields = extract_japanese_text_fields(payload, root_path="m_Script")
            if fields:
                return fields
    return extract_japanese_text_fields({"m_Script": decoded})


def has_game_specific_typetree(
    obj: Any,
    environment: Any,
    *,
    script_name: str = "",
    script_namespace: str = "",
    script_assembly: str = "",
) -> bool:
    """Return whether the object has a game-specific serialized TypeTree.

    A generic MonoBehaviour header TypeTree (m_Name/m_Script and Unity base
    fields) is not sufficient evidence that game-specific fields were parsed.
    UnityPy exposes custom nodes through serialized_type.node or, for
    MonoBehaviours, through an attached TypeTreeGenerator.
    """
    serialized_type = getattr(obj, "serialized_type", None)
    nodes = getattr(serialized_type, "node", None)
    if nodes:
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
        return bool(get_nodes_up(script_assembly, full_name))
    except Exception:
        return False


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
    "DEFAULT_MAX_DEPTH",
    "DEFAULT_MAX_FIELDS",
    "DEFAULT_MAX_NODES",
    "DEFAULT_MAX_TEXT_LENGTH",
    "decode_text_asset_payload",
    "extract_japanese_text_fields",
    "extract_text_asset_fields",
    "has_game_specific_typetree",
    "read_monoscript_metadata",
]
