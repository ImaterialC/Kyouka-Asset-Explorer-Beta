"""Direct unit tests for M-09.9A extracted dataminer modules."""
from __future__ import annotations

import ast
import errno
import hashlib
import json
import multiprocessing
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.asset_bundle import AssetBundle
from src.bundle_content_index import BundleContentProfile
from src.config import RuntimeSettings
from src.dataminer import (
    _FAILED_TASKS_LOCK,
    Dataminer,
    _build_retry_target,
    _discover_local_conversion_files,
    _failed_record_for_target,
    _failed_record_identity,
    _failed_tasks_process_lock,
)
from src.failed_task_store import (
    FAILED_TASKS_LOCK,
    clear_failed_records,
    failed_record_for_target,
    failed_record_identity,
    failed_tasks_process_lock,
    load_failed_records,
    save_failed_records,
)
from src.files import CdbFile, MovieFile, SoundFile
from src.local_convert_planner import (
    build_local_conversion_record,
    discover_local_conversion_files,
    prepare_local_conversion_plan,
)
from src.retry_planner import (
    build_cdn_conversion_retry_jobs,
    build_cdn_download_retry_batch,
    build_retry_target,
    build_retry_telemetry_plan,
    plan_cdn_conversion_retry_group,
    plan_retry_groups,
    retry_scope,
    retry_task_key,
)


def _save_failure(queue, barrier, name):
    barrier.wait(timeout=20)
    save_failed_records(queue, [{"kind": "sound", "raw_path": name}])


