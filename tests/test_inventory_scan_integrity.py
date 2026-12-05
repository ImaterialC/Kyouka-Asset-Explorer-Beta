from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.asset_bundle import AssetBundle
from src.asset_inventory import AssetInventory, INVENTORY_FILENAME, UnityObjectRecord
from src.bundle_content_index import BundleContentSummary
from src.config import RuntimeSettings
from src.dataminer import DatamineSummary, Dataminer


class InventoryScanDigestBindingTests(unittest.TestCase):
    def test_index_bundle_rejects_bytes_that_differ_from_inspected_digest(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bundle_path = root / "bundle.unity3d"
            original = b"original bytes"
            changed = b"changed bytes!"
            self.assertEqual(len(original), len(changed))
            bundle_path.write_bytes(original)
            inventory = AssetInventory(root / INVENTORY_FILENAME)

            with self.assertRaisesRegex(RuntimeError, "changed after inspection"):
                inventory.index_bundle(
                    truth_version=1,
                    manifest_name="assetmanifest",
                    raw_path="a/bundle.unity3d",
                    original_name="bundle.unity3d",
                    pool_token="pool-token",
                    expected_size=len(original),
                    local_path=bundle_path,
                    objects=[UnityObjectRecord(1, "TextAsset", "stale-object")],
                    expected_local_sha256=hashlib.sha256(changed).hexdigest(),
                )

            self.assertEqual(inventory.stats().bundle_count, 0)
            self.assertEqual(inventory.stats().object_count, 0)

    def test_metadata_only_index_does_not_commit_records_if_bundle_changes_during_scan(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(root), enable_convert=False, max_workers=1
            )
            original = b"original bundle bytes"
            changed = b"revised bundle bytes!"
            self.assertEqual(len(original), len(changed))
            bundle = AssetBundle(
                "a/metadata_bundle.unity3d",
                "pool-token",
                len(original),
                base_dir=root,
                manifest_name="assetmanifest",
                truth_version=123456,
            )
            bundle.path.parent.mkdir(parents=True, exist_ok=True)
            bundle.path.write_bytes(original)
            miner = Dataminer(version=123456, settings=settings)
            summary = DatamineSummary()

            def mutate_during_worker(*_args, **_kwargs):
                bundle.path.write_bytes(changed)
                yield (
                    0,
                    (
                        BundleContentSummary(text_assets=1),
                        [UnityObjectRecord(7, "TextAsset", "stale-worker-result")],
                    ),
                    None,
                )

            with patch(
                "src.dataminer._iter_worker_results", side_effect=mutate_during_worker
            ):
                miner._index_asset_inventory_only(
                    [("asset_bundle", bundle)],
                    set(),
                    settings=settings,
                    callbacks=None,
                    cancel_event=None,
                    summary=summary,
                )

            inventory = AssetInventory(root / INVENTORY_FILENAME)
            self.assertEqual(inventory.stats().bundle_count, 0)
            self.assertEqual(inventory.stats().object_count, 0)
            self.assertEqual(summary.asset_inventory_indexed_bundles, 0)
            self.assertEqual(summary.asset_inventory_indexed_objects, 0)
            self.assertEqual(summary.asset_inventory_failures, 1)


if __name__ == "__main__":
    unittest.main()
