from __future__ import annotations

import hashlib
import json
import platform
import re
import struct
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Mapping
from uuid import uuid4

from . import __version__
from .asset_bundle import MAX_BUNDLE_JAPANESE_TEXT_BYTES, _get_unitypy
from .bundle_content_index import (
    BundleContentProfile,
    TextAssetPayloadKind,
    classify_text_asset_name,
    sniff_text_asset_payload,
)
from .coneshell_v3 import V3_MAGIC, inspect_cdb_v3
from .monobehaviour_extractors import (
    UnityHierarchyResolver,
    classify_ui_text_component,
    extract_ui_component_texts,
)
from .story_deserializer import extract_story_command_texts
from .translation_export import contains_japanese_text
from .typetree_provider import load_typetree_provider, resolve_env_unity_version
from .unity_text import (
    CORPUS_EXTRACTION_BOUNDS,
    decode_text_asset_payload,
    extract_japanese_text_fields_detailed,
    extract_text_asset_fields_detailed,
    has_game_specific_typetree,
    read_monobehaviour_header_safe,
    read_monobehaviour_typetree_checked,
    read_monoscript_metadata,
)

StageStatus = Literal["passed", "partial", "failed", "skipped", "unsupported"]
SUPPORTED_UNITY_SUFFIXES = {".unity3d", ".asset"}
# Match the raw TextAsset byte ceiling used by the normal Unity inventory path.
MAX_PARSER_LAB_STORY_PAYLOAD_BYTES = MAX_BUNDLE_JAPANESE_TEXT_BYTES
CDB_EXTENSIONS = {".cdb"}
SIGNATURE_EXTENSIONS = {".sig"}
SUPPORTED_OBJECT_TYPES = {
    "TextAsset",
    "Texture2D",
    "Sprite",
    "MonoBehaviour",
    "ScriptableObject",
}


@dataclass
class ParserLabStage:
    name: str
    status: StageStatus
    message: str
    metrics: dict[str, int | float | str | bool] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


@dataclass
class ParserLabReport:
    input_path: str
    input_name: str
    extension: str
    inspected_at_utc: str
    operating_system: str
    python_version: str
    application_version: str
    unitypy_version: str = ""
    byte_size: int | None = None
    actual_md5: str = ""
    sha256: str = ""
    expected_size: int | None = None
    expected_md5: str = ""
    expected_sha256: str = ""
    expected_output_sha256: str = ""
    format_candidate: str = "unknown"
    outcome: str = "failed"
    first_failed_stage: str = ""
    first_blocked_stage: str = ""
    rsa_signature: dict[str, Any] = field(default_factory=dict)
    aes_gcm: dict[str, Any] = field(default_factory=dict)
    sqlite_summary: dict[str, Any] = field(default_factory=dict)
    output_sha256: str = ""
    output_path: str = ""
    output_promoted: bool = False
    warnings: list[str] = field(default_factory=list)
    serialized_file_count: int | None = None
    object_count: int = 0
    object_scan_truncated: bool = False
    object_type_counts: dict[str, int] = field(default_factory=dict)
    object_read_failures: int = 0
    supported_payload_objects: int = 0
    successfully_read_payload_objects: int = 0
    unparsed_script_objects: int = 0
    text_decode_failures: int = 0
    japanese_text_field_count: int = 0
    japanese_text_samples: list[dict[str, str | int]] = field(default_factory=list)
    story_text_asset_count: int = 0
    story_payload_bytes: int = 0
    story_payload_limit_exceeded: bool = False
    story_command_count: int = 0
    story_japanese_command_count: int = 0
    story_command_id_counts: dict[str, int] = field(default_factory=dict)
    story_command_id_counts_truncated: bool = False
    story_parse_failures: int = 0
    story_decode_warnings: int = 0
    story_text_assets: list[dict[str, str | int]] = field(default_factory=list)
    text_extraction_truncated: bool = False
    text_truncation_reasons: list[str] = field(default_factory=list)
    text_asset_payload_kinds: dict[str, int] = field(default_factory=dict)
    unparsed_monobehaviour_classes: dict[str, int] = field(default_factory=dict)
    typetree_mode: str = "none"
    typetree_status: str = "disabled"
    typetree_fingerprint: str = ""
    ui_text_component_count: int = 0
    ui_text_components: list[dict[str, Any]] = field(default_factory=list)
    stages: list[ParserLabStage] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _normalize_expected_md5(value: str | None) -> str:
    digest = str(value or "").strip().casefold()
    if digest and re.fullmatch(r"[0-9a-f]{32}", digest) is None:
        raise ValueError("Expected manifest MD5 must be exactly 32 hexadecimal characters.")
    return digest


def _normalize_expected_sha256(value: str | None, label: str = "Expected SHA-256") -> str:
    digest = str(value or "").strip().casefold()
    if digest and re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise ValueError(f"{label} must be exactly 64 hexadecimal characters.")
    return digest


def _value(data: Any, key: str, default: Any = None) -> Any:
    if isinstance(data, Mapping):
        return data.get(key, default)
    return getattr(data, key, default)


def _bounded_error(value: object, limit: int = 500) -> str:
    text = f"{type(value).__name__}: {value}"
    return text[:limit]


def _add_stage(
    report: ParserLabReport,
    name: str,
    status: StageStatus,
    message: str,
    *,
    metrics: dict[str, int | float | str | bool] | None = None,
    errors: list[str] | None = None,
) -> None:
    report.stages.append(
        ParserLabStage(
            name=name,
            status=status,
            message=message,
            metrics=metrics or {},
            errors=(errors or [])[:50],
        )
    )
    if status == "failed" and not report.first_failed_stage:
        report.first_failed_stage = name
    if status in {"partial", "failed", "unsupported"} and not report.first_blocked_stage:
        report.first_blocked_stage = name


def _finalize(report: ParserLabReport, *, forced_outcome: str = "") -> ParserLabReport:
    statuses = [stage.status for stage in report.stages]
    if "failed" in statuses:
        report.outcome = "failed"
    elif "unsupported" in statuses:
        report.outcome = "unsupported"
    elif "partial" in statuses or forced_outcome == "partial":
        report.outcome = "partial"
    else:
        report.outcome = "complete"
    return report


def _bounded_story_payload(
    raw_payload: Any,
    max_bytes: int,
) -> tuple[bytearray | bytes | None, int]:
    """Restore Story bytes without allocating an unbounded UTF-8 copy.

    For UnityPy strings, encode in bounded chunks and stop as soon as the
    remaining aggregate byte budget would be exceeded. A size of -1 means the
    full encoded size was intentionally not materialized.
    """
    if isinstance(raw_payload, str):
        encoded = bytearray()
        for offset in range(0, len(raw_payload), 64 * 1024):
            chunk = raw_payload[offset : offset + 64 * 1024].encode(
                "utf-8",
                errors="surrogateescape",
            )
            if len(encoded) + len(chunk) > max_bytes:
                return None, -1
            encoded.extend(chunk)
        return encoded, len(encoded)
    if isinstance(raw_payload, memoryview):
        payload_size = raw_payload.nbytes
        if payload_size > max_bytes:
            return None, payload_size
        return raw_payload.tobytes(), payload_size
    if isinstance(raw_payload, (bytes, bytearray)):
        payload_size = len(raw_payload)
        if payload_size > max_bytes:
            return None, payload_size
        return bytes(raw_payload), payload_size
    raise TypeError("Story TextAsset payload is not a string or bytes-like value.")


