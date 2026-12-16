"""Opt-in, read-only Unity TypeTree JSON and DummyDll provider.

Security and compatibility guarantees:
- Strictly opt-in and read-only on user-supplied paths; zero bundled binaries,
  schemas, or copyrighted DLLs.
- Empty or unset ``typetree_path`` disables the provider and preserves v1.0.120
  behavior identically.
- Empty-assembly lookups remain fail-closed.
- JSON providers enforce symlink-escape guards, per-file/total-byte/file-count/
  node caps, strict node-key validation, and duplicate ``(assembly, fullname)``
  rejection rather than first-match-wins.
- DummyDll providers lazy-probe ``TypeTreeGeneratorAPI`` and feature-detect
  installed UnityPy APIs, loading non-recursive ``*.dll`` files individually via
  ``load_dll(...)`` and reporting truthful ``unavailable_dependency`` status
  when ``TypeTreeGeneratorAPI`` is absent without crashing raw downloads.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import stat
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any


MAX_TYPETREE_FILES = 512
MAX_TYPETREE_FILE_BYTES = 64 * 1024 * 1024
MAX_TYPETREE_TOTAL_BYTES = 256 * 1024 * 1024
MAX_TYPETREE_DEFINITIONS = 50_000
MAX_TYPETREE_NODES_PER_TYPE = 8_192
MAX_TYPETREE_TOTAL_NODES = 500_000
MAX_TYPETREE_NODE_DEPTH = 128

_OPTIONAL_INT_NODE_KEYS = (
    "m_ByteSize",
    "m_Version",
    "m_Index",
    "m_TypeFlags",
    "m_MetaFlag",
)


class TypeTreeProviderError(ValueError):
    """Raised when an explicit user-supplied TypeTree provider path is invalid."""


def _is_reparse_or_symlink(path: Path) -> bool:
    try:
        st = path.lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _reject_link_components(path: Path) -> None:
    absolute = Path(os.path.abspath(os.fspath(path)))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if _is_reparse_or_symlink(current):
            raise TypeTreeProviderError(
                f"Symlink/reparse path component is not allowed for TypeTree provider: {current}"
            )


def _normalize_assembly_key(assembly: str) -> str:
    clean = str(assembly or "").strip()
    if not clean:
        return ""
    if not clean.casefold().endswith(".dll"):
        clean = f"{clean}.dll"
    return clean.casefold()


def _detect_unitypy_capabilities() -> dict[str, Any]:
    """Feature-detect installed UnityPy and TypeTreeGeneratorAPI without importing eagerly."""
    unitypy_spec = importlib.util.find_spec("UnityPy")
    api_spec = importlib.util.find_spec("TypeTreeGeneratorAPI")
    if unitypy_spec is None:
        return {
            "unitypy_installed": False,
            "unitypy_version": "none",
            "fallback_unity_version": "",
            "has_env_typetree_generator": False,
            "has_typetree_generator_cls": False,
            "has_get_nodes_up": False,
            "has_load_dll": False,
            "has_typetree_node_from_list": False,
            "has_typetree_generator_api": api_spec is not None,
        }

    import UnityPy  # type: ignore[import]

    unitypy_version = str(getattr(UnityPy, "__version__", "") or "unknown")
    fallback_unity_version = ""
    try:
        import UnityPy.config as unitypy_config  # type: ignore[import]

        fallback_unity_version = str(
            getattr(unitypy_config, "FALLBACK_UNITY_VERSION", "") or ""
        )
    except Exception:
        fallback_unity_version = ""

    env_cls = getattr(UnityPy, "Environment", None)
    has_env_ttg = bool(
        env_cls is not None
        and (
            hasattr(env_cls, "typetree_generator")
            or "typetree_generator" in getattr(env_cls, "__annotations__", {})
        )
    )

    ttg_cls = None
    try:
        from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator as _ttg_cls  # type: ignore[import]

        ttg_cls = _ttg_cls
    except Exception:
        ttg_cls = None

    ttn_from_list = None
    try:
        from UnityPy.helpers.TypeTreeNode import TypeTreeNode as _ttn_cls  # type: ignore[import]

        ttn_from_list = getattr(_ttn_cls, "from_list", None)
    except Exception:
        ttn_from_list = None

    return {
        "unitypy_installed": True,
        "unitypy_version": unitypy_version,
        "fallback_unity_version": fallback_unity_version,
        "has_env_typetree_generator": has_env_ttg,
        "has_typetree_generator_cls": ttg_cls is not None,
        "has_get_nodes_up": bool(ttg_cls is not None and callable(getattr(ttg_cls, "get_nodes_up", None))),
        "has_load_dll": bool(ttg_cls is not None and callable(getattr(ttg_cls, "load_dll", None))),
        "has_typetree_node_from_list": callable(ttn_from_list),
        "has_typetree_generator_api": api_spec is not None,
    }


def _hash_and_read_bounded_file(
    file_path: Path,
    *,
    max_file_bytes: int,
    read_bytes: bool = True,
) -> tuple[int, str, bytes | None]:
    """Safely stat, stream-hash, and optionally return bytes of one regular file."""
    if _is_reparse_or_symlink(file_path):
        raise TypeTreeProviderError(
            f"Symlink/reparse TypeTree file is not allowed: {file_path}"
        )
    st = file_path.lstat()
    if not stat.S_ISREG(st.st_mode):
        raise TypeTreeProviderError(f"TypeTree entry is not a regular file: {file_path}")
    if st.st_size > max_file_bytes:
        raise TypeTreeProviderError(
            f"TypeTree file exceeds maximum size ({max_file_bytes} bytes): {file_path.name}"
        )

    sha256 = hashlib.sha256()
    chunks: list[bytes] = []
    total = 0
    with file_path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_file_bytes:
                raise TypeTreeProviderError(
                    f"TypeTree file exceeds maximum size ({max_file_bytes} bytes): {file_path.name}"
                )
            sha256.update(chunk)
            if read_bytes:
                chunks.append(chunk)
    return total, sha256.hexdigest(), (b"".join(chunks) if read_bytes else None)


def _validate_and_normalize_nodes(
    raw_nodes: Any,
    *,
    assembly: str,
    fullname: str,
) -> tuple[dict[str, Any], ...]:
    if not isinstance(raw_nodes, Sequence) or isinstance(
        raw_nodes, (str, bytes, bytearray, memoryview)
    ):
        raise TypeTreeProviderError(
            f"TypeTree definition ({assembly}, {fullname}) nodes must be a JSON array."
        )
    if not raw_nodes:
        raise TypeTreeProviderError(
            f"TypeTree definition ({assembly}, {fullname}) must contain at least one node."
        )
    if len(raw_nodes) > MAX_TYPETREE_NODES_PER_TYPE:
        raise TypeTreeProviderError(
            f"TypeTree definition ({assembly}, {fullname}) exceeds per-type node cap ({MAX_TYPETREE_NODES_PER_TYPE})."
        )

    normalized: list[dict[str, Any]] = []
    prev_level = -1
    for idx, node in enumerate(raw_nodes):
        if not isinstance(node, Mapping):
            raise TypeTreeProviderError(
                f"TypeTree definition ({assembly}, {fullname}) node[{idx}] must be an object."
            )
        if "m_Level" not in node or "m_Type" not in node or "m_Name" not in node:
            raise TypeTreeProviderError(
                f"TypeTree definition ({assembly}, {fullname}) node[{idx}] must define m_Level, m_Type, and m_Name."
            )
        raw_level = node["m_Level"]
        if isinstance(raw_level, bool) or not isinstance(raw_level, int):
            raise TypeTreeProviderError(
                f"TypeTree definition ({assembly}, {fullname}) node[{idx}].m_Level must be an integer."
            )
        if raw_level < 0 or raw_level > MAX_TYPETREE_NODE_DEPTH:
            raise TypeTreeProviderError(
                f"TypeTree definition ({assembly}, {fullname}) node[{idx}].m_Level={raw_level} out of bounds."
            )
        if idx == 0 and raw_level != 0:
            raise TypeTreeProviderError(
                f"TypeTree definition ({assembly}, {fullname}) root node must have m_Level == 0."
            )
        if idx > 0 and (raw_level <= 0 or raw_level > prev_level + 1):
            raise TypeTreeProviderError(
                f"TypeTree definition ({assembly}, {fullname}) node[{idx}] has invalid m_Level transition ({prev_level} -> {raw_level})."
            )
        prev_level = raw_level

        raw_type = node["m_Type"]
        raw_name = node["m_Name"]
        if not isinstance(raw_type, str) or not raw_type.strip():
            raise TypeTreeProviderError(
                f"TypeTree definition ({assembly}, {fullname}) node[{idx}].m_Type must be a non-empty string."
            )
        if not isinstance(raw_name, str) or not raw_name.strip():
            raise TypeTreeProviderError(
                f"TypeTree definition ({assembly}, {fullname}) node[{idx}].m_Name must be a non-empty string."
            )

        clean_node: dict[str, Any] = {
            "m_Level": raw_level,
            "m_Type": raw_type.strip(),
            "m_Name": raw_name.strip(),
            "m_ByteSize": 0,
            "m_Version": 0,
        }
        for int_key in _OPTIONAL_INT_NODE_KEYS:
            if int_key in node:
                val = node[int_key]
                if isinstance(val, bool) or not isinstance(val, int):
                    raise TypeTreeProviderError(
                        f"TypeTree definition ({assembly}, {fullname}) node[{idx}].{int_key} must be an integer."
                    )
                clean_node[int_key] = val
        normalized.append(clean_node)

    return tuple(normalized)


def _extract_def_fields(item: Mapping[str, Any]) -> tuple[str, str, Any]:
    assembly = (
        item.get("assembly")
        or item.get("m_AssemblyName")
        or item.get("assembly_name")
        or ""
    )
    fullname = item.get("fullname") or item.get("full_name") or ""
    if not fullname:
        cls_name = str(item.get("class_name") or item.get("m_ClassName") or "").strip()
        ns_name = str(item.get("namespace") or item.get("m_Namespace") or "").strip()
        if cls_name:
            fullname = f"{ns_name}.{cls_name}" if ns_name else cls_name
    nodes = item.get("nodes") if "nodes" in item else item.get("m_Nodes")
    return str(assembly or "").strip(), str(fullname or "").strip(), nodes


def _parse_json_typetree_payload(
    payload: Any,
    source_name: str,
) -> list[tuple[str, str, Any]]:
    """Extract raw ``(assembly, fullname, nodes)`` entries from canonical JSON shapes."""
    entries: list[tuple[str, str, Any]] = []

    if isinstance(payload, list):
        for idx, item in enumerate(payload):
            if not isinstance(item, Mapping):
                raise TypeTreeProviderError(
                    f"{source_name}: array entry [{idx}] must be an object."
                )
            assembly, fullname, nodes = _extract_def_fields(item)
            entries.append((assembly, fullname, nodes))
        return entries

    if not isinstance(payload, Mapping):
        raise TypeTreeProviderError(
            f"{source_name}: JSON TypeTree root must be an object or array."
        )

    if "nodes" in payload or "m_Nodes" in payload:
        assembly, fullname, nodes = _extract_def_fields(payload)
        entries.append((assembly, fullname, nodes))
        return entries

    for wrapper_key in ("definitions", "types"):
        if wrapper_key in payload:
            inner = payload[wrapper_key]
            if not isinstance(inner, list):
                raise TypeTreeProviderError(
                    f"{source_name}: '{wrapper_key}' must be a JSON array."
                )
            for idx, item in enumerate(inner):
                if not isinstance(item, Mapping):
                    raise TypeTreeProviderError(
                        f"{source_name}: {wrapper_key}[{idx}] must be an object."
                    )
                assembly, fullname, nodes = _extract_def_fields(item)
                entries.append((assembly, fullname, nodes))
            return entries

    for raw_key, raw_val in payload.items():
        key_str = str(raw_key or "").strip()
        if isinstance(raw_val, list):
            if "::" in key_str:
                assembly, fullname = key_str.split("::", 1)
            elif "|" in key_str:
                assembly, fullname = key_str.split("|", 1)
            else:
                raise TypeTreeProviderError(
                    f"{source_name}: flat mapping key '{key_str}' must use 'Assembly::FullName' format."
                )
            entries.append((assembly.strip(), fullname.strip(), raw_val))
        elif isinstance(raw_val, Mapping):
            for fullname_key, nodes_val in raw_val.items():
                entries.append((key_str, str(fullname_key or "").strip(), nodes_val))
        else:
            raise TypeTreeProviderError(
                f"{source_name}: unexpected mapping value for key '{key_str}'."
            )

    return entries


class JsonTypeTreeGenerator:
    """UnityPy-compatible TypeTreeGenerator adapter backed by validated JSON definitions."""

    def __init__(self, definitions: Mapping[tuple[str, str], tuple[dict[str, Any], ...]]) -> None:
        self._definitions = dict(definitions)
        self._cache: dict[tuple[str, str], Any] = {}

    def get_nodes_up(self, assembly: str, fullname: str) -> Any:
        norm_assembly = _normalize_assembly_key(assembly)
        clean_fullname = str(fullname or "").strip()
        if not norm_assembly or not clean_fullname:
            return None
        key = (norm_assembly, clean_fullname)
        if key in self._cache:
            return self._cache[key]
        raw_nodes = self._definitions.get(key)
        if raw_nodes is None:
            return None

        node_list = [dict(item) for item in raw_nodes]
        result: Any = node_list
        try:
            from UnityPy.helpers.TypeTreeNode import TypeTreeNode  # type: ignore[import]

            result = TypeTreeNode.from_list(node_list)
        except ImportError:
            result = node_list
        self._cache[key] = result
        return result


class DummyDllTypeTreeGeneratorAdapter:
    """Safe wrapper around UnityPy's TypeTreeGenerator enforcing fail-closed lookups."""

    def __init__(self, inner_generator: Any) -> None:
        self._inner = inner_generator
        self._cache: dict[tuple[str, str], Any] = {}

    def get_nodes_up(self, assembly: str, fullname: str) -> Any:
        norm_assembly = _normalize_assembly_key(assembly)
        clean_fullname = str(fullname or "").strip()
        if not norm_assembly or not clean_fullname:
            return None
        key = (norm_assembly, clean_fullname)
        if key in self._cache:
            return self._cache[key]

        raw_assembly = str(assembly or "").strip()
        try:
            node = self._inner.get_nodes_up(raw_assembly, clean_fullname)
        except Exception:
            self._cache[key] = None
            return None
        if not node:
            self._cache[key] = None
            return None
        self._cache[key] = node
        return node


