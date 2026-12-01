from __future__ import annotations

import gc
import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable

from . import version_finder
from .asset_bundle import AssetBundle
from .bundle_content_index import BundleContentIndex, BundleContentProfile
from .config import Config, DownloadMode, HAS_UNITYPY, RuntimeSettings
from .cysp2skel import Cysp2Skel
from .db_updater import DatabaseUpdater, MASTER_DB_PATH, bundled_database_candidates
from .downloader import DownloadCancelledError, RobustDownloader
from .files import MovieFile, SoundFile
from .files.file_container import (
    compile_filter,
    exclude_files_by_terms,
    parse_exclude_terms,
)
from .manifests import AssetManifest, Manifest, MovieManifest, SoundManifest
from .mdb import MDB
from .metadata_catalog import MetadataCatalog
from .metadata_asset_links import MetadataAssetMatch, build_exact_regex, iter_manifest_asset_matches

FAILED_TASKS_PATH = Path("failed_tasks.json")


@dataclass
class DataminePreview:
    matched_manifests: list[str] = field(default_factory=list)
    bundles: list[AssetBundle] = field(default_factory=list)
    sounds: list[SoundFile] = field(default_factory=list)
    movies: list[MovieFile] = field(default_factory=list)
    excluded_targets: int = 0
    except_terms: tuple[str, ...] = ()
    content_profile: str = BundleContentProfile.ALL.value
    request_key: tuple[Any, ...] = ()
    content_filtered_bundles: int = 0
    unknown_content_bundles: int = 0
    unknown_content_skipped: int = 0
    indexed_local_bundles: int = 0
    content_scan_failures: int = 0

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
    excluded_targets: int = 0
    content_filtered_bundles: int = 0
    content_indexed_bundles: int = 0
    content_scan_failures: int = 0
    unknown_content_skipped: int = 0


@dataclass
class DatamineCallbacks:
    """Optional hooks for GUI / progress UIs without coupling core logic to Tkinter."""

    on_log: Callable[[str, str], None] | None = None  # (level, message)
    on_stage: Callable[[str], None] | None = None
    on_progress: Callable[[str, int, int, str, DatamineSummary], None] | None = None


def _preview_request_key(
    manifest_filter: str,
    assetbundle_filter: str,
    file_filter: str,
    except_terms: tuple[str, ...],
    literal: bool,
    settings: RuntimeSettings,
    resolved_version: int,
) -> tuple[Any, ...]:
    return (
        manifest_filter,
        assetbundle_filter,
        file_filter,
        except_terms,
        literal,
        settings.asset_content_profile,
        settings.skip_unindexed_content_bundles,
        str(settings.resolve_output_dir()),
        settings.version,
        resolved_version,
    )


def _bundle_identity(bundle: AssetBundle) -> str:
    """Stable identity for distinguishing this run's new downloads from existing files."""
    return f"{bundle.hash.casefold()}|{bundle.raw_path.casefold()}"


def _emit_log(
    callbacks: DatamineCallbacks | None, level: str, message: str
) -> None:
    if callbacks is not None and callbacks.on_log is not None:
        callbacks.on_log(level, message)
    else:
        print(message)


def _emit_stage(callbacks: DatamineCallbacks | None, stage: str) -> None:
    if callbacks is not None and callbacks.on_stage is not None:
        callbacks.on_stage(stage)


def _emit_progress(
    callbacks: DatamineCallbacks | None,
    stage: str,
    done: int,
    total: int,
    current_item: str,
    summary: DatamineSummary,
) -> None:
    if callbacks is not None and callbacks.on_progress is not None:
        callbacks.on_progress(stage, done, total, current_item, summary)


