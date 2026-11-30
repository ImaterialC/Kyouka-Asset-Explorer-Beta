from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import version_finder
from .asset_bundle import AssetBundle
from .config import Config, DownloadMode, RuntimeSettings
from .cysp2skel import Cysp2Skel
from .downloader import DownloadCancelledError, RobustDownloader
from .files import MovieFile, SoundFile
from .manifests import AssetManifest, Manifest, MovieManifest, SoundManifest
from .mdb import MDB

FAILED_TASKS_PATH = Path("failed_tasks.json")
MDB_URL = "https://github.com/lskyset/nozomi-cb-data/raw/main/master.db"


@dataclass
class DataminePreview:
    matched_manifests: list[str] = field(default_factory=list)
    bundles: list[AssetBundle] = field(default_factory=list)
    sounds: list[SoundFile] = field(default_factory=list)
    movies: list[MovieFile] = field(default_factory=list)

    @property
    def total_files(self) -> int:
        return len(self.bundles) + len(self.sounds) + len(self.movies)

    @property
    def total_bytes(self) -> int:
        return (
            sum(b.size for b in self.bundles)
            + sum(s.size for s in self.sounds)
            + sum(m.size for m in self.movies)
        )


@dataclass
class DatamineSummary:
    total_targets: int = 0
    downloaded: int = 0
    skipped: int = 0
    failed_downloads: int = 0
    converted: int = 0
    skipped_convert: int = 0
    failed_converts: int = 0
    cancelled: bool = False
    errors: list[str] = field(default_factory=list)


