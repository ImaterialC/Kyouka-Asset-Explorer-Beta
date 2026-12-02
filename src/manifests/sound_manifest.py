from __future__ import annotations

from pathlib import Path

from ..config import ManifestType
from ..downloader import RobustDownloader
from ..files.sound_file import SoundFile
from .abstract_manifest import AbstractManifest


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
            line = row.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) < 5:
                continue
            path, _old_hash, new_hash, _, size, *_ = parts
            new_path: Path = Path(path)
            files.append(
                SoundFile(
                    new_path.parent / "awb" / new_path.name,
                    new_hash,
                    int(size),
                    base_dir=self._base_dir,
                    raw_path=path,
                ),
            )
        return files
