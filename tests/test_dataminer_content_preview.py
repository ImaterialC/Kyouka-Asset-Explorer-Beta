from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.asset_bundle import AssetBundle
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
        )
        image_bundle = AssetBundle(
            "a/image_bundle.unity3d",
            "image-hash",
            200,
            base_dir=root,
        )
        return text_bundle, image_bundle

    def test_cached_nonmatching_bundle_is_removed_before_download_preview(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root),
                asset_content_profile=BundleContentProfile.TEXT_AND_STORY.value,
            )
            index = BundleContentIndex(root / ".kyouka_bundle_index.json")
            index.store(
                "text-hash",
                100,
                "a/text_bundle.unity3d",
                "text_bundle.unity3d",
                BundleContentSummary(text_assets=1),
            )
            index.store(
                "image-hash",
                200,
                "a/image_bundle.unity3d",
                "image_bundle.unity3d",
                BundleContentSummary(image_assets=12),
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


if __name__ == "__main__":
    unittest.main()