class Dataminer:
    _mdb: MDB | None = None
    _cysp2skel: Cysp2Skel | None = None
    _cysp_base_dir: Path | None = None

    __slots__ = (
        "_version",
        "_settings",
        "_on_log",
        "_cancel_event",
        "_asset_manifest",
        "_sound_manifest",
        "_movie_manifest",
    )

    def __init__(
        self,
        *,
        version: int | None = None,
        settings: RuntimeSettings | None = None,
        on_log: Callable[[str, str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> None:
        self._settings: RuntimeSettings = (
            settings if settings is not None else RuntimeSettings.for_legacy_api()
        )
        self._on_log = on_log
        self._cancel_event = cancel_event
        resolved_version = version if version is not None else self._settings.version
        if resolved_version is None:
            resolved_version = version_finder.get_latest_version(
                Config.host, on_log=on_log, cancel_event=cancel_event
            )
        self._version: int = resolved_version
        base_dir = self._settings.resolve_output_dir()
        self._asset_manifest: AssetManifest = AssetManifest(
            resolved_version, base_dir=base_dir
        )
        self._sound_manifest: SoundManifest = SoundManifest(
            resolved_version, base_dir=base_dir
        )
        self._movie_manifest: MovieManifest = MovieManifest(
            resolved_version, base_dir=base_dir
        )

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
    def reset_database_cache() -> None:
        """Close cached SQLite state so an activated database can be reopened safely."""
        if Dataminer._mdb is not None:
            Dataminer._mdb.close()
        Dataminer._mdb = None
        Dataminer._cysp2skel = None
        Dataminer._cysp_base_dir = None
        Cysp2Skel._unit_class_data = None

    @staticmethod
    def download_mdb(
        mdb_name: str = "master.db",
        *,
        on_log: Callable[[str, str], None] | None = None,
        force: bool = False,
    ) -> str:
        # Keep the historical no-argument API, but store the canonical DB beside
        # the application rather than inside the selected asset-download folder.
        dest = MASTER_DB_PATH if mdb_name == "master.db" else Path(mdb_name)
        Dataminer.reset_database_cache()
        updater = DatabaseUpdater(dest)
        installed = updater.ensure_latest(
            on_log=on_log,
            legacy_candidates=(
                Path.cwd() / "master.db",
                *bundled_database_candidates(),
            ),
            force=force,
        )
        return str(installed)

    @staticmethod
    def disable_multiprocessing() -> None:
        Config.disable_multiprocessing = True

    @staticmethod
    def enable_multiprocessing() -> None:
        Config.disable_multiprocessing = False

    @property
    def mdb(self) -> MDB:
        if Dataminer._mdb is None:
            output_legacy_db = self._settings.resolve_output_dir() / "master.db"
            legacy_candidates = (
                output_legacy_db,
                Path.cwd() / "master.db",
                *bundled_database_candidates(),
            )
            db_path = DatabaseUpdater(MASTER_DB_PATH).ensure_latest(
                on_log=self._on_log,
                legacy_candidates=legacy_candidates,
                cancel_event=self._cancel_event,
            )
            Dataminer._mdb = MDB(db_path)
        return Dataminer._mdb

    def get_metadata_catalog(self) -> MetadataCatalog:
        """Return a schema-aware reader for the locally validated master database."""
        return MetadataCatalog(self.mdb)
    def find_cdn_assets(
        self,
        query: str,
        *,
        limit: int = 500,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> list[MetadataAssetMatch]:
        """Search actual manifest filenames; this reads indexes but downloads no game assets."""
        needle = str(query or '').strip()
        if not needle:
            raise ValueError('Enter a Unit, Story, Skill, or other metadata ID first.')
        active = settings or self._settings
        active_limit = max(1, int(limit))
        dl = RobustDownloader(
            active,
            cancel_event=cancel_event,
            on_log=callbacks.on_log if callbacks else None,
        )
        try:
            _emit_stage(callbacks, 'Loading CDN manifests for metadata cross-reference...')
            manifests = self.get_manifests(
                '',
                downloader=dl,
                mode=DownloadMode.SKIP,
                base_dir=active.resolve_output_dir(),
            )            # The sound manifest is checked first so a broad Unit ID search
            # cannot consume the result cap before homescreen/Guildhouse audio appears.
            manifests.sort(
                key=lambda item: (
                    0 if isinstance(item, SoundManifest)
                    else 2 if isinstance(item, MovieManifest)
                    else 1
                )
            )
            results: list[MetadataAssetMatch] = []
            total = len(manifests)
            for index, manifest in enumerate(manifests, start=1):
                if cancel_event is not None and cancel_event.is_set():
                    break
                _emit_stage(callbacks, f'Searching manifest {index}/{total}: {manifest.name}')
                try:
                    found = iter_manifest_asset_matches(
                        (manifest,), needle, limit=max(1, active_limit - len(results))
                    )
                    results.extend(found)
                except DownloadCancelledError:
                    break
                except Exception as exc:
                    _emit_log(callbacks, 'warn', f'Could not search manifest {manifest.name}: {exc}')
                if len(results) >= active_limit:
                    _emit_log(
                        callbacks, 'warn',
                        f'CDN search reached the {active_limit}-match display limit; narrow the identifier.',
                    )
                    break
            return results
        finally:
            dl.close()

    def download_cdn_assets(
        self,
        matches: list[MetadataAssetMatch],
        *,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> DatamineSummary:
        """Download only the exact manifest entries selected in the metadata UI.

        Resolve each item by manifest, exposed filename, relative CDN path, size,
        and hash before starting any downloads. Filename-only filters can select
        multiple AssetBundles when their displayed names collide across folders.
        """
        if not matches:
            raise ValueError('Select at least one CDN asset match to download.')

        active = settings or self._settings
        manifest_filter = build_exact_regex(match.manifest_name for match in matches)
        downloader = RobustDownloader(
            active,
            cancel_event=cancel_event,
            on_log=callbacks.on_log if callbacks else None,
        )
        try:
            manifests = self.get_manifests(
                manifest_filter,
                downloader=downloader,
                mode=DownloadMode.SKIP,
                base_dir=active.resolve_output_dir(),
            )
            manifest_by_name = {str(item.name): item for item in manifests}
            if cancel_event is not None and cancel_event.is_set():
                return DatamineSummary(cancelled=True)

            bundles: list[AssetBundle] = []
            sounds: list[SoundFile] = []
            movies: list[MovieFile] = []
            seen: set[tuple[str, str, str, str]] = set()

            expected_classes = {
                "asset_bundle": "AssetBundle",
                "sound": "SoundFile",
                "movie": "MovieFile",
            }

            for match in matches:
                if cancel_event is not None and cancel_event.is_set():
                    return DatamineSummary(cancelled=True)
                manifest = manifest_by_name.get(match.manifest_name)
                if manifest is None:
                    raise ValueError(
                        f"Manifest '{match.manifest_name}' is no longer available. "
                        "Reload the metadata CDN search and try again."
                    )
                if type(manifest).__name__ != {
                    "asset_bundle": "Manifest",
                    "sound": "SoundManifest",
                    "movie": "MovieManifest",
                }.get(match.kind):
                    raise ValueError(
                        f"Manifest type changed for '{match.manifest_name}'. "
                        "Reload the metadata CDN search and try again."
                    )

                candidates = []
                for item in manifest.get_files(""):
                    if str(getattr(item, "name", "")) != match.asset_name:
                        continue
                    item_size = max(0, int(getattr(item, "size", 0) or 0))
                    if match.size and item_size != match.size:
                        continue
                    item_hash = str(getattr(item, "hash", "") or "")
                    if match.hash and item_hash != match.hash:
                        continue

                    item_path_obj = Path(getattr(item, "path", ""))
                    base_dir = getattr(manifest, "_base_dir", None)
                    try:
                        relative_path = (
                            item_path_obj.relative_to(Path(base_dir)).as_posix()
                            if base_dir is not None
                            else item_path_obj.as_posix()
                        )
                    except ValueError:
                        relative_path = item_path_obj.as_posix()
                    expected_path = str(match.path or "").replace("\\", "/")
                    actual_path = (
                        item_path_obj.as_posix()
                        if Path(match.path or "").is_absolute()
                        else relative_path
                    )
                    if expected_path and expected_path != actual_path:
                        continue
                    candidates.append(item)

                if len(candidates) != 1:
                    reason = "not found" if not candidates else "ambiguous"
                    raise ValueError(
                        f"Selected CDN entry '{match.asset_name}' in "
                        f"'{match.manifest_name}' is {reason} in the current manifest. "
                        "No files were queued. Refresh the metadata CDN search and retry."
                    )

                item = candidates[0]
                expected_class = expected_classes.get(match.kind)
                if type(item).__name__ != expected_class:
                    raise ValueError(
                        f"Selected CDN entry '{match.asset_name}' has an unexpected "
                        "manifest item type. No files were queued."
                    )

                identity = (
                    match.kind,
                    match.manifest_name,
                    str(getattr(item, "path", "")),
                    str(getattr(item, "hash", "")),
                )
                if identity in seen:
                    continue
                seen.add(identity)

                if match.kind == "asset_bundle":
                    bundles.append(item)
                elif match.kind == "sound":
                    sounds.append(item)
                elif match.kind == "movie":
                    movies.append(item)
                else:
                    raise ValueError(f"Unknown metadata CDN match kind: {match.kind}")

        finally:
            downloader.close()

        if cancel_event is not None and cancel_event.is_set():
            return DatamineSummary(cancelled=True)

        run_settings = replace(active)
        if bundles:
            # A metadata CDN result is already an explicit file selection.
            # Do not let the unrelated global content profile silently drop
            # a chosen image/Spine/model bundle after it has been selected.
            run_settings.asset_content_profile = BundleContentProfile.ALL.value
            run_settings.skip_unindexed_content_bundles = False

        _emit_log(
            callbacks,
            "info",
            f"[METADATA CDN] Downloading {len(bundles)} selected AssetBundle(s), "
            f"{len(sounds)} audio file(s), and {len(movies)} video file(s) "
            f"from {len({match.manifest_name for match in matches})} manifest(s).",
        )
        workers = 1 if Config.disable_multiprocessing else max(1, run_settings.max_workers)
        return self._run_pipeline(
            bundles=bundles,
            sounds=sounds,
            movies=movies,
            file_filter="",
            literal=False,
            settings=run_settings,
            workers=workers,
            content_profile=BundleContentProfile.ALL.value,
            callbacks=callbacks,
            cancel_event=cancel_event,
        )

    @property
    def cysp2skel(self) -> Cysp2Skel:
        base_dir = self._settings.resolve_output_dir()
        if Dataminer._cysp2skel is None or Dataminer._cysp_base_dir != base_dir:
            Dataminer._cysp_base_dir = base_dir
            Dataminer._cysp2skel = Cysp2Skel(
                base_dir / "a/spine/unitanimation", self.mdb
            )
        return Dataminer._cysp2skel

    def refresh_manifests(self) -> None:
        """Clear in-memory manifest caches so subsequent calls re-read."""
        self._asset_manifest.clear_cache()
        self._sound_manifest.clear_cache()
        self._movie_manifest.clear_cache()

    def get_manifests(
        self,
        match: str = "",
        *,
        literal: bool = False,
        downloader: RobustDownloader | None = None,
        mode: DownloadMode | None = None,
        base_dir: Path | None = None,
    ) -> list[Manifest | SoundManifest | MovieManifest]:
        resolved_base = base_dir if base_dir is not None else self._settings.resolve_output_dir()
        self._asset_manifest.bind_downloader(downloader, mode, base_dir=resolved_base)
        self._sound_manifest.bind_downloader(downloader, mode, base_dir=resolved_base)
        self._movie_manifest.bind_downloader(downloader, mode, base_dir=resolved_base)

        regex = compile_filter(match, literal=literal)
        manifests: list[Manifest | SoundManifest | MovieManifest] = []
        for asset_sub in self._asset_manifest.get_files(match, literal=literal):
            asset_sub.bind_downloader(downloader, mode, base_dir=resolved_base)
            manifests.append(asset_sub)

        for extra in (self._sound_manifest, self._movie_manifest):
            if regex is None or regex.search(extra.name):
                manifests.append(extra)
        return manifests

    def list_available_manifests(
        self,
        *,
        settings: RuntimeSettings | None = None,
        force_refresh: bool = False,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> list[Manifest | SoundManifest | MovieManifest]:
        active = settings or self._settings
        if force_refresh:
            self.refresh_manifests()
        dl = RobustDownloader(
            active,
            cancel_event=cancel_event,
            on_log=callbacks.on_log if callbacks else None,
        )
        mode = DownloadMode.REDOWNLOAD if force_refresh else DownloadMode.SKIP
        try:
            return self.get_manifests(
                "",
                downloader=dl,
                mode=mode,
                base_dir=active.resolve_output_dir(),
            )
        finally:
            dl.close()

    def preview_targets(
        self,
        *,
        manifest_filter: str,
        assetbundle_filter: str = "",
        file_filter: str = "",
        except_filter: str = "",
        literal: bool = False,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> DataminePreview:
        """Resolve targets and apply filename/content filters before asset downloads."""
        compile_filter(manifest_filter, literal=literal)
        compile_filter(assetbundle_filter, literal=literal)
        compile_filter(file_filter, literal=literal)
        except_terms = parse_exclude_terms(except_filter)

        active = settings or self._settings
        content_profile = active.asset_content_profile
        if content_profile not in BundleContentProfile.choices():
            raise ValueError(f"Unknown AssetBundle content profile: {content_profile}")
        if (
            content_profile != BundleContentProfile.ALL.value
            and not HAS_UNITYPY
            and not active.skip_unindexed_content_bundles
        ):
            raise RuntimeError(
                "Content-aware bundle filtering requires UnityPy. "
                "Install it with: python -m pip install -r requirements.txt"
            )
        request_key = _preview_request_key(
            manifest_filter,
            assetbundle_filter,
            file_filter,
            except_terms,
            literal,
            active,
            self.version,
        )
        content_index = (
            BundleContentIndex(active.resolve_output_dir() / ".kyouka_bundle_index.json")
            if content_profile != BundleContentProfile.ALL.value
            else None
        )
        dl = RobustDownloader(
            active,
            cancel_event=cancel_event,
            on_log=callbacks.on_log if callbacks else None,
        )
        preview = DataminePreview(
            except_terms=except_terms,
            content_profile=content_profile,
            request_key=request_key,
        )
        try:
            _emit_stage(callbacks, "Checking manifest list...")
            manifests = self.get_manifests(
                manifest_filter,
                literal=literal,
                downloader=dl,
                mode=DownloadMode.SKIP,
                base_dir=active.resolve_output_dir(),
            )
            total_m = len(manifests)
            for idx, manifest in enumerate(manifests, start=1):
                if cancel_event is not None and cancel_event.is_set():
                    break
                preview.matched_manifests.append(manifest.name)
                _emit_stage(
                    callbacks,
                    f"Reading manifest ({idx}/{total_m}): {manifest.name}",
                )
                try:
                    if isinstance(manifest, Manifest):
                        selected = manifest.get_files(assetbundle_filter, literal=literal)
                        included, excluded = exclude_files_by_terms(selected, except_terms)
                        preview.excluded_targets += excluded
                        if content_profile == BundleContentProfile.ALL.value:
                            preview.bundles.extend(included)
                        else:
                            assert content_index is not None
                            for bundle in included:
                                if cancel_event is not None and cancel_event.is_set():
                                    break
                                content = content_index.lookup(
                                    bundle.hash, bundle.size, bundle.raw_path
                                )
                                local_is_current = False
                                if content is None and bundle.size > 0 and bundle.path.is_file():
                                    try:
                                        local_is_current = (
                                            bundle.path.stat().st_size == bundle.size
                                        )
                                    except OSError:
                                        local_is_current = False
                                if content is None and local_is_current:
                                    try:
                                        _emit_stage(
                                            callbacks,
                                            f"Inspecting cached bundle content: {bundle.name}",
                                        )
                                        content = bundle.inspect_content()
                                        content_index.store(
                                            bundle.hash,
                                            bundle.size,
                                            bundle.raw_path,
                                            bundle.name,
                                            content,
                                            persist=False,
                                        )
                                        preview.indexed_local_bundles += 1
                                    except Exception as exc:
                                        preview.content_scan_failures += 1
                                        _emit_log(
                                            callbacks,
                                            "warn",
                                            f"[CONTENT INDEX] Could not inspect cached bundle "
                                            f"{bundle.name}; keeping it as unknown: {exc}",
                                        )
                                if content is None:
                                    if active.skip_unindexed_content_bundles:
                                        preview.unknown_content_skipped += 1
                                    else:
                                        preview.unknown_content_bundles += 1
                                        preview.bundles.append(bundle)
                                elif content.matches(content_profile):
                                    if content.unparsed_script_objects:
                                        _emit_log(
                                            callbacks,
                                            "warn",
                                            f"[CONTENT INDEX] {bundle.name} contains "
                                            f"{content.unparsed_script_objects} MonoBehaviour/"
                                            "ScriptableObject object(s). The bundle is kept "
                                            "conservatively, but those objects are not parsed yet.",
                                        )
                                    preview.bundles.append(bundle)
                                else:
                                    preview.content_filtered_bundles += 1
                    elif isinstance(manifest, SoundManifest):
                        selected = manifest.get_files(file_filter, literal=literal)
                        included, excluded = exclude_files_by_terms(selected, except_terms)
                        preview.sounds.extend(included)
                        preview.excluded_targets += excluded
                    elif isinstance(manifest, MovieManifest):
                        selected = manifest.get_files(file_filter, literal=literal)
                        included, excluded = exclude_files_by_terms(selected, except_terms)
                        preview.movies.extend(included)
                        preview.excluded_targets += excluded
                except DownloadCancelledError:
                    break
                except Exception as exc:
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[WARN] Failed to read manifest {manifest.name}: {exc}",
                    )
            if content_index is not None and content_index.dirty:
                try:
                    content_index.save()
                except OSError as exc:
                    preview.content_scan_failures += 1
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[CONTENT INDEX] Could not save the local bundle index: {exc}",
                    )
        finally:
            dl.close()
        if preview.excluded_targets:
            _emit_log(
                callbacks,
                "info",
                f"[EXCEPT] Excluded {preview.excluded_targets} downloadable targets by keyword.",
            )
        if content_profile != BundleContentProfile.ALL.value:
            _emit_log(
                callbacks,
                "info",
                f"[CONTENT] Profile={content_profile}; "
                f"{preview.content_filtered_bundles} cached non-matching bundle(s) skipped, "
                f"{preview.unknown_content_bundles} unknown bundle(s) queued for first-time inspection, "
                f"{preview.unknown_content_skipped} unknown bundle(s) skipped by strict cache-only mode.",
            )
        return preview

    def datamine(
        self,
        *,
        manifest_filter: str,
        assetbundle_filter: str = "",
        file_filter: str = "",
        except_filter: str = "",
        literal: bool = False,
        settings: RuntimeSettings | None = None,
        preview: DataminePreview | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> DatamineSummary:
        """
        Execute a resilient 2-stage datamine pipeline:
          Stage 1: Download raw files via bounded ThreadPoolExecutor with timeout,
                   auto-retry, atomic .part writes, and skip/redownload handling.
          Stage 2: Optionally extract/convert downloaded files strictly according
                   to `settings`, isolated per-file so one error never crashes the run.
        """
        active = settings or self._settings
        workers = 1 if Config.disable_multiprocessing else max(1, active.max_workers)

        requested_except_terms = parse_exclude_terms(except_filter)
        requested_key = _preview_request_key(
            manifest_filter,
            assetbundle_filter,
            file_filter,
            requested_except_terms,
            literal,
            active,
            self.version,
        )
        resolved = (
            preview
            if preview is not None and preview.request_key == requested_key
            else self.preview_targets(
                manifest_filter=manifest_filter,
                assetbundle_filter=assetbundle_filter,
                file_filter=file_filter,
                except_filter=except_filter,
                literal=literal,
                settings=active,
                callbacks=callbacks,
                cancel_event=cancel_event,
            )
        )

        if cancel_event is not None and cancel_event.is_set():
            return DatamineSummary(cancelled=True)

        return self._run_pipeline(
            bundles=resolved.bundles,
            sounds=resolved.sounds,
            movies=resolved.movies,
            file_filter=file_filter,
            literal=literal,
            settings=active,
            workers=workers,
            excluded_targets=resolved.excluded_targets,
            content_profile=resolved.content_profile,
            prefiltered_bundles=resolved.content_filtered_bundles,
            unknown_content_skipped=resolved.unknown_content_skipped,
            content_scan_failures=resolved.content_scan_failures,
            indexed_local_bundles=resolved.indexed_local_bundles,
            callbacks=callbacks,
            cancel_event=cancel_event,
        )

    def retry_failed(
        self,
        *,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> DatamineSummary:
        """Re-run only the tasks saved in failed_tasks.json from a previous session."""
        active = settings or self._settings
        records = self.load_failed_records()
        if not records:
            _emit_log(callbacks, "info", "No failed files were found in failed_tasks.json.")
            return DatamineSummary()

        base_dir = active.resolve_output_dir()
        bundles: list[AssetBundle] = []
        sounds: list[SoundFile] = []
        movies: list[MovieFile] = []
        file_filter = ""
        literal = False
        content_profile = str(
            records[0].get(
                "asset_content_profile", active.asset_content_profile
            )
        )

        for rec in records:
            kind = rec.get("kind")
            raw_path = rec.get("raw_path", "")
            hash_ = rec.get("hash", "")
            size = int(rec.get("size", 0))
            if not file_filter and rec.get("file_filter"):
                file_filter = str(rec["file_filter"])
            if rec.get("literal"):
                literal = True

            if kind == "asset_bundle":
                bundles.append(AssetBundle(raw_path, hash_, size, base_dir=base_dir))
            elif kind == "sound":
                sounds.append(SoundFile(raw_path, hash_, size, base_dir=base_dir))
            elif kind == "movie":
                movies.append(MovieFile(raw_path, hash_, size, base_dir=base_dir))

        workers = 1 if Config.disable_multiprocessing else max(1, active.max_workers)
        return self._run_pipeline(
            bundles=bundles,
            sounds=sounds,
            movies=movies,
            file_filter=file_filter,
            literal=literal,
            settings=active,
            workers=workers,
            content_profile=content_profile,
            callbacks=callbacks,
            cancel_event=cancel_event,
        )

    @staticmethod
    def convert_local_files(
        paths: list[Path],
        *,
        file_filter: str = "",
        literal: bool = False,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> DatamineSummary:
        """
        Convert already-downloaded local files (.unity3d, .awb, .usm) completely
        offline without connecting to the CDN.
        """
        active = replace(settings or RuntimeSettings(), enable_convert=True)
        discovered: list[Path] = []
        supported_ext = {".unity3d", ".awb", ".usm"}

        for raw in paths:
            p = Path(raw)
            if p.is_file() and p.suffix.lower() in supported_ext:
                discovered.append(p)
            elif p.is_dir():
                for child in sorted(p.rglob("*")):
                    if child.is_file() and child.suffix.lower() in supported_ext:
                        discovered.append(child)

        summary = DatamineSummary(total_targets=len(discovered))
        if not discovered:
            _emit_log(
                callbacks,
                "warn",
                "No .unity3d, .awb, or .usm files were found in the selected location.",
            )
            return summary

        base_dir = active.resolve_output_dir()
        _emit_stage(callbacks, f"Local Conversion ({len(discovered)} files)...")
        _emit_log(
            callbacks,
            "info",
            f"Starting offline conversion for {len(discovered)} local files...",
        )

        for idx, file_path in enumerate(discovered, start=1):
            if cancel_event is not None and cancel_event.is_set():
                summary.cancelled = True
                _emit_log(callbacks, "warn", "Conversion cancelled by user.")
                break

            ext = file_path.suffix.lower()
            try:
                if ext == ".unity3d":
                    if not active.should_extract_unity:
                        summary.skipped_convert += 1
                    else:
                        bundle = AssetBundle.from_local(file_path, base_dir=base_dir)
                        ex_cnt, sk_cnt, errs = bundle.extract_matching(
                            file_filter,
                            literal=literal,
                            settings=active,
                            content_profile=active.asset_content_profile,
                            on_log=callbacks.on_log if callbacks else None,
                        )
                        summary.converted += ex_cnt
                        summary.skipped_convert += sk_cnt
                        if errs:
                            summary.failed_converts += len(errs)
                            summary.errors.extend(errs)
                            for err in errs:
                                _emit_log(callbacks, "error", f"[CONV-FAIL] {err}")
                elif ext == ".awb":
                    sf = SoundFile.from_local(file_path)
                    st = sf.convert(
                        settings=active,
                        on_log=callbacks.on_log if callbacks else None,
                    )
                    if st == "converted":
                        summary.converted += 1
                    else:
                        summary.skipped_convert += 1
                elif ext == ".usm":
                    mf = MovieFile.from_local(file_path)
                    st = mf.convert(
                        settings=active,
                        on_log=callbacks.on_log if callbacks else None,
                    )
                    if st == "converted":
                        summary.converted += 1
                    else:
                        summary.skipped_convert += 1
            except Exception as exc:
                summary.failed_converts += 1
                err_msg = f"Conversion failed for {file_path.name}: {exc}"
                summary.errors.append(err_msg)
                _emit_log(callbacks, "error", f"[CONV-FAIL] {err_msg}")

            _emit_progress(
                callbacks, "convert", idx, len(discovered), file_path.name, summary
            )
            if idx % 25 == 0:
                gc.collect()

        return summary

    def download_spine_dependencies(
        self,
        unit_id: int,
        *,
        settings: RuntimeSettings | None = None,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> DatamineSummary:
        """
        One-click helper that downloads & extracts all required Spine .cysp bundles
        (000000 base, common class motions, and unit variants) for a given 6-digit unit_id.
        """
        base = settings or self._settings
        spine_settings = replace(
            base,
            enable_convert=True,
            convert_text=False,
            convert_spine=True,
            convert_images=False,
            convert_storydata=False,
            convert_audio=False,
            convert_video=False,
            asset_content_profile=BundleContentProfile.SPINE_ONLY.value,
            skip_unindexed_content_bundles=False,
        )
        prefix = str(unit_id // 100)
        bundle_regex = rf"(?:000000|common|{prefix}[0-9]{{2}})"
        _emit_log(
            callbacks,
            "info",
            f"Downloading Spine .cysp dependencies for Unit {unit_id} (pattern: {bundle_regex})...",
        )
        return self.datamine(
            manifest_filter="spine",
            assetbundle_filter=bundle_regex,
            file_filter="cysp",
            literal=False,
            settings=spine_settings,
            callbacks=callbacks,
            cancel_event=cancel_event,
        )

    def _run_pipeline(
        self,
        *,
        bundles: list[AssetBundle],
        sounds: list[SoundFile],
        movies: list[MovieFile],
        file_filter: str,
        literal: bool,
        settings: RuntimeSettings,
        workers: int,
        excluded_targets: int = 0,
        content_profile: str = BundleContentProfile.ALL.value,
        prefiltered_bundles: int = 0,
        unknown_content_skipped: int = 0,
        content_scan_failures: int = 0,
        indexed_local_bundles: int = 0,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> DatamineSummary:
        summary = DatamineSummary(
            total_targets=len(bundles) + len(sounds) + len(movies),
            excluded_targets=excluded_targets,
            content_filtered_bundles=prefiltered_bundles,
            unknown_content_skipped=unknown_content_skipped,
            content_scan_failures=content_scan_failures,
            content_indexed_bundles=indexed_local_bundles,
        )
        if summary.total_targets == 0:
            _emit_log(callbacks, "warn", "No files matched the selected filter.")
            return summary

        targets: list[tuple[str, AssetBundle | SoundFile | MovieFile]] = (
            [("asset_bundle", b) for b in bundles]
            + [("sound", s) for s in sounds]
            + [("movie", m) for m in movies]
        )

        failed_records: list[dict[str, Any]] = []
        ready_targets: list[tuple[str, AssetBundle | SoundFile | MovieFile]] = []
        newly_downloaded_bundles: set[str] = set()

        dl = RobustDownloader(
            settings,
            cancel_event=cancel_event,
            on_log=callbacks.on_log if callbacks else None,
        )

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

        _emit_stage(
            callbacks,
            f"Stage 1/2: Downloading {summary.total_targets} files (workers={workers})...",
        )
        _emit_log(
            callbacks,
            "info",
            f"[Stage 1/2] Downloading {summary.total_targets} files "
            f"(mode={settings.mode.value}, workers={workers})...",
        )
        done = 0
        try:
            if workers == 1:
                for kind, item in targets:
                    if dl.is_cancelled:
                        summary.cancelled = True
                        break
                    k, obj, status, msg = _download_item(kind, item)
                    if status == "downloaded" and isinstance(obj, AssetBundle):
                        newly_downloaded_bundles.add(_bundle_identity(obj))
                    done += 1
                    self._handle_download_result(
                        done,
                        summary.total_targets,
                        k,
                        obj,
                        status,
                        msg,
                        file_filter,
                        literal,
                        summary,
                        ready_targets,
                        failed_records,
                        callbacks,
                        content_profile,
                    )
            else:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    future_map = {
                        pool.submit(_download_item, kind, item): (kind, item)
                        for kind, item in targets
                    }
                    for fut in as_completed(future_map):
                        k, obj, status, msg = fut.result()
                        if status == "downloaded" and isinstance(obj, AssetBundle):
                            newly_downloaded_bundles.add(_bundle_identity(obj))
                        done += 1
                        self._handle_download_result(
                            done,
                            summary.total_targets,
                            k,
                            obj,
                            status,
                            msg,
                            file_filter,
                            literal,
                            summary,
                            ready_targets,
                            failed_records,
                            callbacks,
                            content_profile,
                        )
        except KeyboardInterrupt:
            dl.cancel()
            summary.cancelled = True
            _emit_log(
                callbacks,
                "warn",
                "[!] Download cancelled by user (Ctrl+C). Temporary (.part) files were cleaned up.",
            )
        finally:
            dl.close()
            self._save_failed_records(failed_records)

        if summary.cancelled or (cancel_event is not None and cancel_event.is_set()):
            summary.cancelled = True
            _emit_stage(callbacks, "Cancelled by user.")
            return summary

        # Unknown bundles are downloaded once so their Unity object types can be
        # indexed. Known non-matching bundles were already removed by preview and
        # therefore never enter the download queue.
        if content_profile != BundleContentProfile.ALL.value and ready_targets:
            content_index = BundleContentIndex(
                settings.resolve_output_dir() / ".kyouka_bundle_index.json"
            )
            content_ready: list[tuple[str, AssetBundle | SoundFile | MovieFile]] = []
            scan_targets = [
                item
                for kind, item in ready_targets
                if kind == "asset_bundle"
                and isinstance(item, AssetBundle)
                and content_index.lookup(item.hash, item.size, item.raw_path) is None
            ]
            scan_total = len(scan_targets)
            scan_done = 0
            for kind, item in ready_targets:
                if cancel_event is not None and cancel_event.is_set():
                    summary.cancelled = True
                    _emit_stage(callbacks, "Content inspection cancelled by user.")
                    break
                if kind != "asset_bundle" or not isinstance(item, AssetBundle):
                    content_ready.append((kind, item))
                    continue
                content = content_index.lookup(item.hash, item.size, item.raw_path)
                scanned_this_bundle = content is None
                if scanned_this_bundle:
                    scan_done += 1
                    _emit_stage(
                        callbacks,
                        f"Checking unindexed bundle ({scan_done}/{scan_total}): {item.name}",
                    )
                    was_downloaded_now = _bundle_identity(item) in newly_downloaded_bundles
                    local_is_current = was_downloaded_now
                    if not local_is_current and item.size > 0 and item.path.is_file():
                        try:
                            local_is_current = item.path.stat().st_size == item.size
                        except OSError:
                            local_is_current = False
                    if not local_is_current:
                        # skip_any may preserve an older local file regardless of size.
                        # Never cache its contents under the current manifest hash.
                        summary.content_scan_failures += 1
                        _emit_log(
                            callbacks,
                            "warn",
                            f"[CONTENT INDEX] Cannot safely inspect {item.name}: the local file "
                            "is absent or its size differs from the current manifest. Keeping it "
                            "without indexing; use Skip or Redownload to refresh it.",
                        )
                        content_ready.append((kind, item))
                        _emit_progress(
                            callbacks,
                            "content_index",
                            scan_done,
                            scan_total,
                            item.name,
                            summary,
                        )
                        continue

                    try:
                        content = item.inspect_content()
                        content_index.store(
                            item.hash, item.size, item.raw_path, item.name, content,
                            persist=False,
                        )
                        summary.content_indexed_bundles += 1
                    except Exception as exc:
                        summary.content_scan_failures += 1
                        _emit_log(
                            callbacks,
                            "warn",
                            f"[CONTENT INDEX] Could not inspect {item.name}; "
                            f"keeping the raw bundle rather than excluding it: {exc}",
                        )
                        content_ready.append((kind, item))
                        _emit_progress(
                            callbacks,
                            "content_index",
                            scan_done,
                            scan_total,
                            item.name,
                            summary,
                        )
                        continue
                if content.matches(content_profile):
                    if content.unparsed_script_objects:
                        _emit_log(
                            callbacks,
                            "warn",
                            f"[CONTENT INDEX] {item.name} contains "
                            f"{content.unparsed_script_objects} MonoBehaviour/"
                            "ScriptableObject object(s). Raw bundle is retained; "
                            "those objects are not parsed yet.",
                        )
                    content_ready.append((kind, item))
                else:
                    # Remove only files fetched by this run. If the downloader skipped
                    # an existing local bundle, leave that user-owned copy untouched.
                    was_downloaded_now = _bundle_identity(item) in newly_downloaded_bundles
                    if was_downloaded_now:
                        try:
                            item.path.unlink(missing_ok=True)
                        except OSError as exc:
                            _emit_log(
                                callbacks,
                                "warn",
                                f"[CONTENT INDEX] Could not remove new non-matching bundle "
                                f"{item.name}: {exc}",
                            )
                    summary.content_filtered_bundles += 1
                    _emit_log(
                        callbacks,
                        "info",
                        f"[CONTENT INDEX] {item.name}: no objects for profile "
                        f"'{content_profile}'; "
                        f"{'new download removed' if was_downloaded_now else 'existing local file kept'}.",
                    )
                if scanned_this_bundle and scan_total:
                    _emit_progress(
                        callbacks,
                        "content_index",
                        scan_done,
                        scan_total,
                        item.name,
                        summary,
                    )
            if content_index.dirty:
                try:
                    content_index.save()
                except OSError as exc:
                    summary.content_scan_failures += 1
                    _emit_log(
                        callbacks,
                        "warn",
                        f"[CONTENT INDEX] Could not save the local bundle index: {exc}",
                    )
            ready_targets = content_ready

        if summary.cancelled or (cancel_event is not None and cancel_event.is_set()):
            summary.cancelled = True
            _emit_stage(callbacks, "Cancelled during bundle content inspection.")
            return summary

        if not settings.enable_convert or not ready_targets:
            if not settings.enable_convert:
                _emit_log(
                    callbacks,
                    "info",
                    "[Stage 2/2] Conversion is disabled in settings (raw downloads only).",
                )
            _emit_stage(callbacks, "Completed.")
            return summary

        total_conv = len(ready_targets)
        _emit_stage(callbacks, f"Stage 2/2: Conversion {total_conv} files...")
        _emit_log(
            callbacks,
            "info",
            f"[Stage 2/2] Processing conversions for {total_conv} files...",
        )
        try:
            for idx, (kind, item) in enumerate(ready_targets, start=1):
                if cancel_event is not None and cancel_event.is_set():
                    summary.cancelled = True
                    _emit_log(callbacks, "warn", "[!] Conversion cancelled by user.")
                    break
                try:
                    if kind == "asset_bundle" and isinstance(item, AssetBundle):
                        if not settings.should_extract_unity:
                            summary.skipped_convert += 1
                        else:
                            ex_cnt, sk_cnt, errs = item.extract_matching(
                                file_filter,
                                literal=literal,
                                settings=settings,
                                content_profile=content_profile,
                                on_log=callbacks.on_log if callbacks else None,
                            )
                            summary.converted += ex_cnt
                            summary.skipped_convert += sk_cnt
                            if errs:
                                summary.failed_converts += len(errs)
                                summary.errors.extend(errs)
                                for err in errs:
                                    _emit_log(callbacks, "error", f"  [CONV-FAIL] {err}")
                    elif kind == "sound" and isinstance(item, SoundFile):
                        st = item.convert(
                            settings=settings,
                            on_log=callbacks.on_log if callbacks else None,
                        )
                        if st == "converted":
                            summary.converted += 1
                        else:
                            summary.skipped_convert += 1
                    elif kind == "movie" and isinstance(item, MovieFile):
                        st = item.convert(
                            settings=settings,
                            on_log=callbacks.on_log if callbacks else None,
                        )
                        if st == "converted":
                            summary.converted += 1
                        else:
                            summary.skipped_convert += 1
                except Exception as exc:
                    summary.failed_converts += 1
                    err_msg = f"[{idx}/{total_conv}] Conversion failed for {item.name}: {exc}"
                    summary.errors.append(err_msg)
                    _emit_log(callbacks, "error", f"  [CONV-FAIL] {err_msg}")

                _emit_progress(callbacks, "convert", idx, total_conv, item.name, summary)
                if idx % 25 == 0:
                    gc.collect()
        except KeyboardInterrupt:
            summary.cancelled = True
            _emit_log(
                callbacks, "warn", "[!] Conversion cancelled by user (Ctrl+C)."
            )

        _emit_stage(callbacks, "Completed." if not summary.cancelled else "Cancelled.")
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
        literal: bool,
        summary: DatamineSummary,
        ready_targets: list[tuple[str, AssetBundle | SoundFile | MovieFile]],
        failed_records: list[dict[str, Any]],
        callbacks: DatamineCallbacks | None,
        content_profile: str = BundleContentProfile.ALL.value,
    ) -> None:
        if status == "downloaded":
            summary.downloaded += 1
            ready_targets.append((kind, obj))
            _emit_log(
                callbacks,
                "success",
                f"  [{done}/{total}] [DL  ] {obj.name} -> {obj.path}",
            )
        elif status == "skipped":
            summary.skipped += 1
            ready_targets.append((kind, obj))
            _emit_log(callbacks, "skip", f"  [{done}/{total}] [SKIP] {obj.name}")
        elif status == "cancelled":
            summary.cancelled = True
        else:
            summary.failed_downloads += 1
            summary.errors.append(f"DL {obj.name}: {msg}")
            _emit_log(
                callbacks,
                "error",
                f"  [{done}/{total}] [FAIL] {obj.name} ({msg})",
            )
            raw_path = (
                obj.raw_path if isinstance(obj, AssetBundle) else obj._path.as_posix()
            )
            failed_records.append(
                {
                    "kind": kind,
                    "raw_path": raw_path,
                    "hash": obj.hash,
                    "size": obj.size,
                    "name": obj.name,
                    "file_filter": file_filter,
                    "literal": literal,
                    "asset_content_profile": content_profile,
                    "error": msg,
                }
            )
        _emit_progress(callbacks, "download", done, total, obj.name, summary)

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

    @staticmethod
    def clear_failed_records() -> None:
        if FAILED_TASKS_PATH.exists():
            FAILED_TASKS_PATH.unlink()

    def get_skel(
        self,
        unit_id: int,
        *,
        on_log: Callable[[str, str], None] | None = None,
    ) -> Path | None:
        buffer = self.cysp2skel.get_skeleton_buffer(unit_id)
        if buffer is None:
            err = self.cysp2skel.last_error or f"Unable to find data for unit_id={unit_id}"
            if on_log:
                on_log("error", err)
            else:
                print(err)
            return None
        base_dir = self._settings.resolve_output_dir()
        path = base_dir / f"a/spine/sdnormal/spine_{unit_id}/{unit_id}.skel"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as f:
            f.write(buffer.read())
        msg = f"EX {path.absolute()}"
        if on_log:
            on_log("success", msg)
        else:
            print(msg)
        return path
