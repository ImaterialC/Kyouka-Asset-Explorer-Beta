from __future__ import annotations

import base64
import hashlib
import struct
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric import rsa

from src.cli import _build_arg_parser, _run_noninteractive, main
from src.config import RuntimeSettings
from src.parser_lab import (
    format_parser_lab_summary,
    run_parser_lab,
    save_parser_lab_report,
)
from tests.test_coneshell_v3 import (
    REAL_0003_CDB,
    REAL_0004_SIG,
    _resolve_cdb_sample_path,
    _sha256_file,
    make_certificate,
    make_sqlite_bytes,
    make_v3_cdb,
)


def _md5(data: bytes) -> str:
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


class FakeUnityObject:
    def __init__(
        self,
        type_name: str,
        name: str = "",
        *,
        script: bytes | str = b"",
        path_id: int = 1,
        read_error: Exception | None = None,
    ) -> None:
        self.type = SimpleNamespace(name=type_name)
        self.path_id = path_id
        self.read_error = read_error
        self.data = SimpleNamespace(m_Name=name, m_Script=script)
        self.read_calls = 0

    def peek_name(self):
        return self.data.m_Name

    def read(self, check_read: bool = True):
        del check_read
        self.read_calls += 1
        if self.read_error is not None:
            raise self.read_error
        return self.data


class FakeEnvironment:
    def __init__(self, objects) -> None:
        self.objects = objects
        self.files = {"sample.assets": object()}
        self.version = "2021.3.test"


