from __future__ import annotations

import subprocess
from pathlib import Path

from ..abc import AbstractManifestFile
from ..config import AssetType, Config, RuntimeSettings
from ..downloader import RobustDownloader
from ..protocols import Extractable


class MovieFile(AbstractManifestFile, Extractable):
    def __init__(self, path: Path | str, hash_: str, size: int = 0) -> None:
        super().__init__(path, hash_, AssetType.MOVIE, size)

    def convert(
        self,
        *,
        overwrite: bool | None = None,
        settings: RuntimeSettings | None = None,
    ) -> str:
        """Convert downloaded .usm video into .mp4 using UsmToolkit (opt-in)."""
        if settings is not None and not settings.should_convert_video:
            return "skipped"

        if not self.path.exists():
            raise FileNotFoundError(f"Movie file not found: {self.path}")

        extract_path = self.path.parent.parent / (self.path.stem + ".mp4")
        should_overwrite = (
            overwrite
            if overwrite is not None
            else (settings.overwrite if settings is not None else False)
        )
        if not should_overwrite and extract_path.exists():
            return "skipped"

        usmtoolkit = Config.usmtoolkit_path.resolve()
        if not usmtoolkit.exists():
            print(
                f"[WARN] UsmToolkit tidak ditemukan di '{usmtoolkit}'. "
                "Konversi video dilewati (file mentah .usm tetap tersimpan)."
            )
            return "skipped"

        timeout = settings.converter_timeout if settings is not None else 180
        cmd = [
            str(usmtoolkit),
            "convert",
            "-c",
            str(self.path.resolve()),
            "-o",
            str(extract_path.parent.resolve()),
        ]
        proc = subprocess.run(
            cmd,
            cwd=str(usmtoolkit.parent),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise RuntimeError(
                f"UsmToolkit failed (code {proc.returncode}) for {self.name}: {err}"
            )

        print(f"EX {self.name} -> {extract_path.absolute()}")
        return "converted"

    def extract(
        self,
        *,
        downloader: RobustDownloader | None = None,
        settings: RuntimeSettings | None = None,
    ) -> str:
        mode = settings.mode if settings is not None else None
        self.download(downloader=downloader, mode=mode)
        return self.convert(settings=settings)