@dataclass(frozen=True)
class TypeTreeProvider:
    """Read-only TypeTree provider state, fingerprint, and generator factory."""

    mode: str = "none"  # "none" | "json" | "dummydll"
    status: str = "disabled"  # "disabled" | "ready" | "unavailable_dependency" | "error"
    active: bool = False
    typetree_path: str = ""
    typetree_fingerprint: str = ""
    unitypy_version: str = ""
    unity_version: str = ""
    file_count: int = 0
    definition_count: int = 0
    warnings: tuple[str, ...] = ()
    error: str = ""
    _json_definitions: Mapping[tuple[str, str], tuple[dict[str, Any], ...]] | None = None
    _dll_paths: tuple[Path, ...] = ()

    def create_generator(self, unity_version: str = "") -> Any | None:
        """Return a generator implementing ``get_nodes_up(assembly, fullname)``, or None."""
        if not self.active:
            return None
        if self.mode == "json" and self._json_definitions is not None:
            return JsonTypeTreeGenerator(self._json_definitions)
        if self.mode == "dummydll" and self._dll_paths:
            from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator  # type: ignore[import]

            target_unity_ver = str(unity_version or self.unity_version or "6000.0.58f2").strip()
            generator = TypeTreeGenerator(target_unity_ver)
            for dll_path in self._dll_paths:
                _size, _sha, raw_bytes = _hash_and_read_bounded_file(
                    dll_path,
                    max_file_bytes=MAX_TYPETREE_FILE_BYTES,
                    read_bytes=True,
                )
                assert raw_bytes is not None
                generator.load_dll(raw_bytes)
            return DummyDllTypeTreeGeneratorAdapter(generator)
        return None

    def attach_to_environment(self, env: Any, *, unity_version: str = "") -> Any | None:
        """Attach a generator onto a UnityPy Environment when supported and active."""
        if not self.active or env is None:
            return None
        resolved_ver = str(
            unity_version
            or getattr(env, "version", "")
            or self.unity_version
            or ""
        ).strip()
        generator = self.create_generator(resolved_ver)
        if generator is None:
            return None
        try:
            setattr(env, "typetree_generator", generator)
        except Exception:
            pass
        return generator


