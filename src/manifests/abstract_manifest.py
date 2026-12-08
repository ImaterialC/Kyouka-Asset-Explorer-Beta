from __future__ import annotations

from abc import ABCMeta, abstractmethod
import logging
from pathlib import Path
from typing import Generic, TypeVar

from ..abc import AbstractFile
from ..config import Config, DownloadMode, ManifestType
from ..downloader import DownloadStatus, RobustDownloader, TransferTelemetryMailbox
from ..files import FileContainer
from ..protocols import Downloadable, File, Readable

T = TypeVar("T", bound=File)

_LOGGER = logging.getLogger(__name__)


def parse_manifest_row(
    row: str,
    *,
    manifest_name: str,
) -> tuple[str, str, str, int] | None:
    """Parse one manifest record, skipping malformed entries without aborting the file."""
    line = row.strip()
    if not line:
        return None
    parts = line.split(",")
    if len(parts) < 5:
        _LOGGER.warning(
            "Skipping malformed %s row: expected at least 5 columns, got %d.",
            manifest_name,
            len(parts),
        )
        return None
    path, first_hash, second_hash, _flags, raw_size, *_ = parts
    if not path.strip():
        _LOGGER.warning("Skipping malformed %s row with an empty asset path.", manifest_name)
        return None
    try:
        size = int(raw_size)
    except (TypeError, ValueError, OverflowError):
        _LOGGER.warning(
            "Skipping malformed %s row for %s: invalid size %r.",
            manifest_name,
            path,
            raw_size,
        )
        return None
    if size < 0:
        _LOGGER.warning(
            "Skipping malformed %s row for %s: negative size %d.",
            manifest_name,
            path,
            size,
        )
        return None
    return path, first_hash, second_hash, size


class AbstractManifest(
    AbstractFile,
    FileContainer[T],
    Downloadable,
    Readable,
    Generic[T],
    metaclass=ABCMeta,
):
    __slots__ = ("_version", "_downloader", "_download_mode", "_base_dir")

    def __init__(
        self,
        path: Path | str,
        version: int,
        type_: ManifestType,
        size: int = 0,
        downloader: RobustDownloader | None = None,
        base_dir: Path | None = None,
    ) -> None:
        raw_name = Path(path).name
        resolved_base = base_dir if base_dir is not None else Path(".")
        # Store manifests under manifests/<version>/<name> so version updates
        # never read stale manifests from older TruthVersions.
        versioned_path = resolved_base / "manifests" / str(version) / raw_name
        AbstractFile.__init__(self, versioned_path, type_, size)
        self._version: int = version
        self._files: list[T] | None = None
        self._downloader: RobustDownloader | None = downloader
        self._download_mode: DownloadMode | None = None
        self._base_dir: Path = resolved_base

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

    def clear_cache(self) -> None:
        """Drop parsed manifest entries so next access re-reads from disk/CDN."""
        self._files = None

    def bind_downloader(
        self,
        downloader: RobustDownloader | None,
        mode: DownloadMode | None = None,
        base_dir: Path | None = None,
    ) -> None:
        self._downloader = downloader
        self._download_mode = mode
        if base_dir is not None and base_dir != self._base_dir:
            self._base_dir = base_dir
            self._path = base_dir / "manifests" / str(self._version) / self._name
            self._files = None

    @abstractmethod
    def _read(self) -> list[T]:
        ...

    def download(
        self,
        downloader: RobustDownloader | None = None,
        *,
        mode: DownloadMode | None = None,
        quiet: bool = False,
        telemetry: TransferTelemetryMailbox | None = None,
        transfer_name: str | None = None,
    ) -> DownloadStatus:
        active_dl = downloader or self._downloader
        owns_dl = active_dl is None
        dl = active_dl or RobustDownloader()
        active_mode = mode or self._download_mode
        try:
            return dl.download(
                self.url,
                self.path,
                expected_size=self.size,
                mode=active_mode,
                quiet=quiet,
                telemetry=telemetry,
                transfer_name=transfer_name or self.name,
            )
        finally:
            if owns_dl:
                dl.close()
