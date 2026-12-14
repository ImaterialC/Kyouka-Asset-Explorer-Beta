"""Decoupled Little Lyrical 3-bar progress telemetry & connection signal UI.

This module must remain decoupled from ``src/gui.py`` and must only be
accessed on the Tkinter thread. All layout inside the footer uses ``grid()``
exclusively, with zero tuple ``pady`` on classic ``tk.Label`` widgets.
"""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Mapping

from ..progress_telemetry import TelemetrySnapshot

GRADIENT_STOPS: tuple[str, str, str] = ("#6C5CE7", "#FF6FAE", "#FFB347")
SIGNAL_BAR_COLORS: tuple[str, str, str, str] = (
    "#6C5CE7",
    "#B465EB",
    "#FF6FAE",
    "#FFB347",
)
DEFAULT_GRADIENT_SEGMENTS = 48
ANIM_INTERVAL_MS = 90


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    raw = str(color).lstrip("#")
    return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(v))) for v in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def build_gradient_palette(
    count: int = DEFAULT_GRADIENT_SEGMENTS,
    stops: tuple[str, ...] = GRADIENT_STOPS,
) -> tuple[str, ...]:
    """Interpolate ``count`` hex colors linearly across ``stops``."""
    n = max(1, int(count))
    if len(stops) <= 1:
        return tuple([stops[0] if stops else "#6C5CE7"] * n)
    rgb_stops = [_hex_to_rgb(c) for c in stops]
    segments = len(rgb_stops) - 1
    out: list[str] = []
    for idx in range(n):
        t = 0.0 if n == 1 else idx / float(n - 1)
        scaled = t * segments
        seg = min(segments - 1, int(scaled))
        local_t = scaled - seg
        c0 = rgb_stops[seg]
        c1 = rgb_stops[seg + 1]
        rgb = (
            round(c0[0] + (c1[0] - c0[0]) * local_t),
            round(c0[1] + (c1[1] - c0[1]) * local_t),
            round(c0[2] + (c1[2] - c0[2]) * local_t),
        )
        out.append(_rgb_to_hex(rgb))
    return tuple(out)


def format_compact_bytes(size_bytes: int) -> str:
    """Format byte counts concisely for compact footer status labels."""
    value = max(0, int(size_bytes or 0))
    if value < 1024:
        return f"{value} B"
    units = ("KiB", "MiB", "GiB", "TiB")
    num = float(value)
    for unit in units:
        num /= 1024.0
        if num < 1024.0 or unit == units[-1]:
            return f"{num:.1f} {unit}"
    return f"{num:.1f} TiB"


