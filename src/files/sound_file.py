from __future__ import annotations

import subprocess
from pathlib import Path

from ..abc import AbstractManifestFile
from ..config import AssetType, Config, RuntimeSettings
from ..downloader import RobustDownloader
from ..protocols import Extractable


class SoundFile(AbstractManifestFile, Extractable):
    def __init__(self, path: Path | str, hash_: str, size: int = 0) -> None:
        super().__init__(path, hash_, AssetType.SOUND, size)

    def convert(
        self,
        *,
        overwrite: bool | None = None,
        settings: RuntimeSettings | None = None,
    ) -> str:
        """Convert downloaded .awb audio into .wav using vgmstream-cli."""
        if settings is not None and not settings.should_convert_audio:
            return "skipped"

        if ".acb" in self.name.lower():
            return "skipped"

        if not self.path.exists():
            raise FileNotFoundError(f"Audio file not found: {self.path}")

        vgmstream = Config.vgmstream_path.resolve()
        if not vgmstream.exists():
            print(
                f"[WARN] vgmstream-cli tidak ditemukan di '{vgmstream}'. "
                "Konversi audio dilewati (file mentah .awb tetap tersimpan)."
            )
            return "skipped"

        should_overwrite = (
            overwrite
            if overwrite is not None
            else (settings.overwrite if settings is not None else False)
        )

        extract_dir = self.path.parent.parent
        extract_path = extract_dir / (self.path.stem + ".wav")
        extract_path_2 = extract_dir / (self.path.stem + "_1.wav")
        if not should_overwrite and (extract_path.exists() or extract_path_2.exists()):
            return "skipped"

        timeout = settings.converter_timeout if settings is not None else 180
        output_pattern = str(extract_dir.resolve() / "?n_?s.wav")
        cmd = [str(vgmstream), "-S", "0", str(self.path.resolve()), "-o", output_pattern]

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise RuntimeError(
                f"vgmstream failed (code {proc.returncode}) for {self.name}: {err}"
            )

        files = [*extract_dir.glob(f"{self.path.stem};*")] + [
            *extract_dir.glob(f"{self.path.stem}_*")
        ]
        for file in files:
            rename = file.stem.split(";")[0]
            target = file.with_stem(rename).resolve()
            if file.resolve() != target:
                file = file.replace(target)
            print(f"EX {self.name} -> {file.absolute()}")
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
