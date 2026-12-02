from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable

from .abc.abstract_manifest_file import AbstractManifestFile
from .asset_inventory import UnityObjectRecord
from .bundle_content_index import (
    BundleContentProfile,
    BundleContentSummary,
    classify_text_asset_name,
)
from .config import AssetType, BundleType, Config, RuntimeSettings, configure_unitypy
from .files import BundleFile, FileContainer
from .files.file_container import compile_filter
from .path_safety import resolve_output_path
from .unity_text import (
    extract_japanese_text_fields,
    extract_text_asset_fields,
    has_game_specific_typetree,
    read_monoscript_metadata,
)

_UNITYPY_UNLOADED = object()
_UNITYPY_LOCK = threading.Lock()
UnityPy: Any = _UNITYPY_UNLOADED


def _get_unitypy() -> Any:
    """Import and configure UnityPy lazily on first bundle load.

    Preserves direct test monkeypatching of ``src.asset_bundle.UnityPy``
    (including patching it to ``None`` or a test double).
    """
    global UnityPy
    if UnityPy is not _UNITYPY_UNLOADED:
        return UnityPy
    with _UNITYPY_LOCK:
        if UnityPy is not _UNITYPY_UNLOADED:
            return UnityPy
        if not configure_unitypy():
            UnityPy = None
            return None
        try:
            import UnityPy as _unitypy  # type: ignore[import]

            UnityPy = _unitypy
        except ImportError:
            UnityPy = None
        return UnityPy


