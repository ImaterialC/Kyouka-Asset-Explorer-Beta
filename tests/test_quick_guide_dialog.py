"""Regression tests for the F1 / Help -> Quick Guide dialog construction, scroll, and presets."""
from __future__ import annotations

import re
import tkinter as tk
import unittest
from collections import Counter
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.cli import PRESETS
from src.gui import DELTA_PRESET, QUICK_GUIDE_SECTIONS, KyoukaAssetExplorerApp

EXPECTED_SECTION_HEADINGS = (
    "Find One Character or Event (Explorer Tab)",
    "What's New After a Game Patch (Delta Update)",
    "Master Data (CDB) & Master DB Search",
    "Bulk Translation & UI Assets (Download Presets)",
    "Bulk CG Illustrations, Backgrounds & Spine Rigs",
    "Bulk Audio & Video Cutscenes (v/ b/ s/ m/)",
    "Custom Filters, Saved Recipes & Glossary Search Aliases",
    "Other Workspaces, Settings & Shortcuts",
)


class _FakeWidget:
    def __init__(self, master=None, **kwargs) -> None:
        self.master = master
        self._children: list[_FakeWidget] = []
        if master is not None and hasattr(master, "_children"):
            master._children.append(self)
        self.init_kwargs = dict(kwargs)
        self.pack_calls: list[dict] = []
        self.grid_calls: list[dict] = []
        self.bindings: dict[str, object] = {}
        self.configured: list[dict] = []
        self._bindtags: tuple[str, ...] = ("FakeWidget",)

    def winfo_children(self) -> list:
        return list(self._children)

    def bindtags(self, tags=None):
        if tags is None:
            return self._bindtags
        self._bindtags = tuple(tags)
        return self._bindtags

    def pack(self, **kwargs) -> None:
        self.pack_calls.append(dict(kwargs))

    def grid(self, **kwargs) -> None:
        self.grid_calls.append(dict(kwargs))

    def bind(self, sequence: str, func=None, add=None) -> None:
        self.bindings[sequence] = func

    def set(self, _first: str, _last: str) -> None:
        pass

    def configure(self, **kwargs) -> None:
        self.configured.append(dict(kwargs))

    def columnconfigure(self, *_args, **_kwargs) -> None:
        pass

    def rowconfigure(self, *_args, **_kwargs) -> None:
        pass


