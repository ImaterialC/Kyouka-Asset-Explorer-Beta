"""Regression tests for Wave 5B Little Lyrical 3-bar progress telemetry & signal."""
from __future__ import annotations

import ast
import re
import tempfile
import threading
import tkinter as tk
from tkinter import ttk
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import requests

from src.asset_bundle import AssetBundle
from src.bundle_content_index import BundleContentProfile
from src.config import DownloadMode, RuntimeSettings
from src.dataminer import DatamineCallbacks, DatamineSummary, Dataminer
from src.downloader import (
    DownloadCancelledError,
    DownloadIntegrityError,
    InFlightTransfer,
    RobustDownloader,
    TransferSnapshot,
    TransferTelemetryMailbox,
)
from src.files import CdbFile, SoundFile
from src.gui import KyoukaAssetExplorerApp
from src.progress_telemetry import (
    PipelineTelemetryState,
    canonical_telemetry_target_id,
    compute_proc_eligible,
)
from src.ui.progress_telemetry import (
    ANIM_INTERVAL_MS,
    DEFAULT_GRADIENT_SEGMENTS,
    GRADIENT_STOPS,
    GradientProgressBar,
    ProgressTelemetryFooter,
    build_gradient_palette,
    build_progress_telemetry_footer,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
_JP_CHAR_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")


class _FakeStreamResponse:
    def __init__(
        self,
        chunks: list[bytes],
        *,
        status_code: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._chunks = list(chunks)
        self.status_code = status_code
        self.headers = dict(headers or {})
        self.close_calls = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()
        return False

    def close(self) -> None:
        self.close_calls += 1

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(
                f"HTTP {self.status_code}",
                response=SimpleNamespace(status_code=self.status_code),
            )

    def iter_content(self, chunk_size: int = 64 * 1024):
        del chunk_size
        for chunk in self._chunks:
            yield chunk


class TelemetryArchitectureAndGuardrailTests(unittest.TestCase):
    def test_headless_telemetry_has_no_tkinter_and_ui_has_no_gui_import(self) -> None:
        headless_src = (REPO_ROOT / "src" / "progress_telemetry.py").read_text(
            encoding="utf-8"
        )
        ui_src = (REPO_ROOT / "src" / "ui" / "progress_telemetry.py").read_text(
            encoding="utf-8"
        )
        test_src = Path(__file__).read_text(encoding="utf-8")

        for label, src_text in (
            ("src/progress_telemetry.py", headless_src),
            ("src/ui/progress_telemetry.py", ui_src),
            ("tests/test_progress_telemetry.py", test_src),
        ):
            self.assertIsNone(
                _JP_CHAR_RE.search(src_text),
                f"{label} must contain strictly English text with zero JP characters.",
            )

        headless_tree = ast.parse(headless_src)
        for node in ast.walk(headless_tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn("tkinter", alias.name)
            elif isinstance(node, ast.ImportFrom):
                self.assertNotIn("tkinter", node.module or "")

        ui_tree = ast.parse(ui_src)
        for node in ast.walk(ui_tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotEqual(alias.name, "src.gui")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                self.assertFalse(mod == "gui" or mod.endswith(".gui"))
                for alias in node.names:
                    self.assertNotEqual(alias.name, "gui")

        self.assertNotIn(".pack(", ui_src)
        self.assertNotIn(".place(", ui_src)
        for node in ast.walk(ui_tree):
            if isinstance(node, ast.Call):
                func = node.func
                is_tk_label = (
                    isinstance(func, ast.Attribute)
                    and func.attr == "Label"
                    and isinstance(func.value, ast.Name)
                    and func.value.id == "tk"
                )
                if is_tk_label:
                    for kw in node.keywords:
                        if kw.arg == "pady":
                            self.assertNotIsInstance(kw.value, (ast.Tuple, ast.List))


class TransferTelemetryMailboxTests(unittest.TestCase):
    def test_http_count_excludes_retry_backoff_and_decrements_on_error_or_cancel(
        self,
    ) -> None:
        mailbox = TransferTelemetryMailbox(byte_threshold=1, time_threshold=0.0)
        sleep_http_counts: list[int] = []
        inflight_during_stream: list[int] = []

        class _CheckingResp(_FakeStreamResponse):
            def iter_content(self, chunk_size: int = 64 * 1024):
                del chunk_size
                snap = mailbox.snapshot()
                inflight_during_stream.append(snap.active_http_count)
                for chunk in self._chunks:
                    yield chunk

        attempts = 0

        def fake_get(*_args, **_kwargs):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return _CheckingResp([], status_code=503)
            return _CheckingResp([b"hello"], status_code=200)

        def fake_sleep(_sec: float) -> None:
            sleep_http_counts.append(mailbox.snapshot().active_http_count)

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "sample.bin"
            dl = RobustDownloader(
                RuntimeSettings(max_retries=1),
                telemetry=mailbox,
            )
            try:
                with (
                    patch.object(dl._get_session(), "get", side_effect=fake_get),
                    patch("src.downloader.time.sleep", side_effect=fake_sleep),
                ):
                    status = dl.download(
                        "https://example.invalid/sample.bin",
                        dest,
                        expected_size=5,
                        quiet=True,
                    )
                self.assertEqual(status, "downloaded")
                self.assertEqual(attempts, 2)
                self.assertTrue(sleep_http_counts)
                self.assertTrue(all(c == 0 for c in sleep_http_counts))
                self.assertEqual(inflight_during_stream, [1])
                final = mailbox.snapshot()
                self.assertEqual(final.active_http_count, 0)
                self.assertEqual(final.inflight, ())

                # Size mismatch error still decrements active_http_count and removes slot
                with patch.object(
                    dl._get_session(),
                    "get",
                    return_value=_FakeStreamResponse([b"abc"], status_code=200),
                ):
                    with self.assertRaises(DownloadIntegrityError):
                        dl.download(
                            "https://example.invalid/bad.bin",
                            Path(tmp) / "bad.bin",
                            expected_size=10,
                            quiet=True,
                        )
                self.assertEqual(mailbox.snapshot().active_http_count, 0)
                self.assertEqual(mailbox.snapshot().inflight, ())

                # Cancel during stream still decrements active_http_count and removes slot
                cancel_ev = threading.Event()
                dl_cancel = RobustDownloader(
                    RuntimeSettings(max_retries=0),
                    cancel_event=cancel_ev,
                    telemetry=mailbox,
                )
                try:
                    class _CancelResp(_FakeStreamResponse):
                        def iter_content(self, chunk_size: int = 64 * 1024):
                            del chunk_size
                            cancel_ev.set()
                            yield b"part"

                    with patch.object(
                        dl_cancel._get_session(),
                        "get",
                        return_value=_CancelResp([]),
                    ):
                        with self.assertRaises(DownloadCancelledError):
                            dl_cancel.download(
                                "https://example.invalid/c.bin",
                                Path(tmp) / "c.bin",
                                expected_size=4,
                                quiet=True,
                            )
                    self.assertEqual(mailbox.snapshot().active_http_count, 0)
                    self.assertEqual(mailbox.snapshot().inflight, ())
                finally:
                    dl_cancel.close()
            finally:
                dl.close()

    def test_get_method_tracks_active_http_count_and_stream_idempotence(self) -> None:
        mailbox = TransferTelemetryMailbox()
        dl = RobustDownloader(telemetry=mailbox)
        try:
            seen_inside_nonstream: list[int] = []

            def fake_nonstream(*_args, **_kwargs):
                seen_inside_nonstream.append(mailbox.snapshot().active_http_count)
                return _FakeStreamResponse([b"ok"], status_code=200)

            with patch.object(dl._get_session(), "get", side_effect=fake_nonstream):
                resp = dl.get("https://example.invalid/meta.json", stream=False)
                self.assertEqual(resp.status_code, 200)
            self.assertEqual(seen_inside_nonstream, [1])
            self.assertEqual(mailbox.snapshot().active_http_count, 0)

            # Exception on get(stream=True) releases active_http_count
            with patch.object(
                dl._get_session(), "get", side_effect=OSError("network down")
            ):
                with self.assertRaises(OSError):
                    dl.get("https://example.invalid/fail.bin", stream=True)
            self.assertEqual(mailbox.snapshot().active_http_count, 0)

            # Stream close is idempotent and decrements once even if closed twice
            stream_resp = _FakeStreamResponse([b"stream"], status_code=200)
            with patch.object(dl._get_session(), "get", return_value=stream_resp):
                with dl.get("https://example.invalid/stream.bin", stream=True) as r:
                    self.assertEqual(mailbox.snapshot().active_http_count, 1)
                    r.close()
                    self.assertEqual(mailbox.snapshot().active_http_count, 0)
            self.assertEqual(mailbox.snapshot().active_http_count, 0)
            self.assertEqual(stream_resp.close_calls, 2)
        finally:
            dl.close()

    def test_inflight_throttling_retry_reset_and_skip_no_fake_transfer(self) -> None:
        mailbox = TransferTelemetryMailbox(byte_threshold=100, time_threshold=60.0)
        observed_written: list[int] = []

        class _MultiChunkResp(_FakeStreamResponse):
            def iter_content(self, chunk_size: int = 64 * 1024):
                del chunk_size
                yield b"a" * 40  # below threshold -> throttled
                observed_written.append(mailbox.snapshot().inflight[0].bytes_written)
                yield b"b" * 70  # total 110 >= 100 -> emitted
                observed_written.append(mailbox.snapshot().inflight[0].bytes_written)

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "cached.bin"
            dl = RobustDownloader(RuntimeSettings(max_retries=1), telemetry=mailbox)
            try:
                with patch.object(
                    dl._get_session(),
                    "get",
                    return_value=_MultiChunkResp([]),
                ):
                    status = dl.download(
                        "https://example.invalid/cached.bin",
                        dest,
                        expected_size=110,
                        quiet=True,
                    )
                self.assertEqual(status, "downloaded")
                self.assertEqual(observed_written, [0, 110])

                # Cached skip must NEVER increment active_http_count or allocate an inflight slot
                with patch.object(dl._get_session(), "get") as mocked_get:
                    skip_status = dl.download(
                        "https://example.invalid/cached.bin",
                        dest,
                        expected_size=110,
                        mode=DownloadMode.SKIP,
                        quiet=True,
                    )
                self.assertEqual(skip_status, "skipped")
                mocked_get.assert_not_called()
                self.assertEqual(mailbox.snapshot().active_http_count, 0)
                self.assertEqual(mailbox.snapshot().inflight, ())

                # Retry resets inflight slot bytes to 0 before backoff
                bytes_during_sleep: list[int] = []
                attempt = 0

                class _DropAfter120Resp(_FakeStreamResponse):
                    def iter_content(self, chunk_size: int = 64 * 1024):
                        del chunk_size
                        yield b"x" * 120
                        raise requests.ConnectionError("simulated mid-stream drop")

                def retry_get(*_args, **_kwargs):
                    nonlocal attempt
                    attempt += 1
                    if attempt == 1:
                        return _DropAfter120Resp([], status_code=200)
                    return _FakeStreamResponse([b"y" * 150], status_code=200)

                def check_sleep(_sec: float) -> None:
                    snap = mailbox.snapshot()
                    if snap.inflight:
                        bytes_during_sleep.append(snap.inflight[0].bytes_written)

                with (
                    patch.object(dl._get_session(), "get", side_effect=retry_get),
                    patch("src.downloader.time.sleep", side_effect=check_sleep),
                ):
                    dl.download(
                        "https://example.invalid/retry.bin",
                        Path(tmp) / "retry.bin",
                        expected_size=150,
                        quiet=True,
                    )
                self.assertTrue(bytes_during_sleep)
                self.assertTrue(all(b == 0 for b in bytes_during_sleep))
            finally:
                dl.close()


class PipelineTelemetryStateTests(unittest.TestCase):
    def test_monotonic_run_token_ignores_stale_events(self) -> None:
        state = PipelineTelemetryState(run_token=2)
        state.declare_plan(dl_targets=[("a", 100)], proc_ids=[], run_token=2)
        state.handle_event(
            {
                "kind": "dl_settled",
                "target_id": "a",
                "status": "downloaded",
                "expected_size": 100,
            },
            run_token=1,
        )
        snap = state.snapshot()
        self.assertEqual(snap.dl_done, 0)
        self.assertEqual(snap.total_fraction, 0.0)

        state.handle_event(
            {
                "kind": "dl_settled",
                "target_id": "a",
                "status": "downloaded",
                "expected_size": 100,
            },
            run_token=2,
        )
        snap2 = state.snapshot()
        self.assertEqual(snap2.dl_done, 1)
        self.assertAlmostEqual(snap2.total_fraction, 1.0)

    def test_cdb_exclusion_and_disabled_convert_state(self) -> None:
        settings_conv_on = RuntimeSettings(enable_convert=True, convert_images=True)
        cdb = CdbFile(
            "a/masterdata_master_0003.cdb",
            "pool1",
            1024,
            base_dir=".",
            content_md5="a" * 32,
            manifest_name="masterdata_assetmanifest",
            truth_version=10071800,
        )
        bundle = AssetBundle("a/unit.unity3d", "pool2", 500, base_dir=".")
        eligible = compute_proc_eligible(
            [("cdb", cdb), ("asset_bundle", bundle)],
            settings=settings_conv_on,
            needs_stage2=False,
        )
        self.assertEqual(len(eligible), 1)

        state = PipelineTelemetryState(run_token=1)
        cdb_id = canonical_telemetry_target_id(
            "cdb", cdb.raw_path, cdb.hash, cdb.manifest_name
        )
        state.declare_plan(dl_targets=[(cdb_id, 1024)], proc_ids=[])
        snap0 = state.snapshot()
        self.assertEqual(snap0.n_proc, 0)
        self.assertTrue(snap0.proc_disabled)
        state.handle_event(
            {
                "kind": "dl_settled",
                "target_id": cdb_id,
                "status": "downloaded",
                "expected_size": 1024,
            }
        )
        snap1 = state.snapshot()
        self.assertAlmostEqual(snap1.dl_fraction, 1.0)
        self.assertAlmostEqual(snap1.total_fraction, 1.0)

    def test_stage2_only_inspection_and_exact_once_resolution(self) -> None:
        state = PipelineTelemetryState(run_token=1)
        state.declare_plan(
            dl_targets=[("b1", 100), ("b2", 100), ("b3", 100)],
            proc_ids=["b1", "b2", "b3"],
        )
        state.handle_event(
            {
                "kind": "dl_settled",
                "target_id": "b1",
                "status": "failed",
                "expected_size": 100,
            }
        )
        state.handle_event(
            {
                "kind": "dl_settled",
                "target_id": "b2",
                "status": "downloaded",
                "expected_size": 100,
            }
        )
        state.handle_event(
            {"kind": "proc_settled", "target_id": "b2", "outcome": "content_filtered"}
        )
        state.handle_event(
            {"kind": "proc_settled", "target_id": "b2", "outcome": "converted"}
        )
        snap_mid = state.snapshot()
        self.assertEqual(snap_mid.proc_resolved, 2)
        self.assertEqual(snap_mid.n_proc, 3)

        state.handle_event(
            {
                "kind": "dl_settled",
                "target_id": "b3",
                "status": "downloaded",
                "expected_size": 100,
            }
        )
        state.handle_event(
            {"kind": "proc_settled", "target_id": "b3", "outcome": "converted"}
        )
        snap_end = state.snapshot()
        self.assertEqual(snap_end.proc_resolved, 3)
        self.assertAlmostEqual(snap_end.proc_fraction, 1.0)
        self.assertAlmostEqual(snap_end.total_fraction, 1.0)

    def test_delta_multi_batch_and_retry_multi_scope_no_reset(self) -> None:
        state = PipelineTelemetryState(run_token=1)
        t1 = canonical_telemetry_target_id("asset_bundle", "a/first.unity3d", "h1", "m1")
        t2 = canonical_telemetry_target_id("asset_bundle", "a/second.unity3d", "h2", "m1")
        state.declare_plan(dl_targets=[(t1, 100), (t2, 300)], proc_ids=[t1, t2])

        state.handle_event(
            {"kind": "batch_start", "dl_targets": [(t1, 100)], "proc_ids": [t1]}
        )
        state.handle_event(
            {
                "kind": "dl_settled",
                "target_id": t1,
                "status": "downloaded",
                "expected_size": 100,
            }
        )
        state.handle_event(
            {"kind": "proc_settled", "target_id": t1, "outcome": "converted"}
        )
        mid = state.snapshot()
        self.assertEqual(mid.n_dl, 2)
        self.assertEqual(mid.dl_done, 1)
        self.assertAlmostEqual(mid.dl_fraction, 0.25)
        self.assertAlmostEqual(mid.proc_fraction, 0.5)

        state.handle_event(
            {"kind": "batch_start", "dl_targets": [(t2, 300)], "proc_ids": [t2]}
        )
        after_b2_start = state.snapshot()
        self.assertGreaterEqual(after_b2_start.total_fraction, mid.total_fraction)
        self.assertEqual(after_b2_start.dl_done, 1)

        state.handle_event(
            {
                "kind": "dl_settled",
                "target_id": t2,
                "status": "downloaded",
                "expected_size": 300,
            }
        )
        state.handle_event(
            {"kind": "proc_settled", "target_id": t2, "outcome": "converted"}
        )
        done = state.snapshot()
        self.assertAlmostEqual(done.total_fraction, 1.0)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local_file = root / "local.awb"
            local_file.write_bytes(b"RIFF")
            records = [
                {
                    "source": "local",
                    "failure_stage": "conversion",
                    "kind": "sound",
                    "raw_path": str(local_file.resolve()),
                    "local_path": str(local_file.resolve()),
                    "hash": "",
                    "size": 4,
                    "name": "local.awb",
                    "file_filter": "",
                    "literal": False,
                    "asset_content_profile": BundleContentProfile.ALL.value,
                },
                {
                    "source": "cdn",
                    "failure_stage": "download",
                    "kind": "sound",
                    "raw_path": "v/vo_retry.awb",
                    "hash": "h_dl",
                    "size": 200,
                    "name": "vo_retry.awb",
                    "manifest_name": "soundmanifest",
                    "file_filter": "",
                    "literal": False,
                    "asset_content_profile": BundleContentProfile.ALL.value,
                },
            ]
            settings = RuntimeSettings(
                output_dir=str(root),
                enable_convert=True,
                convert_audio=True,
            )
            dm = Dataminer(version=10071800, settings=settings)
            retry_state = PipelineTelemetryState(run_token=7)
            observed_totals: list[float] = []

            def on_tel(ev: dict) -> None:
                retry_state.handle_event(ev, run_token=7)
                observed_totals.append(retry_state.snapshot().total_fraction)

            with (
                patch.object(Dataminer, "load_failed_records", return_value=records),
                patch.object(Dataminer, "_save_failed_records"),
                patch(
                    "src.dataminer._iter_worker_results",
                    side_effect=lambda _fn, jobs, **_kw: [
                        (i, {"converted": 1, "skipped": 0, "errors": [], "logs": []}, None)
                        for i in range(len(jobs))
                    ],
                ),
                patch.object(
                    SoundFile,
                    "download",
                    autospec=True,
                    side_effect=lambda self_obj, **_kw: (
                        self_obj.path.parent.mkdir(parents=True, exist_ok=True),
                        self_obj.path.write_bytes(b"x" * 200),
                        "downloaded",
                    )[-1],
                ),
            ):
                summary = dm.retry_failed(
                    settings=settings,
                    callbacks=DatamineCallbacks(on_telemetry=on_tel),
                )
            self.assertFalse(summary.cancelled)
            final = retry_state.snapshot()
            self.assertEqual(final.n_dl, 1)
            self.assertEqual(final.n_proc, 2)
            self.assertAlmostEqual(final.total_fraction, 1.0)
            self.assertEqual(observed_totals, sorted(observed_totals))

    def test_byte_weighted_unknown_size_zero_byte_and_gzip_overflow_clamping(
        self,
    ) -> None:
        state = PipelineTelemetryState(run_token=1)
        state.declare_plan(dl_targets=[("u1", 0), ("u2", 0)], proc_ids=[])
        t_snap = TransferSnapshot(
            active_http_count=1,
            inflight=(
                InFlightTransfer(
                    token=1,
                    name="u1",
                    bytes_written=1500,
                    expected_bytes=500,
                    updated_at=0.0,
                ),
            ),
        )
        snap = state.snapshot(t_snap)
        self.assertGreater(snap.dl_fraction, 0.0)
        self.assertLess(snap.dl_fraction, 0.5)

        state.handle_event(
            {"kind": "dl_settled", "target_id": "u1", "status": "downloaded", "expected_size": 0}
        )
        state.handle_event(
            {"kind": "dl_settled", "target_id": "u2", "status": "downloaded", "expected_size": 0}
        )
        self.assertAlmostEqual(state.snapshot().dl_fraction, 1.0)

        mixed = PipelineTelemetryState(run_token=1)
        mixed.declare_plan(dl_targets=[("k1", 1000), ("u1", 0)], proc_ids=[])
        mixed.handle_event(
            {"kind": "dl_settled", "target_id": "k1", "status": "downloaded", "expected_size": 1000}
        )
        self.assertAlmostEqual(mixed.snapshot().dl_fraction, 0.5)
        mixed.handle_event(
            {"kind": "dl_settled", "target_id": "u1", "status": "downloaded", "expected_size": 0}
        )
        self.assertAlmostEqual(mixed.snapshot().dl_fraction, 1.0)

    def test_local_converter_zero_download_denominator(self) -> None:
        state = PipelineTelemetryState(run_token=1)
        state.declare_plan(dl_targets=[], proc_ids=["l1", "l2"])
        snap0 = state.snapshot()
        self.assertEqual(snap0.n_dl, 0)
        self.assertEqual(snap0.n_proc, 2)
        self.assertFalse(snap0.proc_disabled)
        state.handle_event(
            {"kind": "proc_settled", "target_id": "l1", "outcome": "converted"}
        )
        self.assertAlmostEqual(state.snapshot().total_fraction, 0.5)
        state.handle_event(
            {"kind": "proc_settled", "target_id": "l2", "outcome": "skipped_convert"}
        )
        self.assertAlmostEqual(state.snapshot().total_fraction, 1.0)

    def test_concurrent_multithread_stress_zero_drops_without_ui_queue(self) -> None:
        state = PipelineTelemetryState(run_token=1)
        mailbox = TransferTelemetryMailbox()
        total = 120
        targets = [(f"id_{i}", 100) for i in range(total)]
        proc_ids = [f"id_{i}" for i in range(total)]
        state.declare_plan(dl_targets=targets, proc_ids=proc_ids)

        def work(idx: int) -> None:
            tok = mailbox.allocate_token()
            mailbox.begin_http()
            mailbox.start_transfer(tok, f"file_{idx}", 100)
            mailbox.update_transfer(tok, f"file_{idx}", 50, 100)
            mailbox.finish_transfer(tok)
            mailbox.end_http()
            state.handle_event(
                {
                    "kind": "dl_settled",
                    "target_id": f"id_{idx}",
                    "status": "downloaded",
                    "expected_size": 100,
                }
            )
            state.handle_event(
                {
                    "kind": "proc_settled",
                    "target_id": f"id_{idx}",
                    "outcome": "converted",
                }
            )

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(work, range(total)))

        snap = state.snapshot(mailbox.snapshot())
        self.assertEqual(snap.active_http_count, 0)
        self.assertEqual(snap.dl_done, total)
        self.assertEqual(snap.proc_resolved, total)
        self.assertAlmostEqual(snap.total_fraction, 1.0)

    def test_cancellation_honesty_never_jumps_to_100_percent(self) -> None:
        state = PipelineTelemetryState(run_token=1)
        state.declare_plan(dl_targets=[("a", 100), ("b", 100)], proc_ids=["a", "b"])
        state.handle_event(
            {"kind": "dl_settled", "target_id": "a", "status": "downloaded", "expected_size": 100}
        )
        state.handle_event(
            {"kind": "proc_settled", "target_id": "a", "outcome": "converted"}
        )
        state.handle_event({"kind": "run_finished", "cancelled": True})
        snap = state.snapshot()
        self.assertTrue(snap.cancelled)
        self.assertLess(snap.total_fraction, 1.0)
        self.assertAlmostEqual(snap.total_fraction, 0.5)


class _FakeScheduleHost:
    def __init__(self) -> None:
        self._next_id = 1
        self.after_calls: dict[str, tuple[int, object]] = {}
        self.after_idle_calls: dict[str, object] = {}
        self.cancelled: list[str] = []

    def after(self, ms: int, fn) -> str:
        tid = f"after-{self._next_id}"
        self._next_id += 1
        self.after_calls[tid] = (ms, fn)
        return tid

    def after_idle(self, fn) -> str:
        tid = f"idle-{self._next_id}"
        self._next_id += 1
        self.after_idle_calls[tid] = fn
        return tid

    def after_cancel(self, tid: str) -> None:
        self.cancelled.append(tid)
        self.after_calls.pop(tid, None)
        self.after_idle_calls.pop(tid, None)


class _FakeCanvas(_FakeScheduleHost):
    def __init__(self, master=None, **kwargs) -> None:
        super().__init__()
        self.master = master
        self.kwargs = dict(kwargs)
        self.items: dict[int, dict[str, object]] = {}
        self._next_item = 1
        self.delete_calls = 0
        self.coords_calls = 0
        self.bindings: dict[str, list] = {}

    def grid(self, **_kwargs) -> None:
        pass

    def create_rectangle(self, x0, y0, x1, y1, **kwargs) -> int:
        iid = self._next_item
        self._next_item += 1
        self.items[iid] = {"coords": (x0, y0, x1, y1), **kwargs}
        return iid

    def coords(self, iid: int, *args) -> None:
        self.coords_calls += 1
        self.items[iid]["coords"] = args

    def itemconfigure(self, iid: int, **kwargs) -> None:
        self.items[iid].update(kwargs)

    def delete(self, *_args) -> None:
        self.delete_calls += 1

    def bind(self, seq: str, fn, add: str | None = None) -> None:
        del add
        self.bindings.setdefault(seq, []).append(fn)

    def winfo_width(self) -> int:
        return int(self.kwargs.get("width", 240))

    def winfo_height(self) -> int:
        return int(self.kwargs.get("height", 14))

    def cget(self, key: str):
        return self.kwargs.get(key)


class _FakeContainer(_FakeScheduleHost):
    def __init__(self, master=None, **kwargs) -> None:
        super().__init__()
        self.master = master
        self.kwargs = dict(kwargs)
        self.bindings: dict[str, list] = {}
        self.grid_calls = 0
        self.grid_remove_calls = 0
        self.col_configs: list[tuple[int, dict]] = []
        self.row_configs: list[tuple[int, dict]] = []

    def grid(self, **_kwargs) -> None:
        self.grid_calls += 1

    def grid_remove(self) -> None:
        self.grid_remove_calls += 1

    def columnconfigure(self, idx: int, **kwargs) -> None:
        self.col_configs.append((idx, kwargs))

    def rowconfigure(self, idx: int, **kwargs) -> None:
        self.row_configs.append((idx, kwargs))

    def bind(self, seq: str, fn, add: str | None = None) -> None:
        del add
        self.bindings.setdefault(seq, []).append(fn)

    def configure(self, **kwargs) -> None:
        self.kwargs.update(kwargs)

    def cget(self, key: str):
        return self.kwargs.get(key)


class _FakeStringVar:
    def __init__(self, value: str = "") -> None:
        self._value = value

    def get(self) -> str:
        return self._value

    def set(self, value: str) -> None:
        self._value = str(value)


class ProgressTelemetryUITests(unittest.TestCase):
    def test_palette_interpolates_little_lyrical_stops(self) -> None:
        palette = build_gradient_palette(48, GRADIENT_STOPS)
        self.assertEqual(len(palette), 48)
        self.assertEqual(palette[0], GRADIENT_STOPS[0])
        self.assertEqual(palette[-1], GRADIENT_STOPS[-1])

    def test_gradient_bar_constant_51_items_and_o1_coords_over_1000_ticks(self) -> None:
        with (
            patch("src.ui.progress_telemetry.ttk.Frame.__init__", return_value=None),
            patch("src.ui.progress_telemetry.ttk.Frame.columnconfigure"),
            patch("src.ui.progress_telemetry.ttk.Frame.rowconfigure"),
            patch("src.ui.progress_telemetry.tk.Canvas", _FakeCanvas),
        ):
            bar = GradientProgressBar(None, height=14, segments=DEFAULT_GRADIENT_SEGMENTS)
            self.assertEqual(len(bar.canvas.items), 51)

            for i in range(1050):
                if i % 2 == 0:
                    bar.set_fraction((i % 100) / 100.0)
                else:
                    bar.step_indeterminate((i % 50) / 50.0)

            for width in (320, 480, 640):
                bar._on_configure(SimpleNamespace(width=width, height=14))
            self.assertEqual(len(bar.canvas.after_idle_calls), 1)
            idle_fn = next(iter(bar.canvas.after_idle_calls.values()))
            idle_fn()

            self.assertEqual(len(bar.canvas.items), 51)
            self.assertEqual(bar.canvas.delete_calls, 0)

    def test_connection_signal_timer_pause_unmap_tray_resume_map_and_destroy(self) -> None:
        container = _FakeContainer()

        class _DummySignal(_FakeCanvas):
            def __init__(self) -> None:
                super().__init__(width=20, height=16)
                self._idle_color = "#D8CDE9"
                self._width = 20
                self._height = 16
                self._bar_ids = [
                    self.create_rectangle(0, 0, 3, 4) for _ in range(4)
                ]
                self.idle_calls = 0
                self.step_calls = 0

            def set_idle(self) -> None:
                self.idle_calls += 1

            def step(self, phase: float, *, active_http_count: int = 0, indeterminate: bool = False) -> None:
                del phase, active_http_count, indeterminate
                self.step_calls += 1

        sig = _DummySignal()
        self.assertEqual(len(sig._bar_ids), 4)
        total_bar = SimpleNamespace(
            set_fraction=Mock(),
            step_indeterminate=Mock(),
            cget=Mock(return_value="determinate"),
            canvas=object(),
        )
        dl_bar = SimpleNamespace(set_fraction=Mock(), canvas=object())
        conv_bar = SimpleNamespace(set_fraction=Mock(), canvas=object())
        subbars_row = _FakeContainer()
        footer = ProgressTelemetryFooter(
            container=container,  # type: ignore[arg-type]
            status_row=_FakeContainer(),  # type: ignore[arg-type]
            progress_row=_FakeContainer(),  # type: ignore[arg-type]
            subbars_row=subbars_row,  # type: ignore[arg-type]
            signal_canvas=sig,  # type: ignore[arg-type]
            total_bar=total_bar,  # type: ignore[arg-type]
            dl_bar=dl_bar,  # type: ignore[arg-type]
            conv_bar=conv_bar,  # type: ignore[arg-type]
            stage_var=_FakeStringVar("Ready."),  # type: ignore[arg-type]
            stats_var=_FakeStringVar(""),  # type: ignore[arg-type]
            total_pct_var=_FakeStringVar("0.00%"),  # type: ignore[arg-type]
            dl_detail_var=_FakeStringVar("0/0"),  # type: ignore[arg-type]
            conv_detail_var=_FakeStringVar("Disabled / Raw only"),  # type: ignore[arg-type]
            btn_minimize_tray=_FakeContainer(),  # type: ignore[arg-type]
            btn_cancel=_FakeContainer(),  # type: ignore[arg-type]
        )
        self.assertEqual(subbars_row.grid_remove_calls, 1)
        self.assertEqual(len(container.after_calls), 0)

        footer.set_activity(active_http_count=0, indeterminate=False)
        self.assertEqual(len(container.after_calls), 0)

        footer.set_activity(active_http_count=2, indeterminate=False)
        self.assertEqual(len(container.after_calls), 1)
        tid, (ms, tick_fn) = next(iter(container.after_calls.items()))
        self.assertEqual(ms, ANIM_INTERVAL_MS)
        container.after_calls.pop(tid)
        tick_fn()
        self.assertEqual(sig.step_calls, 1)
        self.assertEqual(len(container.after_calls), 1)

        footer._on_container_unmap(SimpleNamespace(widget=_FakeContainer()))
        self.assertEqual(len(container.after_calls), 1)
        footer._on_container_unmap(SimpleNamespace(widget=container))
        self.assertEqual(len(container.after_calls), 0)

        footer._on_container_map(SimpleNamespace(widget=container))
        self.assertEqual(len(container.after_calls), 1)

        footer.set_paused(True)
        self.assertEqual(len(container.after_calls), 0)
        footer.set_paused(False)
        self.assertEqual(len(container.after_calls), 1)

        facade = footer.compat_progress_facade()
        facade.configure(mode="determinate", maximum=200, value=50)
        self.assertEqual(facade["maximum"], 200.0)
        self.assertEqual(facade.cget("value"), 50.0)
        total_bar.set_fraction.assert_called_with(0.25)

        footer._on_container_destroy(SimpleNamespace(widget=_FakeContainer()))
        self.assertFalse(footer._destroyed)
        footer._on_container_destroy(SimpleNamespace(widget=container))
        self.assertTrue(footer._destroyed)
        self.assertEqual(len(container.after_calls), 0)

    def test_gui_app_wiring_delta_and_cancel_honesty_headless(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = False
        app._cancel_event = threading.Event()
        app._ui_queue = __import__("queue").Queue(maxsize=100)
        app._ui_control_queue = __import__("queue").SimpleQueue()
        app._dropped_ui_events = 0
        app._pending_completion_data = None
        app._run_started_monotonic = None
        app._run_token = 0
        app._pipeline_download_progress = None
        app._set_busy = Mock()
        app._append_log = Mock()
        app.root = _FakeContainer()
        app.notebook = Mock()
        app.log_tab = object()
        app.log_text = Mock()

        subbars_row = _FakeContainer()
        footer = ProgressTelemetryFooter(
            container=_FakeContainer(),  # type: ignore[arg-type]
            status_row=_FakeContainer(),  # type: ignore[arg-type]
            progress_row=_FakeContainer(),  # type: ignore[arg-type]
            subbars_row=subbars_row,  # type: ignore[arg-type]
            signal_canvas=Mock(),  # type: ignore[arg-type]
            total_bar=Mock(),  # type: ignore[arg-type]
            dl_bar=Mock(),  # type: ignore[arg-type]
            conv_bar=Mock(),  # type: ignore[arg-type]
            stage_var=_FakeStringVar("Ready."),  # type: ignore[arg-type]
            stats_var=_FakeStringVar(""),  # type: ignore[arg-type]
            total_pct_var=_FakeStringVar("0.00%"),  # type: ignore[arg-type]
            dl_detail_var=_FakeStringVar("0/0"),  # type: ignore[arg-type]
            conv_detail_var=_FakeStringVar("Disabled / Raw only"),  # type: ignore[arg-type]
            btn_minimize_tray=_FakeContainer(),  # type: ignore[arg-type]
            btn_cancel=_FakeContainer(),  # type: ignore[arg-type]
        )
        app._telemetry_footer = footer
        app.progress_bar = footer.compat_progress_facade()
        app.progress_pct_var = footer.total_pct_var
        app.stage_var = footer.stage_var
        app.stats_var = footer.stats_var

        plan = ([("t1", 100), ("t2", 100)], ["t1", "t2"])

        def _cancelled_task(cb: DatamineCallbacks, _cancel: threading.Event) -> DatamineSummary:
            cb.on_telemetry(
                {
                    "kind": "dl_settled",
                    "target_id": "t1",
                    "status": "downloaded",
                    "expected_size": 100,
                }
            )
            cb.on_telemetry(
                {"kind": "proc_settled", "target_id": "t1", "outcome": "converted"}
            )
            return DatamineSummary(
                total_targets=2, downloaded=1, converted=1, cancelled=True
            )

        class _InlineThread:
            def __init__(self, target, daemon=True) -> None:
                self._target = target
                del daemon

            def start(self) -> None:
                self._target()

        with patch("src.gui.threading.Thread", _InlineThread):
            KyoukaAssetExplorerApp._run_in_background(
                app,
                _cancelled_task,
                pipeline_mode=True,
                initial_plan=plan,
            )

        KyoukaAssetExplorerApp._drain_queue(app)
        self.assertEqual(app.progress_pct_var.get(), "50.00%")
        self.assertFalse(footer._subbars_visible)
        self.assertEqual(footer._active_http_count, 0)

    def test_real_tk_smoke_skipped_when_headless(self) -> None:
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"No Tk display available in headless environment: {exc}")
        try:
            root.withdraw()
            container = ttk.Frame(root)
            container.grid(row=0, column=0, sticky="ew")
            bound_widgets: list[tk.Widget] = []
            bound_providers: list[object] = []

            def _record_tooltip(widget: tk.Widget, provider) -> None:
                bound_widgets.append(widget)
                bound_providers.append(provider)

            footer = build_progress_telemetry_footer(
                container,
                on_minimize_tray=lambda: None,
                on_cancel=lambda: None,
                bind_tooltip=_record_tooltip,
            )
            self.assertEqual(len(footer.total_bar.canvas.find_all()), 51)
            self.assertEqual(len(footer.dl_bar.canvas.find_all()), 51)
            self.assertEqual(len(footer.conv_bar.canvas.find_all()), 51)
            self.assertEqual(len(footer.signal_canvas.find_all()), 4)

            self.assertIn(footer.signal_canvas, bound_widgets)
            self.assertIn(footer.total_bar.canvas, bound_widgets)
            self.assertIn(footer.dl_bar.canvas, bound_widgets)
            self.assertIn(footer.conv_bar.canvas, bound_widgets)
            self.assertIn(footer.btn_minimize_tray, bound_widgets)
            for prov in bound_providers:
                text = prov(None)
                self.assertTrue(text.strip())
                self.assertIsNone(_JP_CHAR_RE.search(text))

            state = PipelineTelemetryState(run_token=1)
            state.declare_plan(dl_targets=[("a", 100)], proc_ids=["a"])
            footer.set_subbars_visible(True)
            footer.apply_snapshot(
                state.snapshot(TransferSnapshot(active_http_count=1, inflight=()))
            )
            root.update_idletasks()
            footer.set_paused(True)
            footer.set_paused(False)
            footer.set_subbars_visible(False)
            root.update_idletasks()
            self.assertEqual(len(footer.total_bar.canvas.find_all()), 51)
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass


if __name__ == "__main__":
    unittest.main()