def _hash_file(path: Path) -> tuple[int, str, str]:
    md5 = hashlib.md5(usedforsecurity=False)
    sha256 = hashlib.sha256()
    byte_count = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            byte_count += len(chunk)
            md5.update(chunk)
            sha256.update(chunk)
    return byte_count, md5.hexdigest(), sha256.hexdigest()


def _append_text_samples(
    report: ParserLabReport,
    *,
    path_id: int,
    object_type: str,
    object_name: str,
    fields: tuple[Any, ...],
    max_samples: int,
) -> None:
    report.japanese_text_field_count += len(fields)
    for item in fields:
        if len(report.japanese_text_samples) >= max_samples:
            return
        source_text = str(getattr(item, "source_text", "") or "")
        field_path = str(getattr(item, "field_path", "") or "")
        report.japanese_text_samples.append(
            {
                "path_id": path_id,
                "object_type": object_type,
                "object_name": object_name[:200],
                "field_path": field_path[:400],
                "source_text": source_text[:500],
            }
        )


def _inspect_unity_bundle(
    report: ParserLabReport,
    path: Path,
    *,
    max_objects: int,
    max_text_samples: int,
    typetree_path: Path | str | None = None,
) -> None:
    try:
        unitypy = _get_unitypy()
    except Exception as exc:
        _add_stage(
            report,
            "unitypy_load",
            "failed",
            "UnityPy could not be initialized.",
            errors=[_bounded_error(exc)],
        )
        return

    if unitypy is None:
        _add_stage(
            report,
            "unitypy_load",
            "failed",
            "UnityPy is unavailable. Install the project dependencies before inspecting Unity samples.",
        )
        return

    try:
        env = unitypy.load(str(path))
    except Exception as exc:
        _add_stage(
            report,
            "unitypy_load",
            "failed",
            "UnityPy could not open the sample as a Unity environment.",
            errors=[_bounded_error(exc)],
        )
        return

    report.unitypy_version = str(getattr(unitypy, "__version__", "") or "unknown")
    serialized_count: int | None = None
    serialized_inventory_error = ""
    try:
        files = getattr(env, "files", None)
        if files is not None:
            serialized_count = len(files)
    except Exception as exc:
        serialized_inventory_error = _bounded_error(exc)
    report.serialized_file_count = serialized_count

    try:
        unity_version = resolve_env_unity_version(env, default="")
    except Exception as exc:
        unity_version = "unavailable"
        if not serialized_inventory_error:
            serialized_inventory_error = f"Unity version metadata: {_bounded_error(exc)}"
    try:
        provider = load_typetree_provider(typetree_path, strict=False)
    except Exception as exc:
        provider = None
        report.typetree_mode = "error"
        report.typetree_status = "error"
        report.typetree_fingerprint = ""
        err_warn = f"TypeTree provider error: {_bounded_error(exc, 300)}"
        if err_warn not in report.warnings and len(report.warnings) < 50:
            report.warnings.append(err_warn)
        provider_degraded = True
    else:
        report.typetree_mode = provider.mode
        report.typetree_status = provider.status
        report.typetree_fingerprint = provider.typetree_fingerprint
        for warn in provider.warnings:
            if warn not in report.warnings and len(report.warnings) < 50:
                report.warnings.append(warn)
        attach_warnings: list[str] = []
        attached_gen = provider.attach_to_environment(
            env,
            unity_version="" if unity_version == "unavailable" else unity_version,
            warnings_out=attach_warnings,
        )
        for warn in attach_warnings:
            if warn not in report.warnings and len(report.warnings) < 50:
                report.warnings.append(warn)
        if provider.active and attached_gen is None:
            report.typetree_status = "error"
        provider_degraded = report.typetree_mode != "none" and report.typetree_status in {
            "unavailable_dependency",
            "error",
        }
    _add_stage(
        report,
        "unitypy_load",
        "passed",
        (
            "UnityPy loaded the sample. Container block/decompression details are handled internally by UnityPy and are not exposed as a separate public stage."
        ),
        metrics={"unity_version": unity_version[:80]},
    )
    if serialized_inventory_error:
        _add_stage(
            report,
            "serialized_file_open",
            "partial",
            "UnityPy loaded the sample, but its SerializedFile inventory could not be read.",
            errors=[serialized_inventory_error],
        )
    elif serialized_count is None or serialized_count == 0:
        _add_stage(
            report,
            "serialized_file_open",
            "partial",
            "UnityPy did not expose a non-empty SerializedFile inventory for this sample.",
            metrics={"serialized_file_count": serialized_count if serialized_count is not None else -1},
        )
    else:
        _add_stage(
            report,
            "serialized_file_open",
            "passed",
            "UnityPy exposed a non-empty SerializedFile inventory.",
            metrics={"serialized_file_count": serialized_count},
        )

    object_count = 0
    objects = None
    obj = None
    data = None
    raw_payload = None
    serialized_tree = None
    fields: tuple[Any, ...] = ()
    read_errors: list[str] = []
    read_failure_count = 0
    iterator_error: str = ""
    scan_truncated = False
    script_unparsed = 0
    decode_failures = 0
    supported_payload_objects = 0
    successfully_read_payload_objects = 0
    object_types: dict[str, int] = {}
    text_samples_before = report.japanese_text_field_count
    story_text_asset_count = 0
    story_payload_bytes = 0
    story_payload_limit_exceeded = False
    story_scan_incomplete = False
    story_command_count = 0
    story_japanese_command_count = 0
    story_command_id_counts: dict[str, int] = {}
    story_command_id_counts_truncated = False
    story_parse_failures = 0
    story_decode_warnings = 0
    story_truncated = False
    story_parse_errors: list[str] = []
    story_text_assets: list[dict[str, str | int]] = []
    text_truncation_reasons_set: set[str] = set()
    text_asset_payload_kinds: dict[str, int] = {}
    unparsed_monobehaviour_classes: dict[str, int] = {}
    hierarchy_resolver = UnityHierarchyResolver()
    pending_ui_components: list[tuple[int, str, str, str, str, str, str, Any, tuple[tuple[str, str], ...]]] = []

    try:
        try:
            objects = iter(env.objects)
        except Exception as exc:
            objects = None
            iterator_error = _bounded_error(exc)

        while objects is not None and object_count < max_objects:
            try:
                obj = next(objects)
            except StopIteration:
                break
            except Exception as exc:
                iterator_error = _bounded_error(exc)
                break

            object_count += 1
            try:
                object_type = str(_value(_value(obj, "type"), "name", "") or "Unknown")
            except Exception as exc:
                read_failure_count += 1
                if len(read_errors) < 50:
                    read_errors.append(f"object #{object_count}: {_bounded_error(exc)}")
                continue

            object_type = object_type[:100] or "Unknown"
            if object_type in object_types or len(object_types) < 100:
                object_types[object_type] = object_types.get(object_type, 0) + 1
            else:
                object_types["Other / additional types"] = (
                    object_types.get("Other / additional types", 0) + 1
                )
            if object_type in {"GameObject", "Transform", "RectTransform"}:
                hierarchy_resolver.register_object(obj)
                continue
            if object_type not in SUPPORTED_OBJECT_TYPES:
                continue
            if object_type in {"TextAsset", "MonoBehaviour", "ScriptableObject"}:
                supported_payload_objects += 1

            try:
                path_id = int(_value(obj, "path_id", 0) or 0)
            except (TypeError, ValueError, OverflowError):
                path_id = 0

            if object_type in {"Texture2D", "Sprite"}:
                # Count image objects without decoding large texture payloads.
                continue

            if object_type == "TextAsset" and (
                story_payload_limit_exceeded
                or story_payload_bytes >= MAX_PARSER_LAB_STORY_PAYLOAD_BYTES
            ):
                # Once the aggregate Story budget is exhausted, identify later
                # Story TextAssets by name only. UnityPy's peek_name() reads the
                # name field without materializing the complete m_Script value.
                try:
                    peek_name = getattr(obj, "peek_name", None)
                    if not callable(peek_name):
                        raise RuntimeError(
                            "UnityPy TextAsset exposes no peek_name(); refusing an unbounded read."
                        )
                    object_name = str(peek_name() or "")
                    if not object_name:
                        raise RuntimeError(
                            "UnityPy could not peek the TextAsset name after the Story payload budget."
                        )
                except Exception as exc:
                    # We cannot prove this remaining TextAsset is non-Story, so
                    # the Story scan must be reported as incomplete.
                    story_scan_incomplete = True
                    if story_payload_bytes >= MAX_PARSER_LAB_STORY_PAYLOAD_BYTES:
                        story_payload_limit_exceeded = True
                    read_failure_count += 1
                    if len(read_errors) < 50:
                        read_errors.append(
                            f"path_id={path_id} type=TextAsset name peek: {_bounded_error(exc)}"
                        )
                    continue

                if classify_text_asset_name(object_name, path.name) == BundleContentProfile.STORY_ONLY.value:
                    story_payload_limit_exceeded = True
                    story_text_asset_count += 1
                    if len(story_text_assets) < 50:
                        story_text_assets.append(
                            {
                                "path_id": path_id,
                                "object_name": object_name[:200],
                                "payload_bytes": -1,
                                "command_count": 0,
                                "japanese_command_count": 0,
                                "parser_status": "skipped_limit",
                            }
                        )
                    continue

            if object_type == "TextAsset" and not story_payload_limit_exceeded:
                # A single oversized Story TextAsset would otherwise be fully
                # materialized by UnityPy before the byte budget can inspect m_Script.
                # Use the serialized object size as a conservative upper bound and
                # peek its name before reading only when that upper bound exceeds
                # the remaining Story budget.
                remaining_payload_budget = (
                    MAX_PARSER_LAB_STORY_PAYLOAD_BYTES - story_payload_bytes
                )
                try:
                    serialized_object_size = int(_value(obj, "byte_size", 0) or 0)
                except (TypeError, ValueError, OverflowError):
                    serialized_object_size = 0
                if serialized_object_size > remaining_payload_budget:
                    peek_name = getattr(obj, "peek_name", None)
                    if not callable(peek_name):
                        story_scan_incomplete = True
                        read_failure_count += 1
                        if len(read_errors) < 50:
                            read_errors.append(
                                f"path_id={path_id} type=TextAsset preflight: UnityPy has no peek_name(); oversized TextAsset skipped conservatively."
                            )
                        continue
                    try:
                        peeked_name = str(peek_name() or "")
                    except Exception as exc:
                        story_scan_incomplete = True
                        read_failure_count += 1
                        if len(read_errors) < 50:
                            read_errors.append(
                                f"path_id={path_id} type=TextAsset preflight name peek: {_bounded_error(exc)}"
                            )
                        continue
                    if not peeked_name:
                        story_scan_incomplete = True
                        read_failure_count += 1
                        if len(read_errors) < 50:
                            read_errors.append(
                                f"path_id={path_id} type=TextAsset preflight: UnityPy returned no name for an oversized TextAsset; skipped conservatively."
                            )
                        continue
                    if classify_text_asset_name(peeked_name, path.name) == BundleContentProfile.STORY_ONLY.value:
                        story_payload_limit_exceeded = True
                        story_text_asset_count += 1
                        if len(story_text_assets) < 50:
                            story_text_assets.append(
                                {
                                    "path_id": path_id,
                                    "object_name": peeked_name[:200],
                                    "payload_bytes": -1,
                                    "command_count": 0,
                                    "japanese_command_count": 0,
                                    "parser_status": "skipped_limit",
                                }
                            )
                        continue

            try:
                if object_type == "MonoBehaviour":
                    data = read_monobehaviour_header_safe(obj)
                elif object_type == "ScriptableObject":
                    data = obj.read(check_read=False)
                else:
                    data = obj.read()
            except Exception as exc:
                read_failure_count += 1
                if len(read_errors) < 50:
                    read_errors.append(
                        f"path_id={path_id} type={object_type}: {_bounded_error(exc)}"
                    )
                continue

            successfully_read_payload_objects += 1
            try:
                object_name = str(_value(data, "m_Name", "") or "")
            except Exception as exc:
                read_failure_count += 1
                if len(read_errors) < 50:
                    read_errors.append(
                        f"path_id={path_id} type={object_type} name: {_bounded_error(exc)}"
                    )
                continue

            if object_type == "TextAsset":
                text_category = ""
                try:
                    raw_payload = _value(data, "m_Script", None)
                    sniffed_kind = sniff_text_asset_payload(raw_payload)
                    kind_key = sniffed_kind.value
                    text_asset_payload_kinds[kind_key] = (
                        text_asset_payload_kinds.get(kind_key, 0) + 1
                    )
                    text_category = classify_text_asset_name(
                        object_name,
                        path.name,
                        payload=raw_payload,
                    )
                    is_story_asset = (
                        text_category == BundleContentProfile.STORY_ONLY.value
                    )
                    if is_story_asset:
                        story_text_asset_count += 1
                        if story_payload_limit_exceeded:
                            if len(story_text_assets) < 50:
                                story_text_assets.append(
                                    {
                                        "path_id": path_id,
                                        "object_name": object_name[:200],
                                        "payload_bytes": -1,
                                        "command_count": 0,
                                        "japanese_command_count": 0,
                                        "parser_status": "skipped_limit",
                                    }
                                )
                            continue
                        remaining_payload_budget = (
                            MAX_PARSER_LAB_STORY_PAYLOAD_BYTES - story_payload_bytes
                        )
                        story_payload, payload_size = _bounded_story_payload(
                            raw_payload,
                            remaining_payload_budget,
                        )
                        if story_payload is None:
                            story_payload_limit_exceeded = True
                            if len(story_text_assets) < 50:
                                story_text_assets.append(
                                    {
                                        "path_id": path_id,
                                        "object_name": object_name[:200],
                                        "payload_bytes": payload_size,
                                        "command_count": 0,
                                        "japanese_command_count": 0,
                                        "parser_status": "skipped_limit",
                                    }
                                )
                            continue
                        story_payload_bytes += payload_size
                        story_status = "parsed"
                        command_count = 0
                        japanese_command_count = 0
                        try:
                            story_result = extract_story_command_texts(
                                story_payload,
                                max_commands=CORPUS_EXTRACTION_BOUNDS.max_nodes,
                                max_fields=CORPUS_EXTRACTION_BOUNDS.max_fields,
                                max_text_length=CORPUS_EXTRACTION_BOUNDS.max_text_length,
                                collect_commands=False,
                            )
                            command_count = story_result.total_commands
                            story_command_count += command_count
                            japanese_command_count = story_result.japanese_command_count
                            story_japanese_command_count += japanese_command_count
                            story_decode_warnings += story_result.decode_warning_count
                            if story_result.command_id_counts_truncated:
                                story_command_id_counts_truncated = True
                            for command_key, count in story_result.command_id_counts.items():
                                if command_key in story_command_id_counts:
                                    story_command_id_counts[command_key] += count
                                elif len(story_command_id_counts) < 256:
                                    story_command_id_counts[command_key] = count
                                else:
                                    story_command_id_counts_truncated = True
                            fields = story_result.text_fields
                            if story_result.truncated:
                                story_truncated = True
                                text_truncation_reasons_set.update(
                                    story_result.truncation_reasons
                                )
                            if story_result.total_commands == 0 and not story_result.truncated:
                                story_status = "no_commands"
                                story_parse_failures += 1
                                if len(story_parse_errors) < 50:
                                    story_parse_errors.append(
                                        f"{object_name} (path_id={path_id}): parser returned no command records."
                                    )
                            elif story_result.truncated or story_result.decode_warning_count > 0:
                                story_status = "partial"
                                for warn in story_result.structural_warnings:
                                    if len(story_parse_errors) < 50:
                                        story_parse_errors.append(
                                            f"{object_name} (path_id={path_id}): {warn}"
                                        )
                        except Exception as exc:
                            story_status = "failed"
                            story_parse_failures += 1
                            if len(story_parse_errors) < 50:
                                story_parse_errors.append(
                                    f"{object_name} (path_id={path_id}): {_bounded_error(exc)}"
                                )
                            fields = ()
                        if len(story_text_assets) < 50:
                            story_text_assets.append(
                                {
                                    "path_id": path_id,
                                    "object_name": object_name[:200],
                                    "payload_bytes": payload_size,
                                    "command_count": command_count,
                                    "japanese_command_count": japanese_command_count,
                                    "parser_status": story_status,
                                }
                            )
                    elif text_category == BundleContentProfile.SPINE_ONLY.value:
                        fields = ()
                    else:
                        if sniffed_kind == TextAssetPayloadKind.UTF16_UNSUPPORTED:
                            decode_failures += 1
                            fields = ()
                        elif sniffed_kind == TextAssetPayloadKind.BINARY_OPAQUE:
                            if isinstance(raw_payload, (str, bytes, bytearray, memoryview)) and len(raw_payload) > 0:
                                decode_failures += 1
                            fields = ()
                        else:
                            decoded_payload = decode_text_asset_payload(raw_payload)
                            if decoded_payload is None:
                                if raw_payload is not None and (
                                    not isinstance(raw_payload, (str, bytes, bytearray, memoryview))
                                    or len(raw_payload) > 0
                                ):
                                    decode_failures += 1
                                fields = ()
                            else:
                                text_result = extract_text_asset_fields_detailed(
                                    decoded_payload,
                                    bounds=CORPUS_EXTRACTION_BOUNDS,
                                )
                                fields = text_result.fields
                                if text_result.truncated:
                                    text_truncation_reasons_set.update(
                                        text_result.truncation_reasons
                                    )
                except Exception as exc:
                    read_failure_count += 1
                    is_story_on_err = (
                        text_category == BundleContentProfile.STORY_ONLY.value
                        if text_category
                        else classify_text_asset_name(object_name, path.name) == BundleContentProfile.STORY_ONLY.value
                    )
                    if is_story_on_err:
                        story_parse_failures += 1
                        if len(story_parse_errors) < 50:
                            story_parse_errors.append(
                                f"{object_name} (path_id={path_id}): {_bounded_error(exc)}"
                            )
                    if len(read_errors) < 50:
                        read_errors.append(
                            f"path_id={path_id} type=TextAsset payload: {_bounded_error(exc)}"
                        )
                    continue
                _append_text_samples(
                    report,
                    path_id=path_id,
                    object_type=object_type,
                    object_name=object_name,
                    fields=fields,
                    max_samples=max_text_samples,
                )
                continue

            script_name = ""
            script_namespace = ""
            script_assembly = ""

            try:
                if object_type == "MonoBehaviour":
                    script_name, script_namespace, script_assembly = read_monoscript_metadata(data)
                has_tree = has_game_specific_typetree(
                    obj,
                    env,
                    script_name=script_name,
                    script_namespace=script_namespace,
                    script_assembly=script_assembly,
                )
                if not has_tree:
                    script_unparsed += 1
                    full_class = (
                        f"{script_namespace}.{script_name}"
                        if script_namespace and script_name
                        else (script_name or "(unknown)")
                    )
                    class_key = (
                        f"{script_assembly}::{full_class}"
                        if script_assembly
                        else full_class
                    )[:200]
                    if class_key in unparsed_monobehaviour_classes:
                        unparsed_monobehaviour_classes[class_key] += 1
                    elif len(unparsed_monobehaviour_classes) < 100:
                        unparsed_monobehaviour_classes[class_key] = 1
                    continue

                serialized_tree = read_monobehaviour_typetree_checked(
                    obj,
                    env,
                    base_data=data,
                    script_name=script_name,
                    script_namespace=script_namespace,
                    script_assembly=script_assembly,
                )

                if not object_name and isinstance(serialized_tree, dict):
                    object_name = str(serialized_tree.get("m_Name", "") or "")

                uitext_component_type = (
                    classify_ui_text_component(script_name, script_namespace)
                    if object_type == "MonoBehaviour" and isinstance(serialized_tree, Mapping)
                    else None
                )
                if uitext_component_type is not None:
                    ui_res = extract_ui_component_texts(
                        uitext_component_type,
                        serialized_tree,
                        max_text_length=CORPUS_EXTRACTION_BOUNDS.max_text_length,
                    )
                    if ui_res.truncated:
                        if ui_res.truncation_reasons:
                            text_truncation_reasons_set.update(ui_res.truncation_reasons)
                        else:
                            text_truncation_reasons_set.add("max_uitext_length")
                    sf_key = str(getattr(getattr(obj, "assets_file", None), "name", "") or "")
                    pending_ui_components.append(
                        (
                            path_id,
                            sf_key,
                            object_name,
                            uitext_component_type,
                            script_name,
                            script_namespace,
                            script_assembly,
                            data,
                            ui_res.fields,
                        )
                    )
                    continue

                mb_result = extract_japanese_text_fields_detailed(
                    serialized_tree,
                    bounds=CORPUS_EXTRACTION_BOUNDS,
                )
                fields = mb_result.fields
                if mb_result.truncated:
                    text_truncation_reasons_set.update(mb_result.truncation_reasons)
                _append_text_samples(
                    report,
                    path_id=path_id,
                    object_type=object_type,
                    object_name=object_name,
                    fields=fields,
                    max_samples=max_text_samples,
                )
            except Exception as exc:
                read_failure_count += 1
                if len(read_errors) < 50:
                    read_errors.append(
                        f"path_id={path_id} type={object_type} TypeTree: {_bounded_error(exc)}"
                    )

        if objects is not None and not iterator_error and object_count >= max_objects:
            try:
                next(objects)
                scan_truncated = True
            except StopIteration:
                pass
            except Exception as exc:
                iterator_error = _bounded_error(exc)

        from .asset_inventory import UnityTextField

        for (
            ui_pid,
            ui_sf,
            ui_obj_name,
            ui_comp_type,
            ui_sname,
            ui_sns,
            ui_sasm,
            ui_data,
            ui_fields,
        ) in pending_ui_components:
            hierarchy = hierarchy_resolver.resolve_component_hierarchy(ui_sf, ui_data)
            if hierarchy.cycle_detected or hierarchy.depth_truncated:
                text_truncation_reasons_set.add("uitext_hierarchy_bounded")
            report.ui_text_component_count += 1
            jp_ui_fields = [
                UnityTextField(
                    f"{hierarchy.path}::{fpath}" if hierarchy.path else fpath,
                    tval,
                )
                for fpath, tval in ui_fields
                if contains_japanese_text(tval)
            ]
            if len(report.ui_text_components) < 100:
                report.ui_text_components.append(
                    {
                        "path_id": ui_pid,
                        "serialized_file": ui_sf,
                        "object_name": ui_obj_name[:200],
                        "hierarchy_path": hierarchy.path[:600],
                        "hierarchy_truncated": hierarchy.depth_truncated,
                        "hierarchy_cycle": hierarchy.cycle_detected,
                        "component_type": ui_comp_type,
                        "script_name": ui_sname,
                        "script_namespace": ui_sns,
                        "script_assembly": ui_sasm,
                        "field_count": len(ui_fields),
                        "japanese_field_count": len(jp_ui_fields),
                    }
                )
            if jp_ui_fields:
                _append_text_samples(
                    report,
                    path_id=ui_pid,
                    object_type="MonoBehaviour",
                    object_name=hierarchy.path or ui_obj_name or ui_comp_type,
                    fields=tuple(jp_ui_fields),
                    max_samples=max_text_samples,
                )
    finally:
        # Break iterator/object references as well as the environment reference so
        # UnityPy does not keep the SerializedFile graph alive through local values.
        pending_ui_components.clear()
        if hierarchy_resolver is not None:
            hierarchy_resolver.clear()
            hierarchy_resolver = None
        objects = None
        obj = None
        data = None
        raw_payload = None
        serialized_tree = None
        fields = ()
        del env

    report.object_count = object_count
    report.object_scan_truncated = scan_truncated
    report.object_type_counts = dict(sorted(object_types.items()))
    report.object_read_failures = read_failure_count
    report.supported_payload_objects = supported_payload_objects
    report.successfully_read_payload_objects = successfully_read_payload_objects
    report.unparsed_script_objects = script_unparsed
    report.text_decode_failures = decode_failures
    report.text_extraction_truncated = bool(text_truncation_reasons_set)
    report.text_truncation_reasons = sorted(text_truncation_reasons_set)
    report.text_asset_payload_kinds = dict(sorted(text_asset_payload_kinds.items()))
    report.unparsed_monobehaviour_classes = dict(
        sorted(unparsed_monobehaviour_classes.items())
    )

    if iterator_error:
        _add_stage(
            report,
            "object_enumeration",
            "failed",
            "UnityPy opened the container, but enumeration of its object stream failed.",
            metrics={"objects_seen_before_failure": object_count},
            errors=[iterator_error],
        )
    elif scan_truncated:
        _add_stage(
            report,
            "object_enumeration",
            "partial",
            "The configured object limit was reached; the report is a bounded partial scan.",
            metrics={"objects_scanned": object_count, "max_objects": max_objects},
        )
    else:
        _add_stage(
            report,
            "object_enumeration",
            "passed",
            "UnityPy object enumeration completed.",
            metrics={
                "object_count": object_count,
                "serialized_file_count": serialized_count if serialized_count is not None else -1,
            },
        )

    if read_failure_count or script_unparsed or story_payload_limit_exceeded or provider_degraded:
        payload_status: StageStatus = "partial"
        payload_message = (
            "One or more supported object payloads or game-specific TypeTrees could not be read, "
            "or the Story payload budget intentionally prevented later full reads."
        )
    elif supported_payload_objects == 0:
        payload_status = "skipped"
        payload_message = (
            "No TextAsset, MonoBehaviour, or ScriptableObject payload was present; "
            "image metadata was counted without decoding image payloads."
        )
    else:
        payload_status = "passed"
        payload_message = "All supported text/script payload objects were readable."

    _add_stage(
        report,
        "object_payload_read",
        payload_status,
        payload_message,
        metrics={
            "supported_payload_objects": supported_payload_objects,
            "successfully_read_payload_objects": successfully_read_payload_objects,
            "object_read_failures": read_failure_count,
            "unparsed_script_objects": script_unparsed,
            "object_types_seen": len(object_types),
            **(
                {"typetree_status": provider.status, "typetree_mode": provider.mode}
                if provider.mode != "none"
                else {}
            ),
        },
        errors=read_errors,
    )

    extraction_status: StageStatus = (
        "partial"
        if (decode_failures or report.text_extraction_truncated)
        else ("skipped" if supported_payload_objects == 0 else "passed")
    )
    extracted_count = report.japanese_text_field_count - text_samples_before
    _add_stage(
        report,
        "text_decode_extraction",
        extraction_status,
        (
            "Text extraction was truncated by configured bounds or at least one TextAsset payload could not be decoded as supported UTF-8 text."
            if extraction_status == "partial"
            else (
                "Text extraction was skipped because no supported text/script payload object was available."
                if extraction_status == "skipped"
                else (
                    "Text extraction completed; no Japanese fields were found."
                    if extracted_count == 0
                    else "Text extraction completed and Japanese-bearing fields were found."
                )
            )
        ),
        metrics={
            "japanese_text_fields": extracted_count,
            "supported_payload_objects": supported_payload_objects,
            "text_decode_failures": decode_failures,
            "text_extraction_truncated": report.text_extraction_truncated,
            "sampled_fields": min(extracted_count, max_text_samples),
        },
    )

    report.story_text_asset_count = story_text_asset_count
    report.story_payload_bytes = story_payload_bytes
    report.story_payload_limit_exceeded = story_payload_limit_exceeded
    report.story_command_count = story_command_count
    report.story_japanese_command_count = story_japanese_command_count
    report.story_command_id_counts = dict(sorted(story_command_id_counts.items()))
    report.story_command_id_counts_truncated = story_command_id_counts_truncated
    report.story_parse_failures = story_parse_failures
    report.story_decode_warnings = story_decode_warnings
    report.story_text_assets = story_text_assets
    if story_text_asset_count == 0 and not story_scan_incomplete:
        _add_stage(
            report,
            "story_command_decode",
            "skipped",
            "No Story TextAsset was found in this sample.",
        )
    elif (
        story_parse_failures
        or story_payload_limit_exceeded
        or story_scan_incomplete
        or story_decode_warnings > 0
        or story_truncated
    ):
        _add_stage(
            report,
            "story_command_decode",
            "partial",
            (
                "One or more potentially oversized TextAssets could not be classified without a full read; the Story scan is incomplete."
                if story_scan_incomplete
                else (
                    "One or more Story TextAsset payloads were empty, malformed, or could not be decoded."
                    if story_parse_failures
                    else (
                        "The Story TextAsset byte budget was reached; remaining Story payloads were skipped."
                        if story_payload_limit_exceeded
                        else "Story command extraction completed with truncation or decode/structural warnings."
                    )
                )
            ),
            metrics={
                "story_text_assets": story_text_asset_count,
                "payload_bytes": story_payload_bytes,
                "commands": story_command_count,
                "japanese_commands": story_japanese_command_count,
                "unique_command_ids": len(story_command_id_counts),
                "unknown_commands": sum(
                    count for key, count in story_command_id_counts.items()
                    if ":UNKNOWN_" in key
                ),
                "command_id_counts_truncated": story_command_id_counts_truncated,
                "parse_failures": story_parse_failures,
                "decode_warnings": story_decode_warnings,
                "truncated": story_truncated,
                "payload_limit_exceeded": story_payload_limit_exceeded,
                "scan_incomplete": story_scan_incomplete,
                "payload_budget_bytes": MAX_PARSER_LAB_STORY_PAYLOAD_BYTES,
            },
            errors=story_parse_errors,
        )
    else:
        _add_stage(
            report,
            "story_command_decode",
            "passed",
            "All discovered Story TextAsset payloads were decoded by the application's Story command parser.",
            metrics={
                "story_text_assets": story_text_asset_count,
                "payload_bytes": story_payload_bytes,
                "commands": story_command_count,
                "japanese_commands": story_japanese_command_count,
                "unique_command_ids": len(story_command_id_counts),
                "unknown_commands": sum(
                    count for key, count in story_command_id_counts.items()
                    if ":UNKNOWN_" in key
                ),
                "command_id_counts_truncated": story_command_id_counts_truncated,
                "parse_failures": 0,
            },
        )