class GradientProgressBar(ttk.Frame):
    """Canvas-backed Little Lyrical 3-color gradient bar with O(1) tick updates."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        width: int = 80,
        height: int = 14,
        segments: int = DEFAULT_GRADIENT_SEGMENTS,
        track_bg: str = "#FCFAFF",
        border_color: str = "#D8CDE9",
        canvas_bg: str = "#FFFFFF",
    ) -> None:
        super().__init__(parent, style="Card.TFrame")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self._requested_width = max(8, int(width))
        self._height = max(6, int(height))
        self._segments = max(8, int(segments))
        self._track_bg = track_bg
        self._border_color = border_color
        self._mode: str = "determinate"
        self._fraction: float = 0.0
        self._indeterminate_phase: float = 0.0
        self._width_hint: int = self._requested_width
        self._resize_after_id: str | None = None
        self._destroyed: bool = False

        self._canvas = tk.Canvas(
            self,
            width=self._requested_width,
            height=self._height,
            highlightthickness=0,
            bd=0,
            bg=canvas_bg,
        )
        self._canvas.grid(row=0, column=0, sticky="ew")

        palette = build_gradient_palette(self._segments)
        self._slice_ids: list[int] = [
            self._canvas.create_rectangle(
                0, 0, 1, self._height, fill=color, outline="", width=0
            )
            for color in palette
        ]
        self._left_mask = self._canvas.create_rectangle(
            0, 0, 0, self._height, fill=self._track_bg, outline="", width=0
        )
        self._right_mask = self._canvas.create_rectangle(
            0, 0, self._width_hint, self._height, fill=self._track_bg, outline="", width=0
        )
        self._border_rect = self._canvas.create_rectangle(
            0, 0, self._width_hint - 1, self._height - 1,
            outline=self._border_color, fill="", width=1,
        )

        self._canvas.bind("<Configure>", self._on_configure, add="+")
        self._canvas.bind("<Destroy>", self._on_destroy, add="+")
        self._relayout(width=self._width_hint, height=self._height)

    @property
    def canvas(self) -> tk.Canvas:
        return self._canvas

    def _on_configure(self, event: Any) -> None:
        if self._destroyed:
            return
        try:
            width = int(getattr(event, "width", 0) or 0)
            height = int(getattr(event, "height", 0) or 0)
        except (TypeError, ValueError):
            return
        if width > 1:
            self._width_hint = width
        if height > 1:
            self._height = height
        if self._resize_after_id is None:
            try:
                self._resize_after_id = self._canvas.after_idle(
                    self._flush_relayout
                )
            except tk.TclError:
                self._resize_after_id = None

    def _flush_relayout(self) -> None:
        self._resize_after_id = None
        if self._destroyed:
            return
        try:
            raw_w = int(self._canvas.winfo_width() or 0)
            raw_h = int(self._canvas.winfo_height() or 0)
        except tk.TclError:
            return
        width = raw_w if raw_w > 1 else self._width_hint
        height = raw_h if raw_h > 1 else self._height
        self._relayout(width=max(8, width), height=max(6, height))

    def _on_destroy(self, event: Any = None) -> None:
        if event is not None and getattr(event, "widget", None) is not self._canvas:
            return
        self._destroyed = True
        if self._resize_after_id is not None:
            try:
                self._canvas.after_cancel(self._resize_after_id)
            except tk.TclError:
                pass
            self._resize_after_id = None

    def _inner_bounds(self, width: int, height: int) -> tuple[int, int, int, int]:
        ix0 = 1
        iy0 = 1
        ix1 = max(ix0 + 1, width - 1)
        iy1 = max(iy0 + 1, height - 1)
        return ix0, iy0, ix1, iy1

    def _relayout(self, *, width: int, height: int) -> None:
        if self._destroyed:
            return
        self._width_hint = max(8, int(width))
        self._height = max(6, int(height))
        ix0, iy0, ix1, iy1 = self._inner_bounds(self._width_hint, self._height)
        inner_w = ix1 - ix0
        n = len(self._slice_ids)
        try:
            for idx, rect_id in enumerate(self._slice_ids):
                x0 = min(ix1 - 1, max(ix0, ix0 + round((idx * inner_w) / n)))
                x1 = min(ix1, max(x0 + 1, ix0 + round(((idx + 1) * inner_w) / n)))
                self._canvas.coords(rect_id, x0, iy0, x1, iy1)
            self._canvas.coords(
                self._border_rect,
                0,
                0,
                max(1, self._width_hint - 1),
                max(1, self._height - 1),
            )
            self._apply_masks(ix0, iy0, ix1, iy1)
        except tk.TclError:
            return

    def _apply_masks(self, ix0: int, iy0: int, ix1: int, iy1: int) -> None:
        inner_w = max(1, ix1 - ix0)
        if self._mode == "indeterminate":
            win_w = max(12, round(inner_w * 0.28))
            travel = max(1, inner_w - win_w)
            wave = 0.5 - 0.5 * math.cos(self._indeterminate_phase * math.pi * 2.0)
            wx0 = ix0 + round(wave * travel)
            wx1 = min(ix1, wx0 + win_w)
            self._canvas.coords(self._left_mask, ix0, iy0, wx0, iy1)
            self._canvas.coords(self._right_mask, wx1, iy0, ix1, iy1)
            return

        fill_x = ix0 + round(self._fraction * inner_w)
        fill_x = max(ix0, min(ix1, fill_x))
        self._canvas.coords(self._left_mask, ix0, iy0, ix0, iy1)
        self._canvas.coords(self._right_mask, fill_x, iy0, ix1, iy1)

    def set_fraction(self, fraction: float) -> None:
        """Render determinate progress in O(1) via mask ``coords()`` only."""
        if self._destroyed:
            return
        self._mode = "determinate"
        try:
            clamped = max(0.0, min(1.0, float(fraction)))
        except (TypeError, ValueError):
            clamped = 0.0
        self._fraction = clamped
        ix0, iy0, ix1, iy1 = self._inner_bounds(self._width_hint, self._height)
        try:
            self._apply_masks(ix0, iy0, ix1, iy1)
        except tk.TclError:
            return

    def step_indeterminate(self, phase: float) -> None:
        """Advance the indeterminate highlight window without allocating items."""
        if self._destroyed:
            return
        self._mode = "indeterminate"
        self._indeterminate_phase = float(phase) % 1.0
        ix0, iy0, ix1, iy1 = self._inner_bounds(self._width_hint, self._height)
        try:
            self._apply_masks(ix0, iy0, ix1, iy1)
        except tk.TclError:
            return


class ConnectionSignalCanvas(tk.Canvas):
    """Compact 4-bar HTTP activity indicator animated by a single shared timer."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        bg: str = "#FFFFFF",
        idle_color: str = "#D8CDE9",
        width: int = 20,
        height: int = 16,
    ) -> None:
        super().__init__(
            parent,
            width=width,
            height=height,
            highlightthickness=0,
            bd=0,
            bg=bg,
        )
        self._idle_color = idle_color
        self._width = width
        self._height = height
        self._bar_ids: list[int] = []
        bar_w = 3
        gap = 2
        start_x = 1
        for idx in range(4):
            x0 = start_x + idx * (bar_w + gap)
            x1 = x0 + bar_w
            rect_id = self.create_rectangle(
                x0,
                height - 4,
                x1,
                height - 1,
                fill=self._idle_color,
                outline="",
                width=0,
            )
            self._bar_ids.append(rect_id)
        self.set_idle()

    def set_idle(self) -> None:
        base_heights = (3, 4, 5, 6)
        bottom = self._height - 1
        try:
            for idx, (rect_id, h) in enumerate(zip(self._bar_ids, base_heights)):
                x0 = 1 + idx * 5
                self.coords(rect_id, x0, bottom - h, x0 + 3, bottom)
                self.itemconfigure(rect_id, fill=self._idle_color)
        except tk.TclError:
            return

    def step(
        self,
        phase: float,
        *,
        active_http_count: int = 0,
        indeterminate: bool = False,
    ) -> None:
        if active_http_count <= 0 and not indeterminate:
            self.set_idle()
            return
        bottom = self._height - 1
        max_heights = (6, 9, 12, 14)
        try:
            for idx, (rect_id, max_h) in enumerate(zip(self._bar_ids, max_heights)):
                wave = 0.5 + 0.5 * math.sin((phase * math.pi * 2.0) - (idx * 0.85))
                scale = 0.45 + 0.55 * wave if active_http_count > 0 else 0.35 + 0.35 * wave
                bar_h = max(3, min(max_h, round(max_h * scale)))
                x0 = 1 + idx * 5
                self.coords(rect_id, x0, bottom - bar_h, x0 + 3, bottom)
                self.itemconfigure(rect_id, fill=SIGNAL_BAR_COLORS[idx])
        except tk.TclError:
            return


