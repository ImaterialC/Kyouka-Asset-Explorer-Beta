from __future__ import annotations

import hashlib
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator, Mapping

from .translation_export import build_translation_entry, contains_japanese_text


INVENTORY_FILENAME = ".kyouka_asset_inventory.sqlite3"
INVENTORY_SCHEMA_VERSION = 8
UNITY_TEXT_SCAN_VERSION = 3
LEGACY_MIGRATION_BATCH_SIZE = 512
MAX_INVENTORY_TEXT_FIELDS_PER_OBJECT = 100_000
MAX_INVENTORY_TEXT_LENGTH = 1_048_576
VALID_TEXT_SCAN_STATUSES = frozenset({"complete", "partial", "failed"})
VALID_TEXT_BOUNDS_PROFILES = frozenset({"preview", "corpus"})


def _bounded_inventory_field_path(path: str, max_len: int = 600) -> str:
    """Cap SQLite field_path length without colliding distinct deep paths."""
    normalized = str(path or "").strip()
    if len(normalized) <= max_len:
        return normalized
    digest = hashlib.sha256(
        normalized.encode("utf-8", errors="surrogateescape")
    ).hexdigest()[:16]
    prefix_len = max(1, max_len - len(digest) - 2)
    return f"{normalized[:prefix_len]}~#{digest}"


def _iter_cursor_batches(
    cursor: sqlite3.Cursor,
    batch_size: int = LEGACY_MIGRATION_BATCH_SIZE,
) -> Iterator[list[sqlite3.Row]]:
    """Yield bounded row batches from a legacy SQLite migration cursor."""
    if batch_size <= 0:
        raise ValueError("Migration batch size must be a positive integer.")
    while True:
        rows = cursor.fetchmany(batch_size)
        if not rows:
            return
        yield rows


@dataclass(frozen=True)
class UnityTextField:
    """One Japanese-bearing scalar string and its serialized field location."""

    field_path: str
    source_text: str


@dataclass(frozen=True)
class UnityObjectRecord:
    """Metadata captured for one serialized object inside a Unity AssetBundle."""

    path_id: int
    object_type: str
    object_name: str = ""
    container: str = ""
    name_error: str = ""
    script_name: str = ""
    script_namespace: str = ""
    script_assembly: str = ""
    japanese_texts: tuple[UnityTextField | dict[str, object], ...] = ()
    content_parser: str = ""
    content_parse_status: str = ""
    content_parse_error: str = ""
    text_truncated: bool = False
    text_truncation_reason: str = ""
    payload_kind: str = ""


@dataclass(frozen=True)
class AssetInventoryStats:
    bundle_count: int
    object_count: int
    japanese_text_count: int = 0


