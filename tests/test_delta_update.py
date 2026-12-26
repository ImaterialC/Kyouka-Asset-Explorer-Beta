from __future__ import annotations

import json
import multiprocessing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.delta_update import (
    ChangedMasterRecord,
    ManifestTarget,
    build_manifest_targets,
    build_master_record_snapshot,
    classify_manifest_targets,
    diff_manifest_targets,
    diff_master_record_snapshots,
    export_changed_master_translation_entries,
    prepare_delta_plan,
    resolve_delta_targets,
    resolve_master_translation_records,
)
from src.files import CdbFile


def _increment_delta_state_counter(
    state_path: str,
    ready_queue: object,
    start_event: object,
    result_queue: object,
    iterations: int,
) -> None:
    """Spawn-safe worker that exercises the same transaction lock as production."""
    import time

    from src.delta_update import _load_state, _save_state, _state_transaction_lock

    try:
        ready_queue.put("ready")
        if not start_event.wait(timeout=60):
            raise TimeoutError("concurrent state test did not receive its start signal")
        path = Path(state_path)
        for _ in range(iterations):
            with _state_transaction_lock(path):
                state = _load_state(path)
                current = int(state.get("test_counter", 0))
                time.sleep(0.005)
                state["test_counter"] = current + 1
                _save_state(path, state)
        result_queue.put("ok")
    except BaseException as exc:
        result_queue.put(f"{type(exc).__name__}: {exc}")
        raise


def target(
    name: str,
    *,
    path: str | None = None,
    manifest: str = "assetmanifest",
    content_hash: str = "hash-a",
    size: int = 100,
    kind: str = "asset_bundle",
    reason: str = "",
) -> ManifestTarget:
    return ManifestTarget(
        manifest_name=manifest,
        kind=kind,
        asset_name=name,
        cdn_path=path or f"a/{name}",
        local_path=f"a/{name}",
        content_hash=content_hash,
        size=size,
        reason=reason,
    )


