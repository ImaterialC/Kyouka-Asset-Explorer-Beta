#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Author-support dialog with lazy, single-frame-at-a-time GIF playback."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import ttk

ASSET_DIR = Path(__file__).resolve().parent
SUPPORT_GIF_PATH = ASSET_DIR / "Service.gif"

SUPPORT_LINKS: tuple[tuple[str, str], ...] = (
    ("Ko-fi", "https://ko-fi.com/imaterial"),
    ("Patreon", "https://patreon.com/imaterial"),
    ("PayPal", "https://paypal.me/CorneliaCrimson"),
)

SUPPORT_CAPTION_EN = (
    "Thank you for using Kyouka Asset Explorer Beta by ImaterialC. "
    "Even the smallest support helps keep this open-source project maintained "
    "and makes future improvements possible."
)


class SupportAuthorDialog:
    """Display the creator-support message and open payment links externally.

    The optional Service.gif is decoded lazily and one frame at a time. The
    dialog reuses a single PhotoImage to avoid retaining every GIF frame.
    """

    BG = "#F6F3FB"
    SURFACE = "#FFFFFF"
    TEXT = "#29243A"
    MUTED = "#766D89"
    ACCENT = "#9474C8"
    ACCENT_HOVER = "#805FB8"
    BORDER = "#D8CDE9"

    def __init__(self, parent: tk.Misc, gif_path: Path | None = None) -> None:
        self.window = tk.Toplevel(parent)
        self.window.title("Support the Creator — Kyouka Asset Explorer Beta")
        self.window.configure(bg=self.BG)
        self.window.resizable(False, False)
        self.window.transient(parent)

        self._gif_path = gif_path or SUPPORT_GIF_PATH
        self._gif = None
        self._photo = None
        self._after_id: str | None = None
        self._frame_index = 0
        self._frame_count = 0
        self._closed = False
        self._max_image_size = (600, 338)

        screen_w = max(480, self.window.winfo_screenwidth())
        screen_h = max(520, self.window.winfo_screenheight())
        self._max_image_size = (
            max(320, min(600, screen_w - 100)),
            max(180, min(338, screen_h - 300)),
        )

        body = tk.Frame(self.window, bg=self.BG, padx=22, pady=18)
        body.pack(fill="both", expand=True)

        self.image_area = tk.Frame(body, bg=self.SURFACE, highlightthickness=0)
        self.image_area.pack(fill="x", expand=False)
        self.image_label = tk.Label(
            self.image_area,
            text="Kyouka Asset Explorer",
            font=("Segoe UI", 22, "bold"),
            fg=self.ACCENT,
            bg=self.SURFACE,
            width=48,
            height=8,
            borderwidth=0,
            highlightthickness=0,
        )
        self.image_label.pack(fill="both", expand=True)

        self.caption_label = tk.Label(
            body,
            text=SUPPORT_CAPTION_EN,
            font=("Segoe UI", 10),
            fg=self.TEXT,
            bg=self.BG,
            wraplength=min(640, screen_w - 100),
            justify="center",
            padx=8,
            pady=12,
        )
        self.caption_label.pack(fill="x")

        actions = tk.Frame(body, bg=self.BG)
        actions.pack(fill="x", pady=(2, 8))
        self.support_buttons: dict[str, tk.Button] = {}
        for label, url in SUPPORT_LINKS:
            button = tk.Button(
                actions,
                text=label,
                command=lambda target=url: self._open_external_url(target),
                font=("Segoe UI", 10, "bold"),
                fg=self.TEXT,
                bg=self.SURFACE,
                activeforeground=self.TEXT,
                activebackground="#E9E1F3",
                relief="solid",
                bd=1,
                highlightthickness=0,
                highlightbackground=self.BORDER,
                padx=8,
                pady=9,
                cursor="hand2",
            )
            button.pack(side="left", fill="x", expand=True, padx=4)
            self.support_buttons[label] = button

        self.footer_label = tk.Label(
            body,
            text="Links open in your browser. Kyouka does not process payments.",
            font=("Segoe UI", 9),
            fg=self.MUTED,
            bg=self.BG,
            justify="center",
        )
        self.footer_label.pack(fill="x", pady=(2, 10))

        self.close_button = tk.Button(
            body,
            text="Close",
            command=self.close,
            font=("Segoe UI", 10, "bold"),
            fg="#FFFFFF",
            bg=self.ACCENT,
            activeforeground="#FFFFFF",
            activebackground=self.ACCENT_HOVER,
            relief="flat",
            bd=0,
            padx=30,
            pady=8,
            cursor="hand2",
        )
        self.close_button.pack()

        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", lambda _event: self.close())

        self._load_gif()
        self.window.update_idletasks()
        req_w = self.window.winfo_reqwidth()
        req_h = self.window.winfo_reqheight()
        width = min(max(req_w, 560), max(480, screen_w - 40))
        height = min(max(req_h, 500), max(480, screen_h - 40))
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2)
        self.window.geometry(f"{width}x{height}+{x}+{y}")
        self.window.grab_set()

    def _load_gif(self) -> None:
        """Open the optional GIF without eagerly decoding all of its frames."""
        if not self._gif_path.is_file():
            return
        try:
            from PIL import Image, ImageOps, ImageTk

            self._Image = Image
            self._ImageOps = ImageOps
            self._ImageTk = ImageTk
            self._gif = Image.open(self._gif_path)
            self._frame_count = max(1, int(getattr(self._gif, "n_frames", 1)))
            self.image_label.configure(text="", width=0, height=0)
            self._render_gif_frame()
        except Exception:
            self._close_gif()
            self.image_label.configure(
                text="Thank you for supporting independent development",
                font=("Segoe UI", 18, "bold"),
                fg=self.ACCENT,
                bg="#EEE8F6",
                height=8,
            )

    def _render_gif_frame(self) -> None:
        if self._closed or self._gif is None:
            return
        try:
            self._gif.seek(self._frame_index)
            frame = self._gif.convert("RGBA")
            background = self._Image.new("RGBA", frame.size, self.BG)
            background.alpha_composite(frame)
            frame = self._ImageOps.contain(
                background.convert("RGB"),
                self._max_image_size,
                method=self._Image.Resampling.LANCZOS,
            )
            self._photo = self._ImageTk.PhotoImage(frame, master=self.window)
            self.image_label.configure(image=self._photo, text="", bg=self.BG)
            duration = int(self._gif.info.get("duration", 100))
            self._frame_index = (self._frame_index + 1) % self._frame_count
            if self._frame_count > 1:
                self._after_id = self.window.after(
                    max(40, min(3000, duration)),
                    self._render_gif_frame,
                )
        except Exception:
            self._close_gif()
            self.image_label.configure(
                image="",
                text="Thank you for supporting independent development",
                font=("Segoe UI", 18, "bold"),
                fg=self.ACCENT,
                bg="#EEE8F6",
                height=8,
            )

    @staticmethod
    def _open_external_url(url: str) -> None:
        try:
            webbrowser.open(url, new=2)
        except Exception:
            # The application remains usable when the system browser cannot open.
            pass

    def _close_gif(self) -> None:
        if self._gif is not None:
            try:
                self._gif.close()
            except Exception:
                pass
            self._gif = None
        self._photo = None

    def close(self) -> None:
        """Stop frame playback and destroy the dialog safely."""
        if self._closed:
            return
        self._closed = True
        if self._after_id is not None:
            try:
                self.window.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        self._close_gif()
        try:
            self.window.grab_release()
        except tk.TclError:
            pass
        try:
            self.window.destroy()
        except tk.TclError:
            pass
