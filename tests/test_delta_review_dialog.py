"""Standalone real-Tk regression tests for DeltaReviewDialog."""
from __future__ import annotations

import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from src.ui.delta_review_dialog import DeltaReviewDialog
from src.ui.manifest_inspect_dialog import DELTA_REVIEW_PAGE_SIZE


def _make_target(index: int, *, size: int = 100, evidence: tuple[str, ...] = ()) -> SimpleNamespace:
    return SimpleNamespace(
        kind="asset_bundle" if index % 2 == 0 else "sound",
        asset_name=f"asset_{index:03d}.unity3d",
        manifest_name="manifest_a",
        cdn_path=f"a/asset_{index:03d}.unity3d",
        reason="added" if index % 3 == 0 else "changed",
        size=size,
        tags=("delta",),
        evidence=evidence or (f"ev_{index:03d}",),
    )


def _format_bytes(num_bytes: int) -> str:
    return f"{int(num_bytes):,} B"


class DeltaReviewDialogTests(unittest.TestCase):
    def _make_root(self) -> tk.Tk:
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable: {exc}")
        root.geometry("980x680")
        root.deiconify()
        self.addCleanup(root.destroy)
        return root

    def test_pagination_search_selection_confirmation_and_cancel_paths(self) -> None:
        root = self._make_root()
        total = DELTA_REVIEW_PAGE_SIZE + 5
        targets = [_make_target(i, size=10 + i) for i in range(total)]
        expected_total_bytes = sum(item.size for item in targets)
        on_confirm = Mock()
        on_track = Mock()
        on_info = Mock()

        dialog = DeltaReviewDialog(
            root,
            targets=targets,
            truth_version=10071800,
            notes="Delta review notes.",
            format_bytes=_format_bytes,
            on_confirm_selected=on_confirm,
            on_track_window=on_track,
            on_info=on_info,
            grab=False,
        )
        self.addCleanup(lambda: dialog.win.destroy() if dialog.win.winfo_exists() else None)
        root.update()

        on_track.assert_called_once_with(dialog.win)
        self.assertEqual(len(dialog.tree.get_children()), DELTA_REVIEW_PAGE_SIZE)
        self.assertEqual(dialog.selected_total_bytes, expected_total_bytes)
        self.assertIn("Page 1/2", dialog.page_info_var.get())
        self.assertIn("Showing 1–250 of 255", dialog.page_info_var.get())
        self.assertTrue(dialog.previous_button.instate(["disabled"]))
        self.assertFalse(dialog.next_button.instate(["disabled"]))

        # Page navigation shows the remaining 5 items with original iids.
        dialog.next_button.invoke()
        root.update()
        self.assertEqual(dialog.current_page, 1)
        self.assertEqual(len(dialog.tree.get_children()), 5)
        self.assertEqual(dialog.tree.get_children()[0], str(DELTA_REVIEW_PAGE_SIZE))
        self.assertIn("Page 2/2", dialog.page_info_var.get())
        self.assertFalse(dialog.previous_button.instate(["disabled"]))
        self.assertTrue(dialog.next_button.instate(["disabled"]))

        # Toggle column #1 via tree click updates symbol, count, and byte total.
        first_iid = str(DELTA_REVIEW_PAGE_SIZE)
        first_size = targets[DELTA_REVIEW_PAGE_SIZE].size
        bbox = dialog.tree.bbox(first_iid, "#1")
        self.assertTrue(bbox)
        click_event = SimpleNamespace(x=bbox[0] + 4, y=bbox[1] + 4)
        self.assertEqual(dialog._on_tree_click(click_event), "break")
        self.assertEqual(dialog.tree.item(first_iid, "values")[0], "—")
        self.assertEqual(len(dialog.selected_indexes), total - 1)
        self.assertEqual(dialog.selected_total_bytes, expected_total_bytes - first_size)
        self.assertIn(f"Download Selected ({total - 1:,})", str(dialog.download_button.cget("text")))

        # Non-#1 column clicks do not toggle selection.
        name_bbox = dialog.tree.bbox(first_iid, "#3")
        self.assertTrue(name_bbox)
        self.assertIsNone(dialog._on_tree_click(SimpleNamespace(x=name_bbox[0] + 4, y=name_bbox[1] + 4)))
        self.assertEqual(len(dialog.selected_indexes), total - 1)

        # Search filters across filename/CDN path/evidence and resets to page 0.
        dialog.search_var.set("ev_003")
        root.update()
        self.assertEqual(dialog.current_page, 0)
        self.assertEqual(dialog.tree.get_children(), ("3",))
        self.assertIn("Showing 1–1 of 1", dialog.page_info_var.get())
        on_confirm.assert_not_called()

        # Select No Targets applies across ALL pages and blocks confirmation.
        dialog.select_none_button.invoke()
        self.assertEqual(len(dialog.selected_indexes), 0)
        self.assertEqual(dialog.selected_total_bytes, 0)
        self.assertTrue(dialog.download_button.instate(["disabled"]))
        dialog.confirm_selected()
        on_info.assert_called_once()
        on_confirm.assert_not_called()

        # Select All Targets restores ALL targets across every page.
        dialog.select_all_button.invoke()
        self.assertEqual(len(dialog.selected_indexes), total)
        self.assertEqual(dialog.selected_total_bytes, expected_total_bytes)
        dialog.search_var.set("")
        root.update()
        self.assertEqual(len(dialog.tree.get_children()), DELTA_REVIEW_PAGE_SIZE)

        # Deselect one target and verify confirm_selected passes ordered targets without auto-closing.
        dialog.toggle_index(1)
        dialog.confirm_selected()
        on_confirm.assert_called_once()
        passed_dialog, passed_targets = on_confirm.call_args.args
        self.assertIs(passed_dialog, dialog)
        self.assertEqual(len(passed_targets), total - 1)
        self.assertNotIn(targets[1], passed_targets)
        self.assertTrue(dialog.win.winfo_exists())

        # Empty search yields "No matching targets".
        dialog.search_var.set("does-not-exist-anywhere")
        root.update()
        self.assertEqual(dialog.page_info_var.get(), "No matching targets")
        self.assertEqual(dialog.tree.get_children(), ())

        # Cancel / Escape closes without re-dispatching and detaches search trace.
        on_confirm.reset_mock()
        dialog.cancel_button.invoke()
        self.assertFalse(dialog.win.winfo_exists())
        on_confirm.assert_not_called()
        self.assertIsNone(dialog._search_trace_id)

    def test_escape_closes_without_dispatching(self) -> None:
        root = self._make_root()
        on_confirm = Mock()
        dialog = DeltaReviewDialog(
            root,
            targets=[_make_target(0)],
            truth_version=10071800,
            notes="Escape check.",
            format_bytes=_format_bytes,
            on_confirm_selected=on_confirm,
            grab=False,
        )
        root.update()
        dialog.win.focus_force()
        root.update()
        dialog.win.event_generate("<Escape>")
        root.update()
        self.assertFalse(dialog.win.winfo_exists())
        on_confirm.assert_not_called()


if __name__ == "__main__":
    unittest.main()