class ProgressBarFacade:
    """Backward-compatible single-bar facade over ``ProgressTelemetryFooter``."""

    def __init__(self, footer: "ProgressTelemetryFooter") -> None:
        self._footer = footer
        self._single_bar_observer: Callable[[str, float, float], None] | None = None
        self._state: dict[str, Any] = {
            "mode": "determinate",
            "maximum": 100.0,
            "value": 0.0,
        }

    def set_single_bar_observer(
        self, observer: Callable[[str, float, float], None] | None
    ) -> None:
        self._single_bar_observer = observer

    def reset(
        self,
        *,
        mode: str = "determinate",
        value: float = 0.0,
        maximum: float = 100.0,
    ) -> None:
        norm_mode = str(mode or "determinate").strip().casefold()
        if norm_mode not in {"determinate", "indeterminate"}:
            norm_mode = "determinate"
        self._state["mode"] = norm_mode
        self._state["maximum"] = max(1.0, float(maximum or 100.0))
        self._state["value"] = max(0.0, min(self._state["maximum"], float(value or 0.0)))

    def _notify_observer(self) -> None:
        observer = self._single_bar_observer
        if observer is not None:
            observer(
                str(self._state["mode"]),
                float(self._state["value"]),
                float(self._state["maximum"]),
            )

    def configure(self, **kwargs: Any) -> None:
        if "mode" in kwargs and kwargs["mode"] is not None:
            mode = str(kwargs["mode"]).strip().casefold()
            if mode in {"determinate", "indeterminate"}:
                self._state["mode"] = mode
                if mode == "indeterminate":
                    self._footer.set_indeterminate(True)
                else:
                    self._footer.set_indeterminate(False)
        if "maximum" in kwargs and kwargs["maximum"] is not None:
            try:
                self._state["maximum"] = max(1.0, float(kwargs["maximum"]))
            except (TypeError, ValueError):
                pass
        if "value" in kwargs and kwargs["value"] is not None:
            try:
                self._state["value"] = max(0.0, float(kwargs["value"]))
            except (TypeError, ValueError):
                pass

        if self._state["mode"] == "determinate" and (
            "value" in kwargs or "maximum" in kwargs or "mode" in kwargs
        ):
            frac = min(
                1.0,
                max(0.0, float(self._state["value"]) / float(self._state["maximum"])),
            )
            self._footer.total_bar.set_fraction(frac)

        if "mode" in kwargs or "value" in kwargs or "maximum" in kwargs:
            self._notify_observer()

    config = configure

    def cget(self, key: str) -> Any:
        if key in self._state:
            return self._state[key]
        return self._footer.total_bar.cget(key)

    def __getitem__(self, key: str) -> Any:
        return self.cget(key)

    def start(self, interval: int | None = None) -> None:
        del interval
        self._state["mode"] = "indeterminate"
        self._footer.set_indeterminate(True)
        self._notify_observer()

    def stop(self) -> None:
        if self._state["mode"] == "indeterminate":
            self._state["mode"] = "determinate"
        self._footer.set_indeterminate(False)
        self._notify_observer()


