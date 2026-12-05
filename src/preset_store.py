from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import DownloadMode, runtime_state_path
from .files.file_container import compile_filter, parse_exclude_terms


MAX_USER_PRESETS = 100
MAX_PRESET_NAME_LENGTH = 60
MAX_FILTER_LENGTH = 512
_PRESET_LOCK = threading.RLock()
_FILTER_KEYS = ("manifest_filter", "assetbundle_filter", "file_filter", "except_filter")
_CDN_PATH_FILTERS = frozenset({"*", "a/", "v/", "b/", "s/", "v/|b/|s/", "m/"})
_BOOLEAN_KEYS = (
    "literal",
    "skip_unindexed_content_bundles",
    "enable_convert",
    "convert_images",
    "convert_text",
    "convert_storydata",
    "convert_spine",
    "convert_audio",
    "convert_video",
)


@contextmanager
def _preset_transaction_lock(path: Path) -> Iterator[None]:
    """Serialize preset read/modify/write transactions across threads and processes.

    Keep the lock file persistent: unlinking it after release can let another
    process lock a different inode at the same path.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(f"{path.name}.lock")
    with _PRESET_LOCK:
        with lock_path.open("a+b") as lock_file:
            if os.name == "nt":
                import msvcrt

                # Lock a byte range beyond EOF without writing an initialization
                # byte; concurrent initialization can otherwise race on Windows.
                lock_file.seek(0)
                while True:
                    try:
                        msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        time.sleep(0.05)
                try:
                    yield
                finally:
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _preset_path(path: Path | str | None = None) -> Path:
    return Path(path) if path is not None else runtime_state_path("user_presets.json")


def _validate_filters(preset: dict[str, Any]) -> None:
    for key in _FILTER_KEYS:
        value = str(preset.get(key, "") or "")
        if len(value) > MAX_FILTER_LENGTH:
            raise ValueError(f"{key} exceeds the {MAX_FILTER_LENGTH}-character preset limit.")
        if key != "except_filter":
            compile_filter(value, literal=bool(preset.get("literal", False)))
    parse_exclude_terms(str(preset.get("except_filter", "") or ""))


def _normalize_preset(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name", "") or "").strip()
    preset_id = str(raw.get("id", "") or "").strip()
    if not name or len(name) > MAX_PRESET_NAME_LENGTH or not preset_id:
        return None
    result: dict[str, Any] = {
        "id": preset_id,
        "name": name,
        "label": name,
        "desc": str(raw.get("desc", "") or "User-saved download filter and conversion recipe."),
        "cdn": str(raw.get("cdn", "") or "custom"),
        "preset_type": "custom",
        "preset_kind": str(raw.get("preset_kind", "download") or "download"),
        "delta_scope": str(raw.get("delta_scope", "all") or "all"),
        "delta_include_media": bool(raw.get("delta_include_media", False)),
        # Older saved recipes predate CDN Path persistence and must retain the
        # historical all-roots behavior rather than silently narrowing scope.
        "cdn_path_filter": str(raw.get("cdn_path_filter", "*") or "*").strip().casefold(),
        "manifest_filter": str(raw.get("manifest_filter", "") or ""),
        "assetbundle_filter": str(raw.get("assetbundle_filter", "") or ""),
        "file_filter": str(raw.get("file_filter", "") or ""),
        "except_filter": str(raw.get("except_filter", "") or ""),
        "literal": bool(raw.get("literal", False)),
        "asset_content_profile": str(raw.get("asset_content_profile", "all") or "all"),
        "skip_unindexed_content_bundles": bool(raw.get("skip_unindexed_content_bundles", False)),
        "download_mode": str(raw.get("download_mode", DownloadMode.SKIP.value) or DownloadMode.SKIP.value),
        "enable_convert": bool(raw.get("enable_convert", False)),
        "convert_images": bool(raw.get("convert_images", True)),
        "convert_text": bool(raw.get("convert_text", True)),
        "convert_storydata": bool(raw.get("convert_storydata", True)),
        "convert_spine": bool(raw.get("convert_spine", False)),
        "convert_audio": bool(raw.get("convert_audio", False)),
        "convert_video": bool(raw.get("convert_video", False)),
        "created_at": str(raw.get("created_at", "") or ""),
    }
    if result["download_mode"] not in {mode.value for mode in DownloadMode}:
        result["download_mode"] = DownloadMode.SKIP.value
    if result["cdn_path_filter"] not in _CDN_PATH_FILTERS:
        return None
    if result["preset_kind"] not in {"download", "delta"}:
        result["preset_kind"] = "download"
    if result["delta_scope"] not in {"all", "event", "unit"}:
        result["delta_scope"] = "all"
    try:
        _validate_filters(result)
    except (ValueError, re.error):
        return None
    return result


def load_user_presets(path: Path | str | None = None) -> list[dict[str, Any]]:
    """Load bounded user-created download recipes; ignore malformed records safely."""
    target = _preset_path(path)
    with _PRESET_LOCK:
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(raw, list):
            return []
        results: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        seen_names: set[str] = set()
        for item in raw[:MAX_USER_PRESETS]:
            preset = _normalize_preset(item)
            if preset is None:
                continue
            name_key = preset["name"].casefold()
            if preset["id"] in seen_ids or name_key in seen_names:
                continue
            seen_ids.add(preset["id"])
            seen_names.add(name_key)
            results.append(preset)
        return results


def save_user_preset(
    name: str,
    recipe: dict[str, Any],
    path: Path | str | None = None,
) -> dict[str, Any]:
    """Persist the current filter/handling/conversion choices as a reusable recipe."""
    cleaned_name = str(name or "").strip()
    if not cleaned_name or len(cleaned_name) > MAX_PRESET_NAME_LENGTH:
        raise ValueError(f"Preset name must contain 1-{MAX_PRESET_NAME_LENGTH} characters.")
    raw = dict(recipe)
    raw.update(
        {
            "id": uuid.uuid4().hex,
            "name": cleaned_name,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    )
    preset = _normalize_preset(raw)
    if preset is None:
        raise ValueError("The preset contains invalid filters or settings.")
    target = _preset_path(path)
    with _preset_transaction_lock(target):
        existing = load_user_presets(target)
        if any(item["name"].casefold() == cleaned_name.casefold() for item in existing):
            raise ValueError(f"A saved preset named '{cleaned_name}' already exists.")
        if len(existing) >= MAX_USER_PRESETS:
            raise ValueError(f"You can save up to {MAX_USER_PRESETS} user presets.")
        existing.append(preset)
        _write_presets(target, existing)
    return preset


def delete_user_preset(
    preset_id: str,
    path: Path | str | None = None,
) -> bool:
    """Delete one named recipe by stable ID without touching built-in presets."""
    target = _preset_path(path)
    with _preset_transaction_lock(target):
        existing = load_user_presets(target)
        remaining = [item for item in existing if item["id"] != str(preset_id)]
        if len(remaining) == len(existing):
            return False
        _write_presets(target, remaining)
    return True


def _write_presets(path: Path, presets: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{threading.get_ident()}.tmp")
    try:
        temporary.write_text(
            json.dumps(presets, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


__all__ = [
    "MAX_USER_PRESETS",
    "delete_user_preset",
    "load_user_presets",
    "save_user_preset",
]
