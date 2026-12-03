from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.config import (
    DEFAULT_MAX_UNKNOWN_SIZE_MOVIE_BYTES,
    DEFAULT_MAX_UNKNOWN_SIZE_SOUND_BYTES,
    MAX_UNKNOWN_SIZE_MEDIA_DOWNLOAD_BYTES,
    RuntimeSettings,
)
from src.downloader import DownloadSizeLimitExceeded, RobustDownloader
from src.files.movie_file import MovieFile
from src.files.sound_file import SoundFile


class _LimitHTTPResponse:
    def __init__(
        self,
        chunks: list[bytes],
        *,
        headers: dict[str, str] | None = None,
        status_code: int = 200,
    ) -> None:
        self.chunks = chunks
        self.headers = headers or {}
        self.status_code = status_code
        self.iter_content_called = False

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"unexpected test HTTP status {self.status_code}")

    def iter_content(self, chunk_size: int = 64 * 1024):
        del chunk_size
        self.iter_content_called = True
        yield from self.chunks


class _RecordingDownloader:
    def __init__(self, settings: RuntimeSettings) -> None:
        self.settings = settings
        self.calls: list[dict[str, object]] = []

    def download(self, _url, _path, **kwargs):
        self.calls.append(kwargs)
        return "downloaded"


class UnknownSizeMediaDownloadLimitTests(unittest.TestCase):
    def test_unknown_size_sound_and_movie_entries_receive_separate_limits(self) -> None:
        settings = RuntimeSettings(
            max_unknown_size_sound_bytes=111_111,
            max_unknown_size_movie_bytes=222_222,
        )
        downloader = _RecordingDownloader(settings)
        with tempfile.TemporaryDirectory() as temp_dir:
            sound = SoundFile("voice.awb", "sound-pool-token", 0, base_dir=Path(temp_dir))
            movie = MovieFile("intro.usm", "movie-pool-token", 0, base_dir=Path(temp_dir))
            sound.download(downloader=downloader, quiet=True)
            movie.download(downloader=downloader, quiet=True)

        self.assertEqual(downloader.calls[0]["max_bytes"], 111_111)
        self.assertEqual(downloader.calls[1]["max_bytes"], 222_222)
        self.assertEqual(downloader.calls[0]["expected_size"], 0)
        self.assertEqual(downloader.calls[1]["expected_size"], 0)

    def test_positive_manifest_size_keeps_exact_size_contract_without_unknown_size_cap(self) -> None:
        downloader = _RecordingDownloader(
            RuntimeSettings(max_unknown_size_sound_bytes=111_111)
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            sound = SoundFile("voice.awb", "sound-pool-token", 4096, base_dir=Path(temp_dir))
            sound.download(downloader=downloader, quiet=True)

        with tempfile.TemporaryDirectory() as temp_dir:
            movie_downloader = _RecordingDownloader(
                RuntimeSettings(max_unknown_size_movie_bytes=222_222)
            )
            movie = MovieFile("intro.usm", "movie-pool-token", 8192, base_dir=Path(temp_dir))
            movie.download(downloader=movie_downloader, quiet=True)

        self.assertEqual(downloader.calls[0]["expected_size"], 4096)
        self.assertNotIn("max_bytes", downloader.calls[0])
        self.assertEqual(movie_downloader.calls[0]["expected_size"], 8192)
        self.assertNotIn("max_bytes", movie_downloader.calls[0])

    def test_content_length_above_unknown_size_media_limit_is_rejected_before_streaming(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "voice.awb"
            destination.write_bytes(b"previous valid local file")
            response = _LimitHTTPResponse(
                [b"body should not be read"],
                headers={"Content-Length": "1025"},
            )
            downloader = RobustDownloader(
                settings=RuntimeSettings(max_workers=1, max_retries=4)
            )
            try:
                with (
                    patch.object(downloader._session, "get", return_value=response) as get,
                    patch("src.downloader.time.sleep") as sleep,
                ):
                    with self.assertRaises(DownloadSizeLimitExceeded):
                        downloader.download(
                            "https://cdn.invalid/voice",
                            destination,
                            expected_size=0,
                            max_bytes=1024,
                        )

                get.assert_called_once()
                sleep.assert_not_called()
                self.assertFalse(response.iter_content_called)
                self.assertEqual(destination.read_bytes(), b"previous valid local file")
                self.assertEqual(list(Path(temp_dir).glob("kyouka-*.part")), [])
            finally:
                downloader.close()

    def test_chunked_unknown_size_media_is_capped_even_without_content_length(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "cutscene.usm"
            destination.write_bytes(b"previous movie")
            response = _LimitHTTPResponse([b"1234", b"5678", b"9abc"])
            downloader = RobustDownloader(
                settings=RuntimeSettings(max_workers=1, max_retries=4)
            )
            try:
                with (
                    patch.object(downloader._session, "get", return_value=response) as get,
                    patch("src.downloader.time.sleep") as sleep,
                ):
                    with self.assertRaises(DownloadSizeLimitExceeded):
                        downloader.download(
                            "https://cdn.invalid/movie",
                            destination,
                            expected_size=0,
                            max_bytes=8,
                        )

                get.assert_called_once()
                sleep.assert_not_called()
                self.assertTrue(response.iter_content_called)
                self.assertEqual(destination.read_bytes(), b"previous movie")
                self.assertEqual(list(Path(temp_dir).glob("kyouka-*.part")), [])
            finally:
                downloader.close()

    def test_runtime_settings_default_and_round_trip_media_limit_overrides(self) -> None:
        self.assertEqual(
            RuntimeSettings().max_unknown_size_sound_bytes,
            DEFAULT_MAX_UNKNOWN_SIZE_SOUND_BYTES,
        )
        self.assertEqual(
            RuntimeSettings().max_unknown_size_movie_bytes,
            DEFAULT_MAX_UNKNOWN_SIZE_MOVIE_BYTES,
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "kyouka_config.json"
            settings = RuntimeSettings(
                max_unknown_size_sound_bytes=64 * 1024 * 1024,
                max_unknown_size_movie_bytes=3 * 1024 * 1024 * 1024,
            )
            settings.save(path=path)
            loaded = RuntimeSettings.load(path=path)

        self.assertEqual(loaded.max_unknown_size_sound_bytes, 64 * 1024 * 1024)
        self.assertEqual(loaded.max_unknown_size_movie_bytes, 3 * 1024 * 1024 * 1024)

    def test_runtime_settings_sanitize_invalid_and_excessive_media_limits(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "kyouka_config.json"
            path.write_text(
                json.dumps(
                    {
                        "max_unknown_size_sound_bytes": -1,
                        "max_unknown_size_movie_bytes": MAX_UNKNOWN_SIZE_MEDIA_DOWNLOAD_BYTES * 20,
                    }
                ),
                encoding="utf-8",
            )
            loaded = RuntimeSettings.load(path=path)

        self.assertEqual(
            loaded.max_unknown_size_sound_bytes,
            DEFAULT_MAX_UNKNOWN_SIZE_SOUND_BYTES,
        )
        self.assertEqual(
            loaded.max_unknown_size_movie_bytes,
            MAX_UNKNOWN_SIZE_MEDIA_DOWNLOAD_BYTES,
        )


if __name__ == "__main__":
    unittest.main()
