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
            "Download Queue",
            "=== SUMMARY (",
        )
        for label in expected_labels:
            with self.subTest(label=label):
                self.assertIn(label, source)
        self.assertIn("Advanced Filters", guide)

        with self.subTest(module="settings_tab"):
            tab_source = (src_dir / "ui" / "settings_tab.py").read_text(encoding="utf-8")
            for label in (
                "Audio Codec:",
                "Video Codec:",
                "Auto-Detect",
                "Parallel Download Threads (1-",
                "Connect Timeout (seconds):",
                "Read Timeout (seconds):",
                "Maximum Auto-Retries:",
                "Converter Timeout (seconds):",
                "Third-Party Mirror",
                "TypeTree / DummyDll:",
                "Save Settings to kyouka_config.json",
                "Reset to Defaults",
            ):
                self.assertIn(label, tab_source)
            self.assertNotIn("Robo Ninon", tab_source)

        with self.subTest(module="metadata_tab"):
            tab_source = (src_dir / "ui" / "metadata_tab.py").read_text(encoding="utf-8")
            for label in (
                "Master Database",
                "Search Metadata",
                "Audit Tables",
                "All DB Tables",
                "Find Comment Fields",
                "Skill Level:",
                "Complete Record",
            ):
                self.assertIn(label, tab_source)

        with self.subTest(module="metadata_dialogs"):
            tab_source = (src_dir / "ui" / "metadata_dialogs.py").read_text(encoding="utf-8")
            for label in (
                "Download & Inspect Selected Bundle",
                "Export Evidence Report (JSON)",
                "Download Selected CDN Files",
                "Add Selected to Download Queue",
                "Use as Download Target",
                "Copy Local Bundle Path",
            ):
                self.assertIn(label, tab_source)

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

        with self.subTest(module="glossary_tab"):
            tab_source = (src_dir / "ui" / "glossary_tab.py").read_text(encoding="utf-8")
            self.assertIn("Developer Codenames", tab_source)
            self.assertIn("Search Aliases", tab_source)
            self.assertIn("Search Terms:", tab_source)
            self.assertIn("Decode", tab_source)

        with self.subTest(module="manifests_tab"):
            tab_source = (src_dir / "ui" / "manifests_tab.py").read_text(encoding="utf-8")
            self.assertIn("Load Manifests", tab_source)
            self.assertIn("Force Refresh", tab_source)
            self.assertIn("Inspect Manifest", tab_source)
            self.assertIn("Send to Download Tab (Edit Filters)", tab_source)
            self.assertIn("Download Selected Manifests", tab_source)

        with self.subTest(module="manifest_inspect_dialog"):
            tab_source = (src_dir / "ui" / "manifest_inspect_dialog.py").read_text(encoding="utf-8")
            self.assertIn("Search name or CDN path:", tab_source)
            self.assertIn("Filename Is Not Unique", tab_source)
            self.assertIn("Original CDN Path Unavailable", tab_source)

        with self.subTest(module="download_tab"):
            tab_source = (src_dir / "ui" / "download_tab.py").read_text(encoding="utf-8")
            for label in (
                "Quick Target Presets",
                "Browse in Explorer",
                "Save Preset",
                "Delete Preset",
                "Preview Targets",
                "Start Download",
            ):
                self.assertIn(label, tab_source)

        with self.subTest(module="preview_tab"):
            tab_source = (src_dir / "ui" / "preview_tab.py").read_text(encoding="utf-8")
            for label in (
                "Target Preview & Download Estimate",
                "No preview generated.",
                "Target Type",
                "Resolved Local Path",
            ):
                self.assertIn(label, tab_source)

        with self.subTest(module="delta_review_dialog"):
            tab_source = (src_dir / "ui" / "delta_review_dialog.py").read_text(encoding="utf-8")
            for label in (
                "Delta Update — Review Targets",
                "Search targets:",
                "Select All Targets",
                "Select No Targets",
                "Download Selected",
                "No Delta Targets Selected",
            ):
                self.assertIn(label, tab_source)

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
