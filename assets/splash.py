#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lightweight Kyouka Asset Explorer splash screen.

Drop Splash_1.jpg, Splash_2.jpg, ... into this folder to provide custom
artwork. Images are discovered automatically and sorted by their numeric
suffix. A locally generated Kyouka palette fallback is used when no artwork
is supplied.
"""
from __future__ import annotations

import random
import tkinter as tk
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageOps, ImageTk
    HAS_PIL = True
except ImportError:  # pragma: no cover - Pillow is listed as a dependency.
    HAS_PIL = False

ASSET_DIR = Path(__file__).resolve().parent
WIDTH, HEIGHT = 600, 400


def _numeric_sort(path: Path) -> tuple[int, int | str]:
    suffix = path.stem[len("Splash_"):]
    return (0, int(suffix)) if suffix.isdigit() else (1, path.name.lower())


def _discover_splash_images() -> list[Path]:
    return sorted(
        (p for p in ASSET_DIR.iterdir()
         if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg"}
         and p.stem.lower().startswith("splash_")),
        key=_numeric_sort,
    )


def _fallback_artwork():
    if not HAS_PIL:
        return None
    image = Image.new("RGB", (WIDTH, HEIGHT), "#F3EFF9")
    draw = ImageDraw.Draw(image)
    # Gentle diagonal color panels and floating asset tiles.
    draw.polygon([(0, 0), (WIDTH, 0), (WIDTH, 160), (0, 300)], fill="#E5DDF2")
    draw.polygon([(0, 275), (WIDTH, 135), (WIDTH, HEIGHT), (0, HEIGHT)], fill="#D7E7F6")
    draw.ellipse((410, -90, 690, 190), fill="#EEE4F4")
    for x, y, color in ((58, 80, "#BFD7F2"), (475, 220, "#E7C46B"),
                        (95, 265, "#FFFFFF"), (505, 65, "#FFFFFF")):
        draw.rounded_rectangle((x, y, x + 48, y + 48), radius=10,
                               fill=color, outline="#6E6483", width=2)
    return image


class KyoukaSplashScreen:
    """A single-root-friendly splash window implemented as a Toplevel."""

    def __init__(self, parent: tk.Misc, version: str = "unknown") -> None:
        self._closed = False
        self._window = tk.Toplevel(parent)
        self._window.overrideredirect(True)
        try:
            self._window.attributes("-topmost", True)
        except tk.TclError:
            pass

        screen_w = self._window.winfo_screenwidth()
        screen_h = self._window.winfo_screenheight()
        x = max(0, (screen_w - WIDTH) // 2)
        y = max(0, (screen_h - HEIGHT) // 2)
        self._window.geometry(f"{WIDTH}x{HEIGHT}+{x}+{y}")

        self._canvas = tk.Canvas(self._window, width=WIDTH, height=HEIGHT,
                                 highlightthickness=0, bd=0, bg="#F3EFF9")
        self._canvas.pack(fill="both", expand=True)
        self._photo = None
        self._load_artwork()

        if self._photo is not None:
            self._canvas.create_image(0, 0, anchor="nw", image=self._photo)

        self._canvas.create_rectangle(0, 270, WIDTH, HEIGHT,
                                      fill="#39334F", outline="")
        self._canvas.create_line(0, 270, WIDTH, 270, fill="#D7B45D", width=2)
        self._canvas.create_text(32, 305, anchor="w",
                                 text="Kyouka Asset Explorer",
                                 font=("Segoe UI", 23, "bold"), fill="#FFFFFF")
        self._canvas.create_text(34, 339, anchor="w",
                                 text="BETA  ·  Princess Connect! Re:Dive",
                                 font=("Segoe UI", 10, "bold"), fill="#D7E7F6")
        self._canvas.create_text(WIDTH - 28, 339, anchor="e",
                                 text=f"v{version}", font=("Segoe UI", 10, "bold"),
                                 fill="#E7C46B")
        self._status_id = self._canvas.create_text(
            32, 372, anchor="w", text="Starting...",
            font=("Segoe UI", 9), fill="#E8E2F2"
        )
        self._canvas.create_rectangle(0, HEIGHT - 4, WIDTH, HEIGHT,
                                      fill="#514866", outline="")
        self._bar_id = self._canvas.create_rectangle(
            0, HEIGHT - 4, 0, HEIGHT, fill="#E7C46B", outline=""
        )
        self._window.update_idletasks()
        self._window.update()

    def _load_artwork(self) -> None:
        candidates = _discover_splash_images()
        random.shuffle(candidates)
        for path in candidates:
            if HAS_PIL:
                try:
                    with Image.open(path) as image:
                        fitted = ImageOps.fit(image.convert("RGB"), (WIDTH, HEIGHT))
                        self._photo = ImageTk.PhotoImage(fitted, master=self._window)
                    return
                except Exception:
                    continue
        if HAS_PIL:
            try:
                self._photo = ImageTk.PhotoImage(_fallback_artwork(), master=self._window)
            except Exception:
                self._photo = None

    def set_status(self, message: str, progress: float = 0.15) -> None:
        if self._closed:
            return
        try:
            value = max(0.0, min(1.0, float(progress)))
            self._canvas.itemconfigure(self._status_id, text=message)
            self._canvas.coords(self._bar_id, 0, HEIGHT - 4, int(WIDTH * value), HEIGHT)
            self._window.update_idletasks()
        except tk.TclError:
            self._closed = True

    def process_events(self) -> None:
        if self._closed:
            return
        try:
            self._window.update_idletasks()
            self._window.update()
        except tk.TclError:
            self._closed = True

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._window.destroy()
        except tk.TclError:
            pass
