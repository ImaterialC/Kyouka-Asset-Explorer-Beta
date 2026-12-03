from __future__ import annotations

import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.asset_bundle import AssetBundle
from src.asset_inventory import (
    AssetInventory,
    INVENTORY_FILENAME,
    UNITY_TEXT_SCAN_VERSION,
    UnityObjectRecord,
    UnityTextField,
)
from src.bundle_content_index import (
    BundleContentIndex,
    BundleContentProfile,
    BundleContentSummary,
)
from src.config import ManifestType, RuntimeSettings
from src.dataminer import Dataminer
from src.manifests.manifest import Manifest


class FakeDownloader:
    def __init__(self, *_args, **_kwargs) -> None:
        self.closed = False
        self.is_cancelled = False

    def close(self) -> None:
        self.closed = True


class DataminerContentPreviewTests(unittest.TestCase):
    def _seed_stale_inventory(
        self,
        root: Path,
        bundle: AssetBundle,
    ) -> AssetInventory:
        inventory = AssetInventory(root / INVENTORY_FILENAME)
        inventory.index_bundle(
            truth_version=bundle.truth_version or 123456,
            manifest_name=bundle.manifest_name,
            raw_path=bundle.raw_path,
            original_name=bundle.original_name,
            content_hash=bundle.hash,
            expected_size=bundle.size,
            local_path=bundle.path,
            objects=[
                UnityObjectRecord(
                    path_id=1,
                    object_type="TextAsset",
                    object_name="old_scanner_text",
                    japanese_texts=(UnityTextField("m_Script", "古い文章"),),
                )
            ],
        )
        connection = sqlite3.connect(inventory.path)
        try:
            connection.execute(
                "UPDATE bundles SET text_scan_version = ? WHERE raw_path = ?",
                (max(0, UNITY_TEXT_SCAN_VERSION - 1), bundle.raw_path),
            )
            connection.commit()
        finally:
            # sqlite3.Connection.__exit__ commits/rolls back but does not close
            # the handle. Windows cannot remove the TemporaryDirectory while
            # this database connection remains open.
            connection.close()
        return inventory

    def _build_manifest(self, root: Path) -> Manifest:
        return Manifest(
            "test_assetmanifest",
            "manifest-hash",
            123456,
            ManifestType.ASSET,
            base_dir=root,
        )

    def _build_bundles(self, root: Path) -> tuple[AssetBundle, AssetBundle]:
        text_bundle = AssetBundle(
            "a/text_bundle.unity3d",
            "text-hash",
            100,
            base_dir=root,
            content_md5="1" * 32,
        )
        image_bundle = AssetBundle(
            "a/image_bundle.unity3d",
            "image-hash",
            200,
            base_dir=root,
            content_md5="2" * 32,
        )
        return text_bundle, image_bundle

    def test_cached_nonmatching_bundle_is_removed_before_download_preview(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
            )
            text_bundle, image_bundle = self._build_bundles(root)
            index = BundleContentIndex(root / ".kyouka_bundle_index.json")
            index.store(
                "text-hash",
                100,
                "a/text_bundle.unity3d",
                "text_bundle.unity3d",
                BundleContentSummary(text_assets=1),
                manifest_content_md5=text_bundle.content_md5,
            )
            index.store(
                "image-hash",
                200,
                "a/image_bundle.unity3d",
                "image_bundle.unity3d",
                BundleContentSummary(image_assets=12),
                manifest_content_md5=image_bundle.content_md5,
            )
            manifest = self._build_manifest(root)
            miner = Dataminer(version=123456, settings=settings)

            with (
                patch("src.dataminer.RobustDownloader", FakeDownloader),
                patch("src.dataminer.HAS_UNITYPY", True),
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                patch.object(
                    Manifest,
                    "get_files",
                    return_value=[text_bundle, image_bundle],
                ),
                patch.object(
                    AssetBundle,
                    "inspect_content",
                    side_effect=AssertionError("cached entries must not be rescanned"),
                ),
            ):
                preview = miner.preview_targets(
                    manifest_filter="assetmanifest",
                    settings=settings,
                )

            self.assertEqual(preview.bundles, [text_bundle])
            self.assertEqual(preview.content_filtered_bundles, 1)
            self.assertEqual(preview.unknown_content_bundles, 0)
            self.assertEqual(preview.unknown_content_skipped, 0)
            self.assertEqual(preview.indexed_local_bundles, 0)

    def test_strict_cache_only_preview_skips_unindexed_bundles(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                skip_unindexed_content_bundles=True,
            )
            text_bundle, image_bundle = self._build_bundles(root)
            manifest = self._build_manifest(root)
            miner = Dataminer(version=123456, settings=settings)

            with (
                patch("src.dataminer.RobustDownloader", FakeDownloader),
                patch("src.dataminer.HAS_UNITYPY", False),
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                patch.object(
                    Manifest,
                    "get_files",
                    return_value=[text_bundle, image_bundle],
                ),
            ):
                preview = miner.preview_targets(
                    manifest_filter="assetmanifest",
                    settings=settings,
                )

            self.assertEqual(preview.bundles, [])
            self.assertEqual(preview.unknown_content_bundles, 0)
            self.assertEqual(preview.unknown_content_skipped, 2)
            self.assertEqual(preview.content_filtered_bundles, 0)

    def test_skip_any_stale_local_bundle_is_not_cached_under_current_hash(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                download_mode="skip_any",
                enable_convert=False,
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
            )
            bundle = AssetBundle(
                "a/stale_bundle.unity3d",
                "current-manifest-hash",
                100,
                base_dir=root,
            )
            bundle.path.parent.mkdir(parents=True)
            bundle.path.write_bytes(b"old")
            miner = Dataminer(version=123456, settings=settings)

            with (
                patch("src.dataminer.RobustDownloader", FakeDownloader),
                patch.object(AssetBundle, "download", return_value="skipped"),
                patch.object(
                    AssetBundle,
                    "inspect_content",
                    side_effect=AssertionError("stale local data must not be indexed"),
                ),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = miner._run_pipeline(
                    bundles=[bundle],
                    sounds=[],
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=1,
                    content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                )

            index = BundleContentIndex(root / ".kyouka_bundle_index.json")
            self.assertTrue(bundle.path.is_file())
            self.assertEqual(bundle.path.read_bytes(), b"old")
            self.assertIsNone(
                index.lookup(
                    "current-manifest-hash",
                    100,
                    "a/stale_bundle.unity3d",
                )
            )
            self.assertEqual(summary.content_scan_failures, 1)
            self.assertEqual(summary.content_filtered_bundles, 0)

    def test_preview_never_inspects_same_size_local_bytes_with_wrong_manifest_md5(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
            )
            manifest = self._build_manifest(root)
            current_bytes = b"new payload"
            stale_bytes = b"old payload"
            self.assertEqual(len(current_bytes), len(stale_bytes))
            bundle = AssetBundle(
                "a/stale_same_size.unity3d",
                "same-pool-token",
                len(current_bytes),
                base_dir=root,
                manifest_name=manifest.name,
                truth_version=123456,
                content_md5=hashlib.md5(current_bytes).hexdigest(),
            )
            bundle.path.parent.mkdir(parents=True, exist_ok=True)
            bundle.path.write_bytes(stale_bytes)
            miner = Dataminer(version=123456, settings=settings)

            with (
                patch("src.dataminer.RobustDownloader", FakeDownloader),
                patch("src.dataminer.HAS_UNITYPY", True),
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                patch.object(Manifest, "get_files", return_value=[bundle]),
                patch.object(
                    AssetBundle,
                    "inspect_bundle_details",
                    side_effect=AssertionError("manifest-MD5 mismatch must block inspection"),
                ) as inspect,
            ):
                preview = miner.preview_targets(
                    manifest_filter="assetmanifest",
                    settings=settings,
                )

            inspect.assert_not_called()
            self.assertEqual(preview.bundles, [bundle])
            self.assertEqual(preview.unknown_content_bundles, 1)
            cached = BundleContentIndex(root / ".kyouka_bundle_index.json")
            self.assertIsNone(
                cached.lookup(
                    bundle.hash,
                    bundle.size,
                    bundle.raw_path,
                    manifest_content_md5=bundle.content_md5,
                )
            )

    def test_preview_cache_miss_on_changed_manifest_md5_for_same_path_token_and_size(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
            )
            manifest = self._build_manifest(root)
            old_bytes = b"o" * 100
            current_bytes = b"n" * 100
            bundle = AssetBundle(
                "a/revised_bundle.unity3d",
                "unchanged-pool-token",
                len(current_bytes),
                base_dir=root,
                manifest_name=manifest.name,
                truth_version=123456,
                content_md5=hashlib.md5(current_bytes).hexdigest(),
            )
            bundle.path.parent.mkdir(parents=True, exist_ok=True)
            bundle.path.write_bytes(current_bytes)
            content_index = BundleContentIndex(root / ".kyouka_bundle_index.json")
            content_index.store(
                bundle.hash,
                bundle.size,
                bundle.raw_path,
                bundle.name,
                BundleContentSummary(image_assets=1),
                manifest_content_md5=hashlib.md5(old_bytes).hexdigest(),
            )
            content_index.save()
            miner = Dataminer(version=123456, settings=settings)

            with (
                patch("src.dataminer.RobustDownloader", FakeDownloader),
                patch("src.dataminer.HAS_UNITYPY", True),
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                patch.object(Manifest, "get_files", return_value=[bundle]),
                patch.object(
                    AssetBundle,
                    "inspect_bundle_details",
                    return_value=(BundleContentSummary(text_assets=1), []),
                ) as inspect,
            ):
                preview = miner.preview_targets(
                    manifest_filter="assetmanifest",
                    settings=settings,
                )

            inspect.assert_called_once()
            self.assertEqual(preview.bundles, [bundle])
            refreshed = BundleContentIndex(root / ".kyouka_bundle_index.json")
            self.assertEqual(
                refreshed.lookup(
                    bundle.hash,
                    bundle.size,
                    bundle.raw_path,
                    manifest_content_md5=bundle.content_md5,
                ).text_assets,
                1,
            )

    def test_preview_reindexes_existing_bundle_after_text_scanner_upgrade(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
            )
            manifest = self._build_manifest(root)
            bundle = AssetBundle(
                "a/text_bundle.unity3d",
                "text-hash",
                100,
                base_dir=root,
                manifest_name=manifest.name,
                truth_version=123456,
                content_md5=hashlib.md5(b"x" * 100).hexdigest(),
            )
            bundle.path.parent.mkdir(parents=True, exist_ok=True)
            bundle.path.write_bytes(b"x" * bundle.size)
            inventory = self._seed_stale_inventory(root, bundle)

            # The profile cache is current, so the preview must inspect only
            # because the richer Unity text inventory's scanner version is stale.
            content_index = BundleContentIndex(root / ".kyouka_bundle_index.json")
            cached_summary = BundleContentSummary(image_assets=1)
            content_index.store(
                bundle.hash,
                bundle.size,
                bundle.raw_path,
                bundle.name,
                cached_summary,
                manifest_content_md5=bundle.content_md5,
            )
            content_index.save()

            new_objects = [
                UnityObjectRecord(
                    path_id=2,
                    object_type="TextAsset",
                    object_name="new_scanner_text",
                    japanese_texts=(UnityTextField("m_Script", "新しい文章"),),
                )
            ]
            miner = Dataminer(version=123456, settings=settings)
            with (
                patch("src.dataminer.RobustDownloader", FakeDownloader),
                patch("src.dataminer.HAS_UNITYPY", True),
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                patch.object(Manifest, "get_files", return_value=[bundle]),
                patch.object(
                    AssetBundle,
                    "inspect_bundle_details",
                    return_value=(BundleContentSummary(text_assets=1), new_objects),
                ) as inspect,
            ):
                preview = miner.preview_targets(
                    manifest_filter="assetmanifest",
                    settings=settings,
                )

            inspect.assert_called_once()
            self.assertEqual(preview.bundles, [bundle])
            self.assertEqual(preview.asset_inventory_indexed_bundles, 1)
            refreshed_index = BundleContentIndex(root / ".kyouka_bundle_index.json")
            self.assertEqual(
                refreshed_index.lookup(
                    bundle.hash,
                    bundle.size,
                    bundle.raw_path,
                    manifest_content_md5=bundle.content_md5,
                ).text_assets,
                1,
            )
            self.assertTrue(
                inventory.has_current_text_scan(
                    truth_version=123456,
                    manifest_name=manifest.name,
                    raw_path=bundle.raw_path,
                    content_hash=bundle.hash,
                    manifest_content_md5=bundle.content_md5,
                    expected_size=bundle.size,
                )
            )
            self.assertEqual(inventory.search_japanese_text("古い文章"), [])
            self.assertEqual(
                [row["source_text"] for row in inventory.search_japanese_text("新しい文章")],
                ["新しい文章"],
            )

    def test_content_pipeline_replaces_stale_nonmatching_cache_and_keeps_new_download(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                enable_convert=False,
                max_workers=1,
            )
            manifest = self._build_manifest(root)
            bundle = AssetBundle(
                "a/text_bundle.unity3d",
                "text-hash",
                100,
                base_dir=root,
                manifest_name=manifest.name,
                truth_version=123456,
                content_md5=hashlib.md5(b"x" * 100).hexdigest(),
            )
            bundle.path.parent.mkdir(parents=True, exist_ok=True)
            bundle.path.write_bytes(b"x" * bundle.size)
            inventory = self._seed_stale_inventory(root, bundle)

            content_index = BundleContentIndex(root / ".kyouka_bundle_index.json")
            cached_summary = BundleContentSummary(image_assets=1)
            content_index.store(
                bundle.hash,
                bundle.size,
                bundle.raw_path,
                bundle.name,
                cached_summary,
                manifest_content_md5=bundle.content_md5,
            )
            content_index.save()

            new_objects = [
                UnityObjectRecord(
                    path_id=3,
                    object_type="TextAsset",
                    object_name="pipeline_new_text",
                    japanese_texts=(UnityTextField("m_Script", "更新後の文章"),),
                )
            ]

            def fake_worker_results(_worker, jobs, **_kwargs):
                for index, _job in enumerate(jobs):
                    yield index, (BundleContentSummary(text_assets=1), new_objects), None

            def fake_download(item, **_kwargs):
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.write_bytes(b"x" * item.size)
                return "downloaded"

            miner = Dataminer(version=123456, settings=settings)
            with (
                patch("src.dataminer.RobustDownloader", FakeDownloader),
                patch.object(AssetBundle, "download", new=fake_download),
                patch("src.dataminer._iter_worker_results", side_effect=fake_worker_results),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = miner._run_pipeline(
                    bundles=[bundle],
                    sounds=[],
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=1,
                    content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                )

            self.assertEqual(summary.asset_inventory_indexed_bundles, 1)
            self.assertEqual(summary.asset_inventory_indexed_objects, 1)
            self.assertEqual(summary.content_filtered_bundles, 0)
            self.assertTrue(bundle.path.is_file())
            self.assertEqual(bundle.path.read_bytes(), b"x" * bundle.size)
            refreshed_index = BundleContentIndex(root / ".kyouka_bundle_index.json")
            self.assertEqual(
                refreshed_index.lookup(
                    bundle.hash,
                    bundle.size,
                    bundle.raw_path,
                    manifest_content_md5=bundle.content_md5,
                ).text_assets,
                1,
            )
            self.assertTrue(
                inventory.has_current_text_scan(
                    truth_version=123456,
                    manifest_name=manifest.name,
                    raw_path=bundle.raw_path,
                    content_hash=bundle.hash,
                    manifest_content_md5=bundle.content_md5,
                    expected_size=bundle.size,
                )
            )
            self.assertEqual(inventory.search_japanese_text("古い文章"), [])
            self.assertEqual(
                [row["source_text"] for row in inventory.search_japanese_text("更新後の文章")],
                ["更新後の文章"],
            )

    def test_content_pipeline_keeps_download_when_local_md5_fails_before_removal(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                enable_convert=False,
                max_workers=1,
            )
            manifest = self._build_manifest(root)
            current_bytes = b"current CDN payload"
            stale_bytes = b"stale local payload"
            self.assertEqual(len(current_bytes), len(stale_bytes))
            bundle = AssetBundle(
                "a/stale_download.unity3d",
                "stable-pool-token",
                len(current_bytes),
                base_dir=root,
                manifest_name=manifest.name,
                truth_version=123456,
                content_md5=hashlib.md5(current_bytes).hexdigest(),
            )
            bundle.path.parent.mkdir(parents=True, exist_ok=True)
            bundle.path.write_bytes(stale_bytes)
            content_index = BundleContentIndex(root / ".kyouka_bundle_index.json")
            content_index.store(
                bundle.hash,
                bundle.size,
                bundle.raw_path,
                bundle.name,
                BundleContentSummary(image_assets=1),
                manifest_content_md5=bundle.content_md5,
            )
            content_index.save()
            miner = Dataminer(version=123456, settings=settings)

            with (
                patch("src.dataminer.RobustDownloader", FakeDownloader),
                patch.object(AssetBundle, "download", return_value="downloaded"),
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                patch.object(Manifest, "get_files", return_value=[bundle]),
                patch.object(Dataminer, "_save_failed_records"),
            ):
                summary = miner._run_pipeline(
                    bundles=[bundle],
                    sounds=[],
                    movies=[],
                    file_filter="",
                    literal=False,
                    settings=settings,
                    workers=1,
                    content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                )

            self.assertTrue(bundle.path.is_file())
            self.assertEqual(bundle.path.read_bytes(), stale_bytes)
            self.assertEqual(summary.content_filtered_bundles, 0)
            self.assertGreater(summary.content_scan_failures, 0)

    def test_first_use_preview_queues_unknown_bundles_for_one_time_scan(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
                skip_unindexed_content_bundles=False,
            )
            text_bundle, image_bundle = self._build_bundles(root)
            manifest = self._build_manifest(root)
            miner = Dataminer(version=123456, settings=settings)

            with (
                patch("src.dataminer.RobustDownloader", FakeDownloader),
                patch("src.dataminer.HAS_UNITYPY", True),
                patch.object(Dataminer, "get_manifests", return_value=[manifest]),
                patch.object(
                    Manifest,
                    "get_files",
                    return_value=[text_bundle, image_bundle],
                ),
            ):
                preview = miner.preview_targets(
                    manifest_filter="assetmanifest",
                    settings=settings,
                )

            self.assertEqual(preview.bundles, [text_bundle, image_bundle])
            self.assertEqual(preview.unknown_content_bundles, 2)
            self.assertEqual(preview.unknown_content_skipped, 0)
            self.assertEqual(preview.content_filtered_bundles, 0)



class BundleInspectionWorkerPolicyTests(unittest.TestCase):
    def test_bundle_inspection_worker_count_has_independent_safety_cap(self) -> None:
        from src.dataminer import (
            MAX_BUNDLE_INSPECTION_WORKERS,
            _bundle_inspection_worker_count,
        )

        with patch("src.dataminer._conversion_worker_count", return_value=12):
            self.assertEqual(
                _bundle_inspection_worker_count(object(), task_count=100),
                MAX_BUNDLE_INSPECTION_WORKERS,
            )

        with patch("src.dataminer._conversion_worker_count", return_value=1):
            self.assertEqual(_bundle_inspection_worker_count(object(), task_count=100), 1)


if __name__ == "__main__":
    unittest.main()