class ProgressTelemetryFooter:
    """Compact 2-row (+ collapsible sub-bars) Little Lyrical telemetry footer."""

    def __init__(
        self,
        *,
        container: ttk.Frame,
        status_row: ttk.Frame,
        progress_row: ttk.Frame,
        subbars_widgets: tuple[tk.Widget, ...] = (),
        subbars_row: ttk.Frame | None = None,
        signal_canvas: ConnectionSignalCanvas,
        total_bar: GradientProgressBar,
        dl_bar: GradientProgressBar,
        conv_bar: GradientProgressBar,
        stage_var: tk.StringVar,
        stats_var: tk.StringVar,
        total_pct_var: tk.StringVar,
        dl_detail_var: tk.StringVar,
        conv_detail_var: tk.StringVar,
        btn_minimize_tray: ttk.Button,
        btn_cancel: ttk.Button,
        can_resume: Callable[[], bool] | None = None,
    ) -> None:
        self.container = container
        self.status_row = status_row
        self.progress_row = progress_row
        self.subbars_widgets = subbars_widgets or ((subbars_row,) if subbars_row is not None else ())
        self.signal_canvas = signal_canvas
        self.total_bar = total_bar
        self.dl_bar = dl_bar
        self.conv_bar = conv_bar
        self.stage_var = stage_var
        self.stats_var = stats_var
        self.total_pct_var = total_pct_var
        self.dl_detail_var = dl_detail_var
        self.conv_detail_var = conv_detail_var
        self.btn_minimize_tray = btn_minimize_tray
        self.btn_cancel = btn_cancel
        self._can_resume = can_resume

        self._subbars_visible: bool = False
        self._active_http_count: int = 0
        self._indeterminate: bool = False
        self._paused: bool = False
        self._destroyed: bool = False
        self._phase: float = 0.0
        self._anim_after_id: str | None = None
        self._facade = ProgressBarFacade(self)

        for widget in self.subbars_widgets:
            widget.grid_remove()
        self.container.bind("<Unmap>", self._on_container_unmap, add="+")
        self.container.bind("<Map>", self._on_container_map, add="+")
        self.container.bind("<Destroy>", self._on_container_destroy, add="+")

    def compat_progress_facade(self) -> ProgressBarFacade:
        return self._facade

    def set_subbars_visible(self, visible: bool) -> None:
        if self._destroyed:
            return
        want = bool(visible)
        if want == self._subbars_visible:
            return
        self._subbars_visible = want
        try:
            for widget in self.subbars_widgets:
                if want:
                    widget.grid()
                else:
                    widget.grid_remove()
        except tk.TclError:
            return

    def set_indeterminate(self, active: bool) -> None:
        if self._destroyed:
            return
        self._indeterminate = bool(active)
        if not self._indeterminate:
            self.total_bar.set_fraction(
                min(
                    1.0,
                    max(
                        0.0,
                        float(self._facade._state["value"])
                        / max(1.0, float(self._facade._state["maximum"])),
                    ),
                )
            )
        self._sync_animation_timer()

    def set_activity(
        self,
        *,
        active_http_count: int,
        indeterminate: bool | None = None,
    ) -> None:
        if self._destroyed:
            return
        self._active_http_count = max(0, int(active_http_count or 0))
        if indeterminate is not None:
            self._indeterminate = bool(indeterminate)
        self._sync_animation_timer()
        if self._active_http_count <= 0 and not self._indeterminate:
            self.signal_canvas.set_idle()

    def set_paused(self, paused: bool) -> None:
        if self._destroyed:
            return
        self._paused = bool(paused)
        if self._paused:
            self._cancel_anim_timer()
        else:
            self._sync_animation_timer()
            if self._active_http_count > 0 or self._indeterminate:
                self.signal_canvas.step(
                    self._phase,
                    active_http_count=self._active_http_count,
                    indeterminate=self._indeterminate,
                )

    def reset_for_run(
        self,
        *,
        pipeline_mode: bool,
        indeterminate: bool,
    ) -> None:
        """Clear all bar fills, facade state, and detail strings before a new run."""
        if self._destroyed:
            return
        self._active_http_count = 0
        self._indeterminate = bool(indeterminate)
        self._facade.reset(
            mode="indeterminate" if indeterminate else "determinate",
            value=0.0,
            maximum=100.0,
        )
        self.total_bar.set_fraction(0.0)
        self.dl_bar.set_fraction(0.0)
        self.conv_bar.set_fraction(0.0)
        self.dl_detail_var.set("0/0")
        self.conv_detail_var.set("Disabled / Raw only")
        self.total_pct_var.set("..." if indeterminate else "0.00%")
        self.set_subbars_visible(bool(pipeline_mode and not indeterminate))
        self._sync_animation_timer()
        if not self._indeterminate:
            self.signal_canvas.set_idle()

    def apply_snapshot(self, snapshot: TelemetrySnapshot) -> None:
        if self._destroyed:
            return
        terminal = bool(snapshot.completed or snapshot.cancelled or snapshot.failed)
        self._active_http_count = (
            0 if terminal else max(0, int(snapshot.active_http_count))
        )
        self._indeterminate = snapshot.mode == "indeterminate" and not terminal

        if snapshot.mode == "pipeline":
            if not self._subbars_visible and not terminal:
                self.set_subbars_visible(True)
            self.total_bar.set_fraction(snapshot.total_fraction)
            self.total_pct_var.set(f"{snapshot.total_fraction * 100.0:.2f}%")

            if snapshot.n_dl > 0:
                self.dl_bar.set_fraction(snapshot.dl_fraction)
                detail = f"{snapshot.dl_done:,}/{snapshot.n_dl:,}"
                if snapshot.dl_active_name:
                    size = snapshot.dl_active_bytes_expected
                    expected = format_compact_bytes(size) if size else "?"
                    suffix = f" · {format_compact_bytes(snapshot.dl_active_bytes_written)}/{expected}"
                    if snapshot.inflight_count > 1:
                        suffix += f" (+{snapshot.inflight_count - 1})"
                    room = max(4, 34 - len(suffix))
                    name = snapshot.dl_active_name
                    detail = (name if len(name) <= room else "…" + name[1-room:]) + suffix
                elif snapshot.completed and not (snapshot.cancelled or snapshot.failed):
                    detail = "Done · " + detail
                self.dl_detail_var.set(detail)
            else:
                self.dl_bar.set_fraction(0.0)
                self.dl_detail_var.set("Local only")

            if snapshot.proc_disabled:
                self.conv_bar.set_fraction(0.0)
                self.conv_detail_var.set("Disabled / Raw only")
            else:
                self.conv_bar.set_fraction(snapshot.proc_fraction)
                self.conv_detail_var.set(
                    f"{snapshot.proc_resolved:,}/{snapshot.n_proc:,}"
                )
        elif snapshot.mode == "single":
            self.total_bar.set_fraction(snapshot.total_fraction)
            if not terminal:
                self.total_pct_var.set(f"{snapshot.total_fraction * 100.0:.2f}%")
        elif snapshot.mode == "idle":
            self.total_bar.set_fraction(0.0)
        else:
            if not self._indeterminate:
                self.total_bar.set_fraction(snapshot.total_fraction)

        self._sync_animation_timer()
        if self._active_http_count <= 0 and not self._indeterminate:
            self.signal_canvas.set_idle()

    def _cancel_anim_timer(self) -> None:
        if self._anim_after_id is not None:
            try:
                self.container.after_cancel(self._anim_after_id)
            except tk.TclError:
                pass
            self._anim_after_id = None

    def _sync_animation_timer(self) -> None:
        should_run = (
            not self._destroyed
            and not self._paused
            and (self._active_http_count > 0 or self._indeterminate)
        )
        if should_run:
            if self._anim_after_id is None:
                try:
                    self._anim_after_id = self.container.after(
                        ANIM_INTERVAL_MS, self._on_anim_tick
                    )
                except tk.TclError:
                    self._anim_after_id = None
        else:
            self._cancel_anim_timer()

    def _on_anim_tick(self) -> None:
        self._anim_after_id = None
        if (
            self._destroyed
            or self._paused
            or (self._active_http_count <= 0 and not self._indeterminate)
        ):
            self.signal_canvas.set_idle()
            return
        self._phase = (self._phase + 0.08) % 1.0
        self.signal_canvas.step(
            self._phase,
            active_http_count=self._active_http_count,
            indeterminate=self._indeterminate,
        )
        if self._indeterminate:
            self.total_bar.step_indeterminate(self._phase)
        self._sync_animation_timer()

    def _on_container_unmap(self, event: Any = None) -> None:
        if event is not None and getattr(event, "widget", None) is not self.container:
            return
        self.set_paused(True)

    def _on_container_map(self, event: Any = None) -> None:
        if event is not None and getattr(event, "widget", None) is not self.container:
            return
        if self._can_resume is not None and not self._can_resume():
            return
        self.set_paused(False)

    def _on_container_destroy(self, event: Any = None) -> None:
        if event is not None and getattr(event, "widget", None) is not self.container:
            return
        self._destroyed = True
        self._cancel_anim_timer()


