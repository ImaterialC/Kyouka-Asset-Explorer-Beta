from __future__ import annotations

from abc import ABCMeta, abstractmethod
from pathlib import Path
from typing import Generic, TypeVar

from ..abc import AbstractFile
from ..config import Config, DownloadMode, ManifestType
from ..downloader import DownloadStatus, RobustDownloader
from ..files import FileContainer
from ..protocols import Downloadable, File, Readable

T = TypeVar("T", bound=File)


class AbstractManifest(
    AbstractFile,
    FileContainer[T],
    Downloadable,
    Readable,
    Generic[T],
    metaclass=ABCMeta,
):
    __slots__ = ("_version", "_downloader", "_download_mode")

    def __init__(
        self,
        path: Path | str,
        version: int,
        type_: ManifestType,
        size: int = 0,
        downloader: RobustDownloader | None = None,
    ) -> None:
        AbstractFile.__init__(self, path, type_, size)
        self._version: int = version
        self._files: list[T] | None = None
        self._downloader: RobustDownloader | None = downloader
        self._download_mode: DownloadMode | None = None

    @property
    def name(self) -> str:
        return self._name

    @property
    def path(self) -> Path:
        return self._path

    @property
    def url(self) -> str:
        endpoint = self._type.value % (str(self._version), self._name)
        return f"https://{Config.host.value}/{endpoint}"

    @property
    def version(self) -> int:
        return self._version

    @property
    def files(self) -> list[T]:
        if self._files is None:
            self._files = self._read()
        return self._files

    def bind_downloader(
        self,
        downloader: RobustDownloader | None,
        mode: DownloadMode | None = None,
    ) -> None:
        self._downloader = downloader
        self._download_mode = mode

    @abstractmethod
    def _read(self) -> list[T]:
        ...

    def download(
        self,
        downloader: RobustDownloader | None = None,
        *,
        mode: DownloadMode | None = None,
        quiet: bool = False,
    ) -> DownloadStatus:
        active_dl = downloader or self._downloader
        owns_dl = active_dl is None
        dl = active_dl or RobustDownloader()
        active_mode = mode or self._download_mode
        # Top-level manifests (size == 0) should refresh when redownload is requested
        # or if not yet present; sub-manifests with exact size verify against manifest size.
        try:
            return dl.download(
                self.url,
                self.path,
                expected_size=self.size,
                mode=active_mode,
                quiet=quiet,
            )
        finally:
            if owns_dl:
                dl.close()
