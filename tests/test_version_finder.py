from __future__ import annotations

import threading
import time
import unittest
from unittest.mock import patch

from src.config import PricoHost
from src.version_finder import find_version


class _FakeSession:
    def __init__(self) -> None:
        self.headers: dict[str, str] = {}
        self.closed = False

    def close(self) -> None:
        self.closed = True


class VersionFinderSessionTests(unittest.TestCase):
    def test_parallel_probes_use_thread_local_sessions_and_close_them(self) -> None:
        created: list[_FakeSession] = []
        lock = threading.Lock()

        def make_session() -> _FakeSession:
            session = _FakeSession()
            with lock:
                created.append(session)
            return session

        def probe(session: _FakeSession, _url: str, _timeout: float) -> bool:
            time.sleep(0.02)
            return False

        with (
            patch("src.version_finder.requests.Session", side_effect=make_session),
            patch("src.version_finder._probe_url", side_effect=probe),
        ):
            result = find_version(
                PricoHost.JP,
                10070000,
                max_rounds=1,
                timeout=0.1,
            )

        self.assertEqual(result, 10070000)
        self.assertGreaterEqual(len(created), 2)
        self.assertTrue(all(session.closed for session in created))


if __name__ == "__main__":
    unittest.main()