def build_progress_telemetry_footer(
    parent: ttk.Widget,
    *,
    colors: Mapping[str, str] | None = None,
    on_minimize_tray: Callable[[], None],
    on_cancel: Callable[[], None],
    bind_tooltip: Callable[[tk.Widget, Callable[[Any], str]], None] | None = None,
    can_resume: Callable[[], bool] | None = None,
) -> ProgressTelemetryFooter:
    """Build the compact Little Lyrical footer using pure ``grid()`` layout."""
    palette = colors or {}
    surface_bg = str(palette.get("surface", "#FFFFFF"))
    track_bg = str(palette.get("input_bg", "#FCFAFF"))
    border_color = str(palette.get("border", "#D8CDE9"))

    parent.columnconfigure(0, weight=1)

    status_row = ttk.Frame(parent, style="Card.TFrame")
    status_row.grid(row=0, column=0, sticky="ew")
    status_row.columnconfigure(1, weight=1)

    signal_canvas = ConnectionSignalCanvas(
        status_row,
        bg=surface_bg,
        idle_color=border_color,
        width=20,
        height=16,
    )
    signal_canvas.grid(row=0, column=0, sticky="w", padx=(0, 6))

    stage_var = tk.StringVar(value="Ready.")
    stage_label = ttk.Label(
        status_row,
        textvariable=stage_var,
        style="Section.TLabel",
        anchor="w",
    )
    stage_label.grid(row=0, column=1, sticky="ew")

    stats_var = tk.StringVar(value="DL: 0  |  SKIP: 0  |  FAIL: 0  |  CONV: 0")
    stats_label = ttk.Label(
        status_row,
        textvariable=stats_var,
        style="Muted.TLabel",
        anchor="e",
    )
    stats_label.grid(row=0, column=2, sticky="e", padx=(10, 0))

    progress_row = ttk.Frame(parent, style="Card.TFrame")
    progress_row.grid(row=1, column=0, sticky="ew", pady=(3, 0))
    progress_row.columnconfigure(1, weight=1)

    ttk.Label(progress_row, text="Total", style="Muted.TLabel").grid(
        row=0, column=0, sticky="w", padx=(0, 6)
    )
    total_bar = GradientProgressBar(
        progress_row,
        width=120,
        height=14,
        segments=DEFAULT_GRADIENT_SEGMENTS,
        track_bg=track_bg,
        border_color=border_color,
        canvas_bg=surface_bg,
    )
    total_bar.grid(row=0, column=1, sticky="ew", padx=(0, 6))

    total_pct_var = tk.StringVar(value="0.00%")
    ttk.Label(
        progress_row,
        textvariable=total_pct_var,
        style="Card.TLabel",
        width=11,
        anchor="e",
    ).grid(row=0, column=2, padx=(0, 6))

    btn_minimize_tray = ttk.Button(
        progress_row,
        text="Minimize to Tray",
        command=on_minimize_tray,
        state="disabled",
    )
    btn_minimize_tray.grid(row=0, column=3, padx=(0, 6))

    btn_cancel = ttk.Button(
        progress_row,
        text="Cancel",
        style="Danger.TButton",
        command=on_cancel,
        state="disabled",
    )
    btn_cancel.grid(row=0, column=4)

    secondary: list[tk.Widget] = []

    def add_subbar(row: int, title: str, initial: str) -> tuple[GradientProgressBar, tk.StringVar]:
        label = ttk.Label(progress_row, text=title, style="Muted.TLabel")
        label.grid(row=row, column=0, sticky="w", padx=(0, 6), pady=(2, 0))
        bar = GradientProgressBar(
            progress_row, width=120, height=6, segments=DEFAULT_GRADIENT_SEGMENTS,
            track_bg=track_bg, border_color=border_color, canvas_bg=surface_bg,
        )
        bar.grid(row=row, column=1, sticky="ew", padx=(0, 6), pady=(2, 0))
        value = tk.StringVar(value=initial)
        detail = ttk.Label(progress_row, textvariable=value, style="Muted.TLabel",
                           width=35, anchor="w")
        detail.grid(row=row, column=2, columnspan=3, sticky="ew", pady=(2, 0))
        secondary.extend((label, bar, detail))
        return bar, value

    dl_bar, dl_detail_var = add_subbar(1, "DL", "0/0")
    conv_bar, conv_detail_var = add_subbar(2, "Conv", "Disabled / Raw only")

    footer = ProgressTelemetryFooter(
        container=parent,  # type: ignore[arg-type]
        status_row=status_row,
        progress_row=progress_row,
        subbars_widgets=tuple(secondary),
        signal_canvas=signal_canvas,
        total_bar=total_bar,
        dl_bar=dl_bar,
        conv_bar=conv_bar,
        stage_var=stage_var,
        stats_var=stats_var,
        total_pct_var=total_pct_var,
        dl_detail_var=dl_detail_var,
        conv_detail_var=conv_detail_var,
        btn_minimize_tray=btn_minimize_tray,
        btn_cancel=btn_cancel,
        can_resume=can_resume,
    )

    if bind_tooltip is not None:
        bind_tooltip(
            btn_minimize_tray,
            lambda _event: (
                "Minimize Kyouka to the system tray (or taskbar if tray support is unavailable) "
                "while the active download or conversion continues in the background."
            ),
        )
        bind_tooltip(
            btn_cancel,
            lambda _event: (
                "⚠️ Request safe cancellation. Active downloads/processes finish or stop at their "
                "next safe boundary and temporary partial files are cleaned up."
            ),
        )
        bind_tooltip(
            signal_canvas,
            lambda _event: (
                f"Live HTTP connection indicator ({footer._active_http_count} active HTTP request(s)). "
                "Animates only while network requests are open or discovery is running, and rests idle "
                "during cache skips, retry backoff sleep, and offline conversion."
            ),
        )
        bind_tooltip(
            total_bar.canvas,
            lambda _event: (
                "Overall job progress combining fixed-denominator per-target download work units "
                "and Stage 2/3 inspection or conversion tasks without mid-job resets."
            ),
        )
        bind_tooltip(
            dl_bar.canvas,
            lambda _event: (
                "Progress of one active file. (+N) counts other transfers. "
                "An unknown file size appears as ? and progress is estimated."
            ),
        )
        bind_tooltip(
            conv_bar.canvas,
            lambda _event: (
                "Stage 2 bundle inventory/content indexing and Stage 3 conversion progress, "
                "counting each eligible non-CDB asset once when resolved (converted, skipped, "
                "content-filtered, or failed). Displays 'Disabled / Raw only' when no Stage 2 "
                "or conversion work is scheduled."
            ),
        )

    return footer
