from __future__ import annotations

import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from src.asset_inventory import (
    LEGACY_MIGRATION_BATCH_SIZE,
    UNITY_TEXT_SCAN_VERSION,
    AssetInventory,
    UnityObjectRecord,
    UnityTextField,
    _iter_cursor_batches,
)


@contextmanager
def _sqlite_connection(path: Path):
    """Commit test writes and always release the SQLite file handle (Windows-safe)."""
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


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

    def test_stores_pool_token_manifest_md5_and_actual_local_hashes_separately(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw_bytes = b"storydata raw"
            local_path = root / "storydata.unity3d"
            local_path.write_bytes(raw_bytes)
            inventory = AssetInventory(root / "inventory.sqlite3")

            inventory.index_bundle(
                truth_version=123456,
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata.unity3d",
                original_name="storydata.unity3d",
                pool_token="CDN-Pool-Token",
                manifest_content_md5=hashlib.md5(raw_bytes).hexdigest(),
                expected_size=len(raw_bytes),
                local_path=local_path,
                objects=[UnityObjectRecord(77, "TextAsset", "storydata_label")],
            )

            with _sqlite_connection(inventory.path) as connection:
                row = connection.execute("SELECT * FROM bundles").fetchone()

            self.assertEqual(row["pool_token"], "cdn-pool-token")
            self.assertEqual(row["manifest_content_md5"], hashlib.md5(raw_bytes).hexdigest())
            self.assertEqual(row["expected_size"], len(raw_bytes))
            self.assertEqual(row["actual_size"], len(raw_bytes))
            self.assertEqual(row["local_md5"], hashlib.md5(raw_bytes).hexdigest())
            self.assertEqual(row["local_sha256"], hashlib.sha256(raw_bytes).hexdigest())

            # The compatibility alias remains available to older read callers,
            # but it means the pool token, never the byte-level digest.
            result = inventory.search_objects("storydata_label")[0]
            self.assertEqual(result["pool_token"], "cdn-pool-token")
            self.assertEqual(result["content_hash"], "cdn-pool-token")
            self.assertEqual(result["manifest_content_md5"], hashlib.md5(raw_bytes).hexdigest())
            self.assertEqual(result["local_sha256"], hashlib.sha256(raw_bytes).hexdigest())

            self.assertFalse(
                inventory.contains_bundle(
                    truth_version=123456,
                    manifest_name="storydata2_assetmanifest",
                    raw_path="a/storydata.unity3d",
                    pool_token="cdn-pool-token",
                    manifest_content_md5="0" * 32,
                    expected_size=len(raw_bytes),
                )
            )
            self.assertFalse(
                inventory.has_current_text_scan(
                    truth_version=123456,
                    manifest_name="storydata2_assetmanifest",
                    raw_path="a/storydata.unity3d",
                    pool_token="cdn-pool-token",
                    manifest_content_md5="0" * 32,
                    expected_size=len(raw_bytes),
                )
            )

    def test_same_size_local_bundle_mutation_invalidates_inventory_and_text_scan(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            local_path = root / "bundle.unity3d"
            original = b"ORIGINAL-BUNDLE"
            changed = b"CHANGED--BUNDLE"
            self.assertEqual(len(original), len(changed))
            local_path.write_bytes(original)
            inventory = AssetInventory(root / "inventory.sqlite3")
            identity = dict(truth_version=99, manifest_name="unit2_assetmanifest",
                raw_path="a/bundle.unity3d", pool_token="stable-pool-token",
                expected_size=len(original))
            inventory.index_bundle(**identity, original_name="bundle.unity3d",
                local_path=local_path, objects=[UnityObjectRecord(1, "TextAsset", "original_object")])
            original_sha = hashlib.sha256(original).hexdigest()
            self.assertTrue(inventory.contains_bundle(**identity, local_sha256=original_sha))
            self.assertTrue(inventory.has_current_text_scan(**identity, local_sha256=original_sha))
            local_path.write_bytes(changed)
            changed_sha = hashlib.sha256(changed).hexdigest()
            self.assertNotEqual(original_sha, changed_sha)
            self.assertFalse(inventory.contains_bundle(**identity, local_sha256=changed_sha))
            self.assertFalse(inventory.has_current_text_scan(**identity, local_sha256=changed_sha))
            self.assertFalse(inventory.contains_bundle(**identity, local_sha256=""))
            self.assertFalse(inventory.has_current_text_scan(**identity, local_sha256=""))

    def test_inventory_local_digest_mismatch_invalidates_even_with_manifest_md5(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            local_path = root / "bundle.unity3d"
            original, changed = b"MANIFEST-ORIGINAL", b"MANIFEST-CHANGED!"
            self.assertEqual(len(original), len(changed))
            local_path.write_bytes(original)
            inventory = AssetInventory(root / "inventory.sqlite3")
            identity = dict(truth_version=100, manifest_name="unit2_assetmanifest",
                raw_path="a/bundle.unity3d", pool_token="stable-pool-token",
                manifest_content_md5=hashlib.md5(original).hexdigest(),
                expected_size=len(original))
            inventory.index_bundle(**identity, original_name="bundle.unity3d",
                local_path=local_path, objects=[UnityObjectRecord(1, "TextAsset", "original_object")])
            local_path.write_bytes(changed)
            changed_sha = hashlib.sha256(changed).hexdigest()
            self.assertFalse(inventory.contains_bundle(**identity, local_sha256=changed_sha))
            self.assertFalse(inventory.has_current_text_scan(**identity, local_sha256=changed_sha))

    def test_manifest_digest_requires_local_file_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / "inventory.sqlite3")
            with self.assertRaisesRegex(FileNotFoundError, "local bundle is missing"):
                inventory.index_bundle(
                    truth_version=1,
                    manifest_name="storydata2_assetmanifest",
                    raw_path="a/missing.unity3d",
                    original_name="missing.unity3d",
                    pool_token="pool-token",
                    manifest_content_md5="a" * 32,
                    expected_size=10,
                    local_path=root / "missing.unity3d",
                    objects=[UnityObjectRecord(1, "TextAsset", "must_not_index")],
                )
            self.assertEqual(inventory.stats().bundle_count, 0)
            self.assertEqual(inventory.stats().object_count, 0)

    def test_manifest_md5_mismatch_does_not_replace_existing_inventory_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            local_path = root / "bundle.unity3d"
            original_bytes = b"ORIGINAL"
            changed_bytes = b"REVISED!"
            self.assertEqual(len(original_bytes), len(changed_bytes))
            local_path.write_bytes(original_bytes)
            inventory = AssetInventory(root / "inventory.sqlite3")
            manifest_md5 = hashlib.md5(original_bytes).hexdigest()

            inventory.index_bundle(
                truth_version=456,
                manifest_name="unit2_assetmanifest",
                raw_path="a/bundle.unity3d",
                original_name="bundle.unity3d",
                pool_token="same-pool-token",
                manifest_content_md5=manifest_md5,
                expected_size=len(original_bytes),
                local_path=local_path,
                objects=[UnityObjectRecord(1, "TextAsset", "original_index")],
            )
            local_path.write_bytes(changed_bytes)

            with self.assertRaisesRegex(ValueError, "MD5 does not match"):
                inventory.index_bundle(
                    truth_version=456,
                    manifest_name="unit2_assetmanifest",
                    raw_path="a/bundle.unity3d",
                    original_name="bundle.unity3d",
                    pool_token="same-pool-token",
                    manifest_content_md5=manifest_md5,
                    expected_size=len(original_bytes),
                    local_path=local_path,
                    objects=[UnityObjectRecord(2, "TextAsset", "corrupted_reindex")],
                )

            # Integrity is checked before the inventory transaction replaces
            # object rows, so the previous successful scan remains intact.
            self.assertEqual(
                [row["object_name"] for row in inventory.search_objects("bundle.unity3d")],
                ["original_index"],
            )

    def test_duplicate_cab_path_ids_have_distinct_entries(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inventory = AssetInventory(root / "inventory.sqlite3")
            record = UnityObjectRecord(
                path_id=7, object_type="TextAsset",
                japanese_texts=(UnityTextField("m_Script", "\u30ad"),),
            )
            inventory.index_bundle(
                truth_version=1, manifest_name="m", raw_path="a/sample",
                original_name="sample", content_hash="token", expected_size=4,
                local_path=root / "sample", objects=[record, record],
            )
            entries = list(inventory.iter_japanese_text_entries())
            self.assertEqual(len({entry["entry_id"] for entry in entries}), 2)

    def test_indexes_and_exports_japanese_fields_with_exact_unity_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / "inventory.sqlite3")
            inventory.index_bundle(
                truth_version=987654,
                manifest_name="unit2_assetmanifest",
                raw_path="a/unit_chara_100101.unity3d",
                original_name="unit_chara_100101.unity3d",
                content_hash="bundle-hash",
                expected_size=8192,
                local_path=root / "unit_chara_100101.unity3d",
                objects=[
                    UnityObjectRecord(
                        path_id=3001,
                        object_type="MonoBehaviour",
                        object_name="unit_skill_label",
                        container="assets/resources/unit/unit_skill_label",
                        script_name="UnitSkillLabel",
                        script_namespace="Game.Localization",
                        script_assembly="Assembly-CSharp",
                        japanese_texts=(
                            UnityTextField("m_Data.labels[0].text", "\u30d2\u30e8\u30ea\u306e\u30b9\u30ad\u30eb"),
                            UnityTextField("m_Data.labels[1].text", "\u7269\u7406\u30c0\u30e1\u30fc\u30b8"),
                        ),
                    )
                ],
            )

            stats = inventory.stats()
            self.assertEqual(stats.bundle_count, 1)
            self.assertEqual(stats.object_count, 1)
            self.assertEqual(stats.japanese_text_count, 2)
            self.assertTrue(
                inventory.has_current_text_scan(
                    truth_version=987654,
                    manifest_name="unit2_assetmanifest",
                    raw_path="a/unit_chara_100101.unity3d",
                    content_hash="bundle-hash",
                    expected_size=8192,
                )
            )

            object_row = inventory.search_objects("UnitSkillLabel")[0]
            self.assertEqual(object_row["script_name"], "UnitSkillLabel")
            self.assertEqual(object_row["script_namespace"], "Game.Localization")
            self.assertEqual(object_row["script_assembly"], "Assembly-CSharp")
            self.assertEqual(object_row["japanese_text_count"], 2)

            results = inventory.search_japanese_text("\u7269\u7406")
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["field_path"], "m_Data.labels[1].text")
            self.assertEqual(results[0]["source_text"], "\u7269\u7406\u30c0\u30e1\u30fc\u30b8")
            self.assertEqual(results[0]["path_id"], 3001)
            self.assertEqual(results[0]["raw_path"], "a/unit_chara_100101.unity3d")

            entries = list(inventory.iter_japanese_text_entries(batch_size=1))
            self.assertEqual(len(entries), 2)
            self.assertEqual(
                {entry["field_path"] for entry in entries},
                {"m_Data.labels[0].text", "m_Data.labels[1].text"},
            )
            self.assertTrue(all(entry["source_table"] == "unity_assetbundle" for entry in entries))
            self.assertTrue(all(entry["translation"] == "" for entry in entries))
            self.assertTrue(
                all(entry["context"]["path_id"] == 3001 for entry in entries)
            )
            self.assertTrue(all(entry["entry_id"] for entry in entries))

    def test_v1_inventory_migrates_without_losing_existing_bundle_objects(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "legacy_inventory.sqlite3"
            connection = sqlite3.connect(path)
            try:
                connection.executescript(
                    """
                    CREATE TABLE bundles (
                        bundle_id INTEGER PRIMARY KEY,
                        truth_version INTEGER NOT NULL DEFAULT 0,
                        manifest_name TEXT NOT NULL DEFAULT '',
                        raw_path TEXT NOT NULL,
                        original_name TEXT NOT NULL,
                        content_hash TEXT NOT NULL DEFAULT '',
                        expected_size INTEGER NOT NULL DEFAULT 0,
                        local_path TEXT NOT NULL,
                        indexed_at TEXT NOT NULL,
                        UNIQUE (truth_version, manifest_name, raw_path, content_hash)
                    );
                    CREATE TABLE unity_objects (
                        object_id INTEGER PRIMARY KEY,
                        bundle_id INTEGER NOT NULL REFERENCES bundles(bundle_id) ON DELETE CASCADE,
                        path_id INTEGER NOT NULL,
                        object_type TEXT NOT NULL,
                        object_name TEXT NOT NULL DEFAULT '',
                        container TEXT NOT NULL DEFAULT '',
                        name_error TEXT NOT NULL DEFAULT '',
                        UNIQUE (bundle_id, path_id, object_type)
                    );
                    INSERT INTO bundles VALUES
                        (1, 100, 'assetmanifest', 'a/unit_100101.unity3d',
                         'unit_100101.unity3d', 'old-hash', 500,
                         'C:/assets/unit_100101.unity3d', '2026-01-01T00:00:00+00:00');
                    INSERT INTO unity_objects VALUES
                        (1, 1, 101, 'TextAsset', 'old_label', 'assets/old_label', '');
                    PRAGMA user_version = 1;
                    """
                )
                connection.commit()
            finally:
                connection.close()

            inventory = AssetInventory(path)

            self.assertEqual(inventory.stats().bundle_count, 1)
            self.assertEqual(inventory.stats().object_count, 1)
            self.assertEqual(
                inventory.search_objects("old_label")[0]["object_name"],
                "old_label",
            )
            with _sqlite_connection(path) as upgraded:
                self.assertEqual(upgraded.execute("PRAGMA user_version").fetchone()[0], 8)
                columns = {
                    row[1] for row in upgraded.execute("PRAGMA table_info(unity_objects)")
                }
                bundle_columns = {
                    row[1] for row in upgraded.execute("PRAGMA table_info(bundles)")
                }
            self.assertIn("script_name", columns)
            self.assertIn("script_namespace", columns)
            self.assertIn("script_assembly", columns)
            self.assertIn("content_parser", columns)
            self.assertIn("text_truncated", columns)
            self.assertIn("text_truncation_reason", columns)
            self.assertIn("payload_kind", columns)
            self.assertIn("text_scan_status", bundle_columns)
            self.assertIn("text_bounds_profile", bundle_columns)
            self.assertIn("content_parse_status", columns)
            self.assertIn("content_parse_error", columns)
            self.assertIn("object_index", columns)
            self.assertIn("text_scan_version", bundle_columns)
            self.assertIn("pool_token", bundle_columns)
            self.assertIn("manifest_content_md5", bundle_columns)
            self.assertIn("local_sha256", bundle_columns)
            with _sqlite_connection(path) as migrated:
                bundle_row = migrated.execute(
                    "SELECT pool_token, manifest_content_md5 FROM bundles WHERE bundle_id = 1"
                ).fetchone()
            self.assertEqual(bundle_row["pool_token"], "old-hash")
            self.assertEqual(bundle_row["manifest_content_md5"], "")
            self.assertNotIn("content_hash", bundle_columns)

            # Legacy v1 data is preserved, but it is explicitly marked for a
            # new text pass rather than considered complete after migration.
            self.assertFalse(
                inventory.has_current_text_scan(
                    truth_version=100,
                    manifest_name="assetmanifest",
                    raw_path="a/unit_100101.unity3d",
                    content_hash="old-hash",
                    expected_size=500,
                )
            )
            inventory.index_bundle(
                truth_version=100,
                manifest_name="assetmanifest",
                raw_path="a/unit_100101.unity3d",
                original_name="unit_100101.unity3d",
                content_hash="old-hash",
                expected_size=500,
                local_path=Path("C:/assets/unit_100101.unity3d"),
                objects=[
                    UnityObjectRecord(
                        101,
                        "TextAsset",
                        "old_label",
                        japanese_texts=(
                            UnityTextField("m_Script", "\u53e4\u3044\u30e9\u30d9\u30eb"),
                        ),
                    )
                ],
            )
            self.assertTrue(
                inventory.has_current_text_scan(
                    truth_version=100,
                    manifest_name="assetmanifest",
                    raw_path="a/unit_100101.unity3d",
                    content_hash="old-hash",
                    expected_size=500,
                )
            )
            self.assertEqual(inventory.stats().japanese_text_count, 1)

    def test_v3_inventory_migration_preserves_existing_japanese_text_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "legacy_v3_inventory.sqlite3"
            connection = sqlite3.connect(path)
            try:
                connection.executescript(
                    """
                    CREATE TABLE bundles (
                        bundle_id INTEGER PRIMARY KEY,
                        truth_version INTEGER NOT NULL DEFAULT 0,
                        manifest_name TEXT NOT NULL DEFAULT '',
                        raw_path TEXT NOT NULL,
                        original_name TEXT NOT NULL,
                        content_hash TEXT NOT NULL DEFAULT '',
                        expected_size INTEGER NOT NULL DEFAULT 0,
                        local_path TEXT NOT NULL,
                        indexed_at TEXT NOT NULL,
                        text_scan_version INTEGER NOT NULL DEFAULT 1,
                        UNIQUE (truth_version, manifest_name, raw_path, content_hash)
                    );
                    CREATE TABLE unity_objects (
                        object_id INTEGER PRIMARY KEY,
                        bundle_id INTEGER NOT NULL REFERENCES bundles(bundle_id) ON DELETE CASCADE,
                        path_id INTEGER NOT NULL,
                        object_type TEXT NOT NULL,
                        object_name TEXT NOT NULL DEFAULT '',
                        container TEXT NOT NULL DEFAULT '',
                        name_error TEXT NOT NULL DEFAULT '',
                        script_name TEXT NOT NULL DEFAULT '',
                        script_namespace TEXT NOT NULL DEFAULT '',
                        script_assembly TEXT NOT NULL DEFAULT '',
                        UNIQUE (bundle_id, path_id, object_type)
                    );
                    CREATE TABLE unity_object_texts (
                        text_id INTEGER PRIMARY KEY,
                        object_id INTEGER NOT NULL REFERENCES unity_objects(object_id) ON DELETE CASCADE,
                        field_path TEXT NOT NULL,
                        source_text TEXT NOT NULL,
                        UNIQUE (object_id, field_path, source_text)
                    );
                    INSERT INTO bundles VALUES
                        (1, 100, 'assetmanifest', 'a/legacy.unity3d',
                         'legacy.unity3d', 'legacy-hash', 500,
                         'C:/assets/legacy.unity3d', '2026-01-01T00:00:00+00:00', 1);
                    INSERT INTO unity_objects VALUES
                        (1, 1, 77, 'TextAsset', 'legacy_text', 'assets/legacy_text', '',
                         '', '', '');
                    INSERT INTO unity_object_texts VALUES
                        (1, 1, 'm_Script', '\u53e4\u3044\u6587\u7ae0');
                    PRAGMA user_version = 3;
                    """
                )
                connection.commit()
            finally:
                connection.close()

            inventory = AssetInventory(path)

            self.assertEqual(inventory.stats().object_count, 1)
            self.assertEqual(inventory.stats().japanese_text_count, 1)
            with _sqlite_connection(path) as upgraded:
                object_row = upgraded.execute(
                    "SELECT object_index, path_id, object_name FROM unity_objects"
                ).fetchone()
                text_row = upgraded.execute(
                    """
                    SELECT objects.object_name, texts.field_path, texts.source_text
                    FROM unity_object_texts AS texts
                    JOIN unity_objects AS objects USING (object_id)
                    """
                ).fetchone()
                foreign_key_errors = upgraded.execute("PRAGMA foreign_key_check").fetchall()
            self.assertEqual(
                (object_row["object_index"], object_row["path_id"], object_row["object_name"]),
                (0, 77, "legacy_text"),
            )
            self.assertEqual(
                (text_row["object_name"], text_row["field_path"], text_row["source_text"]),
                ("legacy_text", "m_Script", "\u53e4\u3044\u6587\u7ae0"),
            )
            self.assertEqual(foreign_key_errors, [])

    def test_v3_migration_streams_object_and_text_rows_in_bounded_batches(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "large_legacy_v3_inventory.sqlite3"
            objects_per_bundle = 600
            bundle_ids = (1, 2)
            object_rows = []
            text_rows = []
            text_id = 1

            connection = sqlite3.connect(path)
            try:
                connection.executescript(
                    """
                    CREATE TABLE bundles (
                        bundle_id INTEGER PRIMARY KEY,
                        truth_version INTEGER NOT NULL DEFAULT 0,
                        manifest_name TEXT NOT NULL DEFAULT '',
                        raw_path TEXT NOT NULL,
                        original_name TEXT NOT NULL,
                        content_hash TEXT NOT NULL DEFAULT '',
                        expected_size INTEGER NOT NULL DEFAULT 0,
                        local_path TEXT NOT NULL,
                        indexed_at TEXT NOT NULL,
                        text_scan_version INTEGER NOT NULL DEFAULT 1,
                        UNIQUE (truth_version, manifest_name, raw_path, content_hash)
                    );
                    CREATE TABLE unity_objects (
                        object_id INTEGER PRIMARY KEY,
                        bundle_id INTEGER NOT NULL REFERENCES bundles(bundle_id) ON DELETE CASCADE,
                        path_id INTEGER NOT NULL,
                        object_type TEXT NOT NULL,
                        object_name TEXT NOT NULL DEFAULT '',
                        container TEXT NOT NULL DEFAULT '',
                        name_error TEXT NOT NULL DEFAULT '',
                        script_name TEXT NOT NULL DEFAULT '',
                        script_namespace TEXT NOT NULL DEFAULT '',
                        script_assembly TEXT NOT NULL DEFAULT '',
                        UNIQUE (bundle_id, path_id, object_type)
                    );
                    CREATE TABLE unity_object_texts (
                        text_id INTEGER PRIMARY KEY,
                        object_id INTEGER NOT NULL REFERENCES unity_objects(object_id) ON DELETE CASCADE,
                        field_path TEXT NOT NULL,
                        source_text TEXT NOT NULL,
                        UNIQUE (object_id, field_path, source_text)
                    );
                    """
                )
                connection.executemany(
                    "INSERT INTO bundles VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (
                            bundle_id,
                            100,
                            "assetmanifest",
                            f"a/legacy_{bundle_id}.unity3d",
                            f"legacy_{bundle_id}.unity3d",
                            f"hash-{bundle_id}",
                            1024,
                            f"C:/assets/legacy_{bundle_id}.unity3d",
                            "2026-01-01T00:00:00+00:00",
                            1,
                        )
                        for bundle_id in bundle_ids
                    ],
                )
                for bundle_id in bundle_ids:
                    offset = (bundle_id - 1) * objects_per_bundle
                    for local_index in range(objects_per_bundle):
                        object_id = offset + local_index + 1
                        object_rows.append(
                            (
                                object_id,
                                bundle_id,
                                local_index + 1,
                                "TextAsset",
                                f"legacy_text_{object_id}",
                                f"assets/legacy_text_{object_id}",
                                "",
                                "",
                                "",
                                "",
                            )
                        )
                        for field_index in (0, 1):
                            text_rows.append(
                                (
                                    text_id,
                                    object_id,
                                    f"m_Text[{field_index}]",
                                    f"\u65e5\u672c\u8a9e legacy row {object_id} field {field_index}",
                                )
                            )
                            text_id += 1
                connection.executemany(
                    "INSERT INTO unity_objects VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    object_rows,
                )
                connection.executemany(
                    "INSERT INTO unity_object_texts VALUES (?, ?, ?, ?)",
                    text_rows,
                )
                connection.execute("PRAGMA user_version = 3")
                connection.commit()
            finally:
                connection.close()

            observed_batch_sizes: list[int] = []
            real_batch_iterator = _iter_cursor_batches

            def observe_batches(cursor, batch_size=LEGACY_MIGRATION_BATCH_SIZE):
                for batch in real_batch_iterator(cursor, batch_size):
                    observed_batch_sizes.append(len(batch))
                    yield batch

            with patch(
                "src.asset_inventory._iter_cursor_batches",
                side_effect=observe_batches,
            ):
                inventory = AssetInventory(path)

            self.assertEqual(inventory.stats().object_count, 1200)
            self.assertEqual(inventory.stats().japanese_text_count, 2400)
            self.assertEqual(len(observed_batch_sizes), 8)
            self.assertEqual(sum(observed_batch_sizes), 3600)
            self.assertLessEqual(max(observed_batch_sizes), LEGACY_MIGRATION_BATCH_SIZE)
            self.assertGreater(max(observed_batch_sizes), 1)

            with _sqlite_connection(path) as migrated:
                self.assertEqual(migrated.execute("PRAGMA user_version").fetchone()[0], 8)
                object_groups = migrated.execute(
                    """
                    SELECT bundle_id,
                           MIN(object_index) AS min_index,
                           MAX(object_index) AS max_index,
                           COUNT(*) AS row_count
                    FROM unity_objects
                    GROUP BY bundle_id
                    ORDER BY bundle_id
                    """
                ).fetchall()
                last_text = migrated.execute(
                    """
                    SELECT objects.bundle_id, objects.object_index,
                           texts.field_path, texts.source_text
                    FROM unity_object_texts AS texts
                    JOIN unity_objects AS objects USING (object_id)
                    WHERE objects.object_id = 1200 AND texts.field_path = 'm_Text[1]'
                    """
                ).fetchone()
                foreign_key_errors = migrated.execute("PRAGMA foreign_key_check").fetchall()

            self.assertEqual(
                [
                    (
                        row["bundle_id"],
                        row["min_index"],
                        row["max_index"],
                        row["row_count"],
                    )
                    for row in object_groups
                ],
                [(1, 0, 599, 600), (2, 0, 599, 600)],
            )
            self.assertEqual(
                (
                    last_text["bundle_id"],
                    last_text["object_index"],
                    last_text["field_path"],
                    last_text["source_text"],
                ),
                (2, 599, "m_Text[1]", "\u65e5\u672c\u8a9e legacy row 1200 field 1"),
            )
            self.assertEqual(foreign_key_errors, [])
            with _sqlite_connection(path) as migrated:
                bundle_row = migrated.execute(
                    "SELECT pool_token, manifest_content_md5 FROM bundles WHERE raw_path = ?",
                    ("a/legacy_1.unity3d",),
                ).fetchone()
                bundle_columns = {
                    row[1] for row in migrated.execute("PRAGMA table_info(bundles)")
                }
            self.assertEqual(bundle_row["pool_token"], "hash-1")
            self.assertEqual(bundle_row["manifest_content_md5"], "")
            self.assertIn("local_sha256", bundle_columns)
            self.assertNotIn("content_hash", bundle_columns)

    def test_v3_migration_rolls_back_temporary_schema_on_copy_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "legacy_v3_with_orphan_text.sqlite3"
            connection = sqlite3.connect(path)
            try:
                # Foreign keys are deliberately left OFF while building this legacy
                # database, reproducing a damaged pre-v4 inventory.
                connection.executescript(
                    """
                    CREATE TABLE bundles (
                        bundle_id INTEGER PRIMARY KEY,
                        truth_version INTEGER NOT NULL DEFAULT 0,
                        manifest_name TEXT NOT NULL DEFAULT '',
                        raw_path TEXT NOT NULL,
                        original_name TEXT NOT NULL,
                        content_hash TEXT NOT NULL DEFAULT '',
                        expected_size INTEGER NOT NULL DEFAULT 0,
                        local_path TEXT NOT NULL,
                        indexed_at TEXT NOT NULL,
                        text_scan_version INTEGER NOT NULL DEFAULT 1,
                        UNIQUE (truth_version, manifest_name, raw_path, content_hash)
                    );
                    CREATE TABLE unity_objects (
                        object_id INTEGER PRIMARY KEY,
                        bundle_id INTEGER NOT NULL REFERENCES bundles(bundle_id) ON DELETE CASCADE,
                        path_id INTEGER NOT NULL,
                        object_type TEXT NOT NULL,
                        object_name TEXT NOT NULL DEFAULT '',
                        container TEXT NOT NULL DEFAULT '',
                        name_error TEXT NOT NULL DEFAULT '',
                        script_name TEXT NOT NULL DEFAULT '',
                        script_namespace TEXT NOT NULL DEFAULT '',
                        script_assembly TEXT NOT NULL DEFAULT '',
                        UNIQUE (bundle_id, path_id, object_type)
                    );
                    CREATE TABLE unity_object_texts (
                        text_id INTEGER PRIMARY KEY,
                        object_id INTEGER NOT NULL REFERENCES unity_objects(object_id) ON DELETE CASCADE,
                        field_path TEXT NOT NULL,
                        source_text TEXT NOT NULL,
                        UNIQUE (object_id, field_path, source_text)
                    );
                    INSERT INTO bundles VALUES
                        (1, 100, 'assetmanifest', 'a/legacy.unity3d',
                         'legacy.unity3d', 'legacy-hash', 500,
                         'C:/assets/legacy.unity3d', '2026-01-01T00:00:00+00:00', 1);
                    INSERT INTO unity_objects VALUES
                        (1, 1, 77, 'TextAsset', 'legacy_text', 'assets/legacy_text', '',
                         '', '', '');
                    INSERT INTO unity_object_texts VALUES
                        (1, 1, 'm_Script', '\u53e4\u3044\u6587\u7ae0');
                    INSERT INTO unity_object_texts VALUES
                        (2, 999, 'm_Script', '\u5b64\u7acb\u3057\u305f\u6587\u7ae0');
                    PRAGMA user_version = 3;
                    """
                )
                connection.commit()
            finally:
                connection.close()

            with self.assertRaises(sqlite3.IntegrityError):
                AssetInventory(path)

            # Failed copying must roll back the new tables and preserve the
            # original v3 tables/data so a later repair/retry can succeed.
            with _sqlite_connection(path) as after_failure:
                user_version = after_failure.execute("PRAGMA user_version").fetchone()[0]
                tables = {
                    row["name"]
                    for row in after_failure.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                object_columns = {
                    row["name"]
                    for row in after_failure.execute("PRAGMA table_info(unity_objects)")
                }
                self.assertEqual(
                    after_failure.execute("SELECT COUNT(*) FROM unity_objects").fetchone()[0],
                    1,
                )
                self.assertEqual(
                    after_failure.execute("SELECT COUNT(*) FROM unity_object_texts").fetchone()[0],
                    2,
                )
            self.assertEqual(user_version, 3)
            self.assertIn("unity_objects", tables)
            self.assertIn("unity_object_texts", tables)
            self.assertNotIn("unity_objects_v4", tables)
            self.assertNotIn("unity_object_texts_v4", tables)
            self.assertNotIn("object_index", object_columns)

            # Repair the orphan legacy text row, then prove the same file can
            # complete migration cleanly and retain the valid original text.
            with _sqlite_connection(path) as repair:
                repair.execute("DELETE FROM unity_object_texts WHERE text_id = 2")

            upgraded = AssetInventory(path)
            self.assertEqual(upgraded.stats().object_count, 1)
            self.assertEqual(upgraded.stats().japanese_text_count, 1)
            with _sqlite_connection(path) as migrated:
                self.assertEqual(migrated.execute("PRAGMA user_version").fetchone()[0], 8)
                foreign_key_errors = migrated.execute("PRAGMA foreign_key_check").fetchall()
            self.assertEqual(foreign_key_errors, [])

    def test_duplicate_path_ids_and_object_types_are_indexed_as_distinct_objects(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / "inventory.sqlite3")
            inventory.index_bundle(
                truth_version=100,
                manifest_name="assetmanifest",
                raw_path="a/duplicate_path_ids.unity3d",
                original_name="duplicate_path_ids.unity3d",
                content_hash="duplicate-hash",
                expected_size=100,
                local_path=root / "duplicate_path_ids.unity3d",
                objects=[
                    UnityObjectRecord(
                        0,
                        "TextAsset",
                        "first_object",
                        japanese_texts=(UnityTextField("m_Script", "\u6700\u521d\u306e\u6587\u7ae0"),),
                    ),
                    UnityObjectRecord(
                        0,
                        "TextAsset",
                        "second_object",
                        japanese_texts=(UnityTextField("m_Script", "\u4e8c\u756a\u76ee\u306e\u6587\u7ae0"),),
                    ),
                ],
            )

            self.assertEqual(inventory.stats().object_count, 2)
            with _sqlite_connection(inventory.path) as connection:
                objects = connection.execute(
                    "SELECT object_index, path_id, object_name FROM unity_objects "
                    "ORDER BY object_index"
                ).fetchall()
                texts = connection.execute(
                    """
                    SELECT objects.object_name, texts.source_text
                    FROM unity_object_texts AS texts
                    JOIN unity_objects AS objects USING (object_id)
                    ORDER BY objects.object_index
                    """
                ).fetchall()

            self.assertEqual(
                [(row["object_index"], row["path_id"], row["object_name"]) for row in objects],
                [(0, 0, "first_object"), (1, 0, "second_object")],
            )
            self.assertEqual(
                [(row["object_name"], row["source_text"]) for row in texts],
                [("first_object", "\u6700\u521d\u306e\u6587\u7ae0"), ("second_object", "\u4e8c\u756a\u76ee\u306e\u6587\u7ae0")],
            )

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

    def test_exact_japanese_text_lookup_uses_equality_and_truth_version(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / "inventory.sqlite3")
            inventory.index_bundle(
                truth_version=100,
                manifest_name="unit2_assetmanifest",
                raw_path="a/unit/assetbundle/unit_100101.unity3d",
                original_name="unit_100101.unity3d",
                content_hash="hash-v100",
                expected_size=100,
                local_path=root / "unit_100101.unity3d",
                objects=[
                    UnityObjectRecord(
                        1,
                        "TextAsset",
                        "exact",
                        japanese_texts=(UnityTextField("m_Text", "\u65e5\u672c\u8a9e\u306e\u6587\u5b57\u5217"),),
                    ),
                    UnityObjectRecord(
                        2,
                        "TextAsset",
                        "prefix",
                        japanese_texts=(UnityTextField("m_Text", "\u65e5\u672c\u8a9e\u306e\u6587\u5b57\u5217\u306e\u7d9a\u304d"),),
                    ),
                ],
            )
            inventory.index_bundle(
                truth_version=200,
                manifest_name="unit2_assetmanifest",
                raw_path="a/unit/assetbundle/unit_100101_v2.unity3d",
                original_name="unit_100101_v2.unity3d",
                content_hash="hash-v200",
                expected_size=200,
                local_path=root / "unit_100101_v2.unity3d",
                objects=[
                    UnityObjectRecord(
                        3,
                        "TextAsset",
                        "new_version",
                        japanese_texts=(UnityTextField("m_Text", "\u65e5\u672c\u8a9e\u306e\u6587\u5b57\u5217"),),
                    ),
                ],
            )

            active = inventory.find_exact_japanese_texts(
                ("\u65e5\u672c\u8a9e\u306e\u6587\u5b57\u5217", "\u65e5\u672c\u8a9e\u306e\u6587\u5b57\u5217", ""),
                truth_version=100,
                batch_size=1,
            )
            self.assertEqual(len(active), 1)
            self.assertEqual(active[0]["source_text"], "\u65e5\u672c\u8a9e\u306e\u6587\u5b57\u5217")
            self.assertEqual(active[0]["truth_version"], 100)
            self.assertEqual(active[0]["raw_path"], "a/unit/assetbundle/unit_100101.unity3d")

            all_versions = inventory.find_exact_japanese_texts(
                ("\u65e5\u672c\u8a9e\u306e\u6587\u5b57\u5217", "\u65e5\u672c\u8a9e\u306e\u6587\u5b57\u5217\u306e\u7d9a\u304d"),
                batch_size=1,
            )
            self.assertEqual(len(all_versions), 3)
            self.assertEqual(
                {row["source_text"] for row in all_versions},
                {"\u65e5\u672c\u8a9e\u306e\u6587\u5b57\u5217", "\u65e5\u672c\u8a9e\u306e\u6587\u5b57\u5217\u306e\u7d9a\u304d"},
            )

    def test_typed_identifier_tokens_match_object_names_and_containers_only(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / "inventory.sqlite3")
            inventory.index_bundle(
                truth_version=100,
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata/assetbundle/storydata_1209003.unity3d",
                original_name="storydata_1209003.unity3d",
                content_hash="story-hash",
                expected_size=100,
                local_path=root / "storydata_1209003.unity3d",
                objects=[
                    UnityObjectRecord(
                        1, "TextAsset", "storydata_1209003",
                        "assets/story/storydata_1209003",
                    ),
                    UnityObjectRecord(
                        2, "TextAsset", "storydata_12090030",
                        "assets/story/storydata_12090030",
                    ),
                    UnityObjectRecord(
                        3, "TextAsset", "prefix1209003suffix",
                        "assets/story/x1209003",
                    ),
                    UnityObjectRecord(
                        4, "MonoBehaviour", "character_100101_skill",
                        "assets/unit_100101/skill",
                    ),
                    UnityObjectRecord(
                        5, "TextAsset", "unrelated_object",
                        "assets/resources/unrelated",
                    ),
                ],
            )
            inventory.index_bundle(
                truth_version=200,
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata/assetbundle/storydata_1209003_new.unity3d",
                original_name="storydata_1209003_new.unity3d",
                content_hash="new-story-hash",
                expected_size=100,
                local_path=root / "storydata_1209003_new.unity3d",
                objects=[
                    UnityObjectRecord(
                        6, "TextAsset", "storydata_1209003",
                        "assets/story/storydata_1209003",
                    )
                ],
            )

            queries = [
                {
                    "value": "1209003",
                    "role": "story_id",
                    "manifest_kinds": ("asset_bundle",),
                    "evidence": "story_detail.story_id",
                },
                {
                    "value": "1209003",
                    "role": "skill_id",
                    "manifest_kinds": ("asset_bundle",),
                    "evidence": "skill_data.skill_id",
                },
                {
                    "value": "100101",
                    "role": "unit_id",
                    "manifest_kinds": ("asset_bundle",),
                    "evidence": "unit_comments.unit_id",
                },
                {
                    "value": "100101",
                    "role": "voice_id",
                    "manifest_kinds": ("sound",),
                    "evidence": "Audio filename convention, not an AssetBundle ID",
                },
            ]

            matches = inventory.find_object_identifier_matches(
                queries,
                truth_version=100,
            )

            self.assertEqual(len(matches), 6)
            self.assertEqual({row["truth_version"] for row in matches}, {100})
            self.assertEqual(
                {row["match_role"] for row in matches},
                {"story_id", "skill_id", "unit_id"},
            )
            self.assertEqual(
                {row["path_id"] for row in matches},
                {1, 4},
            )
            self.assertEqual(
                {(row["matched_query"], row["match_role"]) for row in matches},
                {
                    ("1209003", "story_id"),
                    ("1209003", "skill_id"),
                    ("100101", "unit_id"),
                },
            )
            self.assertEqual(
                {row["matched_field"] for row in matches},
                {"object_name", "container"},
            )
            self.assertTrue(
                all(row["raw_path"] == "a/storydata/assetbundle/storydata_1209003.unity3d"
                    for row in matches)
            )

    def test_v5_inventory_migration_adds_story_parser_columns_and_preserves_existing_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "legacy_v5_inventory.sqlite3"
            connection = sqlite3.connect(path)
            try:
                connection.executescript(
                    """
                    CREATE TABLE bundles (
                        bundle_id INTEGER PRIMARY KEY,
                        truth_version INTEGER NOT NULL DEFAULT 0,
                        manifest_name TEXT NOT NULL DEFAULT '',
                        raw_path TEXT NOT NULL,
                        original_name TEXT NOT NULL,
                        pool_token TEXT NOT NULL DEFAULT '',
                        manifest_content_md5 TEXT NOT NULL DEFAULT '',
                        expected_size INTEGER NOT NULL DEFAULT 0,
                        actual_size INTEGER NOT NULL DEFAULT 0,
                        local_md5 TEXT NOT NULL DEFAULT '',
                        local_sha256 TEXT NOT NULL DEFAULT '',
                        local_path TEXT NOT NULL,
                        indexed_at TEXT NOT NULL,
                        text_scan_version INTEGER NOT NULL DEFAULT 1,
                        UNIQUE (truth_version, manifest_name, raw_path, pool_token)
                    );
                    CREATE TABLE unity_objects (
                        object_id INTEGER PRIMARY KEY,
                        bundle_id INTEGER NOT NULL REFERENCES bundles(bundle_id) ON DELETE CASCADE,
                        object_index INTEGER NOT NULL,
                        path_id INTEGER NOT NULL,
                        object_type TEXT NOT NULL,
                        object_name TEXT NOT NULL DEFAULT '',
                        container TEXT NOT NULL DEFAULT '',
                        name_error TEXT NOT NULL DEFAULT '',
                        script_name TEXT NOT NULL DEFAULT '',
                        script_namespace TEXT NOT NULL DEFAULT '',
                        script_assembly TEXT NOT NULL DEFAULT '',
                        UNIQUE (bundle_id, object_index)
                    );
                    CREATE TABLE unity_object_texts (
                        text_id INTEGER PRIMARY KEY,
                        object_id INTEGER NOT NULL REFERENCES unity_objects(object_id) ON DELETE CASCADE,
                        field_path TEXT NOT NULL,
                        source_text TEXT NOT NULL,
                        UNIQUE (object_id, field_path, source_text)
                    );
                    INSERT INTO bundles VALUES
                        (1, 100, 'storydata2_assetmanifest',
                         'a/storydata/assetbundle/storydata_1209003.unity3d',
                         'storydata_1209003.unity3d', 'story-pool-token',
                         '0123456789abcdef0123456789abcdef', 100, 100,
                         'local-md5', 'local-sha256', 'C:/assets/storydata_1209003.unity3d',
                         '2026-12-04T00:00:00+00:00', 1);
                    INSERT INTO unity_objects VALUES
                        (1, 1, 0, 501, 'TextAsset', 'script_1209003',
                         'assets/resources/story/script_1209003', '', '', '', '');
                    INSERT INTO unity_object_texts VALUES
                        (1, 1, 'story.commands[0].arguments[1]', '\u3053\u308c\u306f\u4fdd\u5b58\u6e08\u307f\u306e\u6587\u7ae0\u3067\u3059。');
                    PRAGMA user_version = 5;
                    """
                )
                connection.commit()
            finally:
                connection.close()

            inventory = AssetInventory(path)

            self.assertEqual(inventory.stats().bundle_count, 1)
            self.assertEqual(inventory.stats().object_count, 1)
            self.assertEqual(inventory.stats().japanese_text_count, 1)
            self.assertEqual(UNITY_TEXT_SCAN_VERSION, 3)
            self.assertFalse(
                inventory.has_current_text_scan(
                    truth_version=100,
                    manifest_name="storydata2_assetmanifest",
                    raw_path="a/storydata/assetbundle/storydata_1209003.unity3d",
                    content_hash="story-pool-token",
                    expected_size=100,
                    manifest_content_md5="0123456789abcdef0123456789abcdef",
                )
            )
            with _sqlite_connection(path) as migrated:
                self.assertEqual(migrated.execute("PRAGMA user_version").fetchone()[0], 8)
                columns = {
                    row["name"]
                    for row in migrated.execute("PRAGMA table_info(unity_objects)")
                }
                object_row = migrated.execute(
                    "SELECT object_name, content_parser, content_parse_status, content_parse_error "
                    "FROM unity_objects WHERE object_id = 1"
                ).fetchone()
                text_row = migrated.execute(
                    "SELECT field_path, source_text FROM unity_object_texts WHERE text_id = 1"
                ).fetchone()
                foreign_key_errors = migrated.execute("PRAGMA foreign_key_check").fetchall()

            self.assertTrue(
                {"content_parser", "content_parse_status", "content_parse_error"}.issubset(columns)
            )
            self.assertEqual(
                (
                    object_row["object_name"],
                    object_row["content_parser"],
                    object_row["content_parse_status"],
                    object_row["content_parse_error"],
                ),
                ("script_1209003", "", "", ""),
            )
            self.assertEqual(
                (text_row["field_path"], text_row["source_text"]),
                ("story.commands[0].arguments[1]", "\u3053\u308c\u306f\u4fdd\u5b58\u6e08\u307f\u306e\u6587\u7ae0\u3067\u3059。"),
            )
            self.assertEqual(foreign_key_errors, [])

    def test_story_id_identifier_matches_are_scoped_to_story_manifest_and_include_parsed_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inventory = AssetInventory(root / "inventory.sqlite3")
            inventory.index_bundle(
                truth_version=100,
                manifest_name="storydata2_assetmanifest",
                raw_path="a/storydata/assetbundle/storydata_1209003.unity3d",
                original_name="storydata_1209003.unity3d",
                content_hash="story-pool",
                expected_size=100,
                local_path=root / "storydata_1209003.unity3d",
                objects=[
                    UnityObjectRecord(
                        501,
                        "TextAsset",
                        "script_1209003",
                        "assets/resources/story/script_1209003",
                        japanese_texts=(
                            UnityTextField("story.commands[0].arguments[1]", "\u3053\u308c\u306fStory\u306e\u539f\u6587\u3067\u3059。"),
                        ),
                        content_parser="story_deserializer_raw_v1",
                        content_parse_status="parsed",
                    )
                ],
            )
            inventory.index_bundle(
                truth_version=100,
                manifest_name="unit2_assetmanifest",
                raw_path="a/unit/assetbundle/unit_1209003.unity3d",
                original_name="unit_1209003.unity3d",
                content_hash="unit-pool",
                expected_size=100,
                local_path=root / "unit_1209003.unity3d",
                objects=[
                    UnityObjectRecord(
                        601,
                        "TextAsset",
                        "script_1209003",
                        "assets/resources/unit/script_1209003",
                    )
                ],
            )

            story_matches = inventory.find_object_identifier_matches(
                [
                    {
                        "value": "1209003",
                        "role": "story_id",
                        "manifest_kinds": ("asset_bundle",),
                        "manifest_names": ("STORYDATA2_ASSETMANIFEST",),
                        "evidence": "story_detail.story_id",
                    }
                ],
                truth_version=100,
            )
            self.assertTrue(story_matches)
            self.assertEqual(
                {row["manifest_name"] for row in story_matches},
                {"storydata2_assetmanifest"},
            )
            self.assertEqual(
                {row["content_parser"] for row in story_matches},
                {"story_deserializer_raw_v1"},
            )
            self.assertEqual(
                {row["content_parse_status"] for row in story_matches},
                {"parsed"},
            )
            for row in story_matches:
                self.assertNotIn("object_id", row)
                self.assertEqual(
                    row["japanese_text_fields"],
                    [
                        {
                            "field_path": "story.commands[0].arguments[1]",
                            "source_text": "\u3053\u308c\u306fStory\u306e\u539f\u6587\u3067\u3059。",
                        }
                    ],
                )

            unscoped_requirement_matches = inventory.find_object_identifier_matches(
                [
                    {
                        "value": "1209003",
                        "role": "requirement_unit_id",
                        "manifest_kinds": ("asset_bundle",),
                        "evidence": "character story requirement",
                    }
                ],
                truth_version=100,
            )
            self.assertEqual(
                {row["manifest_name"] for row in unscoped_requirement_matches},
                {"storydata2_assetmanifest", "unit2_assetmanifest"},
            )
            self.assertEqual(
                {row["match_role"] for row in unscoped_requirement_matches},
                {"requirement_unit_id"},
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
