from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


INVENTORY_FILENAME = ".kyouka_asset_inventory.sqlite3"
INVENTORY_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class UnityObjectRecord:
    """Metadata captured for one serialized object inside a Unity AssetBundle."""

    path_id: int
    object_type: str
    object_name: str = ""
    container: str = ""
    name_error: str = ""


@dataclass(frozen=True)
class AssetInventoryStats:
    bundle_count: int
    object_count: int


class AssetInventory:
    """Incremental SQLite index of Unity objects found in local AssetBundles.

    The inventory is deliberately separate from the small JSON content-profile
    cache. It stores exact CDN identity where available, the local file path,
    and per-object metadata without copying asset payloads into SQLite.
    """

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            current_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if current_version > INVENTORY_SCHEMA_VERSION:
                raise RuntimeError(
                    "Asset inventory was created by a newer application version "
                    f"(schema {current_version}; supported {INVENTORY_SCHEMA_VERSION})."
                )

            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS bundles (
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

                CREATE TABLE IF NOT EXISTS unity_objects (
                    object_id INTEGER PRIMARY KEY,
                    bundle_id INTEGER NOT NULL
                        REFERENCES bundles(bundle_id) ON DELETE CASCADE,
                    path_id INTEGER NOT NULL,
                    object_type TEXT NOT NULL,
                    object_name TEXT NOT NULL DEFAULT '',
                    container TEXT NOT NULL DEFAULT '',
                    name_error TEXT NOT NULL DEFAULT '',
                    UNIQUE (bundle_id, path_id, object_type)
                );

                CREATE INDEX IF NOT EXISTS idx_unity_objects_name
                    ON unity_objects(object_name COLLATE NOCASE);
                CREATE INDEX IF NOT EXISTS idx_unity_objects_type
                    ON unity_objects(object_type);
                CREATE INDEX IF NOT EXISTS idx_bundles_raw_path
                    ON bundles(raw_path);
                """
            )
            connection.execute(f"PRAGMA user_version = {INVENTORY_SCHEMA_VERSION}")

    @staticmethod
    def _record_values(record: UnityObjectRecord | dict[str, object]) -> tuple:
        if isinstance(record, UnityObjectRecord):
            values = (
                record.path_id,
                record.object_type,
                record.object_name,
                record.container,
                record.name_error,
            )
        else:
            values = (
                record.get("path_id", 0),
                record.get("object_type", ""),
                record.get("object_name", ""),
                record.get("container", ""),
                record.get("name_error", ""),
            )

        try:
            path_id = int(values[0])
        except (TypeError, ValueError, OverflowError):
            path_id = 0
        object_type = str(values[1] or "").strip()
        if not object_type:
            raise ValueError("Unity object records must include an object type.")
        return (
            path_id,
            object_type,
            str(values[2] or ""),
            str(values[3] or ""),
            str(values[4] or ""),
        )

    def index_bundle(
        self,
        *,
        truth_version: int | None,
        manifest_name: str,
        raw_path: str,
        original_name: str,
        content_hash: str,
        expected_size: int,
        local_path: Path | str,
        objects: Iterable[UnityObjectRecord | dict[str, object]],
    ) -> int:
        """Atomically replace one bundle's object rows and return object count."""
        normalized_raw_path = str(raw_path or "").replace("\\", "/").strip()
        if not normalized_raw_path:
            raise ValueError("A manifest-relative or local bundle path is required.")

        normalized_manifest = str(manifest_name or "").strip()
        normalized_name = str(original_name or "").strip() or Path(normalized_raw_path).name
        normalized_hash = str(content_hash or "").strip().casefold()
        normalized_local = str(Path(local_path).expanduser().resolve())
        version = max(0, int(truth_version or 0))
        size = max(0, int(expected_size or 0))
        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        rows = [self._record_values(record) for record in objects]

        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                INSERT INTO bundles (
                    truth_version, manifest_name, raw_path, original_name,
                    content_hash, expected_size, local_path, indexed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (truth_version, manifest_name, raw_path, content_hash)
                DO UPDATE SET
                    original_name = excluded.original_name,
                    expected_size = excluded.expected_size,
                    local_path = excluded.local_path,
                    indexed_at = excluded.indexed_at
                """,
                (
                    version,
                    normalized_manifest,
                    normalized_raw_path,
                    normalized_name,
                    normalized_hash,
                    size,
                    normalized_local,
                    timestamp,
                ),
            )
            bundle_row = connection.execute(
                """
                SELECT bundle_id FROM bundles
                WHERE truth_version = ?
                  AND manifest_name = ?
                  AND raw_path = ?
                  AND content_hash = ?
                """,
                (version, normalized_manifest, normalized_raw_path, normalized_hash),
            ).fetchone()
            if bundle_row is None:
                raise RuntimeError("Asset inventory failed to resolve the indexed bundle.")
            bundle_id = int(bundle_row["bundle_id"])

            connection.execute(
                "DELETE FROM unity_objects WHERE bundle_id = ?",
                (bundle_id,),
            )
            if rows:
                connection.executemany(
                    """
                    INSERT INTO unity_objects (
                        bundle_id, path_id, object_type, object_name, container, name_error
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [(bundle_id, *row) for row in rows],
                )
        return len(rows)

    def contains_bundle(
        self,
        *,
        truth_version: int | None,
        manifest_name: str,
        raw_path: str,
        content_hash: str,
        expected_size: int,
    ) -> bool:
        """Check whether this exact CDN bundle identity and size are indexed."""
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT 1 FROM bundles
                WHERE truth_version = ?
                  AND manifest_name = ?
                  AND raw_path = ?
                  AND content_hash = ?
                  AND expected_size = ?
                LIMIT 1
                """,
                (
                    max(0, int(truth_version or 0)),
                    str(manifest_name or "").strip(),
                    str(raw_path or "").replace("\\", "/").strip(),
                    str(content_hash or "").strip().casefold(),
                    max(0, int(expected_size or 0)),
                ),
            ).fetchone()
        return row is not None

    def search_objects(
        self,
        query: str,
        *,
        object_type: str | None = None,
        limit: int = 250,
    ) -> list[dict[str, object]]:
        """Search literal object/bundle names and container paths."""
        needle = str(query or "").strip()
        if not needle:
            raise ValueError("Enter an object name, bundle name, or container path to search.")
        escaped = needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        active_limit = max(1, min(5000, int(limit)))

        sql = """
            SELECT
                b.truth_version,
                b.manifest_name,
                b.raw_path,
                b.original_name,
                b.content_hash,
                b.expected_size,
                b.local_path,
                b.indexed_at,
                o.path_id,
                o.object_type,
                o.object_name,
                o.container,
                o.name_error
            FROM unity_objects AS o
            JOIN bundles AS b ON b.bundle_id = o.bundle_id
            WHERE (
                o.object_name LIKE ? ESCAPE '\\'
                OR o.container LIKE ? ESCAPE '\\'
                OR b.original_name LIKE ? ESCAPE '\\'
                OR b.raw_path LIKE ? ESCAPE '\\'
            )
        """
        parameters: list[object] = [pattern, pattern, pattern, pattern]
        if object_type:
            sql += " AND o.object_type = ?"
            parameters.append(str(object_type))
        sql += " ORDER BY b.truth_version DESC, b.raw_path, o.object_type, o.path_id LIMIT ?"
        parameters.append(active_limit)

        with self._connection() as connection:
            return [dict(row) for row in connection.execute(sql, parameters).fetchall()]

    def list_bundle_objects(
        self,
        *,
        raw_path: str,
        manifest_name: str = "",
        truth_version: int | None = None,
    ) -> list[dict[str, object]]:
        """Return all indexed objects for one exact manifest/path/version identity."""
        sql = """
            SELECT
                b.truth_version, b.manifest_name, b.raw_path, b.original_name,
                b.content_hash, b.expected_size, b.local_path, b.indexed_at,
                o.path_id, o.object_type, o.object_name, o.container, o.name_error
            FROM bundles AS b
            JOIN unity_objects AS o ON o.bundle_id = b.bundle_id
            WHERE b.raw_path = ?
        """
        parameters: list[object] = [str(raw_path).replace("\\", "/")]
        if manifest_name:
            sql += " AND b.manifest_name = ?"
            parameters.append(manifest_name)
        if truth_version is not None:
            sql += " AND b.truth_version = ?"
            parameters.append(max(0, int(truth_version)))
        sql += " ORDER BY o.object_type, o.path_id"

        with self._connection() as connection:
            return [dict(row) for row in connection.execute(sql, parameters).fetchall()]

    def stats(self) -> AssetInventoryStats:
        with self._connection() as connection:
            bundle_count = int(
                connection.execute("SELECT COUNT(*) FROM bundles").fetchone()[0]
            )
            object_count = int(
                connection.execute("SELECT COUNT(*) FROM unity_objects").fetchone()[0]
            )
        return AssetInventoryStats(bundle_count, object_count)


__all__ = [
    "AssetInventory",
    "AssetInventoryStats",
    "INVENTORY_FILENAME",
    "INVENTORY_SCHEMA_VERSION",
    "UnityObjectRecord",
]
