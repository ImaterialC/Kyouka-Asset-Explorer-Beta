"""Direct unit tests for M-09.9B extracted dataminer workers and stage pool."""
from __future__ import annotations

import ast
import inspect
import pickle
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import src.dataminer as dataminer_mod
import src.dataminer_workers as workers_mod
from src.bundle_content_index import BundleContentProfile
from src.config import MAX_CONVERSION_WORKERS, Config, RuntimeSettings
from src.files import SoundFile
from src.process_control import ExternalProcessCancelledError
from src.raw_cleanup import note_output


class WorkerPolicyTests(unittest.TestCase):
    def test_conversion_worker_count_respects_caps_cpu_fn_and_disable_flag(self) -> None:
        settings = RuntimeSettings(max_convert_workers=6)
        with patch.object(Config, "disable_multiprocessing", False):
            self.assertEqual(
                workers_mod._conversion_worker_count(
                    settings, 20, cpu_count_fn=lambda: 4
                ),
                4,
            )
            self.assertEqual(
                workers_mod._conversion_worker_count(
                    settings, 2, cpu_count_fn=lambda: 8
                ),
                2,
            )
            self.assertEqual(
                workers_mod._conversion_worker_count(
                    RuntimeSettings(max_convert_workers=99),
                    20,
                    cpu_count_fn=lambda: 32,
                ),
                MAX_CONVERSION_WORKERS,
            )
            self.assertEqual(
                workers_mod._conversion_worker_count(
                    settings, 1, cpu_count_fn=lambda: 8
                ),
                1,
            )
        with patch.object(Config, "disable_multiprocessing", True):
            self.assertEqual(
                workers_mod._conversion_worker_count(
                    settings, 20, cpu_count_fn=lambda: 8
                ),
                1,
            )

    def test_dataminer_worker_policy_wrappers_honor_monkeypatch_seams(self) -> None:
        settings = RuntimeSettings(max_convert_workers=8)
        with patch.object(Config, "disable_multiprocessing", False):
            with patch("src.dataminer.available_cpu_count", return_value=3):
                self.assertEqual(
                    dataminer_mod._conversion_worker_count(settings, 10),
                    3,
                )
            with patch("src.dataminer._conversion_worker_count", return_value=12):
                self.assertEqual(
                    dataminer_mod._bundle_inspection_worker_count(object(), 100),
                    workers_mod.MAX_BUNDLE_INSPECTION_WORKERS,
                )
            with patch("src.dataminer._conversion_worker_count", return_value=1):
                self.assertEqual(
                    dataminer_mod._bundle_inspection_worker_count(object(), 100),
                    1,
                )


