"""Regression tests for the F1 / Help -> Quick Guide dialog construction (H-01)."""
from __future__ import annotations

import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from src.gui import KyoukaAssetExplorerApp

EXPECTED_SECTION_HEADINGS = (
    "I want Story / Dialogue data",
    "I want Story / Bond CG",
    "I want Character 3★ / 6★ artwork",
    "I want new / changed content",
    "I want to inspect or download a manifest",
    "Other tools",
    "Need more detail?",
)


class _FakeWidget:
    def __init__(self, master=None, **kwargs) -> None:
        self.master = master
        self.init_kwargs = dict(kwargs)
        self.pack_calls: list[dict] = []
        self.grid_calls: list[dict] = []
        self.bindings: dict[str, object] = {}
        self.configured: list[dict] = []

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


class _FakeCanvas(_FakeWidget):
    def create_window(self, _coords, **_kwargs) -> int:
        return 1

    def itemconfigure(self, _item_id: int, **_kwargs) -> None:
        pass

    def bbox(self, _tag: str):
        return (0, 0, 700, 900)

    def yview(self, *_args) -> None:
        pass

    def yview_scroll(self, *_args) -> None:
        pass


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

        # 2. All seven sections (7 headings + 7 bodies) were constructed without tuple widget pady.
        self.assertEqual(len(created_tk_labels), 14)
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

    def test_show_help_constructs_real_tk_dialog_when_display_available(self) -> None:
        try:
            root = tk.Tk()
            root.withdraw()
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

            descendants: list[tk.Misc] = []
            stack = list(win.winfo_children())
            while stack:
                widget = stack.pop()
                descendants.append(widget)
                stack.extend(widget.winfo_children())

            tk_labels = [w for w in descendants if isinstance(w, tk.Label)]
            self.assertEqual(len(tk_labels), 14)
            label_texts = {str(w.cget("text")) for w in tk_labels}
            for heading in EXPECTED_SECTION_HEADINGS:
                self.assertIn(heading, label_texts)

            close_buttons = [
                w for w in descendants
                if w.winfo_class() == "TButton" and str(w.cget("text")) == "Close"
            ]
            self.assertEqual(len(close_buttons), 1)
            win.destroy()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
