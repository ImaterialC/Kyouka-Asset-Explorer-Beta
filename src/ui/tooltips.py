"""Delayed hover popups with shared cancellation across widgets."""
from __future__ import annotations

import tkinter as tk
import weakref
from typing import Any, Callable

from .palette import COLORS, DANGER_TOOLTIP_COLORS, is_danger_tooltip


class HoverTooltip:
    """Small delayed tooltip helper used for dense tables and preset descriptions."""

    _active_tooltips: "weakref.WeakSet[HoverTooltip]" = weakref.WeakSet()

    @classmethod
    def hide_all(cls) -> None:
        """Hide any currently visible or pending HoverTooltip popups."""
        for tip in list(cls._active_tooltips):
            try:
                tip._hide()
            except Exception:
                pass

    def __init__(
        self,
        widget: tk.Widget,
        text_provider: Callable[[Any], str],
        *,
        delay_ms: int = 90,
        danger: bool = False,
    ) -> None:
        self.danger = danger
        self.widget = widget
        self.text_provider = text_provider
        setattr(widget, "_kyouka_tooltip_attached", True)
        setattr(widget, "_kyouka_tooltip_instance", self)
        self.delay_ms = max(40, int(delay_ms))
        self._after_id: str | None = None
        self._pending_text = ""
        self._window: tk.Toplevel | None = None
        self._visible_text = ""
        widget.bind("<Motion>", self._on_motion, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def _on_motion(self, event: Any) -> None:
        try:
            content = str(self.text_provider(event) or "").strip()
        except Exception:
            content = ""
        if not content:
            self._hide()
            return
        if content == self._visible_text and self._window is not None:
            return
        if content == self._pending_text and self._after_id is not None:
            return
        self._hide()
        self._pending_text = content
        HoverTooltip._active_tooltips.add(self)
        try:
            self._after_id = self.widget.after(
                self.delay_ms, lambda value=content: self._show(value)
            )
        except tk.TclError:
            self._after_id = None
            HoverTooltip._active_tooltips.discard(self)

    def _show(self, content: str) -> None:
        self._after_id = None
        if not content or content != self._pending_text:
            return
        try:
            if not self.widget.winfo_exists():
                return
            top = self.widget.winfo_toplevel()
            try:
                top_width = max(1, int(top.winfo_width()))
                top_height = max(1, int(top.winfo_height()))
            except (tk.TclError, AttributeError, TypeError, ValueError):
                top_width = int(self.widget.winfo_screenwidth())
                top_height = int(self.widget.winfo_screenheight())
            wraplength = max(180, min(440, top_width - 24))

            popup = tk.Toplevel(self.widget)
            popup.wm_overrideredirect(True)
            popup.attributes("-topmost", True)
            danger = is_danger_tooltip(content, danger=self.danger)
            bg, fg, border = (DANGER_TOOLTIP_COLORS if danger else
                              (COLORS["surface"], COLORS["text"], COLORS["border"]))
            if danger:
                content = "⚠️ " + content.lstrip(" ⚠️\n\t")
            popup.configure(bg=border)
            label = tk.Label(
                popup,
                text=content,
                justify="left",
                anchor="w",
                wraplength=wraplength,
                bg=bg,
                fg=fg,
                padx=10,
                pady=8,
                relief="flat",
                bd=0,
                font=("Segoe UI", 9),
            )
            label.grid(row=0, column=0, padx=1, pady=1)
            popup.update_idletasks()

            # Keep the popup inside its containing app/dialog window. Flip
            # left/up when the pointer is near an edge, then clamp as a fallback.
            window_left = int(top.winfo_rootx())
            window_top = int(top.winfo_rooty())
            window_right = window_left + top_width
            window_bottom = window_top + top_height
            popup_width = int(popup.winfo_width())
            popup_height = int(popup.winfo_height())
            pointer_x = int(self.widget.winfo_pointerx())
            pointer_y = int(self.widget.winfo_pointery())

            min_x = window_left + 8
            max_x = window_right - popup_width - 8
            min_y = window_top + 8
            max_y = window_bottom - popup_height - 8
            try:
                screen_left = int(top.winfo_vrootx())
                screen_top = int(top.winfo_vrooty())
                screen_right = screen_left + int(top.winfo_vrootwidth())
                screen_bottom = screen_top + int(top.winfo_vrootheight())
                min_x = max(min_x, screen_left + 8)
                max_x = min(max_x, screen_right - popup_width - 8)
                min_y = max(min_y, screen_top + 8)
                max_y = min(max_y, screen_bottom - popup_height - 8)
            except (tk.TclError, AttributeError, TypeError, ValueError):
                pass
            if max_x < min_x:
                max_x = min_x
            if max_y < min_y:
                max_y = min_y

            x = pointer_x + 14
            if x > max_x:
                x = pointer_x - popup_width - 14
            y = pointer_y + 18
            if y > max_y:
                y = pointer_y - popup_height - 18
            x = min(max(x, min_x), max_x)
            y = min(max(y, min_y), max_y)
            popup.geometry(f"+{x}+{y}")
            self._window = popup
            self._visible_text = self._pending_text
            HoverTooltip._active_tooltips.add(self)
        except tk.TclError:
            self._window = None
            self._visible_text = ""

    def _hide(self, _event: Any = None) -> None:
        HoverTooltip._active_tooltips.discard(self)
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        self._pending_text = ""
        self._visible_text = ""
        if self._window is not None:
            try:
                self._window.destroy()
            except tk.TclError:
                pass
            self._window = None
