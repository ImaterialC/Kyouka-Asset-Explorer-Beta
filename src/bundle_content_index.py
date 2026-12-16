from __future__ import annotations

import base64
import binascii
import json
import os
import struct
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Iterator


INDEX_FORMAT_VERSION = 6
VALID_SCAN_STATUSES = frozenset({"complete", "partial", "failed"})
_BASE64_BYTES = frozenset(
    b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="
)
_BASE64_NO_PAD_BYTES = frozenset(
    b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
)


_CONTENT_INDEX_LOCK = threading.RLock()


@contextmanager
def _content_index_transaction_lock(path: Path) -> Iterator[None]:
    """Serialize content-index read/merge/write transactions across processes.

    The lock file is persistent: unlinking it after release can let a waiter
    lock a different inode while another process still holds the original.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(f"{path.name}.lock")
    with _CONTENT_INDEX_LOCK:
        with lock_path.open("a+b") as lock_file:
            if os.name == "nt":
                import msvcrt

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



@dataclass(frozen=True)
class BundleContentSummary:
    """Counts of supported Unity object categories inside one AssetBundle."""

    story_assets: int = 0
    text_assets: int = 0
    spine_assets: int = 0
    image_assets: int = 0
    unparsed_script_objects: int = 0
    parsed_script_objects: int = 0
    scan_status: str = "complete"

    @property
    def supported_assets(self) -> int:
        return (
            self.story_assets
            + self.text_assets
            + self.spine_assets
            + self.image_assets
        )

    def matches(self, profile: str) -> bool:
        """Return whether this bundle contains at least one object for a profile."""
        value = profile.value if isinstance(profile, BundleContentProfile) else str(profile or BundleContentProfile.ALL.value)
        if value not in BundleContentProfile.choices():
            raise ValueError(f"Unknown AssetBundle content profile: {profile}")
        # Never exclude a bundle based on a partial or failed scan summary:
        # conservatively retain it so potential text/assets are not silently dropped.
        if self.scan_status != "complete":
            return True
        if value == BundleContentProfile.ALL.value:
            return self.supported_assets > 0
        # Keep script objects whose custom TypeTree was unavailable in
        # text/story profiles. Their contents remain unknown, so dropping the
        # bundle could silently omit translation data.
        if value == BundleContentProfile.TEXT_AND_STORY.value:
            return (
                self.text_assets
                + self.story_assets
                + self.unparsed_script_objects
                > 0
            )
        if value == BundleContentProfile.STORY_ONLY.value:
            return self.story_assets + self.unparsed_script_objects > 0
        if value == BundleContentProfile.TEXT_ONLY.value:
            return self.text_assets + self.unparsed_script_objects > 0
        if value == BundleContentProfile.IMAGES_ONLY.value:
            return self.image_assets > 0
        if value == BundleContentProfile.SPINE_ONLY.value:
            return self.spine_assets > 0
        raise ValueError(f"Unknown AssetBundle content profile: {profile}")


class BundleContentProfile(str, Enum):
    """String profile IDs shared by GUI, CLI, bundle parser, and content index."""

    ALL = "all"
    TEXT_AND_STORY = "text_story"
    STORY_ONLY = "story"
    TEXT_ONLY = "text"
    IMAGES_ONLY = "images"
    SPINE_ONLY = "spine"

    @classmethod
    def choices(cls) -> tuple[str, ...]:
        return tuple(item.value for item in cls)

    @classmethod
    def label(cls, value: str) -> str:
        return {
            cls.ALL.value: "All supported content",
            cls.TEXT_AND_STORY.value: "Text + Story (no images / Spine)",
            cls.STORY_ONLY.value: "Storydata only",
            cls.TEXT_ONLY.value: "TextAssets only (no Story / Spine)",
            cls.IMAGES_ONLY.value: "Images only",
            cls.SPINE_ONLY.value: "Spine (.cysp/.skel)",
        }.get(value, value)


class TextAssetPayloadKind(str, Enum):
    """Structural payload classification for Unity TextAsset m_Script bytes."""

    EMPTY = "empty"
    SPINE_CYSP = "spine_cysp"
    JSON = "json"
    UTF8_TEXT = "utf8_text"
    UTF16_UNSUPPORTED = "utf16_unsupported"
    STORY_BINARY = "story_binary"
    BINARY_OPAQUE = "binary_opaque"


def _bounded_payload_prefix_and_len(
    payload: bytes | bytearray | memoryview | str | None,
    max_sniff_bytes: int,
) -> tuple[bytes, int]:
    """Return ``(head_bytes, full_byte_length)`` without unbounded copies."""
    if payload is None:
        return b"", 0
    limit = max(64, int(max_sniff_bytes))
    if isinstance(payload, (bytes, bytearray, memoryview)):
        full_len = len(payload)
        return bytes(payload[:limit]), full_len
    if isinstance(payload, str):
        if not payload:
            return b"", 0
        if len(payload) <= limit:
            encoded = payload.encode("utf-8", errors="surrogateescape")
            return encoded[:limit], len(encoded)
        head = payload[:limit].encode("utf-8", errors="surrogateescape")[:limit]
        # Compute exact byte length only if bounded; otherwise use lower bound len(payload).
        if len(payload) <= 2_000_000:
            full_len = sum(
                len(payload[i : i + 65536].encode("utf-8", errors="surrogateescape"))
                for i in range(0, len(payload), 65536)
            )
        else:
            full_len = max(len(payload), len(head))
        return head, full_len
    return b"", 0


def _unmask_story_bytes(raw: bytes) -> bytes:
    return bytes(255 - byte if byte > 127 else byte for byte in raw)


def _looks_like_story_binary(head: bytes, full_len: int) -> bool:
    """Structurally validate a Story binary command stream against full payload length."""
    if len(head) < 6 or full_len < 6:
        return False
    offset = 0
    saw_valid_arg = False
    while offset + 6 <= len(head):
        cmd_id = int(struct.unpack(">H", head[offset : offset + 2])[0])
        arg_len = int(struct.unpack(">i", head[offset + 2 : offset + 6])[0])
        if arg_len < 0:
            return False
        if arg_len == 0:
            offset += 6
            if offset == full_len:
                return saw_valid_arg or (cmd_id > 0 and full_len == 6)
            continue

        # Positive argument length: must fit within full payload length.
        if offset + 6 + arg_len > full_len:
            return False
        if arg_len > 64 * 1024 * 1024:
            return False

        arg_start = offset + 6
        if arg_start + arg_len <= len(head):
            unmasked = _unmask_story_bytes(head[arg_start : arg_start + arg_len])
            if not unmasked or any(b not in _BASE64_BYTES for b in unmasked):
                return False
            try:
                base64.b64decode(unmasked, validate=True)
            except (binascii.Error, ValueError):
                return False
            saw_valid_arg = True
            next_off = arg_start + arg_len
            if next_off + 4 <= len(head):
                next_len = int(struct.unpack(">i", head[next_off : next_off + 4])[0])
                if next_len < 0:
                    return False
                if next_len > 0 and next_off + 4 + next_len > full_len:
                    return False
            return True

        # First argument exceeds max_sniff_bytes: validate all sampled prefix bytes
        # as strict non-padded Base64 alphabet characters against full_len.
        if arg_len % 4 != 0:
            return False
        sampled = _unmask_story_bytes(head[arg_start:])
        if len(sampled) < 16:
            return False
        if any(b not in _BASE64_NO_PAD_BYTES for b in sampled):
            return False
        return True

    return saw_valid_arg


def _decode_utf8_prefix(head: bytes, is_truncated_prefix: bool) -> str | None:
    """Strictly decode a UTF-8 prefix, tolerating a split multibyte char at the cut."""
    if not head:
        return ""
    if b"\x00" in head:
        return None
    if head.startswith(b"\xef\xbb\xbf"):
        head = head[3:]
    if not head:
        return ""
    max_trim = 3 if is_truncated_prefix else 0
    for trim in range(max_trim + 1):
        candidate = head[:-trim] if trim else head
        if not candidate:
            return ""
        try:
            return candidate.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            if trim < max_trim and exc.start >= len(head) - 3:
                continue
            return None
    return None


def sniff_text_asset_payload(
    payload: bytes | bytearray | memoryview | str | None,
    *,
    max_sniff_bytes: int = 4096,
) -> TextAssetPayloadKind:
    """Classify the structural format of a Unity TextAsset payload using bounded sniffing."""
    head, full_len = _bounded_payload_prefix_and_len(payload, max_sniff_bytes)
    if not head:
        return TextAssetPayloadKind.EMPTY
    if head.startswith(b"CYSP"):
        return TextAssetPayloadKind.SPINE_CYSP
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return TextAssetPayloadKind.UTF16_UNSUPPORTED
    if _looks_like_story_binary(head, full_len):
        return TextAssetPayloadKind.STORY_BINARY
    decoded_head = _decode_utf8_prefix(head, is_truncated_prefix=full_len > len(head))
    if decoded_head is not None:
        stripped = decoded_head.lstrip()
        if stripped.startswith(("{", "[")):
            return TextAssetPayloadKind.JSON
        return TextAssetPayloadKind.UTF8_TEXT
    return TextAssetPayloadKind.BINARY_OPAQUE


def classify_text_asset_name(
    name: str | None,
    bundle_name: str | None = None,
    *,
    payload: Any = None,
) -> str:
    """Classify a TextAsset into a semantic content category.

    When ``payload`` is supplied, structural payload sniffing takes precedence
    over filename hints on conflict (e.g. a JSON payload in a file named
    ``storydata_*`` is classified as ``text``, while a Story binary payload in
    a generic filename is classified as ``story``).
    """
    value = str(name or "").strip().casefold()
    bundle = str(bundle_name or "").strip().casefold()

    kind: TextAssetPayloadKind | None = None
    if payload is not None:
        kind = sniff_text_asset_payload(payload)
        if kind == TextAssetPayloadKind.SPINE_CYSP:
            return BundleContentProfile.SPINE_ONLY.value
        if kind == TextAssetPayloadKind.STORY_BINARY:
            return BundleContentProfile.STORY_ONLY.value

    if value.endswith((".cysp", ".skel", ".skel.bytes")):
        return BundleContentProfile.SPINE_ONLY.value
    if kind == TextAssetPayloadKind.JSON:
        return BundleContentProfile.TEXT_ONLY.value
    if value.endswith((".atlas", ".atlas.txt")):
        return BundleContentProfile.TEXT_ONLY.value
    if kind == TextAssetPayloadKind.UTF8_TEXT:
        if "storydata" in value:
            return BundleContentProfile.STORY_ONLY.value
        return BundleContentProfile.TEXT_ONLY.value
    if "storydata" in value or "storydata" in bundle:
        return BundleContentProfile.STORY_ONLY.value
    return BundleContentProfile.TEXT_ONLY.value


class BundleContentIndex:
    """Persistent, hash-keyed inventory used to skip known-irrelevant bundles."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._bundles: dict[str, dict[str, Any]] = {}
        self._pending_updates: dict[str, dict[str, Any]] = {}
        self._dirty = False
        self._load()

    @staticmethod
    def _key(
        bundle_hash: str,
        raw_path: str,
        *,
        manifest_content_md5: str = "",
        local_sha256: str = "",
        typetree_fingerprint: str = "",
    ) -> str | None:
        normalized_path = str(raw_path).replace("\\", "/").casefold()
        normalized_md5 = str(manifest_content_md5 or "").strip().casefold()
        normalized_sha256 = str(local_sha256 or "").strip().casefold()
        normalized_fp = str(typetree_fingerprint or "").strip()
        if normalized_md5:
            if len(normalized_md5) != 32 or any(
                character not in "0123456789abcdef" for character in normalized_md5
            ):
                return None
            freshness = "manifest-md5:" + normalized_md5
        elif normalized_sha256:
            if len(normalized_sha256) != 64 or any(
                character not in "0123456789abcdef" for character in normalized_sha256
            ):
                return None
            freshness = "local-sha256:" + normalized_sha256
        else:
            # Pool tokens and file sizes are not byte-level content identity.
            return None
        key = (
            "sha:" + str(bundle_hash or "").casefold()
            + "|path:" + normalized_path
            + "|" + freshness
        )
        if normalized_fp:
            key += "|tt:" + normalized_fp
        return key

    def _read_persisted_bundles(self) -> dict[str, dict[str, Any]]:
        """Read the latest usable on-disk snapshot, treating damage as a cache miss."""
        if not self.path.is_file():
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or raw.get("format_version") != INDEX_FORMAT_VERSION:
                return {}
            entries = raw.get("bundles")
            if not isinstance(entries, dict):
                return {}
            return {
                str(key): value
                for key, value in entries.items()
                if isinstance(value, dict)
            }
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            # A damaged cache must never make a download unavailable. Unknown
            # bundles simply fall back to a one-time scan.
            return {}

    def _load(self) -> None:
        self._bundles = self._read_persisted_bundles()

    def lookup(
        self,
        bundle_hash: str,
        size: int,
        raw_path: str,
        *,
        manifest_content_md5: str = "",
        local_sha256: str = "",
        typetree_fingerprint: str = "",
    ) -> BundleContentSummary | None:
        normalized_fp = str(typetree_fingerprint or "").strip()
        key = self._key(
            bundle_hash,
            raw_path,
            manifest_content_md5=manifest_content_md5,
            local_sha256=local_sha256,
            typetree_fingerprint=normalized_fp,
        )
        if key is None:
            return None
        entry = self._bundles.get(key)
        if entry is None:
            return None
        try:
            if int(entry.get("size", -1)) != int(size):
                return None
            normalized_md5 = str(manifest_content_md5 or "").strip().casefold()
            if str(entry.get("manifest_content_md5", "")).strip().casefold() != normalized_md5:
                return None
            if not normalized_md5 and str(entry.get("local_sha256", "")).strip().casefold() != str(
                local_sha256 or ""
            ).strip().casefold():
                return None
            if str(entry.get("typetree_fingerprint", "") or "").strip() != normalized_fp:
                return None
            counts = entry["content"]
            raw_val = counts.get("scan_status")
            if raw_val is None or str(raw_val).strip() == "":
                raw_val = entry.get("scan_status")
            raw_status = str(raw_val or "").strip().casefold()
            scan_status = raw_status if raw_status in VALID_SCAN_STATUSES else "partial"
            return BundleContentSummary(
                story_assets=max(0, int(counts.get("story_assets", 0))),
                text_assets=max(0, int(counts.get("text_assets", 0))),
                spine_assets=max(0, int(counts.get("spine_assets", 0))),
                image_assets=max(0, int(counts.get("image_assets", 0))),
                unparsed_script_objects=max(
                    0, int(counts.get("unparsed_script_objects", 0))
                ),
                parsed_script_objects=max(
                    0, int(counts.get("parsed_script_objects", 0))
                ),
                scan_status=scan_status,
            )
        except (KeyError, TypeError, ValueError):
            return None

    def store(
        self,
        bundle_hash: str,
        size: int,
        raw_path: str,
        bundle_name: str,
        summary: BundleContentSummary,
        *,
        manifest_content_md5: str = "",
        local_sha256: str = "",
        typetree_fingerprint: str = "",
        persist: bool = True,
    ) -> None:
        normalized_fp = str(typetree_fingerprint or "").strip()
        key = self._key(
            bundle_hash,
            raw_path,
            manifest_content_md5=manifest_content_md5,
            local_sha256=local_sha256,
            typetree_fingerprint=normalized_fp,
        )
        if key is None:
            return
        raw_status = str(getattr(summary, "scan_status", "") or "").strip().casefold()
        scan_status = raw_status if raw_status in VALID_SCAN_STATUSES else "partial"
        content_dict = asdict(summary)
        content_dict["scan_status"] = scan_status
        self._bundles[key] = {
            "hash": bundle_hash,
            "size": int(size),
            "path": raw_path,
            "name": bundle_name,
            "manifest_content_md5": str(manifest_content_md5 or "").strip().casefold(),
            "local_sha256": str(local_sha256 or "").strip().casefold(),
            "typetree_fingerprint": normalized_fp,
            "scan_status": scan_status,
            "content": content_dict,
        }
        self._pending_updates[key] = self._bundles[key]
        self._dirty = True
        if persist:
            self.save()

    def save(self) -> None:
        """Merge this instance's pending entries into the latest shared cache.

        Instances may have loaded different snapshots. Replacing the file with
        a stale full in-memory copy would discard entries written by another
        Kyouka process, so only this instance's pending keys are merged while
        holding the persistent inter-process transaction lock.
        """
        if not self._dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary: Path | None = None
        with _content_index_transaction_lock(self.path):
            merged = self._read_persisted_bundles()
            merged.update(self._pending_updates)
            payload = {
                "format_version": INDEX_FORMAT_VERSION,
                "bundles": merged,
            }
            try:
                descriptor, temporary_name = tempfile.mkstemp(
                    prefix=f".{self.path.name}.",
                    suffix=f".{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex}.tmp",
                    dir=self.path.parent,
                )
                temporary = Path(temporary_name)
                with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
                    stream.write(json.dumps(payload, indent=2, ensure_ascii=False))
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, self.path)
                temporary = None
                self._bundles = merged
                self._pending_updates.clear()
                self._dirty = False
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)

    @property
    def dirty(self) -> bool:
        return self._dirty

    @property
    def indexed_bundles(self) -> int:
        return len(self._bundles)


__all__ = [
    "BundleContentIndex",
    "BundleContentProfile",
    "BundleContentSummary",
    "INDEX_FORMAT_VERSION",
    "TextAssetPayloadKind",
    "VALID_SCAN_STATUSES",
    "classify_text_asset_name",
    "sniff_text_asset_payload",
]
