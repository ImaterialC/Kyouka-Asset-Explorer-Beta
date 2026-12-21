"""Bounded, fail-safe structured extractors for supported Unity MonoBehaviours.

Currently supports:
- NGUI ``UIAtlas`` -> ``<AtlasName>.atlas.json`` (Schema v1)
- ``Elements.SubtitleData`` -> ``<m_Name>.subtitle.json`` (Schema v1)

This module is intentionally decoupled from ``BundleType`` and ``BundleFile`` so
missing, stripped, or unreadable TypeTrees never fail raw downloads or standard
``Texture2D`` / ``TextAsset`` extraction.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Pattern

from .bundle_content_index import BundleContentProfile
from .raw_cleanup import note_output, veto_cleanup
from .config import RuntimeSettings
from .derivative_layout import (
    DerivativeClaimRequest,
    DerivativeLayoutSession,
    _prepare_claim_parts,
    enforce_windows_path_ceiling,
    resolve_and_claim_derivative_path,
    sanitize_bundle_stem,
)
from .path_safety import resolve_output_path, validate_output_path_component
from .translation_export import contains_japanese_text
from .unity_text import (
    has_game_specific_typetree,
    read_monobehaviour_header_safe,
    read_monobehaviour_typetree_checked,
    read_monoscript_metadata,
)

UIATLAS_SCHEMA_VERSION = 1
SUBTITLE_SCHEMA_VERSION = 1
CONSTTEXT_SCHEMA_VERSION = 1
UITEXT_SCHEMA_VERSION = 1
LIPSYNCOTHERS_SCHEMA_VERSION = 1

MAX_ATLAS_SPRITES = 8192
MAX_SUBTITLE_RECORDS = 10000
MAX_CONSTTEXT_RECORDS = 100_000
MAX_UITEXT_RECORDS = 100_000
MAX_UITEXT_BUNDLE_RECORDS = MAX_UITEXT_RECORDS
MAX_UITEXT_BUNDLE_TEXT_BYTES = 64 * 1024 * 1024
MAX_UITEXT_HIERARCHY_DEPTH = 64
MAX_ATLAS_STRING_LENGTH = 512
MAX_SUBTITLE_TEXT_LENGTH = 20000
MAX_CONSTTEXT_TEXT_LENGTH = 65_536
MAX_UITEXT_TEXT_LENGTH = 65_536
MAX_LIPSYNCOTHERS_RECORDS = 10_000
MAX_LIPSYNCOTHERS_TEXT_LENGTH = 65_536
MAX_LIPSYNCOTHERS_TOTAL_TEXT_BYTES = 16 * 1024 * 1024
MAX_LIPSYNCOTHERS_FACE_ITEMS = 256
MAX_WARNING_LENGTH = 300

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_CONTAINER_PREFIX_RE = re.compile(
    r"^/?assets/_elementsresources/resources", flags=re.IGNORECASE
)

_UIATLAS_PROFILES = frozenset(
    {
        BundleContentProfile.ALL.value,
        BundleContentProfile.IMAGES_ONLY.value,
    }
)
_SUBTITLE_PROFILES = frozenset(
    {
        BundleContentProfile.ALL.value,
        BundleContentProfile.TEXT_AND_STORY.value,
        BundleContentProfile.STORY_ONLY.value,
        BundleContentProfile.TEXT_ONLY.value,
    }
)
_CONSTTEXT_PROFILES = frozenset(
    {
        BundleContentProfile.ALL.value,
        BundleContentProfile.TEXT_AND_STORY.value,
        BundleContentProfile.TEXT_ONLY.value,
    }
)
_UITEXT_PROFILES = _CONSTTEXT_PROFILES
_LIPSYNCOTHERS_PROFILES = _CONSTTEXT_PROFILES

_UI_TEXT_NGUI_NAMES = frozenset({"UILabel", "CustomUILabel", "UIInput"})
_UI_TEXT_TMPRO_NAMES = frozenset({"TextMeshPro", "TextMeshProUGUI", "TMP_Text", "TMP_InputField"})
_UI_TEXT_UNITY_UI_NAMES = frozenset({"Text", "InputField", "Dropdown"})

_UI_TEXT_FIELD_CANDIDATES: dict[str, tuple[str, ...]] = {
    "UILabel": ("mText", "m_Text", "text"),
    "CustomUILabel": ("mText", "m_Text", "text"),
    "UIInput": (
        "mValue",
        "m_Value",
        "value",
        "mDefaultText",
        "m_DefaultText",
        "defaultText",
        "mText",
        "m_Text",
        "text",
    ),
    "TextMeshPro": ("m_text", "m_Text", "text"),
    "TextMeshProUGUI": ("m_text", "m_Text", "text"),
    "TMP_Text": ("m_text", "m_Text", "text"),
    "TMP_InputField": ("m_Text", "m_text", "text"),
    "UnityEngine.UI.Text": ("m_Text", "text"),
    "UnityEngine.UI.InputField": ("m_Text", "text"),
}


@dataclass(frozen=True)
class UiComponentTextResult:
    """Pure read-only extraction result for one supported UI text component."""

    fields: tuple[tuple[str, str], ...]
    oversized_text_count: int
    truncated: bool
    truncation_reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class HierarchyResolution:
    """Cycle-safe, SerializedFile-scoped GameObject/Transform hierarchy path."""

    path: str
    root_name: str
    root_key: tuple[str, int] | None
    gameobject_path_id: int | None
    container: str | None
    cycle_detected: bool = False
    depth_truncated: bool = False


@dataclass(frozen=True)
class _GameObjectHierarchyNode:
    name: str
    container: str | None
    transform_key: tuple[str, int] | None


@dataclass(frozen=True)
class _TransformHierarchyNode:
    gameobject_key: tuple[str, int] | None
    father_key: tuple[str, int] | None


@dataclass(frozen=True)
class ConstTextExtractionResult:
    """Pure read-only extraction result for Elements.ConstTextScriptableObject."""

    records: tuple[dict[str, Any], ...]
    record_count: int
    japanese_record_count: int
    invalid_row_count: int
    missing_field_row_count: int
    duplicate_text_id_count: int
    oversized_text_count: int
    truncated: bool
    truncation_reasons: tuple[str, ...]
    valid_shape: bool


@dataclass(frozen=True)
class SubtitleExtractionResult:
    """Pure read-only extraction result for Elements.SubtitleData."""

    records: tuple[dict[str, Any], ...]
    record_count: int
    invalid_row_count: int
    clipped_text_count: int
    skipped_bounds: bool
    truncated: bool
    status: str


@dataclass(frozen=True)
class LipSyncOthersExtractionResult:
    """Pure read-only extraction result for Elements.LipSyncOthersData."""

    records: tuple[dict[str, Any], ...]
    record_count: int
    japanese_record_count: int
    disabled_record_count: int
    empty_lines_count: int
    invalid_row_count: int
    oversized_text_count: int
    truncated: bool
    truncation_reasons: tuple[str, ...]
    valid_shape: bool


@dataclass(frozen=True)
class _TextureInfo:
    path_id: int
    sf_name: str
    name: str
    width: int | None
    height: int | None
    container: str | None


@dataclass(frozen=True)
class _LinkedObjectMeta:
    name: str
    container: str | None
    main_tex_key: tuple[str, int] | None = None


@dataclass(frozen=True)
class _PendingMonoBehaviourOutput:
    out_filename: str
    container_for_path: str | None
    source_identity: str
    sf_or_idx: str
    payload: dict[str, Any]


def _path_key(path: Path) -> str:
    try:
        return path.resolve().as_posix().casefold()
    except OSError:
        return os.path.abspath(os.fspath(path)).replace("\\", "/").casefold()


def _emit_log(
    on_log: Callable[[str, str], None] | None,
    level: str,
    message: str,
) -> None:
    bounded = str(message)
    if level == "warn":
        bounded = bounded[:MAX_WARNING_LENGTH]
    if on_log is not None:
        on_log(level, bounded)
    elif level == "warn":
        print(f"[WARN] {bounded}")
    else:
        print(bounded)


def _sanitize_filename(name: str) -> str:
    cleaned = _INVALID_FILENAME_CHARS.sub("_", str(name or "")).strip(" .")
    return cleaned or "unnamed_asset"


def _bounded_str(value: Any, max_len: int = MAX_ATLAS_STRING_LENGTH) -> str:
    if value is None:
        return ""
    return str(value)[:max_len]


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        if isinstance(value, bool):
            return default
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if isinstance(value, bool):
            return default
        parsed = float(value)
        if not math.isfinite(parsed):
            return default
        return parsed
    except (TypeError, ValueError, OverflowError):
        return default


def _mapping_or_attr(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _object_sf_name(obj: Any) -> str:
    sf = getattr(obj, "assets_file", None)
    if sf is None:
        return ""
    return str(getattr(sf, "name", "") or "").strip()


def _object_path_id(obj: Any) -> int:
    return _safe_int(getattr(obj, "path_id", 0), 0)


def _object_container(obj: Any) -> str | None:
    try:
        raw = getattr(obj, "container", None)
        if raw is None:
            return None
        text = str(raw).strip()
        return text or None
    except Exception:
        return None


def _pptr_key(pptr: Any, default_sf_name: str = "") -> tuple[str, int] | None:
    if pptr is None:
        return None
    file_id = _safe_int(
        _mapping_or_attr(pptr, "m_FileID", _mapping_or_attr(pptr, "file_id", 0)),
        -1,
    )
    path_id = _safe_int(
        _mapping_or_attr(pptr, "m_PathID", _mapping_or_attr(pptr, "path_id", 0)),
        0,
    )
    if file_id != 0 or path_id == 0:
        return None
    return (default_sf_name, path_id)


def _read_typetree_safe(obj: Any) -> dict[str, Any]:
    read_tree = getattr(obj, "read_typetree", None)
    if callable(read_tree):
        tree = read_tree()
    else:
        parse_tree = getattr(obj, "parse_as_dict", None)
        if not callable(parse_tree):
            raise RuntimeError("UnityPy object exposes no TypeTree reader.")
        tree = parse_tree()
    if not isinstance(tree, Mapping):
        raise TypeError("MonoBehaviour TypeTree did not return a mapping.")
    return dict(tree)


def _read_texture_info(obj: Any) -> _TextureInfo | None:
    try:
        data = obj.read()
    except Exception:
        return None
    raw_name = _mapping_or_attr(data, "m_Name", None)
    name = _bounded_str(raw_name, MAX_ATLAS_STRING_LENGTH).strip()
    raw_w = _mapping_or_attr(data, "m_Width", None)
    raw_h = _mapping_or_attr(data, "m_Height", None)
    width = _safe_int(raw_w, 0) if raw_w is not None else None
    height = _safe_int(raw_h, 0) if raw_h is not None else None
    if (width is None or height is None) and hasattr(data, "image"):
        try:
            img = getattr(data, "image", None)
            size = getattr(img, "size", None)
            if isinstance(size, Sequence) and len(size) == 2:
                width = _safe_int(size[0], 0)
                height = _safe_int(size[1], 0)
        except Exception:
            pass
    if width is not None and width <= 0:
        width = None
    if height is not None and height <= 0:
        height = None
    return _TextureInfo(
        path_id=_object_path_id(obj),
        sf_name=_object_sf_name(obj),
        name=name,
        width=width,
        height=height,
        container=_object_container(obj),
    )


def _read_linked_material_meta(
    raw_objects: dict[tuple[str, int], Any],
    pptr_key: tuple[str, int] | None,
    cache: dict[tuple[str, int], _LinkedObjectMeta | None],
) -> _LinkedObjectMeta | None:
    if pptr_key is None:
        return None
    if pptr_key in cache:
        return cache[pptr_key]
    mat_obj = raw_objects.get(pptr_key) or raw_objects.get(("", pptr_key[1]))
    if mat_obj is None:
        cache[pptr_key] = None
        return None
    sf_name = _object_sf_name(mat_obj)
    container = _object_container(mat_obj)
    name = ""
    main_tex_key: tuple[str, int] | None = None
    try:
        tree = _read_typetree_safe(mat_obj)
        name = _bounded_str(tree.get("m_Name", ""), MAX_ATLAS_STRING_LENGTH).strip()
        saved_props = tree.get("m_SavedProperties")
        if isinstance(saved_props, Mapping):
            tex_envs = saved_props.get("m_TexEnvs")
            if isinstance(tex_envs, Sequence):
                for entry in tex_envs:
                    if isinstance(entry, Sequence) and len(entry) == 2:
                        prop_name, prop_val = entry
                    elif isinstance(entry, Mapping):
                        prop_name = entry.get("first") or entry.get("key")
                        prop_val = entry.get("second") or entry.get("value")
                    else:
                        continue
                    if str(prop_name or "") == "_MainTex" and isinstance(prop_val, Mapping):
                        main_tex_key = _pptr_key(prop_val.get("m_Texture"), sf_name)
                        if main_tex_key is not None:
                            break
    except Exception:
        try:
            data = mat_obj.read()
            name = _bounded_str(_mapping_or_attr(data, "m_Name", ""), MAX_ATLAS_STRING_LENGTH).strip()
        except Exception:
            pass
    meta = _LinkedObjectMeta(name=name, container=container, main_tex_key=main_tex_key)
    cache[pptr_key] = meta
    return meta


def _read_linked_gameobject_meta(
    raw_objects: dict[tuple[str, int], Any],
    pptr_key: tuple[str, int] | None,
    cache: dict[tuple[str, int], _LinkedObjectMeta | None],
) -> _LinkedObjectMeta | None:
    if pptr_key is None:
        return None
    if pptr_key in cache:
        return cache[pptr_key]
    go_obj = raw_objects.get(pptr_key) or raw_objects.get(("", pptr_key[1]))
    if go_obj is None:
        cache[pptr_key] = None
        return None
    container = _object_container(go_obj)
    name = ""
    try:
        data = go_obj.read()
        name = _bounded_str(_mapping_or_attr(data, "m_Name", ""), MAX_ATLAS_STRING_LENGTH).strip()
    except Exception:
        pass
    meta = _LinkedObjectMeta(name=name, container=container)
    cache[pptr_key] = meta
    return meta


def _split_compound_ext(filename: str) -> tuple[str, str]:
    lower = filename.casefold()
    for compound in (
        ".atlas.json",
        ".subtitle.json",
        ".consttext.json",
        ".uitext.json",
        ".lipsync.json",
    ):
        if lower.endswith(compound):
            return filename[: -len(compound)], filename[len(filename) - len(compound) :]
    idx = filename.rfind(".")
    if idx > 0:
        return filename[:idx], filename[idx:]
    return filename, ""


def _monobehaviour_rel_location(
    *,
    base_dir: Path,
    bundle_path: Path,
    bundle_name: str,
    container: str | None,
    filename: str,
    settings: RuntimeSettings | None,
) -> tuple[Path, Path, str, bool]:
    flatten = bool(getattr(settings, "flatten_extracted_output", False)) if settings is not None else False
    prefix = bool(getattr(settings, "prefix_extracted_filenames", False)) if settings is not None else False
    out_name = f"{sanitize_bundle_stem(bundle_name)}__{filename}" if prefix else filename

    if flatten:
        root_dir = base_dir
        rel_dir = Path(".")
    elif container:
        str_path = _CONTAINER_PREFIX_RE.sub("a", container).lstrip("/")
        rel_dir = Path(str_path).parent
        root_dir = base_dir
    else:
        parent_dir = bundle_path.parent.parent
        try:
            rel_dir = parent_dir.resolve().relative_to(base_dir.resolve())
            root_dir = base_dir
        except (OSError, ValueError):
            rel_dir = Path(".")
            root_dir = base_dir

    return root_dir, rel_dir, out_name, (flatten or prefix)


def _resolve_monobehaviour_target_path(
    *,
    base_dir: Path,
    bundle_path: Path,
    bundle_name: str,
    bundle_raw_path: str,
    container: str | None,
    filename: str,
    source_identity: str,
    settings: RuntimeSettings | None,
    layout_session: DerivativeLayoutSession | None,
    persist_claim: bool = True,
) -> Path:
    root_dir, rel_dir, out_name, use_registry = _monobehaviour_rel_location(
        base_dir=base_dir,
        bundle_path=bundle_path,
        bundle_name=bundle_name,
        container=container,
        filename=filename,
        settings=settings,
    )

    if not use_registry:
        rel_target = rel_dir / out_name if rel_dir != Path(".") else Path(out_name)
        candidate = resolve_output_path(root_dir, rel_target)
        safe_name = enforce_windows_path_ceiling(
            candidate.parent,
            candidate.name,
            source_identity=source_identity,
        )
        if safe_name != candidate.name:
            rel_target = rel_dir / safe_name if rel_dir != Path(".") else Path(safe_name)
            candidate = resolve_output_path(root_dir, rel_target)
        validate_output_path_component(candidate.name)
        return candidate

    return resolve_and_claim_derivative_path(
        root_dir,
        rel_dir,
        out_name,
        source_identity=source_identity,
        use_layout_registry=True,
        persist_claim=persist_claim,
        session=layout_session,
    )


def _write_json_atomic(target_path: Path, payload: dict[str, Any]) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_name(
        f".{target_path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    )
    try:
        with tmp_path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
        os.replace(tmp_path, target_path)
    finally:
        tmp_path.unlink(missing_ok=True)


def _is_uiatlas_enabled(
    settings: RuntimeSettings | None,
    content_profile: str,
) -> bool:
    if content_profile not in _UIATLAS_PROFILES:
        return False
    if settings is None:
        return True
    return bool(
        settings.enable_convert and (settings.convert_images or settings.convert_text)
    )


def _is_subtitle_enabled(
    settings: RuntimeSettings | None,
    content_profile: str,
) -> bool:
    if content_profile not in _SUBTITLE_PROFILES:
        return False
    if settings is None:
        return True
    return bool(
        settings.enable_convert and (settings.convert_storydata or settings.convert_text)
    )


def _is_consttext_enabled(
    settings: RuntimeSettings | None,
    content_profile: str,
) -> bool:
    if content_profile not in _CONSTTEXT_PROFILES:
        return False
    if settings is None:
        return True
    return bool(settings.enable_convert and settings.convert_text)


def _is_uitext_enabled(
    settings: RuntimeSettings | None,
    content_profile: str,
) -> bool:
    if content_profile not in _UITEXT_PROFILES:
        return False
    if settings is None:
        return True
    return bool(settings.enable_convert and settings.convert_text)


def _is_lipsyncothers_enabled(
    settings: RuntimeSettings | None,
    content_profile: str,
) -> bool:
    if content_profile not in _LIPSYNCOTHERS_PROFILES:
        return False
    if settings is None:
        return True
    return bool(settings.enable_convert and settings.convert_text)


def classify_ui_text_component(
    script_name: str,
    script_namespace: str = "",
) -> str | None:
    """Return canonical UI text component name or None for non-UI/unknown scripts."""
    name = str(script_name or "").strip()
    ns = str(script_namespace or "").strip()
    if not name:
        return None
    if ns == "UnityEngine.UI" and name in _UI_TEXT_UNITY_UI_NAMES:
        return f"UnityEngine.UI.{name}"
    if name in _UI_TEXT_TMPRO_NAMES and ns in {"", "TMPro"}:
        return name
    if name in _UI_TEXT_NGUI_NAMES and ns in {"", "Elements", "NGUI"}:
        return name
    return None


def extract_ui_component_texts(
    component_type: str,
    tree: Mapping[str, Any],
    *,
    max_text_length: int = MAX_UITEXT_TEXT_LENGTH,
) -> UiComponentTextResult:
    """Pure read-only extraction of text fields from an explicitly supported UI component."""
    text_limit = max(1, int(max_text_length))
    extracted: list[tuple[str, str]] = []
    oversized = 0
    reasons: set[str] = set()

    def _record(field_path: str, raw_val: Any) -> bool:
        nonlocal oversized
        if not isinstance(raw_val, str) or not raw_val:
            return True
        if len(raw_val) > text_limit:
            oversized += 1
            reasons.add("max_uitext_length")
            return True
        if len(extracted) >= MAX_UITEXT_RECORDS:
            reasons.add("max_uitext_records")
            return False
        extracted.append((field_path, raw_val))
        return True

    if component_type == "UnityEngine.UI.Dropdown":
        options_root = tree.get("m_Options")
        option_list: Any = None
        prefix = "m_Options.m_Options"
        if isinstance(options_root, Mapping):
            option_list = options_root.get("m_Options")
            if option_list is None:
                option_list = options_root.get("options")
                prefix = "m_Options.options"
        elif isinstance(options_root, Sequence) and not isinstance(
            options_root, (str, bytes, bytearray, memoryview)
        ):
            option_list = options_root
            prefix = "m_Options"
        if isinstance(option_list, Sequence) and not isinstance(
            option_list, (str, bytes, bytearray, memoryview)
        ):
            for idx, item in enumerate(option_list):
                if len(extracted) >= MAX_UITEXT_RECORDS:
                    reasons.add("max_uitext_records")
                    break
                if not isinstance(item, Mapping):
                    continue
                if "m_Text" in item:
                    if not _record(f"{prefix}[{idx}].m_Text", item.get("m_Text")):
                        break
                elif "text" in item:
                    if not _record(f"{prefix}[{idx}].text", item.get("text")):
                        break
    else:
        for field_name in _UI_TEXT_FIELD_CANDIDATES.get(component_type, ()):
            if field_name in tree:
                if not _record(field_name, tree.get(field_name)):
                    break

    return UiComponentTextResult(
        fields=tuple(extracted),
        oversized_text_count=oversized,
        truncated=bool(reasons),
        truncation_reasons=tuple(sorted(reasons)),
    )


def _sf_pptr_key(pptr: Any, sf_name: str) -> tuple[str, int] | None:
    """Resolve a same-SerializedFile PPtr strictly within ``sf_name``."""
    if pptr is None:
        return None
    file_id = _safe_int(
        _mapping_or_attr(pptr, "m_FileID", _mapping_or_attr(pptr, "file_id", 0)),
        -1,
    )
    path_id = _safe_int(
        _mapping_or_attr(pptr, "m_PathID", _mapping_or_attr(pptr, "path_id", 0)),
        0,
    )
    if file_id != 0 or path_id == 0:
        return None
    return (sf_name, path_id)


def _sanitize_hierarchy_segment(name: str, path_id: int) -> str:
    cleaned = str(name or "").replace("/", "_").replace("\x00", "").strip()
    return cleaned or f"GameObject_{path_id}"


class UnityHierarchyResolver:
    """Lazy, cycle-safe, SerializedFile-scoped GameObject/Transform hierarchy resolver."""

    def __init__(self, objects: Sequence[Any] | None = None) -> None:
        self._gameobjects: dict[tuple[str, int], Any] = {}
        self._transforms: dict[tuple[str, int], Any] = {}
        self._go_cache: dict[tuple[str, int], _GameObjectHierarchyNode | None] = {}
        self._tf_cache: dict[tuple[str, int], _TransformHierarchyNode | None] = {}
        self._tf_by_go: dict[tuple[str, int], tuple[str, int]] = {}
        self._tf_index_built = False
        if objects is not None:
            for obj in objects:
                self.register_object(obj)

    def register_object(self, obj: Any) -> None:
        obj_type = str(getattr(getattr(obj, "type", None), "name", "") or "")
        if obj_type not in {"GameObject", "Transform", "RectTransform"}:
            return
        sf_name = _object_sf_name(obj)
        path_id = _object_path_id(obj)
        if not path_id:
            return
        key = (sf_name, path_id)
        if obj_type == "GameObject":
            self._gameobjects[key] = obj
        else:
            self._transforms[key] = obj

    def clear(self) -> None:
        """Release cached UnityPy object references and index maps."""
        self._gameobjects.clear()
        self._transforms.clear()
        self._go_cache.clear()
        self._tf_cache.clear()
        self._tf_by_go.clear()
        self._tf_index_built = False

    def _read_transform(self, tf_key: tuple[str, int]) -> _TransformHierarchyNode | None:
        if tf_key in self._tf_cache:
            return self._tf_cache[tf_key]
        tf_obj = self._transforms.get(tf_key)
        if tf_obj is None:
            self._tf_cache[tf_key] = None
            return None
        sf_name = tf_key[0]
        go_key: tuple[str, int] | None = None
        father_key: tuple[str, int] | None = None
        try:
            data = tf_obj.read()
            go_key = _sf_pptr_key(_mapping_or_attr(data, "m_GameObject", None), sf_name)
            father_key = _sf_pptr_key(_mapping_or_attr(data, "m_Father", None), sf_name)
        except Exception:
            self._tf_cache[tf_key] = None
            return None
        node = _TransformHierarchyNode(gameobject_key=go_key, father_key=father_key)
        self._tf_cache[tf_key] = node
        if go_key is not None and go_key not in self._tf_by_go:
            self._tf_by_go[go_key] = tf_key
        return node

    def _ensure_transform_index(self) -> None:
        if self._tf_index_built:
            return
        self._tf_index_built = True
        for tf_key in self._transforms:
            self._read_transform(tf_key)

    def _read_gameobject(self, go_key: tuple[str, int]) -> _GameObjectHierarchyNode | None:
        if go_key in self._go_cache:
            return self._go_cache[go_key]
        go_obj = self._gameobjects.get(go_key)
        if go_obj is None:
            self._go_cache[go_key] = None
            return None
        sf_name = go_key[0]
        container = _object_container(go_obj)
        name = ""
        tf_key: tuple[str, int] | None = None
        try:
            data = go_obj.read()
            name = _bounded_str(_mapping_or_attr(data, "m_Name", ""), MAX_ATLAS_STRING_LENGTH).strip()
            tf_pptr = _mapping_or_attr(data, "m_Transform", None)
            if tf_pptr is not None:
                candidate = _sf_pptr_key(tf_pptr, sf_name)
                if candidate is not None and candidate in self._transforms:
                    tf_key = candidate
            if tf_key is None:
                comps = _mapping_or_attr(data, "m_Component", None)
                if isinstance(comps, Sequence) and not isinstance(comps, (str, bytes, bytearray, memoryview)):
                    for entry in comps:
                        comp_pptr = None
                        if isinstance(entry, Sequence) and len(entry) == 2:
                            comp_pptr = entry[1]
                        elif isinstance(entry, Mapping):
                            comp_pptr = entry.get("component")
                        else:
                            comp_pptr = getattr(entry, "component", entry)
                        candidate = _sf_pptr_key(comp_pptr, sf_name)
                        if candidate is not None and candidate in self._transforms:
                            tf_key = candidate
                            break
        except Exception:
            pass
        if tf_key is None:
            self._ensure_transform_index()
            tf_key = self._tf_by_go.get(go_key)
        node = _GameObjectHierarchyNode(name=name, container=container, transform_key=tf_key)
        self._go_cache[go_key] = node
        return node

    def resolve_component_hierarchy(
        self,
        sf_name: str,
        component_data: Any,
        *,
        max_depth: int = MAX_UITEXT_HIERARCHY_DEPTH,
    ) -> HierarchyResolution:
        go_pptr = _mapping_or_attr(component_data, "m_GameObject", None)
        go_key = _sf_pptr_key(go_pptr, sf_name)
        if go_key is None:
            return HierarchyResolution(
                path="",
                root_name="",
                root_key=None,
                gameobject_path_id=None,
                container=None,
                cycle_detected=False,
                depth_truncated=False,
            )

        depth_cap = max(1, int(max_depth))
        visited_go: set[tuple[str, int]] = set()
        visited_tf: set[tuple[str, int]] = set()
        segments: list[str] = []
        current_go: tuple[str, int] | None = go_key
        root_key: tuple[str, int] = go_key
        root_container: str | None = None
        cycle_detected = False
        depth_truncated = False

        while current_go is not None:
            if current_go in visited_go:
                cycle_detected = True
                break
            visited_go.add(current_go)
            go_node = self._read_gameobject(current_go)
            if go_node is None:
                if not segments:
                    segments.append(f"GameObject_{current_go[1]}")
                    root_key = current_go
                break
            if len(segments) >= depth_cap:
                depth_truncated = True
                break
            root_key = current_go
            if go_node.container:
                root_container = go_node.container
            segments.append(_sanitize_hierarchy_segment(go_node.name, current_go[1]))

            tf_key = go_node.transform_key
            if tf_key is None:
                break
            if tf_key in visited_tf:
                cycle_detected = True
                break
            visited_tf.add(tf_key)
            tf_node = self._read_transform(tf_key)
            if tf_node is None or tf_node.father_key is None:
                break
            father_tf_key = tf_node.father_key
            if father_tf_key in visited_tf:
                cycle_detected = True
                break
            father_tf_node = self._read_transform(father_tf_key)
            if father_tf_node is None or father_tf_node.gameobject_key is None:
                break
            if father_tf_node.gameobject_key in visited_go:
                cycle_detected = True
                break
            current_go = father_tf_node.gameobject_key

        segments.reverse()
        full_path = "/".join(segments)
        root_name = segments[0] if segments else ""
        return HierarchyResolution(
            path=full_path,
            root_name=root_name,
            root_key=root_key,
            gameobject_path_id=go_key[1],
            container=root_container,
            cycle_detected=cycle_detected,
            depth_truncated=depth_truncated,
        )


def _matches_consttext_data_array(data_array: Any) -> bool:
    if not isinstance(data_array, Sequence) or isinstance(
        data_array, (str, bytes, bytearray, memoryview)
    ):
        return False
    if not data_array:
        return True
    for item in data_array:
        if isinstance(item, Mapping) and "TextId" in item and "TextString" in item:
            return True
    return False


def extract_consttext_records(
    tree: Mapping[str, Any],
    *,
    max_records: int = MAX_CONSTTEXT_RECORDS,
    max_text_length: int = MAX_CONSTTEXT_TEXT_LENGTH,
) -> ConstTextExtractionResult:
    """Pure read-only extraction of Elements.ConstTextScriptableObject.dataArray.

    Performs no file I/O, logging, or cleanup-veto side effects. Preserves exact
    row order and TextId, counts malformed/missing/duplicate rows, and reports
    truncation explicitly without silently slicing overlong strings.
    """
    data_array = tree.get("dataArray")
    if not isinstance(data_array, Sequence) or isinstance(
        data_array, (str, bytes, bytearray, memoryview)
    ):
        return ConstTextExtractionResult(
            records=(),
            record_count=0,
            japanese_record_count=0,
            invalid_row_count=0,
            missing_field_row_count=0,
            duplicate_text_id_count=0,
            oversized_text_count=0,
            truncated=False,
            truncation_reasons=(),
            valid_shape=False,
        )

    record_limit = max(1, int(max_records))
    text_limit = max(1, int(max_text_length))
    records: list[dict[str, Any]] = []
    seen_text_ids: set[int] = set()
    japanese_count = 0
    invalid_row_count = 0
    missing_field_row_count = 0
    duplicate_text_id_count = 0
    oversized_text_count = 0
    reasons: set[str] = set()
    saw_valid_mapping = len(data_array) == 0

    for idx, item in enumerate(data_array):
        if len(records) >= record_limit:
            reasons.add("max_records")
            break
        if not isinstance(item, Mapping):
            invalid_row_count += 1
            continue
        if "TextId" not in item or "TextString" not in item:
            invalid_row_count += 1
            missing_field_row_count += 1
            continue
        raw_id = item.get("TextId")
        raw_text = item.get("TextString")
        if isinstance(raw_id, bool) or raw_id is None:
            invalid_row_count += 1
            missing_field_row_count += 1
            continue
        try:
            text_id = int(raw_id)
        except (TypeError, ValueError, OverflowError):
            invalid_row_count += 1
            missing_field_row_count += 1
            continue
        if raw_text is None or not isinstance(raw_text, str):
            invalid_row_count += 1
            missing_field_row_count += 1
            continue

        saw_valid_mapping = True
        if text_id in seen_text_ids:
            duplicate_text_id_count += 1
        else:
            seen_text_ids.add(text_id)

        if len(raw_text) > text_limit:
            oversized_text_count += 1
            reasons.add("max_text_length")
            continue

        if contains_japanese_text(raw_text):
            japanese_count += 1

        records.append(
            {
                "index": idx,
                "text_id": text_id,
                "text": raw_text,
            }
        )

    return ConstTextExtractionResult(
        records=tuple(records),
        record_count=len(records),
        japanese_record_count=japanese_count,
        invalid_row_count=invalid_row_count,
        missing_field_row_count=missing_field_row_count,
        duplicate_text_id_count=duplicate_text_id_count,
        oversized_text_count=oversized_text_count,
        truncated=bool(reasons),
        truncation_reasons=tuple(sorted(reasons)),
        valid_shape=saw_valid_mapping,
    )


def extract_lipsyncothers_records(
    tree: Mapping[str, Any],
    *,
    max_records: int = MAX_LIPSYNCOTHERS_RECORDS,
    max_text_length: int = MAX_LIPSYNCOTHERS_TEXT_LENGTH,
    max_total_text_bytes: int = MAX_LIPSYNCOTHERS_TOTAL_TEXT_BYTES,
    max_face_items: int = MAX_LIPSYNCOTHERS_FACE_ITEMS,
) -> LipSyncOthersExtractionResult:
    """Pure read-only extraction of Elements.LipSyncOthersData.recordList.

    Performs no file I/O, logging, or cleanup-veto side effects. Preserves exact
    serialized order, verbatim ``lines`` text (including literal ``\\n``, CR/LF,
    empty strings, duplicates, and disabled records), and observed sibling types.
    """
    record_list = tree.get("recordList")
    if not isinstance(record_list, Sequence) or isinstance(
        record_list, (str, bytes, bytearray, memoryview)
    ):
        return LipSyncOthersExtractionResult(
            records=(),
            record_count=0,
            japanese_record_count=0,
            disabled_record_count=0,
            empty_lines_count=0,
            invalid_row_count=0,
            oversized_text_count=0,
            truncated=False,
            truncation_reasons=(),
            valid_shape=False,
        )

    record_limit = max(1, int(max_records))
    text_limit = max(1, int(max_text_length))
    total_bytes_limit = max(1, int(max_total_text_bytes))
    face_limit = max(1, int(max_face_items))

    records: list[dict[str, Any]] = []
    japanese_count = 0
    disabled_count = 0
    empty_lines_count = 0
    invalid_row_count = 0
    oversized_text_count = 0
    total_text_bytes = 0
    reasons: set[str] = set()
    saw_valid_mapping = len(record_list) == 0

    for idx, item in enumerate(record_list):
        if len(records) >= record_limit:
            reasons.add("max_records")
            break
        if not isinstance(item, Mapping) or "lines" not in item:
            invalid_row_count += 1
            continue
        raw_lines = item.get("lines")
        if not isinstance(raw_lines, str):
            invalid_row_count += 1
            continue

        saw_valid_mapping = True
        if len(raw_lines) > text_limit:
            oversized_text_count += 1
            reasons.add("max_text_length")
            continue

        line_bytes = len(raw_lines.encode("utf-8", errors="replace"))
        if total_text_bytes + line_bytes > total_bytes_limit:
            oversized_text_count += 1
            reasons.add("max_total_text_bytes")
            break
        total_text_bytes += line_bytes

        if contains_japanese_text(raw_lines):
            japanese_count += 1
        if raw_lines == "":
            empty_lines_count += 1

        raw_vid = item.get("voice_id") if "voice_id" in item else None
        if raw_vid is None:
            voice_id: str | int | None = None
        elif isinstance(raw_vid, str):
            voice_id = raw_vid
        elif isinstance(raw_vid, int) and not isinstance(raw_vid, bool):
            voice_id = raw_vid
        else:
            voice_id = _bounded_str(raw_vid, MAX_ATLAS_STRING_LENGTH)

        raw_time = item.get("time") if "time" in item else None
        if raw_time is None:
            time_val: str | int | float | None = None
        elif isinstance(raw_time, str):
            time_val = raw_time
        elif (
            isinstance(raw_time, (int, float))
            and not isinstance(raw_time, bool)
            and math.isfinite(float(raw_time))
        ):
            time_val = raw_time
        else:
            time_val = _bounded_str(raw_time, MAX_ATLAS_STRING_LENGTH)

        raw_enable = item.get("is_enable") if "is_enable" in item else None
        if raw_enable is None:
            is_enable_val: int | bool | None = None
        elif isinstance(raw_enable, bool):
            is_enable_val = raw_enable
        elif isinstance(raw_enable, int):
            is_enable_val = raw_enable
        else:
            is_enable_val = None

        if is_enable_val is False or is_enable_val == 0:
            disabled_count += 1

        raw_face = item.get("face") if "face" in item else None
        if raw_face is None:
            face_val: list[dict[str, Any]] | None = None
        elif isinstance(raw_face, Sequence) and not isinstance(
            raw_face, (str, bytes, bytearray, memoryview)
        ):
            if len(raw_face) > face_limit:
                reasons.add("max_face_items")
            face_entries: list[dict[str, Any]] = []
            for face_item in raw_face[:face_limit]:
                if not isinstance(face_item, Mapping):
                    continue
                entry: dict[str, Any] = {}
                if "Time" in face_item:
                    raw_t = face_item.get("Time")
                    if (
                        isinstance(raw_t, (int, float))
                        and not isinstance(raw_t, bool)
                        and math.isfinite(float(raw_t))
                    ):
                        entry["Time"] = float(raw_t)
                    else:
                        entry["Time"] = None
                if "Skin" in face_item:
                    raw_s = face_item.get("Skin")
                    entry["Skin"] = (
                        None
                        if raw_s is None
                        else _bounded_str(raw_s, MAX_ATLAS_STRING_LENGTH)
                    )
                face_entries.append(entry)
            face_val = face_entries
        else:
            face_val = None

        records.append(
            {
                "index": idx,
                "voice_id": voice_id,
                "lines": raw_lines,
                "time": time_val,
                "is_enable": is_enable_val,
                "face": face_val,
            }
        )

    return LipSyncOthersExtractionResult(
        records=tuple(records),
        record_count=len(records),
        japanese_record_count=japanese_count,
        disabled_record_count=disabled_count,
        empty_lines_count=empty_lines_count,
        invalid_row_count=invalid_row_count,
        oversized_text_count=oversized_text_count,
        truncated=bool(reasons),
        truncation_reasons=tuple(sorted(reasons)),
        valid_shape=saw_valid_mapping,
    )


def extract_subtitle_records(
    tree: Mapping[str, Any],
    *,
    max_records: int = MAX_SUBTITLE_RECORDS,
    max_text_length: int = MAX_SUBTITLE_TEXT_LENGTH,
) -> SubtitleExtractionResult:
    """Pure read-only extraction of Elements.SubtitleData.recordList."""
    record_list = tree.get("recordList")
    if not isinstance(record_list, Sequence) or isinstance(
        record_list, (str, bytes, bytearray, memoryview)
    ):
        return SubtitleExtractionResult(
            records=(),
            record_count=0,
            invalid_row_count=0,
            clipped_text_count=0,
            skipped_bounds=False,
            truncated=False,
            status="invalid",
        )
    record_limit = max(1, int(max_records))
    text_limit = max(1, int(max_text_length))
    if len(record_list) > record_limit:
        return SubtitleExtractionResult(
            records=(),
            record_count=0,
            invalid_row_count=0,
            clipped_text_count=0,
            skipped_bounds=True,
            truncated=True,
            status="skipped_bounds",
        )

    records: list[dict[str, Any]] = []
    invalid_row_count = 0
    clipped_text_count = 0
    for idx, item in enumerate(record_list):
        if not isinstance(item, Mapping):
            invalid_row_count += 1
            continue
        raw_text_val = item.get("text", "")
        text_str = "" if raw_text_val is None else str(raw_text_val)
        if len(text_str) > text_limit:
            clipped_text_count += 1
            text_str = text_str[:text_limit]
        records.append(
            {
                "index": idx,
                "startTime": _safe_float(item.get("startTime", 0.0), 0.0),
                "endTime": _safe_float(item.get("endTime", 0.0), 0.0),
                "text": text_str,
            }
        )

    truncated = clipped_text_count > 0
    status = "partial" if (truncated or invalid_row_count > 0) else "complete"
    return SubtitleExtractionResult(
        records=tuple(records),
        record_count=len(records),
        invalid_row_count=invalid_row_count,
        clipped_text_count=clipped_text_count,
        skipped_bounds=False,
        truncated=truncated,
        status=status,
    )


def _matches_subtitle_record_list(record_list: Any) -> bool:
    if not isinstance(record_list, Sequence) or isinstance(
        record_list, (str, bytes, bytearray, memoryview)
    ):
        return False
    if not record_list:
        return False
    first = record_list[0]
    return (
        isinstance(first, Mapping)
        and "startTime" in first
        and "endTime" in first
        and "text" in first
    )


def _peek_object_name(obj: Any) -> str:
    peek_fn = getattr(obj, "peek_name", None)
    if callable(peek_fn):
        try:
            return _bounded_str(peek_fn(), MAX_ATLAS_STRING_LENGTH).strip()
        except Exception:
            return ""
    return ""


def _collect_sorted_uiatlas_sprites(
    raw_sprites: Sequence[Any],
    *,
    texture_width: int | None = None,
    texture_height: int | None = None,
) -> list[dict[str, Any]]:
    has_dims = (
        texture_width is not None
        and texture_height is not None
        and texture_width > 0
        and texture_height > 0
    )
    sprites: list[dict[str, Any]] = []
    for raw_sprite in raw_sprites:
        if not isinstance(raw_sprite, Mapping):
            continue
        sp_name = _bounded_str(raw_sprite.get("name", ""), MAX_ATLAS_STRING_LENGTH)
        x = _safe_int(raw_sprite.get("x", 0), 0)
        y = _safe_int(raw_sprite.get("y", 0), 0)
        width = _safe_int(raw_sprite.get("width", 0), 0)
        height = _safe_int(raw_sprite.get("height", 0), 0)
        derived_uv: dict[str, float] | None
        if has_dims:
            assert texture_width is not None and texture_height is not None
            derived_uv = {
                "u": x / texture_width,
                "v": (texture_height - y - height) / texture_height,
                "w": width / texture_width,
                "h": height / texture_height,
            }
        else:
            derived_uv = None
        sprites.append(
            {
                "name": sp_name,
                "x": x,
                "y": y,
                "width": width,
                "height": height,
                "borderLeft": _safe_int(raw_sprite.get("borderLeft", 0), 0),
                "borderRight": _safe_int(raw_sprite.get("borderRight", 0), 0),
                "borderTop": _safe_int(raw_sprite.get("borderTop", 0), 0),
                "borderBottom": _safe_int(raw_sprite.get("borderBottom", 0), 0),
                "paddingLeft": _safe_int(raw_sprite.get("paddingLeft", 0), 0),
                "paddingRight": _safe_int(raw_sprite.get("paddingRight", 0), 0),
                "paddingTop": _safe_int(raw_sprite.get("paddingTop", 0), 0),
                "paddingBottom": _safe_int(raw_sprite.get("paddingBottom", 0), 0),
                "derived_uv": derived_uv,
            }
        )

    sprites.sort(
        key=lambda item: (
            item["name"],
            item["x"],
            item["y"],
            item["width"],
            item["height"],
        )
    )
    return sprites


def _derive_prospective_uiatlas_meta(
    *,
    tree: Mapping[str, Any],
    data: Any,
    sf_name: str,
    mb_container: str | None,
    raw_objects: dict[tuple[str, int], Any],
    texture_objects: list[Any],
    material_cache: dict[tuple[str, int], _LinkedObjectMeta | None],
    gameobject_cache: dict[tuple[str, int], _LinkedObjectMeta | None],
) -> tuple[str, str | None, tuple[str, str]] | None:
    """Derive ``(atlas_name, preferred_container, pre_tex_dedup_key)`` without ``Texture2D.read()``."""
    raw_sprites = tree.get("mSprites")
    if not isinstance(raw_sprites, Sequence) or isinstance(
        raw_sprites, (str, bytes, bytearray, memoryview)
    ):
        return None
    if len(raw_sprites) > MAX_ATLAS_SPRITES:
        return None

    mat_key = _pptr_key(tree.get("material"), sf_name)
    go_key = _pptr_key(tree.get("m_GameObject"), sf_name)
    mat_meta = _read_linked_material_meta(raw_objects, mat_key, material_cache)
    go_meta = _read_linked_gameobject_meta(raw_objects, go_key, gameobject_cache)

    main_tex_obj: Any = None
    if mat_meta is not None and mat_meta.main_tex_key is not None:
        main_tex_obj = (
            raw_objects.get(mat_meta.main_tex_key)
            or raw_objects.get(("", mat_meta.main_tex_key[1]))
        )
    main_tex_name = _peek_object_name(main_tex_obj) if main_tex_obj is not None else ""

    sole_tex_obj = texture_objects[0] if len(texture_objects) == 1 else None
    sole_tex_name = _peek_object_name(sole_tex_obj) if sole_tex_obj is not None else ""

    explicit_name = _bounded_str(
        tree.get("m_Name") or _mapping_or_attr(data, "m_Name", ""),
        MAX_ATLAS_STRING_LENGTH,
    ).strip()

    atlas_name = explicit_name
    if not atlas_name and main_tex_name:
        atlas_name = main_tex_name
    if not atlas_name and main_tex_obj is None:
        if go_meta is not None and go_meta.name:
            atlas_name = go_meta.name
        elif mat_meta is not None and mat_meta.name:
            atlas_name = mat_meta.name
        elif sole_tex_name:
            atlas_name = sole_tex_name
    if not atlas_name:
        return None

    resolved_tex_obj = main_tex_obj
    if resolved_tex_obj is None:
        target_cf = atlas_name.casefold()
        for tex_obj in texture_objects:
            t_name = _peek_object_name(tex_obj)
            if t_name and t_name.casefold() == target_cf:
                resolved_tex_obj = tex_obj
                break
        if resolved_tex_obj is None and sole_tex_obj is not None:
            resolved_tex_obj = sole_tex_obj

    preferred_container = (
        mb_container
        or (_object_container(resolved_tex_obj) if resolved_tex_obj is not None else None)
        or (mat_meta.container if mat_meta is not None else None)
        or (go_meta.container if go_meta is not None else None)
    )
    tex_identity = (
        [_object_sf_name(resolved_tex_obj), _object_path_id(resolved_tex_obj)]
        if resolved_tex_obj is not None
        else None
    )
    pixel_size = _safe_float(tree.get("mPixelSize", 1.0), 1.0)
    sprites_no_uv = _collect_sorted_uiatlas_sprites(raw_sprites)
    pre_tex_digest = hashlib.sha256(
        json.dumps(
            {
                "tex_id": tex_identity,
                "pixel_size": pixel_size,
                "sprites": sprites_no_uv,
            },
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return atlas_name, preferred_container, (atlas_name.casefold(), pre_tex_digest)


def _build_uiatlas_payload(
    *,
    tree: Mapping[str, Any],
    data: Any,
    sf_name: str,
    bundle_name: str,
    path_id: int,
    raw_objects: dict[tuple[str, int], Any],
    textures_by_key: dict[tuple[str, int], _TextureInfo],
    textures_list: list[_TextureInfo],
    material_cache: dict[tuple[str, int], _LinkedObjectMeta | None],
    gameobject_cache: dict[tuple[str, int], _LinkedObjectMeta | None],
    on_log: Callable[[str, str], None] | None,
) -> tuple[str, dict[str, Any], str, str | None] | None:
    """Validate and convert one UIAtlas TypeTree into Schema v1 JSON payload.

    Returns ``(atlas_name, payload, canonical_digest, preferred_container)`` or
    ``None`` when the object is invalid or exceeds bounds.
    """
    raw_sprites = tree.get("mSprites")
    if not isinstance(raw_sprites, Sequence) or isinstance(
        raw_sprites, (str, bytes, bytearray, memoryview)
    ):
        veto_cleanup()
        _emit_log(
            on_log,
            "warn",
            f"{bundle_name} (Path ID {path_id}): UIAtlas missing valid mSprites list; skipping.",
        )
        return None
    if len(raw_sprites) > MAX_ATLAS_SPRITES:
        veto_cleanup()
        _emit_log(
            on_log,
            "warn",
            f"{bundle_name} (Path ID {path_id}): UIAtlas mSprites count ({len(raw_sprites)}) "
            f"exceeds MAX_ATLAS_SPRITES ({MAX_ATLAS_SPRITES}); skipping.",
        )
        return None

    mat_key = _pptr_key(tree.get("material"), sf_name)
    go_key = _pptr_key(tree.get("m_GameObject"), sf_name)
    mat_meta = _read_linked_material_meta(raw_objects, mat_key, material_cache)
    go_meta = _read_linked_gameobject_meta(raw_objects, go_key, gameobject_cache)

    # Resolve Texture2D via material._MainTex first, before naming fallback.
    resolved_tex: _TextureInfo | None = None
    if mat_meta is not None and mat_meta.main_tex_key is not None:
        resolved_tex = (
            textures_by_key.get(mat_meta.main_tex_key)
            or textures_by_key.get(("", mat_meta.main_tex_key[1]))
        )

    explicit_name = _bounded_str(
        tree.get("m_Name") or _mapping_or_attr(data, "m_Name", ""),
        MAX_ATLAS_STRING_LENGTH,
    ).strip()

    atlas_name = explicit_name
    if not atlas_name and resolved_tex is not None and resolved_tex.name:
        atlas_name = resolved_tex.name
    if not atlas_name and go_meta is not None and go_meta.name:
        atlas_name = go_meta.name
    if not atlas_name and mat_meta is not None and mat_meta.name:
        atlas_name = mat_meta.name
    if not atlas_name and len(textures_list) == 1 and textures_list[0].name:
        atlas_name = textures_list[0].name
    if not atlas_name:
        atlas_name = sanitize_bundle_stem(bundle_name)

    # If material._MainTex did not resolve, match Texture2D by name or sole Texture2D.
    if resolved_tex is None:
        exact_ci = [
            tex for tex in textures_list if tex.name and tex.name.casefold() == atlas_name.casefold()
        ]
        if exact_ci:
            resolved_tex = exact_ci[0]
        elif len(textures_list) == 1:
            resolved_tex = textures_list[0]

    if resolved_tex is None:
        texture_name: str | None = None
        texture_width: int | None = None
        texture_height: int | None = None
        _emit_log(
            on_log,
            "warn",
            f"{bundle_name}::{atlas_name}: Could not resolve bundle Texture2D for UIAtlas; "
            "emitting null texture dimensions and derived_uv.",
        )
    else:
        texture_name = resolved_tex.name or None
        texture_width = resolved_tex.width
        texture_height = resolved_tex.height
        if texture_width is None or texture_height is None:
            _emit_log(
                on_log,
                "warn",
                f"{bundle_name}::{atlas_name}: Resolved Texture2D has missing/non-positive dimensions; "
                "emitting null derived_uv.",
            )
            texture_width = None
            texture_height = None

    sprites = _collect_sorted_uiatlas_sprites(
        raw_sprites,
        texture_width=texture_width,
        texture_height=texture_height,
    )
    pixel_size = _safe_float(tree.get("mPixelSize", 1.0), 1.0)

    payload: dict[str, Any] = {
        "schema_version": UIATLAS_SCHEMA_VERSION,
        "source_type": "NGUI.UIAtlas",
        "atlas": atlas_name,
        "source_bundle": bundle_name,
        "texture_name": texture_name,
        "texture_width": texture_width,
        "texture_height": texture_height,
        "pixel_size": pixel_size,
        "sprite_count": len(sprites),
        "coordinate_origin": "top_left_pixels",
        "derived_uv_origin": "unity_bottom_left",
        "sprites": sprites,
    }
    digest_source = {
        "texture_name": texture_name,
        "texture_width": texture_width,
        "texture_height": texture_height,
        "pixel_size": pixel_size,
        "sprites": sprites,
    }
    canonical_digest = hashlib.sha256(
        json.dumps(digest_source, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    preferred_container = (
        (resolved_tex.container if resolved_tex is not None else None)
        or (mat_meta.container if mat_meta is not None else None)
        or (go_meta.container if go_meta is not None else None)
    )
    return atlas_name, payload, canonical_digest, preferred_container


def _build_consttext_payload(
    *,
    tree: Mapping[str, Any],
    data: Any,
    bundle_name: str,
    path_id: int,
    on_log: Callable[[str, str], None] | None,
) -> tuple[str, dict[str, Any]] | None:
    result = extract_consttext_records(tree)
    if not result.valid_shape:
        veto_cleanup()
        _emit_log(
            on_log,
            "warn",
            f"{bundle_name} (Path ID {path_id}): ConstTextScriptableObject missing valid dataArray; skipping.",
        )
        return None
    if result.truncated:
        veto_cleanup()
        _emit_log(
            on_log,
            "warn",
            f"{bundle_name} (Path ID {path_id}): ConstTextScriptableObject extraction truncated "
            f"({','.join(result.truncation_reasons)}).",
        )
    elif result.invalid_row_count > 0:
        veto_cleanup()
        _emit_log(
            on_log,
            "warn",
            f"{bundle_name} (Path ID {path_id}): ConstTextScriptableObject had "
            f"{result.invalid_row_count} malformed/missing row(s).",
        )

    name = _bounded_str(
        tree.get("m_Name") or _mapping_or_attr(data, "m_Name", ""),
        MAX_ATLAS_STRING_LENGTH,
    ).strip()
    if not name:
        name = sanitize_bundle_stem(bundle_name)

    payload: dict[str, Any] = {
        "schema_version": CONSTTEXT_SCHEMA_VERSION,
        "source_type": "Elements.ConstTextScriptableObject",
        "name": name,
        "source_bundle": bundle_name,
        "record_count": result.record_count,
        "japanese_record_count": result.japanese_record_count,
        "invalid_row_count": result.invalid_row_count,
        "missing_field_row_count": result.missing_field_row_count,
        "duplicate_text_id_count": result.duplicate_text_id_count,
        "oversized_text_count": result.oversized_text_count,
        "truncated": result.truncated,
        "truncation_reasons": list(result.truncation_reasons),
        "records": list(result.records),
    }
    return name, payload


def _build_lipsyncothers_payload(
    *,
    tree: Mapping[str, Any],
    data: Any,
    bundle_name: str,
    sf_name: str,
    path_id: int,
    on_log: Callable[[str, str], None] | None,
) -> tuple[str, dict[str, Any]] | None:
    result = extract_lipsyncothers_records(tree)
    if not result.valid_shape:
        veto_cleanup()
        _emit_log(
            on_log,
            "warn",
            f"{bundle_name} (Path ID {path_id}): LipSyncOthersData missing valid recordList; skipping.",
        )
        return None
    if result.truncated:
        veto_cleanup()
        _emit_log(
            on_log,
            "warn",
            f"{bundle_name} (Path ID {path_id}): LipSyncOthersData extraction truncated "
            f"({','.join(result.truncation_reasons)}).",
        )
    elif result.invalid_row_count > 0:
        veto_cleanup()
        _emit_log(
            on_log,
            "warn",
            f"{bundle_name} (Path ID {path_id}): LipSyncOthersData had "
            f"{result.invalid_row_count} malformed/missing row(s).",
        )

    name = _bounded_str(
        tree.get("m_Name") or _mapping_or_attr(data, "m_Name", ""),
        MAX_ATLAS_STRING_LENGTH,
    ).strip()
    if not name:
        name = sanitize_bundle_stem(bundle_name)

    payload: dict[str, Any] = {
        "schema_version": LIPSYNCOTHERS_SCHEMA_VERSION,
        "source_type": "Elements.LipSyncOthersData",
        "name": name,
        "source_bundle": bundle_name,
        "serialized_file": sf_name,
        "path_id": str(path_id),
        "record_count": result.record_count,
        "japanese_record_count": result.japanese_record_count,
        "disabled_record_count": result.disabled_record_count,
        "empty_lines_count": result.empty_lines_count,
        "invalid_row_count": result.invalid_row_count,
        "oversized_text_count": result.oversized_text_count,
        "truncated": result.truncated,
        "truncation_reasons": list(result.truncation_reasons),
        "records": list(result.records),
    }
    return name, payload


def _build_subtitle_payload(
    *,
    tree: Mapping[str, Any],
    data: Any,
    bundle_name: str,
    path_id: int,
    on_log: Callable[[str, str], None] | None,
) -> tuple[str, dict[str, Any]] | None:
    record_list = tree.get("recordList")
    if not isinstance(record_list, Sequence) or isinstance(
        record_list, (str, bytes, bytearray, memoryview)
    ):
        veto_cleanup()
        _emit_log(
            on_log,
            "warn",
            f"{bundle_name} (Path ID {path_id}): SubtitleData missing valid recordList; skipping.",
        )
        return None
    result = extract_subtitle_records(tree)
    if result.skipped_bounds:
        veto_cleanup()
        _emit_log(
            on_log,
            "warn",
            f"{bundle_name} (Path ID {path_id}): SubtitleData recordList count ({len(record_list)}) "
            f"exceeds MAX_SUBTITLE_RECORDS ({MAX_SUBTITLE_RECORDS}); skipping (skipped_bounds).",
        )
        return None

    if result.truncated or result.invalid_row_count > 0:
        veto_cleanup()
        _emit_log(
            on_log,
            "warn",
            f"{bundle_name} (Path ID {path_id}): SubtitleData partial extraction "
            f"(clipped_text_count={result.clipped_text_count}, invalid_row_count={result.invalid_row_count}).",
        )

    name = _bounded_str(
        tree.get("m_Name") or _mapping_or_attr(data, "m_Name", ""),
        MAX_ATLAS_STRING_LENGTH,
    ).strip()
    if not name:
        name = sanitize_bundle_stem(bundle_name)

    payload: dict[str, Any] = {
        "schema_version": SUBTITLE_SCHEMA_VERSION,
        "source_type": "Elements.SubtitleData",
        "name": name,
        "source_bundle": bundle_name,
        "status": result.status,
        "record_count": result.record_count,
        "invalid_row_count": result.invalid_row_count,
        "clipped_text_count": result.clipped_text_count,
        "truncated": result.truncated,
        "records": list(result.records),
    }
    return name, payload


def extract_monobehaviour_structures(
    *,
    env: Any,
    bundle_name: str,
    bundle_path: Path,
    bundle_raw_path: str,
    base_dir: Path,
    regex: Pattern[str] | None = None,
    settings: RuntimeSettings | None = None,
    content_profile: str = BundleContentProfile.ALL.value,
    layout_session: DerivativeLayoutSession | None = None,
    on_log: Callable[[str, str], None] | None = None,
    max_objects: int = 100_000,
    cancel_event: Any | None = None,
) -> tuple[int, int, list[str]]:
    """Extract supported structured MonoBehaviours (UIAtlas, SubtitleData).

    Fail-safe: missing, stripped, or unreadable TypeTrees log a bounded warning
    and return cleanly without aborting raw downloads or Texture2D/TextAsset extraction.
    """
    extracted = 0
    skipped = 0
    errors: list[str] = []

    if cancel_event is not None and cancel_event.is_set():
        return 0, 0, []

    objects = getattr(env, "objects", None)
    if not objects:
        return 0, 0, []

    monobehaviours: list[tuple[int, Any]] = []
    raw_objects: dict[tuple[str, int], Any] = {}
    texture_objects: list[Any] = []
    hierarchy_resolver = UnityHierarchyResolver()

    inspected = 0
    for obj in objects:
        if cancel_event is not None and cancel_event.is_set():
            return 0, 0, []
        inspected += 1
        if inspected > max_objects:
            veto_cleanup()
            trunc_msg = (
                f"{bundle_name}: MonoBehaviour object scan truncated at max_objects={max_objects}."
            )
            _emit_log(on_log, "warn", trunc_msg)
            errors.append(trunc_msg)
            break
        obj_type = str(getattr(getattr(obj, "type", None), "name", "") or "")
        sf_name = _object_sf_name(obj)
        path_id = _object_path_id(obj)
        if path_id:
            raw_objects[(sf_name, path_id)] = obj
            raw_objects.setdefault(("", path_id), obj)
        if obj_type == "MonoBehaviour":
            monobehaviours.append((inspected, obj))
        elif obj_type == "Texture2D":
            texture_objects.append(obj)
        elif obj_type in {"GameObject", "Transform", "RectTransform"}:
            hierarchy_resolver.register_object(obj)

    if not monobehaviours:
        return 0, 0, errors

    textures_loaded = False
    textures_by_key: dict[tuple[str, int], _TextureInfo] = {}
    textures_list: list[_TextureInfo] = []

    def _ensure_textures_loaded() -> None:
        nonlocal textures_loaded
        if textures_loaded:
            return
        textures_loaded = True
        for tex_obj in texture_objects:
            tex_info = _read_texture_info(tex_obj)
            if tex_info is not None:
                textures_list.append(tex_info)
                if tex_info.path_id:
                    textures_by_key[(tex_info.sf_name, tex_info.path_id)] = tex_info
                    textures_by_key.setdefault(("", tex_info.path_id), tex_info)

    should_overwrite = settings.overwrite if settings is not None else False
    material_cache: dict[tuple[str, int], _LinkedObjectMeta | None] = {}
    gameobject_cache: dict[tuple[str, int], _LinkedObjectMeta | None] = {}
    seen_atlases: set[tuple[str, str]] = set()
    seen_skipped_atlases: set[tuple[str, str]] = set()
    emitted_paths_in_bundle: set[str] = set()
    pending_outputs: list[_PendingMonoBehaviourOutput] = []
    uitext_groups: dict[tuple[str, int, str, int, int], dict[str, Any]] = {}
    bundle_uitext_record_cap = max(1, int(MAX_UITEXT_BUNDLE_RECORDS))
    bundle_uitext_byte_cap = max(1, int(MAX_UITEXT_BUNDLE_TEXT_BYTES))
    total_uitext_records = 0
    total_uitext_text_bytes = 0
    uitext_budget_exhausted = False

    for obj_index, obj in monobehaviours:
        if cancel_event is not None and cancel_event.is_set():
            return extracted, skipped, errors
        path_id = _object_path_id(obj)
        sf_name = _object_sf_name(obj)
        sf_or_idx = f"{sf_name}:{obj_index}" if sf_name else str(obj_index)

        try:
            data = read_monobehaviour_header_safe(obj)
        except Exception as exc:
            veto_cleanup()
            _emit_log(
                on_log,
                "warn",
                f"{bundle_name} (Path ID {path_id}): Unable to read MonoBehaviour header: "
                f"{type(exc).__name__}: {exc}",
            )
            continue

        script_name, script_namespace, script_assembly = read_monoscript_metadata(data)
        is_uiatlas = script_name == "UIAtlas"
        is_subtitle = script_name == "SubtitleData"
        is_consttext = (
            script_namespace == "Elements"
            and script_name == "ConstTextScriptableObject"
        )
        is_lipsyncothers = (
            script_namespace == "Elements"
            and script_name == "LipSyncOthersData"
        )
        uitext_component_type = classify_ui_text_component(script_name, script_namespace)
        if (
            not is_uiatlas
            and not is_subtitle
            and not is_consttext
            and not is_lipsyncothers
            and uitext_component_type is None
        ):
            continue

        if uitext_component_type is not None:
            has_ui_tree = has_game_specific_typetree(
                obj,
                env,
                script_name=script_name,
                script_namespace=script_namespace,
                script_assembly=script_assembly,
            )
            if not has_ui_tree:
                if getattr(env, "typetree_generator", None) is None:
                    # Default mode (typetree_path=""): preserve v1.0.120 parity by
                    # skipping stripped UI text components silently.
                    continue
                if not _is_uitext_enabled(settings, content_profile):
                    skipped += 1
                    continue
                veto_cleanup()
                _emit_log(
                    on_log,
                    "warn",
                    f"{bundle_name} (Path ID {path_id}, {script_name}): Missing or stripped TypeTree; "
                    "skipping structured export cleanly.",
                )
                continue
            if not _is_uitext_enabled(settings, content_profile):
                skipped += 1
                continue
        else:
            if is_uiatlas and not _is_uiatlas_enabled(settings, content_profile):
                skipped += 1
                continue
            if is_subtitle and not _is_subtitle_enabled(settings, content_profile):
                skipped += 1
                continue
            if is_consttext and not _is_consttext_enabled(settings, content_profile):
                skipped += 1
                continue
            if is_lipsyncothers and not _is_lipsyncothers_enabled(settings, content_profile):
                skipped += 1
                continue

            if not has_game_specific_typetree(
                obj,
                env,
                script_name=script_name,
                script_namespace=script_namespace,
                script_assembly=script_assembly,
            ):
                veto_cleanup()
                _emit_log(
                    on_log,
                    "warn",
                    f"{bundle_name} (Path ID {path_id}, {script_name}): Missing or stripped TypeTree; "
                    "skipping structured export cleanly.",
                )
                continue

        try:
            tree = read_monobehaviour_typetree_checked(
                obj,
                env,
                base_data=data,
                script_name=script_name,
                script_namespace=script_namespace,
                script_assembly=script_assembly,
            )
        except Exception as exc:
            veto_cleanup()
            _emit_log(
                on_log,
                "warn",
                f"{bundle_name} (Path ID {path_id}, {script_name}): Failed to read TypeTree: "
                f"{type(exc).__name__}: {exc}",
            )
            continue

        mb_container = _object_container(obj)

        if is_uiatlas:
            source_identity = f"monobehaviour|{bundle_raw_path}|{sf_or_idx}|{path_id}|UIAtlas"
            if not should_overwrite:
                prospective = _derive_prospective_uiatlas_meta(
                    tree=tree,
                    data=data,
                    sf_name=sf_name,
                    mb_container=mb_container,
                    raw_objects=raw_objects,
                    texture_objects=texture_objects,
                    material_cache=material_cache,
                    gameobject_cache=gameobject_cache,
                )
                if prospective is not None:
                    prospective_name, prospective_container, pre_tex_dedup_key = prospective
                    if pre_tex_dedup_key in seen_skipped_atlases:
                        continue
                    prospective_out = f"{_sanitize_filename(prospective_name)}.atlas.json"
                    if regex is not None and not regex.search(prospective_out):
                        continue
                    target_label = prospective_out
                    try:
                        prospective_path = _resolve_monobehaviour_target_path(
                            base_dir=base_dir,
                            bundle_path=bundle_path,
                            bundle_name=bundle_name,
                            bundle_raw_path=bundle_raw_path,
                            container=prospective_container,
                            filename=prospective_out,
                            source_identity=source_identity,
                            settings=settings,
                            layout_session=layout_session,
                            persist_claim=False,
                        )
                        target_label = prospective_path.name
                        prospective_key = _path_key(prospective_path)
                        if prospective_key in emitted_paths_in_bundle:
                            stem, ext = _split_compound_ext(prospective_out)
                            disambig_out = f"{stem}__{_sanitize_filename(sf_or_idx)}{ext}"
                            target_label = disambig_out
                            prospective_path = _resolve_monobehaviour_target_path(
                                base_dir=base_dir,
                                bundle_path=bundle_path,
                                bundle_name=bundle_name,
                                bundle_raw_path=bundle_raw_path,
                                container=prospective_container,
                                filename=disambig_out,
                                source_identity=source_identity,
                                settings=settings,
                                layout_session=layout_session,
                                persist_claim=False,
                            )
                            target_label = prospective_path.name
                            prospective_key = _path_key(prospective_path)
                    except Exception as exc:
                        errors.append(f"{bundle_name}::{target_label} -> {exc}")
                        continue

                    if prospective_path.exists():
                        emitted_paths_in_bundle.add(prospective_key)
                        seen_skipped_atlases.add(pre_tex_dedup_key)
                        skipped += 1
                        continue

            _ensure_textures_loaded()
            built = _build_uiatlas_payload(
                tree=tree,
                data=data,
                sf_name=sf_name,
                bundle_name=bundle_name,
                path_id=path_id,
                raw_objects=raw_objects,
                textures_by_key=textures_by_key,
                textures_list=textures_list,
                material_cache=material_cache,
                gameobject_cache=gameobject_cache,
                on_log=on_log,
            )
            if built is None:
                continue
            atlas_name, payload, canonical_digest, preferred_container = built
            dedup_key = (atlas_name.casefold(), canonical_digest)
            if dedup_key in seen_atlases:
                continue
            seen_atlases.add(dedup_key)

            out_filename = f"{_sanitize_filename(atlas_name)}.atlas.json"
            if regex is not None and not regex.search(out_filename):
                continue

            pending_outputs.append(
                _PendingMonoBehaviourOutput(
                    out_filename=out_filename,
                    container_for_path=mb_container or preferred_container,
                    source_identity=source_identity,
                    sf_or_idx=sf_or_idx,
                    payload=payload,
                )
            )
            continue

        if is_subtitle:
            if script_namespace != "Elements" and not _matches_subtitle_record_list(
                tree.get("recordList")
            ):
                continue
            built_sub = _build_subtitle_payload(
                tree=tree,
                data=data,
                bundle_name=bundle_name,
                path_id=path_id,
                on_log=on_log,
            )
            if built_sub is None:
                continue
            sub_name, payload = built_sub
            out_filename = f"{_sanitize_filename(sub_name)}.subtitle.json"
            if regex is not None and not regex.search(out_filename):
                continue

            pending_outputs.append(
                _PendingMonoBehaviourOutput(
                    out_filename=out_filename,
                    container_for_path=mb_container,
                    source_identity=f"monobehaviour|{bundle_raw_path}|{sf_or_idx}|{path_id}|SubtitleData",
                    sf_or_idx=sf_or_idx,
                    payload=payload,
                )
            )
            continue

        if is_consttext:
            if not _matches_consttext_data_array(tree.get("dataArray")):
                veto_cleanup()
                _emit_log(
                    on_log,
                    "warn",
                    f"{bundle_name} (Path ID {path_id}): ConstTextScriptableObject dataArray "
                    "does not match {TextId, TextString} shape; skipping.",
                )
                continue
            built_const = _build_consttext_payload(
                tree=tree,
                data=data,
                bundle_name=bundle_name,
                path_id=path_id,
                on_log=on_log,
            )
            if built_const is None:
                continue
            const_name, payload = built_const
            out_filename = f"{_sanitize_filename(const_name)}.consttext.json"
            if regex is not None and not regex.search(out_filename):
                continue

            pending_outputs.append(
                _PendingMonoBehaviourOutput(
                    out_filename=out_filename,
                    container_for_path=mb_container,
                    source_identity=f"monobehaviour|{bundle_raw_path}|{sf_or_idx}|{path_id}|ConstTextScriptableObject",
                    sf_or_idx=sf_or_idx,
                    payload=payload,
                )
            )
            continue

        if is_lipsyncothers:
            built_ls = _build_lipsyncothers_payload(
                tree=tree,
                data=data,
                bundle_name=bundle_name,
                sf_name=sf_name,
                path_id=path_id,
                on_log=on_log,
            )
            if built_ls is None:
                continue
            ls_name, payload = built_ls
            out_filename = f"{_sanitize_filename(ls_name)}.lipsync.json"
            if regex is not None and not regex.search(out_filename):
                continue

            pending_outputs.append(
                _PendingMonoBehaviourOutput(
                    out_filename=out_filename,
                    container_for_path=mb_container,
                    source_identity=f"monobehaviour|{bundle_raw_path}|{sf_or_idx}|{path_id}|LipSyncOthersData",
                    sf_or_idx=sf_or_idx,
                    payload=payload,
                )
            )
            continue

        if uitext_component_type is not None:
            ui_res = extract_ui_component_texts(uitext_component_type, tree)
            if not ui_res.fields and not ui_res.truncated:
                continue
            if uitext_budget_exhausted:
                veto_cleanup()
                continue
            hierarchy = hierarchy_resolver.resolve_component_hierarchy(sf_name, data)
            if hierarchy.cycle_detected or hierarchy.depth_truncated or ui_res.truncated:
                veto_cleanup()
            if hierarchy.root_key is not None:
                group_key = (
                    sf_name,
                    0,
                    hierarchy.root_key[0],
                    int(hierarchy.root_key[1]),
                    0,
                )
                root_tag = str(hierarchy.root_key[1])
            else:
                group_key = (
                    sf_name,
                    1,
                    sf_name,
                    int(path_id),
                    int(obj_index),
                )
                root_tag = f"unattached_{path_id}_{obj_index}"

            group = uitext_groups.get(group_key)
            if group is None:
                root_name = (
                    hierarchy.root_name
                    or _bounded_str(
                        tree.get("m_Name") or _mapping_or_attr(data, "m_Name", ""),
                        MAX_ATLAS_STRING_LENGTH,
                    ).strip()
                    or sanitize_bundle_stem(bundle_name)
                )
                group = {
                    "sf_name": sf_name,
                    "root_name": root_name,
                    "root_tag": root_tag,
                    "container": mb_container or hierarchy.container,
                    "sf_or_idx": sf_or_idx,
                    "cycles": 0,
                    "depth_truncated": 0,
                    "oversized": 0,
                    "truncated": False,
                    "truncation_reasons": set(),
                    "records": [],
                }
                uitext_groups[group_key] = group
            elif not group["container"] and (mb_container or hierarchy.container):
                group["container"] = mb_container or hierarchy.container
            if hierarchy.cycle_detected:
                group["cycles"] += 1
            if hierarchy.depth_truncated:
                group["depth_truncated"] += 1
            if hierarchy.cycle_detected or hierarchy.depth_truncated:
                group["truncated"] = True
                group["truncation_reasons"].add("uitext_hierarchy_bounded")
            if ui_res.oversized_text_count:
                group["oversized"] += ui_res.oversized_text_count
            if ui_res.truncated:
                group["truncated"] = True
                if ui_res.truncation_reasons:
                    group["truncation_reasons"].update(ui_res.truncation_reasons)
                else:
                    group["truncation_reasons"].add("max_uitext_length")

            effective_path = (
                hierarchy.path
                or _bounded_str(
                    tree.get("m_Name") or _mapping_or_attr(data, "m_Name", ""),
                    MAX_ATLAS_STRING_LENGTH,
                ).strip()
                or f"MonoBehaviour_{path_id}"
            )
            for field_path, text_val in ui_res.fields:
                if (
                    len(group["records"]) >= MAX_UITEXT_RECORDS
                    or total_uitext_records >= bundle_uitext_record_cap
                ):
                    group["truncated"] = True
                    group["truncation_reasons"].add("max_uitext_records")
                    veto_cleanup()
                    if total_uitext_records >= bundle_uitext_record_cap and not uitext_budget_exhausted:
                        uitext_budget_exhausted = True
                        _emit_log(
                            on_log,
                            "warn",
                            f"{bundle_name}: Bundle UI text record budget ({bundle_uitext_record_cap}) "
                            "reached; remaining UI records were truncated.",
                        )
                    break
                text_bytes = len(text_val.encode("utf-8", errors="replace"))
                if total_uitext_text_bytes + text_bytes > bundle_uitext_byte_cap:
                    group["truncated"] = True
                    group["truncation_reasons"].add("max_uitext_bundle_text_bytes")
                    veto_cleanup()
                    if not uitext_budget_exhausted:
                        uitext_budget_exhausted = True
                        _emit_log(
                            on_log,
                            "warn",
                            f"{bundle_name}: Bundle UI text byte budget ({bundle_uitext_byte_cap}) "
                            "reached; remaining UI records were truncated.",
                        )
                    break
                identity = f"{sf_name}::{effective_path}#{path_id}.{field_path}"
                group["records"].append(
                    {
                        "identity": identity,
                        "serialized_file": sf_name,
                        "path_id": path_id,
                        "gameobject_path_id": hierarchy.gameobject_path_id,
                        "hierarchy_path": effective_path,
                        "hierarchy_truncated": hierarchy.depth_truncated,
                        "hierarchy_cycle": hierarchy.cycle_detected,
                        "component_type": uitext_component_type,
                        "script_name": script_name,
                        "script_namespace": script_namespace,
                        "script_assembly": script_assembly,
                        "field_path": field_path,
                        "text": text_val,
                    }
                )
                total_uitext_records += 1
                total_uitext_text_bytes += text_bytes

    for group_key, group in sorted(uitext_groups.items(), key=lambda item: item[0]):
        sf_name_key = group_key[0]
        records = list(group["records"])
        if not records and not group["truncated"]:
            continue
        records.sort(
            key=lambda rec: (
                str(rec["hierarchy_path"]),
                int(rec["path_id"]),
                str(rec["field_path"]),
            )
        )
        root_name = str(group["root_name"])
        out_filename = f"{_sanitize_filename(root_name)}.uitext.json"
        if regex is not None and not regex.search(out_filename):
            continue
        jp_count = sum(1 for rec in records if contains_japanese_text(str(rec["text"])))
        root_tag = str(group["root_tag"])
        payload = {
            "schema_version": UITEXT_SCHEMA_VERSION,
            "source_type": "Unity.UIText",
            "name": root_name,
            "source_bundle": bundle_name,
            "serialized_file": sf_name_key,
            "record_count": len(records),
            "japanese_record_count": jp_count,
            "hierarchy_cycles_detected": group["cycles"],
            "hierarchy_depth_truncated": group["depth_truncated"],
            "oversized_text_count": group["oversized"],
            "truncated": bool(group["truncated"]),
            "truncation_reasons": sorted(group["truncation_reasons"]),
            "records": records,
        }
        pending_outputs.append(
            _PendingMonoBehaviourOutput(
                out_filename=out_filename,
                container_for_path=group["container"],
                source_identity=f"monobehaviour|{bundle_raw_path}|{sf_name_key}|{root_tag}|UIText",
                sf_or_idx=str(group["sf_or_idx"]),
                payload=payload,
            )
        )

    hierarchy_resolver.clear()
    uitext_groups.clear()
    raw_objects.clear()

    if not pending_outputs:
        return extracted, skipped, errors

    use_layout_batch = bool(
        layout_session is not None
        and settings is not None
        and (
            getattr(settings, "flatten_extracted_output", False)
            or getattr(settings, "prefix_extracted_filenames", False)
        )
    )
    claimed_paths: dict[str, Path] = {}
    valid_pending_outputs: list[_PendingMonoBehaviourOutput] = []
    if use_layout_batch and layout_session is not None:
        claim_requests: list[DerivativeClaimRequest] = []
        for item in pending_outputs:
            if cancel_event is not None and cancel_event.is_set():
                return extracted, skipped, errors
            try:
                root_dir, rel_dir, out_name, _use_reg = _monobehaviour_rel_location(
                    base_dir=base_dir,
                    bundle_path=bundle_path,
                    bundle_name=bundle_name,
                    container=item.container_for_path,
                    filename=item.out_filename,
                    settings=settings,
                )
                _prepare_claim_parts(
                    root_dir,
                    rel_dir,
                    out_name,
                    source_identity=item.source_identity,
                )
            except Exception as exc:
                errors.append(f"{bundle_name}::{item.out_filename} -> {exc}")
                continue
            valid_pending_outputs.append(item)
            claim_requests.append(
                DerivativeClaimRequest(
                    base_dir=root_dir,
                    rel_dir=rel_dir,
                    filename=out_name,
                    source_identity=item.source_identity,
                )
            )
        if claim_requests:
            if cancel_event is not None and cancel_event.is_set():
                return extracted, skipped, errors
            claimed_paths = layout_session.preclaim_batch(claim_requests)
    else:
        valid_pending_outputs = pending_outputs

    for item in valid_pending_outputs:
        if cancel_event is not None and cancel_event.is_set():
            return extracted, skipped, errors
        target_label = item.out_filename
        try:
            if item.source_identity in claimed_paths:
                target_path = claimed_paths[item.source_identity]
            else:
                target_path = _resolve_monobehaviour_target_path(
                    base_dir=base_dir,
                    bundle_path=bundle_path,
                    bundle_name=bundle_name,
                    bundle_raw_path=bundle_raw_path,
                    container=item.container_for_path,
                    filename=item.out_filename,
                    source_identity=item.source_identity,
                    settings=settings,
                    layout_session=layout_session,
                )
            target_label = target_path.name

            target_key = _path_key(target_path)
            if target_key in emitted_paths_in_bundle:
                stem, ext = _split_compound_ext(item.out_filename)
                disambig_filename = f"{stem}__{_sanitize_filename(item.sf_or_idx)}{ext}"
                target_label = disambig_filename
                target_path = _resolve_monobehaviour_target_path(
                    base_dir=base_dir,
                    bundle_path=bundle_path,
                    bundle_name=bundle_name,
                    bundle_raw_path=bundle_raw_path,
                    container=item.container_for_path,
                    filename=disambig_filename,
                    source_identity=item.source_identity,
                    settings=settings,
                    layout_session=layout_session,
                )
                target_label = target_path.name
                target_key = _path_key(target_path)

            if target_path.exists() and not should_overwrite:
                emitted_paths_in_bundle.add(target_key)
                skipped += 1
                continue

            _write_json_atomic(target_path, item.payload)
            note_output(target_path)
            emitted_paths_in_bundle.add(target_key)
            extracted += 1
            _emit_log(on_log, "success", f"EX {target_path.name} -> {target_path.absolute()}")
        except Exception as exc:
            errors.append(f"{bundle_name}::{target_label} -> {exc}")

    return extracted, skipped, errors


__all__ = [
    "CONSTTEXT_SCHEMA_VERSION",
    "ConstTextExtractionResult",
    "HierarchyResolution",
    "LIPSYNCOTHERS_SCHEMA_VERSION",
    "LipSyncOthersExtractionResult",
    "MAX_ATLAS_SPRITES",
    "MAX_ATLAS_STRING_LENGTH",
    "MAX_CONSTTEXT_RECORDS",
    "MAX_CONSTTEXT_TEXT_LENGTH",
    "MAX_LIPSYNCOTHERS_FACE_ITEMS",
    "MAX_LIPSYNCOTHERS_RECORDS",
    "MAX_LIPSYNCOTHERS_TEXT_LENGTH",
    "MAX_LIPSYNCOTHERS_TOTAL_TEXT_BYTES",
    "MAX_SUBTITLE_RECORDS",
    "MAX_SUBTITLE_TEXT_LENGTH",
    "MAX_UITEXT_BUNDLE_RECORDS",
    "MAX_UITEXT_BUNDLE_TEXT_BYTES",
    "MAX_UITEXT_HIERARCHY_DEPTH",
    "MAX_UITEXT_RECORDS",
    "MAX_UITEXT_TEXT_LENGTH",
    "SUBTITLE_SCHEMA_VERSION",
    "SubtitleExtractionResult",
    "UIATLAS_SCHEMA_VERSION",
    "UITEXT_SCHEMA_VERSION",
    "UiComponentTextResult",
    "UnityHierarchyResolver",
    "classify_ui_text_component",
    "extract_consttext_records",
    "extract_lipsyncothers_records",
    "extract_monobehaviour_structures",
    "extract_subtitle_records",
    "extract_ui_component_texts",
]
