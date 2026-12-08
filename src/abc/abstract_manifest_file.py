from __future__ import annotations

from abc import ABCMeta
from pathlib import Path
from typing import Generic, TypeVar

from ..config import AssetType, Config, DownloadMode, ManifestType
from ..downloader import DownloadStatus, RobustDownloader, TransferTelemetryMailbox
from ..protocols import Downloadable
from .abstract_file import AbstractFile

T = TypeVar("T")


class AbstractManifestFile(
    AbstractFile,
    Downloadable,
    Generic[T],
    metaclass=ABCMeta,
):
    def __init__(
        self,
        path: Path | str,
        hash_: str,
        type_: T,
        size: int = 0,
        version: int = 0,
    ) -> None:
        AbstractFile.__init__(self, path, type_, size)
        self._hash = hash_
        self._version = version

    @property
    def hash(self) -> str:
        return self._hash

    @property
    def url(self) -> str:
        if isinstance(self._type, ManifestType):
            endpoint = f"{self._type.value % (self._version, self.name)}"
        else:
            endpoint = f"{self._type.value}/{self._hash[:2]}/{self._hash}"

        return f"https://{Config.host.value}/{endpoint}"

    def download(
        self,
        downloader: RobustDownloader | None = None,
        *,
        mode: DownloadMode | None = None,
        quiet: bool = False,
        telemetry: TransferTelemetryMailbox | None = None,
        transfer_name: str | None = None,
        target_id: str = "",
    ) -> DownloadStatus:
        owns_downloader = downloader is None
        dl = downloader or RobustDownloader()
        try:
            download_options: dict[str, object] = {
                "expected_size": self.size,
                "expected_md5": str(getattr(self, "content_md5", "") or ""),
                "mode": mode,
                "quiet": quiet,
                "telemetry": telemetry,
                "transfer_name": transfer_name or self.name,
            }
            if target_id:
                download_options["target_id"] = target_id
            if self.size <= 0:
                if self._type == AssetType.SOUND:
                    download_options["max_bytes"] = (
                        dl.settings.max_unknown_size_sound_bytes
                    )
                elif self._type == AssetType.MOVIE:
                    download_options["max_bytes"] = (
                        dl.settings.max_unknown_size_movie_bytes
                    )
            return dl.download(
                self.url,
                self.path,
                **download_options,
            )
        finally:
            if owns_downloader:
                dl.close()