def _read_magic_prefix(path: Path, size: int = 4) -> bytes:
    with path.open("rb") as stream:
        return stream.read(size)


def _compact_sqlite_summary(sqlite_info: Mapping[str, Any]) -> dict[str, Any]:
    if not sqlite_info:
        return {}
    return {
        "is_sqlite": bool(sqlite_info.get("is_sqlite", False)),
        "quick_check": str(sqlite_info.get("quick_check", "") or ""),
        "page_size": int(sqlite_info.get("page_size", 0) or 0),
        "page_count": int(sqlite_info.get("page_count", 0) or 0),
        "freelist_count": int(sqlite_info.get("freelist_count", 0) or 0),
        "user_version": int(sqlite_info.get("user_version", 0) or 0),
        "application_id": int(sqlite_info.get("application_id", 0) or 0),
        "schema_object_count": int(sqlite_info.get("schema_object_count", 0) or 0),
        "schema_name_bytes": int(sqlite_info.get("schema_name_bytes", 0) or 0),
        "schema_sql_bytes": int(sqlite_info.get("schema_sql_bytes", 0) or 0),
        "table_count": int(sqlite_info.get("table_count", 0) or 0),
        "v1_table_count": int(sqlite_info.get("v1_table_count", 0) or 0),
        "non_v1_tables": list(sqlite_info.get("non_v1_tables", []) or [])[:50],
        "internal_tables": list(sqlite_info.get("internal_tables", []) or [])[:50],
        "named_game_tables": list(sqlite_info.get("named_game_tables", []) or [])[:50],
    }