DISABLED_TYPETREE_PROVIDER = TypeTreeProvider()


def _discover_provider_files(root: Path) -> tuple[str, tuple[Path, ...]]:
    """Classify and enumerate non-recursive provider files with symlink guards."""
    _reject_link_components(root)
    if not os.path.lexists(root):
        raise TypeTreeProviderError(f"TypeTree path does not exist: {root}")
    if _is_reparse_or_symlink(root):
        raise TypeTreeProviderError(f"Symlink/reparse TypeTree path is not allowed: {root}")

    root_stat = root.lstat()
    if stat.S_ISREG(root_stat.st_mode):
        resolved_root = root.resolve(strict=True)
        suffix = resolved_root.suffix.casefold()
        if suffix == ".json":
            return "json", (resolved_root,)
        if suffix == ".dll":
            return "dummydll", (resolved_root,)
        raise TypeTreeProviderError(
            f"Unsupported TypeTree file extension '{suffix or '(none)'}'; expected .json or .dll."
        )

    if not stat.S_ISDIR(root_stat.st_mode):
        raise TypeTreeProviderError(f"TypeTree path must be a regular file or directory: {root}")

    resolved_root = root.resolve(strict=True)
    json_files: list[Path] = []
    dll_files: list[Path] = []
    for entry in sorted(root.iterdir(), key=lambda p: p.name.casefold()):
        if _is_reparse_or_symlink(entry):
            raise TypeTreeProviderError(
                f"Symlink/reparse entry inside TypeTree directory is not allowed: {entry}"
            )
        st = entry.lstat()
        if stat.S_ISDIR(st.st_mode):
            continue
        if not stat.S_ISREG(st.st_mode):
            raise TypeTreeProviderError(
                f"Non-regular file inside TypeTree directory is not allowed: {entry}"
            )
        resolved_entry = entry.resolve(strict=True)
        if not resolved_entry.is_relative_to(resolved_root):
            raise TypeTreeProviderError(
                f"TypeTree entry escapes provider directory: {entry}"
            )
        suffix = entry.suffix.casefold()
        if suffix == ".json":
            json_files.append(resolved_entry)
        elif suffix == ".dll":
            dll_files.append(resolved_entry)

    if json_files and dll_files:
        raise TypeTreeProviderError(
            f"TypeTree folder contains both .json and .dll files; provide one mode per folder: {root}"
        )
    if json_files:
        if len(json_files) > MAX_TYPETREE_FILES:
            raise TypeTreeProviderError(
                f"TypeTree JSON file count ({len(json_files)}) exceeds cap ({MAX_TYPETREE_FILES})."
            )
        return "json", tuple(json_files)
    if dll_files:
        if len(dll_files) > MAX_TYPETREE_FILES:
            raise TypeTreeProviderError(
                f"DummyDll file count ({len(dll_files)}) exceeds cap ({MAX_TYPETREE_FILES})."
            )
        return "dummydll", tuple(dll_files)
    raise TypeTreeProviderError(
        f"TypeTree directory contains no .json or .dll files: {root}"
    )


