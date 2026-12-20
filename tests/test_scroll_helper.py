"""Headless & real-Tk regression tests for src/ui/scroll_helper.py (Wave 5A.5)."""
from __future__ import annotations

import ast
import re
import tkinter as tk
from tkinter import ttk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from src.gui import HoverTooltip, KyoukaAssetExplorerApp
from src.preset_capabilities import resolve_preset_capability
from src.ui import tooltips
from src.ui.scroll_helper import (
    DEFAULT_SCROLL_STEP_PX,
    SubtreeScrollController,
    attach_subtree_mousewheel,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
_JP_CHAR_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff9f]")


class _FakeWidget:
    def __init__(self, widget_class: str, master=None) -> None:
        self._class = widget_class
        self.master = master
        self._children: list[_FakeWidget] = []
        self._tags: tuple[str, ...] = (f".fake_{id(self)}", widget_class, ".", "all")
        self.bindings: dict[str, list] = {}
        self.exists = True
        if master is not None and hasattr(master, "_children"):
            master._children.append(self)

    def winfo_class(self) -> str:
        return self._class

    def winfo_children(self) -> list[_FakeWidget]:
        return list(self._children)

    def winfo_exists(self) -> bool:
        return self.exists

    def bindtags(self, new_tags=None):
        if new_tags is None:
            return self._tags
        self._tags = tuple(new_tags)
        return self._tags

    def bind(self, seq: str, func, add: str | None = None) -> None:
        self.bindings.setdefault(seq, []).append(func)


class _FakeCanvas(_FakeWidget):
    def __init__(self, *, yview_range=(0.2, 0.8), xview_range=(0.0, 1.0)) -> None:
        super().__init__("Canvas")
        self.configured: dict = {}
        self.class_bindings: dict[tuple[str, str], list] = {}
        self._yview = list(yview_range)
        self._xview = list(xview_range)
        self.y_scrolls: list[tuple[int, str]] = []
        self.x_scrolls: list[tuple[int, str]] = []

    def configure(self, **kwargs) -> None:
        self.configured.update(kwargs)

    def bind_class(self, tag: str, seq: str, func, add: str | None = None) -> None:
        self.class_bindings.setdefault((tag, seq), []).append(func)

    def unbind_class(self, tag: str, seq: str) -> None:
        self.class_bindings.pop((tag, seq), None)

    def yview(self):
        return tuple(self._yview)

    def xview(self):
        return tuple(self._xview)

    def yview_scroll(self, number: int, what: str) -> None:
        self.y_scrolls.append((number, what))
        span = self._yview[1] - self._yview[0]
        new_start = min(max(0.0, self._yview[0] + number * 0.02), 1.0 - span)
        self._yview = [new_start, new_start + span]

    def xview_scroll(self, number: int, what: str) -> None:
        self.x_scrolls.append((number, what))
        span = self._xview[1] - self._xview[0]
        new_start = min(max(0.0, self._xview[0] + number * 0.02), 1.0 - span)
        self._xview = [new_start, new_start + span]

    def destroy(self) -> None:
        self.exists = False
        for fn in list(self.bindings.get("<Destroy>", [])):
            fn(SimpleNamespace(widget=self))