def _local_file_integrity(
    path: Path,
    *,
    expected_size: int,
    manifest_content_md5: str,
) -> tuple[int, str, str]:
    """Return actual size, MD5, and SHA-256 for an indexed raw bundle.

    The file is streamed so large bundles are never loaded into memory. Missing
    local files are allowed for metadata-only fixtures, but a present file must
    agree with manifest size and digest before its objects are indexed.
    """
    expected_md5 = str(manifest_content_md5 or "").strip().casefold()
    if expected_md5 and re.fullmatch(r"[0-9a-f]{32}", expected_md5) is None:
        raise ValueError("Manifest content MD5 must be exactly 32 hexadecimal characters.")
    if not path.is_file():
        if expected_md5:
            raise FileNotFoundError(
                "The local bundle is missing; manifest MD5 cannot be verified."
            )
        return 0, "", ""

    before = path.stat()
    md5 = hashlib.md5(usedforsecurity=False)
    sha256 = hashlib.sha256()
    actual_size = 0
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            actual_size += len(chunk)
            md5.update(chunk)
            sha256.update(chunk)
    after = path.stat()
    if (
        actual_size != before.st_size
        or after.st_size != actual_size
        or getattr(before, "st_mtime_ns", None) != getattr(after, "st_mtime_ns", None)
    ):
        raise RuntimeError("Local bundle changed while its integrity hashes were being calculated.")
    if expected_size > 0 and actual_size != expected_size:
        raise ValueError(
            f"Local bundle size {actual_size} does not match manifest size {expected_size}."
        )
    actual_md5 = md5.hexdigest()
    if expected_md5 and actual_md5 != expected_md5:
        raise ValueError("Local bundle MD5 does not match the manifest content MD5.")
    return actual_size, actual_md5, sha256.hexdigest()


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
            if current_version == INVENTORY_SCHEMA_VERSION:
                existing_tables = {
                    str(row[0])
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
                if {"bundles", "unity_objects", "unity_object_texts"}.issubset(existing_tables):
                    return

            # Run all schema creation, legacy table migrations, index creation,
            # and PRAGMA user_version = 8 in a single atomic transaction.
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS bundles (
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
                    text_scan_version INTEGER NOT NULL DEFAULT 0,
                    text_scan_status TEXT NOT NULL DEFAULT 'complete',
                    text_bounds_profile TEXT NOT NULL DEFAULT 'preview',
                    typetree_fingerprint TEXT NOT NULL DEFAULT '',
                    UNIQUE (truth_version, manifest_name, raw_path, pool_token)
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS unity_objects (
                    object_id INTEGER PRIMARY KEY,
                    bundle_id INTEGER NOT NULL
                        REFERENCES bundles(bundle_id) ON DELETE CASCADE,
                    object_index INTEGER NOT NULL,
                    path_id INTEGER NOT NULL,
                    object_type TEXT NOT NULL,
                    object_name TEXT NOT NULL DEFAULT '',
                    container TEXT NOT NULL DEFAULT '',
                    name_error TEXT NOT NULL DEFAULT '',
                    script_name TEXT NOT NULL DEFAULT '',
                    script_namespace TEXT NOT NULL DEFAULT '',
                    script_assembly TEXT NOT NULL DEFAULT '',
                    content_parser TEXT NOT NULL DEFAULT '',
                    content_parse_status TEXT NOT NULL DEFAULT '',
                    content_parse_error TEXT NOT NULL DEFAULT '',
                    text_truncated INTEGER NOT NULL DEFAULT 0,
                    text_truncation_reason TEXT NOT NULL DEFAULT '',
                    payload_kind TEXT NOT NULL DEFAULT '',
                    UNIQUE (bundle_id, object_index)
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS unity_object_texts (
                    text_id INTEGER PRIMARY KEY,
                    object_id INTEGER NOT NULL
                        REFERENCES unity_objects(object_id) ON DELETE CASCADE,
                    field_path TEXT NOT NULL,
                    source_text TEXT NOT NULL,
                    UNIQUE (object_id, field_path, source_text)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_bundles_raw_path ON bundles(raw_path)"
            )
            # Upgrade pre-existing local inventories without discarding object rows.
            bundle_columns = {
                str(row[1])
                for row in connection.execute("PRAGMA table_info(bundles)")
            }
            bundle_migrations: list[tuple[str, str]] = []
            if "pool_token" not in bundle_columns:
                if "content_hash" in bundle_columns:
                    # Older schema stored AssetBundle.hash (the CDN pool token)
                    # in this misleadingly named field, not manifest MD5.
                    bundle_migrations.append(("rename_content_hash", ""))
                else:
                    bundle_migrations.append(("add", "pool_token TEXT NOT NULL DEFAULT ''"))
            for column_name, declaration in (
                ("manifest_content_md5", "TEXT NOT NULL DEFAULT ''"),
                ("actual_size", "INTEGER NOT NULL DEFAULT 0"),
                ("local_md5", "TEXT NOT NULL DEFAULT ''"),
                ("local_sha256", "TEXT NOT NULL DEFAULT ''"),
            ):
                if column_name not in bundle_columns:
                    bundle_migrations.append(("add", f"{column_name} {declaration}"))
            if "text_scan_version" not in bundle_columns:
                bundle_migrations.append(("add", "text_scan_version INTEGER NOT NULL DEFAULT 0"))
            if "text_scan_status" not in bundle_columns:
                bundle_migrations.append(("add", "text_scan_status TEXT NOT NULL DEFAULT 'complete'"))
            if "text_bounds_profile" not in bundle_columns:
                bundle_migrations.append(("add", "text_bounds_profile TEXT NOT NULL DEFAULT 'preview'"))
            if "typetree_fingerprint" not in bundle_columns:
                bundle_migrations.append(("add", "typetree_fingerprint TEXT NOT NULL DEFAULT ''"))
            for operation, declaration in bundle_migrations:
                if operation == "rename_content_hash":
                    connection.execute(
                        "ALTER TABLE bundles RENAME COLUMN content_hash TO pool_token"
                    )
                else:
                    connection.execute(
                        f"ALTER TABLE bundles ADD COLUMN {declaration}"
                    )

            object_columns = {
                str(row[1])
                for row in connection.execute("PRAGMA table_info(unity_objects)")
            }
            for column_name, declaration in (
                ("script_name", "TEXT NOT NULL DEFAULT ''"),
                ("script_namespace", "TEXT NOT NULL DEFAULT ''"),
                ("script_assembly", "TEXT NOT NULL DEFAULT ''"),
                ("content_parser", "TEXT NOT NULL DEFAULT ''"),
                ("content_parse_status", "TEXT NOT NULL DEFAULT ''"),
                ("content_parse_error", "TEXT NOT NULL DEFAULT ''"),
                ("text_truncated", "INTEGER NOT NULL DEFAULT 0"),
                ("text_truncation_reason", "TEXT NOT NULL DEFAULT ''"),
                ("payload_kind", "TEXT NOT NULL DEFAULT ''"),
            ):
                if column_name not in object_columns:
                    connection.execute(
                        f"ALTER TABLE unity_objects ADD COLUMN {column_name} {declaration}"
                    )

            # Path IDs are scoped to a SerializedFile, not necessarily to the
            # entire AssetBundle. Use the stable enumeration ordinal within the
            # inspected bundle as the row identity and keep path_id as metadata.
            object_columns = {
                str(row[1])
                for row in connection.execute("PRAGMA table_info(unity_objects)")
            }
            if "object_index" not in object_columns:
                legacy_objects_cursor = connection.execute(
                    "SELECT * FROM unity_objects ORDER BY bundle_id, object_id"
                )

                connection.execute(
                    """
                    CREATE TABLE unity_objects_v4 (
                        object_id INTEGER PRIMARY KEY,
                        bundle_id INTEGER NOT NULL
                            REFERENCES bundles(bundle_id) ON DELETE CASCADE,
                        object_index INTEGER NOT NULL,
                        path_id INTEGER NOT NULL,
                        object_type TEXT NOT NULL,
                        object_name TEXT NOT NULL DEFAULT '',
                        container TEXT NOT NULL DEFAULT '',
                        name_error TEXT NOT NULL DEFAULT '',
                        script_name TEXT NOT NULL DEFAULT '',
                        script_namespace TEXT NOT NULL DEFAULT '',
                        script_assembly TEXT NOT NULL DEFAULT '',
                        content_parser TEXT NOT NULL DEFAULT '',
                        content_parse_status TEXT NOT NULL DEFAULT '',
                        content_parse_error TEXT NOT NULL DEFAULT '',
                        text_truncated INTEGER NOT NULL DEFAULT 0,
                        text_truncation_reason TEXT NOT NULL DEFAULT '',
                        payload_kind TEXT NOT NULL DEFAULT '',
                        UNIQUE (bundle_id, object_index)
                    )
                    """
                )
                next_index: dict[int, int] = {}
                object_insert_sql = """
                    INSERT INTO unity_objects_v4 (
                        object_id, bundle_id, object_index, path_id, object_type,
                        object_name, container, name_error, script_name,
                        script_namespace, script_assembly, content_parser,
                        content_parse_status, content_parse_error,
                        text_truncated, text_truncation_reason, payload_kind
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                for batch in _iter_cursor_batches(legacy_objects_cursor):
                    object_values = []
                    for row in batch:
                        bundle_id = int(row["bundle_id"])
                        object_index = next_index.get(bundle_id, 0)
                        next_index[bundle_id] = object_index + 1
                        row_keys = set(row.keys())
                        object_values.append(
                            (
                                row["object_id"],
                                bundle_id,
                                object_index,
                                row["path_id"],
                                row["object_type"],
                                row["object_name"],
                                row["container"],
                                row["name_error"],
                                row["script_name"],
                                row["script_namespace"],
                                row["script_assembly"],
                                row["content_parser"],
                                row["content_parse_status"],
                                row["content_parse_error"],
                                int(row["text_truncated"]) if "text_truncated" in row_keys else 0,
                                str(row["text_truncation_reason"] or "") if "text_truncation_reason" in row_keys else "",
                                str(row["payload_kind"] or "") if "payload_kind" in row_keys else "",
                            )
                        )
                    connection.executemany(object_insert_sql, object_values)
                legacy_objects_cursor.close()

                connection.execute(
                    """
                    CREATE TABLE unity_object_texts_v4 (
                        text_id INTEGER PRIMARY KEY,
                        object_id INTEGER NOT NULL
                            REFERENCES unity_objects_v4(object_id) ON DELETE CASCADE,
                        field_path TEXT NOT NULL,
                        source_text TEXT NOT NULL,
                        UNIQUE (object_id, field_path, source_text)
                    )
                    """
                )
                legacy_texts_cursor = connection.execute(
                    "SELECT * FROM unity_object_texts ORDER BY text_id"
                )
                text_insert_sql = """
                    INSERT INTO unity_object_texts_v4 (
                        text_id, object_id, field_path, source_text
                    )
                    VALUES (?, ?, ?, ?)
                """
                for batch in _iter_cursor_batches(legacy_texts_cursor):
                    text_values = [
                        (
                            row["text_id"],
                            row["object_id"],
                            row["field_path"],
                            row["source_text"],
                        )
                        for row in batch
                    ]
                    connection.executemany(text_insert_sql, text_values)
                legacy_texts_cursor.close()

                connection.execute("DROP TABLE unity_object_texts")
                connection.execute("DROP TABLE unity_objects")
                connection.execute(
                    "ALTER TABLE unity_objects_v4 RENAME TO unity_objects"
                )
                connection.execute(
                    "ALTER TABLE unity_object_texts_v4 RENAME TO unity_object_texts"
                )

            # Ensure v7 columns exist even after any legacy table rebuild.
            post_object_columns = {
                str(row[1])
                for row in connection.execute("PRAGMA table_info(unity_objects)")
            }
            for column_name, declaration in (
                ("text_truncated", "INTEGER NOT NULL DEFAULT 0"),
                ("text_truncation_reason", "TEXT NOT NULL DEFAULT ''"),
                ("payload_kind", "TEXT NOT NULL DEFAULT ''"),
            ):
                if column_name not in post_object_columns:
                    connection.execute(
                        f"ALTER TABLE unity_objects ADD COLUMN {column_name} {declaration}"
                    )

            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_unity_objects_name "
                "ON unity_objects(object_name COLLATE NOCASE)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_unity_objects_type "
                "ON unity_objects(object_type)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_unity_objects_script "
                "ON unity_objects(script_name COLLATE NOCASE)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_unity_object_texts_object "
                "ON unity_object_texts(object_id)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_unity_object_texts_source "
                "ON unity_object_texts(source_text)"
            )

            connection.execute(f"PRAGMA user_version = {INVENTORY_SCHEMA_VERSION}")

    @staticmethod
    def _record_values(
        record: UnityObjectRecord | dict[str, object]
    ) -> tuple:
        if isinstance(record, UnityObjectRecord):
            values = (
                record.path_id,
                record.object_type,
                record.object_name,
                record.container,
                record.name_error,
                record.script_name,
                record.script_namespace,
                record.script_assembly,
                record.content_parser,
                record.content_parse_status,
                record.content_parse_error,
                record.text_truncated,
                record.text_truncation_reason,
                record.payload_kind,
            )
        else:
            values = (
                record.get("path_id", 0),
                record.get("object_type", ""),
                record.get("object_name", ""),
                record.get("container", ""),
                record.get("name_error", ""),
                record.get("script_name", ""),
                record.get("script_namespace", ""),
                record.get("script_assembly", ""),
                record.get("content_parser", ""),
                record.get("content_parse_status", ""),
                record.get("content_parse_error", ""),
                record.get("text_truncated", False),
                record.get("text_truncation_reason", ""),
                record.get("payload_kind", ""),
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
            str(values[5] or ""),
            str(values[6] or ""),
            str(values[7] or ""),
            str(values[8] or ""),
            str(values[9] or ""),
            str(values[10] or "")[:1000],
            1 if bool(values[11]) else 0,
            str(values[12] or "")[:500],
            str(values[13] or "")[:64],
        )

    @staticmethod
    def _record_texts(
        record: UnityObjectRecord | dict[str, object],
    ) -> tuple[tuple[str, str], ...]:
        raw_texts = (
            record.japanese_texts
            if isinstance(record, UnityObjectRecord)
            else record.get("japanese_texts", ())
        )
        if not isinstance(raw_texts, (list, tuple)):
            return ()
        output: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for item in raw_texts[:MAX_INVENTORY_TEXT_FIELDS_PER_OBJECT]:
            if isinstance(item, UnityTextField):
                field_path, source_text = item.field_path, item.source_text
            elif isinstance(item, dict):
                field_path = item.get("field_path", "")
                source_text = item.get("source_text", "")
            else:
                continue
            raw_path = str(field_path or "").strip()
            text = str(source_text or "")
            if (
                not raw_path
                or not text
                or len(text) > MAX_INVENTORY_TEXT_LENGTH
                or not contains_japanese_text(text)
            ):
                continue
            # Deduplicate on full untruncated path; store collision-free bounded path in SQLite.
            full_key = (raw_path, text)
            if full_key not in seen:
                seen.add(full_key)
                output.append((_bounded_inventory_field_path(raw_path, 600), text))
        return tuple(output)

    @staticmethod
    def _derive_bundle_scan_status(rows: list[tuple]) -> str:
        """Derive bundle-level text scan status from persisted object rows."""
        for row in rows:
            parse_status = str(row[9] or "").strip().casefold()
            text_truncated = bool(row[11])
            name_error = str(row[4] or "")
            if (
                text_truncated
                or parse_status in {
                    "partial",
                    "failed",
                    "no_commands",
                    "unparsed_typetree",
                    "opaque_binary",
                }
                or "TypeTree unavailable:" in name_error
            ):
                return "partial"
        return "complete"

    def index_bundle(
        self,
        *,
        truth_version: int | None,
        manifest_name: str,
        raw_path: str,
        original_name: str,
        pool_token: str | None = None,
        expected_size: int,
        local_path: Path | str,
        objects: Iterable[UnityObjectRecord | dict[str, object]],
        manifest_content_md5: str = "",
        content_hash: str | None = None,
        expected_local_sha256: str | None = None,
        text_scan_status: str | None = None,
        text_bounds_profile: str = "preview",
        typetree_fingerprint: str = "",
    ) -> int:
        """Atomically index a bundle with separate CDN and local-file provenance.

        pool_token is the CDN URL token (formerly accepted as content_hash).
        manifest_content_md5 is manifest field 2. Actual local size, MD5, and
        SHA-256 are measured from the exact file being indexed. When supplied,
        expected_local_sha256 binds those bytes to the completed inspection.
        The deprecated content_hash keyword remains as a compatibility alias.
        """
        normalized_raw_path = str(raw_path or "").replace("\\", "/").strip()
        if not normalized_raw_path:
            raise ValueError("A manifest-relative or local bundle path is required.")

        normalized_manifest = str(manifest_name or "").strip()
        normalized_name = str(original_name or "").strip() or Path(normalized_raw_path).name
        resolved_pool_token = pool_token if pool_token is not None else content_hash
        normalized_pool_token = str(resolved_pool_token or "").strip().casefold()
        normalized_md5 = str(manifest_content_md5 or "").strip().casefold()
        normalized_local_path = Path(local_path).expanduser().resolve()
        normalized_local = str(normalized_local_path)
        version = max(0, int(truth_version or 0))
        size = max(0, int(expected_size or 0))
        normalized_bounds_profile = str(text_bounds_profile or "preview").strip().casefold()
        normalized_typetree_fp = str(typetree_fingerprint or "").strip()
        if normalized_bounds_profile not in VALID_TEXT_BOUNDS_PROFILES:
            raise ValueError(
                f"Invalid text_bounds_profile {text_bounds_profile!r}; "
                f"expected one of {sorted(VALID_TEXT_BOUNDS_PROFILES)}."
            )
        actual_size, local_md5, local_sha256 = _local_file_integrity(
            normalized_local_path,
            expected_size=size,
            manifest_content_md5=normalized_md5,
        )
        if expected_local_sha256 is not None:
            expected_sha256 = str(expected_local_sha256).strip().casefold()
            if re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None:
                raise ValueError(
                    "Expected local SHA-256 must be exactly 64 hexadecimal characters."
                )
            if local_sha256 != expected_sha256:
                raise RuntimeError(
                    "Local bundle changed after inspection and before inventory commit."
                )
        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        records = list(objects)
        rows = [self._record_values(record) for record in records]
        derived_scan_status = self._derive_bundle_scan_status(rows)
        if text_scan_status is None:
            resolved_scan_status = derived_scan_status
        else:
            resolved_scan_status = str(text_scan_status).strip().casefold()
            if resolved_scan_status not in VALID_TEXT_SCAN_STATUSES:
                raise ValueError(
                    f"Invalid text_scan_status {text_scan_status!r}; "
                    f"expected one of {sorted(VALID_TEXT_SCAN_STATUSES)}."
                )
            if resolved_scan_status == "complete" and derived_scan_status != "complete":
                resolved_scan_status = derived_scan_status

        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                INSERT INTO bundles (
                    truth_version, manifest_name, raw_path, original_name,
                    pool_token, manifest_content_md5, expected_size, actual_size,
                    local_md5, local_sha256, local_path, indexed_at,
                    text_scan_version, text_scan_status, text_bounds_profile,
                    typetree_fingerprint
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (truth_version, manifest_name, raw_path, pool_token)
                DO UPDATE SET
                    original_name = excluded.original_name,
                    manifest_content_md5 = excluded.manifest_content_md5,
                    expected_size = excluded.expected_size,
                    actual_size = excluded.actual_size,
                    local_md5 = excluded.local_md5,
                    local_sha256 = excluded.local_sha256,
                    local_path = excluded.local_path,
                    indexed_at = excluded.indexed_at,
                    text_scan_version = excluded.text_scan_version,
                    text_scan_status = excluded.text_scan_status,
                    text_bounds_profile = excluded.text_bounds_profile,
                    typetree_fingerprint = excluded.typetree_fingerprint
                """,
                (
                    version,
                    normalized_manifest,
                    normalized_raw_path,
                    normalized_name,
                    normalized_pool_token,
                    normalized_md5,
                    size,
                    actual_size,
                    local_md5,
                    local_sha256,
                    normalized_local,
                    timestamp,
                    UNITY_TEXT_SCAN_VERSION,
                    resolved_scan_status,
                    normalized_bounds_profile,
                    normalized_typetree_fp,
                ),
            )
            bundle_row = connection.execute(
                """
                SELECT bundle_id FROM bundles
                WHERE truth_version = ?
                  AND manifest_name = ?
                  AND raw_path = ?
                  AND pool_token = ?
                """,
                (version, normalized_manifest, normalized_raw_path, normalized_pool_token),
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
                        bundle_id, object_index, path_id, object_type, object_name, container, name_error,
                        script_name, script_namespace, script_assembly,
                        content_parser, content_parse_status, content_parse_error,
                        text_truncated, text_truncation_reason, payload_kind
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (bundle_id, object_index, *row)
                        for object_index, row in enumerate(rows)
                    ],
                )

            for object_index, (record, row) in enumerate(zip(records, rows)):
                text_fields = self._record_texts(record)
                if not text_fields:
                    continue
                object_row = connection.execute(
                    """
                    SELECT object_id FROM unity_objects
                    WHERE bundle_id = ? AND object_index = ?
                    """,
                    (bundle_id, object_index),
                ).fetchone()
                if object_row is None:
                    continue
                object_id = int(object_row["object_id"])
                connection.executemany(
                    """
                    INSERT OR IGNORE INTO unity_object_texts (
                        object_id, field_path, source_text
                    )
                    VALUES (?, ?, ?)
                    """,
                    [
                        (object_id, field_path, source_text)
                        for field_path, source_text in text_fields
                    ],
                )
        return len(rows)

    def contains_bundle(
        self,
        *,
        truth_version: int | None,
        manifest_name: str,
        raw_path: str,
        pool_token: str | None = None,
        expected_size: int,
        content_hash: str | None = None,
        manifest_content_md5: str = "",
        local_sha256: str | None = None,
    ) -> bool:
        """Check CDN identity and any supplied manifest/local-byte digests."""
        resolved_pool_token = pool_token if pool_token is not None else content_hash
        sql = """
            SELECT 1 FROM bundles
            WHERE truth_version = ?
              AND manifest_name = ?
              AND raw_path = ?
              AND pool_token = ?
              AND expected_size = ?
        """
        parameters: list[object] = [
            max(0, int(truth_version or 0)),
            str(manifest_name or "").strip(),
            str(raw_path or "").replace("\\", "/").strip(),
            str(resolved_pool_token or "").strip().casefold(),
            max(0, int(expected_size or 0)),
        ]
        expected_md5 = str(manifest_content_md5 or "").strip().casefold()
        if expected_md5:
            sql += " AND manifest_content_md5 = ?"
            parameters.append(expected_md5)
        if local_sha256 is not None:
            expected_local_sha256 = str(local_sha256).strip().casefold()
            if re.fullmatch(r"[0-9a-f]{64}", expected_local_sha256) is None:
                return False
            sql += " AND local_sha256 = ?"
            parameters.append(expected_local_sha256)
        sql += " LIMIT 1"
        with self._connection() as connection:
            row = connection.execute(sql, tuple(parameters)).fetchone()
        return row is not None

    def has_current_text_scan(
        self,
        *,
        truth_version: int | None,
        manifest_name: str,
        raw_path: str,
        pool_token: str | None = None,
        expected_size: int,
        content_hash: str | None = None,
        manifest_content_md5: str = "",
        local_sha256: str | None = None,
        required_bounds_profile: str = "preview",
        typetree_fingerprint: str = "",
    ) -> bool:
        """Return whether this CDN identity has a current, complete scan for the required bounds."""
        required_profile = str(required_bounds_profile or "preview").strip().casefold()
        if required_profile not in VALID_TEXT_BOUNDS_PROFILES:
            raise ValueError(
                f"Invalid required_bounds_profile {required_bounds_profile!r}; "
                f"expected one of {sorted(VALID_TEXT_BOUNDS_PROFILES)}."
            )
        expected_typetree_fp = str(typetree_fingerprint or "").strip()
        resolved_pool_token = pool_token if pool_token is not None else content_hash
        sql = """
            SELECT text_scan_version, text_scan_status, text_bounds_profile, typetree_fingerprint FROM bundles
            WHERE truth_version = ?
              AND manifest_name = ?
              AND raw_path = ?
              AND pool_token = ?
              AND expected_size = ?
        """
        parameters: list[object] = [
            max(0, int(truth_version or 0)),
            str(manifest_name or "").strip(),
            str(raw_path or "").replace("\\", "/").strip(),
            str(resolved_pool_token or "").strip().casefold(),
            max(0, int(expected_size or 0)),
        ]
        expected_md5 = str(manifest_content_md5 or "").strip().casefold()
        if expected_md5:
            sql += " AND manifest_content_md5 = ?"
            parameters.append(expected_md5)
        if local_sha256 is not None:
            expected_local_sha256 = str(local_sha256).strip().casefold()
            if re.fullmatch(r"[0-9a-f]{64}", expected_local_sha256) is None:
                return False
            sql += " AND local_sha256 = ?"
            parameters.append(expected_local_sha256)
        sql += " LIMIT 1"
        with self._connection() as connection:
            row = connection.execute(sql, tuple(parameters)).fetchone()
        if row is None:
            return False
        if int(row["text_scan_version"] or 0) < UNITY_TEXT_SCAN_VERSION:
            return False
        scan_status = str(row["text_scan_status"] or "").strip().casefold()
        if scan_status != "complete":
            return False
        bounds_profile = str(row["text_bounds_profile"] or "preview").strip().casefold()
        if required_profile == "corpus" and bounds_profile != "corpus":
            return False
        stored_typetree_fp = str(row["typetree_fingerprint"] or "").strip()
        if stored_typetree_fp != expected_typetree_fp:
            return False
        return True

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
                b.pool_token, b.pool_token AS content_hash, b.manifest_content_md5, b.actual_size, b.local_md5, b.local_sha256,
                b.expected_size,
                b.local_path,
                b.indexed_at,
                b.text_scan_status,
                b.text_bounds_profile,
                o.path_id,
                o.object_type,
                o.object_name,
                o.container,
                o.name_error,
                o.script_name,
                o.script_namespace,
                o.script_assembly,
                o.content_parser, o.content_parse_status, o.content_parse_error,
                o.text_truncated, o.text_truncation_reason, o.payload_kind,
                (
                    SELECT COUNT(*)
                    FROM unity_object_texts AS t
                    WHERE t.object_id = o.object_id
                ) AS japanese_text_count
            FROM unity_objects AS o
            JOIN bundles AS b ON b.bundle_id = o.bundle_id
            WHERE (
                o.object_name LIKE ? ESCAPE '\\'
                OR o.container LIKE ? ESCAPE '\\'
                OR o.script_name LIKE ? ESCAPE '\\'
                OR b.original_name LIKE ? ESCAPE '\\'
                OR b.raw_path LIKE ? ESCAPE '\\'
                OR EXISTS (
                    SELECT 1 FROM unity_object_texts AS t
                    WHERE t.object_id = o.object_id
                      AND t.source_text LIKE ? ESCAPE '\\'
                )
            )
        """
        parameters: list[object] = [
            pattern, pattern, pattern, pattern, pattern, pattern
        ]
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
                b.pool_token, b.pool_token AS content_hash, b.manifest_content_md5, b.expected_size, b.actual_size, b.local_md5, b.local_sha256, b.local_path, b.indexed_at,
                b.text_scan_status, b.text_bounds_profile,
                o.path_id, o.object_type, o.object_name, o.container, o.name_error,
                o.script_name, o.script_namespace, o.script_assembly,
                o.content_parser, o.content_parse_status, o.content_parse_error,
                o.text_truncated, o.text_truncation_reason, o.payload_kind,
                (
                    SELECT COUNT(*)
                    FROM unity_object_texts AS t
                    WHERE t.object_id = o.object_id
                ) AS japanese_text_count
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

    def search_japanese_text(
        self,
        query: str,
        *,
        limit: int = 250,
    ) -> list[dict[str, object]]:
        """Search extracted Japanese strings with their exact Unity/CDN provenance."""
        needle = str(query or "").strip()
        if not needle:
            raise ValueError("Enter Japanese text or an identifier to search the Unity text index.")
        escaped = needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        active_limit = max(1, min(5000, int(limit)))
        sql = """
            SELECT
                t.field_path, t.source_text,
                o.path_id, o.object_type, o.object_name, o.container,
                o.script_name, o.script_namespace, o.script_assembly,
                o.content_parser, o.content_parse_status, o.content_parse_error,
                o.text_truncated, o.text_truncation_reason, o.payload_kind,
                b.truth_version, b.manifest_name, b.raw_path, b.original_name,
                b.pool_token, b.pool_token AS content_hash, b.manifest_content_md5, b.expected_size, b.actual_size, b.local_md5, b.local_sha256, b.local_path, b.indexed_at,
                b.text_scan_status, b.text_bounds_profile
            FROM unity_object_texts AS t
            JOIN unity_objects AS o ON o.object_id = t.object_id
            JOIN bundles AS b ON b.bundle_id = o.bundle_id
            WHERE t.source_text LIKE ? ESCAPE '\\'
            ORDER BY b.truth_version DESC, b.raw_path, o.path_id, t.field_path
            LIMIT ?
        """
        with self._connection() as connection:
            return [
                dict(row)
                for row in connection.execute(sql, (pattern, active_limit)).fetchall()
            ]

    def iter_japanese_text_entries(
        self,
        *,
        batch_size: int = 500,
        limit: int | None = None,
    ) -> Iterator[dict[str, object]]:
        """Stream Unity text entries with bundle, object, and serialized field provenance."""
        active_batch_size = max(1, int(batch_size))
        active_limit = None if limit is None else max(1, int(limit))
        connection = self._connect()
        cursor = None
        emitted = 0
        try:
            cursor = connection.execute(
                """
                SELECT
                    t.field_path, t.source_text,
                    o.object_index, o.path_id, o.object_type, o.object_name, o.container,
                    o.script_name, o.script_namespace, o.script_assembly,
                    o.content_parser, o.content_parse_status, o.content_parse_error,
                    o.text_truncated, o.text_truncation_reason, o.payload_kind,
                    b.truth_version, b.manifest_name, b.raw_path, b.original_name,
                    b.pool_token, b.pool_token AS content_hash, b.manifest_content_md5, b.expected_size, b.actual_size, b.local_md5, b.local_sha256, b.local_path, b.indexed_at,
                    b.text_scan_status, b.text_bounds_profile
                FROM unity_object_texts AS t
                JOIN unity_objects AS o ON o.object_id = t.object_id
                JOIN bundles AS b ON b.bundle_id = o.bundle_id
                ORDER BY b.truth_version DESC, b.raw_path, o.path_id, t.field_path
                """
            )
            while True:
                rows = cursor.fetchmany(active_batch_size)
                if not rows:
                    break
                for row in rows:
                    values = dict(row)
                    record_key = (
                        f"truth_version={values['truth_version']}; "
                        f"manifest={values['manifest_name']}; "
                        f"path={values['raw_path']}; "
                        f"pool_token={values['pool_token']}; "
                        f"object_index={values['object_index']}; "
                        f"path_id={values['path_id']}; "
                        f"object_type={values['object_type']}"
                    )
                    context = {
                        "truth_version": values["truth_version"],
                        "manifest_name": values["manifest_name"],
                        "cdn_path": values["raw_path"],
                        "bundle_name": values["original_name"],
                        "bundle_hash": values["pool_token"],
                        "pool_token": values["pool_token"],
                        "manifest_content_md5": values["manifest_content_md5"],
                        "actual_size": values["actual_size"],
                        "local_md5": values["local_md5"],
                        "local_sha256": values["local_sha256"],
                        "bundle_size": values["expected_size"],
                        "local_path": values["local_path"],
                        "object_index": values["object_index"],
                        "path_id": values["path_id"],
                        "object_type": values["object_type"],
                        "object_name": values["object_name"],
                        "container": values["container"],
                        "script_name": values["script_name"],
                        "script_namespace": values["script_namespace"],
                        "script_assembly": values["script_assembly"],
                        "content_parser": values["content_parser"],
                        "content_parse_status": values["content_parse_status"],
                        "content_parse_error": values["content_parse_error"],
                        "text_truncated": bool(values["text_truncated"]),
                        "text_truncation_reason": values["text_truncation_reason"],
                        "payload_kind": values["payload_kind"],
                        "text_scan_status": values["text_scan_status"],
                        "text_bounds_profile": values["text_bounds_profile"],
                    }
                    title = (
                        str(values["object_name"] or "").strip()
                        or str(values["original_name"] or "").strip()
                    )
                    yield build_translation_entry(
                        source_table="unity_assetbundle",
                        record_key=record_key,
                        field_path=str(values["field_path"]),
                        source_text=str(values["source_text"]),
                        title=title,
                        context=context,
                    )
                    emitted += 1
                    if active_limit is not None and emitted >= active_limit:
                        return
        finally:
            if cursor is not None:
                cursor.close()
            connection.close()

    def find_object_identifier_matches(
        self,
        identifier_queries: Iterable[object],
        *,
        truth_version: int | None = None,
        limit: int = 2500,
        max_queries: int = 100,
    ) -> list[dict[str, object]]:
        """Find typed DB identifiers as complete tokens in scoped Unity objects.

        Query manifest_names are enforced against the local inventory as well as
        the CDN manifest search. An empty allowlist preserves the prior
        cross-manifest behavior. Story ID hits may include their indexed Japanese
        TextAsset fields so the report can inspect parsed Story content directly.
        """
        queries: list[tuple[str, str, str, tuple[str, ...]]] = []
        seen_queries: set[tuple[str, str, tuple[str, ...]]] = set()
        active_query_limit = max(1, min(100, int(max_queries)))
        for query in identifier_queries:
            if isinstance(query, Mapping):
                value = str(query.get("value", "") or "").strip()
                role = str(query.get("role", "") or "unclassified_identifier").strip()
                evidence = str(query.get("evidence", "") or "")
                kinds = query.get("manifest_kinds")
                raw_manifest_names = query.get("manifest_names", ())
            else:
                value = str(getattr(query, "value", "") or "").strip()
                role = str(getattr(query, "role", "") or "unclassified_identifier").strip()
                evidence = str(getattr(query, "evidence", "") or "")
                kinds = getattr(query, "manifest_kinds", None)
                raw_manifest_names = getattr(query, "manifest_names", ())
            if not value or len(value) < 3:
                continue
            if isinstance(kinds, str):
                kinds = (kinds,)
            if kinds is not None and "asset_bundle" not in tuple(kinds):
                continue
            if isinstance(raw_manifest_names, str):
                raw_manifest_names = (raw_manifest_names,)
            manifest_names = tuple(sorted({
                str(name).strip().casefold()
                for name in (raw_manifest_names or ())
                if str(name).strip()
            }))
            identity = (value.casefold(), role.casefold(), manifest_names)
            if identity in seen_queries:
                continue
            seen_queries.add(identity)
            queries.append((value, role, evidence, manifest_names))
            if len(queries) >= active_query_limit:
                break

        if not queries:
            return []

        active_limit = max(1, min(10000, int(limit)))
        token_patterns = {
            value: re.compile(
                rf"(?<![A-Za-z0-9]){re.escape(value)}(?![A-Za-z0-9])",
                re.IGNORECASE,
            )
            for value, _role, _evidence, _manifest_names in queries
        }
        select_sql = """
            SELECT
                b.truth_version, b.manifest_name, b.raw_path, b.original_name,
                b.pool_token, b.pool_token AS content_hash, b.manifest_content_md5, b.expected_size, b.actual_size, b.local_md5, b.local_sha256, b.local_path, b.indexed_at,
                b.text_scan_status, b.text_bounds_profile,
                o.object_id, o.path_id, o.object_type, o.object_name, o.container,
                o.name_error, o.script_name, o.script_namespace, o.script_assembly,
                o.content_parser, o.content_parse_status, o.content_parse_error,
                o.text_truncated, o.text_truncation_reason, o.payload_kind
            FROM unity_objects AS o
            JOIN bundles AS b ON b.bundle_id = o.bundle_id
        """
        where_parts: list[str] = []
        parameters: list[object] = []
        if truth_version is not None:
            where_parts.append("b.truth_version = ?")
            parameters.append(max(0, int(truth_version)))
        candidate_terms: list[str] = []
        for value, _role, _evidence, manifest_names in queries:
            term = (
                "(instr(lower(o.object_name), lower(?)) > 0 "
                "OR instr(lower(o.container), lower(?)) > 0)"
            )
            parameters.extend((value, value))
            if manifest_names:
                placeholders = ", ".join("?" for _name in manifest_names)
                term = f"({term} AND lower(b.manifest_name) IN ({placeholders}))"
                parameters.extend(manifest_names)
            candidate_terms.append(term)
        where_parts.append("(" + " OR ".join(candidate_terms) + ")")
        sql = (
            select_sql
            + " WHERE "
            + " AND ".join(where_parts)
            + " ORDER BY b.truth_version DESC, b.raw_path, o.object_type, o.path_id"
        )

        results: list[dict[str, object]] = []
        seen_matches: set[tuple[object, ...]] = set()
        with self._connection() as connection:
            rows = connection.execute(sql, tuple(parameters))
            stop = False
            for row in rows:
                record = dict(row)
                fields = (
                    ("object_name", str(record.get("object_name", "") or "")),
                    ("container", str(record.get("container", "") or "")),
                )
                for value, role, evidence, manifest_names in queries:
                    if manifest_names and str(record.get("manifest_name", "")).casefold() not in manifest_names:
                        continue
                    pattern = token_patterns[value]
                    for field_name, field_value in fields:
                        if not field_value or not pattern.search(field_value):
                            continue
                        identity = (
                            record.get("truth_version"),
                            record.get("manifest_name"),
                            record.get("raw_path"),
                            record.get("pool_token"),
                            record.get("path_id"),
                            record.get("object_type"),
                            field_name,
                            value.casefold(),
                            role.casefold(),
                            manifest_names,
                        )
                        if identity in seen_matches:
                            continue
                        seen_matches.add(identity)
                        results.append({
                            **record,
                            "matched_query": value,
                            "match_role": role,
                            "match_evidence": evidence,
                            "matched_field": field_name,
                            "matched_value": field_value,
                        })
                        if len(results) >= active_limit:
                            stop = True
                            break
                    if stop:
                        break
                if stop:
                    break

            # Only Story-ID TextAsset hits receive parsed payload text here.
            # The bounded batch lookup avoids N+1 queries and keeps ordinary
            # identifier searches metadata-only.
            story_object_ids = list(dict.fromkeys(
                int(item["object_id"])
                for item in results
                if str(item.get("match_role", "")).casefold() == "story_id"
                and str(item.get("object_type", "")).casefold() == "textasset"
            ))
            story_fields_by_object: dict[int, list[dict[str, str]]] = {}
            remaining_story_fields = 10000
            for offset in range(0, len(story_object_ids), 200):
                object_batch = story_object_ids[offset:offset + 200]
                placeholders = ", ".join("?" for _object_id in object_batch)
                text_rows = connection.execute(
                    f"""
                    SELECT object_id, field_path, source_text
                    FROM unity_object_texts
                    WHERE object_id IN ({placeholders})
                    ORDER BY object_id, field_path
                    """,
                    tuple(object_batch),
                )
                for text_row in text_rows:
                    object_id = int(text_row["object_id"])
                    object_fields = story_fields_by_object.setdefault(object_id, [])
                    if len(object_fields) >= 500 or remaining_story_fields <= 0:
                        continue
                    object_fields.append({
                        "field_path": str(text_row["field_path"]),
                        "source_text": str(text_row["source_text"]),
                    })
                    remaining_story_fields -= 1
                if remaining_story_fields <= 0:
                    break

        for item in results:
            object_id = int(item.pop("object_id"))
            if (
                str(item.get("match_role", "")).casefold() == "story_id"
                and str(item.get("object_type", "")).casefold() == "textasset"
            ):
                item["japanese_text_fields"] = story_fields_by_object.get(object_id, [])
        return results

    def find_exact_japanese_texts(
        self,
        source_texts: Iterable[str],
        *,
        truth_version: int | None = None,
        limit: int = 5000,
        batch_size: int = 200,
    ) -> list[dict[str, object]]:
        """Find exact serialized Unity strings for DB text cross-reference.

        Unlike search_japanese_text(), this uses equality rather than LIKE, so
        prefixes, substrings, and SQL wildcard characters can never be treated
        as an exact text correlation. Results retain full bundle/object/field
        provenance and may be restricted to one active TruthVersion.
        """
        unique_texts = tuple(dict.fromkeys(
            str(value)
            for value in source_texts
            if isinstance(value, str) and value.strip()
        ))
        if not unique_texts:
            return []

        active_limit = max(1, min(10000, int(limit)))
        active_batch_size = max(1, min(800, int(batch_size)))
        results: list[dict[str, object]] = []
        base_sql = """
            SELECT
                t.field_path, t.source_text,
                o.path_id, o.object_type, o.object_name, o.container,
                o.script_name, o.script_namespace, o.script_assembly,
                o.content_parser, o.content_parse_status, o.content_parse_error,
                o.text_truncated, o.text_truncation_reason, o.payload_kind,
                b.truth_version, b.manifest_name, b.raw_path, b.original_name,
                b.pool_token, b.pool_token AS content_hash, b.manifest_content_md5, b.expected_size, b.actual_size, b.local_md5, b.local_sha256, b.local_path, b.indexed_at,
                b.text_scan_status, b.text_bounds_profile
            FROM unity_object_texts AS t
            JOIN unity_objects AS o ON o.object_id = t.object_id
            JOIN bundles AS b ON b.bundle_id = o.bundle_id
            WHERE t.source_text IN ({placeholders})
        """
        with self._connection() as connection:
            for offset in range(0, len(unique_texts), active_batch_size):
                batch = unique_texts[offset:offset + active_batch_size]
                placeholders = ", ".join("?" for _value in batch)
                sql = base_sql.format(placeholders=placeholders)
                parameters: list[object] = list(batch)
                if truth_version is not None:
                    sql += " AND b.truth_version = ?"
                    parameters.append(max(0, int(truth_version)))
                sql += (
                    " ORDER BY b.truth_version DESC, b.raw_path, "
                    "o.path_id, t.field_path LIMIT ?"
                )
                remaining = active_limit - len(results)
                if remaining <= 0:
                    break
                parameters.append(remaining)
                rows = connection.execute(sql, tuple(parameters)).fetchall()
                results.extend(dict(row) for row in rows)
                if len(results) >= active_limit:
                    break
        return results

    def stats(self) -> AssetInventoryStats:
        with self._connection() as connection:
            bundle_count = int(
                connection.execute("SELECT COUNT(*) FROM bundles").fetchone()[0]
            )
            object_count = int(
                connection.execute("SELECT COUNT(*) FROM unity_objects").fetchone()[0]
            )
            japanese_text_count = int(
                connection.execute("SELECT COUNT(*) FROM unity_object_texts").fetchone()[0]
            )
        return AssetInventoryStats(bundle_count, object_count, japanese_text_count)


__all__ = [
    "AssetInventory",
    "AssetInventoryStats",
    "INVENTORY_FILENAME",
    "INVENTORY_SCHEMA_VERSION",
    "UNITY_TEXT_SCAN_VERSION",
    "UnityObjectRecord",
    "UnityTextField",
]
