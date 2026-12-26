from __future__ import annotations

import hashlib
import json
import multiprocessing
import os
import socket
import sqlite3
import threading
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request
from unittest.mock import Mock, patch

@contextmanager
def _sqlite_connection(path: Path):
    """Commit test fixture writes and always release the file handle (Windows-safe)."""
    connection = sqlite3.connect(path)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


from src.config import RuntimeSettings
from src.db_updater import (
    _HTTPSOnlyRedirectHandler,
    _PinnedHTTPSHandler,
    _resolve_public_addresses,
    _master_db_update_lock,
    DatabaseUpdateCancelledError,
    DatabaseUpdateError,
    DatabaseUpdater,
    RemoteDatabaseInfo,
    bundled_database_candidates,
    parse_remote_database_info,
)


def create_full_master_db(path: Path) -> None:
    """Create a compact SQLite fixture with all core metadata and Spine tables."""
    with _sqlite_connection(path) as conn:
        conn.execute(
            "CREATE TABLE unit_data "
            "(unit_id INTEGER, prefab_id TEXT, prefab_id_battle TEXT, motion_type TEXT)"
        )
        conn.execute(
            "CREATE TABLE unit_enemy_data "
            "(unit_id INTEGER, unit_name TEXT, prefab_id TEXT, motion_type TEXT, comment TEXT)"
        )
        conn.execute(
            "CREATE TABLE unit_comments "
            "(id INTEGER, unit_id INTEGER, description TEXT)"
        )
        conn.execute(
            "CREATE TABLE unit_skill_data "
            "(unit_id INTEGER, union_burst INTEGER, main_skill_1 INTEGER)"
        )
        conn.execute(
            "CREATE TABLE skill_data "
            "(skill_id INTEGER, name TEXT, description TEXT, action_1 INTEGER)"
        )
        conn.execute(
            "CREATE TABLE skill_action "
            "(action_id INTEGER, action_type INTEGER, description TEXT, level_up_disp TEXT)"
        )
        conn.execute(
            "CREATE TABLE room_unit_comments "
            "(voice_id INTEGER, time INTEGER, trigger INTEGER, unit_id INTEGER, "
            "description TEXT, PRIMARY KEY (voice_id, time, trigger, unit_id))"
        )
        for table_name in (
            "story_detail",
            "event_story_detail",
            "seven_story_data",
            "dear_story_detail",
            "tower_story_detail",
        ):
            conn.execute(
                f'CREATE TABLE "{table_name}" (story_id INTEGER, title TEXT, sub_title TEXT)'
            )
        conn.execute(
            "CREATE TABLE caravan_navi_comment (comment_id INTEGER, description TEXT)"
        )
        conn.execute(
            "CREATE TABLE event_navi_comment (comment_id INTEGER, description TEXT)"
        )
        conn.execute(
            "CREATE TABLE seven_navi_comment (comment_id INTEGER, description TEXT)"
        )
        for index in range(48):
            conn.execute(f"CREATE TABLE sample_table_{index:02d} (id INTEGER)")
        conn.execute(
            "INSERT INTO unit_comments VALUES (1, 100101, 'Homescreen sample dialogue')"
        )
        conn.execute(
            "INSERT INTO unit_enemy_data VALUES "
            "(200100, 'Sample monster', '200100', '0', '[Physical] A sample monster description')"
        )
        conn.execute(
            "INSERT INTO story_detail VALUES "
            "(1058001, 'Character story title', 'Episode 1')"
        )
        conn.execute(
            "INSERT INTO seven_story_data VALUES "
            "(5203052, 'Seven event story title', 'Opening')"
        )
        conn.commit()


def _master_db_download_process(
    db_path: str,
    source_path: str,
    version: str,
    start_event,
    active_count,
    maximum_active,
    results,
) -> None:
    """Perform a real updater transaction in a spawned process with a fake HTTPS body."""
    try:
        start_event.wait(15)
        database_bytes = Path(source_path).read_bytes()
        remote_url = "https://db.example.invalid/master.db"
        filename = f"PriconneMasterDatabase_{version}.db"
        headers = {
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(database_bytes)),
            "ETag": f'"{version}"',
        }

        class ActiveResponse:
            def __init__(self) -> None:
                self.headers = headers
                self.offset = 0

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                with active_count.get_lock():
                    active_count.value -= 1
                return None

            def read(self, size: int = -1) -> bytes:
                time.sleep(0.15)
                if size < 0:
                    size = len(database_bytes) - self.offset
                chunk = database_bytes[self.offset:self.offset + size]
                self.offset += len(chunk)
                return chunk

        def fake_open(_request, timeout=30):
            with active_count.get_lock():
                active_count.value += 1
                maximum_active.value = max(maximum_active.value, active_count.value)
            return ActiveResponse()

        updater = DatabaseUpdater(
            Path(db_path),
            remote_url=remote_url,
            source_name=f"test-provider-{version}",
        )
        remote = RemoteDatabaseInfo(
            url=remote_url,
            filename=filename,
            version=version,
            size_bytes=len(database_bytes),
            etag=f'"{version}"',
        )
        with patch("src.db_updater._open_https_url", side_effect=fake_open):
            updater.download_and_install(remote=remote)
        results.put(None)
    except BaseException as exc:
        results.put(repr(exc))
        raise


