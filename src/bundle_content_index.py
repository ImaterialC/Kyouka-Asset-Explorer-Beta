from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


INDEX_FORMAT_VERSION = 1


@dataclass(frozen=True)
class BundleContentSummary:
    """Counts of supported Unity object categories inside one AssetBundle."""

    story_assets: int = 0
    text_assets: int = 0
    spine_assets: int = 0
    image_assets: int = 0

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
        value = str(profile or BundleContentProfile.ALL.value)
        if value == BundleContentProfile.ALL.value:
            return self.supported_assets > 0
        if value == BundleContentProfile.TEXT_AND_STORY.value:
            return self.text_assets + self.story_assets > 0
        if value == BundleContentProfile.STORY_ONLY.value:
            return self.story_assets > 0
        if value == BundleContentProfile.TEXT_ONLY.value:
            return self.text_assets > 0
        if value == BundleContentProfile.IMAGES_ONLY.value:
            return self.image_assets > 0
        if value == BundleContentProfile.SPINE_ONLY.value:
            return self.spine_assets > 0
        raise ValueError(f"Unknown AssetBundle content profile: {profile}")


class BundleContentProfile:
    """String constants shared by GUI, CLI, bundle parser, and the content index."""

    ALL = type("Profile", (), {"value": "all"})()
    TEXT_AND_STORY = type("Profile", (), {"value": "text_story"})()
    STORY_ONLY = type("Profile", (), {"value": "story"})()
    TEXT_ONLY = type("Profile", (), {"value": "text"})()
    IMAGES_ONLY = type("Profile", (), {"value": "images"})()
    SPINE_ONLY = type("Profile", (), {"value": "spine"})()

    CHOICES = (
        ALL.value,
        TEXT_AND_STORY.value,
        STORY_ONLY.value,
        TEXT_ONLY.value,
        IMAGES_ONLY.value,
        SPINE_ONLY.value,
    )

    LABELS = {
        ALL.value: "All supported content",
        TEXT_AND_STORY.value: "Text + Story (no images / Spine)",
        STORY_ONLY.value: "Storydata only",
        TEXT_ONLY.value: "TextAssets only (no Story / Spine)",
        IMAGES_ONLY.value: "Images only",
        SPINE_ONLY.value: "Spine .cysp only",
    }


def classify_text_asset_name(name: str | None) -> str:
    """Classify a TextAsset by its internal Unity object name."""
    value = str(name or "").casefold()
    if "storydata" in value:
        return BundleContentProfile.STORY_ONLY.value
    if ".cysp" in value:
        return BundleContentProfile.SPINE_ONLY.value
    return BundleContentProfile.TEXT_ONLY.value


class BundleContentIndex:
    """Persistent, hash-keyed inventory used to skip known-irrelevant bundles."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._bundles: dict[str, dict[str, Any]] = {}
        self._load()

    @staticmethod
    def _key(bundle_hash: str, raw_path: str) -> str:
        if bundle_hash:
            return "sha:" + bundle_hash.casefold()
        return "path:" + str(raw_path).casefold()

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
    ) -> BundleContentSummary | None:
        entry = self._bundles.get(self._key(bundle_hash, raw_path))
        if entry is None:
            return None
        try:
            if int(entry.get("size", -1)) != int(size):
                return None
            counts = entry["content"]
            return BundleContentSummary(
                story_assets=max(0, int(counts.get("story_assets", 0))),
                text_assets=max(0, int(counts.get("text_assets", 0))),
                spine_assets=max(0, int(counts.get("spine_assets", 0))),
                image_assets=max(0, int(counts.get("image_assets", 0))),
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
    ) -> None:
        self._bundles[self._key(bundle_hash, raw_path)] = {
            "hash": bundle_hash,
            "size": int(size),
            "path": raw_path,
            "name": bundle_name,
            "content": asdict(summary),
        }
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
        finally:
            temporary.unlink(missing_ok=True)

    @property
    def indexed_bundles(self) -> int:
        return len(self._bundles)


__all__ = [
    "BundleContentIndex",
    "BundleContentProfile",
    "BundleContentSummary",
    "classify_text_asset_name",
]
