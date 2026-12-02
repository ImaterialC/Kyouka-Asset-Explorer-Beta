from __future__ import annotations

from pathlib import Path

from ..config import ManifestType
from ..downloader import RobustDownloader
from ..files.sound_file import SoundFile
from .abstract_manifest import AbstractManifest
from .entry import parse_manifest_entry


class SoundManifest(AbstractManifest[SoundFile]):
    def __init__(
        self,
        version: int,
        downloader: RobustDownloader | None = None,
        base_dir: Path | None = None,
    ):
        super().__init__(
            "soundmanifest",
            version,
            ManifestType.SOUND,
            downloader=downloader,
            base_dir=base_dir,
        )

    def _read(self) -> list[SoundFile]:
        self.download(quiet=True)
        with self.path.open("r", encoding="utf-8", errors="replace") as f:
            rows = f.readlines()
        files: list[SoundFile] = []
        for row in rows:
            entry = parse_manifest_entry(row)
            if entry is None:
                continue
            new_path: Path = Path(entry.path)
            files.append(
                SoundFile(
                    new_path.parent / "awb" / new_path.name,
                    entry.cdn_pool_token,
                    entry.size,
                    base_dir=self._base_dir,
                    content_md5=entry.content_md5,
                ),
            )
        return files
