"""CLI process exit-code regression tests."""
from __future__ import annotations

import unittest
from argparse import Namespace
from unittest.mock import patch

from src.cli import _run_noninteractive, _summary_exit_code
from src.config import RuntimeSettings
from src.dataminer import DatamineSummary


class CliExitCodeTests(unittest.TestCase):
    def _args(self, *, retry: bool) -> Namespace:
        return Namespace(
            validate_sample=None,
            explain=None,
            mode=None,
            convert=False,
            no_convert=False,
            workers=None,
            convert_workers=None,
            version=None,
            output=None,
            content_profile=None,
            skip_unindexed_content_bundles=False,
            retry_failed=retry,
            manifest=None if retry else "story",
            bundle="",
            file="",
            except_filter="",
            literal=False,
        )

    def test_summary_exit_code_covers_success_failures_and_cancellation(self) -> None:
        cases = (
            (DatamineSummary(), 0),
            (DatamineSummary(failed_downloads=1), 1),
            (DatamineSummary(failed_converts=1), 1),
            (DatamineSummary(cancelled=True), 130),
            (DatamineSummary(failed_downloads=1, cancelled=True), 130),
        )
        for summary, expected in cases:
            with self.subTest(summary=summary):
                self.assertEqual(_summary_exit_code(summary), expected)

    def test_manifest_mode_returns_nonzero_for_conversion_failure_and_cancel(self) -> None:
        for summary, expected in (
            (DatamineSummary(failed_converts=1), 1),
            (DatamineSummary(cancelled=True), 130),
        ):
            with self.subTest(summary=summary):
                with patch("src.cli.Dataminer") as dataminer, patch("src.cli._print_summary"):
                    dataminer.return_value.datamine.return_value = summary
                    actual = _run_noninteractive(self._args(retry=False), RuntimeSettings())
                self.assertEqual(actual, expected)

    def test_retry_mode_returns_nonzero_for_conversion_failure_and_cancel(self) -> None:
        for summary, expected in (
            (DatamineSummary(failed_converts=1), 1),
            (DatamineSummary(cancelled=True), 130),
        ):
            with self.subTest(summary=summary):
                with patch("src.cli.Dataminer") as dataminer, patch("src.cli._print_summary"):
                    dataminer.return_value.retry_failed.return_value = summary
                    actual = _run_noninteractive(self._args(retry=True), RuntimeSettings())
                self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
