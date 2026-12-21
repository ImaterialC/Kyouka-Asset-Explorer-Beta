"""Session activity log widgets and bounded visible text history."""
from __future__ import annotations

from datetime import datetime
import sys
import tkinter as tk
from tkinter import ttk
from typing import Callable, Mapping

from .palette import COLORS
from .tooltips import HoverTooltip

MAX_LOG_LINES = 5000
LOG_TAGS = ("info", "success", "skip", "warn", "error")

CLEAR_LOG_TOOLTIP = (
    "⚠️ Clear the visible activity history. This does not delete downloaded files "
    "or failure records. Clearing is disabled while a task is running so its live output cannot be lost."
)
SAVE_LOG_TOOLTIP = (
    "Save the session activity history to a UTF-8 text file. This remains available "
    "while downloads, parsing, or conversion are running."
)


class LogTab:
    """Own the Log tab widgets, tags, and bounded visible text history."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        on_clear: Callable[[], None],
        on_save: Callable[[], None],
        colors: Mapping[str, str] = COLORS,
        max_lines: int = MAX_LOG_LINES,
    ) -> None:
        self._max_lines = max(1, int(max_lines))

        self.frame = ttk.Frame(parent, padding=8)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(1, weight=1)

        toolbar = ttk.Frame(self.frame, style="Card.TFrame", padding=(6, 4))
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(toolbar, text="Session activity", style="Section.TLabel").pack(side="left")
        tools = ttk.Frame(toolbar, style="Card.TFrame")
        tools.pack(side="right")
        self.btn_clear = ttk.Button(tools, text="⌫", width=3, command=on_clear)
        self.btn_clear.pack(side="left", padx=(0, 4))
        self.btn_save = ttk.Button(tools, text="⇩", width=3, command=on_save)
        self.btn_save.pack(side="left")
        self._clear_tooltip = HoverTooltip(
            self.btn_clear,
            lambda _event: CLEAR_LOG_TOOLTIP,
            delay_ms=90,
        )
        self._save_tooltip = HoverTooltip(
            self.btn_save,
            lambda _event: SAVE_LOG_TOOLTIP,
            delay_ms=90,
        )

        log_frame = ttk.Frame(self.frame, style="Card.TFrame")
        log_frame.grid(row=1, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        mono_font = ("Consolas", 9) if sys.platform == "win32" else ("Monospace", 9)
        self.text = tk.Text(
            log_frame,
            height=8,
            bg=colors["input_bg"],
            fg=colors["text"],
            insertbackground=colors["text"],
            relief="flat",
            wrap="word",
            font=mono_font,
            state="disabled",
        )
        log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=log_scroll.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        log_scroll.grid(row=0, column=1, sticky="ns")
        self.text.tag_configure("info", foreground=colors["text"])
        self.text.tag_configure("success", foreground=colors["success"])
        self.text.tag_configure("skip", foreground=colors["muted"])
        self.text.tag_configure("warn", foreground=colors["gold"])
        self.text.tag_configure("error", foreground=colors["danger"])

    def append(self, level: str, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        tag = level if level in LOG_TAGS else "info"
        self.text.configure(state="normal")
        try:
            self.text.insert("end", f"[{ts}] {message}\n", tag)
            # Keep the long-running GUI responsive and memory use predictable.
            line_count = int(self.text.index("end-1c").split(".")[0])
            excess = line_count - self._max_lines
            if excess > 0:
                self.text.delete("1.0", f"{excess + 1}.0")
            self.text.see("end")
        finally:
            self.text.configure(state="disabled")

    def clear(self) -> None:
        self.text.configure(state="normal")
        try:
            self.text.delete("1.0", "end")
        finally:
            self.text.configure(state="disabled")

    def get_text(self) -> str:
        return self.text.get("1.0", "end")

    def see_end(self) -> None:
        self.text.see("end")