def _cdb_stage_metrics(stage_data: Mapping[str, Any]) -> dict[str, int | float | str | bool]:
    metrics: dict[str, int | float | str | bool] = {}
    for key, value in stage_data.items():
        if key in {"status", "message", "warnings"}:
            continue
        if isinstance(value, (bool, int, float, str)):
            metrics[str(key)] = value
    return metrics


def _inspect_cdb_sample(
    report: ParserLabReport,
    path: Path,
    *,
    expected_size: int | None,
    expected_md5: str,
    expected_sha256: str,
    expected_output_sha256: str,
    certificate_path: Path | str | None,
    tally_path: Path | str | None,
    skip_signature: bool,
    output_sqlite_path: Path | str | None,
    overwrite: bool,
) -> str:
    """Dispatch .cdb inputs without touching UnityPy."""
    report.format_candidate = "cdb"
    try:
        prefix = _read_magic_prefix(path, 4)
    except OSError as exc:
        _add_stage(
            report,
            "format_dispatch",
            "failed",
            "The CDB file header could not be read.",
            errors=[_bounded_error(exc)],
        )
        return "failed"

    if len(prefix) < 4:
        _add_stage(
            report,
            "format_dispatch",
            "failed",
            "CDB input is shorter than the 4-byte format magic header.",
            metrics={"extension": ".cdb", "byte_size": len(prefix)},
        )
        return "failed"

    magic = struct.unpack_from("<I", prefix, 0)[0]
    if magic != V3_MAGIC:
        _add_stage(
            report,
            "format_dispatch",
            "unsupported",
            (
                f"No in-application reader is available for this CDB format "
                f"(magic 0x{magic:08x}; only Coneshell V3 0x{V3_MAGIC:08x} / DA 7A 00 03 is supported). "
                "No decryption or signature claim was attempted."
            ),
            metrics={"extension": ".cdb", "magic": f"0x{magic:08x}"},
        )
        return "unsupported"

    report.format_candidate = "coneshell_v3"
    _add_stage(
        report,
        "format_dispatch",
        "passed",
        "Detected Coneshell V3 CDB header (0x03007ADA / DA 7A 00 03); dispatching to read-only Coneshell V3 reader.",
        metrics={"extension": ".cdb", "magic": f"0x{magic:08x}"},
    )

    temp_dir_ctx: tempfile.TemporaryDirectory[str] | None = None
    try:
        if output_sqlite_path is None:
            temp_dir_ctx = tempfile.TemporaryDirectory(prefix="kyouka-cdb-inspect-")
            target_output = Path(temp_dir_ctx.name) / f"{path.stem}.sqlite"
            effective_overwrite = False
        else:
            target_output = Path(output_sqlite_path)
            effective_overwrite = bool(overwrite)

        cdb_report = inspect_cdb_v3(
            path,
            target_output,
            certificate_path=certificate_path,
            tally_path=tally_path,
            skip_signature=skip_signature,
            overwrite=effective_overwrite,
            expected_size=expected_size,
            expected_md5=expected_md5 or None,
            expected_sha256=expected_sha256 or None,
            expected_output_sha256=expected_output_sha256 or None,
        )
    finally:
        if temp_dir_ctx is not None:
            temp_dir_ctx.cleanup()

    report.rsa_signature = dict(cdb_report.get("rsa_signature") or {})
    report.aes_gcm = dict(cdb_report.get("aes_gcm") or {})
    report.sqlite_summary = _compact_sqlite_summary(cdb_report.get("sqlite") or {})
    output_info = cdb_report.get("output") or {}
    report.output_sha256 = str(output_info.get("sha256", "") or "")
    if output_sqlite_path is not None and output_info.get("promoted"):
        report.output_promoted = True
        report.output_path = str(output_info.get("path", "") or "")
    report.warnings = [str(item) for item in (cdb_report.get("warnings") or [])][:20]

    ordered_stages = (
        "path_safety",
        "cdb_header_dispatch",
        "v3_preprocessing",
        "certificate_key_derivation",
        "rsa_signature_verify",
        "aes_gcm_decrypt",
        "lz4_decompress",
        "sqlite_validation",
        "sqlite_schema_inventory",
        "output_integrity",
        "atomic_output_write",
        "internal",
    )
    stages_map = cdb_report.get("stages") or {}
    for stage_name in ordered_stages:
        stage_data = stages_map.get(stage_name)
        if not isinstance(stage_data, Mapping):
            continue
        if stage_name == "atomic_output_write" and output_sqlite_path is None and stage_data.get("status") == "passed":
            continue
        raw_status = str(stage_data.get("status", "failed"))
        stage_status: StageStatus = raw_status if raw_status in {"passed", "partial", "failed", "skipped", "unsupported"} else "failed"  # type: ignore[assignment]
        stage_msg = str(stage_data.get("message") or f"Coneshell V3 stage '{stage_name}': {stage_status}.")
        errors = [stage_msg] if stage_status == "failed" else []
        _add_stage(
            report,
            stage_name,
            stage_status,
            stage_msg,
            metrics=_cdb_stage_metrics(stage_data),
            errors=errors,
        )
    cdb_outcome = str(cdb_report.get("outcome", "failed"))
    if cdb_outcome == "partial" and not report.first_blocked_stage:
        if skip_signature:
            report.first_blocked_stage = "rsa_signature_verify"
        else:
            report.first_blocked_stage = "manifest_integrity"
    return cdb_outcome


