from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any


INDEX_FORMAT_VERSION = 3


@dataclass(frozen=True)
class BundleContentSummary:
    """Counts of supported Unity object categories inside one AssetBundle."""

    story_assets: int = 0
    text_assets: int = 0
    spine_assets: int = 0
    image_assets: int = 0
    unparsed_script_objects: int = 0
    parsed_script_objects: int = 0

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
            cls.SPINE_ONLY.value: "Spine .cysp only",
        }.get(value, value)


def classify_text_asset_name(
    name: str | None,
    bundle_name: str | None = None,
) -> str:
    """Classify a TextAsset from its internal name, with a story-bundle fallback."""
    value = str(name or "").casefold()
    bundle = str(bundle_name or "").casefold()
    if ".cysp" in value:
        return BundleContentProfile.SPINE_ONLY.value
    if "storydata" in value or "storydata" in bundle:
        return BundleContentProfile.STORY_ONLY.value
    return BundleContentProfile.TEXT_ONLY.value


class BundleContentIndex:
    """Persistent, hash-keyed inventory used to skip known-irrelevant bundles."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._bundles: dict[str, dict[str, Any]] = {}
        self._dirty = False
        self._load()

    @staticmethod
    def _key(
        bundle_hash: str,
        raw_path: str,
        *,
        manifest_content_md5: str = "",
        local_sha256: str = "",
    ) -> str | None:
        normalized_path = str(raw_path).replace("\\", "/").casefold()
        normalized_md5 = str(manifest_content_md5 or "").strip().casefold()
        normalized_sha256 = str(local_sha256 or "").strip().casefold()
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
        return (
            "sha:" + str(bundle_hash or "").casefold()
            + "|path:" + normalized_path
            + "|" + freshness
        )

    def _load(self) -> None:
        if not self.path.is_file():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or raw.get("format_version") != INDEX_FORMAT_VERSION:
                return
            entries = raw.get("bundles")
            if isinstance(entries, dict):
                self._bundles = {
                    str(key): value
                    for key, value in entries.items()
                    if isinstance(value, dict)
                }
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            # A damaged cache must never make a download unavailable. Unknown
            # bundles simply fall back to a one-time scan.
            self._bundles = {}

    def lookup(
        self,
        bundle_hash: str,
        size: int,
        raw_path: str,
        *,
        manifest_content_md5: str = "",
        local_sha256: str = "",
    ) -> BundleContentSummary | None:
        key = self._key(
            bundle_hash,
            raw_path,
            manifest_content_md5=manifest_content_md5,
            local_sha256=local_sha256,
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
            counts = entry["content"]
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
        persist: bool = True,
    ) -> None:
        key = self._key(
            bundle_hash,
            raw_path,
            manifest_content_md5=manifest_content_md5,
            local_sha256=local_sha256,
        )
        if key is None:
            return
        self._bundles[key] = {
            "hash": bundle_hash,
            "size": int(size),
            "path": raw_path,
            "name": bundle_name,
            "manifest_content_md5": str(manifest_content_md5 or "").strip().casefold(),
            "local_sha256": str(local_sha256 or "").strip().casefold(),
            "content": asdict(summary),
        }
        self._dirty = True
        if persist:
            self.save()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        payload = {
            "format_version": INDEX_FORMAT_VERSION,
            "bundles": self._bundles,
        }
        try:
            temporary.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            temporary.replace(self.path)
            self._dirty = False
        finally:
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
    "classify_text_asset_name",
]
