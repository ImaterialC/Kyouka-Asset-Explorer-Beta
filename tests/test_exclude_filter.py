"""Tests for comma-separated downloadable-filename exclusions."""
from __future__ import annotations

import unittest
from dataclasses import dataclass

from src.cli import _build_arg_parser
from src.files.file_container import exclude_files_by_terms, parse_exclude_terms


@dataclass
class NamedTarget:
    name: str


class ExcludeFilterTests(unittest.TestCase):
    def test_cli_accepts_comma_separated_except_keywords(self) -> None:
        args = _build_arg_parser().parse_args(
            ["--manifest", "bg", "--except", "seasonal,event"]
        )
        self.assertEqual(args.except_filter, "seasonal,event")

    def test_terms_are_trimmed_casefolded_and_deduplicated(self) -> None:
        self.assertEqual(
            parse_exclude_terms(" voice, boss ,BGM,, voice,   "),
            ("voice", "boss", "bgm"),
        )

    def test_any_case_insensitive_substring_excludes_a_target(self) -> None:
        targets = [
            NamedTarget("vo_character_1001.acb"),
            NamedTarget("bgm_battle_loop.acb"),
            NamedTarget("storydata_5001001.unity3d"),
            NamedTarget("boss_room_bg.unity3d"),
        ]

        included, excluded_count = exclude_files_by_terms(
            targets, parse_exclude_terms("VO_, BGM,unused")
        )

        self.assertEqual(
            [target.name for target in included],
            ["storydata_5001001.unity3d", "boss_room_bg.unity3d"],
        )
        self.assertEqual(excluded_count, 2)

    def test_empty_except_keeps_every_target(self) -> None:
        targets = [NamedTarget("first.unity3d"), NamedTarget("second.awb")]
        included, excluded_count = exclude_files_by_terms(
            targets, parse_exclude_terms("")
        )
        self.assertEqual(included, targets)
        self.assertEqual(excluded_count, 0)


if __name__ == "__main__":
    unittest.main()
