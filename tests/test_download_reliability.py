from __future__ import annotations

import threading
import time
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.asset_bundle import AssetBundle
from src.config import RuntimeSettings
from src.dataminer import DatamineCallbacks, Dataminer
from src.files.movie_file import MovieFile
from src.files.sound_file import SoundFile


class _FakeDownloader:
    def __init__(self, *_args, cancel_event=None, **_kwargs) -> None:
        self._cancel_event = cancel_event or threading.Event()

    @property
    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def close(self) -> None:
        return None


class DownloadParallelismTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
