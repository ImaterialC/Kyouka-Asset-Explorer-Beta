from __future__ import annotations

from abc import ABCMeta
from pathlib import Path
from typing import Generic, TypeVar

from ..config import Config, DownloadMode, ManifestType
from ..downloader import DownloadStatus, RobustDownloader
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
        *,
        content_md5: str = "",
    ) -> None:
        AbstractFile.__init__(self, path, type_, size)
        self._hash = hash_
        self._content_md5 = str(content_md5 or "").strip().casefold()
        self._version = version

    @property
    def hash(self) -> str:
        """Return the CDN pool token retained for URL/cache compatibility."""
        return self._hash

    @property
    def cdn_pool_token(self) -> str:
        """Return the path token used to construct the CDN pool URL."""
        return self._hash

    @property
    def content_md5(self) -> str:
        """Return the manifest's full byte-level MD5, if this file has one."""
        return str(getattr(self, "_content_md5", "") or "")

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
    ) -> DownloadStatus:
        owns_downloader = downloader is None
        dl = downloader or RobustDownloader()
        try:
            return dl.download(
                self.url,
                self.path,
                expected_size=self.size,
                expected_md5=self.content_md5 or None,
                mode=mode,
                quiet=quiet,
            )
        finally:
            if owns_downloader:
                dl.close()
