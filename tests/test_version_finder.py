from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from src.config import PricoHost
from src.version_finder import find_version, get_cached_version, get_latest_version


class _FakeSession:
    def __init__(self) -> None:
        self.headers: dict[str, str] = {}
        self.closed = False

    def close(self) -> None:
        self.closed = True


class VersionFinderSessionTests(unittest.TestCase):
    def test_unverified_builtin_default_is_not_cached_when_network_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_path = Path(temp_dir) / "versions.json"
            with (
                patch("src.version_finder.runtime_state_path", return_value=cache_path),
                patch("src.version_finder.find_version_fallback", side_effect=RuntimeError("offline")),
                patch("src.version_finder.find_version", return_value=10068510),
            ):
                version = get_latest_version(
                    PricoHost.JP,
                    on_log=lambda *_args: None,
                )

            self.assertEqual(version, 10068510)
            self.assertFalse(cache_path.exists())

    def test_malformed_version_cache_roots_and_values_are_ignored_safely(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_path = Path(temp_dir) / "versions.json"
            malformed_payloads = (
                "null",
                "[]",
                '{"prd-priconne-redive.akamaized.net": null}',
                '{"prd-priconne-redive.akamaized.net": "not-a-version"}',
            )
            for payload in malformed_payloads:
                with self.subTest(payload=payload):
                    cache_path.write_text(payload, encoding="utf-8")
                    with patch(
                        "src.version_finder.runtime_state_path",
                        return_value=cache_path,
                    ):
                        self.assertIsNone(get_cached_version(PricoHost.JP))
                        with (
                            patch("src.version_finder.find_version_fallback", return_value=10070000),
                            patch("src.version_finder.find_version", return_value=10070000),
                        ):
                            version = get_latest_version(
                                PricoHost.JP,
                                on_log=lambda *_args: None,
                            )
                    self.assertEqual(version, 10070000)
                    saved = json.loads(cache_path.read_text(encoding="utf-8"))
                    self.assertEqual(saved[PricoHost.JP.value], 10070000)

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
