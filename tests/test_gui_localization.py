"""Regression tests for user-facing GUI localization."""
from __future__ import annotations

import unittest
from pathlib import Path


class GuiLocalizationContractTests(unittest.TestCase):
    def test_settings_labels_are_english(self) -> None:
        src_dir = Path(__file__).resolve().parents[1] / "src"
        source = (src_dir / "gui.py").read_text(encoding="utf-8")
        guide = (src_dir / "ui" / "quick_guide_dialog.py").read_text(encoding="utf-8")

        expected_labels = (
            "Browse in Explorer",
            "Download Queue",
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
        self.assertIn("Advanced Filters", guide)

        with self.subTest(module="spine_tab"):
            tab_source = (src_dir / "ui" / "spine_tab.py").read_text(encoding="utf-8")
            self.assertIn("6-Digit Unit ID:", tab_source)

        with self.subTest(module="failed_tab"):
            tab_source = (src_dir / "ui" / "failed_tab.py").read_text(encoding="utf-8")
            self.assertIn("Clear Failed List", tab_source)

        with self.subTest(module="log_tab"):
            tab_source = (src_dir / "ui" / "log_tab.py").read_text(encoding="utf-8")
            self.assertIn("Session activity", tab_source)
            self.assertIn("⌫", tab_source)
            self.assertIn("⇩", tab_source)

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
                self.assertNotIn(label, guide)

    def test_quick_guide_and_presets_are_english_and_non_empty(self) -> None:
        import re
        from src.cli import PRESETS
        from src.gui import QUICK_GUIDE_SECTIONS

        forbidden_tokens = ("terakhir", "jalankan", "pilih", "bantuan", "unduh")
        cjk_kana_re = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
        for heading, body in QUICK_GUIDE_SECTIONS:
            self.assertTrue(heading.strip())
            self.assertTrue(body.strip())
            combined = f"{heading}\n{body}"
            self.assertIsNone(cjk_kana_re.search(combined))
            lowered = combined.casefold()
            for token in forbidden_tokens:
                self.assertNotIn(token, lowered)

        for preset in PRESETS:
            self.assertTrue(preset["label"].strip())
            self.assertTrue(preset["desc"].strip())
            combined = f"{preset['label']}\n{preset['desc']}"
            self.assertIsNone(cjk_kana_re.search(combined))
            lowered = combined.casefold()
            for token in forbidden_tokens:
                self.assertNotIn(token, lowered)


if __name__ == "__main__":
    unittest.main()
