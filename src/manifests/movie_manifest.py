from __future__ import annotations

from pathlib import Path

from ..config import ManifestType
from ..downloader import RobustDownloader
from ..files import MovieFile
from .abstract_manifest import AbstractManifest
from .entry import parse_manifest_entry


class MovieManifest(AbstractManifest[MovieFile]):
    def __init__(
        self,
        version: int,
        downloader: RobustDownloader | None = None,
        base_dir: Path | None = None,
    ):
        super().__init__(
            "movie2manifest",
            version,
            ManifestType.MOVIE,
            downloader=downloader,
            base_dir=base_dir,
        )

    def _read(self) -> list[MovieFile]:
        self.download(quiet=True)
        with self.path.open("r", encoding="utf-8", errors="replace") as f:
            rows = f.readlines()
        files: list[MovieFile] = []
        for row in rows:
            entry = parse_manifest_entry(row)
            if entry is None:
                continue
            new_path = Path(entry.path)
            files.append(
                MovieFile(
                    new_path.parent / "usm" / new_path.name,
                    entry.cdn_pool_token,
                    entry.size,
                    base_dir=self._base_dir,
                    content_md5=entry.content_md5,
                ),
            )
        return files
