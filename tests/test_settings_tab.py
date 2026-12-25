"""Focused standalone tests for src.ui.settings_tab."""
from __future__ import annotations

import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import Mock

from src.ui.settings_tab import SettingsTab


class SettingsTabTests(unittest.TestCase):
    def _create_root(self) -> tk.Tk:
        try:
            root = tk.Tk()
            root.withdraw()
            return root
        except tk.TclError as exc:
            self.skipTest(f"Tk unavailable on headless host: {exc}")
            raise

    def _build_tab(self, root: tk.Tk) -> tuple[SettingsTab, dict[tk.Misc, str], Mock]:
        tooltips: dict[tk.Misc, str] = {}
        on_codec_changed = Mock()
        notebook = ttk.Notebook(root)
        notebook.pack(fill="both", expand=True)
        tab = SettingsTab(
            notebook,
            download_modes=("skip", "skip_any", "redownload"),
            default_download_mode="skip",
            image_formats=(".png", ".webp", ".jpg"),
            master_db_provider_labels=(
                "Official Direct CDN (0003.cdb)",
                "Third-Party Mirror",
                "Custom URL",
            ),
            default_master_db_source="Official Direct CDN (0003.cdb)",
            max_download_workers=12,
            effective_process_limit=4,
            max_conversion_workers_cap=8,
            initial_max_workers=4,
            initial_max_convert_workers=2,
            on_browse_output_dir=Mock(),
            on_browse_vgm=Mock(),
            on_browse_usm=Mock(),
            on_auto_detect_codecs=Mock(),
            on_codec_entry_changed=on_codec_changed,
            on_browse_typetree_file=Mock(),
            on_browse_typetree_folder=Mock(),
            on_clear_typetree_path=Mock(),
            on_save_settings=Mock(),
            on_reset_settings=Mock(),
            register_tooltip=lambda widget, text: tooltips.__setitem__(widget, text),
        )
        notebook.add(tab.frame, text="Settings")
        return tab, tooltips, on_codec_changed

    def test_standalone_provider_gating_tooltips_and_dispose(self) -> None:
        root = self._create_root()
        try:
            tab, tooltips, on_codec_changed = self._build_tab(root)

            # Custom URL input starts disabled and unlocks only for "Custom URL".
            self.assertEqual(str(tab.master_db_custom_url_entry.cget("state")), "disabled")
            tab.set_master_db_source.set("Custom URL")
            tab.update_custom_url_state()
            self.assertEqual(str(tab.master_db_custom_url_entry.cget("state")), "normal")
            tab.set_master_db_source.set("Third-Party Mirror")
            tab.update_custom_url_state()
            self.assertEqual(str(tab.master_db_custom_url_entry.cget("state")), "disabled")

            # Tooltip registration invariants and hidden mirror brand.
            self.assertGreaterEqual(len(tab.widgets), 28)
            for widget in tab.widgets:
                self.assertIn(widget, tooltips)
                self.assertTrue(tooltips[widget].strip())
            self.assertIn("vgmstream-cli", tooltips[tab.audio_codec_label])
            self.assertIn("UsmToolkit", tooltips[tab.video_codec_label])
            self.assertIn("vgmstream\\test.exe", tooltips[tab.video_codec_label])
            self.assertNotIn("Robo Ninon", " ".join(tab.master_db_source_combo.cget("values")))
            self.assertNotIn("Robo Ninon", tooltips[tab.master_db_source_combo])
            self.assertTrue(tooltips[tab.btn_reset_settings].startswith("\u26a0"))

            # Codec trace fires while active and stops after dispose().
            tab.set_vgm_path.set("C:/custom/vgmstream-cli.exe")
            tab.set_usm_path.set("C:/custom/UsmToolkit.exe")
            self.assertEqual(on_codec_changed.call_count, 2)
            tab.dispose()
            on_codec_changed.reset_mock()
            tab.set_vgm_path.set("C:/other/vgmstream-cli.exe")
            tab.set_usm_path.set("C:/other/UsmToolkit.exe")
            on_codec_changed.assert_not_called()
        finally:
            root.destroy()

    def test_standalone_fit_inside_980x680_at_tk_scaling_2(self) -> None:
        root = self._create_root()
        original_scaling = root.tk.call("tk", "scaling")
        try:
            root.tk.call("tk", "scaling", 2.0)
            root.geometry("980x680+9000+9000")
            root.deiconify()
            tab, _tooltips, _on_codec_changed = self._build_tab(root)
            root.update()

            clear_right = (
                tab.btn_clear_typetree.winfo_rootx()
                - root.winfo_rootx()
                + tab.btn_clear_typetree.winfo_width()
            )
            clear_bottom = (
                tab.btn_clear_typetree.winfo_rooty()
                - root.winfo_rooty()
                + tab.btn_clear_typetree.winfo_height()
            )
            save_bottom = (
                tab.btn_save_settings.winfo_rooty()
                - root.winfo_rooty()
                + tab.btn_save_settings.winfo_height()
            )
            self.assertLessEqual(clear_right, 980)
            self.assertLessEqual(clear_bottom, 680)
            self.assertLessEqual(save_bottom, 680)
        finally:
            try:
                root.tk.call("tk", "scaling", original_scaling)
            except tk.TclError:
                pass
            root.destroy()


if __name__ == "__main__":
    unittest.main()