class ManifestDeltaTests(unittest.TestCase):
    def test_corrupt_delta_state_is_preserved_instead_of_reset(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            state_path = root / ".kyouka_delta_state.json"
            original = b"{ invalid delta state"
            state_path.write_bytes(original)

            with self.assertRaisesRegex(RuntimeError, "refusing to reset"):
                prepare_delta_plan(
                    output_dir=root,
                    current_truth_version=123456,
                    current_targets=[],
                )

            self.assertEqual(state_path.read_bytes(), original)

    def test_malformed_delta_queue_structure_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            state_path = root / ".kyouka_delta_state.json"
            original = json.dumps(
                {
                    "schema_version": 1,
                    "truth_version": 100,
                    "manifest_targets": [],
                    "master_records": {},
                    "pending_master_records": [],
                    "recent_master_changes": [],
                    "pending_master_translation_records": [],
                    "pending_targets": "not-a-list",
                }
            )
            state_path.write_text(original, encoding="utf-8")

            with self.assertRaisesRegex(RuntimeError, "pending_targets"):
                prepare_delta_plan(
                    output_dir=root,
                    current_truth_version=101,
                    current_targets=[],
                )

            self.assertEqual(state_path.read_text(encoding="utf-8"), original)

    def test_changed_old_master_key_moves_to_recent_retention_tail(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            old_db = root / "old.db"
            new_db = root / "new.db"

            def create(path: Path, first_unit_name: str) -> None:
                connection = sqlite3.connect(path)
                try:
                    connection.execute(
                        "CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, prefab_id INTEGER, unit_name TEXT)"
                    )
                    connection.execute(
                        "INSERT INTO unit_data VALUES (100, 1000, ?)",
                        (first_unit_name,),
                    )
                    connection.execute(
                        "INSERT INTO unit_data VALUES (200, 2000, 'Unchanged')"
                    )
                    connection.commit()
                finally:
                    connection.close()

            create(old_db, "Old name")
            create(new_db, "Updated name")
            old_snapshot = build_master_record_snapshot(old_db)
            state_path = root / ".kyouka_delta_state.json"
            state_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "truth_version": 100,
                        "manifest_targets": [],
                        "master_records": old_snapshot,
                        "pending_master_records": [],
                        "recent_master_changes": [
                            {
                                "table": "unit_data",
                                "row_key": "[100]",
                                "identifiers": {"unit_id": "100", "prefab_id": "1000"},
                            },
                            {
                                "table": "unit_data",
                                "row_key": "[200]",
                                "identifiers": {"unit_id": "200", "prefab_id": "2000"},
                            },
                        ],
                        "pending_master_translation_records": [],
                        "pending_targets": [],
                    }
                ),
                encoding="utf-8",
            )

            with patch("src.delta_update.MAX_RECENT_MASTER_CHANGES", 1):
                prepare_delta_plan(
                    output_dir=root,
                    current_truth_version=101,
                    current_targets=[],
                    master_db_path=new_db,
                )

            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(
                [item["row_key"] for item in saved["recent_master_changes"]],
                ["[100]"],
            )

    def test_missing_master_table_does_not_abort_other_translation_exports(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            database = root / "master.db"
            connection = sqlite3.connect(database)
            try:
                connection.execute(
                    "CREATE TABLE unit_comments (unit_id INTEGER PRIMARY KEY, comment TEXT)"
                )
                connection.execute(
                    "INSERT INTO unit_comments VALUES (100, '\u3053\u3093\u306b\u3061\u306f\u3002')"
                )
                connection.commit()
            finally:
                connection.close()

            records = [
                ChangedMasterRecord("retired_optional_table", "[1]", {}),
                ChangedMasterRecord("unit_comments", "[100]", {"unit_id": "100"}),
            ]
            destination = root / "translation" / "master_db_delta.json"
            count, output = export_changed_master_translation_entries(
                database,
                records,
                destination,
            )

            self.assertEqual(output, destination)
            self.assertEqual(count, 1)
            exported = json.loads(destination.read_text(encoding="utf-8"))
            self.assertEqual(len(exported["entries"]), 1)
            self.assertIn("\u3053\u3093\u306b\u3061\u306f\u3002", json.dumps(exported, ensure_ascii=False))

    def test_delta_discovery_omits_master_data_and_keeps_original_media_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            class Manifest:
                name = "masterdata_assetmanifest"
                _base_dir = root
                files = [
                    CdbFile(
                        "a/opaque.bin", "pool", 10, base_dir=root, content_md5="a" * 32,
                        manifest_name=name, truth_version=1000,
                    ),
                    SimpleNamespace(name="hidden", raw_path="a/masterdata_master_0003.CDB"),
                    SimpleNamespace(name="master.cdb.SIG", raw_path="a/signature"),
                    SimpleNamespace(name="local", raw_path="a/local", path=root / "local.sig"),
                    SimpleNamespace(name="typed", raw_path="a/typed", kind="CDB"),
                    SimpleNamespace(name="keep.unity3d", raw_path="a/keep.unity3d"),
                ]

            class SoundManifest:
                name = "soundmanifest"
                _base_dir = root
                files = [
                    type("SoundFileEntry", (), {
                        "name": "voice_100101.awb",
                        "hash": "voice-token",
                        "size": 123,
                        "path": root / "v" / "awb" / "voice_100101.awb",
                        "_path": Path("v/awb/voice_100101.awb"),
                        "raw_path": "v/voice_100101.awb",
                    })()
                ]

            class MovieManifest:
                name = "movie2manifest"
                _base_dir = root
                files = [
                    type("MovieFileEntry", (), {
                        "name": "ub_1001001.usm",
                        "hash": "movie-token",
                        "size": 456,
                        "path": root / "m" / "usm" / "ub_1001001.usm",
                        "_path": Path("m/usm/ub_1001001.usm"),
                        "raw_path": "m/ub_1001001.usm",
                    })()
                ]

            targets = build_manifest_targets([Manifest(), SoundManifest(), MovieManifest()])
            self.assertEqual(len(targets), 3)
            by_kind = {item.kind: item for item in targets}
            self.assertEqual(by_kind["asset_bundle"].cdn_path, "a/keep.unity3d")
            self.assertEqual(by_kind["sound"].cdn_path, "v/voice_100101.awb")
            self.assertEqual(by_kind["sound"].local_path, "v/awb/voice_100101.awb")
            self.assertEqual(by_kind["movie"].cdn_path, "m/ub_1001001.usm")
            self.assertEqual(by_kind["movie"].local_path, "m/usm/ub_1001001.usm")

    def test_legacy_master_data_is_purged_without_removals_or_queue_loss(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".kyouka_delta_state.json"
            keep = target("keep.unity3d", reason="changed")
            stale = [target("masterdata_master_0003.cdb"), target("masterdata_master_0004.cdb.sig")]
            rows = [item.to_dict() for item in [keep, *stale]]
            record = {"table": "unit_data", "row_key": "12345", "identifiers": {"unit_id": "12345"}}
            state = {
                "schema_version": 1, "truth_version": 1000,
                "manifest_targets": rows, "pending_targets": rows,
                "pending_master_records": [record],
                "pending_master_translation_records": [record],
            }
            path.write_text(json.dumps(state), encoding="utf-8")
            plan = prepare_delta_plan(
                output_dir=temp, current_truth_version=1001,
                current_targets=[target("keep.unity3d")],
            )
            self.assertEqual((plan.added_count, plan.changed_count, plan.removed_count), (0, 0, 0))
            self.assertEqual(plan.pending_targets, [keep])
            self.assertEqual(len(plan.warnings), 1)
            self.assertIn("CDB", plan.warnings[0])
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["manifest_targets"], [target("keep.unity3d").to_dict()])
            self.assertEqual(saved["pending_targets"], [keep.to_dict()])
            for field in ("pending_master_records", "pending_master_translation_records"):
                self.assertEqual(saved[field], [record])

            plan.pending_targets.extend(stale)
            self.assertEqual(plan.select("all", include_media=True), [keep])
            refreshed = prepare_delta_plan(
                output_dir=temp, current_truth_version=1001, current_targets=[keep],
            )
            self.assertEqual(refreshed.warnings, [])

    def test_delta_filters_direct_inputs_and_cached_baseline_before_diff(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            keep = target("keep.unity3d")
            plan = prepare_delta_plan(
                output_dir=temp, current_truth_version=1001,
                baseline_targets=[keep, target("old.cdb")],
                current_targets=[keep, target("opaque", kind=" CDB "), target("alias", path="a/new.SIG")],
            )
            self.assertEqual((plan.added_count, plan.removed_count), (0, 0))
            self.assertEqual(plan.pending_targets, [])
            self.assertEqual(len(plan.warnings), 1)
            saved = json.loads(plan.state_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["manifest_targets"], [keep.to_dict()])

    def test_delta_uses_manifest_path_identity_and_hash_size_not_name_only(self) -> None:
        old = [
            target("unit_100.unity3d", path="a/unit_100.unity3d", content_hash="old", size=100),
            target("same_name.unity3d", path="a/old/same_name.unity3d", content_hash="same", size=50),
            target("removed.unity3d", path="a/removed.unity3d"),
        ]
        current = [
            target("unit_100.unity3d", path="a/unit_100.unity3d", content_hash="new", size=100),
            target("same_name.unity3d", path="a/new/same_name.unity3d", content_hash="same", size=50),
            target("added.unity3d", path="a/added.unity3d"),
        ]

        result = diff_manifest_targets(old, current)

        self.assertEqual([item.asset_name for item in result.added], ["same_name.unity3d", "added.unity3d"])
        self.assertEqual([item.asset_name for item in result.changed], ["unit_100.unity3d"])
        self.assertEqual([item.asset_name for item in result.removed], ["same_name.unity3d", "removed.unity3d"])
        self.assertEqual(result.changed[0].reason, "changed")

    def test_changed_master_db_rows_export_exact_japanese_source_cells(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            old_db = root / "old.db"
            new_db = root / "new.db"

            def create(
                path: Path,
                unit_text: str,
                event_text: str,
                skill_text: str,
                action_text: str,
            ) -> None:
                connection = sqlite3.connect(path)
                try:
                    connection.execute(
                        "CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, prefab_id INTEGER, unit_name TEXT)"
                    )
                    connection.execute(
                        "CREATE TABLE event_story_detail (story_id INTEGER PRIMARY KEY, title TEXT)"
                    )
                    connection.execute(
                        "CREATE TABLE skill_data (skill_id INTEGER PRIMARY KEY, name TEXT, description TEXT)"
                    )
                    connection.execute(
                        "CREATE TABLE skill_action (action_id INTEGER PRIMARY KEY, action_type INTEGER, description TEXT)"
                    )
                    connection.execute("INSERT INTO unit_data VALUES (100, 1000, ?)", (unit_text,))
                    connection.execute("INSERT INTO event_story_detail VALUES (500, ?)", (event_text,))
                    connection.execute(
                        "INSERT INTO skill_data VALUES (800, 'Skill', ?)", (skill_text,)
                    )
                    connection.execute(
                        "INSERT INTO skill_action VALUES (900, 1, ?)", (action_text,)
                    )
                    connection.commit()
                finally:
                    connection.close()

            create(
                old_db,
                "\u65e7\u30e6\u30cb\u30c3\u30c8",
                "\u65e7\u30a4\u30d9\u30f3\u30c8",
                "\u65e7\u30b9\u30ad\u30eb",
                "\u65e7\u30a2\u30af\u30b7\u30e7\u30f3",
            )
            new_texts = (
                "\u65b0\u3057\u3044\u30e6\u30cb\u30c3\u30c8",
                "\u65b0\u3057\u3044\u30a4\u30d9\u30f3\u30c8",
                "\u65b0\u3057\u3044\u30b9\u30ad\u30eb",
                "\u65b0\u3057\u3044\u30a2\u30af\u30b7\u30e7\u30f3",
            )
            create(new_db, *new_texts)
            previous = build_master_record_snapshot(old_db)
            current = build_master_record_snapshot(new_db)
            changed = diff_master_record_snapshots(previous, current)

            destination = root / "translation" / "master_db_delta.json"
            new_count, output = export_changed_master_translation_entries(
                new_db, changed, destination
            )
            self.assertEqual(new_count, 4)
            self.assertEqual(output, destination)
            import json
            payload = json.loads(destination.read_text(encoding="utf-8"))
            texts = {entry["source_text"] for entry in payload["entries"]}
            self.assertEqual(texts, set(new_texts))
            self.assertEqual(payload["new_entries_this_scan"], 4)
            self.assertEqual(payload["entry_count"], 4)

            # Re-exporting the same changed rows must not report or write duplicates.
            new_count, _ = export_changed_master_translation_entries(
                new_db, changed, destination
            )
            payload = json.loads(destination.read_text(encoding="utf-8"))
            self.assertEqual(new_count, 0)
            self.assertEqual(payload["new_entries_this_scan"], 0)
            self.assertEqual(payload["entry_count"], 4)
            unit_entry = next(
                entry for entry in payload["entries"]
                if entry["source_text"] == new_texts[0]
            )
            unit_entry["translation"] = "Existing translator work"
            destination.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            changed_again_db = root / "changed_again.db"
            revised_texts = (
                "\u66f4\u65b0\u3055\u308c\u305f\u30e6\u30cb\u30c3\u30c8",
                "\u65b0\u30a4\u30d9\u30f3\u30c8",
                "\u66f4\u65b0\u3055\u308c\u305f\u30b9\u30ad\u30eb",
                "\u66f4\u65b0\u3055\u308c\u305f\u30a2\u30af\u30b7\u30e7\u30f3",
            )
            create(changed_again_db, *revised_texts)
            next_changes = diff_master_record_snapshots(
                current,
                build_master_record_snapshot(changed_again_db),
            )
            updated_count, _ = export_changed_master_translation_entries(
                changed_again_db, next_changes, destination
            )
            updated_payload = json.loads(destination.read_text(encoding="utf-8"))
            self.assertEqual(updated_count, 4)
            updated_texts = {entry["source_text"] for entry in updated_payload["entries"]}
            self.assertEqual(updated_texts, set(revised_texts))
            refreshed_unit = next(
                entry for entry in updated_payload["entries"]
                if entry["source_text"] == revised_texts[0]
            )
            self.assertEqual(refreshed_unit["translation"], "Existing translator work")
            self.assertEqual(refreshed_unit["previous_source_text"], new_texts[0])
            self.assertTrue(refreshed_unit["translation_review_required"])

    def test_rows_without_declared_primary_keys_keep_stable_rowid_delta_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            old_db = root / "old.db"
            new_db = root / "new.db"

            def create(path: Path, japanese_text: str) -> None:
                connection = sqlite3.connect(path)
                try:
                    connection.execute(
                        "CREATE TABLE voice_group (group_name TEXT, comment TEXT)"
                    )
                    connection.execute(
                        "INSERT INTO voice_group VALUES ('Group A', ?)",
                        (japanese_text,),
                    )
                    connection.commit()
                finally:
                    connection.close()

            create(old_db, "\u53e4\u3044\u30dc\u30a4\u30b9")
            create(new_db, "\u65b0\u3057\u3044\u30dc\u30a4\u30b9")
            old_snapshot = build_master_record_snapshot(old_db)
            new_snapshot = build_master_record_snapshot(new_db)
            changed = diff_master_record_snapshots(old_snapshot, new_snapshot)
            self.assertEqual(len(changed), 1)
            self.assertEqual(changed[0].table, "voice_group")
            self.assertEqual(changed[0].row_key, "rowid:1")

            # Simulate the DB text changing again before the user exports. The
            # stable SQLite rowid lets the pending record resolve to the latest row.
            current_db = root / "current.db"
            create(current_db, "\u66f4\u65b0\u3055\u308c\u305f\u30dc\u30a4\u30b9")
            destination = root / "translation" / "voice_delta.json"
            count, saved = export_changed_master_translation_entries(
                current_db, changed, destination
            )
            self.assertEqual(count, 1)
            self.assertEqual(saved, destination)
            import json
            payload = json.loads(destination.read_text(encoding="utf-8"))
            self.assertEqual(payload["entries"][0]["source_text"], "\u66f4\u65b0\u3055\u308c\u305f\u30dc\u30a4\u30b9")

    def test_export_succeeds_with_zero_japanese_entries_and_skips_deleted_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            database = root / "master.db"
            connection = sqlite3.connect(database)
            try:
                connection.execute(
                    "CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, prefab_id INTEGER, unit_name TEXT)"
                )
                connection.execute("INSERT INTO unit_data VALUES (100, 1000, 'Unit')")
                connection.commit()
            finally:
                connection.close()
            records = [
                ChangedMasterRecord(
                    table="unit_data",
                    row_key="[100]",
                    identifiers={"unit_id": "100"},
                ),
            ]
            output = root / "translation" / "master_delta.json"
            count, saved = export_changed_master_translation_entries(database, records, output)
            self.assertEqual(count, 0)
            self.assertEqual(saved, output)
            import json
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["entry_count"], 0)
            self.assertEqual(payload["entries"], [])

            original = output.read_bytes()
            with patch("src.delta_update.os.replace", side_effect=OSError("busy")) as replace:
                self.assertEqual(export_changed_master_translation_entries(database, records, output),
                                 (0, None))
            staged, target = replace.call_args.args
            self.assertEqual((staged.parent, target), (output.parent, output))
            self.assertTrue(staged.name.startswith(f".{output.name}."))
            self.assertEqual(staged.suffix, ".tmp")
            self.assertFalse(list(output.parent.glob("*.tmp")))
            self.assertEqual(output.read_bytes(), original)

            missing = [
                ChangedMasterRecord(
                    table="unit_data",
                    row_key="[999]",
                    identifiers={"unit_id": "999"},
                ),
            ]
            count, saved = export_changed_master_translation_entries(database, missing, output)
            self.assertEqual(count, 0)
            self.assertEqual(saved, output)


    def test_size_change_is_a_delta_even_when_hash_is_unchanged(self) -> None:
        old = [target("entry.unity3d", content_hash="same", size=100)]
        current = [target("entry.unity3d", content_hash="same", size=101)]
        result = diff_manifest_targets(old, current)
        self.assertEqual(len(result.changed), 1)


class MasterDatabaseDeltaTests(unittest.TestCase):
    @staticmethod
    def _create_database(path: Path) -> None:
        connection = sqlite3.connect(path)
        try:
            connection.execute(
                "CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, prefab_id INTEGER, unit_name TEXT)"
            )
            connection.execute(
                "CREATE TABLE event_story_detail (story_id INTEGER PRIMARY KEY, title TEXT)"
            )
            connection.execute("INSERT INTO unit_data VALUES (100, 1000, 'Old Unit')")
            connection.execute("INSERT INTO event_story_detail VALUES (500, 'Old Event')")
            connection.commit()
        finally:
            connection.close()

    def test_snapshot_detects_new_and_changed_typed_unit_event_records(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            db_path = Path(temp) / "master.db"
            self._create_database(db_path)
            previous = build_master_record_snapshot(db_path)

            connection = sqlite3.connect(db_path)
            try:
                connection.execute("UPDATE unit_data SET unit_name='Updated Unit' WHERE unit_id=100")
                connection.execute("INSERT INTO unit_data VALUES (200, 2000, 'New Unit')")
                connection.execute("INSERT INTO event_story_detail VALUES (600, 'New Event')")
                connection.commit()
            finally:
                connection.close()

            current = build_master_record_snapshot(db_path)
            changed = diff_master_record_snapshots(previous, current)
            by_table = {table: [] for table in ("unit_data", "event_story_detail")}
            for item in changed:
                by_table.setdefault(item.table, []).append(item)

            self.assertEqual(len(by_table["unit_data"]), 2)
            self.assertEqual(len(by_table["event_story_detail"]), 1)
            unit_ids = {
                record.identifiers.get("unit_id")
                for record in by_table["unit_data"]
            }
            event_ids = {
                record.identifiers.get("story_id")
                for record in by_table["event_story_detail"]
            }
            self.assertEqual(unit_ids, {"100", "200"})
            self.assertEqual(event_ids, {"600"})

    def test_action_ids_and_navigation_comment_ids_are_not_misclassified_as_unit_or_event(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "master.db"
            connection = sqlite3.connect(path)
            try:
                connection.execute("CREATE TABLE skill_data (skill_id INTEGER PRIMARY KEY, name TEXT)")
                connection.execute("CREATE TABLE skill_action (action_id INTEGER PRIMARY KEY, action_type INTEGER)")
                connection.execute("CREATE TABLE event_navi_comment (comment_id INTEGER PRIMARY KEY, comment TEXT)")
                connection.execute("INSERT INTO skill_data VALUES (800, 'Skill')")
                connection.execute("INSERT INTO skill_action VALUES (900, 1)")
                connection.execute("INSERT INTO event_navi_comment VALUES (700, 'Navigation')")
                connection.commit()
            finally:
                connection.close()

            snapshot = build_master_record_snapshot(path)
            self.assertIn("skill_data", snapshot)
            self.assertIn("skill_action", snapshot)
            self.assertIn("event_navi_comment", snapshot)
            changed = diff_master_record_snapshots({}, snapshot)
            result = classify_manifest_targets(
                [
                    target("skill_800.unity3d"),
                    target("action_900.unity3d"),
                    target("event_comment_700.unity3d"),
                ],
                changed,
            )
            by_name = {item.asset_name: item for item in result}
            self.assertNotIn("unit", by_name["skill_800.unity3d"].tags)
            self.assertNotIn("unit", by_name["action_900.unity3d"].tags)
            self.assertNotIn("event", by_name["event_comment_700.unity3d"].tags)
            self.assertFalse(by_name["event_comment_700.unity3d"].evidence)

            event_story = ChangedMasterRecord(
                table="event_story_detail",
                row_key="[500]",
                identifiers={"story_id": "500"},
            )
            classified_story = classify_manifest_targets(
                [target("storydata_500.unity3d")],
                [event_story],
            )[0]
            self.assertIn("event", classified_story.tags)
            self.assertTrue(any("candidate" in note for note in classified_story.evidence))

    def test_classification_uses_current_typed_master_ids(self) -> None:
        previous = ChangedMasterRecord(
            table="unit_data",
            row_key="[100]",
            identifiers={"unit_id": "100"},
        )
        current = ChangedMasterRecord(
            table="unit_data",
            row_key="[100]",
            identifiers={"unit_id": "200"},
        )
        # The current row must be authoritative when a retained historical ID
        # and the latest row have the same stable table/primary-key identity.
        candidates = classify_manifest_targets(
            [
                target("unit_100.unity3d"),
                target("unit_200.unity3d"),
            ],
            [current],
        )
        by_name = {item.asset_name: item for item in candidates}
        self.assertIn("unit", by_name["unit_200.unity3d"].tags)
        self.assertNotIn("unit", by_name["unit_100.unity3d"].tags)

    def test_story_detail_snapshot_captures_story_id_for_scoped_candidate_check(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "master.db"
            connection = sqlite3.connect(path)
            try:
                connection.execute(
                    "CREATE TABLE story_detail (story_id INTEGER PRIMARY KEY, requirement_id INTEGER, title TEXT)"
                )
                connection.execute(
                    "INSERT INTO story_detail VALUES (10001, 120, 'Character Story')"
                )
                connection.commit()
            finally:
                connection.close()
            snapshot = build_master_record_snapshot(path)
            record = ChangedMasterRecord(
                table="story_detail",
                row_key="[10001]",
                identifiers=snapshot["story_detail"]["[10001]"]["identifiers"],
            )
            self.assertEqual(record.identifiers["story_id"], "10001")
            self.assertEqual(record.identifiers["requirement_id"], "120")

    def test_changed_record_ids_tag_only_exact_numeric_candidates(self) -> None:
        records = [
            type("Changed", (), {
                "table": "unit_data",
                "identifiers": {"unit_id": "120"},
            })(),
            type("Changed", (), {
                "table": "event_story_detail",
                "identifiers": {"story_id": "500"},
            })(),
        ]
        candidates = [
            target("unit_120.unity3d"),
            target("storydata_500.unity3d"),
            target("unit_1200.unity3d"),
            target("other.unity3d"),
        ]

        result = classify_manifest_targets(candidates, records)
        by_name = {item.asset_name: item for item in result}

        self.assertIn("unit", by_name["unit_120.unity3d"].tags)
        self.assertIn("event", by_name["storydata_500.unity3d"].tags)
        self.assertNotIn("unit", by_name["unit_1200.unity3d"].tags)
        self.assertEqual(by_name["other.unity3d"].tags, ())
        self.assertTrue(any("candidate" in item for item in by_name["unit_120.unity3d"].evidence))


class DeltaQueueTests(unittest.TestCase):
    @staticmethod
    def _create_database(path: Path, *, add_records: bool = False) -> None:
        connection = sqlite3.connect(path)
        try:
            connection.execute(
                "CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, prefab_id INTEGER, unit_name TEXT)"
            )
            connection.execute(
                "CREATE TABLE event_story_detail (story_id INTEGER PRIMARY KEY, title TEXT)"
            )
            connection.execute("INSERT INTO unit_data VALUES (100, 1000, 'Base Unit')")
            connection.execute("INSERT INTO event_story_detail VALUES (500, 'Base Event')")
            if add_records:
                connection.execute("INSERT INTO unit_data VALUES (200, 2000, 'New Unit')")
                connection.execute("INSERT INTO event_story_detail VALUES (600, 'New Event')")
            connection.commit()
        finally:
            connection.close()

    def test_delta_state_transactions_are_serialized_across_processes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            state_path = root / ".kyouka_delta_state.json"
            state_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "truth_version": 100,
                        "manifest_targets": [],
                        "master_records": {},
                        "pending_master_records": [],
                        "recent_master_changes": [],
                        "pending_master_translation_records": [],
                        "pending_targets": [],
                        "test_counter": 0,
                    }
                ),
                encoding="utf-8",
            )

            context = multiprocessing.get_context("spawn")
            ready_queue = context.Queue()
            result_queue = context.Queue()
            start_event = context.Event()
            iterations = 20
            processes = [
                context.Process(
                    target=_increment_delta_state_counter,
                    args=(str(state_path), ready_queue, start_event, result_queue, iterations),
                )
                for _ in range(2)
            ]
            try:
                for process in processes:
                    process.start()
                for _ in processes:
                    self.assertEqual(ready_queue.get(timeout=60), "ready")
                start_event.set()
                for process in processes:
                    process.join(timeout=60)
                    if process.is_alive():
                        process.terminate()
                        process.join(timeout=5)
                        self.fail("Delta state worker did not finish")
                    self.assertEqual(process.exitcode, 0)

                self.assertEqual(
                    [result_queue.get(timeout=5) for _ in processes],
                    ["ok", "ok"],
                )
                saved = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(saved["test_counter"], iterations * len(processes))
                lock_path = state_path.with_name(state_path.name + ".lock")
                self.assertTrue(lock_path.is_file())
                # Windows msvcrt locks byte zero beyond EOF; the persistent
                # coordination file must not require concurrent initialization writes.
                self.assertEqual(lock_path.stat().st_size, 0)
                self.assertEqual(list(root.glob(f".{state_path.name}.*.tmp")), [])
            finally:
                start_event.set()
                for process in processes:
                    if process.is_alive():
                        process.terminate()
                        process.join(timeout=5)
                ready_queue.close()
                result_queue.close()

    def test_initial_run_sets_baseline_without_claiming_everything_is_new(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            db_path = root / "master.db"
            self._create_database(db_path)
            current = [target("already_present.unity3d")]

            plan = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1000,
                current_targets=current,
                master_db_path=db_path,
            )

            self.assertTrue(plan.baseline_initialized)
            self.assertEqual(plan.baseline_truth_version, None)
            self.assertEqual(plan.pending_targets, [])

    def test_event_and_unit_filters_keep_unselected_pending_targets(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            db_path = root / "master.db"
            self._create_database(db_path)
            previous_targets = [target("base.unity3d")]
            first = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1000,
                current_targets=previous_targets,
                master_db_path=db_path,
            )
            self.assertTrue(first.baseline_initialized)

            self._create_database(root / "next.db", add_records=True)
            changed_targets = [
                target("base.unity3d"),
                target("unit_2000.unity3d", path="a/unit_2000.unity3d"),
                target("storydata_600.unity3d", path="a/storydata_600.unity3d"),
            ]
            plan = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=changed_targets,
                master_db_path=root / "next.db",
            )

            unit = plan.select("unit")
            event = plan.select("event")
            self.assertEqual([item.asset_name for item in unit], ["unit_2000.unity3d"])
            self.assertEqual([item.asset_name for item in event], ["storydata_600.unity3d"])
            self.assertEqual(len(plan.select("all")), 2)

            removed = resolve_delta_targets(plan, event, successful=True)
            self.assertEqual(removed, 1)
            import json
            state = json.loads(plan.state_path.read_text(encoding="utf-8"))
            pending_names = {item["asset_name"] for item in state["pending_targets"]}
            self.assertIn("unit_2000.unity3d", pending_names)
            self.assertNotIn("storydata_600.unity3d", pending_names)

            refreshed = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=changed_targets,
                master_db_path=root / "next.db",
            )
            self.assertEqual([item.asset_name for item in refreshed.select("all")], ["unit_2000.unity3d"])

    def test_unmatched_master_db_changes_are_retained_until_a_cdn_candidate_appears(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base_db = root / "base.db"
            next_db = root / "next.db"
            self._create_database(base_db)
            self._create_database(next_db, add_records=True)

            prepare_delta_plan(
                output_dir=root,
                current_truth_version=1000,
                current_targets=[target("base.unity3d")],
                master_db_path=base_db,
            )
            no_candidate = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=[target("base.unity3d")],
                master_db_path=next_db,
            )
            self.assertEqual(no_candidate.select("all"), [])

            state_path = no_candidate.state_path
            import json
            saved_state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertTrue(saved_state["pending_master_records"])

            later = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1020,
                current_targets=[
                    target("base.unity3d"),
                    target("unit_2000.unity3d", path="a/unit_2000.unity3d"),
                    target("storydata_600.unity3d", path="a/storydata_600.unity3d"),
                ],
                master_db_path=next_db,
            )
            selected = later.select("all")
            self.assertEqual(
                {item.asset_name for item in selected},
                {"unit_2000.unity3d", "storydata_600.unity3d"},
            )
            self.assertTrue(
                any("candidate" in evidence for item in selected for evidence in item.evidence)
            )
            saved_state = json.loads(state_path.read_text(encoding="utf-8"))
            pending_unit_rows = [
                item for item in saved_state["pending_master_records"]
                if item["table"] == "unit_data"
            ]
            # prefab_id=2000 matched the first CDN target, while unit_id=200
            # remains available to discover later resources using that ID.
            self.assertEqual(pending_unit_rows[0]["identifiers"], {"unit_id": "200"})
            self.assertTrue(saved_state["recent_master_changes"])

    def test_pending_changed_target_keeps_redownload_reason_and_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            old = target("unit_100.unity3d", content_hash="old", size=100)
            new = target("unit_100.unity3d", content_hash="new", size=100)
            prepare_delta_plan(
                output_dir=root,
                current_truth_version=1000,
                current_targets=[old],
            )
            first = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=[new],
            )
            self.assertEqual(first.pending_targets[0].reason, "changed")
            second = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=[new],
            )
            self.assertEqual(second.pending_targets[0].reason, "changed")

    def test_recent_master_db_ids_classify_cdn_assets_arriving_in_a_later_version(self) -> None:
        import json

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base_db = root / "base.db"
            updated_db = root / "updated.db"
            self._create_database(base_db)
            self._create_database(updated_db, add_records=True)

            prepare_delta_plan(
                output_dir=root,
                current_truth_version=1000,
                current_targets=[target("base.unity3d")],
                master_db_path=base_db,
            )
            first_delta = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=[
                    target("base.unity3d"),
                    target("unit_2000.unity3d", path="a/unit_2000.unity3d"),
                ],
                master_db_path=updated_db,
            )
            selected_first = first_delta.select("unit")
            self.assertEqual([item.asset_name for item in selected_first], ["unit_2000.unity3d"])
            resolve_delta_targets(first_delta, selected_first, successful=True)

            saved = json.loads(first_delta.state_path.read_text(encoding="utf-8"))
            self.assertTrue(saved["recent_master_changes"])

            later_delta = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1020,
                current_targets=[
                    target("base.unity3d"),
                    target("unit_2000.unity3d", path="a/unit_2000.unity3d"),
                    target("unit_2000_story.unity3d", path="a/unit_2000_story.unity3d"),
                ],
                master_db_path=updated_db,
            )
            later_unit_targets = later_delta.select("unit")
            self.assertEqual(
                [item.asset_name for item in later_unit_targets],
                ["unit_2000_story.unity3d"],
            )
            self.assertTrue(
                any("candidate" in note for note in later_unit_targets[0].evidence)
            )

    def test_unmatched_master_db_identifier_queue_does_not_drop_large_updates(self) -> None:
        import json

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            old_db = root / "old.db"
            new_db = root / "new.db"
            connection = sqlite3.connect(old_db)
            try:
                connection.execute(
                    "CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, prefab_id INTEGER, unit_name TEXT)"
                )
                connection.execute("INSERT INTO unit_data VALUES (1, 1001, 'Base')")
                connection.commit()
            finally:
                connection.close()
            connection = sqlite3.connect(new_db)
            try:
                connection.execute(
                    "CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, prefab_id INTEGER, unit_name TEXT)"
                )
                connection.executemany(
                    "INSERT INTO unit_data VALUES (?, ?, ?)",
                    [(index, 10000 + index, f"Unit {index}") for index in range(1, 2003)],
                )
                connection.commit()
            finally:
                connection.close()

            prepare_delta_plan(
                output_dir=root,
                current_truth_version=1000,
                current_targets=[target("base.unity3d")],
                master_db_path=old_db,
            )
            plan = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=[target("base.unity3d")],
                master_db_path=new_db,
            )
            state = json.loads(plan.state_path.read_text(encoding="utf-8"))
            self.assertEqual(len(state["pending_master_records"]), 2002)

    def test_master_db_table_truncation_is_reported_and_not_diffed_as_complete(self) -> None:
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            db_path = root / "master.db"
            connection = sqlite3.connect(db_path)
            try:
                connection.execute(
                    "CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, prefab_id INTEGER, unit_name TEXT)"
                )
                connection.executemany(
                    "INSERT INTO unit_data VALUES (?, ?, ?)",
                    [
                        (100, 1000, "Unit One"),
                        (200, 2000, "Unit Two"),
                        (300, 3000, "Unit Three"),
                    ],
                )
                connection.commit()
            finally:
                connection.close()

            with patch("src.delta_update.MAX_MASTER_ROWS_PER_TABLE", 2):
                plan = prepare_delta_plan(
                    output_dir=root,
                    current_truth_version=1000,
                    current_targets=[target("base.unity3d")],
                    master_db_path=db_path,
                )
                self.assertEqual(plan.master_snapshot_truncated_tables, ["unit_data"])

                # Refresh with the same bounded snapshot; no partial table is
                # presented as a complete Master DB delta.
                second = prepare_delta_plan(
                    output_dir=root,
                    current_truth_version=1010,
                    current_targets=[target("base.unity3d")],
                    master_db_path=db_path,
                )
                self.assertEqual(second.master_snapshot_truncated_tables, ["unit_data"])
                self.assertEqual(second.changed_master_records, 0)

    def test_master_translation_rows_remain_pending_until_export_is_confirmed(self) -> None:
        import json

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base_db = root / "base.db"
            changed_db = root / "changed.db"
            self._create_database(base_db)
            self._create_database(changed_db, add_records=True)
            initial = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1000,
                current_targets=[target("base.unity3d")],
                master_db_path=base_db,
            )
            pending_plan = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=[target("base.unity3d")],
                master_db_path=changed_db,
            )
            self.assertEqual(len(pending_plan.pending_master_translation_items), 2)
            state_path = pending_plan.state_path
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(len(saved["pending_master_translation_records"]), 2)

            self.assertEqual(
                resolve_master_translation_records(
                    pending_plan,
                    pending_plan.pending_master_translation_items,
                    successful=False,
                ),
                0,
            )
            refreshed = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=[target("base.unity3d")],
                master_db_path=changed_db,
            )
            self.assertEqual(len(refreshed.pending_master_translation_items), 2)

            resolved = resolve_master_translation_records(
                refreshed,
                refreshed.pending_master_translation_items,
                successful=True,
            )
            self.assertEqual(resolved, 2)
            after = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(after["pending_master_translation_records"], [])

            final = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=[target("base.unity3d")],
                master_db_path=changed_db,
            )
            self.assertEqual(final.pending_master_translation_items, [])

    def test_new_cdn_targets_are_tagged_for_existing_unit_and_event_ids(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            master_db = root / "master.db"
            self._create_database(master_db)

            prepare_delta_plan(
                output_dir=root,
                current_truth_version=1000,
                current_targets=[target("base.unity3d")],
                master_db_path=master_db,
            )
            plan = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=[
                    target("base.unity3d"),
                    target("unit_1000_new.unity3d", path="a/unit_1000_new.unity3d"),
                    target("storydata_500_new.unity3d", path="a/storydata_500_new.unity3d"),
                ],
                master_db_path=master_db,
            )

            self.assertEqual(
                [item.asset_name for item in plan.select("unit")],
                ["unit_1000_new.unity3d"],
            )
            self.assertEqual(
                [item.asset_name for item in plan.select("event")],
                ["storydata_500_new.unity3d"],
            )
            self.assertTrue(
                all(
                    "candidate" in evidence
                    for item in plan.pending_targets
                    for evidence in item.evidence
                )
            )

    def test_master_translation_queue_waits_for_successful_export_confirmation(self) -> None:
        import json

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base_db = root / "base.db"
            changed_db = root / "changed.db"
            self._create_database(base_db)
            self._create_database(changed_db, add_records=True)
            prepare_delta_plan(
                output_dir=root,
                current_truth_version=1000,
                current_targets=[target("base.unity3d")],
                master_db_path=base_db,
            )
            plan = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=[target("base.unity3d")],
                master_db_path=changed_db,
            )
            self.assertEqual(len(plan.pending_master_translation_items), 2)
            state_path = plan.state_path
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(len(saved["pending_master_translation_records"]), 2)

            self.assertEqual(
                resolve_master_translation_records(
                    plan, plan.pending_master_translation_items, successful=False
                ),
                0,
            )
            self.assertEqual(
                resolve_master_translation_records(
                    plan, plan.pending_master_translation_items, successful=True
                ),
                2,
            )
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["pending_master_translation_records"], [])

    def test_failed_download_does_not_clear_pending_delta_targets(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            db_path = root / "master.db"
            self._create_database(db_path)
            initial = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1000,
                current_targets=[target("base.unity3d")],
                master_db_path=db_path,
            )
            next_db = root / "next.db"
            self._create_database(next_db, add_records=True)
            plan = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=[
                    target("base.unity3d"),
                    target("unit_2000.unity3d"),
                ],
                master_db_path=next_db,
            )
            selected = plan.select("all")
            self.assertGreaterEqual(len(selected), 1)
            resolve_delta_targets(plan, selected, successful=False)
            refreshed = prepare_delta_plan(
                output_dir=root,
                current_truth_version=1010,
                current_targets=[
                    target("base.unity3d"),
                    target("unit_2000.unity3d"),
                ],
                master_db_path=next_db,
            )
            self.assertEqual([item.asset_name for item in refreshed.select("all")], ["unit_2000.unity3d"])


if __name__ == "__main__":
    unittest.main()