class AssetBundle(AbstractManifestFile, FileContainer[BundleFile]):
    def __init__(
        self,
        path: Path | str,
        hash_: str,
        size: int = 0,
        *,
        base_dir: Path | None = None,
        local_path: Path | None = None,
        manifest_name: str = "",
        truth_version: int | None = None,
        content_md5: str = "",
    ) -> None:
        # hash_ is the CDN pool URL token, not the byte-level content MD5.
        super().__init__(path, hash_, AssetType.ASSET, size)
        self.content_md5 = str(content_md5 or "").strip().casefold()
        self._base_dir: Path = base_dir if base_dir is not None else Path(".")
        self._local_override: Path | None = local_path
        self.manifest_name = str(manifest_name or "")
        self.truth_version = truth_version

    @classmethod
    def from_local(
        cls, file_path: Path | str, *, base_dir: Path | None = None
    ) -> "AssetBundle":
        p = Path(file_path)
        size = p.stat().st_size if p.exists() else 0
        resolved_base = base_dir if base_dir is not None else p.parent
        return cls(p.name, "", size, base_dir=resolved_base, local_path=p)

    @property
    def base_dir(self) -> Path:
        return self._base_dir

    @property
    def raw_path(self) -> str:
        return self._path.as_posix()

    @property
    def original_name(self) -> str:
        """Return the exact basename exposed by the CDN manifest."""
        if self._local_override is not None:
            return self._local_override.name
        return self._name

    @property
    def name(self) -> str:
        """Return the original CDN filename without stripping its folder prefix."""
        return self.original_name

    @property
    def path(self) -> Path:
        if self._local_override is not None:
            return self._local_override

        # The first filename component is also used as a local category folder,
        # but it is part of the actual CDN filename and must remain in the
        # basename. Example:
        # a/storydata_0000011.unity3d ->
        # <output>/a/storydata/assetbundle/storydata_0000011.unity3d
        prefix, separator, suffix = self._name.partition("_")
        if separator and suffix:
            rel = self._path.parent / prefix / "assetbundle" / self._name
        else:
            rel = self._path
        return resolve_output_path(self._base_dir, rel)

    @property
    def url(self) -> str:
        endpoint = f"{AssetType.ASSET.value}/{self._hash[:2]}/{self._hash}"
        return f"https://{Config.host.value}/{endpoint}"

    @property
    def files(self) -> list[BundleFile]:
        if self._files is None:
            self._files = self._read()
        return self._files

    def release(self) -> None:
        """Free loaded UnityPy objects and images from memory."""
        self._files = None

    def _read(
        self,
        *,
        auto_download: bool = True,
        on_log: Callable[[str, str], None] | None = None,
    ) -> list[BundleFile]:
        unitypy = _get_unitypy()
        if unitypy is None:
            raise RuntimeError(
                "UnityPy is not installed. Run: python -m pip install -r requirements.txt"
            )
        if auto_download and self._local_override is None:
            self.download()
        files: list[BundleFile] = []
        env = unitypy.load(str(self.path))
        supported_bundle_types = {t.value for t in BundleType}
        for obj in env.objects:
            if obj.type.name in supported_bundle_types:
                try:
                    files.append(BundleFile(self, obj))
                except Exception as exc:
                    msg = f"Skipping corrupted object in {self.name}: {exc}"
                    if on_log is not None:
                        on_log("warn", msg)
                    else:
                        print(f"[WARN] {msg}")
        del env
        return files

    def inspect_bundle_details(
        self,
    ) -> tuple[BundleContentSummary, list[UnityObjectRecord]]:
        """Inspect object categories and capture searchable Unity object metadata.

        The inventory contains metadata only. Asset payloads are not copied into
        SQLite, and failures to read non-TextAsset objects do not abort the scan.
        TextAsset read failures remain fatal because content-profile classification
        depends on their internal names.
        """
        unitypy = _get_unitypy()
        if unitypy is None:
            raise RuntimeError(
                "UnityPy is not installed. Install it with: "
                "python -m pip install -r requirements.txt"
            )
        if not self.path.is_file():
            raise FileNotFoundError(f"Bundle was not found on disk: {self.path}")

        counts = {
            "story_assets": 0,
            "text_assets": 0,
            "spine_assets": 0,
            "image_assets": 0,
            "unparsed_script_objects": 0,
            "parsed_script_objects": 0,
        }
        records: list[UnityObjectRecord] = []
        env = unitypy.load(str(self.path))
        try:
            for obj in env.objects:
                object_type = str(
                    getattr(getattr(obj, "type", None), "name", "") or ""
                )
                try:
                    path_id = int(getattr(obj, "path_id", 0) or 0)
                except (TypeError, ValueError, OverflowError):
                    path_id = 0

                container_value = ""
                try:
                    raw_container = getattr(obj, "container", None)
                    container_value = str(raw_container) if raw_container is not None else ""
                except Exception:
                    # A broken container pointer should not prevent object indexing.
                    container_value = ""

                object_name = ""
                name_error = ""
                script_name = ""
                script_namespace = ""
                script_assembly = ""
                japanese_texts = ()
                script_tree_parsed = False
                data = None
                if object_type in {
                    "TextAsset", "Texture2D", "Sprite", "MonoBehaviour", "ScriptableObject"
                }:
                    try:
                        if object_type in ("MonoBehaviour", "ScriptableObject"):
                            # Read the common serialized header even when a custom
                            # MonoBehaviour TypeTree is unavailable.
                            data = obj.read(check_read=False)
                        else:
                            data = obj.read()
                        raw_name = (
                            data.get("m_Name")
                            if isinstance(data, dict)
                            else getattr(data, "m_Name", None)
                        )
                        if raw_name is not None:
                            object_name = str(raw_name)
                    except Exception as exc:
                        name_error = f"{type(exc).__name__}: {exc}"
                        if object_type == "TextAsset":
                            raise RuntimeError(
                                f"Unable to inspect TextAsset in {self.name}: {exc}"
                            ) from exc

                if object_type == "TextAsset" and data is not None:
                    raw_payload = (
                        data.get("m_Script")
                        if isinstance(data, dict)
                        else getattr(data, "m_Script", None)
                    )
                    japanese_texts = extract_text_asset_fields(raw_payload)

                if object_type in ("MonoBehaviour", "ScriptableObject") and data is not None:
                    if object_type == "MonoBehaviour":
                        (
                            script_name,
                            script_namespace,
                            script_assembly,
                        ) = read_monoscript_metadata(data)
                    try:
                        if not has_game_specific_typetree(
                            obj,
                            env,
                            script_name=script_name,
                            script_namespace=script_namespace,
                            script_assembly=script_assembly,
                        ):
                            raise RuntimeError(
                                "No game-specific serialized TypeTree or generated class nodes are available."
                            )
                        read_tree = getattr(obj, "read_typetree", None)
                        if callable(read_tree):
                            serialized_tree = read_tree()
                        else:
                            parse_tree = getattr(obj, "parse_as_dict", None)
                            if not callable(parse_tree):
                                raise RuntimeError("UnityPy object exposes no TypeTree reader.")
                            serialized_tree = parse_tree()
                        script_tree_parsed = True
                        japanese_texts = extract_japanese_text_fields(serialized_tree)
                        if not object_name and isinstance(serialized_tree, dict):
                            object_name = str(serialized_tree.get("m_Name", "") or "")
                    except Exception as exc:
                        tree_error = (
                            f"TypeTree unavailable: {type(exc).__name__}: {exc}"
                        )
                        name_error = "; ".join(
                            item for item in (name_error, tree_error) if item
                        )

                if object_type in ("Texture2D", "Sprite"):
                    counts["image_assets"] += 1
                elif object_type == "TextAsset":
                    category = classify_text_asset_name(object_name, self.name)
                    if category == BundleContentProfile.STORY_ONLY.value:
                        counts["story_assets"] += 1
                    elif category == BundleContentProfile.SPINE_ONLY.value:
                        counts["spine_assets"] += 1
                    else:
                        counts["text_assets"] += 1
                elif object_type in ("MonoBehaviour", "ScriptableObject"):
                    if script_tree_parsed:
                        counts["parsed_script_objects"] += 1
                    else:
                        # Unknown custom TypeTrees stay in text/story profiles so
                        # the content filter cannot discard a possible label bundle.
                        counts["unparsed_script_objects"] += 1
                    if japanese_texts:
                        counts["text_assets"] += 1

                records.append(
                    UnityObjectRecord(
                        path_id=path_id,
                        object_type=object_type or "Unknown",
                        object_name=object_name,
                        container=container_value,
                        name_error=name_error,
                        script_name=script_name,
                        script_namespace=script_namespace,
                        script_assembly=script_assembly,
                        japanese_texts=tuple(japanese_texts),
                    )
                )
        finally:
            del env

        return BundleContentSummary(**counts), records

    def inspect_content(self) -> BundleContentSummary:
        """Backward-compatible category-only view of the bundle inspection."""
        summary, _records = self.inspect_bundle_details()
        return summary

    def extract_matching(
        self,
        file_filter: str = "",
        *,
        literal: bool = False,
        settings: RuntimeSettings | None = None,
        content_profile: str = BundleContentProfile.ALL.value,
        on_log: Callable[[str, str], None] | None = None,
    ) -> tuple[int, int, list[str]]:
        """
        Safely unpack and convert matching objects inside this already-downloaded
        Unity AssetBundle, freeing memory immediately afterward.

        Returns:
            (extracted_count, skipped_count, error_messages)
        """
        extracted = 0
        skipped = 0
        errors: list[str] = []

        if not self.path.exists():
            return 0, 0, [f"Bundle was not found on disk: {self.path}"]

        try:
            regex = compile_filter(file_filter, literal=literal)
            if content_profile not in BundleContentProfile.choices():
                raise ValueError(
                    f"Unknown AssetBundle content profile: {content_profile}"
                )
        except ValueError as exc:
            return 0, 0, [str(exc)]

        try:
            bundle_files = self._read(auto_download=False, on_log=on_log)
        except Exception as exc:
            return 0, 0, [f"Unable to open UnityPy bundle {self.name}: {exc}"]

        try:
            for bfile in bundle_files:
                if not bfile.matches_content_profile(content_profile):
                    skipped += 1
                    continue
                if regex is not None and not regex.search(bfile.name):
                    continue
                try:
                    status = bfile.extract(settings=settings, on_log=on_log)
                    if status == "extracted":
                        extracted += 1
                    else:
                        skipped += 1
                except Exception as exc:
                    errors.append(f"{self.name}::{bfile.name} -> {exc}")
        finally:
            self.release()

        return extracted, skipped, errors
