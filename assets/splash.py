#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lightweight Kyouka: Asset Explorer splash screen.

Uses a compact Misora-style 96px frosted dark footer bar with PriconneRe:TL
project branding, creator credit, live version introspection, and zero-resize
artwork loading for 600x400 JPEGs so the splash appears immediately.

Drop Splash_1.jpg, Splash_2.jpg, ... into this folder to provide custom
artwork. Images are discovered automatically and sorted by their numeric
suffix. A locally generated Kyouka palette fallback is used when no artwork
is supplied.
"""
from __future__ import annotations

import random
import re
import tkinter as tk
from pathlib import Path
from typing import Callable

try:
    import _tkinter
except ImportError:  # pragma: no cover
    _tkinter = None  # type: ignore

try:
    from PIL import Image, ImageDraw, ImageOps, ImageTk
    HAS_PIL = True
except ImportError:  # pragma: no cover - Pillow is listed as a dependency.
    HAS_PIL = False

ASSET_DIR = Path(__file__).resolve().parent
WIDTH, HEIGHT = 600, 400
BAR_HEIGHT = 96

PROJECT_BRAND = "PriconneRe:TL"
APP_TITLE = "Kyouka: Asset Explorer"
CREATOR_NAME = "Cornelia"
TOOL_DESCRIPTOR = "Priconne Unity3D Asset Tool · Beta"


def _load_app_version() -> str:
    """Read __version__ from src/__init__.py without importing heavy src modules."""
    init_path = ASSET_DIR.parent / "src" / "__init__.py"
    try:
        text = init_path.read_text(encoding="utf-8")
        match = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
        if match:
            return match.group(1)
    except OSError:
        pass
    return "0.0.0"


_VERSION = _load_app_version()


def _numeric_sort(path: Path) -> tuple[int, int | str]:
    suffix = path.stem[len("Splash_"):]
    return (0, int(suffix)) if suffix.isdigit() else (1, path.name.lower())


def _discover_splash_images() -> list[Path]:
    return sorted(
        (
            p
            for p in ASSET_DIR.iterdir()
            if p.is_file()
            and p.suffix.lower() in {".jpg", ".jpeg"}
            and p.stem.lower().startswith("splash_")
        ),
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
    for x, y, color in (
        (58, 80, "#BFD7F2"),
        (475, 220, "#E7C46B"),
        (95, 265, "#FFFFFF"),
        (505, 65, "#FFFFFF"),
    ):
        draw.rounded_rectangle(
            (x, y, x + 48, y + 48),
            radius=10,
            fill=color,
            outline="#6E6483",
            width=2,
        )
    return image


class KyoukaSplashScreen:
    """A single-root-friendly splash window implemented as a Toplevel."""

    def __init__(self, parent: tk.Misc, version: str | None = None) -> None:
        self._closed = False
        self._pumping = False
        resolved_version = (
            str(version).strip()
            if version and str(version).strip().lower() != "unknown"
            else _load_app_version()
        )
        self.version = resolved_version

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

        self._canvas = tk.Canvas(
            self._window,
            width=WIDTH,
            height=HEIGHT,
            highlightthickness=0,
            bd=0,
            bg="#1a1228",
        )
        self._canvas.pack(fill="both", expand=True)
        self._photo = None
        self._load_artwork()

        if self._photo is not None:
            self._canvas.create_image(0, 0, anchor="nw", image=self._photo)

        # Compact 96px dark glass footer bar matching Misora: Story Editor layout
        bar_top = HEIGHT - BAR_HEIGHT
        self._canvas.create_rectangle(
            0, bar_top, WIDTH, HEIGHT, fill="#160f26", outline=""
        )
        self._canvas.create_line(
            0, bar_top, WIDTH, bar_top, fill="#d7b45d", width=1
        )

        # Top-left: PriconneRe:TL project header (bold, with shadow)
        self._canvas.create_text(
            21,
            HEIGHT - 73,
            anchor="w",
            text=PROJECT_BRAND,
            font=("Segoe UI", 14, "bold"),
            fill="#0a0314",
        )
        self._canvas.create_text(
            20,
            HEIGHT - 74,
            anchor="w",
            text=PROJECT_BRAND,
            font=("Segoe UI", 14, "bold"),
            fill="#e8dbfa",
        )

        # Top-right: creator credit and live version badge
        self._canvas.create_text(
            WIDTH - 20,
            HEIGHT - 74,
            anchor="e",
            text=f"Created by {CREATOR_NAME} · v{resolved_version}",
            font=("Segoe UI", 9, "bold"),
            fill="#d4c4ec",
        )

        # Bottom-left: application title (bold, with shadow)
        self._canvas.create_text(
            21,
            HEIGHT - 47,
            anchor="w",
            text=APP_TITLE,
            font=("Segoe UI", 15, "bold"),
            fill="#0a0314",
        )
        self._canvas.create_text(
            20,
            HEIGHT - 48,
            anchor="w",
            text=APP_TITLE,
            font=("Segoe UI", 15, "bold"),
            fill="#ffffff",
        )

        # Bottom-right: concise tool descriptor
        self._canvas.create_text(
            WIDTH - 20,
            HEIGHT - 48,
            anchor="e",
            text=TOOL_DESCRIPTOR,
            font=("Segoe UI", 8),
            fill="#bfaee0",
        )

        # Loading status line
        self._status_id = self._canvas.create_text(
            20,
            HEIGHT - 20,
            anchor="w",
            text="Starting...",
            font=("Segoe UI", 8),
            fill="#e8dbfa",
        )

        # Thin 4px progress bar at the bottom edge
        self._canvas.create_rectangle(
            0, HEIGHT - 4, WIDTH, HEIGHT, fill="#2b2240", outline=""
        )
        self._bar_id = self._canvas.create_rectangle(
            0, HEIGHT - 4, 0, HEIGHT, fill="#e7c46b", outline=""
        )

        self._window.update_idletasks()
        self.process_events()

    def _load_artwork(self) -> None:
        candidates = _discover_splash_images()
        random.shuffle(candidates)
        for path in candidates:
            if HAS_PIL:
                try:
                    with Image.open(path) as image:
                        # Skip conversion/resizing when artwork is already 600x400 RGB.
                        if image.size == (WIDTH, HEIGHT) and image.mode == "RGB":
                            self._photo = ImageTk.PhotoImage(image, master=self._window)
                        else:
                            fitted = ImageOps.fit(
                                image.convert("RGB"),
                                (WIDTH, HEIGHT),
                            )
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
            if not self._window.winfo_exists():
                self._closed = True
                return
            value = max(0.0, min(1.0, float(progress)))
            if message:
                self._canvas.itemconfigure(self._status_id, text=message)
            self._canvas.coords(self._bar_id, 0, HEIGHT - 4, int(WIDTH * value), HEIGHT)
            self._window.update_idletasks()
        except tk.TclError:
            self._closed = True

    def set_progress(self, val: float, msg: str = "") -> None:
        """Misora-compatible alias for updating progress and status text."""
        self.set_status(msg, val)

    def process_events(self) -> None:
        """Pump pending Tk UI events non-blockingly so the window stays responsive."""
        if self._closed or self._pumping:
            return
        self._pumping = True
        try:
            if not self._window.winfo_exists():
                self._closed = True
                return
            self._window.update_idletasks()
            dont_wait = getattr(_tkinter, "DONT_WAIT", 2) if _tkinter is not None else 2
            for _ in range(24):
                if self._closed or not self._window.winfo_exists():
                    break
                if not self._window.tk.dooneevent(dont_wait):
                    break
        except tk.TclError:
            self._closed = True
        except Exception:
            pass
        finally:
            self._pumping = False

    def close(self, callback: Callable[[], None] | None = None) -> None:
        """Destroy the splash window idempotently."""
        if self._closed:
            return
        self._closed = True
        try:
            if self._window.winfo_exists():
                self._window.destroy()
        except tk.TclError:
            pass
        if callable(callback):
            try:
                callback()
            except Exception:
                pass
