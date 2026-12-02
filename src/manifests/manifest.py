from __future__ import annotations

from pathlib import Path

from ..abc.abstract_manifest_file import AbstractManifestFile
from ..asset_bundle import AssetBundle
from ..config import DownloadMode, ManifestType
from ..downloader import DownloadStatus, RobustDownloader
from .abstract_manifest import AbstractManifest


class Manifest(
    AbstractManifest[AssetBundle],
    AbstractManifestFile,
):
    def __init__(
        self,
        path: Path | str,
        hash_: str,
        version: int,
        type_: ManifestType,
        size: int = 0,
        downloader: RobustDownloader | None = None,
        base_dir: Path | None = None,
    ) -> None:
        AbstractManifest.__init__(
            self,
            path,
            version,
            type_,
            size,
            downloader=downloader,
            base_dir=base_dir,
        )
        # Keep hash metadata from AbstractManifestFile without clobbering the
        # versioned manifest path managed by AbstractManifest.
        self._hash = hash_

    def download(
        self,
        downloader: RobustDownloader | None = None,
        *,
        mode: DownloadMode | None = None,
        quiet: bool = False,
    ) -> DownloadStatus:
        return AbstractManifest.download(
            self, downloader=downloader, mode=mode, quiet=quiet
        )

    def _read(self) -> list[AssetBundle]:
        self.download(downloader=self._downloader, mode=self._download_mode, quiet=True)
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
            path, content_md5, pool_token, _, size, *_ = parts
            files.append(
                AssetBundle(
                    path,
                    pool_token,
                    int(size),
                    content_md5=content_md5,
                    base_dir=self._base_dir,
                    manifest_name=self.name,
                    truth_version=self.version,
                )
            )
        return files
