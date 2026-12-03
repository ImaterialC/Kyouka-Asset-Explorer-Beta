from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

from ..abc import AbstractManifestFile
from ..config import AssetType, Config, RuntimeSettings
from ..downloader import RobustDownloader
from ..protocols import Extractable
from ..path_safety import resolve_output_path
from ..process_control import ExternalProcessCancelledError, run_external_process


def _subprocess_creationflags() -> int:
    if sys.platform == "win32":
        return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return 0


class MovieFile(AbstractManifestFile, Extractable):
    def __init__(
        self,
        path: Path | str,
        hash_: str = "",
        size: int = 0,
        *,
        base_dir: Path | None = None,
        local_path: Path | None = None,
        raw_path: Path | str | None = None,
    ) -> None:
        super().__init__(path, hash_, AssetType.MOVIE, size)
        self._base_dir: Path = base_dir if base_dir is not None else Path(".")
        self._local_override: Path | None = local_path
        self._raw_path: Path = Path(raw_path) if raw_path is not None else self._path

    @property
    def raw_path(self) -> str:
        """Original CDN path before inserting local awb/usm folders."""
        return self._raw_path.as_posix()

    @classmethod
    def from_local(cls, file_path: Path | str) -> "MovieFile":
        p = Path(file_path)
        size = p.stat().st_size if p.exists() else 0
        return cls(p.name, "", size, local_path=p)

    @property
    def path(self) -> Path:
        if self._local_override is not None:
            return self._local_override
        return resolve_output_path(self._base_dir, self._path)

    def convert(
        self,
        *,
        overwrite: bool | None = None,
        settings: RuntimeSettings | None = None,
        on_log: Callable[[str, str], None] | None = None,
        cancel_event: Any | None = None,
    ) -> str:
        """Convert downloaded .usm video into .mp4 using UsmToolkit (opt-in)."""
        if settings is not None and not settings.should_convert_video:
            return "skipped"

        if not self.path.exists():
            raise FileNotFoundError(f"Video file not found: {self.path}")

        extract_dir = (
            self.path.parent.parent
            if self.path.parent.name.lower() == "usm"
            else self.path.parent
        )
        extract_dir.mkdir(parents=True, exist_ok=True)
        extract_path = extract_dir / (self.path.stem + ".mp4")

        should_overwrite = (
            overwrite
            if overwrite is not None
            else (settings.overwrite if settings is not None else False)
        )
        if not should_overwrite and extract_path.exists():
            return "skipped"

        previous_output_signature = None
        if extract_path.is_file():
            previous_stat = extract_path.stat()
            previous_output_signature = (
                previous_stat.st_size,
                previous_stat.st_mtime_ns,
            )

        usmtoolkit = (
            settings.resolve_usmtoolkit_path()
            if settings is not None
            else (Config.usmtoolkit_path.resolve() if Config.usmtoolkit_path.exists() else None)
        )
        if usmtoolkit is None or not usmtoolkit.exists():
            msg = (
                "UsmToolkit was not found. "
                "Video conversion skipped (the raw .usm file was kept)."
            )
            # Conversion was enabled by the user; a missing converter is a
            # failed conversion, not an intentional skip. The raw .usm is retained.
            raise RuntimeError(msg)

        timeout = settings.converter_timeout if settings is not None else 180
        with tempfile.TemporaryDirectory(
            prefix=f".{self.path.stem}.convert-",
            dir=extract_dir,
        ) as staging_name:
            staging_dir = Path(staging_name)
            cmd = [
                str(usmtoolkit),
                "convert",
                "-c",
                str(self.path.resolve()),
                "-o",
                str(staging_dir.resolve()),
            ]
            proc = run_external_process(
                cmd,
                cwd=str(usmtoolkit.parent),
                timeout=timeout,
                cancel_event=cancel_event,
                creationflags=_subprocess_creationflags(),
            )
            if proc.returncode != 0:
                err = (proc.stderr or proc.stdout or "").strip()
                raise RuntimeError(
                    f"UsmToolkit failed (code {proc.returncode}) for {self.name}: {err}"
                )

            staged_output = staging_dir / extract_path.name
            if not staged_output.is_file() or staged_output.stat().st_size <= 0:
                if should_overwrite and previous_output_signature is not None:
                    raise RuntimeError(
                        f"UsmToolkit returned success but did not refresh the existing MP4 for {self.name}."
                    )
                raise RuntimeError(
                    f"UsmToolkit returned success but did not produce a non-empty MP4 for {self.name}."
                )
            output_stat = staged_output.stat()
            current_output_signature = (
                output_stat.st_size,
                output_stat.st_mtime_ns,
            )
            if should_overwrite and previous_output_signature == current_output_signature:
                raise RuntimeError(
                    f"UsmToolkit returned success but did not refresh the existing MP4 for {self.name}."
                )

            if cancel_event is not None and cancel_event.is_set():
                raise ExternalProcessCancelledError(
                    "Video conversion cancelled before the MP4 output was installed."
                )

            # Install only after conversion succeeds. Existing output survives cancel.
            staged_output.replace(extract_path)

        msg = f"EX {self.name} -> {extract_path.absolute()}"
        if on_log:
            on_log("success", msg)
        else:
            print(msg)
        return "converted"

    def extract(
        self,
        *,
        downloader: RobustDownloader | None = None,
        settings: RuntimeSettings | None = None,
    ) -> str:
        if self._local_override is None:
            mode = settings.mode if settings is not None else None
            self.download(downloader=downloader, mode=mode)
        return self.convert(settings=settings)