class StreamingStagePoolTests(unittest.TestCase):
    def test_lazy_creation_signal_cancel_invalid_mode_and_idempotent_shutdown(self) -> None:
        with self.assertRaises(ValueError):
            workers_mod._StreamingStagePool(
                lambda x: x,
                max_workers=1,
                unitypy_lock_mode="invalid",  # type: ignore[arg-type]
            )

        pool = workers_mod._StreamingStagePool(
            lambda x: x * 2,
            max_workers=1,
            pass_cancel_event=True,
            unitypy_lock_mode="none",
        )
        self.assertIsNone(pool._pool)
        self.assertIsNone(pool.process_cancel_event)
        pool.signal_cancel()
        pool.shutdown()

        try:
            fut = pool.submit(21)
            self.assertIsNotNone(pool._pool)
            self.assertEqual(fut.result(timeout=5.0), 42)
        finally:
            pool.shutdown()
            pool.shutdown()
            self.assertIsNone(pool._pool)

    def test_thread_fallback_unitypy_lock_modes_serialize_bundles_and_allow_sounds(self) -> None:
        state_lock = threading.Lock()
        active_unitypy = 0
        max_active_unitypy = 0
        bundle_inside = threading.Event()
        release_bundle = threading.Event()
        sound_ran_concurrently = threading.Event()

        def fake_inspect(_payload):
            nonlocal active_unitypy, max_active_unitypy
            with state_lock:
                active_unitypy += 1
                max_active_unitypy = max(max_active_unitypy, active_unitypy)
            bundle_inside.set()
            release_bundle.wait(timeout=2.0)
            try:
                return "inspected"
            finally:
                with state_lock:
                    active_unitypy -= 1

        def fake_convert(payload):
            nonlocal active_unitypy, max_active_unitypy
            if payload[0] == "sound":
                if bundle_inside.is_set():
                    sound_ran_concurrently.set()
                return "sound_ok"
            with state_lock:
                active_unitypy += 1
                max_active_unitypy = max(max_active_unitypy, active_unitypy)
            try:
                time.sleep(0.02)
                return "bundle_ok"
            finally:
                with state_lock:
                    active_unitypy -= 1

        cancel = threading.Event()
        with patch.object(Config, "disable_multiprocessing", True):
            inspect_pool = workers_mod._StreamingStagePool(
                fake_inspect,
                max_workers=2,
                cancel_event=cancel,
                pass_cancel_event=True,
                unitypy_lock_mode="always",
            )
            convert_pool = workers_mod._StreamingStagePool(
                fake_convert,
                max_workers=2,
                cancel_event=cancel,
                pass_cancel_event=True,
                unitypy_lock_mode="asset_bundle",
            )
            try:
                f_inspect = inspect_pool.submit(("a.unity3d",))
                self.assertTrue(bundle_inside.wait(timeout=2.0))
                f_sound = convert_pool.submit(("sound", "v/a.awb"))
                self.assertEqual(f_sound.result(timeout=2.0), "sound_ok")
                self.assertTrue(sound_ran_concurrently.is_set())

                f_bundle = convert_pool.submit(("asset_bundle", "a/b.unity3d"))
                time.sleep(0.05)
                self.assertFalse(f_bundle.done())
                release_bundle.set()
                self.assertEqual(f_inspect.result(timeout=2.0), "inspected")
                self.assertEqual(f_bundle.result(timeout=2.0), "bundle_ok")
                self.assertEqual(max_active_unitypy, 1)
            finally:
                release_bundle.set()
                inspect_pool.shutdown()
                convert_pool.shutdown()

    def test_thread_worker_exposes_cancel_event_and_resets_thread_local(self) -> None:
        cancel = threading.Event()
        observed: list[object] = []

        def probe(_payload):
            observed.append(workers_mod._get_process_pool_cancel_event())
            return "ok"

        with patch.object(Config, "disable_multiprocessing", True):
            pool = workers_mod._StreamingStagePool(
                probe,
                max_workers=1,
                cancel_event=cancel,
                pass_cancel_event=True,
                unitypy_lock_mode="none",
            )
            try:
                self.assertEqual(pool.submit("job").result(timeout=2.0), "ok")
                self.assertEqual(observed, [cancel])
                self.assertIsNone(workers_mod._get_process_pool_cancel_event())
            finally:
                pool.shutdown()


