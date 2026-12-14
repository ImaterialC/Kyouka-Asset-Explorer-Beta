from __future__ import annotations

import json
import multiprocessing
import os
import sys
import threading
import time
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.asset_bundle import AssetBundle
from src.config import Config, RuntimeSettings, available_cpu_count
from src.dataminer import (
    DatamineCallbacks,
    DatamineSummary,
    Dataminer,
    _conversion_worker_count,
    _get_process_pool_cancel_event,
    _iter_worker_results,
    _failed_record_for_target,
    _failed_record_identity,
)
from src.raw_cleanup import capture_outputs
from src.files.movie_file import MovieFile
from src.files.sound_file import SoundFile
from src.process_control import ExternalProcessCancelledError, run_external_process


def _worker_process_id(payload: int) -> tuple[int, int]:
    time.sleep(0.18)
    return os.getpid(), payload


def _worker_run_cancellable_converter(marker_path: str) -> int:
    cancel_event = _get_process_pool_cancel_event()
    if cancel_event is None:
        raise RuntimeError("Process-pool cancellation event was not initialized.")
    marker_literal = repr(marker_path)
    script = (
        "from pathlib import Path; import time; "
        f"Path({marker_literal}).write_text('started', encoding='utf-8'); "
        "time.sleep(30)"
    )
    run_external_process(
        [sys.executable, "-c", script],
        timeout=8,
        cancel_event=cancel_event,
    )
    return 0


def _save_failed_queue_records_from_process(
    queue_path: str,
    worker_index: int,
    record_count: int,
    start_barrier,
) -> None:
    """Spawn target: repeatedly add unique failures to one shared queue."""
    for record_index in range(record_count):
        # Synchronize every write round so independent processes contend on
        # the same read/merge/replace transaction instead of running in sequence.
        start_barrier.wait(timeout=30)
        record = {
            "source": "cdn",
            "failure_stage": "download",
            "kind": "sound",
            "raw_path": f"parallel/{worker_index}_{record_index}.awb",
            "hash": f"worker-{worker_index}-{record_index}",
            "size": 1024,
            "name": f"worker-{worker_index}_{record_index}.awb",
            "error": "simulated concurrent failure",
        }
        Dataminer._save_failed_records([record], queue_path=Path(queue_path))


class _FakeDownloader:
    def __init__(self, *_args, cancel_event=None, **_kwargs) -> None:
        self._cancel_event = cancel_event or threading.Event()

    @property
    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def close(self) -> None:
        return None