class ScrollHelperTests(unittest.TestCase):
    def test_ast_hygiene_no_gui_import_and_no_japanese(self) -> None:
        src_path = REPO_ROOT / "src" / "ui" / "scroll_helper.py"
        text = src_path.read_text(encoding="utf-8")
        self.assertIsNone(_JP_CHAR_RE.search(text))
        tree = ast.parse(text, filename=str(src_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn("gui", alias.name.split("."))
            elif isinstance(node, ast.ImportFrom):
                module_name = node.module or ""
                self.assertNotIn("gui", module_name.split("."))
                if node.level > 0:
                    for alias in node.names:
                        self.assertNotEqual(alias.name, "gui")

    def test_bindtag_placement_dynamic_tagging_and_destroy_cleanup(self) -> None:
        canvas = _FakeCanvas()
        content = _FakeWidget("TFrame", master=canvas)
        lbl = _FakeWidget("TLabel", master=content)
        combo = _FakeWidget("TCombobox", master=content)

        ctrl = attach_subtree_mousewheel(canvas, content)
        self.assertEqual(canvas.configured.get("yscrollincrement"), DEFAULT_SCROLL_STEP_PX)
        self.assertEqual(canvas.configured.get("xscrollincrement"), DEFAULT_SCROLL_STEP_PX)
        for widget in (canvas, content, lbl, combo):
            tags = widget.bindtags()
            self.assertIn(ctrl.bindtag, tags)
            cls_idx = tags.index(widget.winfo_class())
            self.assertLess(tags.index(ctrl.bindtag), cls_idx)

        # Re-attaching a new controller on the same canvas cleans up the prior one
        # and generates a distinct monotonic bindtag.
        ctrl_reattached = attach_subtree_mousewheel(canvas, content)
        self.assertNotEqual(ctrl_reattached.bindtag, ctrl.bindtag)
        self.assertTrue(ctrl._cleaned_up)
        for widget in (canvas, content, lbl, combo):
            tags = widget.bindtags()
            self.assertNotIn(ctrl.bindtag, tags)
            self.assertIn(ctrl_reattached.bindtag, tags)
        ctrl = ctrl_reattached

        # Dynamic child created later
        late_entry = _FakeWidget("TEntry", master=content)
        self.assertNotIn(ctrl.bindtag, late_entry.bindtags())
        ctrl.tag_subtree(late_entry)
        tags = late_entry.bindtags()
        self.assertIn(ctrl.bindtag, tags)
        self.assertLess(tags.index(ctrl.bindtag), tags.index("TEntry"))

        # Destroy cleans up class bindings and strips tags cleanly
        canvas.destroy()
        self.assertEqual(canvas.class_bindings, {})
        for widget in (content, lbl, combo, late_entry):
            self.assertNotIn(ctrl.bindtag, widget.bindtags())

        # Rebuilding multiple times leaves zero tag accumulation
        for _ in range(3):
            c2 = _FakeCanvas()
            f2 = _FakeWidget("TFrame", master=c2)
            attach_subtree_mousewheel(c2, f2)
            c2.destroy()
            self.assertEqual(c2.class_bindings, {})
            self.assertEqual(len(f2.bindtags()), 4)

    def test_fractional_precision_touchpad_direction_flip_idle_reset_and_platforms(self) -> None:
        now = [10.0]
        canvas = _FakeCanvas(yview_range=(0.2, 0.8), xview_range=(0.1, 0.7))
        content = _FakeWidget("TFrame", master=canvas)
        lbl = _FakeWidget("TLabel", master=content)
        scroll_events: list[str] = []

        ctrl = SubtreeScrollController(
            canvas,
            content,
            units_per_notch=3.0,
            idle_reset_seconds=0.25,
            on_scroll=lambda: scroll_events.append("scrolled"),
            platform_name="win32",
            clock=lambda: now[0],
        )

        # Precision touchpad small non-120 deltas (-20 each -> +0.5 units each)
        r1 = ctrl._handle_wheel(SimpleNamespace(widget=lbl, delta=-20), horizontal=False)
        self.assertIsNone(r1)  # 0.5 < 1.0, hasn't scrolled yet
        self.assertEqual(canvas.y_scrolls, [])

        now[0] += 0.02
        r2 = ctrl._handle_wheel(SimpleNamespace(widget=lbl, delta=-20), horizontal=False)
        self.assertEqual(r2, "break")
        self.assertEqual(canvas.y_scrolls, [(1, "units")])
        self.assertEqual(len(scroll_events), 1)

        # Accumulate 0.5 then flip direction (+20 -> -0.5) -> resets instead of cancelling partially
        now[0] += 0.02
        ctrl._handle_wheel(SimpleNamespace(widget=lbl, delta=-20), horizontal=False)
        self.assertAlmostEqual(ctrl._accum_y, 0.5)
        now[0] += 0.02
        ctrl._handle_wheel(SimpleNamespace(widget=lbl, delta=20), horizontal=False)
        self.assertAlmostEqual(ctrl._accum_y, -0.5)

        # Idle gap > 250ms resets remainder
        now[0] += 0.30
        ctrl._handle_wheel(SimpleNamespace(widget=lbl, delta=-20), horizontal=False)
        self.assertAlmostEqual(ctrl._accum_y, 0.5)

        # Standard Windows +-120 delta
        canvas.y_scrolls.clear()
        now[0] += 0.30
        r_std = ctrl._handle_wheel(SimpleNamespace(widget=lbl, delta=-120), horizontal=False)
        self.assertEqual(r_std, "break")
        self.assertEqual(canvas.y_scrolls, [(3, "units")])

        # X11 Button-4 / Button-5
        canvas.y_scrolls.clear()
        r_b5 = ctrl._handle_button_scroll(SimpleNamespace(widget=lbl), direction=1, horizontal=False)
        self.assertEqual(r_b5, "break")
        self.assertEqual(canvas.y_scrolls[-1], (3, "units"))
        r_b4 = ctrl._handle_button_scroll(SimpleNamespace(widget=lbl), direction=-1, horizontal=False)
        self.assertEqual(r_b4, "break")
        self.assertEqual(canvas.y_scrolls[-1], (-3, "units"))

        # Shift+MouseWheel / Shift+Button when horizontally scrollable
        r_sh = ctrl._handle_wheel(SimpleNamespace(widget=lbl, delta=-120), horizontal=True)
        self.assertEqual(r_sh, "break")
        self.assertEqual(canvas.x_scrolls[-1], (3, "units"))

        # Vertical-only canvas Shift+MouseWheel returns None safely
        canvas._xview = [0.0, 1.0]
        r_sh_noop = ctrl._handle_wheel(SimpleNamespace(widget=lbl, delta=-120), horizontal=True)
        self.assertIsNone(r_sh_noop)

        # macOS native delta (-2 -> +2 units without /120)
        mac_canvas = _FakeCanvas(yview_range=(0.2, 0.8))
        mac_content = _FakeWidget("TFrame", master=mac_canvas)
        mac_lbl = _FakeWidget("TLabel", master=mac_content)
        mac_ctrl = SubtreeScrollController(
            mac_canvas,
            mac_content,
            platform_name="darwin",
            clock=lambda: now[0],
        )
        self.assertEqual(
            mac_ctrl._handle_wheel(SimpleNamespace(widget=mac_lbl, delta=-2), horizontal=False),
            "break",
        )
        self.assertEqual(mac_canvas.y_scrolls, [(2, "units")])

    def test_widget_passthrough_closed_combobox_and_boundary_behavior(self) -> None:
        canvas = _FakeCanvas(yview_range=(0.2, 0.8))
        content = _FakeWidget("TFrame", master=canvas)
        combo = _FakeWidget("TCombobox", master=content)
        entry = _FakeWidget("TEntry", master=content)
        check = _FakeWidget("TCheckbutton", master=content)

        passthrough_widgets = [
            _FakeWidget(cls_name, master=content)
            for cls_name in (
                "Treeview",
                "Text",
                "Listbox",
                "Spinbox",
                "TSpinbox",
                "TScale",
                "Scale",
                "TScrollbar",
                "Scrollbar",
            )
        ]

        on_scroll = Mock()
        ctrl = SubtreeScrollController(canvas, content, on_scroll=on_scroll, platform_name="win32")

        # Entry & Checkbutton scroll normally
        self.assertEqual(ctrl._handle_wheel(SimpleNamespace(widget=entry, delta=-120), horizontal=False), "break")
        self.assertEqual(ctrl._handle_wheel(SimpleNamespace(widget=check, delta=120), horizontal=False), "break")
        self.assertEqual(on_scroll.call_count, 2)

        # Closed Combobox scrolls canvas AND returns "break"
        before_count = len(canvas.y_scrolls)
        self.assertEqual(ctrl._handle_wheel(SimpleNamespace(widget=combo, delta=-120), horizontal=False), "break")
        self.assertEqual(len(canvas.y_scrolls), before_count + 1)

        # Passthrough widgets always return None and do not scroll canvas
        before_count = len(canvas.y_scrolls)
        for widget in passthrough_widgets:
            self.assertIsNone(
                ctrl._handle_wheel(SimpleNamespace(widget=widget, delta=-120), horizontal=False),
                msg=f"Expected None passthrough for {widget.winfo_class()}",
            )
        self.assertEqual(len(canvas.y_scrolls), before_count)

        # Top boundary: normal widget returns None, closed Combobox STILL returns "break"
        canvas._yview = [0.0, 0.6]
        self.assertIsNone(ctrl._handle_wheel(SimpleNamespace(widget=entry, delta=120), horizontal=False))
        self.assertEqual(ctrl._handle_wheel(SimpleNamespace(widget=combo, delta=120), horizontal=False), "break")

        # Bottom boundary: normal widget returns None, closed Combobox STILL returns "break"
        canvas._yview = [0.4, 1.0]
        self.assertIsNone(ctrl._handle_wheel(SimpleNamespace(widget=entry, delta=-120), horizontal=False))
        self.assertEqual(ctrl._handle_wheel(SimpleNamespace(widget=combo, delta=-120), horizontal=False), "break")

        # Unscrollable canvas: normal returns None, Combobox returns "break"
        canvas._yview = [0.0, 1.0]
        self.assertIsNone(ctrl._handle_wheel(SimpleNamespace(widget=entry, delta=-120), horizontal=False))
        self.assertEqual(ctrl._handle_wheel(SimpleNamespace(widget=combo, delta=-120), horizontal=False), "break")

    def test_real_tk_scroll_entry_focus_closed_combobox_and_tooltip_hide(self) -> None:
        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable: {exc}")

        try:
            root.geometry("400x200+0+0")
            canvas = tk.Canvas(root, width=360, height=160)
            canvas.pack(side="left", fill="both", expand=True)
            content = ttk.Frame(canvas)
            win_id = canvas.create_window((0, 0), window=content, anchor="nw")

            entry = ttk.Entry(content)
            entry.insert(0, "keep-focus")
            entry.pack(fill="x", pady=4)

            combo_var = tk.StringVar(value="skip")
            combo = ttk.Combobox(
                content,
                textvariable=combo_var,
                state="readonly",
                values=("skip", "skip_any", "redownload"),
            )
            combo.pack(fill="x", pady=4)

            text = tk.Text(content, height=4)
            text.pack(fill="x", pady=4)

            for i in range(18):
                ttk.Label(content, text=f"Row {i}").pack(anchor="w", pady=2)

            canvas.update_idletasks()
            canvas.itemconfigure(win_id, width=350)
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.update()

            # Active HoverTooltip hides on scroll
            tip_widget = ttk.Label(content, text="Hover target")
            tip_widget.pack(anchor="w")
            tip = tooltips.HoverTooltip(tip_widget, lambda _e: "Tooltip text", delay_ms=40)
            tip._pending_text = "Tooltip text"
            tip._show("Tooltip text")
            self.assertIsNotNone(tip._window)

            ctrl = attach_subtree_mousewheel(canvas, content, on_scroll=HoverTooltip.hide_all)
            self.assertEqual(int(canvas.cget("yscrollincrement")), DEFAULT_SCROLL_STEP_PX)
            self.assertIn(ctrl.bindtag, combo.bindtags())
            self.assertLess(combo.bindtags().index(ctrl.bindtag), combo.bindtags().index("TCombobox"))

            entry.focus_set()
            root.update_idletasks()
            focus_before = root.focus_get()
            y_start = canvas.yview()[0]
            self.assertEqual(y_start, 0.0)

            # Wheel over Entry scrolls canvas without stealing/changing Entry focus and hides tooltip
            entry.event_generate("<MouseWheel>", delta=-120)
            root.update_idletasks()
            self.assertGreater(canvas.yview()[0], y_start)
            self.assertEqual(root.focus_get(), focus_before)
            self.assertIsNone(tip._window)

            # Wheel over closed Combobox scrolls canvas and does NOT mutate combo_var
            y_mid = canvas.yview()[0]
            combo.event_generate("<MouseWheel>", delta=-120)
            root.update_idletasks()
            self.assertGreater(canvas.yview()[0], y_mid)
            self.assertEqual(combo_var.get(), "skip")

            # Wheel over Text passes through (returns None / does not scroll outer canvas)
            y_before_text = canvas.yview()[0]
            text.event_generate("<MouseWheel>", delta=-120)
            root.update_idletasks()
            self.assertEqual(canvas.yview()[0], y_before_text)

            canvas.destroy()
            root.update_idletasks()
            self.assertEqual(root.bind_class(ctrl.bindtag, "<MouseWheel>"), "")
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass

    def test_gui_panel_switch_and_not_needs_scroll_reset_yview_to_top(self) -> None:
        # 1. _render_download_workspace resets canvas.yview_moveto(0.0) on panel_mode switch
        app = object.__new__(KyoukaAssetExplorerApp)
        app._last_right_panel_mode = "cdb"
        app.download_filter_canvas = Mock()
        app._download_right_panel = Mock()
        app._move_focus_from_unmapped_widget = Mock()
        app._schedule_download_panel_refresh = Mock()
        app._validate_filters_live = Mock()
        app._update_download_action_summary = Mock()

        app._active_capability_profile = Mock(return_value=resolve_preset_capability({"cdn": "a/"}))
        app._effective_filters = Mock(return_value=("", "", "", False, "a/"))
        app._effective_except_filter = Mock(return_value="")
        app._render_download_workspace()
        app.download_filter_canvas.yview_moveto.assert_called_once_with(0.0)

        # 2. _sync_right_filter_scroll resets yview_moveto(0.0) when not needs_scroll
        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable: {exc}")

        try:
            from src.cli import PRESETS
            from src.config import RuntimeSettings
            from src.gui import DELTA_PRESET

            app2 = object.__new__(KyoukaAssetExplorerApp)
            app2.root = root
            app2.settings = RuntimeSettings()
            app2._user_presets = []
            app2._preset_entries = [dict(DELTA_PRESET), *[{**p, "preset_type": "builtin"} for p in PRESETS]]
            app2._preset_status_by_index = {}
            app2._busy = False
            app2._last_preview = None
            app2._last_preview_key = None
            app2._exact_target_requires_all_content = False
            app2._metadata_download_queue = []
            app2.version_var = tk.StringVar(value="10071800")
            app2.stage_var = tk.StringVar(value="Ready.")
            app2.notebook = ttk.Notebook(root)
            app2.notebook.pack(fill="both", expand=True)
            KyoukaAssetExplorerApp._build_tab_download(app2)

            root.geometry("960x320")
            root.update()
            # Switch to CDB (tall panel), scroll down, then switch to Delta / taller height
            app2.preset_tree.selection_set("1")
            KyoukaAssetExplorerApp._on_preset_selected(app2)
            root.update()
            app2.download_filter_canvas.yview_moveto(0.5)
            self.assertGreater(app2.download_filter_canvas.yview()[0], 0.0)

            app2.preset_tree.selection_set("0")
            KyoukaAssetExplorerApp._on_preset_selected(app2)
            root.update()
            self.assertEqual(app2.download_filter_canvas.yview()[0], 0.0)

            # Also verify _sync_right_filter_scroll resets yview when not needs_scroll
            from unittest.mock import patch

            app2.download_filter_canvas.yview_moveto(0.4)
            with patch.object(app2.download_filter_canvas, "winfo_height", return_value=2000):
                app2._sync_right_filter_scroll_fn()
            self.assertEqual(app2.download_filter_canvas.yview()[0], 0.0)
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass

    def test_out_of_subtree_pointer_open_combobox_popdown_and_route_external_wheel(self) -> None:
        outside_tree = _FakeWidget("Treeview")
        popdown_listbox = _FakeWidget("Listbox")
        canvas = _FakeCanvas(yview_range=(0.2, 0.8))
        content = _FakeWidget("TFrame", master=canvas)
        entry = _FakeWidget("TEntry", master=content)
        combo = _FakeWidget("TCombobox", master=content)

        # Fake Tk interp on combo to simulate mapped vs unmapped Combobox popdown
        popdown_mapped = [0]

        class _FakeTk:
            def call(self, *args):
                if args[:1] == ("ttk::combobox::PopdownWindow",):
                    return ".popdown"
                if args[:2] == ("winfo", "ismapped"):
                    return popdown_mapped[0]
                return ""

        combo.tk = _FakeTk()

        pointed_widget = [outside_tree]
        canvas.winfo_containing = lambda _x, _y: pointed_widget[0]

        ctrl = SubtreeScrollController(canvas, content, platform_name="win32")

        # 1. Pointer over preset_tree while focus/event.widget is right-panel Entry -> MUST return None and not scroll
        before = list(canvas.y_scrolls)
        self.assertIsNone(
            ctrl._handle_wheel(
                SimpleNamespace(widget=entry, delta=-120, x_root=50, y_root=50),
                horizontal=False,
            )
        )
        self.assertEqual(canvas.y_scrolls, before)

        # 2. Pointer over external Combobox popdown Listbox while event.widget is right-panel Combobox -> MUST return None
        pointed_widget[0] = popdown_listbox
        self.assertIsNone(
            ctrl._handle_wheel(
                SimpleNamespace(widget=combo, delta=-120, x_root=120, y_root=120),
                horizontal=False,
            )
        )
        self.assertEqual(canvas.y_scrolls, before)

        # 3. Mapped Combobox popdown classifies as passthrough even when pointer is on the Combobox itself
        pointed_widget[0] = combo
        popdown_mapped[0] = 1
        self.assertEqual(ctrl._classify_target(combo), "passthrough")
        self.assertIsNone(
            ctrl._handle_wheel(
                SimpleNamespace(widget=combo, delta=-120, x_root=120, y_root=120),
                horizontal=False,
            )
        )
        self.assertEqual(canvas.y_scrolls, before)

        # Unmapped Combobox classifies as "combobox" and consumes wheel
        popdown_mapped[0] = 0
        self.assertEqual(ctrl._classify_target(combo), "combobox")
        self.assertEqual(
            ctrl._handle_wheel(
                SimpleNamespace(widget=combo, delta=-120, x_root=120, y_root=120),
                horizontal=False,
            ),
            "break",
        )
        self.assertEqual(len(canvas.y_scrolls), len(before) + 1)

        # 4. route_external_wheel forwards when pointer is inside right panel, ignores over preset_tree
        pointed_widget[0] = outside_tree
        before2 = list(canvas.y_scrolls)
        self.assertIsNone(
            ctrl.route_external_wheel(
                SimpleNamespace(widget=outside_tree, delta=-120, x_root=40, y_root=40),
                horizontal=False,
            )
        )
        self.assertEqual(canvas.y_scrolls, before2)

        pointed_widget[0] = entry
        self.assertEqual(
            ctrl.route_external_wheel(
                SimpleNamespace(widget=outside_tree, delta=-120, x_root=240, y_root=140),
                horizontal=False,
            ),
            "break",
        )
        self.assertEqual(len(canvas.y_scrolls), len(before2) + 1)
        self.assertEqual(
            ctrl.route_external_button_scroll(
                SimpleNamespace(widget=outside_tree, x_root=240, y_root=140),
                direction=1,
                horizontal=False,
            ),
            "break",
        )
        self.assertEqual(len(canvas.y_scrolls), len(before2) + 2)

    def test_real_tk_no_bind_all_independent_toplevel_treeview_and_kind_reset(self) -> None:
        from unittest.mock import patch

        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable: {exc}")

        try:
            # Zero bind_all("<MouseWheel>") registered globally
            self.assertEqual(root.bind_all("<MouseWheel>"), "")

            root.geometry("420x220+0+0")
            c1 = tk.Canvas(root, width=380, height=180)
            c1.pack(fill="both", expand=True)
            f1 = ttk.Frame(c1)
            w1 = c1.create_window((0, 0), window=f1, anchor="nw")
            tree = ttk.Treeview(f1, columns=("name",), show="headings", height=4)
            tree.heading("name", text="Name")
            for idx in range(20):
                tree.insert("", "end", values=(f"Item {idx}",))
            tree.pack(fill="x")
            for idx in range(18):
                ttk.Label(f1, text=f"Line {idx}").pack(anchor="w")

            c1.update_idletasks()
            c1.itemconfigure(w1, width=360)
            c1.configure(scrollregion=c1.bbox("all"))
            ctrl1 = attach_subtree_mousewheel(c1, f1)

            # Independent second Toplevel with its own Canvas & controller
            top2 = tk.Toplevel(root)
            top2.geometry("300x160+450+0")
            c2 = tk.Canvas(top2, width=260, height=120)
            c2.pack(fill="both", expand=True)
            f2 = ttk.Frame(c2)
            w2 = c2.create_window((0, 0), window=f2, anchor="nw")
            lbl2 = ttk.Label(f2, text="Top2 target")
            lbl2.pack(anchor="w")
            for idx in range(14):
                ttk.Label(f2, text=f"Top2 row {idx}").pack(anchor="w")
            c2.update_idletasks()
            c2.itemconfigure(w2, width=240)
            c2.configure(scrollregion=c2.bbox("all"))
            ctrl2 = attach_subtree_mousewheel(c2, f2)
            self.assertNotEqual(ctrl1.bindtag, ctrl2.bindtag)
            self.assertEqual(root.bind_all("<MouseWheel>"), "")

            # Button-4/5 on Treeview passes through without scrolling c1
            y1_before = c1.yview()[0]
            tree.event_generate("<Button-5>")
            root.update_idletasks()
            self.assertEqual(c1.yview()[0], y1_before)

            # Button-5 on c1 content scrolls c1, NOT c2
            y2_before = c2.yview()[0]
            f1.event_generate("<Button-5>")
            root.update_idletasks()
            self.assertGreater(c1.yview()[0], y1_before)
            self.assertEqual(c2.yview()[0], y2_before)

            # Wheel over second Toplevel scrolls c2 without hijacking c1
            y1_mid = c1.yview()[0]
            lbl2.event_generate("<MouseWheel>", delta=-120)
            root.update_idletasks()
            self.assertGreater(c2.yview()[0], y2_before)
            self.assertEqual(c1.yview()[0], y1_mid)

            # Out-of-subtree pointer in top2 while event.widget is inside c1 must NOT scroll c1
            with patch.object(c1, "winfo_containing", return_value=lbl2):
                res = ctrl1._handle_wheel(
                    SimpleNamespace(widget=f1, delta=-120, x_root=500, y_root=50),
                    horizontal=False,
                )
            self.assertIsNone(res)
            self.assertEqual(c1.yview()[0], y1_mid)

            # active.kind change (ASSET_BUNDLE -> SOUND, both panel_mode=="standard") resets yview
            app = object.__new__(KyoukaAssetExplorerApp)
            app._last_right_panel_mode = "standard"
            app._last_right_panel_kind = resolve_preset_capability({"cdn": "a/"}).kind
            app.download_filter_canvas = Mock()
            app._download_right_panel = Mock()
            app._move_focus_from_unmapped_widget = Mock()
            app._schedule_download_panel_refresh = Mock()
            app._validate_filters_live = Mock()
            app._update_download_action_summary = Mock()

            app._active_capability_profile = Mock(return_value=resolve_preset_capability({"cdn": "v/"}))
            app._effective_filters = Mock(return_value=("", "", "", False, "v/"))
            app._effective_except_filter = Mock(return_value="")
            app._render_download_workspace()
            app.download_filter_canvas.yview_moveto.assert_called_once_with(0.0)
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass


if __name__ == "__main__":
    unittest.main()
