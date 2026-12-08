"""Reusable Tk 8.6 subtree-scoped mousewheel scroll controller.

This module must never import ``src/gui.py``. It attaches a single unique local
bindtag to a scrollable canvas, its content container, and all descendants,
inserting the tag right before each widget's class bindtag so closed
``ttk.Combobox`` controls never mutate on stray wheel ticks while native
scrollable widgets (``Treeview``, ``Text``, ``Listbox``, ``Spinbox``,
``Scale``, ``Scrollbar``) pass through untouched.
"""
from __future__ import annotations

import itertools
import sys
import time
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable
import weakref

DEFAULT_SCROLL_STEP_PX = 24
DEFAULT_UNITS_PER_NOTCH = 3.0
DEFAULT_IDLE_RESET_SECONDS = 0.25

_BINDTAG_COUNTER = itertools.count(1)

_PASSTHROUGH_CLASSES: frozenset[str] = frozenset(
    {
        "Treeview",
        "Text",
        "Listbox",
        "Spinbox",
        "TSpinbox",
        "Scale",
        "TScale",
        "Scrollbar",
        "TScrollbar",
    }
)
_PASSTHROUGH_TYPES: tuple[type[Any], ...] = (
    ttk.Treeview,
    tk.Text,
    tk.Listbox,
    tk.Spinbox,
    ttk.Spinbox,
    ttk.Scale,
    tk.Scale,
    ttk.Scrollbar,
    tk.Scrollbar,
)
_COMBOBOX_CLASSES: frozenset[str] = frozenset({"TCombobox", "Combobox"})
_SCROLL_SEQUENCES: tuple[str, ...] = (
    "<MouseWheel>",
    "<Shift-MouseWheel>",
    "<Button-4>",
    "<Button-5>",
    "<Shift-Button-4>",
    "<Shift-Button-5>",
)


def _safe_winfo_class(widget: Any) -> str:
    try:
        return str(widget.winfo_class() or "")
    except (tk.TclError, AttributeError):
        return ""


def _safe_bindtags(widget: Any) -> tuple[str, ...]:
    try:
        return tuple(widget.bindtags())
    except (tk.TclError, AttributeError):
        return ()


