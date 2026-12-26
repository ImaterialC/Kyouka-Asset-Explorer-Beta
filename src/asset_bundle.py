from __future__ import annotations

from contextlib import nullcontext
import threading
from pathlib import Path, PurePosixPath
from typing import Any, Callable

from .abc.abstract_manifest_file import AbstractManifestFile
from .asset_inventory import UnityObjectRecord
from .bundle_content_index import (
    BundleContentProfile,
    BundleContentSummary,
    TextAssetPayloadKind,
    classify_text_asset_name,
    sniff_text_asset_payload,
)
from .coneshell_v3 import SQLITE_MAGIC, V3_MAGIC
from .config import AssetType, BundleType, Config, RuntimeSettings, configure_unitypy
from .derivative_layout import batch_derivative_claims
from .files import BundleFile, FileContainer
from .files.file_container import compile_filter
from .monobehaviour_extractors import extract_monobehaviour_structures
from .path_safety import resolve_output_path
from .process_control import ExternalProcessCancelledError
from .story_deserializer import extract_story_command_texts
from .typetree_provider import load_typetree_provider
from .unity_text import (
    CORPUS_EXTRACTION_BOUNDS,
    PREVIEW_EXTRACTION_BOUNDS,
    TextExtractionBounds,
    decode_text_asset_payload,
    extract_japanese_text_fields_detailed,
    extract_text_asset_fields_detailed,
    has_game_specific_typetree,
    read_monobehaviour_header_safe,
    read_monobehaviour_typetree_checked,
    read_monoscript_metadata,
)

MAX_BUNDLE_INSPECTION_OBJECTS = 100_000
MAX_BUNDLE_JAPANESE_TEXT_FIELDS = 100_000
MAX_BUNDLE_JAPANESE_TEXT_BYTES = 64 * 1024 * 1024


V2_MAGIC = 0x02007ADA  # Little-endian wire bytes: DA 7A 00 02
V4_MAGIC = 0x04007ADA  # Little-endian wire bytes: DA 7A 00 04
CDB_0004_MAGIC = 0xB86F4E76  # Little-endian wire bytes: 76 4E 6F B8
_NON_UNITY_SUFFIXES = (".cdb", ".sig", ".db", ".sqlite", ".sqlite3", ".db3")


def _sniff_forbidden_magic(path: Path) -> str | None:
    """Inspect leading file magic bytes before calling UnityPy.load()."""
    try:
        with path.open("rb") as stream:
            header = stream.read(16)
    except OSError as exc:
        return f"header_read_error:{type(exc).__name__}"
    if header.startswith(SQLITE_MAGIC):
        return "forbidden_magic:sqlite3"
    if len(header) >= 4:
        magic_le = int.from_bytes(header[:4], "little")
        if magic_le == V2_MAGIC:
            return "forbidden_magic:coneshell_v2"
        if magic_le == V3_MAGIC:
            return "forbidden_magic:coneshell_v3"
        if magic_le == V4_MAGIC:
            return "forbidden_magic:coneshell_v4"
        if magic_le == CDB_0004_MAGIC:
            return "forbidden_magic:cdb_0004"
    return None


def _validate_unity_bundle_input(path: Path, raw_path: str = "") -> None:
    names = (path.name, PurePosixPath(raw_path.replace("\\", "/")).name)
    reason = None
    if any(name.casefold().endswith(_NON_UNITY_SUFFIXES) for name in names):
        reason = "forbidden extension"
    elif path.is_file():
        reason = _sniff_forbidden_magic(path)
    elif path.exists():
        reason = "not a regular file"
    if reason:
        raise ValueError(f"Refusing to load non-Unity file with UnityPy ({reason}): {path.name}")


