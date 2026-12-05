from __future__ import annotations

import logging
from pathlib import Path

from ..config import ManifestType
from ..downloader import RobustDownloader
from .manifest import AbstractManifest, Manifest


_LOGGER = logging.getLogger(__name__)


class AssetManifest(AbstractManifest[Manifest]):
    def __init__(
        self,
        version: int,
        downloader: RobustDownloader | None = None,
        base_dir: Path | None = None,
    ):
        AbstractManifest.__init__(
            self,
            "manifest_assetmanifest",
            version,
            ManifestType.ASSET,
            downloader=downloader,
            base_dir=base_dir,
        )

    def _read(self) -> list[Manifest]:
        self.download(quiet=True)
        with self.path.open("r", encoding="utf-8", errors="replace") as f:
            rows = f.readlines()
        files: list[Manifest] = []
        for row_number, row in enumerate(rows, start=1):
            line = row.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) < 5:
                _LOGGER.warning(
                    "Skipping malformed %s row %d: expected at least 5 columns, got %d.",
                    self.name,
                    row_number,
                    len(parts),
                )
                continue
            path, hash_, _, _, raw_size, *_ = parts
            if not path.strip():
                _LOGGER.warning(
                    "Skipping malformed %s row %d with an empty manifest path.",
                    self.name,
                    row_number,
                )
                continue
            try:
                size = int(raw_size)
            except (TypeError, ValueError, OverflowError):
                _LOGGER.warning(
                    "Skipping malformed %s row %d for %s: invalid size %r.",
                    self.name,
                    row_number,
                    path,
                    raw_size,
                )
                continue
            if size < 0:
                _LOGGER.warning(
                    "Skipping malformed %s row %d for %s: negative size %d.",
                    self.name,
                    row_number,
                    path,
                    size,
                )
                continue
            manifest = Manifest(
                path,
                hash_,
                self.version,
                ManifestType.ASSET,
                size,
                downloader=self._downloader,
                base_dir=self._base_dir,
            )
            files.append(manifest)
        return files
