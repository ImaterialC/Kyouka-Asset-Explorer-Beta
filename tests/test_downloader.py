from __future__ import annotations

import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import requests

from src.config import RuntimeSettings
from src.downloader import RobustDownloader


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


if __name__ == "__main__":
    unittest.main()