class DownloadParallelismTests(unittest.TestCase):
    def test_process_pool_uses_multiple_worker_processes_when_enabled(self) -> None:
        if available_cpu_count() < 2:
            self.skipTest("This runner exposes only one CPU to the process.")
        original = Config.disable_multiprocessing
        try:
            Config.disable_multiprocessing = False
            results = list(
                _iter_worker_results(
                    _worker_process_id,
                    list(range(8)),
                    max_workers=min(4, available_cpu_count()),
                )
            )
        finally:
            Config.disable_multiprocessing = original

        process_ids = {result[0] for _index, result, error in results if error is None}
        self.assertEqual(len(results), 8)
        self.assertGreaterEqual(len(process_ids), 2)

    def test_cancel_stops_already_running_converter_processes_in_pool(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            markers = [root / "converter-1.started", root / "converter-2.started"]
            cancel_event = threading.Event()
            captured: dict[str, object] = {}

            def collect_results() -> None:
                try:
                    captured["results"] = list(
                        _iter_worker_results(
                            _worker_run_cancellable_converter,
                            [str(path) for path in markers],
                            max_workers=2,
                            cancel_event=cancel_event,
                        )
                    )
                except BaseException as exc:
                    captured["exception"] = exc

            worker_thread = threading.Thread(target=collect_results, daemon=True)
            started_at = time.monotonic()
            with (
                patch.object(Config, "disable_multiprocessing", False),
                patch("src.dataminer.available_cpu_count", return_value=2),
            ):
                worker_thread.start()
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline and not all(path.exists() for path in markers):
                    time.sleep(0.05)
                both_converters_started = all(path.exists() for path in markers)
                cancel_event.set()
                worker_thread.join(timeout=7)

            elapsed = time.monotonic() - started_at
            self.assertTrue(both_converters_started, "Both converter subprocesses should have started.")
            self.assertFalse(worker_thread.is_alive(), "Process-pool workers did not stop after cancellation.")
            self.assertNotIn("exception", captured)
            results = captured.get("results")
            self.assertIsInstance(results, list)
            assert isinstance(results, list)
            self.assertEqual(len(results), 2)
            self.assertTrue(
                all(
                    isinstance(error, ExternalProcessCancelledError)
                    for _index, _result, error in results
                )
            )
            self.assertLess(
                elapsed,
                7.0,
                "Cancellation should not wait for the converter's 8-second timeout.",
            )

    def test_conversion_worker_count_respects_cpu_affinity_and_task_count(self) -> None:
        settings = RuntimeSettings(max_convert_workers=8)
        with patch("src.dataminer.available_cpu_count", return_value=4):
            self.assertEqual(_conversion_worker_count(settings, 20), 4)
            self.assertEqual(_conversion_worker_count(settings, 2), 2)

    def test_conversion_worker_count_respects_global_multiprocessing_disable(self) -> None:
        settings = RuntimeSettings(max_convert_workers=8)
        with patch.object(Config, "disable_multiprocessing", True):
            self.assertEqual(_conversion_worker_count(settings, 20), 1)
    def test_pipeline_runs_multiple_downloads_at_the_same_time(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                max_workers=2,
                enable_convert=False,
            )
            bundles = [
                AssetBundle("a/first.unity3d", "first-hash", 100, base_dir=root),
                AssetBundle("a/second.unity3d", "second-hash", 100, base_dir=root),
            ]
            barrier = threading.Barrier(2)
            active = 0
            peak_active = 0
            active_lock = threading.Lock()
            progress_events: list[tuple[str, int, int, str]] = []

            def concurrent_download(self, **_kwargs) -> str:
                nonlocal active, peak_active
                with active_lock:
                    active += 1
                    peak_active = max(peak_active, active)
                try:
                    # A serial implementation breaks this barrier and fails the test.
                    barrier.wait(timeout=5)
                    time.sleep(0.05)
                    return "downloaded"
                finally:
                    with active_lock:
                        active -= 1

            callbacks = DatamineCallbacks(
                on_progress=lambda stage, done, total, item, _summary: progress_events.append(
                    (stage, done, total, item)
                )
            )
            with (
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(AssetBundle, "download", concurrent_download),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = Dataminer(version=123456, settings=settings)._run_pipeline(
                    bundles=bundles,
                    sounds=[],
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=2,
                    callbacks=callbacks,
                )

            self.assertEqual(summary.downloaded, 2)
            self.assertEqual(summary.failed_downloads, 0)
            self.assertGreaterEqual(peak_active, 2)
            self.assertEqual(len(progress_events), 2)
            self.assertTrue(all(event[0] == "download" for event in progress_events))


class FailedTaskQueueTests(unittest.TestCase):
    def test_corrupt_failed_queue_is_not_treated_as_empty_or_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            failed_path = Path(temp_dir) / "failed_tasks.json"
            record = {
                "source": "cdn",
                "failure_stage": "download",
                "kind": "movie",
                "raw_path": "a/intro.usm",
                "hash": "hash-a",
                "size": 100,
                "name": "intro.usm",
                "error": "timeout",
            }
            for payload in ("{ invalid json", '{"unexpected": "object"}'):
                with self.subTest(payload=payload):
                    original = payload.encode("utf-8")
                    failed_path.write_bytes(original)
                    with patch("src.dataminer.runtime_state_path", return_value=failed_path):
                        with self.assertRaisesRegex(RuntimeError, "refusing to overwrite"):
                            Dataminer.load_failed_records()
                        with self.assertRaisesRegex(RuntimeError, "refusing to overwrite"):
                            Dataminer._save_failed_records([record])
                    self.assertEqual(failed_path.read_bytes(), original)

    def test_failed_queue_with_malformed_record_is_not_partially_discarded(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            failed_path = Path(temp_dir) / "failed_tasks.json"
            original = json.dumps(
                [
                    {"kind": "movie", "raw_path": "a/intro.usm"},
                    "malformed-record",
                ]
            )
            failed_path.write_text(original, encoding="utf-8")
            with patch("src.dataminer.runtime_state_path", return_value=failed_path):
                with self.assertRaisesRegex(RuntimeError, "malformed record"):
                    Dataminer.load_failed_records()
                with self.assertRaisesRegex(RuntimeError, "malformed record"):
                    Dataminer._save_failed_records([])
            self.assertEqual(failed_path.read_text(encoding="utf-8"), original)

    def test_assetbundle_failure_records_preserve_manifest_and_truth_version(self) -> None:
        bundle = AssetBundle(
            "a/storydata_1001001.unity3d",
            "pool-token",
            4096,
            manifest_name="storydata2_assetmanifest",
            truth_version=779,
            content_md5="a" * 32,
        )
        failed_records: list[dict[str, object]] = []
        Dataminer._handle_download_result(
            done=1,
            total=1,
            kind="asset_bundle",
            obj=bundle,
            status="failed",
            msg="network failure",
            file_filter="storydata",
            literal=True,
            summary=DatamineSummary(),
            ready_targets=[],
            failed_records=failed_records,
            callbacks=None,
            content_profile="text_and_story",
        )
        self.assertEqual(failed_records[0]["manifest_name"], "storydata2_assetmanifest")
        self.assertEqual(failed_records[0]["truth_version"], 779)
        self.assertEqual(failed_records[0]["content_md5"], "a" * 32)

        conversion_record = _failed_record_for_target(
            "asset_bundle",
            bundle,
            failure_stage="conversion",
            error="conversion failure",
            file_filter="",
            literal=False,
            content_profile="all",
        )
        self.assertEqual(conversion_record["manifest_name"], "storydata2_assetmanifest")
        self.assertEqual(conversion_record["truth_version"], 779)

    def test_failed_queue_with_invalid_size_is_preserved(self) -> None:
        invalid_sizes = ("not-a-number", None, -1, 1.5, True)
        with tempfile.TemporaryDirectory() as temp_dir:
            failed_path = Path(temp_dir) / "failed_tasks.json"
            with patch("src.dataminer.runtime_state_path", return_value=failed_path):
                for invalid_size in invalid_sizes:
                    original = json.dumps(
                        [
                            {
                                "kind": "asset_bundle",
                                "raw_path": "a/storydata.unity3d",
                                "hash": "pool-token",
                                "size": invalid_size,
                            }
                        ]
                    )
                    failed_path.write_text(original, encoding="utf-8")
                    with self.subTest(size=invalid_size):
                        with self.assertRaisesRegex(RuntimeError, "size"):
                            Dataminer.load_failed_records()
                        with self.assertRaisesRegex(RuntimeError, "size"):
                            Dataminer._save_failed_records([])
                        self.assertEqual(
                            failed_path.read_text(encoding="utf-8"),
                            original,
                        )

    def test_failed_queue_accepts_legacy_numeric_string_size(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            failed_path = Path(temp_dir) / "failed_tasks.json"
            failed_path.write_text(
                json.dumps([{"kind": "asset_bundle", "size": "123"}]),
                encoding="utf-8",
            )
            with patch("src.dataminer.runtime_state_path", return_value=failed_path):
                records = Dataminer.load_failed_records()
            self.assertEqual(records[0]["size"], "123")

    def test_assetbundle_retry_restores_manifest_identity_and_truth_version(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            failed_path = root / "failed_tasks.json"
            record = {
                "source": "cdn",
                "failure_stage": "download",
                "kind": "asset_bundle",
                "raw_path": "a/storydata_1001001.unity3d",
                "hash": "pool-token",
                "content_md5": "a" * 32,
                "manifest_name": "storydata2_assetmanifest",
                "truth_version": 779,
                "size": 4096,
                "name": "storydata_1001001.unity3d",
                "file_filter": "storydata",
                "literal": True,
                "asset_content_profile": "all",
                "error": "network failure",
            }
            failed_path.write_text(json.dumps([record]), encoding="utf-8")
            settings = RuntimeSettings(output_dir=str(root), enable_convert=False)
            with (
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch.object(
                    Dataminer,
                    "_run_pipeline",
                    return_value=DatamineSummary(downloaded=1),
                ) as pipeline,
            ):
                Dataminer(version=900, settings=settings).retry_failed()

            pipeline.assert_called_once()
            retried_bundle = pipeline.call_args.kwargs["bundles"][0]
            self.assertEqual(retried_bundle.manifest_name, "storydata2_assetmanifest")
            self.assertEqual(retried_bundle.truth_version, 779)
            self.assertEqual(retried_bundle.content_md5, "a" * 32)

    def test_assetbundle_download_failure_persists_content_md5_and_reuses_it_on_retry(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            failed_path = root / "failed_tasks.json"
            expected_md5 = "a" * 32
            bundle = AssetBundle(
                "a/storydata_100001.unity3d",
                "pool-token",
                128,
                base_dir=root,
                content_md5=expected_md5,
            )
            failed_records: list[dict[str, object]] = []
            Dataminer._handle_download_result(
                1,
                1,
                "asset_bundle",
                bundle,
                "failed",
                "network timeout",
                "",
                False,
                DatamineSummary(),
                [],
                failed_records,
                None,
            )
            self.assertEqual(failed_records[0]["content_md5"], expected_md5)
            failed_path.write_text(json.dumps(failed_records), encoding="utf-8")

            captured = {}

            def fake_pipeline(_self, **kwargs):
                captured["bundle"] = kwargs["bundles"][0]
                self.assertFalse(kwargs.get("delete_raw_after_convert", False))
                return DatamineSummary(downloaded=1, downloaded_bytes=128)

            settings = RuntimeSettings(output_dir=str(root), enable_convert=False)
            with (
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch.object(Dataminer, "_run_pipeline", new=fake_pipeline),
            ):
                summary = Dataminer(version=123456, settings=settings).retry_failed()
                self.assertEqual(summary.downloaded_bytes, 128)

            self.assertEqual(captured["bundle"].content_md5, expected_md5)

    def test_assetbundle_conversion_fallback_reuses_persisted_content_md5(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            failed_path = root / "failed_tasks.json"
            expected_md5 = "b" * 32
            record = {
                "source": "cdn",
                "failure_stage": "conversion",
                "kind": "asset_bundle",
                "raw_path": "a/storydata_100002.unity3d",
                "hash": "pool-token",
                "content_md5": expected_md5,
                "size": 128,
                "name": "storydata_100002.unity3d",
                "file_filter": "",
                "literal": False,
                "asset_content_profile": "all",
                "error": "previous extraction failure",
            }
            failed_path.write_text(json.dumps([record]), encoding="utf-8")
            captured = {}

            def fake_pipeline(_self, **kwargs):
                captured["bundle"] = kwargs["bundles"][0]
                return DatamineSummary(downloaded=1)

            settings = RuntimeSettings(
                output_dir=str(root),
                enable_convert=False,
                convert_text=True,
                convert_storydata=True,
            )
            with (
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch.object(Dataminer, "_run_pipeline", new=fake_pipeline),
                patch("src.dataminer._iter_worker_results") as conversion_workers,
            ):
                Dataminer(version=123456, settings=settings).retry_failed()

            self.assertEqual(captured["bundle"].content_md5, expected_md5)
            conversion_workers.assert_not_called()

    def test_assetbundle_conversion_failed_record_keeps_content_md5(self) -> None:
        expected_md5 = "c" * 32
        bundle = AssetBundle(
            "a/storydata_100003.unity3d",
            "pool-token",
            128,
            content_md5=expected_md5,
        )
        record = _failed_record_for_target(
            "asset_bundle",
            bundle,
            failure_stage="conversion",
            error="parser failed",
            file_filter="",
            literal=False,
            content_profile="all",
        )
        self.assertEqual(record["content_md5"], expected_md5)

    def test_failed_record_identity_keeps_manifest_truth_version_distinct(self) -> None:
        base = {
            "source": "cdn",
            "failure_stage": "download",
            "kind": "asset_bundle",
            "raw_path": "a/storydata_1001001.unity3d",
            "hash": "same-pool-token",
            "file_filter": "storydata",
            "literal": True,
            "asset_content_profile": "text_and_story",
        }
        original = {
            **base,
            "manifest_name": "storydata2_assetmanifest",
            "truth_version": 779,
        }
        other_manifest = {
            **original,
            "manifest_name": "storydata3_assetmanifest",
        }
        other_version = {
            **original,
            "truth_version": 780,
        }
        other_content = {
            **original,
            "content_md5": "different-md5",
        }

        self.assertNotEqual(_failed_record_identity(original), _failed_record_identity(other_manifest))
        self.assertNotEqual(_failed_record_identity(original), _failed_record_identity(other_version))
        self.assertNotEqual(_failed_record_identity(original), _failed_record_identity(other_content))

    def test_unrelated_run_does_not_erase_existing_failures(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            failed_path = Path(temp_dir) / "failed_tasks.json"
            record_a = {
                "source": "cdn",
                "failure_stage": "download",
                "kind": "movie",
                "raw_path": "a/first.usm",
                "hash": "hash-a",
                "size": 100,
                "name": "first.usm",
                "error": "timeout",
            }
            record_b = {
                "source": "cdn",
                "failure_stage": "download",
                "kind": "sound",
                "raw_path": "a/second.awb",
                "hash": "hash-b",
                "size": 200,
                "name": "second.awb",
                "error": "HTTP 503",
            }
            with patch("src.dataminer.runtime_state_path", return_value=failed_path):
                Dataminer._save_failed_records([record_a])
                Dataminer._save_failed_records([record_b])
                records = Dataminer.load_failed_records()

            self.assertEqual({record["name"] for record in records}, {"first.usm", "second.awb"})

    def test_concurrent_process_writers_preserve_every_failed_task_record(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            failed_path = Path(temp_dir) / "failed_tasks.json"
            context = multiprocessing.get_context("spawn")
            worker_count = 3
            records_per_worker = 8
            start_barrier = context.Barrier(worker_count)
            processes = [
                context.Process(
                    target=_save_failed_queue_records_from_process,
                    args=(
                        str(failed_path),
                        worker_index,
                        records_per_worker,
                        start_barrier,
                    ),
                )
                for worker_index in range(worker_count)
            ]

            try:
                for process in processes:
                    process.start()
                for process in processes:
                    process.join(timeout=45)
                still_running = [process for process in processes if process.is_alive()]
                for process in still_running:
                    process.terminate()
                    process.join(timeout=5)

                self.assertFalse(
                    still_running,
                    "A failed-task queue writer did not finish within 45 seconds.",
                )
                self.assertEqual(
                    [process.exitcode for process in processes],
                    [0] * worker_count,
                )
                records = Dataminer.load_failed_records(path=failed_path)
            finally:
                for process in processes:
                    if process.is_alive():
                        process.terminate()
                        process.join(timeout=5)

            expected_count = worker_count * records_per_worker
            self.assertEqual(len(records), expected_count)
            self.assertEqual(
                len({record["raw_path"] for record in records}),
                expected_count,
            )


    def test_resolving_download_failure_keeps_conversion_failure_for_same_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            failed_path = Path(temp_dir) / "failed_tasks.json"
            download_failure = {
                "source": "cdn",
                "failure_stage": "download",
                "kind": "movie",
                "raw_path": "a/video.usm",
                "hash": "same-hash",
                "size": 100,
                "name": "video.usm",
                "error": "timeout",
            }
            conversion_failure = {
                **download_failure,
                "failure_stage": "conversion",
                "error": "UsmToolkit missing",
            }
            with patch("src.dataminer.runtime_state_path", return_value=failed_path):
                Dataminer._save_failed_records([download_failure, conversion_failure])
                Dataminer._save_failed_records(
                    [],
                    resolved_records=[download_failure],
                )
                records = Dataminer.load_failed_records()

            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["failure_stage"], "conversion")
            self.assertEqual(records[0]["error"], "UsmToolkit missing")

    def test_different_filters_are_distinct_retry_tasks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            failed_path = Path(temp_dir) / "failed_tasks.json"
            base = {
                "source": "local",
                "failure_stage": "conversion",
                "kind": "asset_bundle",
                "raw_path": str(Path(temp_dir) / "same.unity3d"),
                "local_path": str(Path(temp_dir) / "same.unity3d"),
                "hash": "",
                "size": 100,
                "name": "same.unity3d",
                "error": "partial extraction",
            }
            all_text = {**base, "file_filter": "TextAsset"}
            sprites = {**base, "file_filter": "Texture2D"}
            with patch("src.dataminer.runtime_state_path", return_value=failed_path):
                Dataminer._save_failed_records([all_text, sprites])
                Dataminer._save_failed_records(
                    [],
                    resolved_records=[all_text],
                )
                remaining = Dataminer.load_failed_records()

            self.assertEqual(len(remaining), 1)
            self.assertEqual(remaining[0]["file_filter"], "Texture2D")


class ConverterFallbackTests(unittest.TestCase):
    def test_enabled_movie_conversion_without_tool_is_a_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            raw = Path(temp_dir) / "intro.usm"
            raw.write_bytes(b"raw-usm")
            movie = MovieFile.from_local(raw)
            settings = RuntimeSettings(enable_convert=True, convert_video=True)
            with patch.object(settings, "resolve_usmtoolkit_path", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "UsmToolkit was not found"):
                    movie.convert(settings=settings)
            self.assertEqual(raw.read_bytes(), b"raw-usm")

    def test_enabled_audio_conversion_without_tool_is_a_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            raw = Path(temp_dir) / "voice.awb"
            raw.write_bytes(b"raw-awb")
            sound = SoundFile.from_local(raw)
            settings = RuntimeSettings(enable_convert=True, convert_audio=True)
            with patch.object(settings, "resolve_vgmstream_path", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "vgmstream-cli was not found"):
                    sound.convert(settings=settings)
            self.assertEqual(raw.read_bytes(), b"raw-awb")

    def test_success_exit_without_movie_output_is_a_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "intro.usm"
            raw.write_bytes(b"raw-usm")
            tool = root / "UsmToolkit.exe"
            tool.write_bytes(b"tool")
            movie = MovieFile.from_local(raw)
            settings = RuntimeSettings(enable_convert=True, convert_video=True)
            completed = SimpleNamespace(returncode=0, stdout="", stderr="")
            with (
                patch.object(settings, "resolve_usmtoolkit_path", return_value=tool),
                patch("src.files.movie_file.subprocess.run", return_value=completed),
            ):
                with self.assertRaisesRegex(RuntimeError, "did not produce a non-empty MP4"):
                    movie.convert(settings=settings)
            self.assertTrue(raw.is_file())

    def test_success_exit_without_audio_output_is_a_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "voice.awb"
            raw.write_bytes(b"raw-awb")
            tool = root / "vgmstream-cli.exe"
            tool.write_bytes(b"tool")
            sound = SoundFile.from_local(raw)
            settings = RuntimeSettings(enable_convert=True, convert_audio=True)
            completed = SimpleNamespace(returncode=0, stdout="", stderr="")
            with (
                patch.object(settings, "resolve_vgmstream_path", return_value=tool),
                patch("src.files.sound_file.subprocess.run", return_value=completed),
            ):
                with self.assertRaisesRegex(RuntimeError, "did not produce a non-empty WAV"):
                    sound.convert(settings=settings)
            self.assertTrue(raw.is_file())

    def test_successful_movie_conversion_promotes_staged_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "intro.usm"
            raw.write_bytes(b"raw-usm")
            old_output = root / "intro.mp4"
            # The refresh check compares (size, mtime_ns). Make the sizes
            # distinct even when Windows timestamps both writes identically.
            old_output.write_bytes(b"previous-mp4")
            tool = root / "UsmToolkit.exe"
            tool.write_bytes(b"tool")
            movie = MovieFile.from_local(raw)
            settings = RuntimeSettings(enable_convert=True, convert_video=True)

            def fake_converter(cmd, **_kwargs):
                staging_dir = Path(cmd[-1])
                (staging_dir / "intro.mp4").write_bytes(b"new-mp4")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with (
                patch.object(settings, "resolve_usmtoolkit_path", return_value=tool),
                patch("src.files.movie_file.run_external_process", side_effect=fake_converter),
                capture_outputs() as outputs,
            ):
                status = movie.convert(settings=settings, overwrite=True)

            self.assertEqual([Path(name) for name, _ in outputs], [old_output])
            self.assertEqual(status, "converted")
            self.assertEqual(old_output.read_bytes(), b"new-mp4")
            self.assertEqual(raw.read_bytes(), b"raw-usm")
            self.assertFalse(list(root.glob(".kconv-*")))

    def test_success_exit_without_refreshing_existing_movie_output_is_a_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "intro.usm"
            raw.write_bytes(b"raw-usm")
            stale_output = root / "intro.mp4"
            stale_output.write_bytes(b"old-mp4")
            tool = root / "UsmToolkit.exe"
            tool.write_bytes(b"tool")
            movie = MovieFile.from_local(raw)
            settings = RuntimeSettings(
                enable_convert=True,
                convert_video=True,
                download_mode="redownload",
            )
            completed = SimpleNamespace(returncode=0, stdout="", stderr="")
            with (
                patch.object(settings, "resolve_usmtoolkit_path", return_value=tool),
                patch("src.files.movie_file.subprocess.run", return_value=completed),
            ):
                with self.assertRaisesRegex(RuntimeError, "did not refresh the existing MP4"):
                    movie.convert(settings=settings)
            self.assertEqual(stale_output.read_bytes(), b"old-mp4")

    def test_movie_adx_missing_vgmstream_test_exe_reports_remediation_without_mutating_tools(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            tool_dir = root / "usmtoolkit"
            vgm_dir = tool_dir / "vgmstream"
            vgm_dir.mkdir(parents=True)
            usm_exe = tool_dir / "UsmToolkit.exe"
            usm_exe.write_bytes(b"tool")
            vgm_cli = vgm_dir / "vgmstream-cli.exe"
            vgm_cli.write_bytes(b"cli")
            raw = root / "character_100161.usm"
            raw.write_bytes(b"raw-usm")

            movie = MovieFile.from_local(raw)
            settings = RuntimeSettings(
                enable_convert=True,
                convert_video=True,
                usmtoolkit_path=str(usm_exe),
                vgmstream_path=str(vgm_cli),
            )
            failed_proc = SimpleNamespace(
                returncode=1,
                stdout="adx audio detected, convert to wav...\n",
                stderr=(
                    "FATAL ERROR: The system cannot find the file specified. "
                    "at UsmToolkit.Helpers.ExecuteProcess(String fileName, String arguments)"
                ),
            )
            with patch(
                "src.files.movie_file.run_external_process",
                return_value=failed_proc,
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    movie.convert(settings=settings)

            msg = str(ctx.exception)
            self.assertIn("vgmstream-cli.exe", msg)
            self.assertIn("vgmstream\\test.exe", msg)
            self.assertIn("The system cannot find the file specified", msg)
            # Never silently copy/mutate files inside external tool folders
            self.assertFalse((vgm_dir / "test.exe").exists())
            self.assertEqual(raw.read_bytes(), b"raw-usm")

    def test_movie_adx_diagnostic_handles_file_not_found_and_negative_controls(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            tool_dir = root / "usmtoolkit"
            vgm_dir = tool_dir / "vgmstream"
            vgm_dir.mkdir(parents=True)
            usm_exe = tool_dir / "UsmToolkit.exe"
            usm_exe.write_bytes(b"tool")
            vgm_cli = vgm_dir / "vgmstream-cli.exe"
            vgm_cli.write_bytes(b"cli")
            raw = root / "character_100161.usm"
            raw.write_bytes(b"raw-usm")

            movie = MovieFile.from_local(raw)
            settings = RuntimeSettings(
                enable_convert=True,
                convert_video=True,
                usmtoolkit_path=str(usm_exe),
                vgmstream_path=str(vgm_cli),
            )

            # 1. Positive case: missing test.exe + "file not found" via ExecuteProcess without "adx" text
            file_not_found_proc = SimpleNamespace(
                returncode=1,
                stdout="",
                stderr=(
                    "Win32Exception: File not found "
                    "at UsmToolkit.Helpers.ExecuteProcess(String fileName, String arguments)"
                ),
            )
            with patch(
                "src.files.movie_file.run_external_process",
                return_value=file_not_found_proc,
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    movie.convert(settings=settings)
            self.assertIn("vgmstream\\test.exe", str(ctx.exception))
            self.assertFalse((vgm_dir / "test.exe").exists())

            # 2. Negative control: missing test.exe + non-missing-file ADX error must NOT blame test.exe
            adx_decode_err = SimpleNamespace(
                returncode=1,
                stdout="adx audio detected, convert to wav...\n",
                stderr="ADX decode error: unsupported channel layout",
            )
            with patch(
                "src.files.movie_file.run_external_process",
                return_value=adx_decode_err,
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    movie.convert(settings=settings)
            self.assertNotIn("Copy vgmstream-cli.exe", str(ctx.exception))
            self.assertIn("ADX decode error", str(ctx.exception))

            # 3. Negative control: missing test.exe + generic ExecuteProcess failure without missing-file evidence
            generic_exec_err = SimpleNamespace(
                returncode=1,
                stdout="",
                stderr=(
                    "Access is denied "
                    "at UsmToolkit.Helpers.ExecuteProcess(String fileName, String arguments)"
                ),
            )
            with patch(
                "src.files.movie_file.run_external_process",
                return_value=generic_exec_err,
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    movie.convert(settings=settings)
            self.assertNotIn("Copy vgmstream-cli.exe", str(ctx.exception))
            self.assertIn("Access is denied", str(ctx.exception))

            # 4. Negative control: when vgmstream/test.exe ALREADY exists, never blame missing test.exe
            (vgm_dir / "test.exe").write_bytes(b"cli")
            other_missing_file_err = SimpleNamespace(
                returncode=1,
                stdout="adx audio detected, convert to wav...\n",
                stderr=(
                    "The system cannot find the file specified. "
                    "at UsmToolkit.Helpers.ExecuteProcess(String fileName, String arguments)"
                ),
            )
            with patch(
                "src.files.movie_file.run_external_process",
                return_value=other_missing_file_err,
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    movie.convert(settings=settings)
            self.assertNotIn("Copy vgmstream-cli.exe", str(ctx.exception))
            self.assertIn("The system cannot find the file specified", str(ctx.exception))

    def test_multiple_awb_subsongs_keep_distinct_wav_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "voice.awb"
            raw.write_bytes(b"raw-awb")
            tool = root / "vgmstream-cli.exe"
            tool.write_bytes(b"tool")
            sound = SoundFile.from_local(raw)
            settings = RuntimeSettings(enable_convert=True, convert_audio=True)

            def fake_vgmstream(*_args, **_kwargs):
                output_dir = Path(_args[0][-1]).parent
                (output_dir / "voice;1.wav").write_bytes(b"track-one")
                (output_dir / "voice;2.wav").write_bytes(b"track-two")
                (output_dir / "voice;3.wav").write_bytes(b"track-three")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with (
                patch.object(settings, "resolve_vgmstream_path", return_value=tool),
                patch("src.files.sound_file.subprocess.run", side_effect=fake_vgmstream),
                capture_outputs() as outputs,
            ):
                status = sound.convert(settings=settings)

            self.assertEqual({Path(name).name for name, _ in outputs},
                             {"voice.wav", "voice_1.wav", "voice_2.wav"})
            self.assertEqual(status, "converted")
            self.assertEqual((root / "voice.wav").read_bytes(), b"track-one")
            self.assertEqual((root / "voice_1.wav").read_bytes(), b"track-two")
            self.assertEqual((root / "voice_2.wav").read_bytes(), b"track-three")
            self.assertFalse((root / "voice;1.wav").exists())
            self.assertFalse((root / "voice;2.wav").exists())
            self.assertFalse((root / "voice;3.wav").exists())
            self.assertEqual(raw.read_bytes(), b"raw-awb")

    def test_awb_subsong_target_collision_fails_before_renaming_any_track(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "voice.awb"
            raw.write_bytes(b"raw-awb")
            tool = root / "vgmstream-cli.exe"
            tool.write_bytes(b"tool")
            sound = SoundFile.from_local(raw)
            settings = RuntimeSettings(enable_convert=True, convert_audio=True)

            def fake_vgmstream(*_args, **_kwargs):
                output_dir = Path(_args[0][-1]).parent
                (output_dir / "voice.wav").write_bytes(b"direct-output")
                (output_dir / "voice;1.wav").write_bytes(b"subsong-one")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with (
                patch.object(settings, "resolve_vgmstream_path", return_value=tool),
                patch("src.files.sound_file.subprocess.run", side_effect=fake_vgmstream),
            ):
                with self.assertRaisesRegex(RuntimeError, "refusing to overwrite an AWB subsong"):
                    sound.convert(settings=settings)

            self.assertFalse((root / "voice.wav").exists())
            self.assertFalse((root / "voice;1.wav").exists())
            self.assertFalse(list(root.glob(".kconv-*")))
            self.assertEqual(raw.read_bytes(), b"raw-awb")

    def test_audio_skip_detects_existing_later_subsong_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "voice.awb"
            raw.write_bytes(b"raw-awb")
            existing = root / "voice_2.wav"
            existing.write_bytes(b"track-three")
            tool = root / "vgmstream-cli.exe"
            tool.write_bytes(b"tool")
            sound = SoundFile.from_local(raw)
            settings = RuntimeSettings(enable_convert=True, convert_audio=True)

            with (
                patch.object(settings, "resolve_vgmstream_path", return_value=tool),
                patch("src.files.sound_file.subprocess.run") as run,
            ):
                status = sound.convert(settings=settings)

            self.assertEqual(status, "skipped")
            run.assert_not_called()
            self.assertEqual(existing.read_bytes(), b"track-three")

    def test_success_exit_without_refreshing_existing_audio_output_is_a_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "voice.awb"
            raw.write_bytes(b"raw-awb")
            stale_output = root / "voice.wav"
            stale_output.write_bytes(b"old-wav")
            tool = root / "vgmstream-cli.exe"
            tool.write_bytes(b"tool")
            sound = SoundFile.from_local(raw)
            settings = RuntimeSettings(
                enable_convert=True,
                convert_audio=True,
                download_mode="redownload",
            )
            completed = SimpleNamespace(returncode=0, stdout="", stderr="")
            with (
                patch.object(settings, "resolve_vgmstream_path", return_value=tool),
                patch("src.files.sound_file.subprocess.run", return_value=completed),
            ):
                with self.assertRaisesRegex(RuntimeError, "did not refresh any existing WAV"):
                    sound.convert(settings=settings)
            self.assertEqual(stale_output.read_bytes(), b"old-wav")

    def test_cancelled_audio_conversion_discards_staged_partial_wavs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "voice.awb"
            raw.write_bytes(b"raw-awb")
            tool = root / "vgmstream-cli.exe"
            tool.write_bytes(b"tool")
            sound = SoundFile.from_local(raw)
            settings = RuntimeSettings(enable_convert=True, convert_audio=True)

            def cancelled_converter(cmd, **_kwargs):
                staging_dir = Path(cmd[-1]).parent
                (staging_dir / "voice;1.wav").write_bytes(b"partial-track")
                raise ExternalProcessCancelledError("cancelled during vgmstream")

            with (
                patch.object(settings, "resolve_vgmstream_path", return_value=tool),
                patch("src.files.sound_file.run_external_process", side_effect=cancelled_converter),
            ):
                with self.assertRaises(ExternalProcessCancelledError):
                    sound.convert(settings=settings, cancel_event=threading.Event())

            self.assertEqual(raw.read_bytes(), b"raw-awb")
            self.assertFalse((root / "voice.wav").exists())
            self.assertFalse((root / "voice;1.wav").exists())
            self.assertFalse(list(root.glob(".kconv-*")))

    def test_cancelled_movie_conversion_preserves_existing_mp4_and_discards_staging(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "intro.usm"
            raw.write_bytes(b"raw-usm")
            old_output = root / "intro.mp4"
            old_output.write_bytes(b"previous-good-mp4")
            tool = root / "UsmToolkit.exe"
            tool.write_bytes(b"tool")
            movie = MovieFile.from_local(raw)
            settings = RuntimeSettings(enable_convert=True, convert_video=True)

            def cancelled_converter(cmd, **_kwargs):
                staging_dir = Path(cmd[-1])
                (staging_dir / "intro.mp4").write_bytes(b"partial-mp4")
                raise ExternalProcessCancelledError("cancelled during UsmToolkit")

            with (
                patch.object(settings, "resolve_usmtoolkit_path", return_value=tool),
                patch("src.files.movie_file.run_external_process", side_effect=cancelled_converter),
            ):
                with self.assertRaises(ExternalProcessCancelledError):
                    movie.convert(
                        settings=settings,
                        overwrite=True,
                        cancel_event=threading.Event(),
                    )

            self.assertEqual(raw.read_bytes(), b"raw-usm")
            self.assertEqual(old_output.read_bytes(), b"previous-good-mp4")
            self.assertFalse(list(root.glob(".kconv-*")))

    def test_asset_bundle_is_released_when_extraction_raises(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "broken.unity3d"
            path.write_bytes(b"fixture")
            settings = RuntimeSettings(
                enable_convert=True,
                convert_text=True,
            )

            class FakeBundle:
                released = False

                def extract_matching(self, *_args, **_kwargs):
                    raise RuntimeError("fixture extraction failure")

                def release(self):
                    self.released = True

            fake_bundle = FakeBundle()
            with patch("src.dataminer.AssetBundle.from_local", return_value=fake_bundle):
                from src.dataminer import _convert_target_worker

                result = _convert_target_worker(
                    (
                        "asset_bundle",
                        str(path),
                        str(path.parent),
                        settings,
                        "",
                        False,
                        settings.asset_content_profile,
                    )
                )

            self.assertTrue(fake_bundle.released)
            self.assertTrue(result["errors"])


class StageAwareRetryTests(unittest.TestCase):
    @staticmethod
    def _write_failed_queue(path: Path, records: list[dict[str, object]]) -> None:
        path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")

    @staticmethod
    def _fake_worker_results(captured_jobs: list[tuple], result: dict[str, object]):
        def run(_worker, jobs, *, max_workers, cancel_event):
            captured_jobs.extend(jobs)
            for index in range(len(jobs)):
                yield index, result, None
        return run

    def test_cdn_conversion_retry_uses_existing_raw_file_even_in_redownload_mode(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "a" / "usm" / "intro.usm"
            raw.parent.mkdir(parents=True)
            raw.write_bytes(b"valid-raw-usm")
            failed_path = root / "failed_tasks.json"
            record = {
                "source": "cdn",
                "failure_stage": "conversion",
                "kind": "movie",
                "raw_path": "a/usm/intro.usm",
                "hash": "movie-hash",
                "size": raw.stat().st_size,
                "name": "intro.usm",
                "file_filter": "intro",
                "literal": True,
                "asset_content_profile": "all",
                "error": "UsmToolkit missing",
            }
            self._write_failed_queue(failed_path, [record])
            settings = RuntimeSettings(
                output_dir=str(root),
                enable_convert=False,
                convert_video=True,
                download_mode="redownload",
                max_convert_workers=1,
            )
            captured_jobs: list[tuple] = []

            with (
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch(
                    "src.dataminer._iter_worker_results",
                    side_effect=self._fake_worker_results(
                        captured_jobs,
                        {"converted": 1, "skipped": 0, "errors": [], "logs": []},
                    ),
                ),
                patch.object(Dataminer, "_run_pipeline") as download_pipeline,
            ):
                summary = Dataminer(version=123456, settings=settings).retry_failed()

            download_pipeline.assert_not_called()
            self.assertEqual(summary.converted, 1)
            self.assertEqual(summary.failed_converts, 0)
            self.assertEqual(len(captured_jobs), 1)
            job = captured_jobs[0]
            self.assertEqual(job[0], "movie")
            self.assertTrue(Path(job[1]).samefile(raw))
            self.assertTrue(job[3].enable_convert)
            self.assertTrue(job[3].convert_video)
            self.assertEqual(job[4], "intro")
            self.assertTrue(job[5])
            self.assertEqual(job[6], "all")
            self.assertFalse(failed_path.exists())

    def test_cdn_conversion_failure_remains_queued_after_conversion_retry_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "a" / "usm" / "intro.usm"
            raw.parent.mkdir(parents=True)
            raw.write_bytes(b"valid-raw-usm")
            failed_path = root / "failed_tasks.json"
            record = {
                "source": "cdn",
                "failure_stage": "conversion",
                "kind": "movie",
                "raw_path": "a/usm/intro.usm",
                "hash": "movie-hash",
                "size": raw.stat().st_size,
                "name": "intro.usm",
                "file_filter": "",
                "literal": False,
                "asset_content_profile": "all",
                "error": "old converter failure",
            }
            self._write_failed_queue(failed_path, [record])
            settings = RuntimeSettings(
                output_dir=str(root),
                enable_convert=True,
                convert_video=True,
                max_convert_workers=1,
            )
            captured_jobs: list[tuple] = []

            with (
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch(
                    "src.dataminer._iter_worker_results",
                    side_effect=self._fake_worker_results(
                        captured_jobs,
                        {
                            "converted": 0,
                            "skipped": 0,
                            "errors": ["UsmToolkit still unavailable"],
                            "logs": [],
                        },
                    ),
                ),
                patch.object(Dataminer, "_run_pipeline") as download_pipeline,
            ):
                summary = Dataminer(version=123456, settings=settings).retry_failed()

            download_pipeline.assert_not_called()
            self.assertEqual(summary.failed_converts, 1)
            remaining = json.loads(failed_path.read_text(encoding="utf-8"))
            self.assertEqual(len(remaining), 1)
            self.assertEqual(remaining[0]["failure_stage"], "conversion")
            self.assertIn("UsmToolkit still unavailable", remaining[0]["error"])

    def test_missing_cdn_conversion_source_falls_back_to_download_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            failed_path = root / "failed_tasks.json"
            record = {
                "source": "cdn",
                "failure_stage": "conversion",
                "kind": "movie",
                "raw_path": "a/usm/missing.usm",
                "hash": "movie-hash",
                "size": 50,
                "name": "missing.usm",
                "file_filter": "video-name",
                "literal": True,
                "asset_content_profile": "all",
                "error": "previous conversion failure",
            }
            self._write_failed_queue(failed_path, [record])
            settings = RuntimeSettings(
                output_dir=str(root),
                enable_convert=False,
                convert_video=True,
                download_mode="redownload",
            )

            with (
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch.object(
                    Dataminer,
                    "_run_pipeline",
                    return_value=DatamineSummary(downloaded=1, converted=1),
                ) as download_pipeline,
                patch("src.dataminer._iter_worker_results") as conversion_workers,
            ):
                Dataminer(version=123456, settings=settings).retry_failed()

            download_pipeline.assert_called_once()
            kwargs = download_pipeline.call_args.kwargs
            self.assertEqual(len(kwargs["movies"]), 1)
            self.assertEqual(kwargs["movies"][0]._path.as_posix(), "a/usm/missing.usm")
            self.assertTrue(kwargs["settings"].enable_convert)
            self.assertTrue(kwargs["settings"].convert_video)
            self.assertEqual(kwargs["file_filter"], "video-name")
            self.assertTrue(kwargs["literal"])
            conversion_workers.assert_not_called()

    def test_size_mismatched_conversion_source_uses_size_verifying_download_mode(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "a" / "usm" / "intro.usm"
            raw.parent.mkdir(parents=True)
            raw.write_bytes(b"stale-short-file")
            failed_path = root / "failed_tasks.json"
            record = {
                "source": "cdn",
                "failure_stage": "conversion",
                "kind": "movie",
                "raw_path": "a/usm/intro.usm",
                "hash": "movie-hash",
                "size": 100,
                "name": "intro.usm",
                "error": "previous conversion failure",
            }
            self._write_failed_queue(failed_path, [record])
            settings = RuntimeSettings(
                output_dir=str(root),
                enable_convert=False,
                convert_video=True,
                download_mode="skip_any",
            )

            with (
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch.object(
                    Dataminer,
                    "_run_pipeline",
                    return_value=DatamineSummary(downloaded=1, converted=1),
                ) as download_pipeline,
                patch("src.dataminer._iter_worker_results") as conversion_workers,
            ):
                Dataminer(version=123456, settings=settings).retry_failed()

            download_pipeline.assert_called_once()
            retry_settings = download_pipeline.call_args.kwargs["settings"]
            self.assertEqual(retry_settings.mode.value, "skip")
            self.assertEqual(len(download_pipeline.call_args.kwargs["movies"]), 1)
            conversion_workers.assert_not_called()

    def test_per_type_conversion_toggle_off_keeps_cdn_conversion_failure_pending(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "a" / "usm" / "intro.usm"
            raw.parent.mkdir(parents=True)
            raw.write_bytes(b"valid-raw-usm")
            failed_path = root / "failed_tasks.json"
            record = {
                "source": "cdn",
                "failure_stage": "conversion",
                "kind": "movie",
                "raw_path": "a/usm/intro.usm",
                "hash": "movie-hash",
                "size": raw.stat().st_size,
                "name": "intro.usm",
                "error": "old conversion failure",
            }
            self._write_failed_queue(failed_path, [record])
            settings = RuntimeSettings(
                output_dir=str(root),
                enable_convert=False,
                convert_video=False,
            )

            with (
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch("src.dataminer._iter_worker_results") as conversion_workers,
                patch.object(Dataminer, "_run_pipeline") as download_pipeline,
            ):
                Dataminer(version=123456, settings=settings).retry_failed()

            conversion_workers.assert_not_called()
            download_pipeline.assert_not_called()
            remaining = json.loads(failed_path.read_text(encoding="utf-8"))
            self.assertEqual(len(remaining), 1)
            self.assertEqual(remaining[0]["failure_stage"], "conversion")

    def test_paired_download_and_conversion_failures_are_not_converted_twice(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw = root / "a" / "usm" / "intro.usm"
            raw.parent.mkdir(parents=True)
            raw.write_bytes(b"valid-raw-usm")
            failed_path = root / "failed_tasks.json"
            base_record = {
                "source": "cdn",
                "kind": "movie",
                "raw_path": "a/usm/intro.usm",
                "hash": "movie-hash",
                "size": raw.stat().st_size,
                "name": "intro.usm",
                "file_filter": "",
                "literal": False,
                "asset_content_profile": "all",
            }
            self._write_failed_queue(
                failed_path,
                [
                    {**base_record, "failure_stage": "download", "error": "timeout"},
                    {**base_record, "failure_stage": "conversion", "error": "converter failure"},
                ],
            )
            settings = RuntimeSettings(
                output_dir=str(root),
                enable_convert=True,
                convert_video=True,
            )

            with (
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch.object(Dataminer, "_run_pipeline", return_value=DatamineSummary()) as download_pipeline,
                patch("src.dataminer._iter_worker_results") as conversion_workers,
            ):
                Dataminer(version=123456, settings=settings).retry_failed()

            download_pipeline.assert_called_once()
            conversion_workers.assert_not_called()



if __name__ == "__main__":
    unittest.main()
