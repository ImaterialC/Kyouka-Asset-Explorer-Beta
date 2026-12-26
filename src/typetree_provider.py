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
import threading
from collections import OrderedDict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import DEFAULT_FALLBACK_UNITY_VERSION


MAX_TYPETREE_FILES = 512
MAX_TYPETREE_SCAN_ENTRIES = 4096
MAX_TYPETREE_FILE_BYTES = 64 * 1024 * 1024
MAX_TYPETREE_TOTAL_BYTES = 256 * 1024 * 1024
MAX_TYPETREE_DEFINITIONS = 50_000
MAX_TYPETREE_NODES_PER_TYPE = 8_192
MAX_TYPETREE_TOTAL_NODES = 500_000
MAX_TYPETREE_NODE_DEPTH = 128
MAX_TYPETREE_PROVIDER_CACHE_ENTRIES = 16
MAX_TYPETREE_GENERATOR_CACHE_ENTRIES = 16
MAX_TYPETREE_LOOKUP_CACHE_ENTRIES = 8_192

_CACHE_LOCK = threading.RLock()
_PROVIDER_CACHE: OrderedDict[tuple[Any, ...], TypeTreeProvider] = OrderedDict()
_GENERATOR_CACHE: OrderedDict[tuple[Any, ...], tuple[Any, tuple[str, ...]]] = OrderedDict()


def clear_typetree_caches() -> None:
    """Clear bounded process-local TypeTree provider and generator caches."""
    with _CACHE_LOCK:
        _PROVIDER_CACHE.clear()
        _GENERATOR_CACHE.clear()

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


def resolve_env_unity_version(
    env: Any,
    default: str = DEFAULT_FALLBACK_UNITY_VERSION,
) -> str:
    """Resolve the real SerializedFile Unity version from an Environment without env.version."""
    if env is None:
        return default

    def _valid_ver(val: Any) -> str:
        text = str(val or "").strip()
        if not text or text == "0.0.0":
            return ""
        return text

    try:
        assets = getattr(env, "assets", None)
    except Exception:
        assets = None
    if assets is not None:
        try:
            for idx, sf in enumerate(assets):
                if idx >= MAX_TYPETREE_SCAN_ENTRIES:
                    break
                ver = _valid_ver(getattr(sf, "unity_version", ""))
                if ver:
                    return ver
        except Exception:
            pass

    visited_files: set[int] = set()

    def _walk_files(container: Any, depth: int = 0) -> str:
        if container is None or depth > 16 or len(visited_files) >= MAX_TYPETREE_SCAN_ENTRIES:
            return ""
        try:
            files_attr = getattr(container, "files", None)
        except Exception:
            return ""
        if not isinstance(files_attr, Mapping):
            return ""
        for child in files_attr.values():
            if child is None:
                continue
            cid = id(child)
            if cid in visited_files:
                continue
            visited_files.add(cid)
            if not getattr(child, "is_dependency", False):
                ver = _valid_ver(getattr(child, "unity_version", ""))
                if ver:
                    return ver
                nested = _walk_files(child, depth + 1)
                if nested:
                    return nested
        return ""

    walked_ver = _walk_files(env)
    if walked_ver:
        return walked_ver

    try:
        objects = getattr(env, "objects", None)
    except Exception:
        objects = None
    if objects is not None:
        try:
            for idx, obj in enumerate(objects):
                if idx >= 64:
                    break
                af = getattr(obj, "assets_file", None)
                ver = _valid_ver(getattr(af, "unity_version", "")) if af is not None else ""
                if ver:
                    return ver
        except Exception:
            pass

    return default


