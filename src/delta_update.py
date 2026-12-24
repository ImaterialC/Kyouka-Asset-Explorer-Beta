from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping
from urllib.parse import quote

from .download_handoff import is_cdb_or_sig_path
from .files import CdbFile
from .metadata_asset_links import MetadataAssetMatch
from .metadata_catalog import MetadataSearchResult
from .translation_export import extract_translation_entries


STATE_FILENAME = ".kyouka_delta_state.json"
MAX_MASTER_ROWS_PER_TABLE = 250_000
MAX_RECENT_MASTER_CHANGES = 5_000
_STATE_LOCK = threading.RLock()


@contextmanager
def _state_transaction_lock(path: Path) -> Iterator[None]:
    """Serialize a complete Delta state transaction across threads and processes.

    The lock file is deliberately persistent: unlinking it after release can
    let another process lock a different inode at the same path.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(f"{path.name}.lock")
    with _STATE_LOCK:
        with lock_path.open("a+b") as lock_file:
            if os.name == "nt":
                import msvcrt

                # msvcrt.locking can lock a byte range beyond EOF. Do not
                # write an initialization byte here: competing processes may
                # open the persistent lock file at the same time, and Windows
                # can deny the later flush because of the other open handle.
                lock_file.seek(0)
                while True:
                    try:
                        msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        # LK_LOCK has a finite retry window on Windows. Poll
                        # non-blocking instead so long DB snapshots cannot make
                        # a healthy competing process fail after ten seconds.
                        time.sleep(0.05)
                try:
                    yield
                finally:
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


UNIT_RECORD_FIELDS: dict[str, tuple[str, ...]] = {
    "unit_data": ("unit_id", "prefab_id", "prefab_id_battle"),
    "unit_profile": ("unit_id", "prefab_id"),
    "unit_comments": ("unit_id",),
    "room_unit_comments": ("unit_id",),
    "room_unit_comment": ("unit_id",),
    "unit_skill_data": ("unit_id",),
    "unit_skill_data_rf": ("unit_id",),
    "unit_background": ("unit_id", "bg_id"),
    "story_detail": ("requirement_id", "story_id"),
    "still": ("unit_id", "unit_id_1"),
}
EVENT_RECORD_FIELDS: dict[str, tuple[str, ...]] = {
    "event_story_detail": ("story_id",),
    "seven_story_data": ("story_id",),
}

# Broader translation coverage from the curated MetadataCatalog categories.
# Tables in this map contribute changed Master DB translation rows. Only the
# narrower UNIT_RECORD_FIELDS / EVENT_RECORD_FIELDS maps may assign CDN scope tags.
MASTER_TRANSLATION_FIELDS: dict[str, tuple[str, ...]] = {
    **UNIT_RECORD_FIELDS,
    **EVENT_RECORD_FIELDS,
    "skill_data": ("skill_id",),
    "skill_action": ("action_id",),
    "unit_enemy_data": ("unit_id", "prefab_id"),
    "enemy_comment_override": ("enemy_id",),
    "dear_story_detail": ("story_id",),
    "tower_story_detail": ("story_id",),
    "caravan_navi_comment": ("comment_id",),
    "event_navi_comment": ("comment_id",),
    "seven_navi_comment": ("comment_id",),
    "navi_comment": ("comment_id",),
    "bsm_navi_comment": ("comment_id",),
    "empress_sfc_navi_comment": ("comment_id",),
    "kmk_navi_comment": ("comment_id",),
    "mre_navi_comment": ("comment_id",),
    "nbb_navi_comment": ("comment_id",),
    "obtent_navi_comment": ("comment_id",),
    "pkb_navi_comment": ("comment_id",),
    "sd_navi_comment": ("comment_id",),
    "sfc_navi_comment": ("comment_id",),
    "ttk_navi_comment": ("comment_id",),
    "login_bonus_message_data": ("id",),
    "hatsune_diary_script": ("id",),
    "voice_group": ("id",),
    "voice_group_chara": ("id",),
}


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError, OverflowError):
        return default


def _safe_string_tuple(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,) if value else ()
    if not isinstance(value, (list, tuple, set)):
        return ()
    return tuple(str(item) for item in value if item not in (None, ""))


@dataclass(frozen=True)
class ManifestTarget:
    """One exact, versioned CDN manifest target and its local storage path."""

    manifest_name: str
    kind: str
    asset_name: str
    cdn_path: str
    local_path: str
    content_hash: str
    size: int
    reason: str = ""
    tags: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()

    @property
    def is_cdb_or_sig(self) -> bool:
        # Legacy Delta snapshots label Master Data files as asset bundles.
        return self.kind.strip().casefold() == "cdb" or is_cdb_or_sig_path(
            self.cdn_path, self.asset_name, self.local_path
        )

    @property
    def identity(self) -> tuple[str, str, str]:
        return (
            self.kind.casefold(),
            self.manifest_name.casefold(),
            self.cdn_path.replace("\\", "/").casefold(),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "manifest_name": self.manifest_name,
            "kind": self.kind,
            "asset_name": self.asset_name,
            "cdn_path": self.cdn_path,
            "local_path": self.local_path,
            "content_hash": self.content_hash,
            "size": self.size,
            "reason": self.reason,
            "tags": list(self.tags),
            "evidence": list(self.evidence),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ManifestTarget":
        return cls(
            manifest_name=str(value.get("manifest_name", "") or ""),
            kind=str(value.get("kind", "") or ""),
            asset_name=str(value.get("asset_name", "") or ""),
            cdn_path=str(value.get("cdn_path", "") or ""),
            local_path=str(value.get("local_path", "") or ""),
            content_hash=str(value.get("content_hash", "") or ""),
            size=max(0, _safe_int(value.get("size", 0))),
            reason=str(value.get("reason", "") or ""),
            tags=_safe_string_tuple(value.get("tags", ())),
            evidence=_safe_string_tuple(value.get("evidence", ())),
        )

    def to_metadata_match(self) -> MetadataAssetMatch:
        return MetadataAssetMatch(
            manifest_name=self.manifest_name,
            asset_name=self.asset_name,
            kind=self.kind,
            size=self.size,
            path=self.local_path,
            hash=self.content_hash,
            matched_queries=tuple(self.evidence),
            match_roles=self.tags,
            match_evidence=self.evidence,
            raw_path=self.cdn_path,
        )


@dataclass(frozen=True)
class ManifestDiff:
    added: tuple[ManifestTarget, ...] = ()
    changed: tuple[ManifestTarget, ...] = ()
    removed: tuple[ManifestTarget, ...] = ()


@dataclass(frozen=True)
class ChangedMasterRecord:
    table: str
    row_key: str
    identifiers: Mapping[str, str]


@dataclass
class DeltaPlan:
    baseline_initialized: bool
    baseline_truth_version: int | None
    current_truth_version: int
    added_count: int = 0
    changed_count: int = 0
    removed_count: int = 0
    changed_master_records: int = 0
    changed_master_items: list[ChangedMasterRecord] = field(default_factory=list)
    master_snapshot_truncated_tables: list[str] = field(default_factory=list)
    master_baseline_initialized: bool = False
    master_snapshot_available: bool = False
    pending_master_translation_items: list[ChangedMasterRecord] = field(default_factory=list)
    pending_targets: list[ManifestTarget] = field(default_factory=list)
    unit_candidate_count: int = 0
    event_candidate_count: int = 0
    state_path: Path | None = None
    warnings: list[str] = field(default_factory=list)

    def select(self, scope: str = "all", *, include_media: bool = False) -> list[ManifestTarget]:
        active_scope = str(scope or "all").casefold()
        if active_scope not in {"all", "event", "unit"}:
            raise ValueError(f"Unknown delta scope: {scope}")
        selected = [
            target
            for target in self.pending_targets
            if (include_media or target.kind == "asset_bundle")
            and (active_scope == "all" or active_scope in target.tags)
            and not target.is_cdb_or_sig
        ]
        return sorted(
            selected,
            key=lambda item: (
                item.kind,
                item.manifest_name.casefold(),
                item.asset_name.casefold(),
                item.cdn_path.casefold(),
            ),
        )


def _relative_path(path_value: Any, base_dir: Any) -> str:
    path = Path(path_value)
    if base_dir is not None:
        try:
            return path.relative_to(Path(base_dir)).as_posix()
        except (ValueError, TypeError):
            pass
    return path.as_posix()


def build_manifest_targets(manifests: Iterable[Any]) -> list[ManifestTarget]:
    """Materialize exact targets from asset, sound, and movie manifest objects."""
    targets: list[ManifestTarget] = []
    seen: set[tuple[str, str, str]] = set()
    kind_by_manifest = {
        "Manifest": "asset_bundle",
        "SoundManifest": "sound",
        "MovieManifest": "movie",
    }
    for manifest in manifests:
        manifest_name = str(getattr(manifest, "name", "") or "")
        kind = kind_by_manifest.get(type(manifest).__name__)
        if not manifest_name or kind is None:
            continue
        base_dir = getattr(manifest, "_base_dir", None)
        for item in manifest.files:
            if isinstance(item, CdbFile) or str(getattr(item, "kind", "")).strip().casefold() == "cdb":
                continue
            asset_name = str(getattr(item, "name", "") or "")
            item_path = getattr(item, "path", "")
            local_path = _relative_path(item_path, base_dir) if item_path else ""
            raw_path = getattr(item, "raw_path", None)
            if raw_path is None or not str(raw_path).strip():
                # Compatibility fallback for older or synthetic file objects.
                raw_path = getattr(item, "_path", "")
            cdn_path = Path(raw_path).as_posix() if raw_path else local_path
            if not asset_name or not cdn_path or is_cdb_or_sig_path(cdn_path, asset_name, local_path):
                continue
            target = ManifestTarget(
                manifest_name=manifest_name,
                kind=kind,
                asset_name=asset_name,
                cdn_path=cdn_path,
                local_path=local_path,
                content_hash=str(getattr(item, "hash", "") or ""),
                size=max(0, int(getattr(item, "size", 0) or 0)),
            )
            if target.identity in seen:
                continue
            seen.add(target.identity)
            targets.append(target)
    return targets


def _target_state_key(target: ManifestTarget) -> tuple[str, str, str]:
    return target.identity


def diff_manifest_targets(
    previous: Iterable[ManifestTarget],
    current: Iterable[ManifestTarget],
) -> ManifestDiff:
    """Compare targets by typed manifest/path identity, then hash and expected size."""
    old_by_key = {_target_state_key(item): item for item in previous}
    new_by_key = {_target_state_key(item): item for item in current}
    added: list[ManifestTarget] = []
    changed: list[ManifestTarget] = []
    removed: list[ManifestTarget] = []
    for key, target in new_by_key.items():
        old = old_by_key.get(key)
        if old is None:
            added.append(ManifestTarget(**{**target.__dict__, "reason": "added"}))
        elif (
            old.content_hash.casefold() != target.content_hash.casefold()
            or old.size != target.size
        ):
            changed.append(ManifestTarget(**{**target.__dict__, "reason": "changed"}))
    for key, target in old_by_key.items():
        if key not in new_by_key:
            removed.append(target)
    return ManifestDiff(tuple(added), tuple(changed), tuple(removed))


def _readonly_connection(path: Path) -> sqlite3.Connection:
    uri = f"file:{quote(path.resolve().as_posix(), safe='/:')}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _is_invalid_derived_master_db(path: Path) -> bool:
    """Reject corrupt/unvalidated derived CDB caches before Delta snapshotting."""
    from .cdb_master_adapter import (
        MASTER_CDB_PROVENANCE_FILENAME,
        is_matching_adapter_contract,
    )
    from .config import MASTER_CDB_DERIVED_FILENAME, MASTER_DB_SOURCE_OFFICIAL_CDB
    from .db_updater import DatabaseUpdater, MIN_DERIVED_TABLES

    prov_path = path.with_name(MASTER_CDB_PROVENANCE_FILENAME)
    is_canonical_derived = path.name == MASTER_CDB_DERIVED_FILENAME
    prov_data: Mapping[str, Any] | None = None
    if prov_path.is_file():
        try:
            parsed = json.loads(prov_path.read_text(encoding="utf-8"))
            if isinstance(parsed, Mapping):
                prov_data = parsed
        except (OSError, json.JSONDecodeError):
            prov_data = None

    recorded_filename = (
        str(prov_data.get("derived_db_filename") or "").strip()
        if prov_data is not None
        else ""
    )
    prov_claims_path = bool(recorded_filename and recorded_filename == path.name)

    # Never misclassify non-CDB master.db or .bak baselines just because a stale
    # or corrupted cdb_master_provenance.json sits in the same directory.
    if not is_canonical_derived and not prov_claims_path:
        return False

    # Confirmed derived targets fail closed when provenance is missing, corrupt,
    # mismatched, or fails validation.
    if prov_data is None:
        return True
    if prov_data.get("provider") != MASTER_DB_SOURCE_OFFICIAL_CDB:
        return True
    if recorded_filename and recorded_filename != path.name:
        return True
    if not is_matching_adapter_contract(prov_data):
        return True

    expected_sha = str(prov_data.get("derived_db_sha256") or "").strip().casefold()
    if len(expected_sha) != 64 or any(c not in "0123456789abcdef" for c in expected_sha):
        return True
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return True
    if digest.hexdigest() != expected_sha:
        return True

    return not DatabaseUpdater.validate_database_file(
        path, min_tables=MIN_DERIVED_TABLES
    ).valid


def build_master_record_snapshot(database_path: Path | str) -> dict[str, dict[str, dict[str, Any]]]:
    """Hash selected Unit/Event metadata rows without copying translation text into state."""
    path = Path(database_path)
    if not path.is_file():
        return {}
    if _is_invalid_derived_master_db(path):
        return {}
    snapshot: dict[str, dict[str, dict[str, Any]]] = {}
    try:
        connection = _readonly_connection(path)
    except sqlite3.Error:
        return {}
    snapshot_meta: dict[str, Any] = {"row_counts": {}, "truncated_tables": []}
    try:
        qc = connection.execute("PRAGMA quick_check").fetchone()
        if not qc or str(qc[0]).casefold() != "ok":
            return {}
        tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        selected_tables = MASTER_TRANSLATION_FIELDS
        for table, id_columns in selected_tables.items():
            if table not in tables:
                continue
            quoted = table.replace('"', '""')
            info = list(connection.execute(f'PRAGMA table_info("{quoted}")'))
            columns = [str(row[1]) for row in info]
            if not columns:
                continue
            primary_columns = [
                str(row[1])
                for row in sorted(info, key=lambda row: int(row[5] or 0))
                if int(row[5] or 0) > 0
            ]
            rows: dict[str, dict[str, Any]] = {}
            has_rowid = False
            if not primary_columns:
                try:
                    cursor = connection.execute(
                        f'SELECT rowid, * FROM "{quoted}" LIMIT ?',
                        (MAX_MASTER_ROWS_PER_TABLE + 1,),
                    )
                    has_rowid = True
                except sqlite3.Error:
                    cursor = connection.execute(
                        f'SELECT * FROM "{quoted}" LIMIT ?',
                        (MAX_MASTER_ROWS_PER_TABLE + 1,),
                    )
            else:
                cursor = connection.execute(
                    f'SELECT * FROM "{quoted}" LIMIT ?',
                    (MAX_MASTER_ROWS_PER_TABLE + 1,),
                )
            truncated = False
            row_count = 0
            for index, raw_row in enumerate(cursor):
                if index >= MAX_MASTER_ROWS_PER_TABLE:
                    truncated = True
                    break
                row_id = raw_row[0] if has_rowid else None
                data_row = raw_row[1:] if has_rowid else raw_row
                values = {name: data_row[column_index] for column_index, name in enumerate(columns)}
                serialized = json.dumps(values, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":"))
                digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
                if primary_columns:
                    key_value = [values.get(name) for name in primary_columns]
                    row_key = json.dumps(key_value, ensure_ascii=False, default=str, separators=(",", ":"))
                elif has_rowid:
                    row_key = f"rowid:{row_id}"
                else:
                    row_key = f"row:{digest}:{index}"
                identifiers: dict[str, str] = {}
                identity_columns = tuple(id_columns) or tuple(primary_columns)
                for column in identity_columns:
                    value = values.get(column)
                    text = str(value).strip() if value is not None else ""
                    if text and text not in {"0", "-1"}:
                        identifiers[column] = text
                rows[row_key] = {"hash": digest, "identifiers": identifiers}
                row_count += 1
            snapshot[table] = rows
            snapshot_meta["row_counts"][table] = row_count
            if truncated:
                snapshot_meta["truncated_tables"].append(table)
    except sqlite3.Error:
        return {}
    finally:
        connection.close()
    if not snapshot:
        return {}
    snapshot["__snapshot_meta__"] = snapshot_meta
    return snapshot


def diff_master_record_snapshots(
    previous: Mapping[str, Mapping[str, Mapping[str, Any]]],
    current: Mapping[str, Mapping[str, Mapping[str, Any]]],
) -> list[ChangedMasterRecord]:
    """Return every changed row in the curated Master DB translation snapshot."""
    changed: list[ChangedMasterRecord] = []
    for table, current_rows in current.items():
        if table == "__snapshot_meta__":
            continue
        previous_rows = previous.get(table, {})
        for row_key, item in current_rows.items():
            old = previous_rows.get(row_key)
            if old is not None and str(old.get("hash", "")) == str(item.get("hash", "")):
                continue
            identifiers = item.get("identifiers", {})
            if isinstance(identifiers, Mapping):
                changed.append(
                    ChangedMasterRecord(
                        table=table,
                        row_key=row_key,
                        identifiers={str(k): str(v) for k, v in identifiers.items()},
                    )
                )
    return changed


def export_changed_master_translation_entries(
    database_path: Path | str,
    records: Iterable[ChangedMasterRecord],
    destination: Path | str,
) -> tuple[int, Path | None]:
    """Export only changed/new Master DB rows as provenance-preserving translation JSON."""
    path = Path(database_path)
    if not path.is_file():
        return 0, None
    try:
        connection = _readonly_connection(path)
    except sqlite3.Error:
        return 0, None

    records = list(records)
    entries: list[dict[str, Any]] = []
    seen_entries: set[str] = set()
    try:
        tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        for record in records:
            if record.table not in tables:
                # The current Master DB no longer contains this optional/retired
                # table. It contributes no current translation rows; do not let
                # one absent table block exports from every other changed table.
                continue
            quoted_table = record.table.replace('"', '""')
            info = list(connection.execute(f'PRAGMA table_info("{quoted_table}")'))
            columns = [str(row[1]) for row in info]
            primary_columns = [
                str(row[1])
                for row in sorted(info, key=lambda row: int(row[5] or 0))
                if int(row[5] or 0) > 0
            ]
            row: tuple[Any, ...] | None = None
            key_values: list[Any] = []
            if primary_columns:
                try:
                    decoded_key = json.loads(record.row_key)
                except (json.JSONDecodeError, TypeError):
                    decoded_key = None
                if isinstance(decoded_key, list) and len(decoded_key) == len(primary_columns):
                    key_values = decoded_key
                    clauses = " AND ".join(
                        f'"{column.replace(chr(34), chr(34) * 2)}" = ?'
                        for column in primary_columns
                    )
                    row = connection.execute(
                        f'SELECT * FROM "{quoted_table}" WHERE {clauses} LIMIT 1',
                        tuple(key_values),
                    ).fetchone()
            elif record.row_key.startswith("rowid:"):
                try:
                    row_id = int(record.row_key.split(":", 1)[1])
                except (TypeError, ValueError):
                    return 0, None
                row = connection.execute(
                    f'SELECT * FROM "{quoted_table}" WHERE rowid = ? LIMIT 1',
                    (row_id,),
                ).fetchone()
            elif record.row_key.startswith("row:"):
                expected_hash = record.row_key.split(":", 2)[1]
                cursor = connection.execute(f'SELECT * FROM "{quoted_table}" LIMIT ?', (MAX_MASTER_ROWS_PER_TABLE,))
                for candidate in cursor:
                    values = {
                        name: candidate[index]
                        for index, name in enumerate(columns)
                    }
                    serialized = json.dumps(
                        values,
                        ensure_ascii=False,
                        sort_keys=True,
                        default=str,
                        separators=(",", ":"),
                    )
                    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
                    if digest == expected_hash:
                        row = candidate
                        break

            if row is None:
                # A row that disappeared from the current table no longer needs
                # translation. For legacy hash/index identities, a changed version
                # is separately queued under its current rowid identity.
                if not primary_columns and (
                    record.row_key.startswith("row:")
                    or record.row_key.startswith("rowid:")
                ):
                    continue
                if primary_columns:
                    continue
                return 0, None
            values = {
                name: row[index]
                for index, name in enumerate(columns)
            }
            if primary_columns:
                record_key = ";".join(
                    f"{name}={values.get(name)}"
                    for name in primary_columns
                )
            else:
                record_key = record.row_key
            title = next(
                (
                    str(values[name])
                    for name in ("title", "unit_name", "name", "description", "comment")
                    if values.get(name) not in (None, "")
                ),
                record.table,
            )
            result = MetadataSearchResult(
                table_name=record.table,
                key=record_key,
                title=title,
                preview="",
                values=values,
            )
            for entry in extract_translation_entries((result,)):
                if entry["entry_id"] in seen_entries:
                    continue
                seen_entries.add(entry["entry_id"])
                entries.append(entry)
    except (sqlite3.Error, TypeError, ValueError):
        return 0, None
    finally:
        connection.close()

    output_path = Path(destination)
    existing_entries: list[dict[str, Any]] = []
    try:
        existing_data = json.loads(output_path.read_text(encoding="utf-8"))
        if not isinstance(existing_data, Mapping) or not isinstance(existing_data.get("entries"), list):
            return 0, None
        existing_entries = [
            item for item in existing_data["entries"] if isinstance(item, dict)
        ]
    except FileNotFoundError:
        existing_entries = []
    except (OSError, json.JSONDecodeError):
        # Do not overwrite an unreadable/corrupt previous translation export.
        return 0, None
    merged: dict[str, dict[str, Any]] = {
        str(item.get("entry_id", "")): item
        for item in existing_entries
        if item.get("entry_id")
    }
    new_entries = 0
    for item in entries:
        entry_id = str(item["entry_id"])
        old_item = merged.get(entry_id)
        if old_item is None:
            merged[entry_id] = item
            new_entries += 1
            continue
        if old_item != item:
            refreshed = {**old_item, **item}
            old_source = old_item.get("source_text")
            new_source = item.get("source_text")
            # Translator-owned fields are not part of the current exporter schema.
            # Preserve them when source metadata is refreshed.
            for key, value in old_item.items():
                if key not in item and key not in {"previous_source_text", "translation_review_required"}:
                    refreshed[key] = value
            # The exporter emits an empty translation field by default. Never let
            # that placeholder erase text already entered by the user/translator.
            if old_item.get("translation") not in (None, ""):
                refreshed["translation"] = old_item["translation"]
            if old_source != new_source:
                refreshed["previous_source_text"] = old_source
                refreshed["translation_review_required"] = True
            merged[entry_id] = refreshed
            new_entries += 1
    all_entries = list(merged.values())
    temporary = output_path.with_name(output_path.name + ".tmp")
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "source": "Master DB delta",
                    "new_entries_this_scan": new_entries,
                    "entry_count": len(all_entries),
                    "entries": all_entries,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        temporary.replace(output_path)
    except OSError:
        return 0, None
    finally:
        temporary.unlink(missing_ok=True)
    return new_entries, output_path


def _master_index_records(
    snapshot: Mapping[str, Mapping[str, Mapping[str, Any]]],
    *,
    excluded_tables: Iterable[str] = (),
) -> list[ChangedMasterRecord]:
    """Build a typed ID index from the current Master DB snapshot for new CDN targets."""
    excluded = set(excluded_tables)
    result: list[ChangedMasterRecord] = []
    for table, rows in snapshot.items():
        if table == "__snapshot_meta__" or table in excluded or not isinstance(rows, Mapping):
            continue
        if table not in UNIT_RECORD_FIELDS and table not in EVENT_RECORD_FIELDS:
            continue
        for row_key, item in rows.items():
            if not isinstance(item, Mapping):
                continue
            identifiers = item.get("identifiers", {})
            if not isinstance(identifiers, Mapping) or not identifiers:
                continue
            result.append(
                ChangedMasterRecord(
                    table=table,
                    row_key=str(row_key),
                    identifiers={str(k): str(v) for k, v in identifiers.items()},
                )
            )
    return result


def _scope_ids(records: Iterable[ChangedMasterRecord]) -> dict[str, list[tuple[str, str]]]:
    result: dict[str, list[tuple[str, str]]] = {"unit": [], "event": []}
    for record in records:
        if record.table in EVENT_RECORD_FIELDS:
            fields = EVENT_RECORD_FIELDS[record.table]
            scope = "event"
        elif record.table in UNIT_RECORD_FIELDS:
            fields = UNIT_RECORD_FIELDS[record.table]
            scope = "unit"
        else:
            continue
        for field_name in fields:
            if record.table == "story_detail" and field_name == "requirement_id":
                # Only the verified character-story ID family maps requirement_id
                # to a Unit. Other Story requirements are not Unit identifiers.
                if not str(record.identifiers.get("story_id", "")).startswith("1"):
                    continue
            value = record.identifiers.get(field_name, "")
            if value.isdigit() and value not in {"0", "-1"}:
                pair = (value, f"master.db {record.table}.{field_name}={value}")
                if pair not in result[scope]:
                    result[scope].append(pair)
    return result


def classify_manifest_targets(
    targets: Iterable[ManifestTarget],
    changed_records: Iterable[ChangedMasterRecord],
) -> list[ManifestTarget]:
    """Attach Unit/Event candidate tags using changed, typed Master DB identifiers.

    Candidate lookup is token-based and bounded by the number of numeric tokens in
    each manifest name/path, rather than scanning every changed DB identifier for
    every manifest target. Numeric filename/path tokens remain candidate evidence
    only; they are not proof of semantic ownership.
    """
    identifiers = _scope_ids(changed_records)
    identifier_lookup: dict[str, list[tuple[str, str]]] = {}
    for scope, values in identifiers.items():
        for value, evidence in values:
            identifier_lookup.setdefault(value, []).append((scope, evidence))

    results: list[ManifestTarget] = []
    for target in targets:
        search_text = f"{target.asset_name} {target.cdn_path} {target.local_path}"
        tags = set(target.tags)
        evidence = list(target.evidence)
        for token in re.findall(r"(?<![0-9])[0-9]+(?![0-9])", search_text):
            for scope, note in identifier_lookup.get(token, ()):
                tags.add(scope)
                candidate_note = (
                    f"{note}; numeric-token filename/path match only (candidate)"
                )
                if candidate_note not in evidence:
                    evidence.append(candidate_note)
        results.append(
            ManifestTarget(
                manifest_name=target.manifest_name,
                kind=target.kind,
                asset_name=target.asset_name,
                cdn_path=target.cdn_path,
                local_path=target.local_path,
                content_hash=target.content_hash,
                size=target.size,
                reason=target.reason,
                tags=tuple(sorted(tags)),
                evidence=tuple(evidence),
            )
        )
    return results


def _state_path(output_dir: Path | str) -> Path:
    return Path(output_dir).expanduser().resolve() / STATE_FILENAME


def _load_state(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise RuntimeError(
            f"Delta state is unreadable; refusing to reset or overwrite pending work: {path}"
        ) from exc
    if not isinstance(raw, dict):
        raise RuntimeError(
            f"Delta state has an invalid root value; refusing to reset pending work: {path}"
        )
    try:
        schema_version = int(raw.get("schema_version", 0))
    except (TypeError, ValueError, OverflowError) as exc:
        raise RuntimeError(
            f"Delta state has an invalid schema version; refusing to reset pending work: {path}"
        ) from exc
    if schema_version != 1:
        raise RuntimeError(
            f"Unsupported Delta state schema version {schema_version}; refusing to reset pending work: {path}"
        )

    # JSON syntax alone is not enough: malformed queue fields must not be
    # normalized to empty lists by the caller and then persisted over pending
    # work. Missing fields remain compatible with earlier schema-v1 snapshots.
    expected_fields: dict[str, type] = {
        "manifest_targets": list,
        "master_records": dict,
        "pending_master_records": list,
        "recent_master_changes": list,
        "pending_master_translation_records": list,
        "pending_targets": list,
    }
    for field, expected_type in expected_fields.items():
        if field not in raw:
            continue
        value = raw[field]
        if not isinstance(value, expected_type):
            raise RuntimeError(
                f"Delta state field {field!r} must be {expected_type.__name__}; "
                f"refusing to reset pending work: {path}"
            )
        if expected_type is list and any(not isinstance(item, Mapping) for item in value):
            raise RuntimeError(
                f"Delta state field {field!r} contains a non-object entry; "
                f"refusing to reset pending work: {path}"
            )
    return raw


def _save_state(path: Path, state: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(dict(state), ensure_ascii=False, indent=2)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def prepare_delta_plan(
    *,
    output_dir: Path | str,
    current_truth_version: int,
    current_targets: Iterable[ManifestTarget],
    master_db_path: Path | str | None = None,
    previous_master_db_path: Path | str | None = None,
    baseline_truth_version: int | None = None,
    baseline_targets: Iterable[ManifestTarget] | None = None,
) -> DeltaPlan:
    """Update the pending Delta queue while retaining unselected Event/Unit changes."""
    path = _state_path(output_dir)
    current_list: list[ManifestTarget] = []
    omitted_count = 0
    for target in current_targets:
        if target.is_cdb_or_sig:
            omitted_count += 1
        else:
            current_list.append(target)
    current_by_key = {_target_state_key(item): item for item in current_list}
    with _state_transaction_lock(path):
        # Snapshot construction belongs inside the transaction. Otherwise a
        # second process can commit a newer state while this process is still
        # building its snapshot, then have that newer state overwritten.
        current_master = (
            build_master_record_snapshot(master_db_path)
            if master_db_path is not None
            else {}
        )
        state = _load_state(path)
        old_version = state.get("truth_version")
        try:
            old_version = int(old_version) if old_version is not None else None
        except (TypeError, ValueError):
            old_version = None

        old_targets: list[ManifestTarget] = []
        for item in state.get("manifest_targets", []):
            if not isinstance(item, Mapping):
                continue
            try:
                target = ManifestTarget.from_dict(item)
            except (TypeError, ValueError, KeyError):
                continue
            # Migrating an obsolete Master Data row is not a CDN removal.
            if target.manifest_name and target.kind and target.cdn_path and not target.is_cdb_or_sig:
                old_targets.append(target)
        old_master = state.get("master_records", {})
        if not isinstance(old_master, dict):
            old_master = {}
        old_pending_master = state.get("pending_master_records", [])
        if not isinstance(old_pending_master, list):
            old_pending_master = []
        old_recent_master = state.get("recent_master_changes", [])
        if not isinstance(old_recent_master, list):
            old_recent_master = []
        old_pending_translations = state.get("pending_master_translation_records", [])
        if not isinstance(old_pending_translations, list):
            old_pending_translations = []

        is_first_baseline = not bool(state)
        if is_first_baseline and baseline_targets is not None:
            old_targets = [target for target in baseline_targets if not target.is_cdb_or_sig]
            old_version = baseline_truth_version

        master_baseline_available = any(
            table != "__snapshot_meta__" for table in old_master
        )
        if is_first_baseline and not master_baseline_available and previous_master_db_path:
            old_master = build_master_record_snapshot(previous_master_db_path)
            master_baseline_available = any(
                table != "__snapshot_meta__" for table in old_master
            )
        master_baseline_initialized = not master_baseline_available

        manifest_baseline_available = bool(old_targets)
        manifest_diff = (
            diff_manifest_targets(old_targets, current_list)
            if manifest_baseline_available
            else ManifestDiff()
        )

        previous_meta = old_master.get("__snapshot_meta__", {})
        current_meta = current_master.get("__snapshot_meta__", {})
        truncated_tables = sorted(set(
            str(name)
            for meta in (previous_meta, current_meta)
            if isinstance(meta, Mapping)
            for name in meta.get("truncated_tables", ())
        ))
        # A truncated table is not a trustworthy baseline. Skip the table for this
        # comparison, refresh the persisted snapshot with the latest bounded sample,
        # and allow a later complete comparison to resume without false "new" claims.
        safe_old_master = {
            key: value for key, value in old_master.items()
            if key != "__snapshot_meta__" and key not in truncated_tables
        }
        safe_current_master = {
            key: value for key, value in current_master.items()
            if key != "__snapshot_meta__" and key not in truncated_tables
        }
        changed_master = (
            diff_master_record_snapshots(safe_old_master, safe_current_master)
            if master_baseline_available
            else []
        )

        pending_translation_map: dict[tuple[str, str], ChangedMasterRecord] = {}
        for raw_record in old_pending_translations:
            if not isinstance(raw_record, Mapping):
                continue
            table = str(raw_record.get("table", "") or "")
            row_key = str(raw_record.get("row_key", "") or "")
            raw_ids = raw_record.get("identifiers", {})
            if table and row_key and isinstance(raw_ids, Mapping):
                pending_translation_map[(table, row_key)] = ChangedMasterRecord(
                    table=table,
                    row_key=row_key,
                    identifiers={str(k): str(v) for k, v in raw_ids.items()},
                )
        for record in changed_master:
            pending_translation_map[(record.table, record.row_key)] = record
        # Translation rows are essential user work, so retain this queue without
        # applying the smaller bound used for CDN identifier lookups.
        pending_translation_items = list(pending_translation_map.values())

        # Retain typed DB changes that have not matched any manifest path yet.
        # Otherwise the state snapshot would advance and those new IDs would be
        # lost before a corresponding CDN resource appears in a later update.
        tracked_master: dict[tuple[str, str], ChangedMasterRecord] = {}
        for raw_record in old_pending_master:
            if not isinstance(raw_record, Mapping):
                continue
            table = str(raw_record.get("table", "") or "")
            row_key = str(raw_record.get("row_key", "") or "")
            raw_ids = raw_record.get("identifiers", {})
            if table in UNIT_RECORD_FIELDS or table in EVENT_RECORD_FIELDS:
                if row_key and isinstance(raw_ids, Mapping) and raw_ids:
                    tracked_master[(table, row_key)] = ChangedMasterRecord(
                        table=table,
                        row_key=row_key,
                        identifiers={str(k): str(v) for k, v in raw_ids.items()},
                    )
        for record in changed_master:
            if (record.table in UNIT_RECORD_FIELDS or record.table in EVENT_RECORD_FIELDS) and record.identifiers:
                tracked_master[(record.table, record.row_key)] = record
        active_master_changes = list(tracked_master.values())

        recent_master: dict[tuple[str, str], ChangedMasterRecord] = {}
        for raw_record in old_recent_master:
            if not isinstance(raw_record, Mapping):
                continue
            table = str(raw_record.get("table", "") or "")
            row_key = str(raw_record.get("row_key", "") or "")
            raw_ids = raw_record.get("identifiers", {})
            if table in UNIT_RECORD_FIELDS or table in EVENT_RECORD_FIELDS:
                if row_key and isinstance(raw_ids, Mapping) and raw_ids:
                    recent_master[(table, row_key)] = ChangedMasterRecord(
                        table=table,
                        row_key=row_key,
                        identifiers={str(k): str(v) for k, v in raw_ids.items()},
                    )
        for record in changed_master:
            if (record.table in UNIT_RECORD_FIELDS or record.table in EVENT_RECORD_FIELDS) and record.identifiers:
                key = (record.table, record.row_key)
                # Re-observation makes this key recent even if it already existed
                # near the front of the insertion-ordered retention map.
                recent_master.pop(key, None)
                recent_master[key] = record
        recent_master_values = list(recent_master.values())[-MAX_RECENT_MASTER_CHANGES:]

        raw_changes = [
            *manifest_diff.added,
            *manifest_diff.changed,
        ]
        # Apply recent typed Master DB IDs only to CDN additions/hash changes.
        # This catches resources arriving in a later TruthVersion without re-adding
        # every old bundle that happened to carry the same numeric token.
        current_master_index = _master_index_records(
            safe_current_master,
            excluded_tables=truncated_tables,
        )
        current_index_by_key = {
            (record.table, record.row_key): record
            for record in current_master_index
        }
        # New/changed CDN targets can belong to an existing Unit/Event even when
        # its Master DB row did not change in this version. Use the current typed
        # ID catalogue for this classification pass; DB-changing records remain a
        # separate source of candidates for unchanged CDN bundles below.
        candidate_index: dict[tuple[str, str], ChangedMasterRecord] = {
            (record.table, record.row_key): record
            for record in recent_master_values
        }
        # The current DB row is authoritative if its typed IDs changed since the
        # historical record was first observed.
        candidate_index.update(current_index_by_key)
        tagged_changes = classify_manifest_targets(raw_changes, candidate_index.values())

        # Current and not-yet-matched DB changes may discover existing CDN entries
        # that the user has not downloaded yet.
        db_candidates = classify_manifest_targets(current_list, active_master_changes)
        candidate_keys = {
            target.identity
            for target in db_candidates
            if target.tags
        }
        current_tagged_by_key = {target.identity: target for target in db_candidates}

        matched_master_ids: dict[tuple[str, str], set[str]] = {}
        for record in active_master_changes:
            matched_fields: set[str] = set()
            for column, value in record.identifiers.items():
                expected = f"master.db {record.table}.{column}={value};"
                if any(
                    any(evidence.startswith(expected) for evidence in target.evidence)
                    for target in db_candidates
                ):
                    matched_fields.add(column)
            if matched_fields:
                matched_master_ids[(record.table, record.row_key)] = matched_fields

        pending_master_out = [
            {
                "table": record.table,
                "row_key": record.row_key,
                "identifiers": {
                    column: value
                    for column, value in record.identifiers.items()
                    if column not in matched_master_ids.get(key, set())
                },
            }
            for key, record in tracked_master.items()
            if set(record.identifiers) - matched_master_ids.get(key, set())
        ]

        pending: dict[tuple[str, str, str], ManifestTarget] = {}
        for item in state.get("pending_targets", []):
            if not isinstance(item, Mapping):
                continue
            try:
                old_target = ManifestTarget.from_dict(item)
            except (TypeError, ValueError, KeyError):
                continue
            if old_target.is_cdb_or_sig:
                omitted_count += 1
                continue
            current = current_by_key.get(old_target.identity)
            if current is not None:
                pending[current.identity] = ManifestTarget(
                    manifest_name=current.manifest_name,
                    kind=current.kind,
                    asset_name=current.asset_name,
                    cdn_path=current.cdn_path,
                    local_path=current.local_path,
                    content_hash=current.content_hash,
                    size=current.size,
                    reason=old_target.reason or current.reason,
                    tags=tuple(sorted(set(old_target.tags) | set(current.tags))),
                    evidence=tuple(dict.fromkeys((*old_target.evidence, *current.evidence))),
                )

        for target in tagged_changes:
            pending[target.identity] = target

        for key in candidate_keys:
            target = current_tagged_by_key[key]
            existing = pending.get(key)
            if existing is None:
                pending[key] = ManifestTarget(
                    **{**target.__dict__, "reason": "master_db"}
                )
            else:
                merged_evidence = tuple(dict.fromkeys((*existing.evidence, *target.evidence)))
                merged_tags = tuple(sorted(set(existing.tags) | set(target.tags)))
                pending[key] = ManifestTarget(
                    **{
                        **existing.__dict__,
                        "tags": merged_tags,
                        "evidence": merged_evidence,
                    }
                )

        pending_targets = sorted(
            pending.values(),
            key=lambda item: (
                item.kind,
                item.manifest_name.casefold(),
                item.asset_name.casefold(),
            ),
        )

        has_current_master_tables = any(
            table != "__snapshot_meta__" for table in current_master
        )
        plan_warnings: list[str] = []
        if omitted_count:
            plan_warnings.append(
                f"Omitted {omitted_count:,} incoming or pending CDB/signature row(s). "
                "Use the Master Data (CDB) panel for raw files."
            )
        if master_db_path is not None and not has_current_master_tables:
            plan_warnings.append(
                f"Master DB snapshot unavailable for '{Path(master_db_path).name}': "
                "database is missing, unresolved, or failed validation."
            )

        state_out = {
            "schema_version": 1,
            "truth_version": int(current_truth_version),
            "manifest_targets": [item.to_dict() for item in current_list],
            "master_records": current_master if has_current_master_tables else old_master,
            "pending_master_records": pending_master_out,
            "recent_master_changes": [
                {
                    "table": record.table,
                    "row_key": record.row_key,
                    "identifiers": dict(record.identifiers),
                }
                for record in recent_master_values
            ],
            "pending_master_translation_records": [
                {
                    "table": record.table,
                    "row_key": record.row_key,
                    "identifiers": dict(record.identifiers),
                }
                for record in pending_translation_items
            ],
            "pending_targets": [item.to_dict() for item in pending_targets],
        }
        _save_state(path, state_out)

    return DeltaPlan(
        baseline_initialized=not manifest_baseline_available,
        baseline_truth_version=old_version,
        current_truth_version=int(current_truth_version),
        added_count=len(manifest_diff.added),
        changed_count=len(manifest_diff.changed),
        removed_count=len(manifest_diff.removed),
        changed_master_records=len(changed_master),
        changed_master_items=changed_master,
        master_snapshot_truncated_tables=truncated_tables,
        master_baseline_initialized=master_baseline_initialized,
        master_snapshot_available=has_current_master_tables,
        pending_master_translation_items=pending_translation_items,
        pending_targets=pending_targets,
        unit_candidate_count=sum("unit" in item.tags for item in pending_targets),
        event_candidate_count=sum("event" in item.tags for item in pending_targets),
        state_path=path,
        warnings=plan_warnings,
    )


def resolve_master_translation_records(
    plan: DeltaPlan,
    records: Iterable[ChangedMasterRecord],
    *,
    successful: bool,
) -> int:
    """Resolve the queued Master DB translation rows only after output is persisted."""
    if not successful or plan.state_path is None:
        return 0
    selected_keys = {(record.table, record.row_key) for record in records}
    if not selected_keys:
        return 0
    with _state_transaction_lock(plan.state_path):
        state = _load_state(plan.state_path)
        if not state:
            return 0
        old_pending = state.get("pending_master_translation_records", [])
        if not isinstance(old_pending, list):
            old_pending = []
        remaining = []
        removed = 0
        for item in old_pending:
            if not isinstance(item, Mapping):
                continue
            key = (
                str(item.get("table", "") or ""),
                str(item.get("row_key", "") or ""),
            )
            if key in selected_keys:
                removed += 1
            else:
                remaining.append(item)
        state["pending_master_translation_records"] = remaining
        _save_state(plan.state_path, state)
    return removed


def resolve_delta_targets(
    plan: DeltaPlan,
    selected_targets: Iterable[ManifestTarget],
    *,
    successful: bool,
) -> int:
    """Remove a completed selection from the pending queue; failures stay retryable."""
    if not successful or plan.state_path is None:
        return 0
    selected_keys = {_target_state_key(item) for item in selected_targets}
    with _state_transaction_lock(plan.state_path):
        state = _load_state(plan.state_path)
        if not state:
            return 0
        old_pending: list[ManifestTarget] = []
        for item in state.get("pending_targets", []):
            if not isinstance(item, Mapping):
                continue
            try:
                target = ManifestTarget.from_dict(item)
            except (TypeError, ValueError, KeyError):
                continue
            if target.manifest_name and target.kind and target.cdn_path:
                old_pending.append(target)
        remaining = [
            item for item in old_pending
            if _target_state_key(item) not in selected_keys
        ]
        removed_count = len(old_pending) - len(remaining)
        state["pending_targets"] = [item.to_dict() for item in remaining]
        _save_state(plan.state_path, state)
    return removed_count


def discover_cached_manifest_versions(output_dir: Path | str, current_version: int) -> list[int]:
    """List locally cached older TruthVersions without assuming a fixed increment."""
    root = Path(output_dir).expanduser().resolve() / "manifests"
    if not root.is_dir():
        return []
    versions: list[int] = []
    for child in root.iterdir():
        if not child.is_dir() or not child.name.isdigit():
            continue
        version = int(child.name)
        if version < int(current_version):
            versions.append(version)
    return sorted(set(versions), reverse=True)


__all__ = [
    "ChangedMasterRecord",
    "DeltaPlan",
    "ManifestDiff",
    "ManifestTarget",
    "build_manifest_targets",
    "build_master_record_snapshot",
    "classify_manifest_targets",
    "diff_manifest_targets",
    "diff_master_record_snapshots",
    "discover_cached_manifest_versions",
    "export_changed_master_translation_entries",
    "resolve_master_translation_records",
    "prepare_delta_plan",
    "resolve_delta_targets",
]
