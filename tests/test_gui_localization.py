"""Regression tests for user-facing GUI localization."""
from __future__ import annotations

import unittest
from pathlib import Path


class GuiLocalizationContractTests(unittest.TestCase):
    def test_settings_labels_are_english(self) -> None:
        gui_path = Path(__file__).resolve().parents[1] / "src" / "gui.py"
        source = gui_path.read_text(encoding="utf-8")

        expected_labels = (
            "Audio Codec:",
            "Video Codec:",
            "Auto-Detect",
            "Parallel Download Threads (1-12):",
            "Connect Timeout (seconds):",
            "Read Timeout (seconds):",
            "Maximum Auto-Retries:",
            "Converter Timeout (seconds):",
            "=== SUMMARY (",
        )
        for label in expected_labels:
            with self.subTest(label=label):
                self.assertIn(label, source)

        legacy_labels = (
            "Thread Download Paralel",
            "Connect Timeout (detik)",
            "Read Timeout (detik)",
            "Maksimal Auto-Retry",
            "Timeout Converter (detik)",
            "Paksa download ulang",
            "butuh vgmstream",
            "butuh UsmToolkit",
            "ID / Kata Tambahan",
            "RINGKASAN",
        )
        for label in legacy_labels:
            with self.subTest(label=label):
                self.assertNotIn(label, source)

    def test_quick_guide_and_presets_are_english_and_non_empty(self) -> None:
        from src.cli import PRESETS
        from src.gui import QUICK_GUIDE_SECTIONS

        forbidden_tokens = ("terakhir", "jalankan", "pilih", "bantuan", "unduh")
        for heading, body in QUICK_GUIDE_SECTIONS:
            self.assertTrue(heading.strip())
            self.assertTrue(body.strip())
            lowered = f"{heading}\n{body}".casefold()
            for token in forbidden_tokens:
                self.assertNotIn(token, lowered)

        for preset in PRESETS:
            self.assertTrue(preset["label"].strip())
            self.assertTrue(preset["desc"].strip())
            lowered = f"{preset['label']}\n{preset['desc']}".casefold()
            for token in forbidden_tokens:
                self.assertNotIn(token, lowered)


if __name__ == "__main__":
    unittest.main()
