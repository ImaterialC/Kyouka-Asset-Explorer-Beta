"""Focused regression tests for headless Master DB update CLI and ensure_latest_detailed()."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import multiprocessing
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

import priconne_asset_extractor
from src import __version__
from src.cdb_master_adapter import (
    ADAPTER_SCHEMA_VERSION,
    MASTER_CDB_PROVENANCE_FILENAME,
    DerivedMasterDbResult,
    current_master_adapter_contract_sha256,
)
from src.cli import _run_noninteractive
from src.cli import main as cli_main
from src.config import (
    MASTER_DB_SOURCE_OFFICIAL_CDB,
    MASTER_DB_SOURCE_ROBO_NINON,
    RuntimeSettings,
)
from src.db_updater import (
    MASTER_DB_UPDATE_SCHEMA_VERSION,
    OFFICIAL_CDB_SOURCE_URL,
    ROBONINON_DATABASE_URL,
    DatabaseUpdateCancelledError,
    DatabaseUpdateError,
    DatabaseUpdater,
    MasterDbUpdateResult,
    RemoteDatabaseInfo,
    _master_db_update_lock,
)

REPO_ROOT = Path(__file__).resolve().parent.parent

REQUIRED_JSON_KEYS = frozenset(
    {
        "schema_version",
        "application_version",
        "status",
        "updated",
        "provider",
        "db_path",
        "previous_truth_version",
        "truth_version",
        "previous_sha256",
        "sha256",
        "adapter_schema_version",
        "adapter_contract_sha256",
        "table_count",
        "rsa_signature_status",
        "aes_gcm_status",
        "warnings",
        "error",
    }
)

_JP_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff\uff66-\uff9f]")


def _create_valid_master_db(path: Path, *, extra_tables: int = 48, marker: str = "v1") -> str:
    """Create a minimal SQLite DB satisfying DatabaseUpdater.validate_database_file()."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(str(path))
    try:
        conn.execute(
            "CREATE TABLE unit_data "
            "(unit_id INTEGER, prefab_id TEXT, prefab_id_battle TEXT, motion_type TEXT)"
        )
        conn.execute(
            "CREATE TABLE unit_enemy_data "
            "(unit_id INTEGER, unit_name TEXT, prefab_id TEXT, motion_type TEXT, comment TEXT)"
        )
        conn.execute(
            "CREATE TABLE unit_comments (id INTEGER, unit_id INTEGER, description TEXT)"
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
        for idx in range(extra_tables):
            conn.execute(f"CREATE TABLE sample_table_{idx:02d} (id INTEGER)")
        conn.execute(
            "INSERT INTO unit_comments VALUES (1, 100101, ?)",
            (f"Homescreen sample dialogue {marker}",),
        )
        conn.execute(
            "INSERT INTO unit_enemy_data VALUES "
            "(200100, 'Sample monster', '200100', '0', '[Physical] Sample description')"
        )
        conn.execute(
            "INSERT INTO story_detail VALUES (1058001, 'Character story', 'Episode 1')"
        )
        conn.execute(
            "INSERT INTO seven_story_data VALUES (5203052, 'Seven event story', 'Opening')"
        )
        conn.commit()
    finally:
        conn.close()
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_official_cdb_sidecars(
    db_path: Path,
    *,
    version: str,
    db_sha256: str,
    content_md5: str,
    source_cdb_sha256: str,
    table_count: int = 63,
    contract_sha256: str | None = None,
    schema_version: int = ADAPTER_SCHEMA_VERSION,
) -> tuple[Path, Path]:
    contract = contract_sha256 or current_master_adapter_contract_sha256()
    prov_path = db_path.with_name(MASTER_CDB_PROVENANCE_FILENAME)
    meta_path = db_path.with_name(db_path.name + ".meta.json")
    prov = {
        "provider": MASTER_DB_SOURCE_OFFICIAL_CDB,
        "truth_version": version,
        "derived_db_filename": db_path.name,
        "derived_db_sha256": db_sha256,
        "source_cdb_sha256": source_cdb_sha256,
        "adapter_schema_version": schema_version,
        "adapter_contract_sha256": contract,
        "rsa_signature_status": "skipped_by_config",
        "aes_gcm_status": "authenticated",
        "table_count": table_count,
    }
    meta = {
        "source": "Official Direct CDN (0003.cdb)",
        "provider": MASTER_DB_SOURCE_OFFICIAL_CDB,
        "source_url": OFFICIAL_CDB_SOURCE_URL,
        "download_url": "https://prd-priconne-redive.akamaized.net/dl/pool/AssetBundles/00/test",
        "filename": "masterdata_master_0003.cdb",
        "version": version,
        "content_md5": content_md5,
        "etag": content_md5,
        "sha256": db_sha256,
        "source_cdb_sha256": source_cdb_sha256,
        "rsa_signature_status": "skipped_by_config",
        "aes_gcm_status": "authenticated",
        "adapter_schema_version": schema_version,
        "adapter_contract_sha256": contract,
        "provenance_path": str(prov_path),
        "table_count": table_count,
    }
    prov_path.write_text(json.dumps(prov, indent=2), encoding="utf-8")
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta_path, prov_path


def _hold_master_db_lock_process(
    db_path: str,
    acquired_event,
    release_event,
) -> None:
    """Spawned child process that holds the Master DB update lock until signaled."""
    with _master_db_update_lock(Path(db_path)):
        acquired_event.set()
        release_event.wait(15)


class UpdaterEnsureLatestDetailedTests(unittest.TestCase):
    def _make_official_updater(self, tmp_dir: Path) -> DatabaseUpdater:
        return DatabaseUpdater(
            tmp_dir / "master_cdb_derived.db",
            remote_url=OFFICIAL_CDB_SOURCE_URL,
            source_name="Official Direct CDN (0003.cdb)",
            provider=MASTER_DB_SOURCE_OFFICIAL_CDB,
        )

    def _fake_build_derived(
        self,
        *,
        marker: str,
        warnings: tuple[str, ...] = (),
    ):
        def _builder(raw_cdb_path: Path, output_db_path: Path, **kwargs):
            db_sha = _create_valid_master_db(output_db_path, extra_tables=20, marker=marker)
            source_sha = hashlib.sha256(Path(raw_cdb_path).read_bytes()).hexdigest()
            prov_path = output_db_path.with_name(MASTER_CDB_PROVENANCE_FILENAME)
            contract = current_master_adapter_contract_sha256()
            prov = {
                "provider": MASTER_DB_SOURCE_OFFICIAL_CDB,
                "truth_version": str(kwargs.get("truth_version") or ""),
                "derived_db_filename": output_db_path.name,
                "derived_db_sha256": db_sha,
                "source_cdb_sha256": source_sha,
                "adapter_schema_version": ADAPTER_SCHEMA_VERSION,
                "adapter_contract_sha256": contract,
                "rsa_signature_status": "skipped_by_config",
                "aes_gcm_status": "authenticated",
                "decryption_outcome": "partial",
                "table_count": 35,
            }
            prov_path.write_text(json.dumps(prov, indent=2), encoding="utf-8")
            return DerivedMasterDbResult(
                derived_db_path=output_db_path,
                provenance_path=prov_path,
                provenance=prov,
                reused=False,
                table_count=35,
                rsa_signature_status="skipped_by_config",
                aes_gcm_status="authenticated",
                source_cdb_sha256=source_sha,
                decoded_sqlite_sha256="a" * 64,
                derived_db_sha256=db_sha,
                warnings=warnings,
            )

        return _builder

    def test_up_to_date_and_check_only_when_current(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            updater = self._make_official_updater(root)
            db_sha = _create_valid_master_db(updater.db_path, extra_tables=20, marker="v1")
            cdb_bytes = b"fake-cdb-payload-v1"
            cdb_md5 = hashlib.md5(cdb_bytes).hexdigest()
            cdb_sha = hashlib.sha256(cdb_bytes).hexdigest()
            _write_official_cdb_sidecars(
                updater.db_path,
                version="10071910",
                db_sha256=db_sha,
                content_md5=cdb_md5,
                source_cdb_sha256=cdb_sha,
                table_count=35,
            )
            remote = RemoteDatabaseInfo(
                url="https://prd-priconne-redive.akamaized.net/dl/pool/AssetBundles/00/test",
                filename="masterdata_master_0003.cdb",
                version="10071910",
                size_bytes=len(cdb_bytes),
                etag=cdb_md5,
                content_md5=cdb_md5,
                pool_token="deadbeef",
                raw_path="a/masterdata_master_0003.cdb",
                provider=MASTER_DB_SOURCE_OFFICIAL_CDB,
            )
            with patch.object(updater, "inspect_remote", return_value=remote):
                # check_only when current -> up_to_date, and does not create lock file
                res_check = updater.ensure_latest_detailed(check_only=True, on_log=lambda *_: None)
                lock_path = updater.db_path.with_name(f".{updater.db_path.name}.update.lock")
                self.assertFalse(lock_path.exists())
                self.assertEqual(res_check.status, "up_to_date")
                self.assertFalse(res_check.updated)

                res = updater.ensure_latest_detailed(on_log=lambda *_: None)

            self.assertEqual(res.status, "up_to_date")
            self.assertFalse(res.updated)
            self.assertEqual(res.provider, MASTER_DB_SOURCE_OFFICIAL_CDB)
            self.assertEqual(res.previous_truth_version, "10071910")
            self.assertEqual(res.truth_version, "10071910")
            self.assertEqual(res.previous_sha256, db_sha)
            self.assertEqual(res.sha256, db_sha)
            self.assertEqual(res.table_count, 35)
            self.assertEqual(res.adapter_schema_version, ADAPTER_SCHEMA_VERSION)
            self.assertEqual(
                res.adapter_contract_sha256, current_master_adapter_contract_sha256()
            )
            self.assertEqual(res.rsa_signature_status, "skipped_by_config")
            self.assertEqual(res.aes_gcm_status, "authenticated")
            self.assertEqual(res.warnings, ())
            self.assertIsNone(res.error)

    def test_updated_via_cdn_download_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            updater = self._make_official_updater(root)
            old_sha = _create_valid_master_db(updater.db_path, extra_tables=20, marker="old")
            old_cdb = b"old-cdb-bytes"
            _write_official_cdb_sidecars(
                updater.db_path,
                version="10071900",
                db_sha256=old_sha,
                content_md5=hashlib.md5(old_cdb).hexdigest(),
                source_cdb_sha256=hashlib.sha256(old_cdb).hexdigest(),
                table_count=35,
            )

            new_cdb = b"new-cdb-bytes-from-cdn"
            new_md5 = hashlib.md5(new_cdb).hexdigest()
            remote = RemoteDatabaseInfo(
                url="https://prd-priconne-redive.akamaized.net/dl/pool/AssetBundles/00/new",
                filename="masterdata_master_0003.cdb",
                version="10071910",
                size_bytes=len(new_cdb),
                etag=new_md5,
                content_md5=new_md5,
                pool_token="cafebabe",
                raw_path="a/masterdata_master_0003.cdb",
                provider=MASTER_DB_SOURCE_OFFICIAL_CDB,
            )

            def _fake_download(self_dl, url, dest_path, **kwargs):
                Path(dest_path).parent.mkdir(parents=True, exist_ok=True)
                Path(dest_path).write_bytes(new_cdb)

            with (
                patch.object(updater, "inspect_remote", return_value=remote),
                patch("src.downloader.RobustDownloader.download", new=_fake_download),
                patch(
                    "src.cdb_master_adapter.build_derived_master_db",
                    side_effect=self._fake_build_derived(marker="new-cdn"),
                ),
            ):
                res = updater.ensure_latest_detailed(on_log=lambda *_: None)

            self.assertEqual(res.status, "updated")
            self.assertTrue(res.updated)
            self.assertEqual(res.previous_truth_version, "10071900")
            self.assertEqual(res.truth_version, "10071910")
            self.assertEqual(res.previous_sha256, old_sha)
            self.assertIsNotNone(res.sha256)
            self.assertNotEqual(res.sha256, old_sha)
            self.assertEqual(res.table_count, 35)

    def test_rebuilt_local_on_contract_drift_force_and_offline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            updater = self._make_official_updater(root)
            old_sha = _create_valid_master_db(updater.db_path, extra_tables=20, marker="drift")
            cdb_bytes = b"verified-local-cdb-bytes"
            cdb_md5 = hashlib.md5(cdb_bytes).hexdigest()
            cdb_sha = hashlib.sha256(cdb_bytes).hexdigest()
            local_cdb = updater._cdb_cache_dir() / "a" / "masterdata_master_0003.cdb"
            local_cdb.parent.mkdir(parents=True, exist_ok=True)
            local_cdb.write_bytes(cdb_bytes)

            # Stale contract SHA triggers contract-drift rebuild using local 0003.cdb
            _write_official_cdb_sidecars(
                updater.db_path,
                version="10071910",
                db_sha256=old_sha,
                content_md5=cdb_md5,
                source_cdb_sha256=cdb_sha,
                table_count=35,
                contract_sha256="0" * 64,
            )
            remote = RemoteDatabaseInfo(
                url="https://prd-priconne-redive.akamaized.net/dl/pool/AssetBundles/00/local",
                filename="masterdata_master_0003.cdb",
                version="10071910",
                size_bytes=len(cdb_bytes),
                etag=cdb_md5,
                content_md5=cdb_md5,
                pool_token="feedface",
                raw_path="a/masterdata_master_0003.cdb",
                provider=MASTER_DB_SOURCE_OFFICIAL_CDB,
            )

            with (
                patch.object(updater, "inspect_remote", return_value=remote),
                patch(
                    "src.downloader.RobustDownloader.download",
                    side_effect=AssertionError("CDN download must not be called"),
                ),
                patch(
                    "src.cdb_master_adapter.build_derived_master_db",
                    side_effect=self._fake_build_derived(
                        marker="rebuilt-contract",
                        warnings=("sample warning", "sample warning"),
                    ),
                ),
            ):
                res_drift = updater.ensure_latest_detailed(on_log=lambda *_: None)

            self.assertEqual(res_drift.status, "rebuilt_local")
            self.assertTrue(res_drift.updated)
            self.assertEqual(res_drift.warnings, ("sample warning",))

            # --force on current DB with verified local 0003.cdb -> rebuilt_local, zero download
            with (
                patch.object(updater, "inspect_remote", return_value=remote),
                patch(
                    "src.downloader.RobustDownloader.download",
                    side_effect=AssertionError("CDN download must not be called"),
                ),
                patch(
                    "src.cdb_master_adapter.build_derived_master_db",
                    side_effect=self._fake_build_derived(marker="rebuilt-force"),
                ),
            ):
                res_force = updater.ensure_latest_detailed(force=True, on_log=lambda *_: None)
            self.assertEqual(res_force.status, "rebuilt_local")
            self.assertTrue(res_force.updated)

            # Offline contract rebuild when CDN is unreachable
            _write_official_cdb_sidecars(
                updater.db_path,
                version="10071910",
                db_sha256=res_force.sha256 or "",
                content_md5=cdb_md5,
                source_cdb_sha256=cdb_sha,
                table_count=35,
                contract_sha256="1" * 64,
            )
            with (
                patch.object(
                    updater, "inspect_remote", side_effect=DatabaseUpdateError("CDN down")
                ),
                patch(
                    "src.downloader.RobustDownloader.download",
                    side_effect=AssertionError("CDN download must not be called"),
                ),
                patch(
                    "src.cdb_master_adapter.build_derived_master_db",
                    side_effect=self._fake_build_derived(marker="rebuilt-offline"),
                ),
            ):
                res_offline = updater.ensure_latest_detailed(on_log=lambda *_: None)
            self.assertEqual(res_offline.status, "rebuilt_local")
            self.assertTrue(res_offline.updated)
            self.assertTrue(any("CDN down" in w for w in res_offline.warnings))

    def test_offline_fallback_when_contract_current(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            updater = self._make_official_updater(root)
            db_sha = _create_valid_master_db(updater.db_path, extra_tables=20, marker="offline")
            cdb_bytes = b"offline-valid-cdb"
            _write_official_cdb_sidecars(
                updater.db_path,
                version="10071910",
                db_sha256=db_sha,
                content_md5=hashlib.md5(cdb_bytes).hexdigest(),
                source_cdb_sha256=hashlib.sha256(cdb_bytes).hexdigest(),
                table_count=35,
            )
            with patch.object(
                updater, "inspect_remote", side_effect=DatabaseUpdateError("network unreachable")
            ):
                res = updater.ensure_latest_detailed(on_log=lambda *_: None)

            self.assertEqual(res.status, "offline_fallback")
            self.assertFalse(res.updated)
            self.assertEqual(res.truth_version, "10071910")
            self.assertEqual(res.sha256, db_sha)
            self.assertTrue(res.warnings)
            self.assertIn("network unreachable", res.warnings[0])

    def test_check_only_update_available_leaves_files_byte_identical(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            updater = self._make_official_updater(root)
            db_sha = _create_valid_master_db(updater.db_path, extra_tables=20, marker="stay")
            cdb_bytes = b"local-cdb-bytes-for-check"
            cdb_md5 = hashlib.md5(cdb_bytes).hexdigest()
            cdb_sha = hashlib.sha256(cdb_bytes).hexdigest()
            meta_path, prov_path = _write_official_cdb_sidecars(
                updater.db_path,
                version="10071900",
                db_sha256=db_sha,
                content_md5=cdb_md5,
                source_cdb_sha256=cdb_sha,
                table_count=35,
            )
            before_db = updater.db_path.read_bytes()
            before_meta = meta_path.read_bytes()
            before_prov = prov_path.read_bytes()

            # Case 1: remote version is newer
            newer_remote = RemoteDatabaseInfo(
                url="https://prd-priconne-redive.akamaized.net/dl/pool/AssetBundles/00/newer",
                filename="masterdata_master_0003.cdb",
                version="10071920",
                size_bytes=len(cdb_bytes),
                etag="b" * 32,
                content_md5="b" * 32,
                pool_token="beefcafe",
                raw_path="a/masterdata_master_0003.cdb",
                provider=MASTER_DB_SOURCE_OFFICIAL_CDB,
            )
            with patch.object(updater, "inspect_remote", return_value=newer_remote):
                res_newer = updater.ensure_latest_detailed(
                    check_only=True, on_log=lambda *_: None
                )
            self.assertEqual(res_newer.status, "update_available")
            self.assertFalse(res_newer.updated)
            self.assertEqual(res_newer.previous_truth_version, "10071900")
            self.assertEqual(res_newer.truth_version, "10071920")
            self.assertEqual(updater.db_path.read_bytes(), before_db)
            self.assertEqual(meta_path.read_bytes(), before_meta)
            self.assertEqual(prov_path.read_bytes(), before_prov)

            # Case 2: contract is stale -> update_available without modifying files
            _write_official_cdb_sidecars(
                updater.db_path,
                version="10071900",
                db_sha256=db_sha,
                content_md5=cdb_md5,
                source_cdb_sha256=cdb_sha,
                table_count=35,
                contract_sha256="2" * 64,
            )
            stale_meta = meta_path.read_bytes()
            stale_prov = prov_path.read_bytes()
            same_remote = RemoteDatabaseInfo(
                url="https://prd-priconne-redive.akamaized.net/dl/pool/AssetBundles/00/same",
                filename="masterdata_master_0003.cdb",
                version="10071900",
                size_bytes=len(cdb_bytes),
                etag=cdb_md5,
                content_md5=cdb_md5,
                pool_token="beefcafe",
                raw_path="a/masterdata_master_0003.cdb",
                provider=MASTER_DB_SOURCE_OFFICIAL_CDB,
            )
            with patch.object(updater, "inspect_remote", return_value=same_remote):
                res_stale = updater.ensure_latest_detailed(
                    check_only=True, on_log=lambda *_: None
                )
            self.assertEqual(res_stale.status, "update_available")
            self.assertFalse(res_stale.updated)
            self.assertEqual(meta_path.read_bytes(), stale_meta)
            self.assertEqual(prov_path.read_bytes(), stale_prov)

            # Case 3: offline with verified local 0003.cdb available to rebuild
            local_cdb = updater._cdb_cache_dir() / "a" / "masterdata_master_0003.cdb"
            local_cdb.parent.mkdir(parents=True, exist_ok=True)
            local_cdb.write_bytes(cdb_bytes)
            with patch.object(
                updater, "inspect_remote", side_effect=DatabaseUpdateError("offline")
            ):
                res_offline_avail = updater.ensure_latest_detailed(
                    check_only=True, on_log=lambda *_: None
                )
            self.assertEqual(res_offline_avail.status, "update_available")
            self.assertFalse(res_offline_avail.updated)
            self.assertTrue(res_offline_avail.warnings)
            self.assertEqual(updater.db_path.read_bytes(), before_db)
            self.assertEqual(meta_path.read_bytes(), stale_meta)
            self.assertEqual(prov_path.read_bytes(), stale_prov)

    def test_non_cdb_provider_leaves_cdb_fields_null(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "master.db"
            db_sha = _create_valid_master_db(db_path, extra_tables=48, marker="mirror")
            meta_path = db_path.with_name(db_path.name + ".meta.json")
            meta_path.write_text(
                json.dumps(
                    {
                        "source": "Third-Party Mirror",
                        "source_url": ROBONINON_DATABASE_URL,
                        "version": "10071910",
                        "etag": '"etag-10071910"',
                        "sha256": db_sha,
                        "table_count": 63,
                    }
                ),
                encoding="utf-8",
            )
            updater = DatabaseUpdater(
                db_path,
                remote_url=ROBONINON_DATABASE_URL,
                source_name="Third-Party Mirror",
                provider=MASTER_DB_SOURCE_ROBO_NINON,
            )
            remote = RemoteDatabaseInfo(
                url=ROBONINON_DATABASE_URL,
                filename="PriconneMasterDatabase_10071910.db",
                version="10071910",
                size_bytes=db_path.stat().st_size,
                etag='"etag-10071910"',
            )
            with patch.object(updater, "inspect_remote", return_value=remote):
                res = updater.ensure_latest_detailed(on_log=lambda *_: None)

            self.assertEqual(res.status, "up_to_date")
            self.assertEqual(res.provider, MASTER_DB_SOURCE_ROBO_NINON)
            self.assertIsNone(res.adapter_schema_version)
            self.assertIsNone(res.adapter_contract_sha256)
            self.assertIsNone(res.rsa_signature_status)
            self.assertIsNone(res.aes_gcm_status)
            self.assertEqual(res.table_count, 63)

    def test_validation_guards_on_ensure_latest_detailed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            updater = self._make_official_updater(Path(tmp))
            with self.assertRaises(ValueError):
                updater.ensure_latest_detailed(force=True, check_only=True)
            for bad_timeout in (0, -1, float("nan"), float("inf"), True):
                with self.subTest(bad_timeout=bad_timeout), self.assertRaises(ValueError):
                    updater.ensure_latest_detailed(check_only=True, lock_timeout=bad_timeout)


class LockTimeoutTests(unittest.TestCase):
    def test_bounded_lock_timeout_across_processes_and_cli_json(self) -> None:
        ctx = multiprocessing.get_context("spawn")
        acquired = ctx.Event()
        release = ctx.Event()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "master_cdb_derived.db"
            proc = ctx.Process(
                target=_hold_master_db_lock_process,
                args=(str(db_path), acquired, release),
            )
            proc.start()
            try:
                self.assertTrue(acquired.wait(10), "Child process did not acquire lock")
                updater = DatabaseUpdater(
                    db_path,
                    remote_url=OFFICIAL_CDB_SOURCE_URL,
                    provider=MASTER_DB_SOURCE_OFFICIAL_CDB,
                )
                started = time.monotonic()
                with self.assertRaises(DatabaseUpdateError) as exc_ctx:
                    updater.ensure_latest_detailed(lock_timeout=0.2, on_log=lambda *_: None)
                elapsed = time.monotonic() - started
                self.assertIn("Timed out", str(exc_ctx.exception))
                self.assertLess(elapsed, 5.0)

                # Cancellation takes precedence over lock timeout
                cancel_ev = threading.Event()
                cancel_ev.set()
                with self.assertRaises(DatabaseUpdateCancelledError):
                    updater.ensure_latest_detailed(
                        lock_timeout=0.2,
                        cancel_event=cancel_ev,
                        on_log=lambda *_: None,
                    )

                # CLI --json surfaces lock timeout as exit 1 + valid JSON status="error"
                out_buf = io.StringIO()
                err_buf = io.StringIO()
                settings = RuntimeSettings(master_db_source=MASTER_DB_SOURCE_OFFICIAL_CDB)
                with (
                    patch("src.cli.RuntimeSettings.load", return_value=settings),
                    patch("src.config.get_master_db_path", return_value=db_path),
                    contextlib.redirect_stdout(out_buf),
                    contextlib.redirect_stderr(err_buf),
                    self.assertRaises(SystemExit) as sys_exit,
                ):
                    cli_main(["--update-master-db", "--json", "--lock-timeout", "0.2"])
                self.assertEqual(sys_exit.exception.code, 1)
                payload = json.loads(out_buf.getvalue())
                self.assertEqual(payload["schema_version"], MASTER_DB_UPDATE_SCHEMA_VERSION)
                self.assertEqual(payload["status"], "error")
                self.assertFalse(payload["updated"])
                self.assertIn("Timed out", payload["error"])
            finally:
                release.set()
                proc.join(10)
                if proc.is_alive():
                    proc.terminate()
                    proc.join(5)


class CliUpdateMasterDbTests(unittest.TestCase):
    def test_cli_exit_codes_for_all_runtime_statuses(self) -> None:
        settings = RuntimeSettings(master_db_source=MASTER_DB_SOURCE_OFFICIAL_CDB)
        db_path = Path(tempfile.gettempdir()) / "master_cdb_derived.db"

        for status, updated in (
            ("up_to_date", False),
            ("updated", True),
            ("rebuilt_local", True),
            ("offline_fallback", False),
            ("update_available", False),
        ):
            with self.subTest(status=status):
                fake_result = MasterDbUpdateResult(
                    status=status,
                    updated=updated,
                    provider=MASTER_DB_SOURCE_OFFICIAL_CDB,
                    db_path=db_path,
                    previous_truth_version="10071900",
                    truth_version="10071910",
                    table_count=380,
                )
                out_buf = io.StringIO()
                err_buf = io.StringIO()
                with (
                    patch("src.cli.RuntimeSettings.load", return_value=settings),
                    patch(
                        "src.db_updater.DatabaseUpdater.ensure_latest_detailed",
                        return_value=fake_result,
                    ),
                    contextlib.redirect_stdout(out_buf),
                    contextlib.redirect_stderr(err_buf),
                    self.assertRaises(SystemExit) as sys_exit,
                ):
                    cli_main(["--update-master-db", "--json"])
                self.assertEqual(sys_exit.exception.code, 0)
                payload = json.loads(out_buf.getvalue())
                self.assertEqual(set(payload.keys()), REQUIRED_JSON_KEYS)
                self.assertEqual(payload["schema_version"], 1)
                self.assertEqual(payload["application_version"], __version__)
                self.assertEqual(payload["status"], status)
                self.assertEqual(payload["updated"], updated)

    def test_cli_error_and_cancelled_exit_codes_with_best_effort_prestate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "master_cdb_derived.db"
            db_sha = _create_valid_master_db(db_path, extra_tables=20, marker="prestate")
            _write_official_cdb_sidecars(
                db_path,
                version="10071910",
                db_sha256=db_sha,
                content_md5="a" * 32,
                source_cdb_sha256="b" * 64,
                table_count=35,
            )
            settings = RuntimeSettings(master_db_source=MASTER_DB_SOURCE_OFFICIAL_CDB)

            for exc, expected_code, expected_status in (
                (DatabaseUpdateError("boom"), 1, "error"),
                (RuntimeError("unexpected"), 1, "error"),
                (KeyboardInterrupt(), 130, "cancelled"),
                (DatabaseUpdateCancelledError("user cancelled"), 130, "cancelled"),
            ):
                with self.subTest(exc=type(exc).__name__):
                    out_buf = io.StringIO()
                    err_buf = io.StringIO()
                    with (
                        patch("src.cli.RuntimeSettings.load", return_value=settings),
                        patch("src.config.get_master_db_path", return_value=db_path),
                        patch(
                            "src.db_updater.DatabaseUpdater.ensure_latest_detailed",
                            side_effect=exc,
                        ),
                        contextlib.redirect_stdout(out_buf),
                        contextlib.redirect_stderr(err_buf),
                        self.assertRaises(SystemExit) as sys_exit,
                    ):
                        cli_main(["--update-master-db", "--json"])
                    self.assertEqual(sys_exit.exception.code, expected_code)
                    payload = json.loads(out_buf.getvalue())
                    self.assertEqual(set(payload.keys()), REQUIRED_JSON_KEYS)
                    self.assertEqual(payload["status"], expected_status)
                    self.assertFalse(payload["updated"])
                    self.assertEqual(payload["previous_truth_version"], "10071910")
                    self.assertEqual(payload["previous_sha256"], db_sha)
                    self.assertTrue(payload["error"])

    def test_cli_argparse_validation_errors_exit_2(self) -> None:
        invalid_invocations = (
            ["--json"],
            ["--force"],
            ["--check-only"],
            ["--lock-timeout", "5"],
            ["--update-master-db", "--check-only", "--force"],
            ["--update-master-db", "--lock-timeout", "0"],
            ["--update-master-db", "--lock-timeout", "-1"],
            ["--update-master-db", "--lock-timeout", "nan"],
            ["--update-master-db", "--lock-timeout", "inf"],
            ["--update-master-db", "--manifest", "story"],
            ["--update-master-db", "--resolve-alias", "kyouka"],
            ["--update-master-db", "--gui"],
            ["--update-master-db", "--cli"],
        )
        for argv in invalid_invocations:
            with self.subTest(argv=argv):
                err_buf = io.StringIO()
                with contextlib.redirect_stderr(err_buf), self.assertRaises(SystemExit) as sys_exit:
                    cli_main(argv)
                self.assertEqual(sys_exit.exception.code, 2)

    def test_json_stdout_purity_and_readonly_config(self) -> None:
        settings = RuntimeSettings(master_db_source=MASTER_DB_SOURCE_OFFICIAL_CDB)
        db_path = Path(tempfile.gettempdir()) / "master_cdb_derived.db"

        def _noisy_ensure_latest_detailed(self_upd, *, on_log=None, **kwargs):
            if on_log is not None:
                on_log("info", "Checking JP CDN TruthVersion...")
            print("stray noise from transitive library")
            return MasterDbUpdateResult(
                status="up_to_date",
                updated=False,
                provider=MASTER_DB_SOURCE_OFFICIAL_CDB,
                db_path=db_path,
                previous_truth_version="10071910",
                truth_version="10071910",
                table_count=380,
            )

        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with (
            patch("src.cli.RuntimeSettings.load", return_value=settings),
            patch(
                "src.config.RuntimeSettings.save",
                side_effect=AssertionError("RuntimeSettings.save() must never be called"),
            ),
            patch(
                "src.db_updater.DatabaseUpdater.ensure_latest_detailed",
                new=_noisy_ensure_latest_detailed,
            ),
            contextlib.redirect_stdout(out_buf),
            contextlib.redirect_stderr(err_buf),
            self.assertRaises(SystemExit) as sys_exit,
        ):
            cli_main(["--update-master-db", "--json"])

        self.assertEqual(sys_exit.exception.code, 0)
        raw_stdout = out_buf.getvalue().strip()
        # Exactly one JSON object on stdout; zero stray noise or log lines
        self.assertEqual(len(raw_stdout.splitlines()), 1)
        payload = json.loads(raw_stdout)
        self.assertEqual(set(payload.keys()), REQUIRED_JSON_KEYS)
        self.assertNotIn("stray noise", raw_stdout)
        self.assertNotIn("[INFO]", raw_stdout)
        # Diagnostics and redirected stray print landed on stderr
        stderr_text = err_buf.getvalue()
        self.assertIn("[INFO] Checking JP CDN TruthVersion...", stderr_text)
        self.assertIn("stray noise from transitive library", stderr_text)

    def test_backward_compat_run_noninteractive_namespace_without_new_attrs(self) -> None:
        legacy_ns = Namespace(
            validate_sample=None,
            explain="storydata_100101.unity3d",
            mode=None,
            convert=False,
            no_convert=False,
            workers=None,
            convert_workers=None,
            version=None,
            output=None,
            content_profile=None,
            skip_unindexed_content_bundles=False,
            retry_failed=False,
            manifest=None,
            bundle="",
            file="",
            except_filter="",
            literal=False,
        )
        out_buf = io.StringIO()
        with contextlib.redirect_stdout(out_buf):
            code = _run_noninteractive(legacy_ns, RuntimeSettings())
        self.assertEqual(code, 0)

    def test_missing_requests_emits_valid_json_error_in_entrypoint(self) -> None:
        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with (
            patch("importlib.util.find_spec", return_value=None),
            contextlib.redirect_stdout(out_buf),
            contextlib.redirect_stderr(err_buf),
            self.assertRaises(SystemExit) as sys_exit,
        ):
            priconne_asset_extractor._ensure_requests(["--update-master-db", "--json"])
        self.assertEqual(sys_exit.exception.code, 1)
        payload = json.loads(out_buf.getvalue())
        self.assertEqual(set(payload.keys()), REQUIRED_JSON_KEYS)
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["status"], "error")
        self.assertFalse(payload["updated"])
        self.assertIn("requests", payload["error"])
        self.assertEqual(err_buf.getvalue(), "")

    def test_subprocess_import_isolation_never_loads_gui_or_heavy_libs(self) -> None:
        snippet = """
import json
import sys
from unittest.mock import patch
from src.cli import main
from src.db_updater import DatabaseUpdater, RemoteDatabaseInfo

remote = RemoteDatabaseInfo(
    url="https://prd-priconne-redive.akamaized.net/dl/pool/AssetBundles/00/iso",
    filename="masterdata_master_0003.cdb",
    version="10071910",
    size_bytes=1234,
    etag="a" * 32,
    content_md5="a" * 32,
    pool_token="deadbeef",
    raw_path="a/masterdata_master_0003.cdb",
    provider="official_cdb",
)
exit_code = 0
with patch.object(DatabaseUpdater, "inspect_remote", return_value=remote):
    try:
        main(["--update-master-db", "--check-only", "--json"])
    except SystemExit as exc:
        exit_code = int(exc.code or 0)

forbidden = ("tkinter", "src.gui", "UnityPy", "PIL", "pystray")
loaded_forbidden = [name for name in forbidden if name in sys.modules]
if loaded_forbidden:
    print(f"FORBIDDEN_IMPORTED={loaded_forbidden}", file=sys.stderr)
    sys.exit(99)
sys.exit(exit_code)
"""
        proc = subprocess.run(
            [sys.executable, "-c", snippet],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Subprocess failed (rc={proc.returncode}): stderr={proc.stderr!r}, stdout={proc.stdout!r}",
        )
        payload = json.loads(proc.stdout.strip())
        self.assertEqual(set(payload.keys()), REQUIRED_JSON_KEYS)
        self.assertEqual(payload["schema_version"], 1)
        self.assertIn(payload["status"], {"up_to_date", "update_available"})

    def test_zero_raw_japanese_characters_in_touched_files(self) -> None:
        targets = (
            REPO_ROOT / "src" / "db_updater.py",
            REPO_ROOT / "src" / "cli.py",
            REPO_ROOT / "priconne_asset_extractor.py",
            REPO_ROOT / "tests" / "test_cli_update_master_db.py",
        )
        for path in targets:
            with self.subTest(path=path.name):
                content = path.read_text(encoding="utf-8")
                match = _JP_CHAR_RE.search(content)
                self.assertIsNone(
                    match,
                    f"Unexpected raw Japanese character in {path.name}: {match.group(0) if match else ''!r}",
                )


if __name__ == "__main__":
    unittest.main()
