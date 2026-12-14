from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from src.story_deserializer import deserialize_story

from ..raw_cleanup import note_output, veto_cleanup
from ..config import BundleType, Config, RuntimeSettings, normalize_image_format
from ..bundle_content_index import BundleContentProfile, classify_text_asset_name
from ..derivative_layout import (
    DerivativeClaimRequest,
    DerivativeLayoutSession,
    enforce_windows_path_ceiling,
    resolve_and_claim_derivative_path,
    sanitize_bundle_stem,
    sniff_skel_payload_extension,
)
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
        "_parent_raw_path",
        "_base_dir",
        "_object",
        "_type",
        "_data",
        "image",
        "script",
        "container",
        "_asset_name",
        "_path_id",
        "_object_index",
        "_serialized_file_name",
        "_image_format",
        "_read_error",
    )

    def __init__(
        self,
        pcr_file: AssetBundle,
        obj: Any,
        object_index: int | None = None,
    ) -> None:
        self._base_dir: Path = getattr(pcr_file, "base_dir", Path("."))
        self._parent_path: Path = pcr_file.path.parent.parent
        self._parent_bundle_name = str(getattr(pcr_file, "name", "") or "")
        raw_parent = str(getattr(pcr_file, "raw_path", "") or "")
        if "/" not in raw_parent:
            try:
                raw_parent = pcr_file.path.relative_to(self._base_dir).as_posix()
            except Exception:
                raw_parent = self._parent_bundle_name or getattr(pcr_file.path, "name", "")
        self._parent_raw_path = raw_parent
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
        self._object_index: int | None = object_index
        sf = getattr(obj, "assets_file", None)
        self._serialized_file_name: str = (
            str(getattr(sf, "name", "") or "").strip() if sf is not None else ""
        )
        self._image_format: str = Config.image_format

    @property
    def parent_path(self) -> Path:
        return self._parent_path

    @property
    def type(self) -> BundleType:
        return self._type

    @property
    def data(self) -> Any:
        """Read the serialized Unity payload only when extraction needs it."""
        if self._data is None and self._object is not None:
            obj = self._object
            self._object = None
            try:
                self._data = obj.read()
            except Exception as exc:
                self._read_error = f"{type(exc).__name__}: {exc}"
        return self._data

    def _resolved_asset_name(self) -> str:
        """Resolve m_Name without parsing the full object whenever UnityPy supports peeking."""
        if self._asset_name is None:
            raw_name = None
            peek_name = getattr(self._object, "peek_name", None)
            if callable(peek_name):
                try:
                    raw_name = peek_name()
                except Exception:
                    # Older UnityPy formats/objects may not expose a usable peek node.
                    raw_name = None

            if not raw_name:
                data = self.data
                raw_name = getattr(data, "m_Name", None) if data is not None else None

            cleaned_name = (
                _sanitize_filename(str(raw_name))
                if raw_name
                else f"unnamed_{self._path_id}"
            )
            if self._type == BundleType.TEXT_ASSET and cleaned_name.casefold().endswith(".skel.bytes"):
                cleaned_name = cleaned_name[:-6]
            self._asset_name = cleaned_name
        return self._asset_name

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
            and classify_text_asset_name(
                self._resolved_asset_name(), self._parent_bundle_name
            )
            == BundleContentProfile.SPINE_ONLY.value
        )

    def _is_skel_named(self) -> bool:
        return (
            self.is_text
            and self._resolved_asset_name().casefold().endswith(".skel")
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
            return normalize_image_format(self._image_format or Config.image_format)
        if self.is_text:
            if self.is_storydata:
                return ".json"
            if self.is_spine:
                return ""
            if self._resolved_asset_name().casefold().endswith(".atlas.txt"):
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
        # UnityPy exposes the container path as metadata; payload reads are deferred.
        if self.container:
            str_path = _CONTAINER_PREFIX_RE.sub("a", self.container).lstrip("/")
            rel_parent = Path(str_path).parent
            return resolve_output_path(self._base_dir, rel_parent / self.name)
        # Objects without a Unity container still receive an internal-name
        # output filename. Validate that leaf while preserving the established
        # parent path used by explicitly selected local bundle outputs.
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
            if self._is_skel_named():
                return settings.convert_spine or settings.convert_text
            return settings.convert_spine
        if self.is_text:
            return settings.convert_text
        return False

    def _source_identity_scope(self) -> str:
        """Return a stable per-bundle SerializedFile / object-ordinal scope token."""
        if self._serialized_file_name and self._object_index is not None:
            return f"{self._serialized_file_name}:{self._object_index}"
        if self._object_index is not None:
            return str(self._object_index)
        if self._serialized_file_name:
            return self._serialized_file_name
        return "0"

    def _layout_descriptor(
        self,
        *,
        settings: RuntimeSettings | None = None,
        filename_override: str | None = None,
    ) -> tuple[Path, Path, str, str] | None:
        """Return ``(root_dir, rel_dir, out_name, source_identity)`` when flatten/prefix is enabled."""
        flatten = bool(getattr(settings, "flatten_extracted_output", False)) if settings is not None else False
        prefix = bool(getattr(settings, "prefix_extracted_filenames", False)) if settings is not None else False
        if not flatten and not prefix:
            return None

        base_name = filename_override or self.name
        if prefix:
            bundle_stem = sanitize_bundle_stem(self._parent_bundle_name)
            base_name = f"{bundle_stem}__{base_name}"

        sf_or_idx = self._source_identity_scope()
        source_identity = (
            f"bundle|{self._parent_raw_path}|{sf_or_idx}|{self._path_id}|{self._type.value}"
        )
        if flatten:
            root_dir = self._base_dir
            rel_dir = Path(".")
        elif self.container:
            str_path = _CONTAINER_PREFIX_RE.sub("a", self.container).lstrip("/")
            rel_dir = Path(str_path).parent
            root_dir = self._base_dir
        else:
            try:
                rel_dir = self._parent_path.relative_to(self._base_dir)
                root_dir = self._base_dir
            except ValueError:
                rel_dir = Path(".")
                root_dir = self._parent_path
        return root_dir, rel_dir, base_name, source_identity

    def build_layout_claim_request(
        self,
        *,
        settings: RuntimeSettings | None = None,
        filename_override: str | None = None,
    ) -> DerivativeClaimRequest | None:
        """Build a ``DerivativeClaimRequest`` when flatten or prefix is enabled."""
        descriptor = self._layout_descriptor(
            settings=settings,
            filename_override=filename_override,
        )
        if descriptor is None:
            return None
        root_dir, rel_dir, base_name, source_identity = descriptor
        return DerivativeClaimRequest(
            base_dir=root_dir,
            rel_dir=rel_dir,
            filename=base_name,
            source_identity=source_identity,
        )

    def resolve_target_path(
        self,
        *,
        settings: RuntimeSettings | None = None,
        filename_override: str | None = None,
        claim: bool = True,
        layout_session: DerivativeLayoutSession | None = None,
    ) -> Path:
        """Resolve derivative output path, honoring opt-in flatten/prefix settings."""
        base_name = filename_override or self.name
        descriptor = self._layout_descriptor(
            settings=settings,
            filename_override=filename_override,
        )
        if descriptor is None:
            if filename_override is None:
                return self.path
            if self.container:
                str_path = _CONTAINER_PREFIX_RE.sub("a", self.container).lstrip("/")
                rel_parent = Path(str_path).parent
                return resolve_output_path(self._base_dir, rel_parent / base_name)
            safe_name = validate_output_path_component(base_name)
            return self._parent_path / safe_name

        root_dir, rel_dir, base_name, source_identity = descriptor
        return resolve_and_claim_derivative_path(
            root_dir,
            rel_dir,
            base_name,
            source_identity=source_identity,
            use_layout_registry=True,
            persist_claim=claim,
            session=layout_session,
        )

    def extract(
        self,
        *,
        overwrite: bool | None = None,
        settings: RuntimeSettings | None = None,
        on_log: Callable[[str, str], None] | None = None,
        layout_session: DerivativeLayoutSession | None = None,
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

        is_skel = self._is_skel_named()
        if not is_skel:
            target_path = self.resolve_target_path(
                settings=settings,
                claim=True,
                layout_session=layout_session,
            )
            if target_path.exists() and not should_overwrite:
                return "skipped"
        else:
            # Fast lazy skip check when default .skel target already exists on disk.
            if not should_overwrite:
                preliminary_path = self.resolve_target_path(
                    settings=settings,
                    claim=False,
                    layout_session=layout_session,
                )
                if preliminary_path.exists():
                    return "skipped"

        self.process_data()
        if self._read_error is not None:
            veto_cleanup()
            msg = (
                f"Skipping corrupted object in {self._parent_bundle_name} "
                f"(Path ID {self._path_id}): {self._read_error}"
            )
            if on_log is not None:
                on_log("warn", msg)
            else:
                print(f"[WARN] {msg}")
            return "skipped"

        if is_skel:
            if self.script is None:
                return "skipped"
            sniffed_ext, sniff_warn = sniff_skel_payload_extension(self.script)
            asset_stem = self._resolved_asset_name()
            if asset_stem.casefold().endswith(".skel"):
                asset_stem = asset_stem[:-5]
            final_name = f"{asset_stem}{sniffed_ext}"
            skel_req = (
                self.build_layout_claim_request(
                    settings=settings,
                    filename_override=final_name,
                )
                if layout_session is not None
                else None
            )
            if layout_session is not None and skel_req is not None:
                target_path = layout_session.preclaim_batch([skel_req])[
                    skel_req.source_identity
                ]
            else:
                target_path = self.resolve_target_path(
                    settings=settings,
                    filename_override=final_name,
                    claim=True,
                    layout_session=layout_session,
                )
            if target_path.exists() and not should_overwrite:
                self.script = None
                return "skipped"
            if sniff_warn is not None:
                warn_msg = f"{self._parent_bundle_name}::{self._resolved_asset_name()}: {sniff_warn}"
                if on_log is not None:
                    on_log("warn", warn_msg)
                else:
                    print(f"[WARN] {warn_msg}")

        target_path.parent.mkdir(parents=True, exist_ok=True)
        if self.image is not None:
            self._extract_image(target_path)
            note_output(target_path)
            msg = f"EX {target_path.name} -> {target_path.absolute()}"
            if on_log:
                on_log("success", msg)
            else:
                print(msg)
            return "extracted"
        if self.script is not None:
            self._extract_text(target_path, overwrite=should_overwrite)
            note_output(target_path)
            msg = f"EX {target_path.name} -> {target_path.absolute()}"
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
                    raw_source_identity = (
                        f"raw|{self._parent_raw_path}|{self._source_identity_scope()}|{self._path_id}"
                    )
                    fallback_name = enforce_windows_path_ceiling(
                        target_path.parent,
                        f"{target_path.stem}.raw",
                        source_identity=raw_source_identity,
                    )
                    fallback_path = target_path.with_name(fallback_name)
                    if fallback_path.exists() and not overwrite:
                        try:
                            existing_bytes = fallback_path.read_bytes()
                        except OSError:
                            existing_bytes = None
                        if existing_bytes != self.script:
                            digest = hashlib.sha256(self.script).hexdigest()[:10]
                            disambig_raw = enforce_windows_path_ceiling(
                                target_path.parent,
                                f"{target_path.stem}_{self._path_id}_{digest}.raw",
                                source_identity=raw_source_identity,
                            )
                            fallback_path = target_path.with_name(disambig_raw)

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
            cleaned = _sanitize_filename(str(raw_name))
            if self._type == BundleType.TEXT_ASSET and cleaned.casefold().endswith(".skel.bytes"):
                cleaned = cleaned[:-6]
            self._asset_name = cleaned
        self._data = None

    def __getstate__(self) -> tuple[None, dict]:
        self.process_data()
        slot_dict: dict[str, Any] = {}
        for attribute in self.__slots__:
            slot_dict[attribute] = getattr(self, attribute)
        return (None, slot_dict)