def _detect_unitypy_capabilities() -> dict[str, Any]:
    """Feature-detect installed UnityPy and TypeTreeGeneratorAPI without mutating config."""
    try:
        unitypy_spec = importlib.util.find_spec("UnityPy")
    except Exception:
        unitypy_spec = None
    try:
        api_spec = importlib.util.find_spec("TypeTreeGeneratorAPI")
    except Exception:
        api_spec = None

    if unitypy_spec is None:
        return {
            "unitypy_installed": False,
            "unitypy_version": "none",
            "fallback_unity_version": DEFAULT_FALLBACK_UNITY_VERSION,
            "has_env_typetree_generator": False,
            "has_typetree_generator_cls": False,
            "has_get_nodes_up": False,
            "has_load_dll": False,
            "has_typetree_node_from_list": False,
            "has_typetree_generator_api": api_spec is not None,
        }

    try:
        import UnityPy  # type: ignore[import]
    except Exception:
        return {
            "unitypy_installed": False,
            "unitypy_version": "error",
            "fallback_unity_version": DEFAULT_FALLBACK_UNITY_VERSION,
            "has_env_typetree_generator": False,
            "has_typetree_generator_cls": False,
            "has_get_nodes_up": False,
            "has_load_dll": False,
            "has_typetree_node_from_list": False,
            "has_typetree_generator_api": api_spec is not None,
        }

    unitypy_version = str(getattr(UnityPy, "__version__", "") or "unknown")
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
        "fallback_unity_version": DEFAULT_FALLBACK_UNITY_VERSION,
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
    """Safely stat, open with O_NOFOLLOW, verify fstat identity, and stream-hash."""
    if _is_reparse_or_symlink(file_path):
        raise TypeTreeProviderError(
            f"Symlink/reparse TypeTree file is not allowed: {file_path}"
        )
    pre_st = file_path.lstat()
    if not stat.S_ISREG(pre_st.st_mode):
        raise TypeTreeProviderError(f"TypeTree entry is not a regular file: {file_path}")
    if pre_st.st_size > max_file_bytes:
        raise TypeTreeProviderError(
            f"TypeTree file exceeds maximum size ({max_file_bytes} bytes): {file_path.name}"
        )

    open_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    sha256 = hashlib.sha256()
    chunks: list[bytes] = []
    total = 0
    fd = os.open(os.fspath(file_path), open_flags)
    try:
        handle = os.fdopen(fd, "rb")
    except Exception:
        os.close(fd)
        raise
    with handle:
        fd_st = os.fstat(handle.fileno())
        if not stat.S_ISREG(fd_st.st_mode):
            raise TypeTreeProviderError(f"TypeTree entry is not a regular file: {file_path}")
        if pre_st.st_ino and (fd_st.st_dev != pre_st.st_dev or fd_st.st_ino != pre_st.st_ino):
            raise TypeTreeProviderError(
                f"TypeTree file changed during open (TOCTOU check failed): {file_path.name}"
            )
        if fd_st.st_size > max_file_bytes:
            raise TypeTreeProviderError(
                f"TypeTree file exceeds maximum size ({max_file_bytes} bytes): {file_path.name}"
            )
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
        self._lock = threading.RLock()

    def get_nodes_up(self, assembly: str, fullname: str) -> Any:
        norm_assembly = _normalize_assembly_key(assembly)
        clean_fullname = str(fullname or "").strip()
        if not norm_assembly or not clean_fullname:
            return None
        key = (norm_assembly, clean_fullname)
        with self._lock:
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
        except (ImportError, AttributeError, TypeError):
            result = node_list
        with self._lock:
            if len(self._cache) >= MAX_TYPETREE_LOOKUP_CACHE_ENTRIES and key not in self._cache:
                self._cache.clear()
            self._cache[key] = result
        return result


class DummyDllTypeTreeGeneratorAdapter:
    """Safe wrapper around UnityPy's TypeTreeGenerator enforcing fail-closed lookups."""

    def __init__(
        self,
        inner_generator: Any,
        *,
        load_warnings: tuple[str, ...] = (),
    ) -> None:
        self._inner = inner_generator
        self._cache: dict[tuple[str, str], Any] = {}
        self._lock = threading.RLock()
        self.load_warnings = tuple(load_warnings)

    def get_nodes_up(self, assembly: str, fullname: str) -> Any:
        raw_assembly = str(assembly or "").strip()
        clean_fullname = str(fullname or "").strip()
        if not raw_assembly or not clean_fullname:
            return None
        key = (raw_assembly, clean_fullname)
        with self._lock:
            if key in self._cache:
                return self._cache[key]

        candidates = [raw_assembly]
        if raw_assembly.casefold().endswith(".dll"):
            stripped = raw_assembly[:-4]
            if stripped:
                candidates.append(stripped)
        else:
            candidates.append(f"{raw_assembly}.dll")

        node: Any = None
        for candidate_asm in candidates:
            try:
                with self._lock:
                    candidate_node = self._inner.get_nodes_up(candidate_asm, clean_fullname)
            except Exception:
                candidate_node = None
            if candidate_node:
                node = candidate_node
                break

        with self._lock:
            if len(self._cache) >= MAX_TYPETREE_LOOKUP_CACHE_ENTRIES and key not in self._cache:
                self._cache.clear()
            self._cache[key] = node
        return node


