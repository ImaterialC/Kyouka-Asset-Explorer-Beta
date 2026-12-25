"""Standalone real-Tk regression tests for DownloadTab and PreviewTab."""
from __future__ import annotations

import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import Mock, patch

from src.ui.download_tab import DownloadTab, apply_preset_tree_rows
from src.ui.preview_tab import PreviewTab


def _make_root(test_case: unittest.TestCase) -> tk.Tk:
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        test_case.skipTest(f"Real Tk display unavailable: {exc}")
    root.geometry("980x680")
    root.withdraw()
    test_case.addCleanup(root.destroy)
    return root


class DownloadTabAndPreviewTabTests(unittest.TestCase):
    def _build_download_tab(
        self,
        notebook: ttk.Notebook,
        *,
        entries: list[dict[str, object]],
        callbacks: dict[str, Mock],
        bound_tooltips: dict[object, object],
    ) -> DownloadTab:
        def _bind_tooltip(widget: tk.Widget, provider: object) -> None:
            bound_tooltips[widget] = provider

        return DownloadTab(
            notebook,
            preset_entries=entries,
            tag_for_entry=lambda item: str(item.get("tag", "common_preset")),
            preset_tooltip_text=callbacks["preset_tooltip_text"],
            on_preset_selected=callbacks["on_preset_selected"],
            on_preset_double_click=callbacks["on_preset_double_click"],
            on_browse_explorer=callbacks["on_browse_explorer"],
            on_save_preset=callbacks["on_save_preset"],
            on_delete_preset=callbacks["on_delete_preset"],
            cdn_path_choices=[("* — All CDN Paths", "*"), ("a/ — Unity AssetBundles", "a/")],
            bundle_content_options={"All": "all", "Story": "text_story"},
            initial_filter_scope="Scope: storydata2",
            initial_mode="skip",
            on_apply_selected_preset=callbacks["on_apply_selected_preset"],
            on_toggle_advanced=callbacks["on_toggle_advanced"],
            on_except_filter_edit=callbacks["on_except_filter_edit"],
            on_queue_resume=callbacks["on_queue_resume"],
            on_queue_clear=callbacks["on_queue_clear"],
            on_queue_return=callbacks["on_queue_return"],
            on_manual_filter_edit=callbacks["on_manual_filter_edit"],
            on_validate_filters=callbacks["on_validate_filters"],
            on_content_profile_changed=callbacks["on_content_profile_changed"],
            on_quick_mode_changed=callbacks["on_quick_mode_changed"],
            on_quick_conv_toggled=callbacks["on_quick_conv_toggled"],
            on_push_quick_settings=callbacks["on_push_quick_settings"],
            on_run_delta=callbacks["on_run_delta"],
            on_run_cdb_local=callbacks["on_run_cdb_local"],
            on_flatten_toggled=callbacks["on_flatten_toggled"],
            on_preview=callbacks["on_preview"],
            on_download=callbacks["on_download"],
            preview_tooltip_provider=lambda _event: "Preview tooltip text",
            download_tooltip_provider=lambda _event: "Download tooltip text",
            on_filter_scope_changed=callbacks["on_filter_scope_changed"],
            bind_tooltip=_bind_tooltip,
        )

    def test_download_tab_contract_callbacks_tooltips_scroll_and_dispose(self) -> None:
        root = _make_root(self)
        root.deiconify()
        notebook = ttk.Notebook(root)
        notebook.pack(fill="both", expand=True)

        entries = [
            {"id": "delta", "cdn": "DELTA", "label": "Delta Update", "tag": "special_delta"},
            {"id": "cdb", "cdn": "a/", "label": "Master Data CDB", "tag": "special_cdb"},
            {"id": "story", "cdn": "a/", "label": "Story Bundles", "tag": "common_preset"},
            {"id": "mine", "cdn": "SAVED", "label": "My Recipe", "tag": "saved_recipe"},
        ]
        callback_names = (
            "preset_tooltip_text",
            "on_preset_selected",
            "on_preset_double_click",
            "on_browse_explorer",
            "on_save_preset",
            "on_delete_preset",
            "on_apply_selected_preset",
            "on_toggle_advanced",
            "on_except_filter_edit",
            "on_queue_resume",
            "on_queue_clear",
            "on_queue_return",
            "on_manual_filter_edit",
            "on_validate_filters",
            "on_content_profile_changed",
            "on_quick_mode_changed",
            "on_quick_conv_toggled",
            "on_push_quick_settings",
            "on_run_delta",
            "on_run_cdb_local",
            "on_flatten_toggled",
            "on_preview",
            "on_download",
            "on_filter_scope_changed",
        )
        callbacks = {name: Mock() for name in callback_names}
        bound_tooltips: dict[object, object] = {}

        tab = self._build_download_tab(
            notebook, entries=entries, callbacks=callbacks, bound_tooltips=bound_tooltips
        )
        # Standalone construction must not auto-register onto parent notebook.
        self.assertEqual(notebook.tabs(), ())
        notebook.add(tab.frame, text="Download")
        root.update()

        self.assertEqual(tab.preset_tree.get_children(), ("0", "1", "2", "3"))
        self.assertEqual(tab.preset_tree.item("0", "tags"), ("special_delta",))
        self.assertEqual(tab.preset_tree.item("1", "tags"), ("special_cdb",))
        self.assertEqual(tab.preset_tree.item("2", "tags"), ("common_preset",))
        self.assertEqual(tab.preset_tree.item("3", "tags"), ("saved_recipe",))
        self.assertTrue(tab.btn_delete_preset.instate(["disabled"]))
        self.assertIn("Delete the selected saved recipe", bound_tooltips[tab.btn_delete_preset](None))
        self.assertTrue(bound_tooltips[tab.btn_delete_preset](None).startswith("⚠️"))
        self.assertEqual(bound_tooltips[tab.btn_preview](None), "Preview tooltip text")
        self.assertEqual(bound_tooltips[tab.btn_download](None), "Download tooltip text")

        tab.btn_browse_explorer.invoke()
        tab.btn_save_preset.invoke()
        tab.btn_delete_preset.configure(state="normal")
        tab.btn_delete_preset.invoke()
        tab.btn_preview.invoke()
        tab.btn_download.invoke()
        callbacks["on_browse_explorer"].assert_called_once()
        callbacks["on_save_preset"].assert_called_once()
        callbacks["on_delete_preset"].assert_called_once()
        callbacks["on_preview"].assert_called_once()
        callbacks["on_download"].assert_called_once()

        # Re-populating preserves selection by entry ID when requested.
        tab.preset_tree.selection_set("3")
        reordered = [entries[0], entries[3], entries[2]]
        apply_preset_tree_rows(
            tab.preset_tree,
            reordered,
            lambda item: str(item.get("tag", "common_preset")),
            preserve_selection=True,
            previous_entries=entries,
        )
        self.assertEqual(tab.preset_tree.selection(), ("1",))

        # sync_scroll resets yview_moveto(0.0) when content fits without scrolling.
        tab.canvas.yview_moveto(0.4)
        with patch.object(tab.canvas, "winfo_height", return_value=2400):
            tab.sync_scroll()
        self.assertEqual(tab.canvas.yview()[0], 0.0)

        # Footer labels wrap responsively based on action_bar width.
        tab._wrap_footer()
        expected_wrap = max(
            200,
            tab.action_bar.winfo_width() - tab.action_buttons.winfo_reqwidth() - 36,
        )
        self.assertEqual(int(tab.action_target_summary_label.cget("wraplength")), expected_wrap)
        self.assertEqual(int(tab.action_preview_summary_label.cget("wraplength")), expected_wrap)

        # Filter scope trace fires on edit and stops after dispose().
        callbacks["on_filter_scope_changed"].reset_mock()
        tab.right_panel.manifest_filter_var.set("^icon2_assetmanifest$")
        callbacks["on_filter_scope_changed"].assert_called()
        callbacks["on_filter_scope_changed"].reset_mock()
        tab.schedule_refresh(on_after_refresh=lambda _canvas: None)
        tab.dispose()
        tab.dispose()
        tab.right_panel.manifest_filter_var.set("^movie2manifest$")
        callbacks["on_filter_scope_changed"].assert_not_called()

    def test_preview_tab_batched_population_clear_and_dispose(self) -> None:
        root = _make_root(self)
        notebook = ttk.Notebook(root)
        notebook.pack(fill="both", expand=True)

        preview = PreviewTab(notebook)
        self.assertEqual(notebook.tabs(), ())
        notebook.add(preview.frame, text="Preview")

        rows = [("AssetBundle", f"bundle_{i}.unity3d", f"a/bundle_{i}.unity3d", "1 KB") for i in range(5)]
        gen1 = preview.populate_rows(rows, batch_size=2)
        self.assertEqual(gen1, preview.render_generation)
        # First batch inserts synchronously; remaining batches stay queued.
        self.assertEqual(len(preview.tree.get_children()), 2)
        while preview._batch_after_id is not None:
            root.update()
        self.assertEqual(len(preview.tree.get_children()), 5)
        self.assertEqual(preview.tree.get_children()[0], "preview-0")
        self.assertEqual(preview.tree.get_children()[-1], "preview-4")

        # clear() increments generation and stops any pending batch from writing stale rows.
        gen2 = preview.populate_rows(rows, batch_size=2)
        self.assertGreater(gen2, gen1)
        self.assertEqual(len(preview.tree.get_children()), 2)
        self.assertIsNotNone(preview._batch_after_id)
        gen3 = preview.clear("Cleared preview.")
        self.assertGreater(gen3, gen2)
        self.assertIsNone(preview._batch_after_id)
        self.assertEqual(preview.summary_var.get(), "Cleared preview.")
        self.assertEqual(preview.tree.get_children(), ())
        root.update()
        self.assertEqual(preview.tree.get_children(), ())

        # dispose() cancels pending work and increments generation.
        gen4 = preview.populate_rows(rows, batch_size=2)
        preview.dispose()
        self.assertGreater(preview.render_generation, gen4)
        self.assertIsNone(preview._batch_after_id)
        root.update()
        self.assertEqual(len(preview.tree.get_children()), 2)


if __name__ == "__main__":
    unittest.main()
