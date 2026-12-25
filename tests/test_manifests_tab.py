"""Focused tests for ManifestsTab, ManifestInspectDialog, and UX-04 app wiring."""
from __future__ import annotations

import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.config import RuntimeSettings
from src.gui import KyoukaAssetExplorerApp
from src.ui.manifest_inspect_dialog import ManifestInspectDialog
from src.ui.manifests_tab import ManifestsTab


class ManifestsTabTests(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.notebook = ttk.Notebook(self.root)

    def test_manifests_tab_preserves_original_indices_across_filter_and_callbacks(self) -> None:
        callbacks = {
            "on_load": Mock(),
            "on_refresh": Mock(),
            "on_inspect": Mock(),
            "on_send_to_download": Mock(),
            "on_download_selected": Mock(),
        }
        tab = ManifestsTab(
            self.notebook,
            format_bytes=lambda n: f"{n} B",
            **callbacks,
        )

        # Does not auto-register onto the parent notebook.
        self.assertEqual(self.notebook.tabs(), ())
        self.assertEqual(tab.count_var.get(), "Not loaded")

        for btn in (
            tab.btn_load,
            tab.btn_refresh,
            tab.btn_inspect,
            tab.btn_send_to_download,
            tab.btn_download_selected,
        ):
            btn.invoke()
        for cb in callbacks.values():
            cb.assert_called_once_with()

        manifests = [
            SimpleNamespace(name="soundmanifest", size=100),
            SimpleNamespace(name="storydata_assetmanifest", size=0),
            SimpleNamespace(name="movie2manifest", size=250),
        ]
        tab.set_manifests(manifests)
        self.assertEqual(tab.tree.get_children(), ("0", "1", "2"))
        self.assertEqual(tab.count_var.get(), "3 / 3 manifests")
        self.assertEqual(tab.tree.set("1", "size"), "-")

        # Filtering keeps original backing indices in iid.
        tab.search_var.set("movie")
        self.assertEqual(tab.tree.get_children(), ("2",))
        self.assertEqual(tab.count_var.get(), "1 / 3 manifests")
        tab.tree.selection_set("2")
        self.assertEqual(tab.get_selected_indices(), (2,))

        tab.clear()
        self.assertEqual(tab.tree.get_children(), ())
        self.assertEqual(tab.count_var.get(), "0 / 0 manifests")
        tab.dispose()

    def test_inspect_dialog_pagination_search_and_double_click_guards(self) -> None:
        files = [
            SimpleNamespace(
                name=f"voice_{idx}.awb",
                raw_path=f"v/awb/voice_{idx}.awb",
                path=Path(f"D:/out/v/awb/voice_{idx}.awb"),
                size=idx,
            )
            for idx in range(502)
        ]
        files[1] = SimpleNamespace(name="dup.awb", raw_path="v/awb/dup_1.awb", path=None, size=1)
        files[2] = SimpleNamespace(name="dup.awb", raw_path="v/awb/dup_2.awb", path=None, size=2)
        files[3] = SimpleNamespace(name="no_raw.awb", raw_path=None, path=None, size=3)

        on_select = Mock(return_value=False)
        on_warning = Mock()
        dialog = ManifestInspectDialog(
            self.root,
            manifest_name="soundmanifest",
            files=files,
            base_dir=Path("D:/out"),
            format_bytes=lambda n: f"{n} B",
            on_select_target=on_select,
            on_warning=on_warning,
        )

        # Page 0: 250 items; Previous disabled, Next enabled.
        self.assertEqual(len(dialog.tree.get_children()), 250)
        self.assertIn("1–250 of 502", dialog.page_info_var.get())
        self.assertIn("Page 1/3", dialog.page_info_var.get())
        self.assertTrue(dialog.previous_button.instate(["disabled"]))
        self.assertFalse(dialog.next_button.instate(["disabled"]))

        # Page 2 (last page): 2 items (500, 501); Next disabled.
        dialog.change_page(2)
        self.assertEqual(dialog.tree.get_children(), ("500", "501"))
        self.assertIn("501–502 of 502", dialog.page_info_var.get())
        self.assertTrue(dialog.next_button.instate(["disabled"]))

        # Search by original CDN path resets page and keeps original iid.
        dialog.query_var.set("v/awb/voice_501")
        self.assertEqual(dialog.tree.get_children(), ("501",))
        self.assertEqual(dialog.tree.set("501", "local_path"), "v/awb/voice_501.awb")

        # Empty search result shows empty state.
        dialog.query_var.set("no_such_entry")
        self.assertEqual(dialog.tree.get_children(), ())
        self.assertEqual(dialog.page_info_var.get(), "No matching entries")

        # Missing raw_path and local path render as "Unavailable".
        dialog.query_var.set("no_raw.awb")
        self.assertEqual(dialog.tree.set("3", "cdn_path"), "Unavailable")
        self.assertEqual(dialog.tree.set("3", "local_path"), "Unavailable")

        # Double-click on empty space does nothing.
        with patch.object(dialog.tree, "identify_row", return_value=""):
            self.assertIsNone(dialog._on_double_click(SimpleNamespace(y=0)))
        on_warning.assert_not_called()
        on_select.assert_not_called()

        # Duplicate displayed filename is rejected with parent=dialog.win.
        with patch.object(dialog.tree, "identify_row", return_value="1"):
            self.assertEqual(dialog._on_double_click(SimpleNamespace(y=10)), "break")
        on_warning.assert_called_once()
        self.assertEqual(on_warning.call_args.args[0], "Filename Is Not Unique")
        self.assertIs(on_warning.call_args.args[2], dialog.win)
        on_select.assert_not_called()

        # Missing raw_path is rejected with parent=dialog.win.
        on_warning.reset_mock()
        with patch.object(dialog.tree, "identify_row", return_value="3"):
            self.assertEqual(dialog._on_double_click(SimpleNamespace(y=10)), "break")
        on_warning.assert_called_once()
        self.assertEqual(on_warning.call_args.args[0], "Original CDN Path Unavailable")
        self.assertIs(on_warning.call_args.args[2], dialog.win)
        on_select.assert_not_called()

        # Selection change alone never invokes target callback.
        dialog.query_var.set("voice_501")
        dialog.tree.selection_set("501")
        on_select.assert_not_called()

        # Callback returning False keeps the window alive.
        with patch.object(dialog.tree, "identify_row", return_value="501"):
            self.assertEqual(dialog._on_double_click(SimpleNamespace(y=10)), "break")
        on_select.assert_called_once_with(
            "soundmanifest", "voice_501.awb", "v/awb/voice_501.awb"
        )
        self.assertTrue(dialog.win.winfo_exists())

        # Callback returning True destroys the window.
        on_select.reset_mock()
        on_select.return_value = True
        with patch.object(dialog.tree, "identify_row", return_value="501"):
            self.assertEqual(dialog._on_double_click(SimpleNamespace(y=10)), "break")
        on_select.assert_called_once_with(
            "soundmanifest", "voice_501.awb", "v/awb/voice_501.awb"
        )
        self.assertFalse(dialog.win.winfo_exists())

    def test_inspect_dialog_close_dispatches_nothing(self) -> None:
        on_select = Mock(return_value=True)
        dialog = ManifestInspectDialog(
            self.root,
            manifest_name="soundmanifest",
            files=[SimpleNamespace(name="a.awb", raw_path="v/awb/a.awb", path=None, size=1)],
            base_dir=None,
            format_bytes=str,
            on_select_target=on_select,
        )
        dialog.close()
        self.assertFalse(dialog.win.winfo_exists())
        on_select.assert_not_called()

    def test_app_clear_manifest_views_and_stale_version_guards(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.root = self.root
        app.notebook = self.notebook
        app.settings = RuntimeSettings(version=200)
        app._busy = False
        app._version_guard_depth = 0
        app._loaded_manifests = []
        app._loaded_manifests_version = None
        app._explorer_tab_widgets = None
        app._run_in_background = Mock()
        app._effective_truth_version = lambda: 200
        app._build_tab_manifests()

        # Clearing when empty preserves "Not loaded".
        app._clear_manifest_views()
        self.assertEqual(app._manifests_tab_ui.count_var.get(), "Not loaded")

        # Loading and clearing resets both app state and view rows.
        stale = SimpleNamespace(name="storydata_assetmanifest", size=64, version=150)
        app._loaded_manifests = [stale]
        app._loaded_manifests_version = 150
        app._manifests_tab_ui.set_manifests([stale])
        app._manifests_tab_ui.tree.selection_set("0")

        with patch("src.gui.messagebox.showwarning") as warn_box:
            app._inspect_selected_manifest()
            app._send_manifest_to_download_tab()
            self.assertEqual(warn_box.call_count, 2)
        app._run_in_background.assert_not_called()

        with (
            patch("src.gui.messagebox.showwarning") as warn_box,
            patch("src.gui.messagebox.askyesno") as ask_box,
        ):
            app._download_selected_manifests()
            warn_box.assert_called_once()
            ask_box.assert_not_called()

        app._clear_manifest_views()
        self.assertEqual(app._loaded_manifests, [])
        self.assertIsNone(app._loaded_manifests_version)
        self.assertEqual(app._manifests_tab_ui.tree.get_children(), ())
        self.assertEqual(app._manifests_tab_ui.count_var.get(), "0 / 0 manifests")


if __name__ == "__main__":
    unittest.main()
