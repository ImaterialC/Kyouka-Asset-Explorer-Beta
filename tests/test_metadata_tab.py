"""Focused standalone tests for src.ui.metadata_tab and src.ui.metadata_dialogs."""
from __future__ import annotations

import tkinter as tk
import unittest
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import Mock

from src.ui.metadata_dialogs import (
    MetadataAssetMatchesDialog,
    MetadataUnityCrossRefDialog,
)
from src.ui.metadata_tab import MetadataTab


class MetadataTabAndDialogsTests(unittest.TestCase):
    def _create_root(self) -> tk.Tk:
        try:
            root = tk.Tk()
            root.withdraw()
            return root
        except tk.TclError as exc:
            self.skipTest(f"Tk unavailable on headless host: {exc}")
            raise

    def test_metadata_tab_iid_alignment_alias_banner_and_db_gating(self) -> None:
        root = self._create_root()
        try:
            notebook = ttk.Notebook(root)
            tab = MetadataTab(
                notebook,
                categories=(
                    "All metadata categories",
                    "Specific Unit (ID)",
                    "Unit skills",
                ),
                on_category_changed=Mock(),
                on_search=Mock(),
                on_audit=Mock(),
                on_inventory=Mock(),
                on_comment_fields=Mock(),
                on_record_selected=Mock(),
                on_record_double_click=Mock(return_value=None),
                on_export_results=Mock(),
                on_export_translation=Mock(),
                on_export_all_japanese=Mock(),
                on_export_category_corpus=Mock(),
                on_export_unity_text=Mock(),
                on_find_related_cdn=Mock(),
                on_cross_reference_unity=Mock(),
                on_menu_hint=Mock(),
            )
            notebook.add(tab.frame, text="Metadata")

            tab.set_results(
                [
                    ("unit_data", "103601", "Kyouka", "Line A"),
                    ("unit_comments", "1036001", "Comment", "Line B"),
                ],
                count_text="2 result(s)",
                alias_summary="Resolved alias 'kyouka' -> 103601",
            )
            self.assertEqual(tab.tree.get_children(), ("0", "1"))
            self.assertEqual(tab.get_selected_index(), 0)
            self.assertIn("Resolved alias", tab.alias_banner_var.get())
            self.assertEqual(tab.alias_banner_label.winfo_manager(), "grid")

            # Missing DB disables DB controls and entries 0..3 while keeping Unity export (index 4) active.
            tab.set_db_available(False)
            for idx in (0, 1, 2, 3):
                self.assertEqual(str(tab.export_menu.entrycget(idx, "state")), "disabled")
            self.assertEqual(str(tab.export_menu.entrycget(4, "state")), "normal")
            self.assertEqual(str(tab.btn_search.cget("state")), "disabled")
            self.assertEqual(tab.alias_banner_var.get(), "")
            self.assertEqual(tab.alias_banner_label.winfo_manager(), "")
            self.assertIn("Master DB missing", tab.count_var.get())

            tab.set_db_available(True, unit_values=("Select a Unit...", "Kyouka [103601]"))
            for idx in (0, 1, 2, 3, 4):
                self.assertEqual(str(tab.export_menu.entrycget(idx, "state")), "normal")
            self.assertEqual(str(tab.btn_search.cget("state")), "normal")
            self.assertEqual(str(tab.unit_combo.cget("state")), "readonly")

            self.assertFalse(tab.update_category_controls("Unit skills"))
            self.assertEqual(tab.skill_level_bar.winfo_manager(), "grid")
            self.assertTrue(tab.update_category_controls("Specific Unit (ID)"))
            self.assertEqual(tab.unit_combo.winfo_manager(), "grid")
            self.assertEqual(tab.skill_level_bar.winfo_manager(), "")
            tab.dispose()
        finally:
            root.destroy()

    def test_cross_ref_dialog_dispatches_only_on_explicit_inspect_and_respects_eligibility(self) -> None:
        root = self._create_root()
        try:
            on_inspect = Mock()
            report = {
                "entity_label": "Unit 103601",
                "truth_version": 10071800,
                "metadata_text_reference_count": 1,
                "exact_text_match_count": 0,
                "object_identifier_match_count": 0,
                "cdn_candidate_count": 2,
                "link_count": 2,
                "inventory_available": True,
                "links": [
                    {
                        "evidence_level": "exact_text",
                        "evidence_label": "Exact text match",
                        "kind": "asset_bundle",
                        "manifest_name": "assetmanifest",
                        "asset_name": "exact.unity3d",
                        "path": "a/exact.unity3d",
                    },
                    {
                        "evidence_level": "identifier_candidate",
                        "evidence_label": "Identifier candidate",
                        "kind": "asset_bundle",
                        "manifest_name": "assetmanifest",
                        "asset_name": "cand.unity3d",
                        "path": "a/cand.unity3d",
                    },
                ],
            }
            dialog = MetadataUnityCrossRefDialog(
                root,
                report=report,
                has_unitypy=True,
                can_inspect=True,
                on_inspect_bundle=on_inspect,
            )
            # First row is exact_text -> inspect disabled; changing selection does not dispatch.
            self.assertEqual(str(dialog.inspect_button.cget("state")), "disabled")
            dialog.tree.selection_set("1")
            dialog._on_selection_changed()
            self.assertEqual(str(dialog.inspect_button.cget("state")), "normal")
            on_inspect.assert_not_called()

            dialog.inspect_button.invoke()
            on_inspect.assert_called_once()
            self.assertEqual(on_inspect.call_args.args[1]["asset_name"], "cand.unity3d")

            on_inspect.reset_mock()
            dialog.close()
            on_inspect.assert_not_called()
        finally:
            root.destroy()

    def test_asset_matches_dialog_close_and_selection_never_dispatch_and_respects_callback_bool(self) -> None:
        root = self._create_root()
        try:
            match = SimpleNamespace(
                manifest_name="assetmanifest",
                asset_name="unit_103601.unity3d",
                matched_queries=("103601",),
                match_roles=("unit_id",),
                match_evidence=("Filename token match",),
                path="a/unit_103601.unity3d",
                kind="asset_bundle",
                size=1024,
            )
            on_use = Mock(return_value=False)
            on_queue = Mock(return_value=False)
            on_download = Mock(return_value=False)

            dialog = MetadataAssetMatchesDialog(
                root,
                entity_label="Unit 103601",
                matches=[match],
                indexed_objects=[],
                format_bytes=lambda n: f"{n} B",
                on_use_target=on_use,
                on_queue_selected=on_queue,
                on_download_selected=on_download,
            )
            dialog.tree.selection_set("0")
            dialog._on_candidate_select()
            on_use.assert_not_called()
            on_queue.assert_not_called()
            on_download.assert_not_called()

            # Returning False keeps the dialog open.
            dialog.btn_use_target.invoke()
            on_use.assert_called_once_with(0)
            self.assertTrue(dialog.win.winfo_exists())

            dialog.btn_download_selected.invoke()
            on_download.assert_called_once_with((0,))
            self.assertTrue(dialog.win.winfo_exists())

            # Returning True closes the dialog cleanly.
            on_queue.return_value = True
            dialog.btn_queue_selected.invoke()
            on_queue.assert_called_once_with((0,))
            self.assertFalse(dialog.win.winfo_exists())

            # Closing directly never invokes any callback.
            on_use.reset_mock()
            on_queue.reset_mock()
            on_download.reset_mock()
            dialog2 = MetadataAssetMatchesDialog(
                root,
                entity_label="Unit 103601",
                matches=[match],
                indexed_objects=None,
                format_bytes=lambda n: f"{n} B",
                on_use_target=on_use,
                on_queue_selected=on_queue,
                on_download_selected=on_download,
            )
            dialog2.tree.selection_set("0")
            dialog2._on_candidate_select()
            dialog2.close()
            on_use.assert_not_called()
            on_queue.assert_not_called()
            on_download.assert_not_called()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
