from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import UnityPy  # type: ignore[import]

from src.story_deserializer import deserialize_story

from ..config import BundleType, Config, RuntimeSettings
from ..protocols import Extractable

if TYPE_CHECKING:
    from ..asset_bundle import AssetBundle


class BundleFile(Extractable):
    __slots__ = (
        "_parent_path",
        "_object",
        "_type",
        "_data",
        "image",
        "script",
        "container",
        "_asset_name",
        "_path_id",
        "_image_format",
        "_name",
        "_path",
        "_size",
    )

    def __init__(
        self, pcr_file: AssetBundle, obj: UnityPy.environment.ObjectReader
    ) -> None:
        self._parent_path: Path = pcr_file.path.parent.parent
        self._object: UnityPy.environment.ObjectReader | None = obj
        self._type: BundleType = BundleType(obj.type.name)
        self._data: Any = None
        self.image: Any = None
        self.script: bytes | None = None
        self.container: str | None = None
        self._asset_name: str | None = None
        self._path_id: int = getattr(obj, "path_id", 0)
        self._image_format: str = Config.image_format

        # for Protocol
        self._name = self.name
        self._path = self.path
        self._size = self.size

    @property
    def parent_path(self) -> Path:
        return self._parent_path

    @property
    def type(self) -> BundleType:
        return self._type

    @property
    def data(self) -> Any:
        if self._data is None and self._object is not None:
            self._data = self._object.read()
            self.container = self._object.container
            self._object = None
        return self._data

    @property
    def is_storydata(self) -> bool:
        return self.is_text and "storydata" in (self._asset_name or "").lower()

    @property
    def extention(self) -> str:
        if self.is_image:
            return self._image_format or Config.image_format
        if self.is_text:
            asset_name = self._asset_name or ""
            if "storydata" in asset_name.lower():
                return ".json"
            if ".cysp" in asset_name.lower():
                return ""
            return ".txt"
        return ""

    @property
    def name(self) -> str:
        if self._asset_name is None and self.data is not None:
            raw_name = getattr(self.data, "m_Name", None)
            self._asset_name = str(raw_name).strip() if raw_name else f"unnamed_{self._path_id}"
        base = self._asset_name or f"unnamed_{self._path_id}"
        return base + self.extention

    @property
    def size(self) -> int:
        return 0

    @property
    def path(self) -> Path:
        _ = self.data  # ensures container is populated if available
        if self.container:
            str_path = self.container.replace(
                "assets/_elementsresources/resources", "a"
            )
            return Path(str_path).parent / self.name
        return self._parent_path / self.name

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
        if self.is_text:
            return settings.convert_text
        return False

    def extract(
        self,
        *,
        overwrite: bool | None = None,
        settings: RuntimeSettings | None = None,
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

        target_path.parent.mkdir(parents=True, exist_ok=True)
        self.process_data()

        if self.image is not None:
            self._extract_image(target_path)
            print(f"EX {self.name} -> {target_path.absolute()}")
            return "extracted"
        if self.script is not None:
            self._extract_text(target_path)
            print(f"EX {self.name} -> {target_path.absolute()}")
            return "extracted"
        return "skipped"

    def _extract_image(self, target_path: Path) -> None:
        tmp_path = target_path.with_name(
            f".{target_path.stem}.tmp{target_path.suffix}"
        )
        try:
            self.image.save(tmp_path, lossless=True)
            os.replace(tmp_path, target_path)
        finally:
            tmp_path.unlink(missing_ok=True)
            self.image = None

    def _extract_text(self, target_path: Path) -> None:
        assert self.script is not None
        tmp_path = target_path.with_name(f".{target_path.name}.tmp")
        try:
            if "storydata" in self.name.lower():
                with tmp_path.open("w", encoding="utf-8") as f:
                    json.dump(
                        deserialize_story(self.script),
                        f,
                        indent=4,
                        ensure_ascii=False,
                    )
            else:
                tmp_path.write_bytes(self.script)
            os.replace(tmp_path, target_path)
        finally:
            tmp_path.unlink(missing_ok=True)
            self.script = None

    def process_data(self) -> None:
        if self._data is None:
            return
        if self.is_image:
            self.image = self.data.image
        elif self.is_text:
            raw_script = getattr(self.data, "m_Script", b"")
            if isinstance(raw_script, bytes):
                self.script = raw_script
            else:
                self.script = bytes(
                    str(raw_script).encode("utf-8", "surrogateescape")
                )
        raw_name = getattr(self.data, "m_Name", None)
        if raw_name:
            self._asset_name = str(raw_name).strip()
        self._data = None

    def __getstate__(self) -> tuple[None, dict]:
        self.process_data()
        slot_dict: dict[str, Any] = {}
        for attribute in self.__slots__:
            slot_dict[attribute] = getattr(self, attribute)
        return (None, slot_dict)