class BundleInspectionLimitError(RuntimeError):
    """Raised when a Unity bundle exceeds the ordinary inspection resource budget."""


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
        _validate_unity_bundle_input(p)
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

    def _collect_bundle_files_from_env(
        self,
        env: Any,
        *,
        on_log: Callable[[str, str], None] | None = None,
        max_objects: int = MAX_BUNDLE_INSPECTION_OBJECTS,
    ) -> list[BundleFile]:
        files: list[BundleFile] = []
        objects = env.objects
        try:
            declared_object_count = len(objects)
        except (TypeError, AttributeError):
            declared_object_count = None
        if declared_object_count is not None and declared_object_count > max_objects:
            raise BundleInspectionLimitError(
                f"Bundle {self.name} contains {declared_object_count:,} Unity object(s); "
                f"the ordinary extraction limit is {max_objects:,}. "
                "Extraction was stopped before creating BundleFile wrappers."
            )

        inspected_objects = 0
        supported_bundle_types = {t.value for t in BundleType}
        for obj in objects:
            inspected_objects += 1
            if inspected_objects > max_objects:
                raise BundleInspectionLimitError(
                    f"Bundle {self.name} exceeded the ordinary extraction limit of "
                    f"{max_objects:,} Unity object(s). Extraction was stopped before "
                    "creating more BundleFile wrappers."
                )
            if obj.type.name in supported_bundle_types:
                try:
                    files.append(
                        BundleFile(self, obj, object_index=inspected_objects)
                    )
                except Exception as exc:
                    msg = f"Skipping corrupted object in {self.name}: {exc}"
                    if on_log is not None:
                        on_log("warn", msg)
                    else:
                        print(f"[WARN] {msg}")
        return files

    def _read(
        self,
        *,
        auto_download: bool = True,
        on_log: Callable[[str, str], None] | None = None,
        max_objects: int = MAX_BUNDLE_INSPECTION_OBJECTS,
    ) -> list[BundleFile]:
        unitypy = _get_unitypy()
        if unitypy is None:
            raise RuntimeError(
                "UnityPy is not installed. Run: python -m pip install -r requirements.txt"
            )
        max_objects = int(max_objects)
        if max_objects < 1:
            raise ValueError("max_objects must be at least 1.")
        if auto_download and self._local_override is None:
            self.download()
        _validate_unity_bundle_input(self.path, self.raw_path)
        env = unitypy.load(str(self.path))
        try:
            return self._collect_bundle_files_from_env(
                env,
                on_log=on_log,
                max_objects=max_objects,
            )
        finally:
            del env

    def inspect_bundle_details(
        self,
        *,
        max_objects: int = MAX_BUNDLE_INSPECTION_OBJECTS,
        max_japanese_text_fields: int = MAX_BUNDLE_JAPANESE_TEXT_FIELDS,
        max_japanese_text_bytes: int = MAX_BUNDLE_JAPANESE_TEXT_BYTES,
        extraction_bounds: TextExtractionBounds = PREVIEW_EXTRACTION_BOUNDS,
        typetree_path: Path | str | None = None,
        cancel_event: Any | None = None,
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

        max_objects = int(max_objects)
        max_japanese_text_fields = int(max_japanese_text_fields)
        max_japanese_text_bytes = int(max_japanese_text_bytes)
        if max_objects < 1:
            raise ValueError("max_objects must be at least 1.")
        if max_japanese_text_fields < 1:
            raise ValueError("max_japanese_text_fields must be at least 1.")
        if max_japanese_text_bytes < 1:
            raise ValueError("max_japanese_text_bytes must be at least 1.")

        counts = {
            "story_assets": 0,
            "text_assets": 0,
            "spine_assets": 0,
            "image_assets": 0,
            "unparsed_script_objects": 0,
            "parsed_script_objects": 0,
        }
        records: list[UnityObjectRecord] = []
        inspected_objects = 0
        extracted_text_fields = 0
        raw_text_asset_payload_bytes = 0
        extracted_text_bytes = 0
        if cancel_event is not None and cancel_event.is_set():
            raise ExternalProcessCancelledError("Bundle inspection cancelled.")
        _validate_unity_bundle_input(self.path, self.raw_path)
        env = unitypy.load(str(self.path))
        try:
            if typetree_path is not None and str(typetree_path).strip():
                try:
                    provider = load_typetree_provider(
                        typetree_path,
                        strict=False,
                    )
                    provider.attach_to_environment(env)
                except Exception:
                    pass
            objects = env.objects
            try:
                declared_object_count = len(objects)
            except (TypeError, AttributeError):
                declared_object_count = None
            if declared_object_count is not None and declared_object_count > max_objects:
                raise BundleInspectionLimitError(
                    f"Bundle {self.name} contains {declared_object_count:,} Unity object(s); "
                    f"the ordinary inspection limit is {max_objects:,}. "
                    "The bundle was not indexed or content-classified."
                )

            for obj in objects:
                if cancel_event is not None and cancel_event.is_set():
                    raise ExternalProcessCancelledError("Bundle inspection cancelled.")
                inspected_objects += 1
                if inspected_objects > max_objects:
                    raise BundleInspectionLimitError(
                        f"Bundle {self.name} exceeded the ordinary inspection limit "
                        f"of {max_objects:,} Unity object(s). The bundle was not indexed "
                        "or content-classified."
                    )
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
                text_asset_category = ""
                content_parser = ""
                content_parse_status = ""
                content_parse_error = ""
                text_truncated = False
                text_truncation_reason = ""
                payload_kind = ""
                data = None
                if object_type in {
                    "TextAsset", "Texture2D", "Sprite", "MonoBehaviour", "ScriptableObject"
                }:
                    try:
                        if object_type == "MonoBehaviour":
                            data = read_monobehaviour_header_safe(obj)
                        elif object_type == "ScriptableObject":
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
                    if isinstance(raw_payload, str):
                        # UnityPy's TextAsset reader decodes m_Script with
                        # UTF-8/surrogateescape. Re-encoding with the same
                        # handler reconstructs the original binary bytes.
                        if len(raw_payload) > max_japanese_text_bytes:
                            payload_bytes = max_japanese_text_bytes + 1
                        else:
                            payload_bytes = len(
                                raw_payload.encode("utf-8", errors="surrogateescape")
                            )
                    elif isinstance(raw_payload, memoryview):
                        payload_bytes = raw_payload.nbytes
                    elif isinstance(raw_payload, (bytes, bytearray)):
                        payload_bytes = len(raw_payload)
                    else:
                        payload_bytes = 0
                    raw_text_asset_payload_bytes += payload_bytes
                    if raw_text_asset_payload_bytes > max_japanese_text_bytes:
                        limit_mib = max_japanese_text_bytes / (1024 * 1024)
                        raise BundleInspectionLimitError(
                            f"Bundle {self.name} exceeded the ordinary raw TextAsset payload "
                            f"budget of {limit_mib:.1f} MiB. "
                            "The bundle was not indexed or content-classified."
                        )
                    sniffed_kind = sniff_text_asset_payload(raw_payload)
                    payload_kind = sniffed_kind.value
                    text_asset_category = classify_text_asset_name(
                        object_name,
                        self.name,
                        payload=raw_payload,
                    )
                    if text_asset_category == BundleContentProfile.STORY_ONLY.value:
                        content_parser = "story_deserializer_raw_v1"
                        try:
                            if isinstance(raw_payload, str):
                                # UnityPy exposes TextAsset.m_Script as str and
                                # decodes it with UTF-8/surrogateescape. Preserve
                                # every original byte before binary Story parsing.
                                story_payload = raw_payload.encode(
                                    "utf-8",
                                    errors="surrogateescape",
                                )
                            elif isinstance(raw_payload, memoryview):
                                story_payload = raw_payload.tobytes()
                            elif isinstance(raw_payload, (bytes, bytearray)):
                                story_payload = bytes(raw_payload)
                            else:
                                raise TypeError(
                                    "Story TextAsset payload is not a supported string or bytes-like value."
                                )
                            story_result = extract_story_command_texts(
                                story_payload,
                                max_commands=extraction_bounds.max_nodes,
                                max_fields=extraction_bounds.max_fields,
                                max_text_length=extraction_bounds.max_text_length,
                                collect_commands=False,
                            )
                            japanese_texts = story_result.text_fields
                            has_eof_mid_record = any(
                                w.startswith("eof_mid_record:")
                                for w in story_result.structural_warnings
                            )
                            if (
                                has_eof_mid_record
                                and not japanese_texts
                                and story_result.total_commands <= 1
                            ):
                                content_parse_status = "failed"
                                first_eof = next(
                                    w
                                    for w in story_result.structural_warnings
                                    if w.startswith("eof_mid_record:")
                                )
                                content_parse_error = (
                                    f"Truncated Story command ({first_eof})"
                                )[:1000]
                            elif story_result.total_commands == 0 and not story_result.truncated:
                                content_parse_status = "no_commands"
                                content_parse_error = (
                                    "The Story parser returned no command records; "
                                    "the payload may be empty, unsupported, or malformed."
                                )
                            elif story_result.truncated or story_result.decode_warning_count > 0:
                                content_parse_status = "partial"
                                text_truncated = story_result.truncated
                                text_truncation_reason = ",".join(
                                    story_result.truncation_reasons
                                )
                                notes: list[str] = []
                                if story_result.truncated:
                                    notes.append(
                                        f"truncated ({text_truncation_reason})"
                                    )
                                if story_result.decode_warning_count > 0:
                                    notes.append(
                                        f"{story_result.decode_warning_count} decode/structural warning(s)"
                                    )
                                content_parse_error = "; ".join(notes)[:1000]
                            else:
                                content_parse_status = "parsed"
                        except Exception as exc:
                            japanese_texts = ()
                            content_parse_status = "failed"
                            content_parse_error = f"{type(exc).__name__}: {exc}"[:1000]
                    elif text_asset_category == BundleContentProfile.SPINE_ONLY.value:
                        japanese_texts = ()
                    elif sniffed_kind == TextAssetPayloadKind.BINARY_OPAQUE:
                        japanese_texts = ()
                        if isinstance(raw_payload, (str, bytes, bytearray, memoryview)) and len(raw_payload) > 0:
                            content_parse_status = "opaque_binary"
                    elif sniffed_kind == TextAssetPayloadKind.UTF16_UNSUPPORTED:
                        japanese_texts = ()
                        content_parse_status = "partial"
                        content_parse_error = "Unsupported UTF-16 TextAsset payload encoding."
                    else:
                        decoded_payload = decode_text_asset_payload(raw_payload)
                        if decoded_payload is None:
                            japanese_texts = ()
                            if raw_payload is not None and (
                                not isinstance(raw_payload, (str, bytes, bytearray, memoryview))
                                or len(raw_payload) > 0
                            ):
                                content_parse_status = "partial"
                                content_parse_error = (
                                    "TextAsset payload could not be decoded as valid UTF-8."
                                )
                        else:
                            text_result = extract_text_asset_fields_detailed(
                                decoded_payload,
                                bounds=extraction_bounds,
                            )
                            japanese_texts = text_result.fields
                            malformed_json_note = ""
                            if text_result.json_error == "malformed_json":
                                malformed_json_note = (
                                    "Malformed JSON TextAsset; fell back to raw UTF-8 text."
                                )
                            if text_result.truncated or malformed_json_note:
                                content_parse_status = "partial"
                                if text_result.truncated:
                                    text_truncated = True
                                    text_truncation_reason = ",".join(
                                        text_result.truncation_reasons
                                    )
                                notes = [
                                    item
                                    for item in (
                                        malformed_json_note,
                                        (
                                            f"Text extraction truncated ({text_truncation_reason})"
                                            if text_truncated
                                            else ""
                                        ),
                                    )
                                    if item
                                ]
                                content_parse_error = "; ".join(notes)[:1000]

                if object_type in ("MonoBehaviour", "ScriptableObject") and data is not None:
                    if object_type == "MonoBehaviour":
                        (
                            script_name,
                            script_namespace,
                            script_assembly,
                        ) = read_monoscript_metadata(data)
                    has_custom_tree = False
                    try:
                        has_custom_tree = has_game_specific_typetree(
                            obj,
                            env,
                            script_name=script_name,
                            script_namespace=script_namespace,
                            script_assembly=script_assembly,
                        )
                        if not has_custom_tree:
                            raise RuntimeError(
                                "No game-specific serialized TypeTree or generated class nodes are available."
                            )
                        serialized_tree = read_monobehaviour_typetree_checked(
                            obj,
                            env,
                            base_data=data,
                            script_name=script_name,
                            script_namespace=script_namespace,
                            script_assembly=script_assembly,
                        )
                        script_tree_parsed = True
                        mb_result = extract_japanese_text_fields_detailed(
                            serialized_tree,
                            bounds=extraction_bounds,
                        )
                        japanese_texts = mb_result.fields
                        if mb_result.truncated:
                            text_truncated = True
                            text_truncation_reason = ",".join(
                                mb_result.truncation_reasons
                            )
                            content_parse_status = "partial"
                            content_parse_error = (
                                f"Text extraction truncated ({text_truncation_reason})"
                            )[:1000]
                        if not object_name and isinstance(serialized_tree, dict):
                            object_name = str(serialized_tree.get("m_Name", "") or "")
                    except Exception as exc:
                        tree_error = (
                            f"TypeTree unavailable: {type(exc).__name__}: {exc}"
                        )
                        name_error = "; ".join(
                            item for item in (name_error, tree_error) if item
                        )
                        content_parse_status = "failed" if has_custom_tree else "unparsed_typetree"
                        content_parse_error = tree_error[:1000]

                if japanese_texts:
                    extracted_text_fields += len(japanese_texts)
                    if extracted_text_fields > max_japanese_text_fields:
                        raise BundleInspectionLimitError(
                            f"Bundle {self.name} exceeded the ordinary inspection limit of "
                            f"{max_japanese_text_fields:,} Japanese text field(s). "
                            "The bundle was not indexed or content-classified."
                        )
                    extracted_text_bytes += sum(
                        len(field.source_text.encode("utf-8", errors="replace"))
                        for field in japanese_texts
                    )
                    if extracted_text_bytes > max_japanese_text_bytes:
                        limit_mib = max_japanese_text_bytes / (1024 * 1024)
                        actual_mib = extracted_text_bytes / (1024 * 1024)
                        raise BundleInspectionLimitError(
                            f"Bundle {self.name} exceeded the ordinary aggregate Japanese-text "
                            f"budget of {limit_mib:.1f} MiB (at least {actual_mib:.1f} MiB). "
                            "The bundle was not indexed or content-classified."
                        )

                if object_type in ("Texture2D", "Sprite"):
                    counts["image_assets"] += 1
                elif object_type == "TextAsset":
                    category = text_asset_category or classify_text_asset_name(object_name, self.name)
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
                        content_parser=content_parser,
                        content_parse_status=content_parse_status,
                        content_parse_error=content_parse_error,
                        text_truncated=text_truncated,
                        text_truncation_reason=text_truncation_reason,
                        payload_kind=payload_kind,
                    )
                )
        finally:
            del env

        scan_status = "complete"
        if counts["unparsed_script_objects"] > 0:
            scan_status = "partial"
        else:
            for rec in records:
                if rec.text_truncated or rec.content_parse_status in {
                    "partial",
                    "failed",
                    "no_commands",
                    "unparsed_typetree",
                    "opaque_binary",
                }:
                    scan_status = "partial"
                    break

        return BundleContentSummary(**counts, scan_status=scan_status), records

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
        cancel_event: Any | None = None,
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

        if cancel_event is not None and cancel_event.is_set():
            return 0, 0, []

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

        unitypy = _get_unitypy()
        if unitypy is None:
            return 0, 0, [
                "Unable to open UnityPy bundle "
                f"{self.name}: UnityPy is not installed. Run: python -m pip install -r requirements.txt"
            ]

        env: Any = None
        try:
            _validate_unity_bundle_input(self.path, self.raw_path)
            env = unitypy.load(str(self.path))
            raw_tt_path = (
                str(getattr(settings, "typetree_path", "") or "").strip()
                if settings is not None
                else ""
            )
            if raw_tt_path:
                try:
                    tt_provider = load_typetree_provider(
                        raw_tt_path,
                        strict=False,
                    )
                    for warn in tt_provider.warnings:
                        if on_log is not None:
                            on_log("warn", warn)
                    attach_warnings: list[str] = []
                    tt_provider.attach_to_environment(env, warnings_out=attach_warnings)
                    for warn in attach_warnings:
                        if on_log is not None:
                            on_log("warn", warn)
                except Exception as tt_exc:
                    if on_log is not None:
                        on_log(
                            "warn",
                            f"TypeTree provider error: {type(tt_exc).__name__}: {tt_exc}"[:300],
                        )
            bundle_files = self._collect_bundle_files_from_env(env, on_log=on_log)
        except Exception as exc:
            if env is not None:
                del env
            return 0, 0, [f"Unable to open UnityPy bundle {self.name}: {exc}"]

        use_layout_batch = bool(
            settings is not None
            and (
                getattr(settings, "flatten_extracted_output", False)
                or getattr(settings, "prefix_extracted_filenames", False)
            )
        )
        raw_parent = self.raw_path
        if "/" not in raw_parent:
            try:
                raw_parent = self.path.relative_to(self.base_dir).as_posix()
            except Exception:
                raw_parent = self.name

        layout_ctx = (
            batch_derivative_claims(self.base_dir)
            if use_layout_batch
            else nullcontext(None)
        )
        try:
            with layout_ctx as layout_session:
                matched_bfiles: list[BundleFile] = []
                preclaim_requests = []
                for bfile in bundle_files:
                    if cancel_event is not None and cancel_event.is_set():
                        return extracted, skipped, errors
                    if not bfile.matches_content_profile(content_profile):
                        skipped += 1
                        continue
                    if settings is not None and settings.image_format:
                        bfile._image_format = settings.image_format
                    if regex is not None and not regex.search(bfile.name):
                        continue
                    matched_bfiles.append(bfile)
                    if (
                        layout_session is not None
                        and bfile._is_enabled_by_settings(settings)
                        and not bfile._is_skel_named()
                    ):
                        req = bfile.build_layout_claim_request(settings=settings)
                        if req is not None:
                            preclaim_requests.append(req)

                if cancel_event is not None and cancel_event.is_set():
                    return extracted, skipped, errors

                if layout_session is not None and preclaim_requests:
                    layout_session.preclaim_batch(preclaim_requests)

                for bfile in matched_bfiles:
                    if cancel_event is not None and cancel_event.is_set():
                        return extracted, skipped, errors
                    try:
                        status = bfile.extract(
                            settings=settings,
                            on_log=on_log,
                            layout_session=layout_session,
                        )
                        if status == "extracted":
                            extracted += 1
                        else:
                            skipped += 1
                    except Exception as exc:
                        errors.append(f"{self.name}::{bfile.name} -> {exc}")

                if cancel_event is not None and cancel_event.is_set():
                    return extracted, skipped, errors

                mb_extracted, mb_skipped, mb_errors = extract_monobehaviour_structures(
                    env=env,
                    bundle_name=self.name,
                    bundle_path=self.path,
                    bundle_raw_path=raw_parent,
                    base_dir=self.base_dir,
                    regex=regex,
                    settings=settings,
                    content_profile=content_profile,
                    layout_session=layout_session,
                    on_log=on_log,
                    cancel_event=cancel_event,
                )
                extracted += mb_extracted
                skipped += mb_skipped
                errors.extend(mb_errors)
        finally:
            self.release()
            del env

        return extracted, skipped, errors