class ParserLabTests(unittest.TestCase):
    def test_cli_exposes_local_sample_validation_and_optional_manifest_identity(self) -> None:
        args = _build_arg_parser().parse_args(
            [
                "--validate-sample",
                "samples/example.unity3d",
                "--expected-size",
                "1234",
                "--expected-md5",
                "0123456789abcdef0123456789abcdef",
                "--report-json",
                "report.json",
                "--max-objects",
                "250",
                "--max-text-samples",
                "7",
            ]
        )
        self.assertEqual(args.validate_sample, "samples/example.unity3d")
        self.assertEqual(args.expected_size, 1234)
        self.assertEqual(args.expected_md5, "0123456789abcdef0123456789abcdef")
        self.assertEqual(args.report_json, "report.json")
        self.assertEqual(args.max_objects, 250)
        self.assertEqual(args.max_text_samples, 7)

    def _sample(self, root: Path, name: str = "sample.unity3d") -> tuple[Path, bytes]:
        payload = b"synthetic unity sample bytes"
        path = root / name
        path.write_bytes(payload)
        return path, payload

    @staticmethod
    def _fake_unity(objects):
        env = FakeEnvironment(objects)
        unitypy = SimpleNamespace(
            __version__="test-unitypy",
            load=lambda _path: env,
        )
        return unitypy, env

    def test_unity_sample_reports_stages_hashes_and_japanese_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            text_asset = FakeUnityObject(
                "TextAsset",
                "label_character_name",
                script="こんにちは、騎士くん",
                path_id=123,
            )
            unitypy, _env = self._fake_unity([text_asset])

            with patch("src.parser_lab._get_unitypy", return_value=unitypy):
                report = run_parser_lab(
                    path,
                    expected_size=len(payload),
                    expected_md5=_md5(payload),
                )

            self.assertEqual(report.outcome, "complete")
            self.assertEqual(report.byte_size, len(payload))
            self.assertEqual(report.actual_md5, _md5(payload))
            self.assertEqual(report.sha256, hashlib.sha256(payload).hexdigest())
            self.assertEqual(report.application_version, __import__("src").__version__)
            self.assertEqual(report.unitypy_version, "test-unitypy")
            self.assertEqual(report.serialized_file_count, 1)
            self.assertEqual(report.object_count, 1)
            self.assertEqual(report.object_type_counts, {"TextAsset": 1})
            self.assertEqual(report.japanese_text_field_count, 1)
            self.assertEqual(report.japanese_text_samples[0]["source_text"], "こんにちは、騎士くん")
            self.assertEqual(
                [stage.name for stage in report.stages],
                [
                    "input_read",
                    "manifest_integrity",
                    "format_dispatch",
                    "unitypy_load",
                    "serialized_file_open",
                    "object_enumeration",
                    "object_payload_read",
                    "text_decode_extraction",
                    "story_command_decode",
                ],
            )
            self.assertTrue(
                all(stage.status == "passed" for stage in report.stages[:-1])
            )
            self.assertEqual(report.stages[-1].name, "story_command_decode")
            self.assertEqual(report.stages[-1].status, "skipped")

    def test_story_textasset_reports_payload_bytes_commands_and_path_id(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            encoded_argument = base64.b64encode("ヒヨリ 第12話".encode("utf-8"))
            unknown_argument = base64.b64encode(b"future-command")
            story_payload = (
                struct.pack(">H", 0)
                + struct.pack(">i", len(encoded_argument))
                + encoded_argument
                + struct.pack(">i", 0)
                + struct.pack(">H", 58)
                + struct.pack(">i", 0)
                + struct.pack(">H", 111)
                + struct.pack(">i", len(unknown_argument))
                + unknown_argument
                + struct.pack(">i", 0)
            )
            unity_string = story_payload.decode("utf-8", errors="surrogateescape")
            story_asset = FakeUnityObject(
                "TextAsset",
                "storydata_1001012",
                script=unity_string,
                path_id=98765,
            )
            unitypy, _env = self._fake_unity([story_asset])

            with patch("src.parser_lab._get_unitypy", return_value=unitypy):
                report = run_parser_lab(
                    path,
                    expected_size=len(payload),
                    expected_md5=_md5(payload),
                )

            self.assertEqual(report.story_text_asset_count, 1)
            self.assertEqual(report.story_payload_bytes, len(story_payload))
            self.assertEqual(report.story_command_count, 3)
            self.assertEqual(report.story_japanese_command_count, 1)
            self.assertEqual(
                report.story_command_id_counts,
                {"0:TITLE": 1, "58:AUTO_END": 1, "111:UNKNOWN_111": 1},
            )
            self.assertFalse(report.story_command_id_counts_truncated)
            self.assertEqual(report.story_parse_failures, 0)
            self.assertEqual(
                report.story_text_assets,
                [
                    {
                        "path_id": 98765,
                        "object_name": "storydata_1001012",
                        "payload_bytes": len(story_payload),
                        "command_count": 3,
                        "japanese_command_count": 1,
                        "parser_status": "parsed",
                    }
                ],
            )
            self.assertEqual(report.japanese_text_field_count, 1)
            self.assertEqual(report.japanese_text_samples[0]["source_text"], "ヒヨリ 第12話")
            story_stage = next(
                stage for stage in report.stages if stage.name == "story_command_decode"
            )
            self.assertEqual(story_stage.status, "passed")
            self.assertEqual(story_stage.metrics["unique_command_ids"], 3)
            self.assertEqual(story_stage.metrics["unknown_commands"], 1)

    def test_story_payload_byte_budget_skips_oversized_payload_and_reports_partial(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            story_payload = struct.pack(">H", 58) + struct.pack(">i", 0)
            story_asset = FakeUnityObject(
                "TextAsset",
                "storydata_oversized",
                script=story_payload,
                path_id=98767,
            )
            unitypy, _env = self._fake_unity([story_asset])

            with (
                patch("src.parser_lab._get_unitypy", return_value=unitypy),
                patch("src.parser_lab.MAX_PARSER_LAB_STORY_PAYLOAD_BYTES", 5),
            ):
                report = run_parser_lab(
                    path,
                    expected_size=len(payload),
                    expected_md5=_md5(payload),
                )

            self.assertEqual(report.outcome, "partial")
            self.assertTrue(report.story_payload_limit_exceeded)
            self.assertEqual(report.story_payload_bytes, 0)
            self.assertEqual(report.story_command_count, 0)
            self.assertEqual(report.story_parse_failures, 0)
            self.assertEqual(report.story_text_assets[0]["parser_status"], "skipped_limit")
            self.assertEqual(report.story_text_assets[0]["payload_bytes"], 6)
            stage = next(s for s in report.stages if s.name == "story_command_decode")
            self.assertEqual(stage.status, "partial")
            self.assertTrue(stage.metrics["payload_limit_exceeded"])

    def test_story_payload_byte_budget_checks_encoded_utf8_size(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            story_asset = FakeUnityObject(
                "TextAsset",
                "storydata_unicode",
                script="ああ",
                path_id=98768,
            )
            unitypy, _env = self._fake_unity([story_asset])

            with (
                patch("src.parser_lab._get_unitypy", return_value=unitypy),
                patch("src.parser_lab.MAX_PARSER_LAB_STORY_PAYLOAD_BYTES", 5),
            ):
                report = run_parser_lab(path, expected_size=len(payload))

            self.assertTrue(report.story_payload_limit_exceeded)
            self.assertEqual(report.story_payload_bytes, 0)
            self.assertEqual(report.story_text_assets[0]["parser_status"], "skipped_limit")
            # Full encoded size is deliberately not materialized after the cap.
            self.assertEqual(report.story_text_assets[0]["payload_bytes"], -1)

    def test_story_payload_byte_budget_uses_memoryview_nbytes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            story_asset = FakeUnityObject(
                "TextAsset",
                "storydata_memoryview",
                script=memoryview(b"abcdef").cast("H"),
                path_id=98769,
            )
            unitypy, _env = self._fake_unity([story_asset])

            with (
                patch("src.parser_lab._get_unitypy", return_value=unitypy),
                patch("src.parser_lab.MAX_PARSER_LAB_STORY_PAYLOAD_BYTES", 5),
            ):
                report = run_parser_lab(path, expected_size=len(payload))

            self.assertTrue(report.story_payload_limit_exceeded)
            self.assertEqual(report.story_text_assets[0]["payload_bytes"], 6)
            self.assertEqual(report.story_text_assets[0]["parser_status"], "skipped_limit")

    def test_single_oversized_story_object_is_skipped_before_unitypy_read(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            story_asset = FakeUnityObject(
                "TextAsset",
                "storydata_too_large_to_read",
                script=b"not materialized",
                path_id=98776,
                read_error=AssertionError("oversized Story TextAsset must not be read"),
            )
            story_asset.byte_size = 10
            unitypy, _env = self._fake_unity([story_asset])

            with (
                patch("src.parser_lab._get_unitypy", return_value=unitypy),
                patch("src.parser_lab.MAX_PARSER_LAB_STORY_PAYLOAD_BYTES", 5),
            ):
                report = run_parser_lab(path, expected_size=len(payload))

            self.assertEqual(story_asset.read_calls, 0)
            self.assertTrue(report.story_payload_limit_exceeded)
            self.assertEqual(report.story_text_asset_count, 1)
            self.assertEqual(report.story_payload_bytes, 0)
            self.assertEqual(report.story_text_assets[0]["parser_status"], "skipped_limit")
            payload_stage = next(s for s in report.stages if s.name == "object_payload_read")
            self.assertEqual(payload_stage.status, "partial")

    def test_oversized_textasset_without_name_peek_is_skipped_conservatively(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            text_asset = FakeUnityObject(
                "TextAsset",
                "unknown_name",
                script=b"must not be read",
                path_id=98778,
                read_error=AssertionError("oversized TextAsset must not be read without name peek"),
            )
            text_asset.byte_size = 100
            text_asset.peek_name = None
            unitypy, _env = self._fake_unity([text_asset])

            with (
                patch("src.parser_lab._get_unitypy", return_value=unitypy),
                patch("src.parser_lab.MAX_PARSER_LAB_STORY_PAYLOAD_BYTES", 5),
            ):
                report = run_parser_lab(path, expected_size=len(payload))

            self.assertEqual(text_asset.read_calls, 0)
            self.assertEqual(report.object_read_failures, 1)
            payload_stage = next(s for s in report.stages if s.name == "object_payload_read")
            self.assertEqual(payload_stage.status, "partial")
            self.assertTrue(any("peek_name" in error for error in payload_stage.errors))
            story_stage = next(s for s in report.stages if s.name == "story_command_decode")
            self.assertEqual(story_stage.status, "partial")
            self.assertTrue(story_stage.metrics["scan_incomplete"])

    def test_oversized_non_story_textasset_is_not_counted_against_story_budget(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            text_asset = FakeUnityObject(
                "TextAsset",
                "ordinary_localization_text",
                script="small non-Story text",
                path_id=98777,
            )
            text_asset.byte_size = 100
            unitypy, _env = self._fake_unity([text_asset])

            with (
                patch("src.parser_lab._get_unitypy", return_value=unitypy),
                patch("src.parser_lab.MAX_PARSER_LAB_STORY_PAYLOAD_BYTES", 5),
            ):
                report = run_parser_lab(path, expected_size=len(payload))

            self.assertEqual(text_asset.read_calls, 1)
            self.assertFalse(report.story_payload_limit_exceeded)
            self.assertEqual(report.story_text_asset_count, 0)
            payload_stage = next(s for s in report.stages if s.name == "object_payload_read")
            self.assertEqual(payload_stage.status, "passed")

    def test_story_payload_byte_budget_applies_across_assets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            story_payload = struct.pack(">H", 58) + struct.pack(">i", 0)
            assets = [
                FakeUnityObject("TextAsset", f"storydata_{index}", script=story_payload, path_id=index)
                for index in (1, 2)
            ]
            unitypy, _env = self._fake_unity(assets)

            with (
                patch("src.parser_lab._get_unitypy", return_value=unitypy),
                patch("src.parser_lab.MAX_PARSER_LAB_STORY_PAYLOAD_BYTES", 6),
            ):
                report = run_parser_lab(path, expected_size=len(payload))

            self.assertEqual(report.outcome, "partial")
            self.assertEqual(report.story_payload_bytes, 6)
            self.assertEqual(report.story_command_count, 1)
            self.assertTrue(report.story_payload_limit_exceeded)
            self.assertEqual(
                [item["parser_status"] for item in report.story_text_assets],
                ["parsed", "skipped_limit"],
            )

    def test_story_payload_budget_avoids_reading_remaining_story_textassets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            valid_story_payload = struct.pack(">H", 58) + struct.pack(">i", 0)
            oversized_story_payload = valid_story_payload + b"x"
            first = FakeUnityObject(
                "TextAsset",
                "storydata_first",
                script=valid_story_payload,
                path_id=98770,
            )
            second = FakeUnityObject(
                "TextAsset",
                "storydata_over_budget",
                script=oversized_story_payload,
                path_id=98771,
            )
            third = FakeUnityObject(
                "TextAsset",
                "storydata_must_not_be_read",
                script=b"not materialized",
                path_id=98772,
                read_error=AssertionError("Parser Lab must not read this Story payload"),
            )
            unitypy, _env = self._fake_unity([first, second, third])

            with (
                patch("src.parser_lab._get_unitypy", return_value=unitypy),
                patch("src.parser_lab.MAX_PARSER_LAB_STORY_PAYLOAD_BYTES", 6),
            ):
                report = run_parser_lab(path, expected_size=len(payload))

            self.assertEqual(report.outcome, "partial")
            self.assertTrue(report.story_payload_limit_exceeded)
            self.assertEqual(report.story_text_asset_count, 3)
            self.assertEqual(report.story_payload_bytes, 6)
            self.assertEqual(report.story_command_count, 1)
            self.assertEqual(first.read_calls, 1)
            # The first payload exactly exhausted the budget, so neither the
            # second nor third Story TextAsset may be fully read.
            self.assertEqual(second.read_calls, 0)
            self.assertEqual(third.read_calls, 0)
            self.assertEqual(
                [item["parser_status"] for item in report.story_text_assets],
                ["parsed", "skipped_limit", "skipped_limit"],
            )
            self.assertEqual(report.story_text_assets[1]["payload_bytes"], -1)
            self.assertEqual(report.story_text_assets[2]["payload_bytes"], -1)
            payload_stage = next(
                item for item in report.stages if item.name == "object_payload_read"
            )
            self.assertEqual(payload_stage.status, "partial")

    def test_story_payload_budget_does_not_fall_back_when_name_peek_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            valid_story_payload = struct.pack(">H", 58) + struct.pack(">i", 0)
            first = FakeUnityObject(
                "TextAsset",
                "storydata_first",
                script=valid_story_payload,
                path_id=98773,
            )
            second = FakeUnityObject(
                "TextAsset",
                "storydata_over_budget",
                script=valid_story_payload + b"x",
                path_id=98774,
            )
            third = FakeUnityObject(
                "TextAsset",
                "storydata_name_peek_fails",
                script=b"must not be read",
                path_id=98775,
                read_error=AssertionError("full read must not be attempted"),
            )
            third.peek_name = lambda: (_ for _ in ()).throw(ValueError("peek failed"))
            unitypy, _env = self._fake_unity([first, second, third])

            with (
                patch("src.parser_lab._get_unitypy", return_value=unitypy),
                patch("src.parser_lab.MAX_PARSER_LAB_STORY_PAYLOAD_BYTES", 6),
            ):
                report = run_parser_lab(path, expected_size=len(payload))

            self.assertEqual(report.outcome, "partial")
            self.assertTrue(report.story_payload_limit_exceeded)
            self.assertEqual(third.read_calls, 0)
            self.assertEqual(report.object_read_failures, 1)
            payload_stage = next(
                item for item in report.stages if item.name == "object_payload_read"
            )
            self.assertEqual(payload_stage.status, "partial")
            self.assertTrue(any("peek failed" in error for error in payload_stage.errors))

    def test_story_command_id_telemetry_is_bounded(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            encoded_argument = base64.b64encode(b"x")
            story_payload = b"".join(
                struct.pack(">H", command_id)
                + struct.pack(">i", len(encoded_argument))
                + encoded_argument
                + struct.pack(">i", 0)
                for command_id in range(2000, 2257)
            )
            story_asset = FakeUnityObject(
                "TextAsset",
                "storydata_1001012",
                script=story_payload.decode("utf-8", errors="surrogateescape"),
                path_id=98766,
            )
            unitypy, _env = self._fake_unity([story_asset])

            with patch("src.parser_lab._get_unitypy", return_value=unitypy):
                report = run_parser_lab(path, expected_size=len(payload))

            self.assertEqual(len(report.story_command_id_counts), 256)
            self.assertTrue(report.story_command_id_counts_truncated)
            self.assertEqual(sum(report.story_command_id_counts.values()), 256)

    def test_cli_validation_does_not_load_or_write_application_settings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            sample = Path(temp_dir) / "masterdata.cdb"
            sample.write_bytes(b"synthetic CDB bytes")
            report_path = Path(temp_dir) / "report.json"

            with (
                patch(
                    "src.cli.RuntimeSettings.load",
                    side_effect=AssertionError("Parser Lab must not load settings"),
                ) as load_settings,
                redirect_stdout(io.StringIO()),
            ):
                with self.assertRaises(SystemExit) as exit_result:
                    main(
                        [
                            "--validate-sample",
                            str(sample),
                            "--report-json",
                            str(report_path),
                        ]
                    )

            load_settings.assert_not_called()
            self.assertEqual(exit_result.exception.code, 3)
            self.assertTrue(report_path.is_file())
            self.assertEqual(sample.read_bytes(), b"synthetic CDB bytes")

    def test_cli_runs_lab_and_saves_json_for_unsupported_cdb(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            sample = Path(temp_dir) / "masterdata.cdb"
            sample.write_bytes(b"synthetic CDB bytes")
            report_path = Path(temp_dir) / "report.json"
            args = _build_arg_parser().parse_args(
                [
                    "--validate-sample",
                    str(sample),
                    "--report-json",
                    str(report_path),
                ]
            )

            with redirect_stdout(io.StringIO()):
                exit_code = _run_noninteractive(args, RuntimeSettings())

            self.assertEqual(exit_code, 3)
            report_data = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report_data["format_candidate"], "cdb")
            self.assertEqual(report_data["outcome"], "unsupported")
            self.assertEqual(sample.read_bytes(), b"synthetic CDB bytes")


    def test_cdb_and_signature_extensions_are_explicitly_unsupported_without_unitypy(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            for filename in ("masterdata_master_0003.cdb", "masterdata_master_0004.cdb.sig"):
                sample = Path(temp_dir) / filename
                sample.write_bytes(b"opaque synthetic master-data bytes")
                with self.subTest(filename=filename):
                    with patch(
                        "src.parser_lab._get_unitypy",
                        side_effect=AssertionError("opaque CDB targets must never dispatch to UnityPy"),
                    ) as get_unitypy:
                        report = run_parser_lab(sample)
                    self.assertEqual(report.outcome, "unsupported")
                    dispatch = next(stage for stage in report.stages if stage.name == "format_dispatch")
                    self.assertEqual(dispatch.status, "unsupported")
                    self.assertEqual(report.object_count, 0)
                    self.assertFalse(any(stage.name == "unitypy_load" for stage in report.stages))
                    get_unitypy.assert_not_called()
                    self.assertEqual(sample.read_bytes(), b"opaque synthetic master-data bytes")

    def test_manifest_size_mismatch_stops_before_unitypy(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            with patch("src.parser_lab._get_unitypy") as get_unitypy:
                report = run_parser_lab(path, expected_size=len(payload) + 1)

            self.assertEqual(report.outcome, "failed")
            self.assertEqual(report.first_failed_stage, "manifest_integrity")
            self.assertEqual(report.first_blocked_stage, "manifest_integrity")
            self.assertEqual(report.object_count, 0)
            get_unitypy.assert_not_called()

    def test_manifest_md5_mismatch_stops_before_unitypy(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, payload = self._sample(Path(temp_dir))
            incorrect_md5 = _md5(b"different bytes")
            self.assertNotEqual(incorrect_md5, _md5(payload))

            with patch("src.parser_lab._get_unitypy") as get_unitypy:
                report = run_parser_lab(path, expected_md5=incorrect_md5)

            self.assertEqual(report.outcome, "failed")
            self.assertEqual(report.first_failed_stage, "manifest_integrity")
            self.assertTrue(
                any("Content MD5 mismatch" in error for error in report.stages[1].errors)
            )
            get_unitypy.assert_not_called()

    def test_manifest_md5_must_be_a_full_32_character_hex_digest(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, _payload = self._sample(Path(temp_dir))
            with self.assertRaisesRegex(ValueError, "32 hexadecimal"):
                run_parser_lab(path, expected_md5="09a0933e0a0055cd")

    def test_cdb_is_reported_unsupported_without_claiming_to_decrypt(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, _payload = self._sample(Path(temp_dir), "masterdata_master_0003.cdb")
            with patch("src.parser_lab._get_unitypy") as get_unitypy:
                report = run_parser_lab(path)

            self.assertEqual(report.outcome, "unsupported")
            self.assertEqual(report.format_candidate, "cdb")
            self.assertEqual(report.first_blocked_stage, "format_dispatch")
            self.assertFalse(report.first_failed_stage)
            self.assertIn("No in-application reader", report.stages[-1].message)
            get_unitypy.assert_not_called()

    def test_unknown_extension_is_not_assumed_to_be_a_unity_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, _payload = self._sample(Path(temp_dir), "mystery.bin")
            with patch("src.parser_lab._get_unitypy") as get_unitypy:
                report = run_parser_lab(path)

            self.assertEqual(report.outcome, "unsupported")
            self.assertEqual(report.format_candidate, "unknown")
            self.assertEqual(report.first_blocked_stage, "format_dispatch")
            get_unitypy.assert_not_called()

    def test_unitypy_load_failure_records_the_first_failed_stage(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, _payload = self._sample(Path(temp_dir))
            unitypy = SimpleNamespace(
                __version__="fake",
                load=lambda _path: (_ for _ in ()).throw(ValueError("bad serialized header")),
            )
            with patch("src.parser_lab._get_unitypy", return_value=unitypy):
                report = run_parser_lab(path)

            self.assertEqual(report.outcome, "failed")
            self.assertEqual(report.first_failed_stage, "unitypy_load")
            self.assertEqual(report.first_blocked_stage, "unitypy_load")
            self.assertEqual(report.stages[-1].errors[0], "ValueError: bad serialized header")

    def test_missing_unitypy_is_a_clear_failure_not_a_successful_empty_scan(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, _payload = self._sample(Path(temp_dir))
            with patch("src.parser_lab._get_unitypy", return_value=None):
                report = run_parser_lab(path)

            self.assertEqual(report.outcome, "failed")
            self.assertEqual(report.first_failed_stage, "unitypy_load")
            self.assertIn("UnityPy is unavailable", report.stages[-1].message)

    def test_object_read_error_produces_partial_result_and_keeps_other_objects(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, _payload = self._sample(Path(temp_dir))
            bad = FakeUnityObject(
                "TextAsset",
                "broken_label",
                path_id=1,
                read_error=RuntimeError("synthetic damaged object"),
            )
            good = FakeUnityObject(
                "TextAsset",
                "working_label",
                script="ギルドハウス",
                path_id=2,
            )
            unitypy, _env = self._fake_unity([bad, good])

            with patch("src.parser_lab._get_unitypy", return_value=unitypy):
                report = run_parser_lab(path)

            self.assertEqual(report.outcome, "partial")
            self.assertEqual(report.object_count, 2)
            self.assertEqual(report.object_read_failures, 1)
            self.assertEqual(report.japanese_text_field_count, 1)
            payload_stage = next(
                stage for stage in report.stages if stage.name == "object_payload_read"
            )
            self.assertEqual(payload_stage.status, "partial")
            self.assertIn("synthetic damaged object", payload_stage.errors[0])

    def test_unavailable_game_typetree_is_partial_not_a_false_parse_success(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, _payload = self._sample(Path(temp_dir))
            mono = FakeUnityObject(
                "MonoBehaviour",
                "custom_label_component",
                script=b"",
                path_id=51,
            )
            unitypy, _env = self._fake_unity([mono])

            with patch("src.parser_lab._get_unitypy", return_value=unitypy):
                report = run_parser_lab(path)

            self.assertEqual(report.outcome, "partial")
            self.assertEqual(report.unparsed_script_objects, 1)
            self.assertEqual(report.japanese_text_field_count, 0)
            self.assertEqual(report.first_failed_stage, "")
            self.assertEqual(report.first_blocked_stage, "object_payload_read")

    def test_invalid_utf8_textasset_payload_is_reported_as_partial(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, _payload = self._sample(Path(temp_dir))
            invalid = FakeUnityObject(
                "TextAsset",
                "invalid_text",
                script=b"invalid utf8: \xff",
                path_id=91,
            )
            unitypy, _env = self._fake_unity([invalid])

            with patch("src.parser_lab._get_unitypy", return_value=unitypy):
                report = run_parser_lab(path)

            self.assertEqual(report.outcome, "partial")
            self.assertEqual(report.text_decode_failures, 1)
            extraction = next(
                stage for stage in report.stages if stage.name == "text_decode_extraction"
            )
            self.assertEqual(extraction.status, "partial")
            self.assertIn("could not be decoded", extraction.message)

    def test_image_only_bundle_does_not_claim_text_payload_read_success(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, _payload = self._sample(Path(temp_dir))
            image = FakeUnityObject("Texture2D", "background", path_id=2)
            unitypy, _env = self._fake_unity([image])

            with patch("src.parser_lab._get_unitypy", return_value=unitypy):
                report = run_parser_lab(path)

            self.assertEqual(report.outcome, "complete")
            payload = next(
                stage for stage in report.stages if stage.name == "object_payload_read"
            )
            extraction = next(
                stage for stage in report.stages if stage.name == "text_decode_extraction"
            )
            self.assertEqual(payload.status, "skipped")
            self.assertEqual(extraction.status, "skipped")
            self.assertEqual(report.object_type_counts, {"Texture2D": 1})

    def test_object_enumeration_error_is_the_first_failed_stage(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, _payload = self._sample(Path(temp_dir))

            class BrokenEnvironment:
                files = {"sample.assets": object()}
                version = "2021.3.test"

                @property
                def objects(self):
                    raise RuntimeError("synthetic object table failure")

            unitypy = SimpleNamespace(
                __version__="test-unitypy",
                load=lambda _path: BrokenEnvironment(),
            )
            with patch("src.parser_lab._get_unitypy", return_value=unitypy):
                report = run_parser_lab(path)

            self.assertEqual(report.outcome, "failed")
            self.assertEqual(report.first_failed_stage, "object_enumeration")
            self.assertIn(
                "synthetic object table failure",
                next(
                    stage for stage in report.stages
                    if stage.name == "object_enumeration"
                ).errors[0],
            )

    def test_object_limit_produces_bounded_partial_scan(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, _payload = self._sample(Path(temp_dir))
            objects = [
                FakeUnityObject("Texture2D", f"image_{index}", path_id=index)
                for index in range(10)
            ]
            unitypy, _env = self._fake_unity(objects)

            with patch("src.parser_lab._get_unitypy", return_value=unitypy):
                report = run_parser_lab(path, max_objects=3)

            self.assertEqual(report.outcome, "partial")
            self.assertEqual(report.object_count, 3)
            self.assertTrue(report.object_scan_truncated)
            self.assertEqual(
                next(s for s in report.stages if s.name == "object_enumeration").status,
                "partial",
            )

    def test_missing_sample_is_reported_without_attempting_parser(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "missing.unity3d"
            with patch("src.parser_lab._get_unitypy") as get_unitypy:
                report = run_parser_lab(path)

            self.assertEqual(report.outcome, "failed")
            self.assertEqual(report.first_failed_stage, "input_read")
            get_unitypy.assert_not_called()

    def test_json_report_is_saved_atomically_and_never_overwrites_sample(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            # Report serialization is independent of UnityPy's native bundle reader.
            # Use the explicitly unsupported CDB route so Windows temp cleanup does
            # not depend on the lifetime of a UnityPy file handle.
            path, payload = self._sample(Path(temp_dir), "sample.cdb")
            report = run_parser_lab(path, expected_size=len(payload))
            destination = Path(temp_dir) / "reports" / "sample-report.json"

            saved = save_parser_lab_report(report, destination)
            data = json.loads(saved.read_text(encoding="utf-8"))

            self.assertEqual(saved, destination.resolve())
            self.assertEqual(data["input_name"], "sample.cdb")
            self.assertEqual(data["sha256"], hashlib.sha256(payload).hexdigest())
            self.assertEqual(path.read_bytes(), payload)
            self.assertEqual(list(destination.parent.glob("*.tmp")), [])

            with self.assertRaisesRegex(ValueError, "must not overwrite"):
                save_parser_lab_report(report, path)

    def test_summary_shows_first_failed_stage_and_stage_results(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path, _payload = self._sample(Path(temp_dir))
            report = run_parser_lab(path, expected_size=999)
            summary = format_parser_lab_summary(report)

            self.assertIn("Outcome: FAILED", summary)
            self.assertIn("First failed stage: manifest_integrity", summary)
            self.assertIn("[FAILED     ] manifest_integrity", summary)

    def test_parser_lab_dispatches_v3_cdb_complete_partial_and_failed_without_unitypy(self) -> None:
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        certificate = make_certificate(private_key.public_key())
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            cdb_bytes = make_v3_cdb(database, private_key, compressed=True)
            cdb_path = tmp_path / "masterdata_master_0003.cdb"
            cert_path = tmp_path / "vfs.cert"
            out_complete = tmp_path / "decoded_complete.sqlite"
            cdb_path.write_bytes(cdb_bytes)
            cert_path.write_bytes(certificate)

            with patch(
                "src.parser_lab._get_unitypy",
                side_effect=AssertionError("CDB must never dispatch to UnityPy"),
            ) as get_unitypy:
                rep_complete = run_parser_lab(
                    cdb_path,
                    expected_size=len(cdb_bytes),
                    expected_md5=_md5(cdb_bytes),
                    expected_sha256=hashlib.sha256(cdb_bytes).hexdigest(),
                    certificate_path=cert_path,
                    output_sqlite_path=out_complete,
                )
                self.assertEqual(rep_complete.outcome, "complete")
                self.assertEqual(rep_complete.format_candidate, "coneshell_v3")
                self.assertEqual(rep_complete.rsa_signature["status"], "verified")
                self.assertEqual(rep_complete.aes_gcm["status"], "authenticated")
                self.assertEqual(rep_complete.sqlite_summary["quick_check"], "ok")
                self.assertEqual(rep_complete.output_sha256, hashlib.sha256(database).hexdigest())
                self.assertTrue(rep_complete.output_promoted)
                self.assertEqual(out_complete.read_bytes(), database)

                rep_partial = run_parser_lab(
                    cdb_path,
                    skip_signature=True,
                )
                self.assertEqual(rep_partial.outcome, "partial")
                self.assertEqual(rep_partial.rsa_signature["status"], "skipped_by_config")
                self.assertEqual(rep_partial.aes_gcm["status"], "authenticated")
                self.assertEqual(rep_partial.output_sha256, hashlib.sha256(database).hexdigest())
                self.assertFalse(rep_partial.output_promoted)

                rep_missing_rsa = run_parser_lab(cdb_path)
                self.assertEqual(rep_missing_rsa.outcome, "failed")
                self.assertEqual(rep_missing_rsa.rsa_signature["status"], "missing_certificate")
                self.assertEqual(rep_missing_rsa.aes_gcm["status"], "authenticated")

                bad_sig = bytearray(cdb_bytes)
                bad_sig[60] ^= 1
                bad_cdb_path = tmp_path / "bad_rsa_0003.cdb"
                bad_cdb_path.write_bytes(bad_sig)
                rep_invalid_rsa = run_parser_lab(
                    bad_cdb_path,
                    certificate_path=cert_path,
                )
                self.assertEqual(rep_invalid_rsa.outcome, "failed")
                self.assertEqual(rep_invalid_rsa.rsa_signature["status"], "invalid")
                self.assertEqual(rep_invalid_rsa.aes_gcm["status"], "authenticated")

            get_unitypy.assert_not_called()

    def test_parser_lab_reports_0004_cdb_and_sig_unsupported_without_unitypy(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            cdb_0004 = tmp_path / "masterdata_master_0004.cdb"
            cdb_0004.write_bytes(b"\x76\x4e\x6f\xb8" + bytes(400))
            sig_0004 = tmp_path / "masterdata_master_0004.cdb.sig"
            sig_0004.write_bytes(bytes(256))

            with patch(
                "src.parser_lab._get_unitypy",
                side_effect=AssertionError("0004.cdb and .sig must never dispatch to UnityPy"),
            ) as get_unitypy:
                rep_0004 = run_parser_lab(cdb_0004)
                self.assertEqual(rep_0004.outcome, "unsupported")
                self.assertEqual(rep_0004.format_candidate, "cdb")

                rep_sig = run_parser_lab(sig_0004)
                self.assertEqual(rep_sig.outcome, "unsupported")
                self.assertEqual(rep_sig.format_candidate, "signature_companion")

            get_unitypy.assert_not_called()

    def test_cli_inspect_cdb_flags_exit_codes_and_settings_isolation(self) -> None:
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        certificate = make_certificate(private_key.public_key())
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            cdb_bytes = make_v3_cdb(database, private_key, compressed=True)
            cdb_path = tmp_path / "masterdata_master_0003.cdb"
            cert_path = tmp_path / "vfs.cert"
            out_path = tmp_path / "decoded.sqlite"
            report_path = tmp_path / "cdb_report.json"
            cdb_path.write_bytes(cdb_bytes)
            cert_path.write_bytes(certificate)

            with (
                patch(
                    "src.cli.RuntimeSettings.load",
                    side_effect=AssertionError("CDB inspection must not load application settings"),
                ) as load_settings,
                patch(
                    "src.parser_lab._get_unitypy",
                    side_effect=AssertionError("CDB inspection must never load UnityPy"),
                ) as get_unitypy,
                redirect_stdout(io.StringIO()),
            ):
                # Complete run (exit 0)
                with self.assertRaises(SystemExit) as ex_complete:
                    main([
                        "--inspect-cdb", str(cdb_path),
                        "--cdb-cert", str(cert_path),
                        "--cdb-output", str(out_path),
                        "--expected-size", str(len(cdb_bytes)),
                        "--expected-md5", _md5(cdb_bytes),
                        "--expected-sha256", hashlib.sha256(cdb_bytes).hexdigest(),
                        "--expected-output-sha256", hashlib.sha256(database).hexdigest(),
                        "--report", str(report_path),
                    ])
                self.assertEqual(ex_complete.exception.code, 0)
                self.assertEqual(out_path.read_bytes(), database)
                self.assertEqual(json.loads(report_path.read_text(encoding="utf-8"))["outcome"], "complete")

                # Partial run with --cdb-skip-signature and --cdb-overwrite (exit 2)
                with self.assertRaises(SystemExit) as ex_partial:
                    main([
                        "--extract-cdb", str(cdb_path),
                        "--cdb-skip-signature",
                        "--cdb-output", str(out_path),
                        "--cdb-overwrite",
                    ])
                self.assertEqual(ex_partial.exception.code, 2)

                # Failed run without cert or skip-signature (exit 1)
                with self.assertRaises(SystemExit) as ex_failed:
                    main(["--inspect-cdb", str(cdb_path)])
                self.assertEqual(ex_failed.exception.code, 1)

                # Unsupported 0004.cdb run (exit 3)
                cdb_0004 = tmp_path / "masterdata_master_0004.cdb"
                cdb_0004.write_bytes(b"\x76\x4e\x6f\xb8" + bytes(400))
                with self.assertRaises(SystemExit) as ex_unsupported:
                    main(["--inspect-cdb", str(cdb_0004)])
                self.assertEqual(ex_unsupported.exception.code, 3)

            load_settings.assert_not_called()
            get_unitypy.assert_not_called()

    def test_real_cdb_and_sig_parser_lab_acceptance(self) -> None:
        cdb_path = _resolve_cdb_sample_path(REAL_0003_CDB["local_name"])
        sig_path = _resolve_cdb_sample_path(REAL_0004_SIG["local_name"])
        if cdb_path is None or sig_path is None:
            self.skipTest(
                "External CDB/sig samples not present locally. "
                "Set KYOUKA_CDB_SAMPLE_DIR or place sibling Kyouka-Reference/sample."
            )
        before_cdb_sha = _sha256_file(cdb_path)
        before_sig_sha = _sha256_file(sig_path)

        with patch(
            "src.parser_lab._get_unitypy",
            side_effect=AssertionError("Real CDB/sig samples must never dispatch to UnityPy"),
        ) as get_unitypy:
            cdb_rep = run_parser_lab(
                cdb_path,
                expected_size=REAL_0003_CDB["size"],
                expected_md5=REAL_0003_CDB["md5"],
                expected_sha256=REAL_0003_CDB["sha256"],
                skip_signature=True,
            )
            sig_rep = run_parser_lab(sig_path)

        get_unitypy.assert_not_called()
        self.assertEqual(cdb_rep.outcome, "partial")
        self.assertEqual(cdb_rep.format_candidate, "coneshell_v3")
        self.assertEqual(cdb_rep.aes_gcm["status"], "authenticated")
        self.assertEqual(cdb_rep.output_sha256, REAL_0003_CDB["expected_output_sha256"])
        self.assertEqual(cdb_rep.sqlite_summary["quick_check"], "ok")
        self.assertEqual(cdb_rep.sqlite_summary["v1_table_count"], REAL_0003_CDB["expected_v1_table_count"])
        self.assertEqual(sig_rep.outcome, "unsupported")
        self.assertEqual(sig_rep.format_candidate, "signature_companion")
        self.assertEqual(_sha256_file(cdb_path), before_cdb_sha)
        self.assertEqual(_sha256_file(sig_path), before_sig_sha)


if __name__ == "__main__":
    unittest.main()
