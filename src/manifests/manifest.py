from __future__ import annotations

from pathlib import Path

from ..abc.abstract_manifest_file import AbstractManifestFile
from ..asset_bundle import AssetBundle
from ..config import ManifestType
from ..downloader import RobustDownloader
from .abstract_manifest import AbstractManifest


class Manifest(
    AbstractManifestFile,
    AbstractManifest[AssetBundle],
):
    def __init__(
        self,
        path: Path | str,
        hash_: str,
        version: int,
        type_: ManifestType,
        size: int = 0,
        downloader: RobustDownloader | None = None,
    ) -> None:
        AbstractManifest.__init__(
            self, path, version, type_, size, downloader=downloader
        )
        AbstractManifestFile.__init__(self, path, hash_, type_, size, version)

    def _read(self) -> list[AssetBundle]:
        self.download(downloader=self._downloader, mode=self._download_mode)
        with self.path.open("r", encoding="utf-8", errors="replace") as f:
            rows = f.readlines()
        files: list[AssetBundle] = []
        for row in rows:
            line = row.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) < 5:
                continue
            path, _old_hash, new_hash, _, size, *_ = parts
            files.append(AssetBundle(path, new_hash, int(size)))
        return files