def _master_db_lock_process(
    db_path: str,
    start_event,
    active_count,
    maximum_active,
    results,
) -> None:
    """Process target used to verify cross-process updater serialization."""
    try:
        start_event.wait(10)
        with _master_db_update_lock(Path(db_path)):
            with active_count.get_lock():
                active_count.value += 1
                maximum_active.value = max(maximum_active.value, active_count.value)
            time.sleep(0.15)
            with active_count.get_lock():
                active_count.value -= 1
        results.put(None)
    except BaseException as exc:
        results.put(repr(exc))
        raise


class FakeResponse:
    def __init__(self, headers: dict[str, str], body: bytes = b"") -> None:
        self.headers = headers
        self._body = body
        self._offset = 0

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_args) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        if size < 0:
            chunk = self._body[self._offset :]
            self._offset = len(self._body)
            return chunk
        chunk = self._body[self._offset : self._offset + size]
        self._offset += len(chunk)
        return chunk


class CancelAfterFirstReadResponse(FakeResponse):
    def __init__(self, headers: dict[str, str], body: bytes, event: threading.Event) -> None:
        super().__init__(headers, body)
        self.event = event

    def read(self, size: int = -1) -> bytes:
        chunk = super().read(size)
        if chunk:
            self.event.set()
        return chunk