def _is_valid_screen_coord(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0


def _is_combobox_popdown_mapped(combobox: Any) -> bool:
    try:
        tk_interp = getattr(combobox, "tk", None)
        if tk_interp is None:
            return False
        popdown = tk_interp.call("ttk::combobox::PopdownWindow", str(combobox))
        if not popdown:
            return False
        return bool(int(tk_interp.call("winfo", "ismapped", popdown)))
    except (tk.TclError, AttributeError, TypeError, ValueError):
        return False


class SubtreeScrollController:
    """Manage subtree-scoped mousewheel scrolling for a Canvas + content frame."""

    def __init__(
        self,
        canvas: Any,
        content: Any,
        *,
        scroll_step_px: int = DEFAULT_SCROLL_STEP_PX,
        units_per_notch: float = DEFAULT_UNITS_PER_NOTCH,
        idle_reset_seconds: float = DEFAULT_IDLE_RESET_SECONDS,
        on_scroll: Callable[[], None] | None = None,
        platform_name: str | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        previous = getattr(canvas, "_kyouka_scroll_controller", None)
        if previous is not None and previous is not self and hasattr(previous, "cleanup"):
            try:
                previous.cleanup()
            except Exception:
                pass

        self.canvas = canvas
        self.content = content
        self.scroll_step_px = max(1, int(scroll_step_px))
        self.units_per_notch = max(0.25, float(units_per_notch))
        self.idle_reset_seconds = max(0.05, float(idle_reset_seconds))
        self.on_scroll = on_scroll
        self._platform = platform_name if platform_name is not None else sys.platform
        self._clock = clock if clock is not None else time.monotonic

        self.bindtag = f"kyouka_scroll_{id(canvas)}_{next(_BINDTAG_COUNTER)}"
        self._accum_y = 0.0
        self._accum_x = 0.0
        self._last_wheel_y = 0.0
        self._last_wheel_x = 0.0
        self._cleaned_up = False
        self._tracked_weak: weakref.WeakSet[Any] = weakref.WeakSet()
        self._tracked_strong: list[Any] = []

        try:
            setattr(canvas, "_kyouka_scroll_controller", self)
        except AttributeError:
            pass

        self._configure_canvas()
        self._bind_class_handlers()
        self.tag_subtree()
        self._bind_destroy_cleanup()

    def _configure_canvas(self) -> None:
        try:
            self.canvas.configure(
                yscrollincrement=self.scroll_step_px,
                xscrollincrement=self.scroll_step_px,
            )
        except (tk.TclError, AttributeError):
            pass

    def _bind_class_handlers(self) -> None:
        host = self.canvas if hasattr(self.canvas, "bind_class") else self.content
        if not hasattr(host, "bind_class"):
            return
        host.bind_class(
            self.bindtag,
            "<MouseWheel>",
            lambda event: self._handle_wheel(event, horizontal=False),
            add="+",
        )
        host.bind_class(
            self.bindtag,
            "<Shift-MouseWheel>",
            lambda event: self._handle_wheel(event, horizontal=True),
            add="+",
        )
        host.bind_class(
            self.bindtag,
            "<Button-4>",
            lambda event: self._handle_button_scroll(event, direction=-1, horizontal=False),
            add="+",
        )
        host.bind_class(
            self.bindtag,
            "<Button-5>",
            lambda event: self._handle_button_scroll(event, direction=1, horizontal=False),
            add="+",
        )
        host.bind_class(
            self.bindtag,
            "<Shift-Button-4>",
            lambda event: self._handle_button_scroll(event, direction=-1, horizontal=True),
            add="+",
        )
        host.bind_class(
            self.bindtag,
            "<Shift-Button-5>",
            lambda event: self._handle_button_scroll(event, direction=1, horizontal=True),
            add="+",
        )

    def _bind_destroy_cleanup(self) -> None:
        if hasattr(self.canvas, "bind"):
            try:
                self.canvas.bind("<Destroy>", self._on_destroy, add="+")
            except (tk.TclError, AttributeError):
                pass
        if self.content is not self.canvas and hasattr(self.content, "bind"):
            try:
                self.content.bind("<Destroy>", self._on_destroy, add="+")
            except (tk.TclError, AttributeError):
                pass

    def _on_destroy(self, event: Any = None) -> None:
        widget = getattr(event, "widget", None)
        if widget is not None and widget is not self.canvas and widget is not self.content:
            return
        self.cleanup()

    def _remember_widget(self, widget: Any) -> None:
        try:
            self._tracked_weak.add(widget)
        except TypeError:
            if widget not in self._tracked_strong:
                self._tracked_strong.append(widget)

    def tag_widget(self, widget: Any) -> bool:
        """Insert ``self.bindtag`` before ``widget``'s class bindtag if absent."""
        if self._cleaned_up or widget is None or not hasattr(widget, "bindtags"):
            return False
        current = _safe_bindtags(widget)
        if self.bindtag in current:
            return False
        cls_name = _safe_winfo_class(widget)
        if cls_name and cls_name in current:
            idx = current.index(cls_name)
            new_tags = (*current[:idx], self.bindtag, *current[idx:])
        else:
            new_tags = (self.bindtag, *current)
        try:
            widget.bindtags(new_tags)
        except (tk.TclError, AttributeError):
            return False
        self._remember_widget(widget)
        return True

    def tag_subtree(self, root_widget: Any | None = None) -> int:
        """Tag ``canvas``, ``content``, and all descendants (or a dynamic subtree)."""
        if self._cleaned_up:
            return 0
        seeds = (
            [self.canvas, self.content]
            if root_widget is None
            else [root_widget]
        )
        seen: set[int] = set()
        stack: list[Any] = []
        for seed in seeds:
            if seed is not None and id(seed) not in seen:
                seen.add(id(seed))
                stack.append(seed)

        tagged = 0
        while stack:
            item = stack.pop()
            if self.tag_widget(item):
                tagged += 1
            if hasattr(item, "winfo_children"):
                try:
                    children = item.winfo_children()
                except (tk.TclError, AttributeError):
                    children = ()
                for child in children:
                    if child is not None and id(child) not in seen:
                        seen.add(id(child))
                        stack.append(child)
        return tagged

    def cleanup(self) -> None:
        """Unbind the subtree class tag and detach bindtags cleanly (idempotent)."""
        if self._cleaned_up:
            return
        self._cleaned_up = True
        host = self.canvas if hasattr(self.canvas, "unbind_class") else self.content
        if hasattr(host, "unbind_class"):
            for seq in _SCROLL_SEQUENCES:
                try:
                    host.unbind_class(self.bindtag, seq)
                except (tk.TclError, AttributeError):
                    pass

        for widget in [*list(self._tracked_weak), *self._tracked_strong]:
            try:
                if hasattr(widget, "winfo_exists") and not widget.winfo_exists():
                    continue
                current = _safe_bindtags(widget)
                if self.bindtag in current:
                    widget.bindtags(tuple(t for t in current if t != self.bindtag))
            except (tk.TclError, AttributeError):
                continue
        self._tracked_weak.clear()
        self._tracked_strong.clear()
        if getattr(self.canvas, "_kyouka_scroll_controller", None) is self:
            try:
                setattr(self.canvas, "_kyouka_scroll_controller", None)
            except AttributeError:
                pass

    def _is_in_subtree(self, widget: Any) -> bool:
        cur = widget
        visited: set[int] = set()
        while cur is not None and id(cur) not in visited:
            visited.add(id(cur))
            if cur is self.canvas or cur is self.content:
                return True
            cur = getattr(cur, "master", None)
        return False

    def _pointer_widget_in_subtree(self, event: Any) -> Any:
        x_root = getattr(event, "x_root", None)
        y_root = getattr(event, "y_root", None)
        if not (
            hasattr(self.canvas, "winfo_containing")
            and _is_valid_screen_coord(x_root)
            and _is_valid_screen_coord(y_root)
        ):
            return None
        try:
            pointed = self.canvas.winfo_containing(int(x_root), int(y_root))
        except (tk.TclError, AttributeError, TypeError, ValueError):
            return None
        if pointed is not None and self._is_in_subtree(pointed):
            return pointed
        return None

    def _resolve_target_widget(self, event: Any) -> Any:
        event_widget = getattr(event, "widget", None)
        x_root = getattr(event, "x_root", None)
        y_root = getattr(event, "y_root", None)
        if (
            hasattr(self.canvas, "winfo_containing")
            and _is_valid_screen_coord(x_root)
            and _is_valid_screen_coord(y_root)
        ):
            return self._pointer_widget_in_subtree(event)
        if event_widget is not None and self._is_in_subtree(event_widget):
            return event_widget
        return None

    def _classify_target(self, target: Any) -> str:
        """Return ``'passthrough'``, ``'combobox'``, or ``'scroll'``."""
        cur = target
        visited: set[int] = set()
        while cur is not None and id(cur) not in visited:
            visited.add(id(cur))
            if isinstance(cur, _PASSTHROUGH_TYPES) or _safe_winfo_class(cur) in _PASSTHROUGH_CLASSES:
                return "passthrough"
            if isinstance(cur, ttk.Combobox) or _safe_winfo_class(cur) in _COMBOBOX_CLASSES:
                if _is_combobox_popdown_mapped(cur):
                    return "passthrough"
                return "combobox"
            if cur is self.content or cur is self.canvas:
                break
            cur = getattr(cur, "master", None)
        return "scroll"

    def _accumulate_units(self, raw_units: float, *, horizontal: bool) -> int:
        if raw_units == 0.0:
            return 0
        now = float(self._clock())
        if horizontal:
            last_time = self._last_wheel_x
            accum = self._accum_x
        else:
            last_time = self._last_wheel_y
            accum = self._accum_y

        if last_time > 0.0 and (now - last_time) > self.idle_reset_seconds:
            accum = 0.0
        if accum != 0.0 and (raw_units > 0.0) != (accum > 0.0):
            accum = 0.0

        accum += raw_units
        steps = int(accum)
        accum -= steps

        if horizontal:
            self._last_wheel_x = now
            self._accum_x = accum
        else:
            self._last_wheel_y = now
            self._accum_y = accum
        return steps

    def _raw_units_from_delta(self, delta: float) -> float:
        if delta == 0.0:
            return 0.0
        if self._platform == "darwin":
            return -float(delta)
        return (-float(delta) / 120.0) * self.units_per_notch

    def _is_scrollable(self, *, horizontal: bool) -> tuple[bool, tuple[float, float]]:
        try:
            view = self.canvas.xview() if horizontal else self.canvas.yview()
            start, end = float(view[0]), float(view[1])
        except (tk.TclError, AttributeError, TypeError, ValueError, IndexError):
            return False, (0.0, 1.0)
        return (start > 0.0 or end < 1.0), (start, end)

    def _perform_scroll(self, steps: int, *, horizontal: bool) -> bool:
        if steps == 0:
            return False
        scrollable, before = self._is_scrollable(horizontal=horizontal)
        if not scrollable:
            return False
        if steps < 0 and before[0] <= 0.0:
            return False
        if steps > 0 and before[1] >= 1.0:
            return False

        try:
            if horizontal:
                self.canvas.xview_scroll(steps, "units")
                after = tuple(float(v) for v in self.canvas.xview())
            else:
                self.canvas.yview_scroll(steps, "units")
                after = tuple(float(v) for v in self.canvas.yview())
        except (tk.TclError, AttributeError, TypeError, ValueError):
            return False

        if after == before:
            return False

        if callable(self.on_scroll):
            try:
                self.on_scroll()
            except Exception:
                pass
        return True

    def route_external_wheel(self, event: Any, *, horizontal: bool = False) -> str | None:
        """Forward a wheel event from a sibling widget when the pointer is over this subtree."""
        if self._cleaned_up:
            return None
        if self._pointer_widget_in_subtree(event) is None:
            return None
        return self._handle_wheel(event, horizontal=horizontal)

    def route_external_button_scroll(
        self,
        event: Any,
        *,
        direction: int,
        horizontal: bool = False,
    ) -> str | None:
        """Forward a Button-4/5 event from a sibling widget when the pointer is over this subtree."""
        if self._cleaned_up:
            return None
        if self._pointer_widget_in_subtree(event) is None:
            return None
        return self._handle_button_scroll(event, direction=direction, horizontal=horizontal)

    def _handle_wheel(self, event: Any, *, horizontal: bool) -> str | None:
        if self._cleaned_up:
            return None
        target = self._resolve_target_widget(event)
        if target is None:
            return None
        kind = self._classify_target(target)
        if kind == "passthrough":
            return None

        delta = getattr(event, "delta", 0)
        try:
            numeric_delta = float(delta or 0)
        except (TypeError, ValueError):
            numeric_delta = 0.0

        raw_units = self._raw_units_from_delta(numeric_delta)
        steps = self._accumulate_units(raw_units, horizontal=horizontal)
        scrolled = False
        if not horizontal or self._is_scrollable(horizontal=True)[0]:
            scrolled = self._perform_scroll(steps, horizontal=horizontal)

        if kind == "combobox" or scrolled:
            return "break"
        return None

    def _handle_button_scroll(
        self,
        event: Any,
        *,
        direction: int,
        horizontal: bool,
    ) -> str | None:
        if self._cleaned_up:
            return None
        target = self._resolve_target_widget(event)
        if target is None:
            return None
        kind = self._classify_target(target)
        if kind == "passthrough":
            return None

        raw_units = float(direction) * self.units_per_notch
        steps = self._accumulate_units(raw_units, horizontal=horizontal)
        scrolled = False
        if not horizontal or self._is_scrollable(horizontal=True)[0]:
            scrolled = self._perform_scroll(steps, horizontal=horizontal)

        if kind == "combobox" or scrolled:
            return "break"
        return None


def attach_subtree_mousewheel(
    canvas: Any,
    content: Any,
    *,
    scroll_step_px: int = DEFAULT_SCROLL_STEP_PX,
    units_per_notch: float = DEFAULT_UNITS_PER_NOTCH,
    idle_reset_seconds: float = DEFAULT_IDLE_RESET_SECONDS,
    on_scroll: Callable[[], None] | None = None,
    platform_name: str | None = None,
    clock: Callable[[], float] | None = None,
) -> SubtreeScrollController:
    """Attach a reusable subtree-scoped mousewheel controller to ``canvas`` and ``content``."""
    return SubtreeScrollController(
        canvas,
        content,
        scroll_step_px=scroll_step_px,
        units_per_notch=units_per_notch,
        idle_reset_seconds=idle_reset_seconds,
        on_scroll=on_scroll,
        platform_name=platform_name,
        clock=clock,
    )


__all__ = [
    "DEFAULT_IDLE_RESET_SECONDS",
    "DEFAULT_SCROLL_STEP_PX",
    "DEFAULT_UNITS_PER_NOTCH",
    "SubtreeScrollController",
    "attach_subtree_mousewheel",
]