class _FakeToplevel(_FakeWidget):
    def __init__(self, master=None, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.title_value = ""
        self.geometries: list[str] = []
        self.destroyed = False
        self.idle_callbacks: list[object] = []
        self.class_bindings: dict[tuple[str, str], object] = {}

    def bind_class(self, tag: str, sequence: str, func=None, add=None) -> None:
        self.class_bindings[(tag, sequence)] = func

    def unbind_class(self, tag: str, sequence: str) -> None:
        self.class_bindings.pop((tag, sequence), None)

    def after_idle(self, func, *args) -> None:
        self.idle_callbacks.append((func, args))

    def title(self, value: str) -> None:
        self.title_value = value

    def geometry(self, value: str) -> None:
        self.geometries.append(value)

    def minsize(self, _w: int, _h: int) -> None:
        pass

    def transient(self, _master) -> None:
        pass

    def update_idletasks(self) -> None:
        pass

    def winfo_width(self) -> int:
        return 740

    def winfo_height(self) -> int:
        return 620

    def destroy(self) -> None:
        self.destroyed = True
        destroy_handler = self.bindings.get("<Destroy>")
        if callable(destroy_handler):
            destroy_handler(SimpleNamespace(widget=self))


class _FakeCanvas(_FakeWidget):
    def __init__(self, master=None, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.scroll_calls: list[tuple] = []

    def create_window(self, _coords, **_kwargs) -> int:
        return 1

    def itemconfigure(self, _item_id: int, **_kwargs) -> None:
        pass

    def bbox(self, _tag: str):
        return (0, 0, 700, 900)

    def yview(self, *_args) -> None:
        pass

    def yview_scroll(self, *args) -> None:
        self.scroll_calls.append(args)


class _FakeClassicLabel(_FakeWidget):
    """Enforces classic tk.Label's scalar screen-distance contract for padx/pady."""

    def __init__(self, master=None, **kwargs) -> None:
        for opt in ("padx", "pady"):
            if opt in kwargs and isinstance(kwargs[opt], (tuple, list)):
                joined = " ".join(str(v) for v in kwargs[opt])
                raise tk.TclError(f'bad screen distance "{joined}"')
        super().__init__(master, **kwargs)


class QuickGuideDialogRegressionTests(unittest.TestCase):
    def test_show_help_constructs_all_sections_and_close_button_with_scalar_label_padding(
        self,
    ) -> None:
        created_windows: list[_FakeToplevel] = []
        created_tk_labels: list[_FakeClassicLabel] = []
        created_ttk_buttons: list[_FakeWidget] = []
        created_ttk_frames: list[_FakeWidget] = []

        def make_toplevel(master=None, **kwargs):
            win = _FakeToplevel(master, **kwargs)
            created_windows.append(win)
            return win

        def make_tk_label(master=None, **kwargs):
            label = _FakeClassicLabel(master, **kwargs)
            created_tk_labels.append(label)
            return label

        def make_ttk_button(master=None, **kwargs):
            btn = _FakeWidget(master, **kwargs)
            created_ttk_buttons.append(btn)
            return btn

        def make_ttk_frame(master=None, **kwargs):
            frame = _FakeWidget(master, **kwargs)
            created_ttk_frames.append(frame)
            return frame

        root = Mock()
        root.winfo_rootx.return_value = 100
        root.winfo_rooty.return_value = 80
        root.winfo_width.return_value = 1180
        root.winfo_height.return_value = 820

        app = object.__new__(KyoukaAssetExplorerApp)
        app.root = root
        app._install_control_tooltips = Mock()

        with (
            patch("src.gui.tk.Toplevel", side_effect=make_toplevel),
            patch("src.gui.tk.Frame", side_effect=lambda master=None, **kw: _FakeWidget(master, **kw)),
            patch("src.gui.tk.Canvas", side_effect=lambda master=None, **kw: _FakeCanvas(master, **kw)),
            patch("src.gui.tk.Label", side_effect=make_tk_label),
            patch("src.gui.ttk.Frame", side_effect=make_ttk_frame),
            patch("src.gui.ttk.Label", side_effect=lambda master=None, **kw: _FakeWidget(master, **kw)),
            patch("src.gui.ttk.Scrollbar", side_effect=lambda master=None, **kw: _FakeWidget(master, **kw)),
            patch("src.gui.ttk.Button", side_effect=make_ttk_button),
        ):
            KyoukaAssetExplorerApp._show_help(app)

        # 1. Dialog completed construction through centering and <Escape> binding.
        self.assertEqual(len(created_windows), 1)
        win = created_windows[0]
        self.assertEqual(win.title_value, "Kyouka Asset Explorer Beta — Quick Guide")
        self.assertIn("<Escape>", win.bindings)
        self.assertGreaterEqual(len(win.geometries), 2)
        self.assertTrue(win.geometries[-1].startswith("+"))

        # 2. All eight preset-first sections (8 headings + 8 bodies) were constructed without tuple widget pady.
        self.assertEqual(len(created_tk_labels), 16)
        title_labels = created_tk_labels[0::2]
        body_labels = created_tk_labels[1::2]
        self.assertEqual(
            tuple(lbl.init_kwargs["text"] for lbl in title_labels),
            EXPECTED_SECTION_HEADINGS,
        )
        for lbl in created_tk_labels:
            self.assertNotIsInstance(lbl.init_kwargs.get("pady"), (tuple, list))
        for body in body_labels:
            self.assertTrue(body.init_kwargs["text"].strip())
            self.assertEqual(body.init_kwargs.get("pady"), 0)
            self.assertEqual(len(body.pack_calls), 1)
            self.assertEqual(body.pack_calls[0].get("pady"), (0, 8))

        # 2b. Dialog-scoped bindtag scroll & <Destroy> cleanup (no bind_all leak).
        expected_tag = f"kyouka_quick_guide_{id(win)}"
        self.assertIn((expected_tag, "<MouseWheel>"), win.class_bindings)
        self.assertIn((expected_tag, "<Button-4>"), win.class_bindings)
        self.assertIn((expected_tag, "<Button-5>"), win.class_bindings)
        self.assertIn(expected_tag, win.bindtags())
        self.assertIn(expected_tag, title_labels[0].bindtags())
        self.assertIn(expected_tag, body_labels[0].bindtags())
        win.class_bindings[(expected_tag, "<MouseWheel>")](SimpleNamespace(delta=-120))
        win.class_bindings[(expected_tag, "<Button-4>")](SimpleNamespace())
        win.class_bindings[(expected_tag, "<Button-5>")](SimpleNamespace())

        # 3. Footer frame and Close button were constructed and wired to win.destroy.
        footer_frames = [
            frame for frame in created_ttk_frames
            if any(call.get("row") == 2 for call in frame.grid_calls)
        ]
        self.assertEqual(len(footer_frames), 1)
        close_buttons = [
            btn for btn in created_ttk_buttons if btn.init_kwargs.get("text") == "Close"
        ]
        self.assertEqual(len(close_buttons), 1)
        close_callback = close_buttons[0].init_kwargs.get("command")
        self.assertTrue(callable(close_callback))
        self.assertEqual(len(close_buttons[0].pack_calls), 1)
        close_callback()
        self.assertTrue(win.destroyed)
        self.assertNotIn((expected_tag, "<MouseWheel>"), win.class_bindings)
        self.assertNotIn((expected_tag, "<Button-4>"), win.class_bindings)
        self.assertNotIn((expected_tag, "<Button-5>"), win.class_bindings)

    def test_quick_guide_preset_references_match_presets_and_delta_exactly(self) -> None:
        all_body_text = "\n".join(body for _heading, body in QUICK_GUIDE_SECTIONS)
        referenced = re.findall(r"`([^`]+)`", all_body_text)
        self.assertTrue(referenced)
        expected_labels = {DELTA_PRESET["label"], *(preset["label"] for preset in PRESETS)}
        self.assertEqual(set(referenced), expected_labels)
        expected_counts = {label: 1 for label in expected_labels}
        self.assertEqual(Counter(referenced), Counter(expected_counts))

        # Task-first coverage: Stage 1 Explorer chips/aliases first and Glossary Search Aliases documented
        first_heading, first_body = QUICK_GUIDE_SECTIONS[0]
        self.assertIn("Explorer", first_heading)
        for phrase in ("Browse in Explorer", "Download Queue", "Preview Queue", "Return to Explorer"):
            self.assertIn(phrase, QUICK_GUIDE_SECTIONS[0][1])
        self.assertIn("Advanced Filters", QUICK_GUIDE_SECTIONS[6][1])
        for token in ("UB / Char", "Bond Story", "CG / Still", "Event", "Alias Inspector", "Send to Download"):
            self.assertIn(token, first_body)
        self.assertIn("Glossary -> Search Aliases", all_body_text)
        self.assertIn("ID Decoder", all_body_text)
        self.assertIn("ordinary built-in preset", all_body_text)
        self.assertIn("^vo_.*1036", all_body_text)
        self.assertIn("3*/6*", all_body_text)
        self.assertNotIn("★", all_body_text)
        for reachable in ("storydata_spine_", "bg_still_unit_", "room2_assetmanifest"):
            self.assertIn(reachable, all_body_text)

    def test_show_help_constructs_real_tk_dialog_when_display_available(self) -> None:
        try:
            root = tk.Tk()
            try:
                root.attributes("-alpha", 0.0)
            except tk.TclError:
                pass
            root.geometry("200x200+0+0")
        except tk.TclError as exc:
            self.skipTest(f"Real Tk display unavailable in this environment: {exc}")

        try:
            app = object.__new__(KyoukaAssetExplorerApp)
            app.root = root
            app._install_control_tooltips = Mock()
            KyoukaAssetExplorerApp._setup_style(app)

            before = set(root.winfo_children())
            KyoukaAssetExplorerApp._show_help(app)
            root.update_idletasks()
            after = [w for w in root.winfo_children() if w not in before]
            self.assertEqual(len(after), 1)
            win = after[0]
            try:
                win.attributes("-alpha", 0.0)
            except tk.TclError:
                pass

            descendants: list[tk.Misc] = []
            stack = list(win.winfo_children())
            while stack:
                widget = stack.pop()
                descendants.append(widget)
                stack.extend(widget.winfo_children())

            tk_labels = [w for w in descendants if isinstance(w, tk.Label)]
            self.assertEqual(len(tk_labels), 16)
            label_texts = {str(w.cget("text")) for w in tk_labels}
            for heading in EXPECTED_SECTION_HEADINGS:
                self.assertIn(heading, label_texts)

            canvases = [w for w in descendants if isinstance(w, tk.Canvas)]
            self.assertEqual(len(canvases), 1)
            canvas = canvases[0]
            # Allow shrinking below default minsize so canvas height < content height, then test scroll.
            win.minsize(320, 120)
            win.geometry("560x260+0+0")
            win.update()
            scrollregion = str(canvas.cget("scrollregion") or "")
            self.assertTrue(scrollregion)

            guide_tag = f"kyouka_quick_guide_{id(win)}"
            self.assertIn(guide_tag, tk_labels[0].bindtags())
            self.assertIn(guide_tag, canvas.bindtags())
            # No persistent bind_all handler installed.
            self.assertEqual(root.bind_all("<MouseWheel>"), "")

            y_start = canvas.yview()[0]
            # Simulate mousewheel scrolling while pointer is over a child Label (and Linux Button-5/4).
            tk_labels[0].event_generate("<MouseWheel>", delta=-120)
            win.update_idletasks()
            y_after_wheel = canvas.yview()[0]
            self.assertGreater(y_after_wheel, y_start)

            tk_labels[0].event_generate("<Button-5>")
            win.update_idletasks()
            y_after_btn5 = canvas.yview()[0]
            self.assertGreater(y_after_btn5, y_after_wheel)

            tk_labels[0].event_generate("<Button-4>")
            win.update_idletasks()
            y_after_btn4 = canvas.yview()[0]
            self.assertLess(y_after_btn4, y_after_btn5)

            close_buttons = [
                w for w in descendants
                if w.winfo_class() == "TButton" and str(w.cget("text")) == "Close"
            ]
            self.assertEqual(len(close_buttons), 1)
            win.destroy()
            root.update_idletasks()
            self.assertEqual(root.bind_class(guide_tag, "<MouseWheel>"), "")
            self.assertEqual(root.bind_class(guide_tag, "<Button-4>"), "")
            self.assertEqual(root.bind_class(guide_tag, "<Button-5>"), "")
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
