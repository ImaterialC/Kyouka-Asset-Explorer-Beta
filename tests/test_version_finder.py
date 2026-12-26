from __future__ import annotations

import json
import multiprocessing
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from src import version_finder as vf
from src.config import PricoHost
from src.version_finder import (
    VersionDetectionCancelled,
    find_version,
    find_version_fallback,
    get_cached_version,
    get_latest_version,
)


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
                '{"prd-priconne-redive.akamaized.net": 10070000.9}',
                '{"prd-priconne-redive.akamaized.net": true}',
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

    def test_integer_and_digit_string_cache_values_remain_supported(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_path = Path(temp_dir) / "versions.json"
            cache_path.write_text(
                json.dumps({
                    "prd-priconne-redive.akamaized.net": 10070000,
                    "legacy-host": "10080000",
                }),
                encoding="utf-8",
            )
            with patch(
                "src.version_finder.runtime_state_path",
                return_value=cache_path,
            ):
                self.assertEqual(get_cached_version(PricoHost.JP), 10070000)

    def test_parallel_probes_use_thread_local_sessions_and_close_them(self) -> None:
        created: list[_FakeSession] = []
        lock = threading.Lock()

        def make_session() -> _FakeSession:
            session = _FakeSession()
            with lock:
                created.append(session)
            return session

        def probe(
            session: _FakeSession,
            _url: str,
            _timeout: float,
            cancel_event: threading.Event | None = None,
        ) -> bool:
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

class VersionFinderCancellationTests(unittest.TestCase):
    def test_pre_cancelled_detection_does_not_start_network_requests(self) -> None:
        cancel_event = threading.Event()
        cancel_event.set()
        with (
            patch("src.version_finder.find_version_fallback") as fallback,
            patch("src.version_finder.find_version") as probe,
        ):
            with self.assertRaises(VersionDetectionCancelled):
                get_latest_version(
                    PricoHost.JP,
                    cancel_event=cancel_event,
                    on_log=lambda *_args: None,
                )
        fallback.assert_not_called()
        probe.assert_not_called()

    def test_fallback_checks_cancellation_after_http_response(self) -> None:
        cancel_event = threading.Event()

        class FakeResponse:
            status_code = 200

            def raise_for_status(self) -> None:
                pass

        class FakeSession:
            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                pass

            def get(self, *_args, **_kwargs):
                cancel_event.set()
                return FakeResponse()

        with patch("src.version_finder.requests.Session", return_value=FakeSession()):
            with self.assertRaises(VersionDetectionCancelled):
                find_version_fallback(PricoHost.JP, cancel_event=cancel_event)

    def test_cancelled_probe_batch_cancels_queued_probes_and_closes_sessions(self) -> None:
        cancel_event = threading.Event()
        created: list[_FakeSession] = []
        lock = threading.Lock()

        def make_session() -> _FakeSession:
            session = _FakeSession()
            with lock:
                created.append(session)
            return session

        def probe(
            session: _FakeSession,
            _url: str,
            _timeout: float,
            cancel_event: threading.Event | None = None,
        ) -> bool:
            assert cancel_event is not None
            cancel_event.set()
            time.sleep(0.01)
            return False

        with (
            patch("src.version_finder.requests.Session", side_effect=make_session),
            patch("src.version_finder._probe_url", side_effect=probe),
        ):
            with self.assertRaises(VersionDetectionCancelled):
                find_version(
                    PricoHost.JP,
                    10070000,
                    max_rounds=1,
                    timeout=0.1,
                    cancel_event=cancel_event,
                )

        self.assertTrue(created)
        self.assertTrue(all(session.closed for session in created))



def _publish_series(path, host, versions):
    with patch.object(vf, "runtime_state_path", return_value=path):
        for version in versions:
            result = vf._VersionResult(host, vf._issue_sequence(host), version, "endpoint")
            if "failed" in vf._publish_version(result).diagnostic:
                raise RuntimeError("cache publication failed")


class EvidenceTests(unittest.TestCase):
    def assert_cache_files(self):
        self.assertFalse(list(self.path.parent.glob("*.tmp")))
        self.assertEqual({p.name for p in self.path.parent.iterdir()},
                         {self.path.name, f".{self.path.name}.lock"})

    def test_spawned_publishers_merge_hosts_and_keep_highest_version(self):
        with multiprocessing.get_context("spawn").Pool(2, maxtasksperchild=1) as pool:
            pool.starmap_async(_publish_series, [
                (self.path, PricoHost.JP, [101, 301, 201]),
                (self.path, PricoHost.EN, [102, 202, 302]),
            ]).get(timeout=30)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")),
                         {PricoHost.JP.value: 301, PricoHost.EN.value: 302})
        self.assert_cache_files()


    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "versions.json"
        self.enterContext(patch.object(vf, "runtime_state_path", return_value=self.path))
        self.enterContext(patch.dict(vf._published, clear=True))
        self.host = PricoHost.JP

    def discover(self, cache, endpoint, scan):
        self.path.write_text(json.dumps({self.host.value: cache}), encoding="utf-8")
        with (
            patch.object(vf, "find_version_fallback", return_value=endpoint,
                         side_effect=endpoint if isinstance(endpoint, Exception) else None),
            patch.object(vf, "find_version", return_value=scan,
                         side_effect=scan if isinstance(scan, Exception) else None),
        ):
            return vf._discover_version(self.host, cancel_event=None)

    def test_endpoint_requires_exact_positive_integer(self):
        session = self.enterContext(patch.object(vf.requests, "Session"))
        response = session.return_value.__enter__.return_value.get.return_value
        for value in [True, False, None, 1.1, 0, -1, "", "-1", " 100", "1e3", "１２", [], {}]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                response.json.return_value = {"TruthVersion": value}
                find_version_fallback(self.host)
        for value in ["100", 100]:
            response.json.return_value = {"TruthVersion": value}
            self.assertEqual(find_version_fallback(self.host), 100)

    def test_evidence_belongs_to_selected_number(self):
        for cache, endpoint, scan, number, source in [
            (200, 100, 200, 200, "cache"),
            (200, 100, OSError(), 200, "cache"),
            (200, OSError(), 200, 200, "cache"),
            (200, 200, 200, 200, "endpoint"),
            (200, 300, OSError(), 300, "endpoint"),
            (200, 100, 310, 310, "manifest"),
            (None, 100, 100, 100, "endpoint"),
            (None, OSError(), 10068510, 10068510, "builtin"),
        ]:
            with self.subTest(cache=cache, endpoint=endpoint, scan=scan):
                result = self.discover(cache, endpoint, scan)
                self.assertEqual((result.version, result.source), (number, source))
                self.assertEqual(get_cached_version(self.host), cache)
                vf._publish_version(result)
                self.assertEqual(get_cached_version(self.host), number if result.confirmed else cache)

    def test_public_writer_supersedes_older_ticket_and_merges_hosts(self):
        old = self.discover(100, 310, 310)
        with (
            patch.object(vf, "find_version_fallback", return_value=200),
            patch.object(vf, "find_version", return_value=200),
        ):
            self.assertEqual(get_latest_version(self.host, on_log=lambda *_: None), 200)
        other = PricoHost.EN
        vf._publish_version(vf._VersionResult(other, vf._issue_sequence(other), 101, "manifest"))
        stale = vf._publish_version(old)
        self.assertEqual((stale.version, stale.source), (200, "cache"))
        self.assertEqual(get_cached_version(self.host), 200)
        lower = vf._VersionResult(self.host, vf._issue_sequence(self.host), 110, "endpoint")
        actual = vf._publish_version(lower)
        self.assertEqual((actual.version, actual.source), (200, "cache"))
        self.assertEqual(get_cached_version(other), 101)

    def test_cancellation_after_staging_retains_original(self):
        result = self.discover(100, 200, 200)
        cancel = threading.Event()
        write = Path.write_text

        def stage(path, *args, **kwargs):
            self.assertTrue(path.name.startswith(".versions.json."))
            self.assertEqual(path.suffix, ".tmp")
            write(path, *args, **kwargs)
            cancel.set()

        with patch.object(Path, "write_text", stage), self.assertRaises(VersionDetectionCancelled):
            vf._publish_version(result, cancel)
        self.assertEqual(get_cached_version(self.host), 100)
        self.assert_cache_files()

    def test_replace_failure_preserves_previous_cache(self):
        result = self.discover(100, 200, 200)
        with patch.object(Path, "replace", side_effect=OSError("locked")):
            accepted = vf._publish_version(result)
        self.assertTrue(accepted.confirmed)
        self.assertIn("failed", accepted.diagnostic)
        self.assertEqual(get_cached_version(self.host), 100)
        self.assert_cache_files()

    def test_serial_scan_uses_one_session_and_never_an_executor(self):
        with (
            patch.object(vf, "ThreadPoolExecutor", side_effect=AssertionError),
            patch.object(vf.requests, "Session") as session,
            patch.object(vf, "_probe_url", side_effect=[True] + [False] * 59) as probe,
        ):
            self.assertEqual(vf._serial_scan(self.host, 100, None), 110)
            self.assertEqual(probe.call_count, 60)
            session.assert_called_once()
            session.return_value.__exit__.assert_called_once()

    def test_parallel_scan_reserves_automatic_slot(self):
        with (
            vf._AUTOMATIC_SLOT,
            patch.object(vf, "ThreadPoolExecutor", wraps=vf.ThreadPoolExecutor) as executor,
            patch.object(vf, "_probe_url", return_value=False),
        ):
            self.assertEqual(find_version(self.host, 100), 100)
            executor.assert_called_once_with(max_workers=9)

    def test_shared_budget_rejects_automatic_when_10_foreground_probes_active_and_holds_until_exit(self):
        # Order 1: foreground occupies 10 physical slots -> automatic reservation fails
        # even after foreground cancel_event is set until outstanding probes actually exit.
        probe_lock = threading.Lock()
        in_flight = 0
        max_in_flight = 0
        all_ten_active = threading.Event()
        release_probes = threading.Event()
        fg_cancel = threading.Event()
        fg_errors: list[BaseException] = []

        def blocking_probe(_session, _url, _timeout=8.0, cancel_event=None):
            nonlocal in_flight, max_in_flight
            with probe_lock:
                in_flight += 1
                max_in_flight = max(max_in_flight, in_flight)
                if in_flight == 10:
                    all_ten_active.set()
            try:
                release_probes.wait(5)
                return False
            finally:
                with probe_lock:
                    in_flight -= 1

        def run_foreground():
            try:
                find_version(self.host, 100, max_rounds=1, cancel_event=fg_cancel)
            except BaseException as exc:
                fg_errors.append(exc)

        fg_thread = threading.Thread(target=run_foreground, daemon=True)
        with patch.object(vf, "_probe_url", side_effect=blocking_probe):
            fg_thread.start()
            self.addCleanup(release_probes.set)
            self.addCleanup(fg_thread.join, 2)
            self.assertTrue(all_ten_active.wait(2))
            self.assertEqual(max_in_flight, 10)

            # While 10 foreground workers are physically active, automatic cannot reserve.
            self.assertFalse(vf._AUTOMATIC_SLOT.acquire(blocking=False))
            self.assertFalse(vf._AUTOMATIC_SLOT.locked())
            with self.assertRaisesRegex(RuntimeError, "Another TruthVersion check"):
                vf._discover_version(self.host, cancel_event=None, automatic=True)

            # Cancelling foreground must NOT release slots early before requests exit.
            fg_cancel.set()
            self.assertFalse(vf._AUTOMATIC_SLOT.acquire(blocking=False))

            # Release outstanding probes -> slots free -> automatic reservation succeeds.
            release_probes.set()
            fg_thread.join(2)

        self.assertEqual(len(fg_errors), 1)
        self.assertIsInstance(fg_errors[0], VersionDetectionCancelled)
        self.assertEqual(max_in_flight, 10)
        self.assertTrue(vf._AUTOMATIC_SLOT.acquire(blocking=False))
        vf._AUTOMATIC_SLOT.release()

    def test_shared_budget_both_orders_db_updater_and_cancellation_isolation(self):
        from src.config import MASTER_DB_SOURCE_OFFICIAL_CDB
        from src.db_updater import DatabaseUpdateCancelledError, DatabaseUpdater

        probe_lock = threading.Lock()
        in_flight = 0
        max_in_flight = 0
        all_ten_active = threading.Event()
        release_fg = threading.Event()

        def tracked_probe(_session, _url, _timeout=8.0, cancel_event=None):
            nonlocal in_flight, max_in_flight
            with probe_lock:
                in_flight += 1
                max_in_flight = max(max_in_flight, in_flight)
                if in_flight == 10:
                    all_ten_active.set()
            try:
                release_fg.wait(5)
                return False
            finally:
                with probe_lock:
                    in_flight -= 1

        # Order A: DB updater (via get_latest_version) occupies 10 workers; a second
        # DB updater / foreground caller is gated and cancels cleanly in isolation.
        db_path = Path(self.path).parent / "master_cdb_derived.db"
        updater1 = DatabaseUpdater(db_path, provider=MASTER_DB_SOURCE_OFFICIAL_CDB)
        updater2 = DatabaseUpdater(db_path, provider=MASTER_DB_SOURCE_OFFICIAL_CDB)
        c1 = threading.Event()
        c2 = threading.Event()
        err1: list[BaseException] = []
        err2: list[BaseException] = []

        def run_db1():
            try:
                updater1._resolve_official_cdb_target(cancel_event=c1)
            except BaseException as exc:
                err1.append(exc)

        def run_db2():
            try:
                updater2._resolve_official_cdb_target(cancel_event=c2)
            except BaseException as exc:
                err2.append(exc)

        with (
            patch.object(vf, "find_version_fallback", return_value=100),
            patch.object(vf, "_probe_url", side_effect=tracked_probe),
        ):
            t1 = threading.Thread(target=run_db1, daemon=True)
            t1.start()
            self.addCleanup(release_fg.set)
            self.addCleanup(t1.join, 2)
            self.assertTrue(all_ten_active.wait(2))
            self.assertFalse(vf._AUTOMATIC_SLOT.acquire(blocking=False))

            # Second DB updater caller blocks on shared budget without adding an 11th probe,
            # and exits immediately on its own cancel_event without cancelling updater1.
            t2 = threading.Thread(target=run_db2, daemon=True)
            t2.start()
            self.addCleanup(t2.join, 2)
            time.sleep(0.08)
            self.assertEqual(max_in_flight, 10)
            c2.set()
            t2.join(1.5)
            self.assertFalse(t2.is_alive())
            self.assertFalse(c1.is_set())
            self.assertEqual(len(err2), 1)
            self.assertIsInstance(err2[0], DatabaseUpdateCancelledError)

            release_fg.set()
            t1.join(2)

        self.assertEqual(max_in_flight, 10)

        # Order B: Automatic reserves 1 slot first -> DB updater runs with at most 9 workers (total <= 10).
        in_flight = 0
        max_in_flight = 0
        auto_entered = threading.Event()
        auto_release = threading.Event()

        def auto_probe(_session, _url, _timeout=8.0, cancel_event=None):
            nonlocal in_flight, max_in_flight
            with probe_lock:
                in_flight += 1
                max_in_flight = max(max_in_flight, in_flight)
            auto_entered.set()
            auto_release.wait(5)
            with probe_lock:
                in_flight -= 1
            return False

        def fg_probe(_session, _url, _timeout=8.0, cancel_event=None):
            nonlocal in_flight, max_in_flight
            with probe_lock:
                in_flight += 1
                max_in_flight = max(max_in_flight, in_flight)
            time.sleep(0.01)
            with probe_lock:
                in_flight -= 1
            return False

        self.assertTrue(vf._AUTOMATIC_SLOT.acquire(blocking=False))
        auto_err: list[BaseException] = []

        def run_auto():
            try:
                with vf._automatic_probe_context():
                    vf._serial_scan(self.host, 100, None)
            except BaseException as exc:
                auto_err.append(exc)
            finally:
                vf._AUTOMATIC_SLOT.release()

        auto_thread = threading.Thread(target=run_auto, daemon=True)
        with patch.object(vf, "_probe_url", side_effect=auto_probe):
            auto_thread.start()
            self.addCleanup(auto_release.set)
            self.addCleanup(auto_thread.join, 2)
            self.assertTrue(auto_entered.wait(2))
            with (
                patch.object(vf, "find_version_fallback", return_value=100),
                patch.object(vf, "_probe_url", side_effect=fg_probe),
            ):
                self.assertEqual(get_latest_version(self.host, on_log=lambda *_: None), 100)
            self.assertLessEqual(max_in_flight, 10)
            auto_release.set()
            auto_thread.join(2)
        self.assertEqual(auto_err, [])

if __name__ == "__main__":
    unittest.main()