def _compute_fingerprint(
    *,
    mode: str,
    file_digests: Sequence[tuple[str, int, str]],
    unitypy_version: str,
    unity_version: str,
    api_available: bool,
) -> str:
    payload = {
        "schema": 1,
        "mode": mode,
        "unitypy_version": unitypy_version,
        "unity_version": unity_version,
        "api_available": bool(api_available),
        "files": [
            {"name": name, "size": size, "sha256": sha}
            for name, size, sha in file_digests
        ],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"{mode}:{hashlib.sha256(encoded).hexdigest()}"


def load_typetree_provider(
    typetree_path: Path | str | None,
    *,
    unity_version: str = "",
    strict: bool = False,
) -> TypeTreeProvider:
    """Load and validate an opt-in read-only TypeTree JSON or DummyDll provider.

    When ``typetree_path`` is empty/None, returns ``DISABLED_TYPETREE_PROVIDER``
    with ``typetree_fingerprint == ""``.
    When ``strict=False`` (default for runtime/pipeline), configuration errors
    return a ``status="error"`` provider with bounded message instead of
    crashing raw downloads.
    """
    raw = str(typetree_path or "").strip()
    if not raw:
        return DISABLED_TYPETREE_PROVIDER

    caps = _detect_unitypy_capabilities()
    unitypy_ver = str(caps["unitypy_version"])
    resolved_unity_ver = str(unity_version or caps["fallback_unity_version"] or "").strip()

    try:
        root = Path(raw).expanduser()
        mode, files = _discover_provider_files(root)

        total_bytes = 0
        file_digests: list[tuple[str, int, str]] = []

        if mode == "json":
            definitions: dict[tuple[str, str], tuple[dict[str, Any], ...]] = {}
            total_nodes = 0
            for file_path in files:
                size, sha, raw_bytes = _hash_and_read_bounded_file(
                    file_path,
                    max_file_bytes=MAX_TYPETREE_FILE_BYTES,
                    read_bytes=True,
                )
                total_bytes += size
                if total_bytes > MAX_TYPETREE_TOTAL_BYTES:
                    raise TypeTreeProviderError(
                        f"Total TypeTree byte size exceeds cap ({MAX_TYPETREE_TOTAL_BYTES} bytes)."
                    )
                file_digests.append((file_path.name, size, sha))
                assert raw_bytes is not None
                try:
                    decoded = raw_bytes.decode("utf-8-sig")
                    parsed = json.loads(decoded)
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise TypeTreeProviderError(
                        f"Invalid JSON TypeTree file {file_path.name}: {exc}"
                    ) from exc

                raw_defs = _parse_json_typetree_payload(parsed, file_path.name)
                for assembly, fullname, raw_nodes in raw_defs:
                    norm_assembly = _normalize_assembly_key(assembly)
                    if not norm_assembly:
                        raise TypeTreeProviderError(
                            f"{file_path.name}: TypeTree definition for '{fullname or '(unknown)'}' has empty assembly name."
                        )
                    if not fullname:
                        raise TypeTreeProviderError(
                            f"{file_path.name}: TypeTree definition for assembly '{assembly}' has empty class fullname."
                        )
                    key = (norm_assembly, fullname)
                    if key in definitions:
                        raise TypeTreeProviderError(
                            f"Ambiguous duplicate TypeTree definition for ({assembly}, {fullname}) in {file_path.name}."
                        )
                    if len(definitions) >= MAX_TYPETREE_DEFINITIONS:
                        raise TypeTreeProviderError(
                            f"TypeTree definition count exceeds cap ({MAX_TYPETREE_DEFINITIONS})."
                        )
                    norm_nodes = _validate_and_normalize_nodes(
                        raw_nodes,
                        assembly=assembly,
                        fullname=fullname,
                    )
                    total_nodes += len(norm_nodes)
                    if total_nodes > MAX_TYPETREE_TOTAL_NODES:
                        raise TypeTreeProviderError(
                            f"Aggregate TypeTree node count exceeds cap ({MAX_TYPETREE_TOTAL_NODES})."
                        )
                    definitions[key] = norm_nodes

            if not definitions:
                raise TypeTreeProviderError(
                    f"JSON TypeTree provider contains zero type definitions: {root}"
                )

            fp = _compute_fingerprint(
                mode="json",
                file_digests=file_digests,
                unitypy_version=unitypy_ver,
                unity_version=resolved_unity_ver,
                api_available=True,
            )
            return TypeTreeProvider(
                mode="json",
                status="ready",
                active=True,
                typetree_path=str(root),
                typetree_fingerprint=fp,
                unitypy_version=unitypy_ver,
                unity_version=resolved_unity_ver,
                file_count=len(files),
                definition_count=len(definitions),
                _json_definitions=definitions,
            )

        # mode == "dummydll"
        for file_path in files:
            size, sha, _ = _hash_and_read_bounded_file(
                file_path,
                max_file_bytes=MAX_TYPETREE_FILE_BYTES,
                read_bytes=False,
            )
            total_bytes += size
            if total_bytes > MAX_TYPETREE_TOTAL_BYTES:
                raise TypeTreeProviderError(
                    f"Total DummyDll byte size exceeds cap ({MAX_TYPETREE_TOTAL_BYTES} bytes)."
                )
            file_digests.append((file_path.name, size, sha))

        api_ready = bool(
            caps["unitypy_installed"]
            and caps["has_typetree_generator_cls"]
            and caps["has_get_nodes_up"]
            and caps["has_load_dll"]
            and caps["has_typetree_generator_api"]
        )
        fp = _compute_fingerprint(
            mode="dummydll",
            file_digests=file_digests,
            unitypy_version=unitypy_ver,
            unity_version=resolved_unity_ver,
            api_available=api_ready,
        )
        if not api_ready:
            missing_parts: list[str] = []
            if not caps["unitypy_installed"]:
                missing_parts.append("UnityPy")
            elif not caps["has_typetree_generator_api"]:
                missing_parts.append("TypeTreeGeneratorAPI")
            else:
                missing_parts.append("UnityPy.helpers.TypeTreeGenerator")
            missing_label = ", ".join(missing_parts)
            return TypeTreeProvider(
                mode="dummydll",
                status="unavailable_dependency",
                active=False,
                typetree_path=str(root),
                typetree_fingerprint=fp,
                unitypy_version=unitypy_ver,
                unity_version=resolved_unity_ver,
                file_count=len(files),
                warnings=(
                    f"DummyDll TypeTree generation is unavailable ({missing_label} not installed); "
                    "continuing without generated MonoBehaviour TypeTrees.",
                ),
            )

        return TypeTreeProvider(
            mode="dummydll",
            status="ready",
            active=True,
            typetree_path=str(root),
            typetree_fingerprint=fp,
            unitypy_version=unitypy_ver,
            unity_version=resolved_unity_ver,
            file_count=len(files),
            _dll_paths=files,
        )
    except TypeTreeProviderError as exc:
        if strict:
            raise
        err_msg = str(exc)[:400]
        err_fp = (
            "error:"
            + hashlib.sha256(
                f"{raw}|{unitypy_ver}|{resolved_unity_ver}|{err_msg}".encode("utf-8")
            ).hexdigest()
        )
        return TypeTreeProvider(
            mode="error",
            status="error",
            active=False,
            typetree_path=raw,
            typetree_fingerprint=err_fp,
            unitypy_version=unitypy_ver,
            unity_version=resolved_unity_ver,
            warnings=(f"TypeTree provider error: {err_msg}",),
            error=err_msg,
        )
    except OSError as exc:
        if strict:
            raise TypeTreeProviderError(str(exc)) from exc
        err_msg = f"{type(exc).__name__}: {exc}"[:400]
        err_fp = (
            "error:"
            + hashlib.sha256(
                f"{raw}|{unitypy_ver}|{resolved_unity_ver}|{err_msg}".encode("utf-8")
            ).hexdigest()
        )
        return TypeTreeProvider(
            mode="error",
            status="error",
            active=False,
            typetree_path=raw,
            typetree_fingerprint=err_fp,
            unitypy_version=unitypy_ver,
            unity_version=resolved_unity_ver,
            warnings=(f"TypeTree provider error: {err_msg}",),
            error=err_msg,
        )


def resolve_typetree_fingerprint(
    typetree_path: Path | str | None,
    *,
    unity_version: str = "",
) -> str:
    """Return deterministic cache-freshness fingerprint ('' when disabled)."""
    raw = str(typetree_path or "").strip()
    if not raw:
        return ""
    return load_typetree_provider(raw, unity_version=unity_version, strict=False).typetree_fingerprint


__all__ = [
    "DISABLED_TYPETREE_PROVIDER",
    "DummyDllTypeTreeGeneratorAdapter",
    "JsonTypeTreeGenerator",
    "MAX_TYPETREE_DEFINITIONS",
    "MAX_TYPETREE_FILES",
    "MAX_TYPETREE_FILE_BYTES",
    "MAX_TYPETREE_NODES_PER_TYPE",
    "MAX_TYPETREE_NODE_DEPTH",
    "MAX_TYPETREE_TOTAL_BYTES",
    "MAX_TYPETREE_TOTAL_NODES",
    "TypeTreeProvider",
    "TypeTreeProviderError",
    "load_typetree_provider",
    "resolve_typetree_fingerprint",
]
