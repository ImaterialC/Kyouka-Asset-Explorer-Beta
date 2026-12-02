from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from src.story_deserializer import deserialize_story

from ..config import BundleType, Config, RuntimeSettings
from ..bundle_content_index import BundleContentProfile, classify_text_asset_name
from ..protocols import Extractable
from ..path_safety import resolve_output_path, validate_output_path_component

if TYPE_CHECKING:
    from ..asset_bundle import AssetBundle

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_CONTAINER_PREFIX_RE = re.compile(
    r"^/?assets/_elementsresources/resources", flags=re.IGNORECASE
)


def _sanitize_filename(name: str) -> str:
    cleaned = _INVALID_FILENAME_CHARS.sub("_", name).strip(" .")
    return cleaned or "unnamed_asset"


class BundleFile(Extractable):
    __slots__ = (
        "_parent_path",
        "_parent_bundle_name",
        "_base_dir",
        "_object",
        "_type",
        "_data",
        "image",
        "script",
        "container",
        "_asset_name",
        "_path_id",
        "_image_format",
        "_read_error",
    )

    def __init__(self, pcr_file: AssetBundle, obj: Any) -> None:
        self._base_dir: Path = getattr(pcr_file, "base_dir", Path("."))
        self._parent_path: Path = pcr_file.path.parent.parent
        self._parent_bundle_name = str(getattr(pcr_file, "name", "") or "")
        self._object: Any = obj
        self._type: BundleType = BundleType(obj.type.name)
        self._data: Any = None
        self.image: Any = None
        self.script: bytes | None = None
        try:
            self.container: str | None = obj.container
        except Exception:
            self.container = None
        self._asset_name: str | None = None
        self._read_error: str | None = None
        self._path_id: int = getattr(obj, "path_id", 0)
        self._image_format: str = Config.image_format


    @property
    def parent_path(self) -> Path:
        return self._parent_path

    @property
    def type(self) -> BundleType:
        return self._type

    @property
    def data(self) -> Any:
        """Parse the full Unity object only when extraction actually needs its payload."""
        if self._data is None and self._object is not None:
            obj = self._object
            self._object = None
            try:
                self._data = obj.read()
            except Exception as exc:
                # Preserve the previous behavior of skipping an unreadable object,
                # but defer the warning until the object is actually selected.
                self._read_error = f"{type(exc).__name__}: {exc}"
        return self._data

    def _resolved_asset_name(self) -> str:
        """Resolve m_Name cheaply without materializing the complete Unity object."""
        if self._asset_name is None:
            raw_name = None
            peek_name = getattr(self._object, "peek_name", None)
            if callable(peek_name):
                try:
                    raw_name = peek_name()
                except Exception:
                    # Older UnityPy formats/objects may not expose a usable peek
                    # node; retain a compatibility fallback to the full reader.
                    raw_name = None

            if not raw_name:
                data = self.data
                raw_name = getattr(data, "m_Name", None) if data is not None else None

            self._asset_name = (
                _sanitize_filename(str(raw_name))
                if raw_name
                else f"unnamed_{self._path_id}"
            )
        return self._asset_name or f"unnamed_{self._path_id}"

    @property
    def is_storydata(self) -> bool:
        return (
            self.is_text
            and classify_text_asset_name(
                self._resolved_asset_name(), self._parent_bundle_name
            )
            == BundleContentProfile.STORY_ONLY.value
        )

    @property
    def is_spine(self) -> bool:
        return (
            self.is_text
            and classify_text_asset_name(self._resolved_asset_name())
            == BundleContentProfile.SPINE_ONLY.value
        )

    def matches_content_profile(self, profile: str = BundleContentProfile.ALL.value) -> bool:
        value = profile.value if isinstance(profile, BundleContentProfile) else str(profile)
        if value == BundleContentProfile.ALL.value:
            return True
        if value == BundleContentProfile.TEXT_AND_STORY.value:
            return self.is_text and not self.is_spine
        if value == BundleContentProfile.STORY_ONLY.value:
            return self.is_storydata
        if value == BundleContentProfile.TEXT_ONLY.value:
            return self.is_text and not self.is_storydata and not self.is_spine
        if value == BundleContentProfile.IMAGES_ONLY.value:
            return self.is_image
        if value == BundleContentProfile.SPINE_ONLY.value:
            return self.is_spine
        raise ValueError(f"Unknown AssetBundle content profile: {profile}")

    @property
    def extention(self) -> str:
        if self.is_image:
            return self._image_format or Config.image_format
        if self.is_text:
            if self.is_storydata:
                return ".json"
            if self.is_spine:
                return ""
            return ".txt"
        return ""

    @property
    def name(self) -> str:
        return self._resolved_asset_name() + self.extention

    @property
    def size(self) -> int:
        return 0

    @property
    def path(self) -> Path:
        # UnityPy exposes container paths separately from parsed payload data.
        if self.container:
            str_path = _CONTAINER_PREFIX_RE.sub("a", self.container).lstrip("/")
            rel_parent = Path(str_path).parent
            return resolve_output_path(self._base_dir, rel_parent / self.name)
        # Objects without a Unity container still receive an internal-name
        # output filename. Validate that leaf even though the explicitly
        # established parent path is intentionally preserved.
        safe_name = validate_output_path_component(self.name)
        return self._parent_path / safe_name

    @property
    def is_image(self) -> bool:
        return self.type in (BundleType.TEXTURE_2D, BundleType.Sprite)

    @property
    def is_text(self) -> bool:
        return self.type == BundleType.TEXT_ASSET

    def _is_enabled_by_settings(self, settings: RuntimeSettings | None) -> bool:
        if settings is None:
            return True
        if not settings.enable_convert:
            return False
        if self.is_image:
            return settings.convert_images
        if self.is_storydata:
            return settings.convert_storydata
        if self.is_spine:
            return settings.convert_spine
        if self.is_text:
            return settings.convert_text
        return False

    def extract(
        self,
        *,
        overwrite: bool | None = None,
        settings: RuntimeSettings | None = None,
        on_log: Callable[[str, str], None] | None = None,
    ) -> str:
        if not self._is_enabled_by_settings(settings):
            return "skipped"

        if settings is not None and settings.image_format:
            self._image_format = settings.image_format

        should_overwrite = (
            overwrite
            if overwrite is not None
            else (settings.overwrite if settings is not None else False)
        )

        target_path = self.path
        if target_path.exists() and not should_overwrite:
            return "skipped"

        self.process_data()
        if self._read_error is not None:
            msg = (
                f"Skipping corrupted object in {self._parent_bundle_name} "
                f"(Path ID {self._path_id}): {self._read_error}"
            )
            if on_log is not None:
                on_log("warn", msg)
            else:
                print(f"[WARN] {msg}")
            return "skipped"

        target_path.parent.mkdir(parents=True, exist_ok=True)
        if self.image is not None:
            self._extract_image(target_path)
            msg = f"EX {self.name} -> {target_path.absolute()}"
            if on_log:
                on_log("success", msg)
            else:
                print(msg)
            return "extracted"
        if self.script is not None:
            self._extract_text(target_path, overwrite=should_overwrite)
            msg = f"EX {self.name} -> {target_path.absolute()}"
            if on_log:
                on_log("success", msg)
            else:
                print(msg)
            return "extracted"
        return "skipped"

    def _extract_image(self, target_path: Path) -> None:
        tmp_path = target_path.with_name(
            f".{target_path.stem}.{os.getpid()}.{uuid.uuid4().hex}.tmp{target_path.suffix}"
        )
        try:
            img = self.image
            suffix = target_path.suffix.lower()
            save_kwargs: dict[str, Any] = {}
            if suffix == ".webp":
                save_kwargs["lossless"] = True
            elif suffix in (".jpg", ".jpeg") and getattr(img, "mode", "") not in ("RGB", "L"):
                img = img.convert("RGB")
            img.save(tmp_path, **save_kwargs)
            os.replace(tmp_path, target_path)
        finally:
            tmp_path.unlink(missing_ok=True)
            self.image = None

    def _extract_text(
        self, target_path: Path, *, overwrite: bool = False
    ) -> None:
        assert self.script is not None
        tmp_path = target_path.with_name(
            f".{target_path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
        )
        try:
            if self.is_storydata:
                try:
                    parsed = deserialize_story(self.script)
                    with tmp_path.open("w", encoding="utf-8") as f:
                        json.dump(parsed, f, indent=4, ensure_ascii=False)
                except Exception as exc:
                    fallback_path = target_path.with_suffix(".raw")
                    if fallback_path.exists() and not overwrite:
                        try:
                            existing_bytes = fallback_path.read_bytes()
                        except OSError:
                            existing_bytes = None
                        if existing_bytes != self.script:
                            digest = hashlib.sha256(self.script).hexdigest()[:10]
                            fallback_path = target_path.with_name(
                                f"{target_path.stem}_{self._path_id}_{digest}.raw"
                            )

                    if not fallback_path.exists() or overwrite:
                        fallback_tmp = fallback_path.with_name(
                            f".{fallback_path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
                        )
                        try:
                            fallback_tmp.write_bytes(self.script)
                            os.replace(fallback_tmp, fallback_path)
                        finally:
                            fallback_tmp.unlink(missing_ok=True)
                    raise RuntimeError(
                        "Storydata deserialization failed; original bytes were "
                        f"preserved at {fallback_path.name}: {exc}"
                    ) from exc
            else:
                tmp_path.write_bytes(self.script)
            os.replace(tmp_path, target_path)
        finally:
            tmp_path.unlink(missing_ok=True)
            self.script = None

    def process_data(self) -> None:
        data = self.data
        if data is None:
            return
        if self.is_image:
            self.image = data.image
        elif self.is_text:
            raw_script = getattr(data, "m_Script", b"")
            if isinstance(raw_script, bytes):
                self.script = raw_script
            else:
                self.script = bytes(
                    str(raw_script).encode("utf-8", "surrogateescape")
                )
        raw_name = getattr(data, "m_Name", None)
        if raw_name:
            self._asset_name = _sanitize_filename(str(raw_name))
        self._data = None

    def __getstate__(self) -> tuple[None, dict]:
        self.process_data()
        slot_dict: dict[str, Any] = {}
        for attribute in self.__slots__:
            slot_dict[attribute] = getattr(self, attribute)
        return (None, slot_dict)
