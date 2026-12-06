"""Regression tests for the 3-stage streaming dataminer pipeline (Issue #151 PR A)."""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import tempfile
import threading
import time
import unittest
from concurrent.futures import Future
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from unittest.mock import Mock, patch

from src.asset_bundle import AssetBundle
from src.asset_inventory import AssetInventory, INVENTORY_FILENAME
from src.bundle_content_index import (
    BundleContentIndex,
    BundleContentProfile,
    BundleContentSummary,
)
from src.config import Config, DownloadMode, RuntimeSettings
from src.dataminer import (
    DatamineCallbacks,
    DatamineSummary,
    Dataminer,
    _convert_target_worker,
    _get_process_pool_cancel_event,
    _inspect_bundle_content_worker,
)
from src.files import CdbFile, MovieFile, SoundFile
from src.gui import KyoukaAssetExplorerApp


def _md5_hex(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


class _FakeDownloader:
    def __init__(self, *_args, cancel_event=None, **_kwargs) -> None:
        self._cancel_event = cancel_event or threading.Event()
        self.closed = False

    @property
    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def cancel(self) -> None:
        self._cancel_event.set()

    def close(self) -> None:
        self.closed = True


class _FakeVar:
    def __init__(self, initial: str = "") -> None:
        self._value = initial

    def get(self) -> str:
        return self._value

    def set(self, value: str) -> None:
        self._value = str(value)


class _FakeProgressBar:
    def __init__(self) -> None:
        self.stopped = 0
        self.configs: list[dict[str, object]] = []

    def stop(self) -> None:
        self.stopped += 1

    def configure(self, **kwargs) -> None:
        self.configs.append(dict(kwargs))


def _spawn_probe_convert_worker(payload):
    """Top-level pickleable worker for verifying real spawn ProcessPoolExecutor."""
    kind, raw_path, _base_dir, _settings, _ff, _lit, _profile = payload
    path = Path(raw_path)
    out = path.with_suffix(".spawn_ok")
    out.write_text(f"{kind}:{os.getpid()}", encoding="utf-8")
    return {
        "converted": 1,
        "skipped": 0,
        "errors": [],
        "logs": [],
    }


class PipelinedDataminerTests(unittest.TestCase):
    def test_streaming_overlap_starts_conversion_before_next_download_finishes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                max_workers=2,
                max_convert_workers=1,
                enable_convert=True,
                convert_text=True,
                convert_audio=True,
            )
            b1 = AssetBundle("a/first.unity3d", "hash-1", 10, base_dir=root)
            s2 = SoundFile("v/second.awb", "hash-2", 10, base_dir=root)

            target1_conv_started = threading.Event()
            timeline: list[str] = []
            timeline_lock = threading.Lock()

            def fake_download(item, **_kwargs) -> str:
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.write_bytes(b"0123456789")
                if item.name == "second.awb":
                    # A batch-sequential pipeline would deadlock here waiting for
                    # Stage 2/3 conversion before Stage 1 completes.
                    if not target1_conv_started.wait(timeout=4.0):
                        raise TimeoutError("Target 1 conversion did not overlap with Target 2 download.")
                with timeline_lock:
                    timeline.append(f"dl:{item.name}")
                return "downloaded"

            def fake_convert(payload):
                kind, raw_path, *_rest = payload
                name = Path(raw_path).name
                with timeline_lock:
                    timeline.append(f"conv_start:{kind}:{name}")
                if name == "first.unity3d":
                    target1_conv_started.set()
                return {"converted": 1, "skipped": 0, "errors": [], "logs": []}

            with (
                patch.object(Config, "disable_multiprocessing", True),
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(AssetBundle, "download", fake_download),
                patch.object(SoundFile, "download", fake_download),
                patch("src.dataminer._convert_target_worker", side_effect=fake_convert),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = Dataminer(version=10071800, settings=settings)._run_pipeline(
                    bundles=[b1],
                    sounds=[s2],
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=2,
                )

            self.assertFalse(summary.cancelled)
            self.assertEqual(summary.downloaded, 2)
            self.assertEqual(summary.converted, 2)
            self.assertEqual(summary.failed_converts, 0)
            self.assertIn("conv_start:asset_bundle:first.unity3d", timeline)
            self.assertIn("dl:second.awb", timeline)
            self.assertLess(
                timeline.index("conv_start:asset_bundle:first.unity3d"),
                timeline.index("dl:second.awb"),
                f"Expected Target 1 conversion to start before Target 2 finished downloading; got {timeline}",
            )

    def test_spawn_process_pool_executes_streaming_conversions_in_child_processes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                max_workers=2,
                max_convert_workers=2,
                enable_convert=True,
                convert_audio=True,
            )
            sounds = [
                SoundFile("v/one.awb", "h1", 5, base_dir=root),
                SoundFile("v/two.awb", "h2", 5, base_dir=root),
            ]

            def fake_download(item, **_kwargs) -> str:
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.write_bytes(b"12345")
                return "downloaded"

            with (
                patch.object(Config, "disable_multiprocessing", False),
                patch("src.dataminer.available_cpu_count", return_value=4),
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(SoundFile, "download", fake_download),
                patch("src.dataminer._convert_target_worker", new=_spawn_probe_convert_worker),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = Dataminer(version=10071800, settings=settings)._run_pipeline(
                    bundles=[],
                    sounds=sounds,
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=2,
                )

            self.assertEqual(summary.downloaded, 2)
            self.assertEqual(summary.converted, 2)
            self.assertEqual(summary.failed_converts, 0)
            for s in sounds:
                marker = s.path.with_suffix(".spawn_ok")
                self.assertTrue(marker.is_file())
                kind, pid_str = marker.read_text(encoding="utf-8").split(":", 1)
                self.assertEqual(kind, "sound")
                self.assertNotEqual(int(pid_str), os.getpid())

    def test_non_matching_profile_deletes_new_bundle_before_conversion(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                max_workers=2,
                max_convert_workers=1,
                enable_convert=True,
                convert_text=True,
                convert_images=True,
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
            )
            image_payload = b"image-only-bundle-bytes"
            text_payload = b"text-story-bundle-bytes"
            image_bundle = AssetBundle(
                "a/image_only.unity3d",
                "img-hash",
                len(image_payload),
                base_dir=root,
                manifest_name="all_assetmanifest",
                truth_version=10071800,
                content_md5=_md5_hex(image_payload),
            )
            text_bundle = AssetBundle(
                "a/text_bundle.unity3d",
                "txt-hash",
                len(text_payload),
                base_dir=root,
                manifest_name="all_assetmanifest",
                truth_version=10071800,
                content_md5=_md5_hex(text_payload),
            )
            payload_by_name = {
                "image_only.unity3d": image_payload,
                "text_bundle.unity3d": text_payload,
            }
            converted_paths: list[str] = []

            def fake_download(item, **_kwargs) -> str:
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.write_bytes(payload_by_name[item.name])
                return "downloaded"

            def fake_inspect(payload):
                local_path = Path(payload[0])
                if local_path.name == "image_only.unity3d":
                    return BundleContentSummary(image_assets=4), []
                return BundleContentSummary(text_assets=2), []

            def fake_convert(payload):
                raw_path = payload[1]
                converted_paths.append(Path(raw_path).name)
                derivative = Path(raw_path).with_suffix(".txt")
                derivative.write_text("extracted", encoding="utf-8")
                return {"converted": 1, "skipped": 0, "errors": [], "logs": []}

            with (
                patch.object(Config, "disable_multiprocessing", True),
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(AssetBundle, "download", fake_download),
                patch("src.dataminer._inspect_bundle_content_worker", side_effect=fake_inspect),
                patch("src.dataminer._convert_target_worker", side_effect=fake_convert),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = Dataminer(version=10071800, settings=settings)._run_pipeline(
                    bundles=[image_bundle, text_bundle],
                    sounds=[],
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=2,
                    content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                )

            self.assertEqual(summary.downloaded, 2)
            self.assertEqual(summary.content_filtered_bundles, 1)
            self.assertEqual(summary.converted, 1)
            self.assertFalse(image_bundle.path.exists())
            self.assertFalse(image_bundle.path.with_suffix(".txt").exists())
            self.assertTrue(text_bundle.path.is_file())
            self.assertEqual(converted_paths, ["text_bundle.unity3d"])

    def test_digest_mutation_guard_rejects_commits_and_parent_owns_inventory_commits(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                max_workers=2,
                max_convert_workers=1,
                enable_convert=False,
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
            )
            good_bytes = b"valid-text-bundle-bytes"
            mutated_initial = b"initial-bundle-bytes-00"
            mutated_after = b"mutated-bundle-bytes-99"
            self.assertEqual(len(mutated_initial), len(mutated_after))

            good_bundle = AssetBundle(
                "a/good.unity3d",
                "good-hash",
                len(good_bytes),
                base_dir=root,
                manifest_name="storydata_assetmanifest",
                truth_version=10071800,
                content_md5=_md5_hex(good_bytes),
            )
            mutated_bundle = AssetBundle(
                "a/mutated.unity3d",
                "mut-hash",
                len(mutated_initial),
                base_dir=root,
                manifest_name="storydata_assetmanifest",
                truth_version=10071800,
                content_md5=_md5_hex(mutated_initial),
            )
            initial_map = {
                "good.unity3d": good_bytes,
                "mutated.unity3d": mutated_initial,
            }

            def fake_download(item, **_kwargs) -> str:
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.write_bytes(initial_map[item.name])
                return "downloaded"

            def fake_inspect(payload):
                local_path = Path(payload[0])
                if local_path.name == "mutated.unity3d":
                    # Simulate external tampering during worker inspection.
                    local_path.write_bytes(mutated_after)
                return (
                    BundleContentSummary(text_assets=1),
                    [
                        {
                            "path_id": 7,
                            "object_type": "TextAsset",
                            "object_name": "sample_text",
                            "container": "assets/sample_text.txt",
                            "name_error": "",
                            "japanese_texts": [
                                {"field_path": "m_Script", "source_text": "こんにちは"}
                            ],
                        }
                    ],
                )

            parent_pid = os.getpid()
            parent_tid = threading.get_ident()
            commit_threads: list[tuple[int, int, str]] = []
            orig_index_bundle = AssetInventory.index_bundle

            def spy_index_bundle(inv_self, **kwargs):
                commit_threads.append(
                    (os.getpid(), threading.get_ident(), str(kwargs.get("raw_path")))
                )
                return orig_index_bundle(inv_self, **kwargs)

            with (
                patch.object(Config, "disable_multiprocessing", True),
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(AssetBundle, "download", fake_download),
                patch("src.dataminer._inspect_bundle_content_worker", side_effect=fake_inspect),
                patch.object(AssetInventory, "index_bundle", spy_index_bundle),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = Dataminer(version=10071800, settings=settings)._run_pipeline(
                    bundles=[good_bundle, mutated_bundle],
                    sounds=[],
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=2,
                    content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                )

            self.assertEqual(summary.asset_inventory_indexed_bundles, 1)
            self.assertEqual(summary.asset_inventory_failures, 1)
            self.assertEqual(summary.content_scan_failures, 1)
            self.assertEqual(commit_threads, [(parent_pid, parent_tid, "a/good.unity3d")])
            self.assertTrue(mutated_bundle.path.is_file())
            self.assertEqual(mutated_bundle.path.read_bytes(), mutated_after)

            content_index = BundleContentIndex(root / ".kyouka_bundle_index.json")
            self.assertIsNotNone(
                content_index.lookup(
                    good_bundle.hash,
                    good_bundle.size,
                    good_bundle.raw_path,
                    manifest_content_md5=good_bundle.content_md5,
                )
            )
            self.assertIsNone(
                content_index.lookup(
                    mutated_bundle.hash,
                    mutated_bundle.size,
                    mutated_bundle.raw_path,
                    manifest_content_md5=mutated_bundle.content_md5,
                )
            )

    def test_cancellation_under_backpressure_unblocks_and_flushes_failed_tasks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            failed_path = root / "failed_tasks.json"
            settings = RuntimeSettings(
                output_dir=str(root),
                max_workers=4,
                max_convert_workers=1,
                enable_convert=True,
                convert_audio=True,
            )
            sounds = [
                SoundFile(f"v/track_{i:02d}.awb", f"hash-{i}", 8, base_dir=root)
                for i in range(12)
            ]
            cancel_event = threading.Event()
            converter_entered = threading.Event()
            download_count = 0
            download_lock = threading.Lock()
            worker_threads_active: set[int] = set()

            def fake_download(item, **_kwargs) -> str:
                nonlocal download_count
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.write_bytes(b"12345678")
                with download_lock:
                    download_count += 1
                    if item.name == "track_00.awb":
                        return "failed"
                return "downloaded"

            def slow_convert(payload):
                tid = threading.get_ident()
                worker_threads_active.add(tid)
                try:
                    converter_entered.set()
                    evt = _get_process_pool_cancel_event() or cancel_event
                    evt.wait(timeout=10.0)
                    return {
                        "converted": 0,
                        "skipped": 0,
                        "errors": ["ExternalProcessCancelledError: cancelled"],
                        "logs": [],
                    }
                finally:
                    worker_threads_active.discard(tid)

            def _trigger_cancel() -> None:
                if converter_entered.wait(timeout=3.0):
                    # Let backpressure fill the bounded convert queue briefly.
                    time.sleep(0.15)
                    cancel_event.set()

            canceller = threading.Thread(target=_trigger_cancel, daemon=True)
            canceller.start()
            started_at = time.monotonic()

            def sound_download(self, **_kwargs) -> str:
                nonlocal download_count
                if self.name == "track_00.awb":
                    with download_lock:
                        download_count += 1
                    raise RuntimeError("simulated network error")
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_bytes(b"12345678")
                with download_lock:
                    download_count += 1
                return "downloaded"

            with (
                patch.object(Config, "disable_multiprocessing", True),
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(SoundFile, "download", sound_download),
                patch("src.dataminer._convert_target_worker", side_effect=slow_convert),
            ):
                summary = Dataminer(version=10071800, settings=settings)._run_pipeline(
                    bundles=[],
                    sounds=sounds,
                    movies=[],
                    file_filter="track",
                    literal=False,
                    settings=settings,
                    workers=4,
                    cancel_event=cancel_event,
                )
            canceller.join(timeout=2.0)
            elapsed = time.monotonic() - started_at

            self.assertTrue(summary.cancelled)
            self.assertLess(elapsed, 5.0)
            self.assertEqual(worker_threads_active, set())
            self.assertTrue(failed_path.is_file())
            persisted = json.loads(failed_path.read_text(encoding="utf-8"))
            self.assertEqual(len(persisted), 1)
            self.assertEqual(persisted[0]["name"], "track_00.awb")
            self.assertEqual(persisted[0]["failure_stage"], "download")
            self.assertEqual(summary.failed_converts, 0)

    def test_backpressure_halts_new_downloads_when_conversion_queue_is_saturated(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                max_workers=2,
                max_convert_workers=1,
                enable_convert=True,
                convert_audio=True,
            )
            sounds = [
                SoundFile(f"v/bp_{i:02d}.awb", f"h-{i}", 4, base_dir=root)
                for i in range(20)
            ]
            cancel_event = threading.Event()
            first_convert_entered = threading.Event()
            downloaded_before_cancel = 0
            dl_lock = threading.Lock()

            def fake_download(self, **_kwargs) -> str:
                nonlocal downloaded_before_cancel
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_bytes(b"1234")
                with dl_lock:
                    downloaded_before_cancel += 1
                return "downloaded"

            def blocked_convert(_payload):
                first_convert_entered.set()
                evt = _get_process_pool_cancel_event() or cancel_event
                evt.wait(timeout=5.0)
                return {
                    "converted": 0,
                    "skipped": 0,
                    "errors": ["ExternalProcessCancelledError: cancelled"],
                    "logs": [],
                }

            def _wait_then_cancel() -> None:
                if first_convert_entered.wait(timeout=3.0):
                    # Allow bounded staging queue to saturate, then cancel before
                    # all 20 targets could ever be downloaded if backpressure works.
                    time.sleep(0.25)
                    cancel_event.set()

            t = threading.Thread(target=_wait_then_cancel, daemon=True)
            t.start()
            with (
                patch.object(Config, "disable_multiprocessing", True),
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(SoundFile, "download", fake_download),
                patch("src.dataminer._convert_target_worker", side_effect=blocked_convert),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = Dataminer(version=10071800, settings=settings)._run_pipeline(
                    bundles=[],
                    sounds=sounds,
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=2,
                    cancel_event=cancel_event,
                )
            t.join(timeout=2.0)

            self.assertTrue(summary.cancelled)
            self.assertLess(
                downloaded_before_cancel,
                20,
                f"Expected backpressure to cap downloads below 20; downloaded={downloaded_before_cancel}",
            )

    def test_concurrent_resolve_output_path_with_mkdir_is_thread_safe(self) -> None:
        from src.path_safety import resolve_output_path

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            errors: list[Exception] = []
            err_lock = threading.Lock()

            def _worker(idx: int) -> None:
                try:
                    for attempt in range(10):
                        rel = f"v/sub_{attempt}/track_{idx}.awb"
                        resolved = resolve_output_path(root, rel)
                        resolved.parent.mkdir(parents=True, exist_ok=True)
                        resolved_again = resolve_output_path(root, rel)
                        self.assertEqual(resolved, resolved_again)
                except Exception as exc:
                    with err_lock:
                        errors.append(exc)

            threads = [threading.Thread(target=_worker, args=(i,)) for i in range(12)]
            for th in threads:
                th.start()
            for th in threads:
                th.join(timeout=5.0)
            self.assertEqual(errors, [])

    def test_broken_process_pool_preserves_raw_files_and_records_conversion_failures(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            failed_path = root / "failed_tasks.json"
            settings = RuntimeSettings(
                output_dir=str(root),
                max_workers=2,
                max_convert_workers=2,
                enable_convert=True,
                convert_audio=True,
            )
            sounds = [
                SoundFile(f"v/clip_{i}.awb", f"h-{i}", 12, base_dir=root)
                for i in range(4)
            ]

            def fake_download(self, **_kwargs) -> str:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_bytes(f"raw-awb-{self.name}".encode("utf-8"))
                return "downloaded"

            class _BrokenPoolDouble:
                def __init__(self, **_kwargs) -> None:
                    self._broken = False
                    self._count = 0
                    self.failed_names: set[str] = set()

                def signal_cancel(self) -> None:
                    pass

                def submit(self, payload):
                    self._count += 1
                    name = Path(payload[1]).name
                    if self._broken:
                        self.failed_names.add(name)
                        raise BrokenProcessPool("simulated pool already broken")
                    fut: Future = Future()
                    if self._count == 1:
                        fut.set_result({"converted": 1, "skipped": 0, "errors": [], "logs": []})
                    else:
                        self._broken = True
                        self.failed_names.add(name)
                        fut.set_exception(BrokenProcessPool("worker segfault"))
                    return fut

                def shutdown(self, **_kwargs) -> None:
                    pass

            broken_pool = _BrokenPoolDouble()
            with (
                patch.object(Config, "disable_multiprocessing", True),
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(SoundFile, "download", fake_download),
                patch("src.dataminer._StreamingStagePool", return_value=broken_pool),
            ):
                summary = Dataminer(version=10071800, settings=settings)._run_pipeline(
                    bundles=[],
                    sounds=sounds,
                    movies=[],
                    file_filter="clip",
                    literal=True,
                    settings=settings,
                    workers=2,
                )

            self.assertFalse(summary.cancelled)
            self.assertEqual(summary.downloaded, 4)
            self.assertEqual(summary.failed_downloads, 0)
            self.assertEqual(summary.converted, 1)
            self.assertEqual(summary.failed_converts, 3)
            for s in sounds:
                self.assertTrue(s.path.is_file())
                self.assertEqual(
                    s.path.read_bytes(),
                    f"raw-awb-{s.name}".encode("utf-8"),
                )
            persisted = json.loads(failed_path.read_text(encoding="utf-8"))
            self.assertEqual(len(persisted), 3)
            self.assertTrue(all(rec["failure_stage"] == "conversion" for rec in persisted))
            self.assertEqual(len({rec["name"] for rec in persisted}), 3)

    def test_broken_inspection_pool_keeps_raw_bundles_and_unblocks_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                max_workers=2,
                max_convert_workers=2,
                enable_convert=False,
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
            )
            bundles = [
                AssetBundle(
                    f"a/bundle_{i}.unity3d",
                    f"hash-{i}",
                    len(f"raw-bnd-{i}".encode("utf-8")),
                    base_dir=root,
                    manifest_name="all_assetmanifest",
                    truth_version=10071800,
                    content_md5=_md5_hex(f"raw-bnd-{i}".encode("utf-8")),
                )
                for i in range(3)
            ]

            def fake_download(self, **_kwargs) -> str:
                idx = self.name.split("_")[1].split(".")[0]
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_bytes(f"raw-bnd-{idx}".encode("utf-8"))
                return "downloaded"

            inspect_submits = 0

            class _BrokenInspectPool:
                def __init__(self, worker_fn, **_kwargs) -> None:
                    self._is_inspect = worker_fn is _inspect_bundle_content_worker
                    self._broken = False

                def signal_cancel(self) -> None:
                    pass

                def submit(self, payload):
                    nonlocal inspect_submits
                    if self._is_inspect:
                        inspect_submits += 1
                    if self._is_inspect and self._broken:
                        raise BrokenProcessPool("inspect pool broken")
                    fut: Future = Future()
                    if self._is_inspect:
                        self._broken = True
                        fut.set_exception(BrokenProcessPool("unitypy worker crashed"))
                    else:
                        fut.set_result({"converted": 0, "skipped": 0, "errors": [], "logs": []})
                    return fut

                def shutdown(self, **_kwargs) -> None:
                    pass

            with (
                patch.object(Config, "disable_multiprocessing", True),
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(AssetBundle, "download", fake_download),
                patch("src.dataminer._StreamingStagePool", side_effect=lambda wf, **kw: _BrokenInspectPool(wf, **kw)),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = Dataminer(version=10071800, settings=settings)._run_pipeline(
                    bundles=bundles,
                    sounds=[],
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=2,
                    content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                )

            self.assertGreater(inspect_submits, 0)
            self.assertFalse(summary.cancelled)
            self.assertEqual(summary.downloaded, 3)
            self.assertEqual(summary.content_scan_failures, 3)
            for idx, b in enumerate(bundles):
                self.assertTrue(b.path.is_file())
                self.assertEqual(b.path.read_bytes(), f"raw-bnd-{idx}".encode("utf-8"))

    def test_pickle_roundtrip_and_interleaved_telemetry_with_cdb(self) -> None:
        settings = RuntimeSettings(enable_convert=True, convert_text=True)
        inspect_payload = (
            "D:/out/a/sample.unity3d",
            "D:/out",
            "a/sample.unity3d",
            "pool-token",
            128,
            "all_assetmanifest",
            10071800,
        )
        inspect_result = (
            BundleContentSummary(text_assets=2, story_assets=1),
            [{"path_id": 1, "object_type": "TextAsset", "japanese_texts": []}],
        )
        convert_payload = (
            "asset_bundle",
            "D:/out/a/sample.unity3d",
            "D:/out",
            settings,
            "story",
            False,
            BundleContentProfile.TEXT_AND_STORY.value,
        )
        convert_result = {
            "converted": 1,
            "skipped": 0,
            "errors": [],
            "logs": [("info", "ok")],
        }
        for obj in (inspect_payload, inspect_result, convert_payload, convert_result):
            roundtripped = pickle.loads(pickle.dumps(obj))
            self.assertEqual(roundtripped, obj)

        # Verify interleaved pipeline callbacks + CDB bypass + GUI progress handler tolerance.
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            cdb_payload = b"cdb-binary-bytes"
            cdb = CdbFile(
                "a/masterdata_master_0003.cdb",
                "cdb-pool",
                len(cdb_payload),
                base_dir=root,
                content_md5=_md5_hex(cdb_payload),
                manifest_name="masterdata_assetmanifest",
                truth_version=10071800,
            )
            movie = MovieFile("m/intro.usm", "mov-pool", 10, base_dir=root)
            s_settings = RuntimeSettings(
                output_dir=str(root),
                max_workers=2,
                max_convert_workers=1,
                enable_convert=True,
                convert_video=True,
            )
            progress_events: list[tuple[str, int, int, str, DatamineSummary]] = []

            def dl_cdb(self, **_kwargs) -> str:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_bytes(cdb_payload)
                return "downloaded"

            def dl_movie(self, **_kwargs) -> str:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_bytes(b"0123456789")
                return "downloaded"

            def fake_convert(payload):
                self.assertNotEqual(payload[0], "cdb")
                return {"converted": 1, "skipped": 0, "errors": [], "logs": []}

            callbacks = DatamineCallbacks(
                on_progress=lambda stg, done, tot, item, summ: progress_events.append(
                    (stg, done, tot, item, summ)
                ),
                on_log=lambda *_args: None,
                on_stage=lambda *_args: None,
            )

            with (
                patch.object(Config, "disable_multiprocessing", True),
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(CdbFile, "download", dl_cdb),
                patch.object(MovieFile, "download", dl_movie),
                patch("src.dataminer._convert_target_worker", side_effect=fake_convert),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = Dataminer(version=10071800, settings=s_settings)._run_pipeline(
                    bundles=[],
                    sounds=[],
                    movies=[movie],
                    cdb_files=[cdb],
                    file_filter="",
                    literal=False,
                    settings=s_settings,
                    workers=2,
                    callbacks=callbacks,
                )

            self.assertEqual(summary.downloaded, 2)
            self.assertEqual(summary.converted, 1)
            self.assertEqual(summary.failed_downloads, 0)
            self.assertEqual(summary.failed_converts, 0)
            reports = list((root / "reports" / "cdb-acquisition").glob("*.json"))
            self.assertEqual(len(reports), 1)
            stages = [ev[0] for ev in progress_events]
            self.assertEqual(stages.count("download"), 2)
            self.assertEqual(stages.count("convert"), 1)

            # Verify GUI _handle_ui_event tolerates interleaved download + convert updates cleanly.
            app = object.__new__(KyoukaAssetExplorerApp)
            app.progress_bar = _FakeProgressBar()
            app.progress_pct_var = _FakeVar("0.00%")
            app.stage_var = _FakeVar("Ready.")
            app.stats_var = _FakeVar("")
            app._pipeline_download_progress = None

            KyoukaAssetExplorerApp._handle_ui_event(
                app,
                "progress",
                ("download", 1, 4, "first.unity3d", DatamineSummary(downloaded=1)),
            )
            self.assertEqual(app.progress_bar.configs[-1]["maximum"], 4)
            self.assertEqual(app.progress_bar.configs[-1]["value"], 1)

            # Interleaved convert (1/1) while downloads are at 1/4 must NOT snap progress bar to 1/1 (100%).
            KyoukaAssetExplorerApp._handle_ui_event(
                app,
                "progress",
                ("convert", 1, 1, "first.unity3d", DatamineSummary(downloaded=1, converted=1)),
            )
            self.assertEqual(app.progress_bar.configs[-1]["maximum"], 4)
            self.assertEqual(app.progress_bar.configs[-1]["value"], 1)
            self.assertIn("CONV: 1", app.stats_var.get())
            self.assertIn("DL 1/4", app.stage_var.get())

            # Once downloads reach 4/4, subsequent convert progress drives bar to completion.
            KyoukaAssetExplorerApp._handle_ui_event(
                app,
                "progress",
                ("download", 4, 4, "fourth.unity3d", DatamineSummary(downloaded=4, converted=1)),
            )
            KyoukaAssetExplorerApp._handle_ui_event(
                app,
                "progress",
                ("convert", 4, 4, "fourth.unity3d", DatamineSummary(downloaded=4, converted=4)),
            )
            self.assertEqual(app.progress_bar.configs[-1]["maximum"], 4)
            self.assertEqual(app.progress_bar.configs[-1]["value"], 4)
            self.assertEqual(app.progress_pct_var.get(), "100.00% (4/4)")
            self.assertIn("CONV: 4", app.stats_var.get())


if __name__ == "__main__":
    unittest.main()