def _cache_put(
    cache: OrderedDict[tuple[Any, ...], Any],
    key: tuple[Any, ...],
    value: Any,
    max_entries: int,
) -> None:
    if key in cache:
        cache.move_to_end(key)
    cache[key] = value
    while len(cache) > max_entries:
        cache.popitem(last=False)


def _digests_match(entries: Sequence[tuple[Path, int, str]]) -> bool:
    """Check even in-place rewrites that preserve size and timestamps."""
    for path, expected_size, expected_sha in entries:
        size, sha, _ = _hash_and_read_bounded_file(
            path, max_file_bytes=MAX_TYPETREE_FILE_BYTES, read_bytes=False
        )
        if (size, sha) != (expected_size, expected_sha):
            return False
    return bool(entries)


def _stat_stamps_for_paths(paths: Sequence[Path]) -> tuple[tuple[str, int, int, int, int], ...] | None:
    stamps: list[tuple[str, int, int, int, int]] = []
    for path in paths:
        if _is_reparse_or_symlink(path):
            return None
        try:
            st = path.lstat()
        except OSError:
            return None
        if not stat.S_ISREG(st.st_mode):
            return None
        stamps.append(
            (
                os.fspath(path),
                int(st.st_dev),
                int(st.st_ino),
                int(st.st_size),
                int(st.st_mtime_ns),
            )
        )
    return tuple(stamps)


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
    _file_digests: tuple[tuple[Path, int, str], ...] = ()

    def _create_generator_with_warnings(self, unity_version: str = "") -> tuple[Any | None, tuple[str, ...]]:
        if not self.active:
            return None, ()
        if self.mode == "json" and self._json_definitions is not None:
            ttn_cls: Any = None
            try:
                from UnityPy.helpers.TypeTreeNode import TypeTreeNode as _ttn_cls  # type: ignore[import]

                ttn_cls = _ttn_cls
            except Exception:
                ttn_cls = None
            cache_key = ("json", self.typetree_fingerprint, id(ttn_cls))
            with _CACHE_LOCK:
                cached = _GENERATOR_CACHE.get(cache_key)
                if cached is not None:
                    _GENERATOR_CACHE.move_to_end(cache_key)
                    return cached
            gen = JsonTypeTreeGenerator(self._json_definitions)
            with _CACHE_LOCK:
                _cache_put(_GENERATOR_CACHE, cache_key, (gen, ()), MAX_TYPETREE_GENERATOR_CACHE_ENTRIES)
            return gen, ()

        dll_entries = self._file_digests or tuple((p, -1, "") for p in self._dll_paths)
        if self.mode == "dummydll" and dll_entries:
            from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator  # type: ignore[import]

            target_unity_ver = str(
                unity_version or self.unity_version or DEFAULT_FALLBACK_UNITY_VERSION
            ).strip()
            dll_paths_only = tuple(entry[0] for entry in dll_entries)
            stat_stamps = _stat_stamps_for_paths(dll_paths_only)
            can_check_cache = (
                stat_stamps is not None
                and all(
                    expected_size < 0 or stamp[3] == expected_size
                    for stamp, (_p, expected_size, _sha) in zip(stat_stamps, dll_entries)
                )
            )
            cache_key = (
                "dummydll",
                self.typetree_fingerprint,
                target_unity_ver,
                id(TypeTreeGenerator),
                stat_stamps,
            )
            if can_check_cache:
                with _CACHE_LOCK:
                    cached = _GENERATOR_CACHE.get(cache_key)
                    if cached is not None:
                        _GENERATOR_CACHE.move_to_end(cache_key)
                if cached is not None and _digests_match(dll_entries):
                    return cached

            generator = TypeTreeGenerator(target_unity_ver)
            total_bytes = 0
            loaded_count = 0
            dll_warnings: list[str] = []
            for dll_path, expected_size, expected_sha in dll_entries:
                size, sha, raw_bytes = _hash_and_read_bounded_file(
                    dll_path,
                    max_file_bytes=MAX_TYPETREE_FILE_BYTES,
                    read_bytes=True,
                )
                total_bytes += size
                if total_bytes > MAX_TYPETREE_TOTAL_BYTES:
                    raise TypeTreeProviderError(
                        f"Total DummyDll byte size exceeds cap ({MAX_TYPETREE_TOTAL_BYTES} bytes)."
                    )
                if expected_size >= 0 and (size != expected_size or sha != expected_sha):
                    raise TypeTreeProviderError(
                        f"DummyDll file changed after fingerprinting: {dll_path.name}"
                    )
                if raw_bytes is None:
                    raise TypeTreeProviderError(
                        f"Failed to read DummyDll bytes: {dll_path.name}"
                    )
                try:
                    generator.load_dll(raw_bytes)
                    loaded_count += 1
                except Exception as exc:
                    if len(dll_warnings) < 10:
                        dll_warnings.append(
                            f"Failed to load DummyDll {dll_path.name}: {type(exc).__name__}: {exc}"[:300]
                        )

            if loaded_count == 0:
                if not dll_warnings:
                    dll_warnings.append("All DummyDll files failed to load into TypeTreeGenerator.")
                return None, tuple(dll_warnings)

            adapter = DummyDllTypeTreeGeneratorAdapter(
                generator,
                load_warnings=tuple(dll_warnings),
            )
            post_stamps = _stat_stamps_for_paths(dll_paths_only)
            if post_stamps is not None:
                post_key = (
                    "dummydll",
                    self.typetree_fingerprint,
                    target_unity_ver,
                    id(TypeTreeGenerator),
                    post_stamps,
                )
                with _CACHE_LOCK:
                    _cache_put(
                        _GENERATOR_CACHE,
                        post_key,
                        (adapter, tuple(dll_warnings)),
                        MAX_TYPETREE_GENERATOR_CACHE_ENTRIES,
                    )
            return adapter, tuple(dll_warnings)
        return None, ()

    def create_generator(self, unity_version: str = "") -> Any | None:
        """Return a generator implementing ``get_nodes_up(assembly, fullname)``, or None."""
        generator, _warnings = self._create_generator_with_warnings(unity_version)
        return generator

    def attach_to_environment(
        self,
        env: Any,
        *,
        unity_version: str = "",
        warnings_out: list[str] | None = None,
    ) -> Any | None:
        """Attach a generator onto a UnityPy Environment when supported and active."""
        if not self.active or env is None:
            return None
        resolved_ver = str(
            unity_version
            or resolve_env_unity_version(
                env,
                default=self.unity_version or DEFAULT_FALLBACK_UNITY_VERSION,
            )
        ).strip()
        try:
            generator, gen_warnings = self._create_generator_with_warnings(resolved_ver)
        except Exception as exc:
            if warnings_out is not None:
                msg = f"TypeTree generator initialization failed: {type(exc).__name__}: {exc}"[:300]
                if msg not in warnings_out:
                    warnings_out.append(msg)
            return None

        if warnings_out is not None:
            for warn in gen_warnings:
                if warn not in warnings_out:
                    warnings_out.append(warn)
        if generator is None:
            if warnings_out is not None and not gen_warnings:
                msg = "TypeTree generator could not be created."
                if msg not in warnings_out:
                    warnings_out.append(msg)
            return None

        try:
            setattr(env, "typetree_generator", generator)
            attached = getattr(env, "typetree_generator", None)
        except Exception as exc:
            if warnings_out is not None:
                msg = f"Failed to attach TypeTree generator to environment: {type(exc).__name__}: {exc}"[:300]
                if msg not in warnings_out:
                    warnings_out.append(msg)
            return None

        if attached is not generator:
            try:
                setattr(env, "typetree_generator", None)
            except Exception:
                pass
            if warnings_out is not None:
                msg = "UnityPy Environment did not retain attached typetree_generator."
                if msg not in warnings_out:
                    warnings_out.append(msg)
            return None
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
    scanned_entries = 0
    with os.scandir(root) as entries_it:
        for dir_entry in entries_it:
            scanned_entries += 1
            if scanned_entries > MAX_TYPETREE_SCAN_ENTRIES:
                raise TypeTreeProviderError(
                    f"TypeTree directory entry count exceeds scan cap ({MAX_TYPETREE_SCAN_ENTRIES}): {root}"
                )
            entry = Path(dir_entry.path)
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
                if dll_files:
                    raise TypeTreeProviderError(
                        f"TypeTree folder contains both .json and .dll files; provide one mode per folder: {root}"
                    )
                json_files.append(resolved_entry)
                if len(json_files) > MAX_TYPETREE_FILES:
                    raise TypeTreeProviderError(
                        f"TypeTree JSON file count exceeds cap ({MAX_TYPETREE_FILES}): {root}"
                    )
            elif suffix == ".dll":
                if json_files:
                    raise TypeTreeProviderError(
                        f"TypeTree folder contains both .json and .dll files; provide one mode per folder: {root}"
                    )
                dll_files.append(resolved_entry)
                if len(dll_files) > MAX_TYPETREE_FILES:
                    raise TypeTreeProviderError(
                        f"DummyDll file count exceeds cap ({MAX_TYPETREE_FILES}): {root}"
                    )

    if json_files:
        json_files.sort(key=lambda p: p.name.casefold())
        return "json", tuple(json_files)
    if dll_files:
        dll_files.sort(key=lambda p: p.name.casefold())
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