class FailedTaskStoreTests(unittest.TestCase):
    def test_spawned_writers_merge_and_clean_staging(self):
        ctx = multiprocessing.get_context("spawn")
        with tempfile.TemporaryDirectory() as td:
            queue = Path(td) / "failed_tasks.json"
            barrier = ctx.Barrier(2)
            names = ["v/a.awb", "v/b.awb"]
            workers = [ctx.Process(target=_save_failure, args=(queue, barrier, n)) for n in names]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join(30)
                if worker.is_alive():
                    worker.kill()
                    worker.join()
                self.assertEqual(worker.exitcode, 0)
            self.assertCountEqual([r["raw_path"] for r in load_failed_records(queue)], names)
            with patch("tempfile.mkstemp", wraps=tempfile.mkstemp) as stage:
                save_failed_records(queue, [])
                stage.assert_called_once_with(prefix=".failed_tasks.json.", suffix=".tmp", dir=queue.parent)
            self.assertFalse(list(queue.parent.glob("*.tmp")))

    @unittest.skipUnless(os.name == "nt", "Windows byte-range locks")
    def test_only_lock_contention_is_retried(self):
        import msvcrt

        with tempfile.TemporaryDirectory() as td, patch("src.config.time.sleep") as sleep:
            path = Path(td) / "queue"
            errors = [OSError(code, "busy") for code in (errno.EACCES, errno.EAGAIN, errno.EDEADLK)]
            with patch.object(msvcrt, "locking", side_effect=[*errors, None, None]) as lock:
                with failed_tasks_process_lock(path):
                    self.assertEqual(sleep.call_count, 3)
                self.assertEqual([c.args[1] for c in lock.call_args_list],
                                 [msvcrt.LK_NBLCK] * 4 + [msvcrt.LK_UNLCK])
            with (
                patch.object(msvcrt, "locking", side_effect=OSError(errno.EBADF, "bad fd")),
                self.assertRaisesRegex(OSError, "bad fd"),
                failed_tasks_process_lock(path),
            ):
                self.fail("unexpected lock acquisition")

    def test_save_merge_resolve_and_clear_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            queue = Path(temp_dir) / "failed_tasks.json"
            self.assertEqual(load_failed_records(queue), [])

            dl_rec = {
                "source": "cdn",
                "failure_stage": "download",
                "kind": "asset_bundle",
                "raw_path": "a/storydata_001.unity3d",
                "hash": "abc123",
                "content_md5": "0" * 32,
                "manifest_name": "storydata_assetmanifest",
                "truth_version": 10071800,
                "size": "1024",
                "file_filter": "story",
                "literal": True,
                "asset_content_profile": BundleContentProfile.TEXT_ONLY.value,
                "error": "timeout",
            }
            conv_rec = {**dl_rec, "failure_stage": "conversion", "error": "extract err"}

            save_failed_records(queue, [dl_rec, conv_rec])
            loaded = load_failed_records(queue)
            self.assertEqual(len(loaded), 2)

            # Resolving download stage must not remove conversion stage for the same file.
            save_failed_records(queue, [], resolved_records=[dl_rec])
            remaining = load_failed_records(queue)
            self.assertEqual(len(remaining), 1)
            self.assertEqual(remaining[0]["failure_stage"], "conversion")

            # Resolving the last record removes the queue file.
            save_failed_records(queue, [], resolved_records=[conv_rec])
            self.assertFalse(queue.exists())
            self.assertEqual(load_failed_records(queue), [])

            # Explicit clear deletes an existing file.
            save_failed_records(queue, [dl_rec])
            self.assertTrue(queue.exists())
            clear_failed_records(queue)
            self.assertFalse(queue.exists())

    def test_identity_distinguishes_provenance_and_scope(self) -> None:
        base = {
            "source": "cdn",
            "failure_stage": "conversion",
            "kind": "asset_bundle",
            "raw_path": "a/storydata_001.unity3d",
            "hash": "pool01",
            "content_md5": "a" * 32,
            "manifest_name": "m1",
            "truth_version": 100,
            "file_filter": "txt",
            "literal": False,
            "asset_content_profile": "all",
        }
        self.assertEqual(len(failed_record_identity(base)), 11)
        for field_name, alt_val in (
            ("source", "local"),
            ("failure_stage", "download"),
            ("content_md5", "b" * 32),
            ("manifest_name", "m2"),
            ("truth_version", 101),
            ("file_filter", "other"),
            ("literal", True),
            ("asset_content_profile", "text_only"),
        ):
            mutated = {**base, field_name: alt_val}
            self.assertNotEqual(
                failed_record_identity(base),
                failed_record_identity(mutated),
                msg=f"Identity should differ when {field_name} changes",
            )

    def test_fail_closed_corrupt_queue_preserves_original_bytes(self) -> None:
        bad_payloads = (
            "{not valid json",
            json.dumps({"not": "a list"}),
            json.dumps(["not-a-dict"]),
            json.dumps([{"raw_path": "a/x.unity3d", "size": True}]),
            json.dumps([{"raw_path": "a/x.unity3d", "size": 1.5}]),
            json.dumps([{"raw_path": "a/x.unity3d", "size": "nan"}]),
            json.dumps([{"raw_path": "a/x.unity3d", "size": -1}]),
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            for idx, payload in enumerate(bad_payloads):
                queue = Path(temp_dir) / f"bad_{idx}.json"
                queue.write_text(payload, encoding="utf-8")
                with self.assertRaisesRegex(RuntimeError, "refusing to overwrite"):
                    load_failed_records(queue)
                with self.assertRaisesRegex(RuntimeError, "refusing to overwrite"):
                    save_failed_records(queue, [{"raw_path": "a/new.unity3d", "size": 1}])
                self.assertEqual(queue.read_text(encoding="utf-8"), payload)

    def test_dataminer_reexports_and_runtime_state_path_seam(self) -> None:
        self.assertIs(_FAILED_TASKS_LOCK, FAILED_TASKS_LOCK)
        self.assertIs(_failed_tasks_process_lock, failed_tasks_process_lock)
        self.assertIs(_failed_record_identity, failed_record_identity)
        self.assertIs(_failed_record_for_target, failed_record_for_target)
        self.assertIs(_discover_local_conversion_files, discover_local_conversion_files)
        self.assertIs(_build_retry_target, build_retry_target)

        with tempfile.TemporaryDirectory() as temp_dir:
            patched_queue = Path(temp_dir) / "patched_failed_tasks.json"
            record = {
                "source": "cdn",
                "failure_stage": "download",
                "kind": "sound",
                "raw_path": "v/voice_001.awb",
                "hash": "h1",
                "size": 128,
            }
            with patch("src.dataminer.runtime_state_path", return_value=patched_queue):
                Dataminer._save_failed_records([record])
                self.assertTrue(patched_queue.exists())
                self.assertEqual(len(Dataminer.load_failed_records()), 1)
                Dataminer.clear_failed_records()
                self.assertFalse(patched_queue.exists())


class LocalConvertPlannerTests(unittest.TestCase):
    def test_discovery_deduplicates_deterministically_and_filters_suffixes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            nested = root / "sub"
            nested.mkdir()
            u1 = root / "b.unity3d"
            s1 = nested / "a.awb"
            m1 = nested / "c.USM"
            ignored = (
                root / "masterdata_master_0003.cdb",
                root / "masterdata_master_0003.cdb.sig",
                root / "cue.acb",
                nested / "notes.txt",
            )
            for p in (u1, s1, m1, *ignored):
                p.write_bytes(b"data")

            # Mixed explicit file + directory + duplicate + missing path
            found = discover_local_conversion_files(
                [u1, root, root / "missing.unity3d", s1]
            )
            self.assertEqual([p.resolve() for p in found], [u1.resolve(), s1.resolve(), m1.resolve()])

    def test_prepare_plan_preserves_filter_literal_profile_and_toggles(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            u1 = root / "story.unity3d"
            s1 = root / "voice.awb"
            u1.write_bytes(b"1234")
            s1.write_bytes(b"56789")

            settings = RuntimeSettings(
                enable_convert=False,
                convert_images=True,
                convert_text=True,
                convert_storydata=True,
                convert_audio=False,
                asset_content_profile=BundleContentProfile.TEXT_ONLY.value,
            )
            plan = prepare_local_conversion_plan(
                [u1, s1],
                file_filter="story_01",
                literal=True,
                settings=settings,
            )
            self.assertTrue(plan.active_settings.enable_convert)
            self.assertEqual(len(plan.jobs), 2)
            self.assertEqual(plan.jobs[0][0], "asset_bundle")
            self.assertEqual(
                plan.jobs[0][4:7],
                ("story_01", True, BundleContentProfile.TEXT_ONLY.value),
            )
            self.assertEqual(plan.jobs[1][0], "sound")
            # Only audio-disabled sound is excluded from telemetry_proc_ids.
            self.assertEqual(len(plan.telemetry_proc_ids), 1)
            self.assertIn("asset_bundle|local|", plan.telemetry_proc_ids[0])

            rec = build_local_conversion_record(
                "asset_bundle",
                u1,
                file_filter="story_01",
                literal=True,
                content_profile=BundleContentProfile.TEXT_ONLY.value,
            )
            self.assertEqual(rec["source"], "local")
            self.assertEqual(rec["failure_stage"], "conversion")
            self.assertEqual(rec["size"], 4)
            self.assertEqual(rec["file_filter"], "story_01")
            self.assertTrue(rec["literal"])


class RetryPlannerTests(unittest.TestCase):
    def test_retry_keys_preserve_active_profile_default_distinct_from_store_identity(self) -> None:
        rec = {
            "kind": "asset_bundle",
            "raw_path": "a\\story_001.unity3d",
            "hash": "HASH1",
            "file_filter": "f1",
            "literal": True,
        }
        self.assertEqual(
            retry_scope(rec, BundleContentProfile.TEXT_ONLY.value),
            ("f1", True, BundleContentProfile.TEXT_ONLY.value),
        )
        self.assertEqual(
            retry_task_key(rec, BundleContentProfile.TEXT_ONLY.value),
            (
                "asset_bundle",
                "a/story_001.unity3d",
                "hash1",
                "f1",
                True,
                BundleContentProfile.TEXT_ONLY.value,
                "", "", "",
            ),
        )
        # Persisted failure identity always defaults missing profile to "all".
        self.assertEqual(failed_record_identity(rec)[-1], BundleContentProfile.ALL.value)

    def test_build_retry_target_restores_provenance_and_rejects_invalid_cdb(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            kind, bundle = build_retry_target(
                {
                    "kind": "asset_bundle",
                    "raw_path": "a/storydata_0001.unity3d",
                    "hash": "pooltoken",
                    "content_md5": "f" * 32,
                    "manifest_name": "storydata_assetmanifest",
                    "truth_version": 10071800,
                    "size": 512,
                },
                base_dir=base,
                fallback_version=999,
            )
            self.assertEqual(kind, "asset_bundle")
            assert isinstance(bundle, AssetBundle)
            self.assertEqual(bundle.content_md5, "f" * 32)
            self.assertEqual(bundle.manifest_name, "storydata_assetmanifest")
            self.assertEqual(bundle.truth_version, 10071800)

            cdb_kind, cdb = build_retry_target(
                {
                    "kind": "cdb",
                    "raw_path": "a/masterdata_master_0003.cdb",
                    "hash": "cdbpool",
                    "content_md5": "c" * 32,
                    "manifest_name": "masterdata_assetmanifest",
                    "size": 4096,
                },
                base_dir=base,
                fallback_version=10071800,
            )
            self.assertEqual(cdb_kind, "cdb")
            assert isinstance(cdb, CdbFile)
            self.assertEqual(cdb.truth_version, 10071800)

            for bad_cdb in (
                {"kind": "cdb", "raw_path": "a/masterdata_master_0003.cdb", "hash": "h", "size": True},
                {"kind": "cdb", "raw_path": "a/masterdata_master_0003.cdb", "hash": "h", "size": 0},
                {"kind": "cdb", "raw_path": "a/masterdata_master_0003.cdb", "hash": "h", "size": -1},
                {
                    "kind": "cdb",
                    "raw_path": "a/masterdata_master_0003.cdb",
                    "hash": "h",
                    "content_md5": "c" * 32,
                    "size": 100,
                    "truth_version": True,
                },
            ):
                with self.assertRaises(ValueError):
                    build_retry_target(bad_cdb, base_dir=base, fallback_version=100)

            with self.assertRaises(ValueError):
                build_retry_target(
                    {"kind": "sound", "raw_path": "../escape.awb", "hash": "h", "size": 10},
                    base_dir=base,
                    fallback_version=100,
                )

    def test_bundle_pairing_and_same_size_digest_recovery(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            settings = RuntimeSettings(output_dir=td, enable_convert=True, convert_images=True)
            record = {
                "source": "cdn",
                "failure_stage": "conversion",
                "kind": "asset_bundle",
                "raw_path": "a/test.unity3d",
                "hash": "pool",
                "size": 4,
                "truth_version": 101,
                "manifest_name": "test",
                "content_md5": hashlib.md5(b"good", usedforsecurity=False).hexdigest(),
            }
            options = {"base_dir": base, "fallback_version": 101}
            _, item = build_retry_target(record, **options)
            item.path.parent.mkdir(parents=True, exist_ok=True)
            groups = plan_retry_groups([record], active_settings=settings)
            for data, missing in ((b"oops", 1), (b"good", 0)):
                item.path.write_bytes(data)
                targets, proc = build_retry_telemetry_plan(groups, active_settings=settings, **options)
                self.assertEqual((len(targets), len(proc)), (missing, 1))
                for change in ({"content_md5": "a" * 32}, {"manifest_name": "other"}, {"truth_version": 100}):
                    download = dict(record, failure_stage="download", **change)
                    plan = plan_cdn_conversion_retry_group(
                        [record], active_settings=settings, conversion_settings=settings,
                        download_task_keys={retry_task_key(download, settings.asset_content_profile)},
                        **options,
                    )
                    self.assertEqual((len(plan.missing_bundles), len(plan.ready_targets)), (missing, 1 - missing))

    def test_plan_groups_conversion_classification_and_telemetry_plan(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            settings = RuntimeSettings(
                output_dir=str(base),
                enable_convert=False,
                convert_audio=True,
                convert_video=True,
            )
            ready_sound = SoundFile("v/ready.awb", "h_ready", 5, base_dir=base)
            ready_sound.path.parent.mkdir(parents=True, exist_ok=True)
            ready_sound.path.write_bytes(b"12345")

            records = [
                {
                    "source": "cdn",
                    "failure_stage": "conversion",
                    "kind": "sound",
                    "raw_path": "v/ready.awb",
                    "hash": "h_ready",
                    "size": 5,
                    "name": "ready.awb",
                },
                {
                    "source": "cdn",
                    "failure_stage": "conversion",
                    "kind": "movie",
                    "raw_path": "m/missing.usm",
                    "hash": "h_miss",
                    "size": 10,
                    "name": "missing.usm",
                },
                {
                    "source": "cdn",
                    "failure_stage": "download",
                    "kind": "cdb",
                    "raw_path": "a/masterdata_master_0003.cdb",
                    "hash": "bad",
                    "size": True,
                },
                {
                    "source": "local",
                    "failure_stage": "download",
                    "kind": "sound",
                    "raw_path": "v/nope.awb",
                },
            ]
            groups = plan_retry_groups(records, active_settings=settings)
            self.assertEqual(len(groups.warnings), 1)
            self.assertEqual(len(groups.cdn_download_groups), 1)
            self.assertEqual(len(groups.cdn_conversion_groups), 1)

            dl_scope = next(iter(groups.cdn_download_groups))
            dl_batch = build_cdn_download_retry_batch(
                groups.cdn_download_groups[dl_scope],
                base_dir=base,
                fallback_version=100,
            )
            self.assertFalse(dl_batch.has_targets)
            self.assertEqual(len(dl_batch.warnings), 1)

            conv_scope = next(iter(groups.cdn_conversion_groups))
            conv_settings = RuntimeSettings(
                output_dir=str(base),
                enable_convert=True,
                convert_audio=True,
                convert_video=True,
            )
            conv_plan = plan_cdn_conversion_retry_group(
                groups.cdn_conversion_groups[conv_scope],
                active_settings=settings,
                conversion_settings=conv_settings,
                base_dir=base,
                fallback_version=100,
                download_task_keys=groups.download_task_keys,
            )
            self.assertEqual(len(conv_plan.ready_targets), 1)
            self.assertIsInstance(conv_plan.ready_targets[0][1], SoundFile)
            self.assertEqual(conv_plan.missing_record_count, 1)
            self.assertEqual(len(conv_plan.missing_movies), 1)
            self.assertIsInstance(conv_plan.missing_movies[0], MovieFile)

            jobs = build_cdn_conversion_retry_jobs(
                conv_plan.ready_targets,
                base_dir=base,
                conversion_settings=conv_settings,
                file_filter="",
                literal=False,
                content_profile=BundleContentProfile.ALL.value,
            )
            self.assertEqual(len(jobs), 1)
            self.assertEqual(jobs[0][0], "sound")

            dl_targets, proc_ids = build_retry_telemetry_plan(
                groups,
                active_settings=settings,
                base_dir=base,
                fallback_version=100,
            )
            # Only the missing movie needs CDN recovery; both ready sound and missing movie need proc.
            self.assertEqual(len(dl_targets), 1)
            self.assertEqual(len(proc_ids), 2)


class ExtractedModuleHygieneTests(unittest.TestCase):
    def test_zero_jp_and_no_ui_or_unitypy_imports(self) -> None:
        japanese_re = re.compile(
            r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f\uff66-\uff9d]"
        )
        forbidden_roots = {"tkinter", "UnityPy"}
        repo_root = Path(__file__).resolve().parents[1]
        for rel in (
            "src/failed_task_store.py",
            "src/local_convert_planner.py",
            "src/retry_planner.py",
            "tests/test_dataminer_planners.py",
        ):
            path = repo_root / rel
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(japanese_re.search(text), msg=f"JP char in {rel}")
            if rel.startswith("src/"):
                tree = ast.parse(text, filename=str(path))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            top = alias.name.split(".")[0]
                            self.assertNotIn(top, forbidden_roots)
                            self.assertFalse(alias.name.startswith("src.gui"))
                    elif isinstance(node, ast.ImportFrom):
                        mod = node.module or ""
                        self.assertNotIn(mod.split(".")[0], forbidden_roots)
                        self.assertNotIn("gui", mod.split("."))


if __name__ == "__main__":
    unittest.main()
