from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

from ..abc import AbstractManifestFile
from ..raw_cleanup import note_output
from ..config import AssetType, Config, RuntimeSettings
from ..downloader import RobustDownloader
from ..derivative_layout import (
    claimed_paths_for_source_prefix,
    resolve_and_claim_derivative_path,
    sanitize_bundle_stem,
)
from ..protocols import Extractable
from ..path_safety import resolve_output_path
from ..process_control import ExternalProcessCancelledError, run_external_process


def _subprocess_creationflags() -> int:
    if sys.platform == "win32":
        return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return 0


class SoundFile(AbstractManifestFile, Extractable):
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
        super().__init__(path, hash_, AssetType.SOUND, size)
        self._base_dir: Path = base_dir if base_dir is not None else Path(".")
        self._local_override: Path | None = local_path
        self._raw_path: Path = Path(raw_path) if raw_path is not None else self._path

    @property
    def raw_path(self) -> str:
        """Original CDN path before inserting local awb/usm folders."""
        return self._raw_path.as_posix()

    @classmethod
    def from_local(
        cls, file_path: Path | str, *, base_dir: Path | None = None
    ) -> "SoundFile":
        p = Path(file_path)
        size = p.stat().st_size if p.exists() else 0
        resolved_base = base_dir if base_dir is not None else p.parent
        raw_rel: Path | str = p.name
        if base_dir is not None:
            try:
                raw_rel = p.resolve().relative_to(Path(base_dir).resolve()).as_posix()
            except Exception:
                raw_rel = p.name
        return cls(p.name, "", size, base_dir=resolved_base, local_path=p, raw_path=raw_rel)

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
        """Convert downloaded .awb audio into .wav using vgmstream-cli."""
        if settings is not None and not settings.should_convert_audio:
            return "skipped"

        if ".acb" in self.name.lower():
            return "skipped"

        if not self.path.exists():
            raise FileNotFoundError(f"Audio file not found: {self.path}")

        vgmstream = (
            settings.resolve_vgmstream_path()
            if settings is not None
            else (Config.vgmstream_path.resolve() if Config.vgmstream_path.exists() else None)
        )
        if vgmstream is None or not vgmstream.exists():
            msg = (
                "vgmstream-cli was not found. "
                "Audio conversion skipped (the raw .awb file was kept)."
            )
            # Conversion was enabled by the user; missing tooling is a failure.
            # The raw .awb is retained for later retry.
            raise RuntimeError(msg)

        should_overwrite = (
            overwrite
            if overwrite is not None
            else (settings.overwrite if settings is not None else False)
        )

        flatten = bool(getattr(settings, "flatten_extracted_output", False)) if settings is not None else False
        prefix = bool(getattr(settings, "prefix_extracted_filenames", False)) if settings is not None else False
        bundle_stem = sanitize_bundle_stem(self.path.stem) if prefix else ""

        canonical_dir = self.path.parent.parent if self.path.parent.name.lower() == "awb" else self.path.parent
        extract_dir = self._base_dir if flatten else canonical_dir
        extract_dir.mkdir(parents=True, exist_ok=True)
        try:
            rel_extract_dir = extract_dir.resolve().relative_to(self._base_dir.resolve())
            layout_root = self._base_dir
        except Exception:
            rel_extract_dir = Path(".")
            layout_root = extract_dir

        def _planned_wav_target(rename_stem: str, *, claim: bool) -> Path:
            out_name = f"{bundle_stem}__{rename_stem}.wav" if prefix else f"{rename_stem}.wav"
            if flatten or prefix:
                return resolve_and_claim_derivative_path(
                    layout_root,
                    rel_extract_dir,
                    out_name,
                    source_identity=f"sound|{self.raw_path}|{rename_stem}",
                    use_layout_registry=True,
                    persist_claim=claim,
                ).resolve()
            return (extract_dir / out_name).resolve()

        def _candidate_wave_outputs(
            directory: Path, *, include_planned: bool = False
        ) -> set[Path]:
            # When checking existing flattened/prefixed outputs in extract_dir,
            # scope strictly to outputs claimed by or planned for this raw_path
            # so a same-stem .wav from another .awb does not trigger a false skip.
            if include_planned and (flatten or prefix):
                outputs = {
                    path
                    for path in (
                        _planned_wav_target(self.path.stem, claim=False),
                        _planned_wav_target(f"{self.path.stem}_1", claim=False),
                    )
                    if path.exists()
                }
                outputs.update(
                    path.resolve()
                    for path in claimed_paths_for_source_prefix(
                        layout_root, f"sound|{self.raw_path}|"
                    )
                )
                return outputs

            # Do not interpolate the AWB stem into Path.glob(): valid filename
            # characters such as '[' and ']' have wildcard meaning in patterns.
            semicolon_prefix = f"{self.path.stem};"
            indexed_prefix = f"{self.path.stem}_"
            outputs = {
                candidate
                for candidate in directory.iterdir()
                if (
                    candidate.name.startswith(semicolon_prefix)
                    and candidate.name.endswith(".wav")
                )
                or (
                    candidate.name.startswith(indexed_prefix)
                    and candidate.name.endswith(".wav")
                    and candidate.name[len(indexed_prefix):len(indexed_prefix) + 1]
                    in tuple("0123456789")
                )
            }
            outputs.update(
                path
                for path in (
                    directory / (self.path.stem + ".wav"),
                    directory / (self.path.stem + "_1.wav"),
                )
                if path.exists()
            )
            return outputs

        # Any existing subsong output means this AWB has already produced at
        # least one track. Skip the whole conversion unless overwrite is explicit;
        # checking only the first two names can overwrite a later partial track.
        if not should_overwrite and _candidate_wave_outputs(extract_dir, include_planned=True):
            return "skipped"

        previous_output_signatures: dict[Path, tuple[int, int]] = {}
        if should_overwrite:
            for output in _candidate_wave_outputs(extract_dir, include_planned=True):
                if output.is_file():
                    stat = output.stat()
                    previous_output_signatures[output.resolve()] = (
                        stat.st_size,
                        stat.st_mtime_ns,
                    )

        timeout = settings.converter_timeout if settings is not None else 180
        with tempfile.TemporaryDirectory(
            prefix=".kconv-",
            dir=extract_dir,
        ) as staging_name:
            staging_dir = Path(staging_name)
            output_pattern = str(staging_dir.resolve() / "?n_?s.wav")
            cmd = [
                str(vgmstream),
                "-S",
                "0",
                str(self.path.resolve()),
                "-o",
                output_pattern,
            ]

            proc = run_external_process(
                cmd,
                timeout=timeout,
                cancel_event=cancel_event,
                creationflags=_subprocess_creationflags(),
            )
            if proc.returncode != 0:
                err = (proc.stderr or proc.stdout or "").strip()
                raise RuntimeError(
                    f"vgmstream failed (code {proc.returncode}) for {self.name}: {err}"
                )

            matched_files = sorted(
                file
                for file in _candidate_wave_outputs(staging_dir)
                if file.is_file() and file.stat().st_size > 0
            )
            if not matched_files:
                if should_overwrite and previous_output_signatures:
                    raise RuntimeError(
                        f"vgmstream returned success but did not refresh any existing WAV output for {self.name}."
                    )
                raise RuntimeError(
                    f"vgmstream returned success but did not produce a non-empty WAV for {self.name}."
                )

            planned_outputs: list[tuple[Path, Path]] = []
            target_sources: dict[str, Path] = {}
            for file in matched_files:
                base_stem, separator, subsong_text = file.stem.rpartition(";")
                rename = file.stem
                if separator and base_stem and subsong_text.isascii() and subsong_text.isdecimal():
                    try:
                        subsong_index = int(subsong_text)
                    except ValueError:
                        subsong_index = 0
                    if subsong_index >= 1:
                        # vgmstream numbers subsongs from 1: track 1 keeps the
                        # unsuffixed name; tracks 2+ map to _1, _2, ... .
                        rename = (
                            base_stem
                            if subsong_index == 1
                            else f"{base_stem}_{subsong_index - 1}"
                        )
                target = _planned_wav_target(rename, claim=True)
                source = file.resolve()
                target_key = target.as_posix().casefold()
                previous_source = target_sources.get(target_key)
                if previous_source is not None and previous_source != source:
                    raise RuntimeError(
                        f"vgmstream produced multiple WAV files that map to "
                        f"'{target.name}' for {self.name}; refusing to overwrite an AWB subsong."
                    )
                target_sources[target_key] = source
                planned_outputs.append((file, target))

            if should_overwrite and previous_output_signatures:
                refreshed_outputs = [
                    (source, target)
                    for source, target in planned_outputs
                    if previous_output_signatures.get(target.resolve())
                    != (source.stat().st_size, source.stat().st_mtime_ns)
                ]
                if not refreshed_outputs:
                    raise RuntimeError(
                        f"vgmstream returned success but did not refresh any existing WAV output for {self.name}."
                    )
                planned_outputs = refreshed_outputs

            if cancel_event is not None and cancel_event.is_set():
                raise ExternalProcessCancelledError(
                    "Audio conversion cancelled before WAV outputs were installed."
                )

            # Keep partial subsongs private until the full output set is validated.
            for source, target in planned_outputs:
                output_file = source.replace(target)
                note_output(output_file)
                msg = f"EX {self.name} -> {output_file.absolute()}"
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