def preflight_typetree_path(
    typetree_path: Path | str | None,
    *,
    strict: bool = False,
) -> TypeTreeProvider:
    """Fast UI preflight using lstat(), bounded scandir, and find_spec() only.

    Performs zero file opens/reads, zero SHA-256 hashing, and zero ``import UnityPy``.
    """
    raw = str(typetree_path or "").strip()
    if not raw:
        return DISABLED_TYPETREE_PROVIDER

    try:
        root = Path(raw).expanduser()
        mode, files = _discover_provider_files(root)
        total_bytes = 0
        for file_path in files:
            if _is_reparse_or_symlink(file_path):
                raise TypeTreeProviderError(
                    f"Symlink/reparse TypeTree file is not allowed: {file_path}"
                )
            st = file_path.lstat()
            if not stat.S_ISREG(st.st_mode):
                raise TypeTreeProviderError(
                    f"TypeTree entry is not a regular file: {file_path}"
                )
            if st.st_size > MAX_TYPETREE_FILE_BYTES:
                raise TypeTreeProviderError(
                    f"TypeTree file exceeds maximum size ({MAX_TYPETREE_FILE_BYTES} bytes): {file_path.name}"
                )
            total_bytes += st.st_size
            if total_bytes > MAX_TYPETREE_TOTAL_BYTES:
                raise TypeTreeProviderError(
                    f"Total TypeTree byte size exceeds cap ({MAX_TYPETREE_TOTAL_BYTES} bytes)."
                )

        if mode == "json":
            return TypeTreeProvider(
                mode="json",
                status="ready",
                active=True,
                typetree_path=str(root),
                file_count=len(files),
            )

        try:
            has_unitypy_spec = importlib.util.find_spec("UnityPy") is not None
        except Exception:
            has_unitypy_spec = False
        try:
            has_api_spec = importlib.util.find_spec("TypeTreeGeneratorAPI") is not None
        except Exception:
            has_api_spec = False
        if not has_unitypy_spec or not has_api_spec:
            missing_label = "UnityPy" if not has_unitypy_spec else "TypeTreeGeneratorAPI"
            return TypeTreeProvider(
                mode="dummydll",
                status="unavailable_dependency",
                active=False,
                typetree_path=str(root),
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
            file_count=len(files),
        )
    except TypeTreeProviderError as exc:
        if strict:
            raise
        err_msg = str(exc)[:400]
        return TypeTreeProvider(
            mode="error",
            status="error",
            active=False,
            typetree_path=raw,
            warnings=(f"TypeTree provider error: {err_msg}",),
            error=err_msg,
        )
    except OSError as exc:
        if strict:
            raise TypeTreeProviderError(str(exc)) from exc
        err_msg = f"{type(exc).__name__}: {exc}"[:400]
        return TypeTreeProvider(
            mode="error",
            status="error",
            active=False,
            typetree_path=raw,
            warnings=(f"TypeTree provider error: {err_msg}",),
            error=err_msg,
        )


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
    resolved_unity_ver = str(
        unity_version or caps["fallback_unity_version"] or DEFAULT_FALLBACK_UNITY_VERSION
    ).strip()

    try:
        root = Path(raw).expanduser()
        mode, files = _discover_provider_files(root)
        stat_stamps = _stat_stamps_for_paths(files)
        caps_key = tuple(sorted((str(k), repr(v)) for k, v in caps.items()))
        limits_key = (
            MAX_TYPETREE_FILES,
            MAX_TYPETREE_SCAN_ENTRIES,
            MAX_TYPETREE_FILE_BYTES,
            MAX_TYPETREE_TOTAL_BYTES,
            MAX_TYPETREE_DEFINITIONS,
            MAX_TYPETREE_NODES_PER_TYPE,
            MAX_TYPETREE_TOTAL_NODES,
            MAX_TYPETREE_NODE_DEPTH,
        )
        cache_key = (mode, str(root), resolved_unity_ver, stat_stamps, caps_key, limits_key)
        if stat_stamps is not None:
            with _CACHE_LOCK:
                cached_provider = _PROVIDER_CACHE.get(cache_key)
                if cached_provider is not None:
                    _PROVIDER_CACHE.move_to_end(cache_key)
            if cached_provider is not None and _digests_match(cached_provider._file_digests):
                return cached_provider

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
                if raw_bytes is None:
                    raise TypeTreeProviderError(
                        f"Failed to read JSON TypeTree bytes: {file_path.name}"
                    )
                try:
                    decoded = raw_bytes.decode("utf-8-sig")
                    parsed = json.loads(decoded)
                except (UnicodeDecodeError, ValueError, RecursionError, MemoryError) as exc:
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
            provider = TypeTreeProvider(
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
                _file_digests=tuple(
                    (path, size, sha) for path, (_, size, sha) in zip(files, file_digests)
                ),
            )
            post_stamps = _stat_stamps_for_paths(files)
            if post_stamps is not None and post_stamps == stat_stamps:
                with _CACHE_LOCK:
                    _cache_put(
                        _PROVIDER_CACHE,
                        cache_key,
                        provider,
                        MAX_TYPETREE_PROVIDER_CACHE_ENTRIES,
                    )
            return provider

        # mode == "dummydll"
        dll_digests: list[tuple[Path, int, str]] = []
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
            dll_digests.append((file_path, size, sha))

        api_ready = bool(
            caps["unitypy_installed"]
            and caps["has_env_typetree_generator"]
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
            elif not caps["has_env_typetree_generator"]:
                missing_parts.append("UnityPy.Environment.typetree_generator")
            else:
                missing_parts.append("UnityPy.helpers.TypeTreeGenerator")
            missing_label = ", ".join(missing_parts)
            provider = TypeTreeProvider(
                mode="dummydll",
                status="unavailable_dependency",
                _file_digests=tuple(dll_digests),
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
        else:
            provider = TypeTreeProvider(
                mode="dummydll",
                status="ready",
                active=True,
                typetree_path=str(root),
                typetree_fingerprint=fp,
                unitypy_version=unitypy_ver,
                unity_version=resolved_unity_ver,
                file_count=len(files),
                _dll_paths=files,
                _file_digests=tuple(dll_digests),
            )
        post_stamps = _stat_stamps_for_paths(files)
        if post_stamps is not None and post_stamps == stat_stamps:
            with _CACHE_LOCK:
                _cache_put(
                    _PROVIDER_CACHE,
                    cache_key,
                    provider,
                    MAX_TYPETREE_PROVIDER_CACHE_ENTRIES,
                )
        return provider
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
    except (OSError, MemoryError, RecursionError) as exc:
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
    "MAX_TYPETREE_GENERATOR_CACHE_ENTRIES",
    "MAX_TYPETREE_NODES_PER_TYPE",
    "MAX_TYPETREE_NODE_DEPTH",
    "MAX_TYPETREE_PROVIDER_CACHE_ENTRIES",
    "MAX_TYPETREE_SCAN_ENTRIES",
    "MAX_TYPETREE_TOTAL_BYTES",
    "MAX_TYPETREE_TOTAL_NODES",
    "TypeTreeProvider",
    "TypeTreeProviderError",
    "clear_typetree_caches",
    "load_typetree_provider",
    "preflight_typetree_path",
    "resolve_env_unity_version",
    "resolve_typetree_fingerprint",
]