def run_parser_lab(
    sample_path: Path | str,
    *,
    expected_size: int | None = None,
    expected_md5: str = "",
    expected_sha256: str = "",
    expected_output_sha256: str = "",
    max_objects: int = 100_000,
    max_text_samples: int = 20,
    certificate_path: Path | str | None = None,
    tally_path: Path | str | None = None,
    skip_signature: bool = False,
    output_sqlite_path: Path | str | None = None,
    overwrite: bool = False,
    typetree_path: Path | str | None = None,
) -> ParserLabReport:
    """Run a read-only, bounded diagnostic against one local sample file.

    The tool does not download, rewrite, convert, or rebuild the input.
    Coneshell V3 CDB files (0x03007ADA / DA 7A 00 03) dispatch to the read-only
    V3 reader; 0004.cdb, V2, and detached .sig files are reported unsupported.
    """
    path = Path(sample_path).expanduser()
    normalized_md5 = _normalize_expected_md5(expected_md5)
    normalized_sha256 = _normalize_expected_sha256(expected_sha256, "Expected input SHA-256")
    normalized_output_sha256 = _normalize_expected_sha256(expected_output_sha256, "Expected output SHA-256")
    if expected_size is not None and int(expected_size) < 0:
        raise ValueError("Expected size cannot be negative.")
    if int(max_objects) < 1:
        raise ValueError("max_objects must be at least 1.")
    if int(max_text_samples) < 0:
        raise ValueError("max_text_samples cannot be negative.")

    active_max_objects = min(1_000_000, int(max_objects))
    active_max_samples = min(100, int(max_text_samples))
    extension = path.suffix.casefold()
    report = ParserLabReport(
        input_path=str(path.resolve(strict=False)),
        input_name=path.name,
        extension=extension,
        inspected_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        operating_system=platform.platform(),
        python_version=sys.version.split()[0],
        application_version=__version__,
        expected_size=int(expected_size) if expected_size is not None else None,
        expected_md5=normalized_md5,
        expected_sha256=normalized_sha256,
        expected_output_sha256=normalized_output_sha256,
    )

    if not path.is_file():
        _add_stage(
            report,
            "input_read",
            "failed",
            "The sample path does not point to a readable file.",
            errors=[f"File not found: {path}"],
        )
        return _finalize(report)

    try:
        byte_size, actual_md5, sha256 = _hash_file(path)
    except OSError as exc:
        _add_stage(
            report,
            "input_read",
            "failed",
            "The sample could not be read to calculate its identity hashes.",
            errors=[_bounded_error(exc)],
        )
        return _finalize(report)

    report.byte_size = byte_size
    report.actual_md5 = actual_md5
    report.sha256 = sha256
    _add_stage(
        report,
        "input_read",
        "passed",
        "The sample was read without modifying it; byte size and identity hashes were recorded.",
        metrics={"byte_size": byte_size, "md5": actual_md5, "sha256": sha256},
    )

    integrity_errors: list[str] = []
    if expected_size is not None and byte_size != int(expected_size):
        integrity_errors.append(
            f"Size mismatch: expected {int(expected_size)} bytes, got {byte_size} bytes."
        )
    if normalized_md5 and actual_md5 != normalized_md5:
        integrity_errors.append(
            f"Content MD5 mismatch: expected {normalized_md5}, got {actual_md5}."
        )
    if normalized_sha256 and sha256 != normalized_sha256:
        integrity_errors.append(
            f"Input SHA-256 mismatch: expected {normalized_sha256}, got {sha256}."
        )

    if integrity_errors:
        _add_stage(
            report,
            "manifest_integrity",
            "failed",
            "The sample does not match the supplied manifest integrity metadata; parser execution was stopped.",
            metrics={
                "expected_size": int(expected_size) if expected_size is not None else -1,
                "actual_size": byte_size,
                "expected_md5": normalized_md5,
                "actual_md5": actual_md5,
                "expected_sha256": normalized_sha256,
                "actual_sha256": sha256,
            },
            errors=integrity_errors,
        )
        _add_stage(
            report,
            "format_dispatch",
            "skipped",
            "Parser dispatch was skipped because the sample failed its supplied integrity check.",
        )
        return _finalize(report)

    supplied_checks = (
        int(expected_size is not None)
        + int(bool(normalized_md5))
        + int(bool(normalized_sha256))
    )
    _add_stage(
        report,
        "manifest_integrity",
        "passed" if supplied_checks else "skipped",
        (
            "All supplied manifest size/MD5/SHA-256 checks passed."
            if supplied_checks
            else "No manifest reference was supplied; hashes are recorded as sample identity only."
        ),
        metrics={
            "checks_performed": supplied_checks,
            "actual_size": byte_size,
            "actual_md5": actual_md5,
            "actual_sha256": sha256,
        },
    )

    forced_outcome = ""
    if extension in SUPPORTED_UNITY_SUFFIXES:
        report.format_candidate = "unity"
        _add_stage(
            report,
            "format_dispatch",
            "passed",
            "The file extension selects the UnityPy diagnostic path; the actual format is not proven until UnityPy opens it.",
            metrics={"extension": extension},
        )
        _inspect_unity_bundle(
            report,
            path,
            max_objects=active_max_objects,
            max_text_samples=active_max_samples,
            typetree_path=typetree_path,
        )
    elif extension in CDB_EXTENSIONS:
        forced_outcome = _inspect_cdb_sample(
            report,
            path,
            expected_size=expected_size,
            expected_md5=normalized_md5,
            expected_sha256=normalized_sha256,
            expected_output_sha256=normalized_output_sha256,
            certificate_path=certificate_path,
            tally_path=tally_path,
            skip_signature=skip_signature,
            output_sqlite_path=output_sqlite_path,
            overwrite=overwrite,
        )
    elif extension in SIGNATURE_EXTENSIONS:
        report.format_candidate = "signature_companion"
        _add_stage(
            report,
            "format_dispatch",
            "unsupported",
            "No in-application reader is available for detached .sig signature companions. No decryption or signature claim was attempted.",
            metrics={"extension": extension},
        )
    else:
        _add_stage(
            report,
            "format_dispatch",
            "unsupported",
            "No parser is registered for this extension. The file identity hashes are still available.",
            metrics={"extension": extension or "(no extension)"},
        )

    return _finalize(report, forced_outcome=forced_outcome)