class Dataminer:
    _mdb: MDB | None = None
    _cysp2skel: Cysp2Skel | None = None

    __slots__ = (
        "_version",
        "_settings",
        "_asset_manifest",
        "_sound_manifest",
        "_movie_manifest",
    )

    def __init__(
        self,
        *,
        version: int | None = None,
        settings: RuntimeSettings | None = None,
    ) -> None:
        self._settings: RuntimeSettings = (
            settings if settings is not None else RuntimeSettings.for_legacy_api()
        )
        resolved_version = version if version is not None else self._settings.version
        if resolved_version is None:
            resolved_version = version_finder.get_latest_version(Config.host)
        self._version: int = resolved_version
        self._asset_manifest: AssetManifest = AssetManifest(resolved_version)
        self._sound_manifest: SoundManifest = SoundManifest(resolved_version)
        self._movie_manifest: MovieManifest = MovieManifest(resolved_version)

    @property
    def version(self) -> int:
        return self._version

    @property
    def settings(self) -> RuntimeSettings:
        return self._settings

    @settings.setter
    def settings(self, value: RuntimeSettings) -> None:
        self._settings = value

    @staticmethod
    def download_mdb(mdb_name: str = "master.db") -> str:
        dest = Path(mdb_name)
        dl = RobustDownloader()
        try:
            dl.download(MDB_URL, dest, mode=DownloadMode.SKIP_ANY)
        finally:
            dl.close()
        return str(dest)

    @staticmethod
    def disable_multiprocessing() -> None:
        Config.disable_multiprocessing = True

    @staticmethod
    def enable_multiprocessing() -> None:
        Config.disable_multiprocessing = False

    @property
    def mdb(self) -> MDB:
        if Dataminer._mdb is None:
            Dataminer._mdb = MDB(Dataminer.download_mdb())
        return Dataminer._mdb

    @property
    def cysp2skel(self) -> Cysp2Skel:
        if Dataminer._cysp2skel is None:
            Dataminer._cysp2skel = Cysp2Skel("a/spine/unitanimation", self.mdb)
        return Dataminer._cysp2skel

    def get_manifests(
        self,
        match: str = "",
        *,
        downloader: RobustDownloader | None = None,
        mode: DownloadMode | None = None,
    ) -> list[Manifest | SoundManifest | MovieManifest]:
        self._asset_manifest.bind_downloader(downloader, mode)
        self._sound_manifest.bind_downloader(downloader, mode)
        self._movie_manifest.bind_downloader(downloader, mode)

        manifests: list[Manifest | SoundManifest | MovieManifest] = []
        for asset_sub in self._asset_manifest.get_files(match):
            asset_sub.bind_downloader(downloader, mode)
            manifests.append(asset_sub)

        for extra in (self._sound_manifest, self._movie_manifest):
            if re.search(match, extra.name):
                manifests.append(extra)
        return manifests

    def list_available_manifests(
        self, *, settings: RuntimeSettings | None = None
    ) -> list[Manifest | SoundManifest | MovieManifest]:
        active = settings or self._settings
        dl = RobustDownloader(active)
        try:
            return self.get_manifests("", downloader=dl, mode=DownloadMode.SKIP)
        finally:
            dl.close()

    def preview_targets(
        self,
        *,
        manifest_filter: str,
        assetbundle_filter: str = "",
        file_filter: str = "",
        settings: RuntimeSettings | None = None,
    ) -> DataminePreview:
        """Resolve all matching manifests and target files without downloading asset payloads."""
        active = settings or self._settings
        dl = RobustDownloader(active)
        preview = DataminePreview()
        try:
            manifests = self.get_manifests(
                manifest_filter, downloader=dl, mode=DownloadMode.SKIP
            )
            for manifest in manifests:
                preview.matched_manifests.append(manifest.name)
                try:
                    if isinstance(manifest, Manifest):
                        preview.bundles.extend(manifest.get_files(assetbundle_filter))
                    elif isinstance(manifest, SoundManifest):
                        preview.sounds.extend(manifest.get_files(file_filter))
                    elif isinstance(manifest, MovieManifest):
                        preview.movies.extend(manifest.get_files(file_filter))
                except Exception as exc:
                    print(f"[WARN] Gagal membaca manifest {manifest.name}: {exc}")
        finally:
            dl.close()
        return preview

    def datamine(
        self,
        *,
        manifest_filter: str,
        assetbundle_filter: str = "",
        file_filter: str = "",
        settings: RuntimeSettings | None = None,
        preview: DataminePreview | None = None,
    ) -> DatamineSummary:
        """
        Execute a resilient 2-stage datamine pipeline:
          Stage 1: Download raw files via bounded ThreadPoolExecutor with timeout,
                   auto-retry, atomic .part writes, and skip/redownload handling.
          Stage 2: Optionally extract/convert downloaded files strictly according
                   to `settings`, isolated per-file so one error never crashes the run.
        """
        active = settings or self._settings
        if Config.disable_multiprocessing:
            workers = 1
        else:
            workers = max(1, active.max_workers)

        resolved = preview or self.preview_targets(
            manifest_filter=manifest_filter,
            assetbundle_filter=assetbundle_filter,
            file_filter=file_filter,
            settings=active,
        )

        return self._run_pipeline(
            bundles=resolved.bundles,
            sounds=resolved.sounds,
            movies=resolved.movies,
            file_filter=file_filter,
            settings=active,
            workers=workers,
        )

    def retry_failed(
        self, *, settings: RuntimeSettings | None = None
    ) -> DatamineSummary:
        """Re-run only the tasks saved in failed_tasks.json from a previous session."""
        active = settings or self._settings
        records = self.load_failed_records()
        if not records:
            print("Tidak ada file gagal di failed_tasks.json.")
            return DatamineSummary()

        bundles: list[AssetBundle] = []
        sounds: list[SoundFile] = []
        movies: list[MovieFile] = []
        file_filter = ""

        for rec in records:
            kind = rec.get("kind")
            raw_path = rec.get("raw_path", "")
            hash_ = rec.get("hash", "")
            size = int(rec.get("size", 0))
            if not file_filter and rec.get("file_filter"):
                file_filter = str(rec["file_filter"])

            if kind == "asset_bundle":
                bundles.append(AssetBundle(raw_path, hash_, size))
            elif kind == "sound":
                sounds.append(SoundFile(raw_path, hash_, size))
            elif kind == "movie":
                movies.append(MovieFile(raw_path, hash_, size))

        workers = 1 if Config.disable_multiprocessing else max(1, active.max_workers)
        return self._run_pipeline(
            bundles=bundles,
            sounds=sounds,
            movies=movies,
            file_filter=file_filter,
            settings=active,
            workers=workers,
        )

    def _run_pipeline(
        self,
        *,
        bundles: list[AssetBundle],
        sounds: list[SoundFile],
        movies: list[MovieFile],
        file_filter: str,
        settings: RuntimeSettings,
        workers: int,
    ) -> DatamineSummary:
        summary = DatamineSummary(
            total_targets=len(bundles) + len(sounds) + len(movies)
        )
        if summary.total_targets == 0:
            print("Tidak ada file yang cocok dengan filter.")
            return summary

        targets: list[tuple[str, AssetBundle | SoundFile | MovieFile]] = (
            [("asset_bundle", b) for b in bundles]
            + [("sound", s) for s in sounds]
            + [("movie", m) for m in movies]
        )

        failed_records: list[dict[str, Any]] = []
        ready_targets: list[tuple[str, AssetBundle | SoundFile | MovieFile]] = []

        dl = RobustDownloader(settings)

        def _download_item(
            kind: str, item: AssetBundle | SoundFile | MovieFile
        ) -> tuple[str, AssetBundle | SoundFile | MovieFile, str, str]:
            try:
                status = item.download(downloader=dl, mode=settings.mode, quiet=True)
                return kind, item, status, ""
            except DownloadCancelledError as exc:
                return kind, item, "cancelled", str(exc)
            except Exception as exc:
                return kind, item, "failed", f"{type(exc).__name__}: {exc}"

        print(
            f"\n[Stage 1/2] Mengunduh {summary.total_targets} file "
            f"(mode={settings.mode.value}, workers={workers})..."
        )
        done = 0
        try:
            if workers == 1:
                for kind, item in targets:
                    if dl.is_cancelled:
                        break
                    k, obj, status, msg = _download_item(kind, item)
                    done += 1
                    self._handle_download_result(
                        done,
                        summary.total_targets,
                        k,
                        obj,
                        status,
                        msg,
                        file_filter,
                        summary,
                        ready_targets,
                        failed_records,
                    )
            else:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    future_map = {
                        pool.submit(_download_item, kind, item): (kind, item)
                        for kind, item in targets
                    }
                    for fut in as_completed(future_map):
                        k, obj, status, msg = fut.result()
                        done += 1
                        self._handle_download_result(
                            done,
                            summary.total_targets,
                            k,
                            obj,
                            status,
                            msg,
                            file_filter,
                            summary,
                            ready_targets,
                            failed_records,
                        )
        except KeyboardInterrupt:
            dl.cancel()
            summary.cancelled = True
            print(
                "\n[!] Download dihentikan oleh pengguna (Ctrl+C). "
                "File sementara (.part) dibersihkan."
            )
        finally:
            dl.close()
            self._save_failed_records(failed_records)

        if summary.cancelled or not settings.enable_convert or not ready_targets:
            if not settings.enable_convert:
                print("\n[Stage 2/2] Konversi dimatikan di pengaturan awal (hanya download file mentah).")
            return summary

        print(f"\n[Stage 2/2] Memproses konversi untuk {len(ready_targets)} file...")
        try:
            for idx, (kind, item) in enumerate(ready_targets, start=1):
                try:
                    if kind == "asset_bundle" and isinstance(item, AssetBundle):
                        if not settings.should_extract_unity:
                            summary.skipped_convert += 1
                            continue
                        ex_cnt, sk_cnt, errs = item.extract_matching(
                            file_filter, settings=settings
                        )
                        summary.converted += ex_cnt
                        summary.skipped_convert += sk_cnt
                        if errs:
                            summary.failed_converts += len(errs)
                            summary.errors.extend(errs)
                            for err in errs:
                                print(f"  [CONV-FAIL] {err}")
                    elif kind == "sound" and isinstance(item, SoundFile):
                        st = item.convert(settings=settings)
                        if st == "converted":
                            summary.converted += 1
                        else:
                            summary.skipped_convert += 1
                    elif kind == "movie" and isinstance(item, MovieFile):
                        st = item.convert(settings=settings)
                        if st == "converted":
                            summary.converted += 1
                        else:
                            summary.skipped_convert += 1
                except Exception as exc:
                    summary.failed_converts += 1
                    err_msg = f"[{idx}/{len(ready_targets)}] Convert gagal untuk {item.name}: {exc}"
                    summary.errors.append(err_msg)
                    print(f"  [CONV-FAIL] {err_msg}")
        except KeyboardInterrupt:
            summary.cancelled = True
            print("\n[!] Konversi dihentikan oleh pengguna (Ctrl+C).")

        return summary

    @staticmethod
    def _handle_download_result(
        done: int,
        total: int,
        kind: str,
        obj: AssetBundle | SoundFile | MovieFile,
        status: str,
        msg: str,
        file_filter: str,
        summary: DatamineSummary,
        ready_targets: list[tuple[str, AssetBundle | SoundFile | MovieFile]],
        failed_records: list[dict[str, Any]],
    ) -> None:
        if status == "downloaded":
            summary.downloaded += 1
            ready_targets.append((kind, obj))
            print(f"  [{done}/{total}] [DL  ] {obj.name} -> {obj.path}")
        elif status == "skipped":
            summary.skipped += 1
            ready_targets.append((kind, obj))
            print(f"  [{done}/{total}] [SKIP] {obj.name}")
        elif status == "cancelled":
            summary.cancelled = True
        else:
            summary.failed_downloads += 1
            summary.errors.append(f"DL {obj.name}: {msg}")
            print(f"  [{done}/{total}] [FAIL] {obj.name} ({msg})")
            raw_path = obj.raw_path if isinstance(obj, AssetBundle) else obj.path.as_posix()
            failed_records.append(
                {
                    "kind": kind,
                    "raw_path": raw_path,
                    "hash": obj.hash,
                    "size": obj.size,
                    "name": obj.name,
                    "file_filter": file_filter,
                    "error": msg,
                }
            )

    @staticmethod
    def _save_failed_records(records: list[dict[str, Any]]) -> None:
        if records:
            FAILED_TASKS_PATH.write_text(
                json.dumps(records, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        elif FAILED_TASKS_PATH.exists():
            FAILED_TASKS_PATH.unlink()

    @staticmethod
    def load_failed_records() -> list[dict[str, Any]]:
        if not FAILED_TASKS_PATH.exists():
            return []
        try:
            data = json.loads(FAILED_TASKS_PATH.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def get_skel(self, unit_id: int) -> Path | None:
        if (buffer := self.cysp2skel.get_skeleton_buffer(unit_id)) is None:
            print(f"Could not find {unit_id=}")
            return None
        path = Path(f"a/spine/sdnormal/spine_{unit_id}/{unit_id}.skel")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as f:
            f.write(buffer.read())
        print(f"EX {path.absolute()}")
        return path
