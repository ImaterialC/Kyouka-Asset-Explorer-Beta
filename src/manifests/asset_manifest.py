from __future__ import annotations

from ..config import ManifestType
from ..downloader import RobustDownloader
from .manifest import AbstractManifest, Manifest


class AssetManifest(AbstractManifest[Manifest]):
    def __init__(self, version: int, downloader: RobustDownloader | None = None):
        AbstractManifest.__init__(
            self,
            "manifest_assetmanifest",
            version,
            ManifestType.ASSET,
            downloader=downloader,
        )

    def _read(self) -> list[Manifest]:
        self.download()
        with self.path.open("r", encoding="utf-8", errors="replace") as f:
            rows = f.readlines()
        files: list[Manifest] = []
        for row in rows:
            line = row.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) < 5:
                continue
            path, hash_, _, _, size, *_ = parts
            manifest = Manifest(
                path,
                hash_,
                self.version,
                ManifestType.ASSET,
                int(size),
                downloader=self._downloader,
            )
            files.append(manifest)
        return files