def save_parser_lab_report(report: ParserLabReport, report_path: Path | str) -> Path:
    """Atomically save a compact JSON report without overwriting the sample itself."""
    destination = Path(report_path).expanduser().resolve()
    sample = Path(report.input_path).resolve(strict=False)
    if destination == sample:
        raise ValueError("The JSON report path must not overwrite the sample file.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def format_parser_lab_summary(report: ParserLabReport) -> str:
    lines = [
        "Kyouka Parser Validation Lab",
        f"Sample: {report.input_name}",
        f"Application / UnityPy: {report.application_version} / {report.unitypy_version or 'not loaded'}",
        f"Python / OS: {report.python_version} / {report.operating_system}",
        f"Inspected UTC: {report.inspected_at_utc}",
        f"Bytes: {report.byte_size if report.byte_size is not None else 'unavailable'}",
        f"Expected size: {report.expected_size if report.expected_size is not None else 'not supplied'}",
        f"Actual MD5: {report.actual_md5 or 'unavailable'}",
        f"Expected MD5: {report.expected_md5 or 'not supplied'}",
        f"SHA-256: {report.sha256 or 'unavailable'}",
        f"Format candidate: {report.format_candidate}",
        f"SerializedFiles / Unity objects: {report.serialized_file_count if report.serialized_file_count is not None else 'n/a'} / {report.object_count}",
        f"Object scan truncated: {'yes' if report.object_scan_truncated else 'no'}",
        f"Object read failures / unparsed scripts: {report.object_read_failures} / {report.unparsed_script_objects}",
        f"Application version: {report.application_version}",
        f"UnityPy version: {report.unitypy_version or 'not loaded'}",
        f"TypeTree provider: {report.typetree_mode} ({report.typetree_status})",
        f"Outcome: {report.outcome.upper()}",
    ]
    if report.warnings:
        lines.append("Warnings:")
        for warn in report.warnings[:5]:
            lines.append(f"  - {warn}")
    if report.format_candidate == "coneshell_v3":
        lines.extend(
            [
                f"RSA signature: {report.rsa_signature.get('status', 'not_reached')}",
                f"AES-GCM: {report.aes_gcm.get('status', 'not_reached')}",
                (
                    f"SQLite quick_check / tables: {report.sqlite_summary.get('quick_check', 'n/a')} / "
                    f"{report.sqlite_summary.get('table_count', 'n/a')} "
                    f"(v1={report.sqlite_summary.get('v1_table_count', 'n/a')})"
                ),
                f"Output SQLite SHA-256: {report.output_sha256 or 'unavailable'}",
                f"Output promoted: {'yes -> ' + report.output_path if report.output_promoted else 'no'}",
            ]
        )
    if report.first_failed_stage:
        lines.append(f"First failed stage: {report.first_failed_stage}")
    elif report.first_blocked_stage:
        lines.append(f"First blocked stage: {report.first_blocked_stage}")
    lines.append("")
    for stage in report.stages:
        lines.append(f"[{stage.status.upper():11}] {stage.name}: {stage.message}")
        for error in stage.errors[:3]:
            lines.append(f"  - {error}")
    if report.object_type_counts:
        lines.append("")
        lines.append("Unity object types:")
        for name, count in sorted(report.object_type_counts.items()):
            lines.append(f"  {name}: {count}")
        lines.append(f"Japanese text fields: {report.japanese_text_field_count}")
    return "\n".join(lines)


__all__ = [
    "ParserLabReport",
    "ParserLabStage",
    "format_parser_lab_summary",
    "run_parser_lab",
    "save_parser_lab_report",
]
