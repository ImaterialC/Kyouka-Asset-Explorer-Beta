from __future__ import annotations

import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import requests

from src.config import RuntimeSettings
from src.downloader import DownloadIntegrityError, RobustDownloader


class RobustDownloaderSessionTests(unittest.TestCase):
    def test_concurrent_workers_receive_isolated_sessions_and_close_is_idempotent(self) -> None:
        downloader = RobustDownloader(settings=RuntimeSettings(max_workers=2))
        barrier = threading.Barrier(2)

        def acquire_worker_session() -> requests.Session:
            session = downloader._get_session()
            barrier.wait(timeout=5)
            return session

        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [
                    pool.submit(acquire_worker_session)
                    for _ in range(2)
                ]
                worker_sessions = [future.result(timeout=10) for future in futures]

            self.assertIsNot(worker_sessions[0], worker_sessions[1])
            self.assertIsNot(worker_sessions[0], downloader._session)
            self.assertIsNot(worker_sessions[1], downloader._session)
            all_sessions = (downloader._session, *worker_sessions)
            self.assertEqual(len({id(session) for session in all_sessions}), 3)

            with patch.object(requests.Session, "close", autospec=True) as close:
                downloader.close()
                self.assertEqual(close.call_count, 3)
                downloader.close()
                self.assertEqual(close.call_count, 3)

            with self.assertRaisesRegex(RuntimeError, "Downloader is closed"):
                downloader._get_session()
        finally:
            downloader.close()




class _FakeHTTPResponse:
    def __init__(self, payload: bytes = b"", status_code: int = 200) -> None:
        self.payload = payload
        self.status_code = status_code

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(
                f"HTTP {self.status_code}",
                response=SimpleNamespace(status_code=self.status_code),
            )

    def iter_content(self, chunk_size: int = 64 * 1024):
        del chunk_size
        if self.payload:
            yield self.payload


class RobustDownloaderIsolationAndRetryTests(unittest.TestCase):
    def test_part_paths_are_exclusive_and_unique_for_the_same_destination(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "same-destination.unity3d"
            first = RobustDownloader._create_part_path(destination)
            second = RobustDownloader._create_part_path(destination)
            try:
                self.assertNotEqual(first, second)
                self.assertEqual(first.parent, destination.parent)
                self.assertEqual(second.parent, destination.parent)
                self.assertTrue(first.is_file())
                self.assertTrue(second.is_file())
                self.assertTrue(first.name.startswith("kyouka-"))
                self.assertTrue(first.name.endswith(".part"))
                self.assertLess(len(first.name), len(destination.name) + 20)
            finally:
                first.unlink(missing_ok=True)
                second.unlink(missing_ok=True)

    def test_only_transient_http_client_statuses_are_retryable(self) -> None:
        for status_code in (408, 425, 429):
            with self.subTest(status_code=status_code):
                error = requests.HTTPError(
                    f"HTTP {status_code}",
                    response=SimpleNamespace(status_code=status_code),
                )
                self.assertTrue(RobustDownloader._is_retryable_error(error))

        for status_code in (400, 401, 403, 404, 405, 409, 410, 413, 422, 499):
            with self.subTest(status_code=status_code):
                error = requests.HTTPError(
                    f"HTTP {status_code}",
                    response=SimpleNamespace(status_code=status_code),
                )
                self.assertFalse(RobustDownloader._is_retryable_error(error))

        self.assertTrue(RobustDownloader._is_retryable_error(IOError("connection reset")))



    def test_manifest_integrity_mismatch_is_not_retried_and_preserves_destination(self) -> None:
        import hashlib

        expected = b"correct master data"
        incorrect = b"x" * len(expected)
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "masterdata_master_0003.cdb"
            previous = b"pre-existing verified destination"
            destination.write_bytes(previous)
            downloader = RobustDownloader(
                settings=RuntimeSettings(max_workers=1, max_retries=4)
            )
            try:
                with (
                    patch.object(
                        downloader._session,
                        "get",
                        return_value=_FakeHTTPResponse(payload=incorrect),
                    ) as get,
                    patch("src.downloader.time.sleep") as sleep,
                ):
                    with self.assertRaises(DownloadIntegrityError):
                        downloader.download(
                            "https://cdn.invalid/masterdata",
                            destination,
                            expected_size=len(expected),
                            expected_md5=hashlib.md5(
                                expected, usedforsecurity=False
                            ).hexdigest(),
                        )
                get.assert_called_once()
                sleep.assert_not_called()
                self.assertEqual(destination.read_bytes(), previous)
                self.assertEqual(list(Path(temp_dir).glob("kyouka-*.part")), [])
            finally:
                downloader.close()

    def test_permanent_http_404_is_not_retried(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "asset.unity3d"
            downloader = RobustDownloader(
                settings=RuntimeSettings(max_workers=1, max_retries=4)
            )
            try:
                with (
                    patch.object(
                        downloader._session,
                        "get",
                        return_value=_FakeHTTPResponse(status_code=404),
                    ) as get,
                    patch("src.downloader.time.sleep") as sleep,
                ):
                    with self.assertRaises(requests.HTTPError):
                        downloader.download(
                            "https://cdn.invalid/missing",
                            destination,
                        )

                get.assert_called_once()
                sleep.assert_not_called()
                self.assertFalse(destination.exists())
                self.assertEqual(list(Path(temp_dir).glob("kyouka-*.part")), [])
            finally:
                downloader.close()

    def test_http_429_is_retried_and_succeeds(self) -> None:
        payload = b"retried CDN response"
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "asset.unity3d"
            downloader = RobustDownloader(
                settings=RuntimeSettings(max_workers=1, max_retries=2)
            )
            try:
                with (
                    patch.object(
                        downloader._session,
                        "get",
                        side_effect=[
                            _FakeHTTPResponse(status_code=429),
                            _FakeHTTPResponse(payload=payload),
                        ],
                    ) as get,
                    patch("src.downloader.time.sleep") as sleep,
                ):
                    result = downloader.download(
                        "https://cdn.invalid/asset",
                        destination,
                        expected_size=len(payload),
                    )

                self.assertEqual(result, "downloaded")
                self.assertEqual(get.call_count, 2)
                sleep.assert_called()
                self.assertEqual(destination.read_bytes(), payload)
                self.assertEqual(list(Path(temp_dir).glob("kyouka-*.part")), [])
            finally:
                downloader.close()


if __name__ == "__main__":
    unittest.main()
