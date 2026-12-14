from __future__ import annotations

import hashlib
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from src import __version__
from src.asset_bundle import AssetBundle
from src.bundle_content_index import BundleContentProfile
from src.cdb_provenance import write_cdb_provenance_report
from src.cli import PRESETS
from src.config import ManifestType, RuntimeSettings, DownloadMode
from src.dataminer import DatamineCallbacks, DataminePreview, Dataminer
from src.gui import _preview_display_rows
from src.files.cdb_file import CdbFile
from src.manifests.manifest import Manifest
from src.preset_resolver import PresetResolutionError, resolve_preset_targets


def _md5(payload: bytes) -> str:
    return hashlib.md5(payload, usedforsecurity=False).hexdigest()


class _FakeDownloader:
    def __init__(self, *_args, **_kwargs) -> None:
        self.is_cancelled = False

    def close(self) -> None:
        return None


class CdbRawAcquisitionTests(unittest.TestCase):
    def _cdb(
        self,
        root: Path,
        name: str = "masterdata_master_0003.cdb",
        payload: bytes = b"raw master data",
    ) -> CdbFile:
        return CdbFile(
            f"a/{name}",
            "09a0933e0a0055cd",
            len(payload),
            base_dir=root,
            content_md5=_md5(payload),
            manifest_name="masterdata_assetmanifest",
            truth_version=10071800,
        )

    def test_manifest_rows_create_raw_cdb_and_signature_targets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest = Manifest(
                "masterdata_assetmanifest",
                "manifest-pool-token",
                10071800,
                ManifestType.ASSET,
                base_dir=root,
            )
            manifest.path.parent.mkdir(parents=True)
            entries = (
                ("a/masterdata_master_0003.cdb", b"decrypted later, not here", "09a0933e0a0055cd"),
                ("a/masterdata_master_0004.cdb.sig", b"opaque signature bytes", "30abb23d2457dca9"),
                ("a/sample_bundle.unity3d", b"unity bytes", "1122334455667788"),
            )
            rows = [
                f"{path},{_md5(payload)},{token},0,{len(payload)}"
                for path, payload, token in entries
            ]
            manifest.path.write_text("\n".join(rows) + "\n", encoding="utf-8")

            with patch.object(Manifest, "download", return_value="skipped"):
                targets = manifest._read()

            self.assertIsInstance(targets[0], CdbFile)
            self.assertIsInstance(targets[1], CdbFile)
            self.assertIsInstance(targets[2], AssetBundle)
            self.assertEqual(targets[0].raw_path, entries[0][0])
            self.assertEqual(targets[1].raw_path, entries[1][0])
            self.assertEqual(targets[0].content_md5, _md5(entries[0][1]))
            self.assertEqual(targets[0].hash, entries[0][2])
            self.assertEqual(targets[0].path, root / entries[0][0])

    def test_master_data_preset_resolves_only_actual_cdb_rows_and_exact_manifests(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest = Manifest(
                "masterdata_assetmanifest",
                "manifest-pool-token",
                10071800,
                ManifestType.ASSET,
                base_dir=root,
            )
            cdb = self._cdb(root)
            ordinary = AssetBundle(
                "a/masterdata_preview.unity3d",
                "ordinary-token",
                32,
                base_dir=root,
                content_md5=_md5(b"x" * 32),
                manifest_name=manifest.name,
                truth_version=10071800,
            )
            with patch.object(Manifest, "get_files", return_value=[cdb, ordinary]):
                result = resolve_preset_targets(PRESETS[0], [manifest])

            self.assertEqual(PRESETS[0]["manifest_filter"], "assetmanifest")
            self.assertEqual(result.manifest_names, (manifest.name,))
            self.assertEqual(result.manifest_filter, "^(?:masterdata_assetmanifest)$")
            self.assertEqual(result.target_counts, (1,))
            self.assertEqual(result.total_targets, 1)

            with patch.object(Manifest, "get_files", return_value=[ordinary]):
                with self.assertRaises(PresetResolutionError):
                    resolve_preset_targets(PRESETS[0], [manifest])

    def test_preview_gui_lists_opaque_cdb_targets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            item = self._cdb(Path(temp_dir))
            preview = DataminePreview(cdb_files=[item])
            rows = _preview_display_rows(preview)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0][0], "Master Data (CDB/.sig)")
            self.assertEqual(rows[0][1], item.name)
            self.assertEqual(rows[0][2], str(item.path))

    def test_cdb_output_path_uses_manifest_path_containment(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with self.assertRaisesRegex(ValueError, "escapes"):
                CdbFile(
                    "../outside/masterdata_master_0003.cdb",
                    "pool-token",
                    10,
                    base_dir=root,
                    content_md5=_md5(b"x" * 10),
                    manifest_name="masterdata_assetmanifest",
                    truth_version=10071800,
                )
            self.assertFalse((root.parent / "outside").exists())

    def test_raw_cdb_preview_does_not_require_or_dispatch_unitypy(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            cdb = self._cdb(root)
            manifest = Manifest(
                "masterdata_assetmanifest",
                "manifest-pool-token",
                10071800,
                ManifestType.ASSET,
                base_dir=root,
            )
            settings = RuntimeSettings(
                output_dir=str(root),
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                skip_unindexed_content_bundles=False,
            )
            miner = Dataminer(version=10071800, settings=settings)
            with (
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch("src.dataminer.HAS_UNITYPY", False),
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                patch.object(Manifest, "get_files", return_value=[cdb]),
            ):
                preview = miner.preview_targets(
                    manifest_filter=PRESETS[0]["manifest_filter"],
                    assetbundle_filter=PRESETS[0]["assetbundle_filter"],
                    cdn_path_filter="a/",
                    settings=settings,
                )
            self.assertEqual(preview.cdb_files, [cdb])
            self.assertEqual(preview.bundles, [])
            self.assertEqual(preview.total_files, 1)
            self.assertEqual(preview.total_bytes, cdb.size)

    def test_cdb_pipeline_writes_atomic_sha256_provenance_without_conversion(self) -> None:
        payload = b"unchanged raw CDB payload"
        expected_md5 = _md5(payload)
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            cdb = CdbFile(
                "a/masterdata_master_0003.cdb",
                "09a0933e0a0055cd",
                len(payload),
                base_dir=root,
                content_md5=expected_md5,
                manifest_name="masterdata_assetmanifest",
                truth_version=10071800,
            )
            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP_ANY.value,
                enable_convert=True,
                convert_text=True,
            )
            miner = Dataminer(version=10071800, settings=settings)
            observed_modes: list[DownloadMode] = []

            def _fake_download(item, *, downloader, mode, quiet):
                del downloader, quiet
                observed_modes.append(mode)
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.write_bytes(payload)
                return "downloaded"

            with (
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(CdbFile, "download", new=_fake_download),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = miner._run_pipeline(
                    bundles=[],
                    cdb_files=[cdb],
                    sounds=[],
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=1,
                    content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                    delete_raw_after_convert=True,  # even an invalid caller cannot opt CDB in
                )

            self.assertEqual(summary.downloaded_bytes, len(payload))
            self.assertEqual(observed_modes, [DownloadMode.SKIP])
            self.assertEqual(summary.total_targets, 1)
            self.assertEqual(summary.downloaded, 1)
            self.assertEqual(summary.converted, 0)
            self.assertEqual(cdb.path.read_bytes(), payload)
            reports = list((root / "reports" / "cdb-acquisition").glob("*.json"))
            self.assertEqual(len(reports), 1)
            report = json.loads(reports[0].read_text(encoding="utf-8"))
            target = report["targets"][0]
            self.assertEqual(report["truth_version"], 10071800)
            self.assertEqual(report["platform"], "JP")
            self.assertEqual(report["application_version"], __version__)
            self.assertEqual(target["raw_cdn_path"], "a/masterdata_master_0003.cdb")
            self.assertEqual(target["pool_token"], "09a0933e0a0055cd")
            self.assertEqual(target["expected_size"], len(payload))
            self.assertEqual(target["content_md5"], expected_md5)
            self.assertEqual(target["actual_local_size"], len(payload))
            self.assertEqual(target["actual_local_md5"], expected_md5)
            self.assertEqual(
                target["actual_local_sha256"],
                hashlib.sha256(payload).hexdigest(),
            )
            self.assertEqual(target["integrity_status"], "verified")
            self.assertTrue(target["retrieval_utc"])
            self.assertEqual(list(reports[0].parent.glob(".*.tmp")), [])

    def test_provenance_integrity_mismatch_is_recorded_without_mutating_raw_bytes(self) -> None:
        payload = b"opaque wrong bytes"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            item = CdbFile(
                "a/masterdata_master_0003.cdb",
                "pool-token",
                len(payload),
                base_dir=root,
                content_md5=_md5(b"different expected bytes"),
                manifest_name="masterdata_assetmanifest",
                truth_version=10071800,
            )
            item.path.parent.mkdir(parents=True)
            item.path.write_bytes(payload)
            report_path, failures = write_cdb_provenance_report(
                [(item, "skipped", "2026-12-04T10:00:00+00:00", "")],
                output_dir=root,
                truth_version=10071800,
            )
            record = json.loads(report_path.read_text(encoding="utf-8"))["targets"][0]
            self.assertEqual(failures, 1)
            self.assertEqual(record["integrity_status"], "failed")
            self.assertIn("MD5 mismatch", record["error"])
            self.assertEqual(item.path.read_bytes(), payload)

    def test_malformed_cdb_row_is_skipped_without_dropping_valid_manifest_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest = Manifest(
                "masterdata_assetmanifest",
                "manifest-pool-token",
                10071800,
                ManifestType.ASSET,
                base_dir=root,
            )
            manifest.path.parent.mkdir(parents=True)
            valid_bundle_payload = b"unity bytes"
            rows = [
                f"a/masterdata_master_0003.cdb,{_md5(b'zero size')},09a0933e0a0055cd,0,0",
                "a/masterdata_master_0004.cdb.sig,not-a-valid-md5,30abb23d2457dca9,0,16",
                f"a/sample_bundle.unity3d,{_md5(valid_bundle_payload)},1122334455667788,0,{len(valid_bundle_payload)}",
            ]
            manifest.path.write_text("\n".join(rows) + "\n", encoding="utf-8")

            with (
                patch.object(Manifest, "download", return_value="skipped"),
                self.assertLogs("src.manifests.manifest", level="WARNING") as logs,
            ):
                targets = manifest._read()

            self.assertEqual(len(targets), 1)
            self.assertIsInstance(targets[0], AssetBundle)
            self.assertEqual(targets[0].raw_path, "a/sample_bundle.unity3d")
            self.assertFalse(any(isinstance(item, CdbFile) for item in targets))
            self.assertEqual(len(logs.output), 2)

    def _run_datamine_cdb_case(self, *, use_cached_preview: bool) -> None:
        payload = b"opaque raw CDB payload"
        expected_md5 = _md5(payload)
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest = Manifest(
                "masterdata_assetmanifest",
                "manifest-pool-token",
                10071800,
                ManifestType.ASSET,
                base_dir=root,
            )
            manifest.path.parent.mkdir(parents=True)
            rows = [
                f"a/masterdata_master_0003.cdb,{expected_md5},09a0933e0a0055cd,0,{len(payload)}",
                f"a/sample_bundle.unity3d,{_md5(b'unity')},1122334455667788,0,5",
            ]
            manifest.path.write_text("\n".join(rows) + "\n", encoding="utf-8")

            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP_ANY.value,
                enable_convert=True,
                convert_text=True,
                max_workers=1,
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                skip_unindexed_content_bundles=False,
            )
            miner = Dataminer(version=10071800, settings=settings)
            cdb_local_path = root / "a" / "masterdata_master_0003.cdb"
            if use_cached_preview:
                cdb_local_path.parent.mkdir(parents=True, exist_ok=True)
                cdb_local_path.write_bytes(payload)

            observed_modes: list[DownloadMode] = []

            def _fake_download(item, *, downloader, mode, quiet):
                del downloader, quiet
                observed_modes.append(mode)
                if use_cached_preview:
                    return "skipped"
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.write_bytes(payload)
                return "downloaded"

            with (
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch("src.dataminer.HAS_UNITYPY", False),
                patch.object(Manifest, "download", return_value="skipped"),
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                patch.object(CdbFile, "download", new=_fake_download),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                if use_cached_preview:
                    preview = miner.preview_targets(
                        manifest_filter=PRESETS[0]["manifest_filter"],
                        assetbundle_filter=PRESETS[0]["assetbundle_filter"],
                        cdn_path_filter=PRESETS[0]["cdn"],
                        settings=settings,
                    )
                    with patch.object(
                        Dataminer,
                        "preview_targets",
                        side_effect=AssertionError("expected cached preview to be reused"),
                    ):
                        summary = miner.datamine(
                            manifest_filter=PRESETS[0]["manifest_filter"],
                            assetbundle_filter=PRESETS[0]["assetbundle_filter"],
                            cdn_path_filter=PRESETS[0]["cdn"],
                            settings=settings,
                            preview=preview,
                        )
                else:
                    summary = miner.datamine(
                        manifest_filter=PRESETS[0]["manifest_filter"],
                        assetbundle_filter=PRESETS[0]["assetbundle_filter"],
                        cdn_path_filter=PRESETS[0]["cdn"],
                        settings=settings,
                    )

            self.assertEqual(observed_modes, [DownloadMode.SKIP])
            self.assertEqual(summary.total_targets, 1)
            self.assertEqual(summary.downloaded, 0 if use_cached_preview else 1)
            self.assertEqual(summary.skipped, 1 if use_cached_preview else 0)
            self.assertEqual(summary.failed_downloads, 0)
            self.assertEqual(summary.converted, 0)
            self.assertEqual(cdb_local_path.read_bytes(), payload)
            reports = list((root / "reports" / "cdb-acquisition").glob("*.json"))
            self.assertEqual(len(reports), 1)
            report = json.loads(reports[0].read_text(encoding="utf-8"))
            target = report["targets"][0]
            self.assertEqual(target["raw_cdn_path"], "a/masterdata_master_0003.cdb")
            self.assertEqual(
                target["download_status"],
                "skipped" if use_cached_preview else "downloaded",
            )
            self.assertEqual(target["integrity_status"], "verified")
            self.assertEqual(target["actual_local_md5"], expected_md5)

    def test_datamine_fresh_resolution_acquires_cdb_end_to_end(self) -> None:
        self._run_datamine_cdb_case(use_cached_preview=False)

    def test_datamine_cached_preview_acquires_cdb_end_to_end(self) -> None:
        self._run_datamine_cdb_case(use_cached_preview=True)

    def test_retry_failed_reacquires_cdb_and_resolves_record(self) -> None:
        payload = b"retried raw CDB payload"
        expected_md5 = _md5(payload)
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            failed_path = root / "failed_tasks.json"
            record = {
                "source": "cdn",
                "failure_stage": "download",
                "kind": "cdb",
                "raw_path": "a/masterdata_master_0003.cdb",
                "hash": "09a0933e0a0055cd",
                "content_md5": expected_md5,
                "manifest_name": "masterdata_assetmanifest",
                "truth_version": 10071800,
                "size": len(payload),
                "name": "masterdata_master_0003.cdb",
                "file_filter": "",
                "literal": False,
                "asset_content_profile": BundleContentProfile.ALL.value,
                "error": "transient network timeout",
            }
            failed_path.write_text(json.dumps([record]), encoding="utf-8")

            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP_ANY.value,
                enable_convert=True,
                convert_text=True,
                max_workers=1,
            )
            logs: list[tuple[str, str]] = []
            callbacks = DatamineCallbacks(on_log=lambda level, msg: logs.append((level, msg)))
            cancel_event = threading.Event()
            observed_items: list[tuple[CdbFile, DownloadMode]] = []

            def _fake_download(item, *, downloader, mode, quiet):
                del downloader, quiet
                observed_items.append((item, mode))
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.write_bytes(payload)
                return "downloaded"

            with (
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(CdbFile, "download", new=_fake_download),
            ):
                summary = Dataminer(version=10071800, settings=settings).retry_failed(
                    settings=settings,
                    callbacks=callbacks,
                    cancel_event=cancel_event,
                )

            self.assertEqual(len(observed_items), 1)
            reconstructed, used_mode = observed_items[0]
            self.assertIsInstance(reconstructed, CdbFile)
            self.assertEqual(reconstructed.raw_path, "a/masterdata_master_0003.cdb")
            self.assertEqual(reconstructed.hash, "09a0933e0a0055cd")
            self.assertEqual(reconstructed.content_md5, expected_md5)
            self.assertEqual(reconstructed.manifest_name, "masterdata_assetmanifest")
            self.assertEqual(reconstructed.truth_version, 10071800)
            self.assertEqual(reconstructed.size, len(payload))
            self.assertEqual(used_mode, DownloadMode.SKIP)

            self.assertEqual(summary.total_targets, 1)
            self.assertEqual(summary.downloaded, 1)
            self.assertEqual(summary.failed_downloads, 0)
            self.assertEqual(summary.converted, 0)
            self.assertEqual((root / "a" / "masterdata_master_0003.cdb").read_bytes(), payload)

            reports = list((root / "reports" / "cdb-acquisition").glob("*.json"))
            self.assertEqual(len(reports), 1)
            report = json.loads(reports[0].read_text(encoding="utf-8"))
            self.assertEqual(report["targets"][0]["integrity_status"], "verified")
            self.assertEqual(report["targets"][0]["actual_local_md5"], expected_md5)
            self.assertEqual(Dataminer.load_failed_records(path=failed_path), [])
            self.assertFalse(failed_path.exists())

    def test_retry_failed_skips_unreconstructable_cdb_record_without_crashing(self) -> None:
        bundle_payload = b"valid unity bytes"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            failed_path = root / "failed_tasks.json"
            bad_cdb_record = {
                "source": "cdn",
                "failure_stage": "download",
                "kind": "cdb",
                "raw_path": "a/masterdata_master_0003.cdb",
                "hash": "09a0933e0a0055cd",
                "content_md5": "not-a-valid-md5",
                "manifest_name": "masterdata_assetmanifest",
                "truth_version": 10071800,
                "size": 0,
                "name": "masterdata_master_0003.cdb",
                "file_filter": "",
                "literal": False,
                "asset_content_profile": BundleContentProfile.ALL.value,
                "error": "corrupt legacy record",
            }
            valid_bundle_record = {
                "source": "cdn",
                "failure_stage": "download",
                "kind": "asset_bundle",
                "raw_path": "a/sample_bundle.unity3d",
                "hash": "1122334455667788",
                "content_md5": _md5(bundle_payload),
                "manifest_name": "a_assetmanifest",
                "truth_version": 10071800,
                "size": len(bundle_payload),
                "name": "sample_bundle.unity3d",
                "file_filter": "",
                "literal": False,
                "asset_content_profile": BundleContentProfile.ALL.value,
                "error": "network error",
            }
            failed_path.write_text(
                json.dumps([bad_cdb_record, valid_bundle_record]),
                encoding="utf-8",
            )

            settings = RuntimeSettings(
                output_dir=str(root),
                enable_convert=False,
                max_workers=1,
            )
            logs: list[tuple[str, str]] = []
            callbacks = DatamineCallbacks(on_log=lambda level, msg: logs.append((level, msg)))

            def _fake_bundle_download(item, *, downloader, mode, quiet):
                del downloader, mode, quiet
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.write_bytes(bundle_payload)
                return "downloaded"

            with (
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch.object(AssetBundle, "download", new=_fake_bundle_download),
            ):
                summary = Dataminer(version=10071800, settings=settings).retry_failed(
                    settings=settings,
                    callbacks=callbacks,
                )

            self.assertEqual(summary.total_targets, 1)
            self.assertEqual(summary.downloaded, 1)
            self.assertEqual(summary.failed_downloads, 0)
            self.assertTrue(
                any(
                    level == "warn" and "Skipping unretryable CDB record" in msg
                    for level, msg in logs
                )
            )
            remaining = Dataminer.load_failed_records(path=failed_path)
            self.assertEqual(len(remaining), 1)
            self.assertEqual(remaining[0]["kind"], "cdb")
            self.assertEqual(remaining[0]["raw_path"], "a/masterdata_master_0003.cdb")

    def test_retry_failed_cdb_never_dispatches_unitypy_or_conversion(self) -> None:
        import UnityPy

        payload = b"opaque raw CDB payload"
        expected_md5 = _md5(payload)
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            failed_path = root / "failed_tasks.json"
            download_record = {
                "source": "cdn",
                "failure_stage": "download",
                "kind": "cdb",
                "raw_path": "a/masterdata_master_0003.cdb",
                "hash": "09a0933e0a0055cd",
                "content_md5": expected_md5,
                "manifest_name": "masterdata_assetmanifest",
                "truth_version": 10071800,
                "size": len(payload),
                "name": "masterdata_master_0003.cdb",
                "file_filter": "",
                "literal": False,
                "asset_content_profile": BundleContentProfile.TEXT_AND_STORY.value,
                "error": "network timeout",
            }
            conversion_record = {
                "source": "cdn",
                "failure_stage": "conversion",
                "kind": "cdb",
                "raw_path": "a/masterdata_master_0004.cdb.sig",
                "hash": "30abb23d2457dca9",
                "content_md5": _md5(b"sig"),
                "manifest_name": "masterdata_assetmanifest",
                "truth_version": 10071800,
                "size": 3,
                "name": "masterdata_master_0004.cdb.sig",
                "file_filter": "",
                "literal": False,
                "asset_content_profile": BundleContentProfile.TEXT_AND_STORY.value,
                "error": "unexpected conversion record",
            }
            failed_path.write_text(
                json.dumps([download_record, conversion_record]),
                encoding="utf-8",
            )

            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode=DownloadMode.SKIP_ANY.value,
                enable_convert=True,
                convert_images=True,
                convert_text=True,
                convert_storydata=True,
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                max_workers=1,
            )
            logs: list[tuple[str, str]] = []
            callbacks = DatamineCallbacks(on_log=lambda level, msg: logs.append((level, msg)))

            def _fake_download(item, *, downloader, mode, quiet):
                del downloader, mode, quiet
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.write_bytes(payload)
                return "downloaded"

            with (
                patch("src.dataminer.runtime_state_path", return_value=failed_path),
                patch("src.dataminer.RobustDownloader", _FakeDownloader),
                patch("src.dataminer.HAS_UNITYPY", False),
                patch.object(
                    UnityPy,
                    "load",
                    side_effect=AssertionError("UnityPy.load must never be called for CDB"),
                ),
                patch.object(
                    AssetBundle,
                    "extract_matching",
                    side_effect=AssertionError("AssetBundle conversion must not run for CDB"),
                ),
                patch.object(CdbFile, "download", new=_fake_download),
            ):
                summary = Dataminer(version=10071800, settings=settings).retry_failed(
                    settings=settings,
                    callbacks=callbacks,
                )

            self.assertEqual(summary.total_targets, 1)
            self.assertEqual(summary.downloaded, 1)
            self.assertEqual(summary.converted, 0)
            self.assertEqual(summary.failed_converts, 0)
            self.assertTrue(
                any(
                    level == "warn" and "Unsupported CDN conversion kind 'cdb'" in msg
                    for level, msg in logs
                )
            )
            remaining = Dataminer.load_failed_records(path=failed_path)
            self.assertEqual(len(remaining), 1)
            self.assertEqual(remaining[0]["failure_stage"], "conversion")


if __name__ == "__main__":
    unittest.main()
