from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.asset_inventory import AssetInventory, UnityObjectRecord


class AssetInventoryTests(unittest.TestCase):
    def test_indexes_and_searches_object_metadata_with_cdn_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            database_path = root / ".kyouka_asset_inventory.sqlite3"
            local_path = root / "a" / "storydata" / "assetbundle" / "storydata_1001001.unity3d"
            inventory = AssetInventory(database_path)

            indexed = inventory.index_bundle(
                truth_version=123456,
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata_1001001.unity3d",
                original_name="storydata_1001001.unity3d",
                content_hash="ABCDEF1234",
                expected_size=4096,
                local_path=local_path,
                objects=[
                    UnityObjectRecord(
                        101,
                        "TextAsset",
                        "storydata_1001001",
                        "assets/_elementsresources/resources/a/story/storydata_1001001",
                    ),
                    UnityObjectRecord(
                        202,
                        "MonoBehaviour",
                        "story_label_component",
                        "assets/resources/story/story_label_component",
                        "Type tree unavailable",
                    ),
                ],
            )

            self.assertEqual(indexed, 2)
            self.assertEqual(inventory.stats().bundle_count, 1)
            self.assertEqual(inventory.stats().object_count, 2)

            # A bundle-name match intentionally returns every object in that bundle.
            bundle_results = inventory.search_objects("storydata_1001001")
            self.assertEqual(len(bundle_results), 2)

            results = inventory.search_objects(
                "storydata_1001001", object_type="TextAsset"
            )
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["truth_version"], 123456)
            self.assertEqual(results[0]["manifest_name"], "storydata2_assetmanifest")
            self.assertEqual(results[0]["raw_path"], "a/storydata_1001001.unity3d")
            self.assertEqual(results[0]["original_name"], "storydata_1001001.unity3d")
            self.assertEqual(results[0]["content_hash"], "abcdef1234")
            self.assertEqual(results[0]["path_id"], 101)
            self.assertEqual(results[0]["object_type"], "TextAsset")

            script_results = inventory.search_objects(
                "story_label", object_type="MonoBehaviour"
            )
            self.assertEqual(len(script_results), 1)
            self.assertEqual(script_results[0]["name_error"], "Type tree unavailable")

            exact_bundle = inventory.list_bundle_objects(
                raw_path="a/storydata_1001001.unity3d",
                manifest_name="storydata2_assetmanifest",
                truth_version=123456,
            )
            self.assertEqual(len(exact_bundle), 2)

    def test_reindexing_replaces_stale_object_rows_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / "inventory.sqlite3")
            bundle = {
                "truth_version": 100,
                "manifest_name": "assetmanifest",
                "raw_path": "a/unit_100101.unity3d",
                "original_name": "unit_100101.unity3d",
                "content_hash": "same-hash",
                "expected_size": 1000,
                "local_path": root / "unit_100101.unity3d",
            }

            inventory.index_bundle(
                **bundle,
                objects=[
                    UnityObjectRecord(1, "TextAsset", "old_label"),
                    UnityObjectRecord(2, "Texture2D", "old_icon"),
                ],
            )
            inventory.index_bundle(
                **bundle,
                objects=[UnityObjectRecord(3, "TextAsset", "new_label")],
            )

            self.assertEqual(inventory.stats().bundle_count, 1)
            self.assertEqual(inventory.stats().object_count, 1)
            self.assertEqual(
                [row["object_name"] for row in inventory.search_objects("label")],
                ["new_label"],
            )
            self.assertEqual(inventory.search_objects("old_"), [])

    def test_same_bundle_basename_in_different_paths_remains_distinct(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / "inventory.sqlite3")

            for raw_path, content_hash, object_name in (
                ("a/unit/assetbundle/same.unity3d", "hash-a", "unit_label_a"),
                ("a/event/assetbundle/same.unity3d", "hash-b", "event_label_b"),
            ):
                inventory.index_bundle(
                    truth_version=123,
                    manifest_name="assetmanifest",
                    raw_path=raw_path,
                    original_name="same.unity3d",
                    content_hash=content_hash,
                    expected_size=100,
                    local_path=root / raw_path,
                    objects=[UnityObjectRecord(1, "TextAsset", object_name)],
                )

            results = inventory.search_objects("same.unity3d")
            self.assertEqual(len(results), 2)
            self.assertEqual(
                {row["raw_path"] for row in results},
                {
                    "a/unit/assetbundle/same.unity3d",
                    "a/event/assetbundle/same.unity3d",
                },
            )

    def test_search_treats_sql_wildcards_as_literal_characters(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / "inventory.sqlite3")
            inventory.index_bundle(
                truth_version=1,
                manifest_name="assetmanifest",
                raw_path="a/test.unity3d",
                original_name="test.unity3d",
                content_hash="hash",
                expected_size=10,
                local_path=root / "test.unity3d",
                objects=[
                    UnityObjectRecord(1, "TextAsset", "label_100%"),
                    UnityObjectRecord(2, "TextAsset", "labelX100Y"),
                ],
            )

            self.assertEqual(
                [row["object_name"] for row in inventory.search_objects("%")],
                ["label_100%"],
            )
            self.assertEqual(
                [row["object_name"] for row in inventory.search_objects("_100")],
                ["label_100%"],
            )

    def test_rejects_a_database_created_with_a_newer_schema(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "future.sqlite3"
            connection = sqlite3.connect(path)
            try:
                connection.execute("PRAGMA user_version = 99")
                connection.commit()
            finally:
                connection.close()

            with self.assertRaisesRegex(RuntimeError, "newer application version"):
                AssetInventory(path)


if __name__ == "__main__":
    unittest.main()
