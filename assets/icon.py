#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Kyouka Asset Explorer application icon.

The default icon is generated locally with Pillow, so the application has a
recognizable icon even when no user-supplied artwork is present. A custom
assets/kyouka.ico file takes precedence when supplied by the project owner.
"""
from __future__ import annotations

import tempfile
import tkinter as tk
from pathlib import Path

ASSET_DIR = Path(__file__).resolve().parent
CUSTOM_ICON = ASSET_DIR / "kyouka.ico"
_ICON_REF: tk.PhotoImage | None = None


def _create_icon_image(size: int = 256):
    from PIL import Image, ImageDraw

    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    scale = size / 256

    def p(value: int) -> int:
        return int(round(value * scale))

    # Soft lavender tile with a thin navy outline.
    draw.rounded_rectangle(
        (p(8), p(8), p(248), p(248)),
        radius=p(56),
        fill="#E9E2F5",
        outline="#514866",
        width=max(1, p(5)),
    )
    # Layered asset cards.
    draw.rounded_rectangle(
        (p(48), p(64), p(178), p(196)),
        radius=p(18),
        fill="#BFD7F2",
        outline="#514866",
        width=max(1, p(5)),
    )
    draw.rounded_rectangle(
        (p(78), p(82), p(208), p(214)),
        radius=p(18),
        fill="#FFFFFF",
        outline="#514866",
        width=max(1, p(5)),
    )
    # File glyph and asset tile grid.
    draw.rounded_rectangle(
        (p(101), p(111), p(185), p(185)),
        radius=p(10),
        fill="#DCD1EE",
        outline="#76658F",
        width=max(1, p(3)),
    )
    for x, y in ((116, 126), (145, 126), (116, 155), (145, 155)):
        draw.rounded_rectangle(
            (p(x), p(y), p(x + 15), p(y + 15)),
            radius=p(3),
            fill="#514866",
        )
    # Gold discovery star.
    cx, cy = p(196), p(58)
    outer, inner = p(26), p(11)
    points = []
    for i in range(10):
        import math

        angle = -math.pi / 2 + i * math.pi / 5
        radius = outer if i % 2 == 0 else inner
        points.append((cx + int(math.cos(angle) * radius), cy + int(math.sin(angle) * radius)))
    draw.polygon(points, fill="#E7C46B", outline="#514866")
    return image


def apply_window_icon(window: tk.Misc) -> None:
    """Apply a crisp multi-size icon quickly while retaining Tk image references."""
    global _ICON_REF
    is_win32 = False
    try:
        is_win32 = window.tk.call("tk", "windowingsystem") == "win32"
    except Exception:
        is_win32 = False

    # Fast path on Windows: apply the prebuilt .ico directly without re-encoding.
    if is_win32 and CUSTOM_ICON.is_file():
        try:
            window.iconbitmap(default=str(CUSTOM_ICON))
            return
        except Exception:
            pass

    try:
        from PIL import Image, ImageTk

        if CUSTOM_ICON.is_file():
            with Image.open(CUSTOM_ICON) as opened:
                image = opened.convert("RGBA")
        else:
            image = _create_icon_image()
        _ICON_REF = ImageTk.PhotoImage(
            image.resize((64, 64), Image.Resampling.LANCZOS),
            master=window,
        )
        window.iconphoto(True, _ICON_REF)
        if is_win32:
            icon_path = Path(tempfile.gettempdir()) / "kyouka_asset_explorer_icon.ico"
            if not icon_path.is_file():
                image.save(
                    icon_path,
                    format="ICO",
                    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
                )
            window.iconbitmap(default=str(icon_path))
        setattr(window, "_kyouka_icon_ref", _ICON_REF)
        return
    except Exception:
        pass

    # Last-resort fallback for installations where Pillow is unavailable.
    try:
        icon = tk.PhotoImage(width=32, height=32, master=window)
        icon.put("#E9E2F5", to=(0, 0, 32, 32))
        for x in range(8, 24):
            for y in range(9, 25):
                if x in (8, 23) or y in (9, 24):
                    icon.put("#514866", (x, y))
                elif (x // 5 + y // 5) % 2 == 0:
                    icon.put("#BFD7F2", (x, y))
        window.iconphoto(True, icon)
        setattr(window, "_kyouka_icon_ref", icon)
    except Exception:
        pass