class IterWorkerResultsAndWorkersTests(unittest.TestCase):
    def test_iter_worker_results_single_worker_cancel_and_error_handling(self) -> None:
        cancel = threading.Event()

        def worker(val: int) -> int:
            if val == 1:
                raise RuntimeError("boom")
            if val == 2:
                cancel.set()
            return val * 10

        with patch.object(Config, "disable_multiprocessing", True):
            results = list(
                workers_mod._iter_worker_results(
                    worker,
                    [0, 1, 2, 3],
                    max_workers=4,
                    cancel_event=cancel,
                )
            )
        self.assertEqual(len(results), 3)
        self.assertEqual(results[0], (0, 0, None))
        self.assertEqual(results[1][0], 1)
        self.assertIsNone(results[1][1])
        self.assertIsInstance(results[1][2], RuntimeError)
        self.assertEqual(results[2], (2, 20, None))

    def test_convert_target_worker_7_tuple_vs_8_tuple_capture_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "v" / "clip.awb"
            raw.parent.mkdir(parents=True)
            raw.write_bytes(b"raw-audio")
            out = raw.with_suffix(".wav")
            settings = RuntimeSettings(
                output_dir=td,
                enable_convert=True,
                convert_audio=True,
            )

            def fake_convert(self, **_kwargs) -> str:
                out.write_bytes(b"wav")
                note_output(out)
                return "converted"

            base_payload = (
                "sound",
                str(raw),
                td,
                settings,
                "",
                False,
                BundleContentProfile.ALL.value,
            )
            with patch.object(SoundFile, "convert", fake_convert):
                res7 = workers_mod._convert_target_worker(base_payload)
                self.assertEqual(res7["converted"], 1)
                self.assertNotIn("written_outputs", res7)

                res8 = workers_mod._convert_target_worker((*base_payload, True))
                self.assertEqual(res8["converted"], 1)
                self.assertEqual(len(res8["written_outputs"]), 1)

            bad = workers_mod._convert_target_worker(
                ("unknown_kind", str(raw), td, settings, "", False, "all")
            )
            self.assertEqual(bad["converted"], 0)
            self.assertEqual(len(bad["errors"]), 1)
            self.assertIn("Unsupported conversion target kind", bad["errors"][0])

    def test_is_external_process_cancelled_predicate(self) -> None:
        self.assertTrue(
            workers_mod._is_external_process_cancelled(
                ExternalProcessCancelledError("stopped"), ()
            )
        )
        self.assertTrue(
            workers_mod._is_external_process_cancelled(
                None, ["Conversion failed: ExternalProcessCancelledError: stopped"]
            )
        )
        self.assertFalse(
            workers_mod._is_external_process_cancelled(
                None,
                [
                    "ExternalProcessCancelledError: stopped",
                    "RuntimeError: real failure",
                ],
            )
        )
        self.assertFalse(workers_mod._is_external_process_cancelled(None, ()))


class SeamIdentityPicklingAndHygieneTests(unittest.TestCase):
    def test_dataminer_reexport_identities_generator_and_pickling(self) -> None:
        for name in (
            "_IN_PROCESS_UNITYPY_LOCK",
            "_initialize_process_pool_cancel_event",
            "_get_process_pool_cancel_event",
            "_inspect_bundle_content_worker",
            "_convert_target_worker",
            "_convert_file",
            "_ORIG_INSPECT_BUNDLE_CONTENT_WORKER",
            "_ORIG_CONVERT_TARGET_WORKER",
            "_run_thread_convert_worker",
            "_StreamingStagePool",
            "MAX_BUNDLE_INSPECTION_WORKERS",
            "_is_external_process_cancelled",
        ):
            self.assertIs(
                getattr(dataminer_mod, name),
                getattr(workers_mod, name),
                msg=f"Re-export identity mismatch for {name}",
            )

        self.assertIs(
            dataminer_mod._DEFAULT_ITER_WORKER_RESULTS,
            dataminer_mod._iter_worker_results,
        )
        self.assertTrue(inspect.isgeneratorfunction(dataminer_mod._iter_worker_results))

        for fn in (
            dataminer_mod._inspect_bundle_content_worker,
            dataminer_mod._convert_target_worker,
            dataminer_mod._convert_file,
            dataminer_mod._initialize_process_pool_cancel_event,
        ):
            self.assertIs(pickle.loads(pickle.dumps(fn)), fn)

    def test_zero_jp_and_no_eager_ui_or_unitypy_imports(self) -> None:
        japanese_re = re.compile(
            r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f\uff66-\uff9d]"
        )
        forbidden_roots = {"UnityPy", "tkinter", "PIL", "pystray"}
        repo_root = Path(__file__).resolve().parents[1]

        for rel in (
            "src/dataminer_workers.py",
            "src/dataminer.py",
            "tests/test_dataminer_workers.py",
        ):
            path = repo_root / rel
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(japanese_re.search(text), msg=f"JP char in {rel}")

        workers_path = repo_root / "src/dataminer_workers.py"
        tree = ast.parse(
            workers_path.read_text(encoding="utf-8"),
            filename=str(workers_path),
        )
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

        probe_code = (
            "import sys; "
            "import src.dataminer_workers; "
            "import src.dataminer; "
            "bad = [m for m in ('UnityPy', 'tkinter', 'src.gui', 'PIL', 'pystray') if m in sys.modules]; "
            "assert not bad, f'Eagerly imported forbidden modules: {bad}'"
        )
        proc = subprocess.run(
            [sys.executable, "-c", probe_code],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)


if __name__ == "__main__":
    unittest.main()