class DatabaseUpdaterTests(unittest.TestCase):
    def test_database_updater_rejects_direct_http_and_embedded_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            for url in (
                "http://db.example.invalid/master.db",
                "https://user:secret@db.example.invalid/master.db",
                "https://db.example.invalid:bad/master.db",
                "https://db.example.invalid:70000/master.db",
            ):
                with self.subTest(url=url):
                    with self.assertRaises(DatabaseUpdateError):
                        DatabaseUpdater(Path(temp_dir) / "master.db", remote_url=url)

    def test_master_db_redirect_handler_rejects_http_downgrade(self) -> None:
        handler = _HTTPSOnlyRedirectHandler()
        request = Request("https://provider.example.invalid/master.db")
        with self.assertRaisesRegex(DatabaseUpdateError, "HTTPS"):
            handler.redirect_request(
                request,
                None,
                302,
                "Found",
                {},
                "http://insecure.example.invalid/master.db",
            )

    def test_master_db_redirect_handler_allows_cross_host_https_redirect(self) -> None:
        handler = _HTTPSOnlyRedirectHandler()
        request = Request("https://provider.example.invalid/master.db")
        redirected = handler.redirect_request(
            request,
            None,
            302,
            "Found",
            {},
            "https://cdn.example.invalid/signed/master.db",
        )
        self.assertIsNotNone(redirected)
        self.assertEqual(redirected.full_url, "https://cdn.example.invalid/signed/master.db")

    def test_master_db_dns_rejects_private_loopback_and_mixed_answers(self) -> None:
        private_result = (
            socket.AF_INET,
            socket.SOCK_STREAM,
            socket.IPPROTO_TCP,
            "",
            ("127.0.0.1", 443),
        )
        public_result = (
            socket.AF_INET,
            socket.SOCK_STREAM,
            socket.IPPROTO_TCP,
            "",
            ("93.184.216.34", 443),
        )
        with patch("src.db_updater.socket.getaddrinfo", return_value=[private_result]):
            with self.assertRaisesRegex(DatabaseUpdateError, "non-public"):
                _resolve_public_addresses("db.example.invalid", 443)
        with patch(
            "src.db_updater.socket.getaddrinfo",
            return_value=[public_result, private_result],
        ):
            with self.assertRaisesRegex(DatabaseUpdateError, "non-public"):
                _resolve_public_addresses("db.example.invalid", 443)

        nat64_result = (
            socket.AF_INET6,
            socket.SOCK_STREAM,
            socket.IPPROTO_TCP,
            "",
            ("64:ff9b::7f00:1", 443, 0, 0),
        )
        with patch("src.db_updater.socket.getaddrinfo", return_value=[nat64_result]):
            with self.assertRaisesRegex(DatabaseUpdateError, "translated IPv6"):
                _resolve_public_addresses("db.example.invalid", 443)

        six_to_four_result = (
            socket.AF_INET6,
            socket.SOCK_STREAM,
            socket.IPPROTO_TCP,
            "",
            ("2002:7f00:1::", 443, 0, 0),
        )
        with patch("src.db_updater.socket.getaddrinfo", return_value=[six_to_four_result]):
            with self.assertRaisesRegex(DatabaseUpdateError, "translated IPv6"):
                _resolve_public_addresses("db.example.invalid", 443)

    def test_pinned_https_handler_rejects_private_destination_before_connect(self) -> None:
        handler = _PinnedHTTPSHandler()
        with patch.object(handler, "do_open") as do_open:
            with self.assertRaisesRegex(DatabaseUpdateError, "non-public"):
                handler.https_open(Request("https://127.0.0.1/master.db"))
        do_open.assert_not_called()

    def test_pinned_https_handler_rejects_mixed_public_and_private_dns_before_connect(self) -> None:
        handler = _PinnedHTTPSHandler()
        public_result = (
            socket.AF_INET,
            socket.SOCK_STREAM,
            socket.IPPROTO_TCP,
            "",
            ("93.184.216.34", 443),
        )
        private_result = (
            socket.AF_INET,
            socket.SOCK_STREAM,
            socket.IPPROTO_TCP,
            "",
            ("10.0.0.5", 443),
        )
        with (
            patch("src.db_updater.socket.getaddrinfo", return_value=[public_result, private_result]),
            patch.object(handler, "do_open") as do_open,
        ):
            with self.assertRaisesRegex(DatabaseUpdateError, "non-public"):
                handler.https_open(Request("https://db.example.invalid/master.db"))
        do_open.assert_not_called()

    def test_master_db_dns_pins_validated_ip_and_keeps_tls_hostname(self) -> None:
        handler = _PinnedHTTPSHandler()
        fake_socket = Mock()
        wrapped_socket = Mock()
        captured: dict[str, object] = {}

        public_result = (
            socket.AF_INET,
            socket.SOCK_STREAM,
            socket.IPPROTO_TCP,
            "",
            ("93.184.216.34", 443),
        )

        def capture_open(connection_class, request, **kwargs):
            captured["connection_class"] = connection_class
            return "opened"

        with (
            patch("src.db_updater.socket.getaddrinfo", return_value=[public_result]),
            patch.object(handler, "do_open", side_effect=capture_open),
        ):
            self.assertEqual(
                handler.https_open(Request("https://db.example.invalid/master.db")),
                "opened",
            )

        class FakeTLSContext:
            check_hostname = True

            def wrap_socket(self, sock, *, server_hostname):
                captured["server_hostname"] = server_hostname
                return wrapped_socket

        connection_class = captured["connection_class"]
        connection = connection_class("db.example.invalid", timeout=7)
        connection._context = FakeTLSContext()
        with patch(
            "src.db_updater.socket.create_connection",
            return_value=fake_socket,
        ) as create_connection:
            connection.connect()

        create_connection.assert_called_once_with(
            ("93.184.216.34", 443),
            7,
            None,
        )
        self.assertEqual(captured["server_hostname"], "db.example.invalid")
        self.assertIs(connection.sock, wrapped_socket)

    def test_master_db_secure_opener_rejects_configured_proxies(self) -> None:
        from src.db_updater import _open_https_url

        with patch(
            "src.db_updater.getproxies",
            return_value={"https": "http://proxy.example.invalid:8080"},
        ):
            with self.assertRaisesRegex(DatabaseUpdateError, "proxies are not supported"):
                _open_https_url(Request("https://93.184.216.34/master.db"), timeout=5)

    def test_download_rejects_an_insecure_remote_info_url(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            updater = DatabaseUpdater(Path(temp_dir) / "master.db")
            remote = RemoteDatabaseInfo(
                url="http://127.0.0.1/master.db",
                filename="master.db",
                size_bytes=0,
            )
            with self.assertRaisesRegex(DatabaseUpdateError, "HTTPS"):
                updater.download_and_install(remote=remote)

    def test_database_updater_uses_official_cdb_as_the_default_provider(self) -> None:
        updater = DatabaseUpdater.for_settings(RuntimeSettings())
        self.assertEqual(updater.provider, "official_cdb")
        self.assertEqual(updater.source_name, "Official Direct CDN (0003.cdb)")
        self.assertEqual(updater.db_path.name, "master_cdb_derived.db")

    def test_database_updater_supports_explicit_roboninon_provider(self) -> None:
        updater = DatabaseUpdater.for_settings(
            RuntimeSettings(master_db_source="robo_ninon")
        )
        self.assertEqual(updater.provider, "robo_ninon")
        self.assertEqual(updater.source_name, "Third-Party Mirror")
        self.assertEqual(updater.remote_url, "https://roboninon.win/db/download")
        self.assertEqual(updater.db_path.name, "master.db")

    def test_database_updater_accepts_a_custom_https_provider(self) -> None:
        settings = RuntimeSettings(
            master_db_source="custom",
            master_db_custom_url="https://db.example.invalid/releases/master.db",
        )
        updater = DatabaseUpdater.for_settings(settings)
        self.assertEqual(updater.source_name, "Custom source")
        self.assertEqual(
            updater.remote_url,
            "https://db.example.invalid/releases/master.db",
        )

    def test_custom_master_db_provider_requires_an_https_url(self) -> None:
        for url in ("", "http://db.example.invalid/master.db", "file:///master.db"):
            with self.subTest(url=url):
                settings = RuntimeSettings(
                    master_db_source="custom",
                    master_db_custom_url=url,
                )
                with self.assertRaises(DatabaseUpdateError):
                    DatabaseUpdater.for_settings(settings)

    def test_changing_master_db_provider_marks_a_valid_local_copy_outdated(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "master.db"
            create_full_master_db(db_path)
            updater = DatabaseUpdater(
                db_path,
                remote_url="https://db.example.invalid/master.db",
                source_name="Custom source",
            )
            updater.meta_path.write_text(
                json.dumps({
                    "source": "Robo Ninon",
                    "source_url": "https://roboninon.win/db/download",
                    "version": "10071800",
                }),
                encoding="utf-8",
            )
            remote = RemoteDatabaseInfo(
                url="https://db.example.invalid/master.db",
                filename="master.db",
                version="10071800",
            )
            validation = DatabaseUpdater.validate_database_file(db_path)
            self.assertTrue(validation.valid)
            self.assertTrue(updater._needs_update(remote, validation))

    def test_same_size_master_db_modification_is_detected_by_sidecar_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            db_path = root / "master.db"
            create_full_master_db(db_path)
            original_size = db_path.stat().st_size
            original_digest = hashlib.sha256(db_path.read_bytes()).hexdigest()
            updater = DatabaseUpdater(db_path)
            updater.meta_path.write_text(
                json.dumps({
                    "source_url": updater.remote_url,
                    "version": "10071800",
                    "etag": '"stable-etag"',
                    "sha256": original_digest,
                }),
                encoding="utf-8",
            )

            # Change a value without changing the SQLite schema or file size.
            with _sqlite_connection(db_path) as connection:
                connection.execute(
                    "UPDATE unit_comments SET description = ? WHERE id = 1",
                    ("Homescreen altered dialogue",),
                )
            self.assertEqual(db_path.stat().st_size, original_size)
            self.assertTrue(DatabaseUpdater.validate_database_file(db_path).valid)

            remote = RemoteDatabaseInfo(
                url=updater.remote_url,
                filename="PriconneMasterDatabase_10071800.db",
                version="10071800",
                size_bytes=original_size,
                etag='"stable-etag"',
            )
            validation = DatabaseUpdater.validate_database_file(db_path)
            self.assertTrue(validation.valid)
            self.assertTrue(
                updater._needs_update(remote, validation),
                "A valid but modified DB must not be trusted just because size/version/ETag match.",
            )

    def test_legacy_sidecar_without_sha256_keeps_existing_update_compatibility(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "master.db"
            create_full_master_db(db_path)
            updater = DatabaseUpdater(db_path)
            updater.meta_path.write_text(
                json.dumps({
                    "source_url": updater.remote_url,
                    "version": "10071800",
                    "etag": '"stable-etag"',
                }),
                encoding="utf-8",
            )
            remote = RemoteDatabaseInfo(
                url=updater.remote_url,
                filename="PriconneMasterDatabase_10071800.db",
                version="10071800",
                size_bytes=db_path.stat().st_size,
                etag='"stable-etag"',
            )
            validation = DatabaseUpdater.validate_database_file(db_path)
            self.assertFalse(updater._needs_update(remote, validation))

    def test_parses_roboninon_versioned_filename_and_headers(self) -> None:
        info = parse_remote_database_info(
            {
                "Content-Disposition": (
                    'attachment; filename="PriconneMasterDatabase_10071800.db"'
                ),
                "Content-Length": "52428800",
                "ETag": '"abc123"',
                "Last-Modified": "Tue, 01 Dec 2026 00:00:00 GMT",
            }
        )
        self.assertEqual(info.filename, "PriconneMasterDatabase_10071800.db")
        self.assertEqual(info.version, "10071800")
        self.assertEqual(info.size_bytes, 52_428_800)
        self.assertEqual(info.etag, '"abc123"')

    def test_bundled_database_candidates_are_version_sorted(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            older = root / "PriconneMasterDatabase_10071800.db"
            newer = root / "PriconneMasterDatabase_10072000.db"
            invalid = root / "PriconneMasterDatabase_backup.db"
            older.touch()
            newer.touch()
            invalid.touch()

            self.assertEqual(
                bundled_database_candidates(root),
                (newer, older),
            )

    def test_offline_adopts_bundled_versioned_snapshot_and_records_version(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = root / "PriconneMasterDatabase_10071800.db"
            create_full_master_db(snapshot)
            updater = DatabaseUpdater(root / "app" / "master.db")

            with patch(
                "src.db_updater._open_https_url",
                side_effect=URLError("offline"),
            ):
                installed = updater.ensure_latest(
                    legacy_candidates=(snapshot,),
                )

            self.assertTrue(DatabaseUpdater.validate_database_file(installed).valid)
            self.assertEqual(installed.read_bytes(), snapshot.read_bytes())
            metadata = updater.get_local_metadata()
            self.assertEqual(metadata["version"], "10071800")
            self.assertEqual(
                metadata["source"],
                "Repository database snapshot",
            )
            self.assertEqual(metadata["source_filename"], snapshot.name)
            self.assertEqual(metadata["table_count"], 63)

    def test_accepts_rfc5987_filename(self) -> None:
        info = parse_remote_database_info(
            {"Content-Disposition": "attachment; filename*=UTF-8''PriconneMasterDatabase_10071800.db"}
        )
        self.assertEqual(info.version, "10071800")

    def test_validates_full_database_and_required_spine_columns(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "master.db"
            create_full_master_db(db_path)

            result = DatabaseUpdater.validate_database_file(db_path)

            self.assertTrue(result.valid, result.message)
            self.assertGreaterEqual(result.table_count, 60)
            self.assertIn("quick_check", result.message)
            self.assertIn("core metadata coverage verified", result.message)

    def test_requires_skill_action_and_seven_year_navigation_tables(self) -> None:
        for missing_table in ("unit_skill_data", "skill_action", "seven_navi_comment"):
            with self.subTest(missing_table=missing_table):
                with tempfile.TemporaryDirectory() as temp_dir:
                    db_path = Path(temp_dir) / "master.db"
                    create_full_master_db(db_path)
                    with _sqlite_connection(db_path) as conn:
                        conn.execute(f'DROP TABLE "{missing_table}"')

                    result = DatabaseUpdater.validate_database_file(db_path)

                    self.assertFalse(result.valid)
                    self.assertIn(missing_table, result.message)
                    self.assertIn("Metadata coverage incomplete", result.message)

    def test_rejects_incomplete_schema(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "partial.db"
            with _sqlite_connection(db_path) as conn:
                conn.execute(
                    "CREATE TABLE unit_data "
                    "(unit_id INTEGER, prefab_id TEXT, prefab_id_battle TEXT, motion_type TEXT)"
                )
                for index in range(50):
                    conn.execute(f"CREATE TABLE other_{index:02d} (id INTEGER)")
                conn.commit()

            result = DatabaseUpdater.validate_database_file(db_path)

            self.assertFalse(result.valid)
            self.assertIn("unit_enemy_data", result.message)

    def test_rejects_database_with_spine_tables_but_missing_comment_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "incomplete.db"
            with _sqlite_connection(db_path) as conn:
                conn.execute(
                    "CREATE TABLE unit_data "
                    "(unit_id INTEGER, prefab_id TEXT, prefab_id_battle TEXT, motion_type TEXT)"
                )
                conn.execute(
                    "CREATE TABLE unit_enemy_data "
                    "(unit_id INTEGER, prefab_id TEXT, motion_type TEXT, comment TEXT)"
                )
                for index in range(60):
                    conn.execute(f"CREATE TABLE other_{index:02d} (id INTEGER)")
                conn.commit()

            result = DatabaseUpdater.validate_database_file(db_path)

            self.assertFalse(result.valid)
            self.assertIn("unit_comments", result.message)
            self.assertIn("Metadata coverage incomplete", result.message)

    def test_database_download_stops_when_body_exceeds_declared_size(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            destination = root / "app" / "master.db"
            updater = DatabaseUpdater(destination)
            declared_size = 8
            response = FakeResponse(
                {
                    "Content-Disposition": 'attachment; filename="master.db"',
                    "Content-Length": str(declared_size),
                },
                b"x" * (declared_size + 1024),
            )
            remote = RemoteDatabaseInfo(
                url=updater.remote_url,
                filename="master.db",
                size_bytes=declared_size,
            )

            with patch("src.db_updater._open_https_url", return_value=response):
                with self.assertRaisesRegex(
                    DatabaseUpdateError,
                    "Database response exceeded its declared size",
                ):
                    updater.download_and_install(remote=remote)

            self.assertFalse(destination.exists())
            self.assertEqual(
                list(destination.parent.glob(f".{destination.name}.*.downloading")),
                [],
            )


    def test_database_download_rejects_oversized_remote_metadata_before_get(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "app" / "master.db"
            destination.parent.mkdir(parents=True)
            create_full_master_db(destination)
            original_bytes = destination.read_bytes()
            staging = destination.with_name("master.db.downloading")
            staging.write_bytes(b"stale partial download")
            updater = DatabaseUpdater(destination)
            remote = RemoteDatabaseInfo(
                url=updater.remote_url,
                filename="master.db",
                size_bytes=33,
            )

            with patch("src.db_updater.MAX_MASTER_DB_DOWNLOAD_BYTES", 32):
                with patch("src.db_updater._open_https_url") as open_url:
                    with self.assertRaisesRegex(DatabaseUpdateError, "application safety limit"):
                        updater.download_and_install(remote=remote)
                    open_url.assert_not_called()

            self.assertEqual(destination.read_bytes(), original_bytes)
            # The implementation must never delete or reuse a legacy/shared staging path.
            self.assertEqual(staging.read_bytes(), b"stale partial download")
            self.assertEqual(
                list(destination.parent.glob(f".{destination.name}.*.downloading")),
                [],
            )

    def test_database_download_rejects_oversized_get_content_length_before_staging(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "app" / "master.db"
            destination.parent.mkdir(parents=True)
            create_full_master_db(destination)
            original_bytes = destination.read_bytes()
            updater = DatabaseUpdater(destination)
            response = FakeResponse(
                {
                    "Content-Disposition": 'attachment; filename="master.db"',
                    "Content-Length": "33",
                },
                b"x" * 64,
            )
            remote = RemoteDatabaseInfo(url=updater.remote_url, filename="master.db")

            with (
                patch("src.db_updater.MAX_MASTER_DB_DOWNLOAD_BYTES", 32),
                patch("src.db_updater._open_https_url", return_value=response),
            ):
                with self.assertRaisesRegex(DatabaseUpdateError, "application safety limit"):
                    updater.download_and_install(remote=remote)

            self.assertEqual(response._offset, 0)
            self.assertEqual(destination.read_bytes(), original_bytes)
            self.assertEqual(
                list(destination.parent.glob(f".{destination.name}.*.downloading")),
                [],
            )

    def test_database_download_caps_stream_when_content_length_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "app" / "master.db"
            destination.parent.mkdir(parents=True)
            create_full_master_db(destination)
            original_bytes = destination.read_bytes()
            updater = DatabaseUpdater(destination)
            response = FakeResponse(
                {"Content-Disposition": 'attachment; filename="master.db"'},
                b"x" * 33,
            )
            remote = RemoteDatabaseInfo(url=updater.remote_url, filename="master.db")

            with (
                patch("src.db_updater.MAX_MASTER_DB_DOWNLOAD_BYTES", 32),
                patch("src.db_updater._open_https_url", return_value=response),
            ):
                with self.assertRaisesRegex(DatabaseUpdateError, "application safety limit"):
                    updater.download_and_install(remote=remote)

            self.assertEqual(response._offset, 33)
            self.assertEqual(destination.read_bytes(), original_bytes)
            self.assertEqual(
                list(destination.parent.glob(f".{destination.name}.*.downloading")),
                [],
            )

    def test_master_db_update_lock_serializes_independent_processes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = str(Path(temp_dir) / "master.db")
            context = multiprocessing.get_context("spawn")
            start_event = context.Event()
            active_count = context.Value("i", 0)
            maximum_active = context.Value("i", 0)
            results = context.Queue()
            processes = [
                context.Process(
                    target=_master_db_lock_process,
                    args=(db_path, start_event, active_count, maximum_active, results),
                )
                for _ in range(2)
            ]
            for process in processes:
                process.start()
            start_event.set()
            for process in processes:
                process.join(timeout=15)

            for process in processes:
                self.assertFalse(process.is_alive(), "Master DB lock process did not finish")
                self.assertEqual(process.exitcode, 0)
            self.assertEqual(results.get(timeout=2), None)
            self.assertEqual(results.get(timeout=2), None)
            self.assertEqual(maximum_active.value, 1)

    def test_download_and_install_serializes_processes_and_keeps_db_metadata_paired(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first_source = root / "source-10071801.db"
            second_source = root / "source-10071802.db"
            create_full_master_db(first_source)
            create_full_master_db(second_source)
            with _sqlite_connection(first_source) as connection:
                connection.execute("PRAGMA user_version = 1")
            with _sqlite_connection(second_source) as connection:
                connection.execute("PRAGMA user_version = 2")

            expected_hashes = {
                "10071801": hashlib.sha256(first_source.read_bytes()).hexdigest(),
                "10071802": hashlib.sha256(second_source.read_bytes()).hexdigest(),
            }
            destination = root / "app" / "master.db"
            context = multiprocessing.get_context("spawn")
            start_event = context.Event()
            active_count = context.Value("i", 0)
            maximum_active = context.Value("i", 0)
            results = context.Queue()
            processes = [
                context.Process(
                    target=_master_db_download_process,
                    args=(
                        str(destination),
                        str(source_path),
                        version,
                        start_event,
                        active_count,
                        maximum_active,
                        results,
                    ),
                )
                for source_path, version in (
                    (first_source, "10071801"),
                    (second_source, "10071802"),
                )
            ]
            for process in processes:
                process.start()
            start_event.set()
            for process in processes:
                process.join(timeout=30)

            for process in processes:
                self.assertFalse(process.is_alive(), "Master DB update process did not finish")
                self.assertEqual(process.exitcode, 0)
            self.assertCountEqual(
                [results.get(timeout=2), results.get(timeout=2)],
                [None, None],
            )
            self.assertEqual(maximum_active.value, 1)

            metadata = json.loads(
                destination.with_name(destination.name + ".meta.json").read_text(encoding="utf-8")
            )
            active_hash = hashlib.sha256(destination.read_bytes()).hexdigest()
            self.assertIn(metadata["version"], expected_hashes)
            self.assertEqual(active_hash, expected_hashes[metadata["version"]])
            self.assertEqual(metadata["sha256"], active_hash)
            self.assertEqual(
                list(destination.parent.glob(f".{destination.name}.*.downloading")),
                [],
            )
            self.assertEqual(
                list(destination.parent.glob(f".{destination.name}.meta.json.*.tmp")),
                [],
            )

    def test_metadata_activation_failure_restores_previous_database_and_sidecar(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_path = root / "new-source.db"
            create_full_master_db(source_path)
            with _sqlite_connection(source_path) as connection:
                connection.execute("PRAGMA user_version = 9")
            destination = root / "app" / "master.db"
            destination.parent.mkdir(parents=True)
            create_full_master_db(destination)
            previous_database = destination.read_bytes()
            updater = DatabaseUpdater(destination)
            previous_metadata = {"version": "10071800", "sha256": "previous-digest"}
            updater.meta_path.write_text(
                json.dumps(previous_metadata),
                encoding="utf-8",
            )
            previous_sidecar = updater.meta_path.read_bytes()
            victim = root / "victim"
            victim.write_bytes(b"keep")
            database_bytes = source_path.read_bytes()
            headers = {
                "Content-Disposition": 'attachment; filename="PriconneMasterDatabase_10071809.db"',
                "Content-Length": str(len(database_bytes)),
            }
            remote = RemoteDatabaseInfo(
                url=updater.remote_url,
                filename="PriconneMasterDatabase_10071809.db",
                version="10071809",
                size_bytes=len(database_bytes),
            )
            real_replace = os.replace

            def fail_sidecar_replace(source, destination_path):
                if Path(destination_path) == updater.meta_path:
                    raise PermissionError("simulated metadata activation failure")
                return real_replace(source, destination_path)

            for link in ("hardlink_to", "symlink_to"):
                with self.subTest(link=link):
                    updater.backup_path.unlink(missing_ok=True)
                    try:
                        getattr(updater.backup_path, link)(victim)
                    except OSError as exc:
                        if link == "symlink_to":
                            self.skipTest(str(exc))
                        raise
                    with (
                        patch("src.db_updater._open_https_url", return_value=FakeResponse(headers, database_bytes)),
                        patch("src.db_updater.os.replace", side_effect=fail_sidecar_replace),
                    ):
                        with self.assertRaisesRegex(DatabaseUpdateError, "previous database was restored"):
                            updater.download_and_install(remote=remote)

                    self.assertEqual(destination.read_bytes(), previous_database)
                    self.assertEqual(victim.read_bytes(), b"keep")
                    self.assertEqual(updater.backup_path.read_bytes(), previous_database)
                    self.assertEqual(updater.meta_path.read_bytes(), previous_sidecar)
            self.assertTrue(DatabaseUpdater.validate_database_file(destination).valid)
            self.assertEqual(
                list(destination.parent.glob(f".{destination.name}.*.downloading")),
                [],
            )
            self.assertEqual(
                list(destination.parent.glob(f".{destination.name}.meta.json.*.tmp")),
                [],
            )
            self.assertEqual(
                list(destination.parent.glob(f".{destination.name}.*.rollback")),
                [],
            )

    def test_downloads_and_atomically_installs_roboninon_database(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_path = root / "source.db"
            create_full_master_db(source_path)
            database_bytes = source_path.read_bytes()
            headers = {
                "Content-Disposition": (
                    'attachment; filename="PriconneMasterDatabase_10071800.db"'
                ),
                "Content-Length": str(len(database_bytes)),
                "ETag": '"version-10071800"',
                "Last-Modified": "Tue, 01 Dec 2026 00:00:00 GMT",
            }
            destination = root / "app" / "master.db"
            updater = DatabaseUpdater(destination)
            requests: list[str] = []

            def fake_urlopen(request, timeout=30):
                method = request.get_method()
                requests.append(method)
                if method == "HEAD":
                    return FakeResponse(headers)
                return FakeResponse(headers, database_bytes)

            with patch("src.db_updater._open_https_url", side_effect=fake_urlopen):
                installed = updater.ensure_latest()

            self.assertEqual(installed, destination.resolve())
            self.assertEqual(requests, ["HEAD", "GET"])
            self.assertEqual(installed.read_bytes(), database_bytes)
            validation = DatabaseUpdater.validate_database_file(installed)
            self.assertTrue(validation.valid, validation.message)

            metadata = json.loads(updater.meta_path.read_text(encoding="utf-8"))
            self.assertEqual(metadata["source"], "Third-Party Mirror")
            self.assertEqual(metadata["version"], "10071800")
            self.assertEqual(metadata["table_count"], 63)
            self.assertEqual(metadata["size_bytes"], len(database_bytes))
            self.assertTrue(metadata["sha256"])

    def test_cancelled_master_database_download_removes_partial_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_path = root / "source.db"
            create_full_master_db(source_path)
            database_bytes = source_path.read_bytes()
            headers = {
                "Content-Disposition": (
                    'attachment; filename="PriconneMasterDatabase_10071800.db"'
                ),
                "Content-Length": str(len(database_bytes)),
            }
            destination = root / "app" / "master.db"
            updater = DatabaseUpdater(destination)
            cancel_event = threading.Event()
            response = CancelAfterFirstReadResponse(headers, database_bytes, cancel_event)

            with patch("src.db_updater._open_https_url", return_value=response):
                with self.assertRaises(DatabaseUpdateCancelledError):
                    updater.download_and_install(
                        remote=RemoteDatabaseInfo(
                            url=updater.remote_url,
                            filename="PriconneMasterDatabase_10071800.db",
                            version="10071800",
                            size_bytes=len(database_bytes),
                        ),
                        cancel_event=cancel_event,
                    )

            self.assertFalse(destination.exists())
            self.assertEqual(
                list(destination.parent.glob(f".{destination.name}.*.downloading")),
                [],
            )

    def test_valid_local_database_is_used_when_remote_is_unreachable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "master.db"
            create_full_master_db(db_path)
            updater = DatabaseUpdater(db_path)

            with patch(
                "src.db_updater._open_https_url",
                side_effect=URLError("offline"),
            ):
                result = updater.ensure_latest()

            self.assertEqual(result, db_path.resolve())
            self.assertTrue(DatabaseUpdater.validate_database_file(result).valid)

    def test_offline_replaces_corrupt_active_database_with_valid_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = root / "PriconneMasterDatabase_10071800.db"
            create_full_master_db(snapshot)
            active = root / "app" / "master.db"
            active.parent.mkdir(parents=True)
            active.write_bytes(b"corrupt local database")
            updater = DatabaseUpdater(active)

            with patch(
                "src.db_updater._open_https_url",
                side_effect=URLError("offline"),
            ):
                installed = updater.ensure_latest(legacy_candidates=(snapshot,))

            validation = DatabaseUpdater.validate_database_file(installed)
            self.assertTrue(validation.valid, validation.message)
            self.assertEqual(installed.read_bytes(), snapshot.read_bytes())
            metadata = updater.get_local_metadata()
            self.assertEqual(metadata["version"], "10071800")
            self.assertEqual(metadata["source_filename"], snapshot.name)

    def test_missing_local_database_and_offline_source_raises_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            updater = DatabaseUpdater(Path(temp_dir) / "master.db")
            with patch(
                "src.db_updater._open_https_url",
                side_effect=URLError("offline"),
            ):
                with self.assertRaises(DatabaseUpdateError) as raised:
                    updater.ensure_latest()
            self.assertIn("No valid local master.db", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
