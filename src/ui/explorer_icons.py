"""Programmatic stdlib-only 6-icon generator and DPI metrics for the 2-pane Explorer.

Zero Pillow / PIL imports, zero ``src.gui`` imports, zero binary image assets.
All icon geometry and DPI calculations are pure data/functions so headless CI
can validate pixel bounds and WCAG contrast without requiring a live Tk display.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from typing import Any

EXPLORER_ICON_KEYS: tuple[str, ...] = (
    "folder",
    "unity_bundle",
    "audio",
    "video",
    "cdb_raw",
    "generic",
)

ICON_GRID_SIZE = 16.0
MIN_ICON_PX = 16
MAX_ICON_PX = 48
STANDARD_TK_SCALING = 96.0 / 72.0  # 1.3333... px/pt at 96 DPI (100%)

# (x0, y0, x1, y1, "#RRGGBB") in painter's order on a 16x16 logical grid.
IconRect = tuple[float, float, float, float, str]

ICON_BORDER_COLORS: dict[str, str] = {
    "folder": "#3A2606",
    "unity_bundle": "#1C2630",
    "audio": "#0D382E",
    "video": "#22222E",
    "cdb_raw": "#4A1410",
    "generic": "#2C2C34",
}

ICON_SPECS: dict[str, tuple[IconRect, ...]] = {
    # Amber folder with tab and 1px dark-ink outer border.
    "folder": (
        (1, 2, 7, 5, "#3A2606"),
        (1, 4, 15, 14, "#3A2606"),
        (2, 3, 6, 5, "#F4CA73"),
        (2, 5, 14, 13, "#E8B04B"),
        (2, 5, 14, 6, "#F4CA73"),
    ),
    # Slate Unity AssetBundle cube with light top face and 1px dark-ink border.
    "unity_bundle": (
        (2, 1, 14, 15, "#1C2630"),
        (3, 2, 13, 6, "#8FA6BF"),
        (3, 6, 8, 14, "#3B4A5A"),
        (8, 6, 13, 14, "#546980"),
        (7, 6, 9, 14, "#1C2630"),
        (3, 6, 13, 7, "#1C2630"),
    ),
    # Teal audio tile with crisp white eighth-note glyph and 1px dark-ink border.
    "audio": (
        (1, 1, 15, 15, "#0D382E"),
        (2, 2, 14, 14, "#1F8A70"),
        (6, 4, 12, 6, "#FFFFFF"),
        (6, 5, 8, 11, "#FFFFFF"),
        (10, 5, 12, 10, "#FFFFFF"),
        (4, 10, 8, 12, "#FFFFFF"),
        (8, 9, 12, 11, "#FFFFFF"),
    ),
    # Dark film-strip video tile with white sprockets and play indicator.
    "video": (
        (1, 2, 15, 14, "#22222E"),
        (2, 3, 14, 13, "#2D2D3A"),
        (3, 4, 4, 5, "#FFFFFF"),
        (3, 7, 4, 8, "#FFFFFF"),
        (3, 10, 4, 11, "#FFFFFF"),
        (12, 4, 13, 5, "#FFFFFF"),
        (12, 7, 13, 8, "#FFFFFF"),
        (12, 10, 13, 11, "#FFFFFF"),
        (6, 5, 8, 11, "#FFFFFF"),
        (8, 6, 10, 10, "#FFFFFF"),
        (10, 7, 11, 9, "#FFFFFF"),
    ),
    # Crimson raw CDB database cylinder with high-contrast white padlock badge.
    "cdb_raw": (
        (1, 1, 15, 15, "#4A1410"),
        (2, 2, 14, 5, "#D96B60"),
        (2, 5, 14, 14, "#B03A2E"),
        (2, 5, 14, 6, "#4A1410"),
        # Padlock shackle & body badge
        (6, 6, 10, 9, "#FFFFFF"),
        (7, 7, 9, 9, "#B03A2E"),
        (5, 8, 11, 13, "#FFFFFF"),
        (7, 10, 9, 12, "#4A1410"),
    ),
    # Crisp white document page with folded corner and 1px dark-ink border.
    "generic": (
        (2, 1, 14, 15, "#2C2C34"),
        (3, 2, 13, 14, "#FFFFFF"),
        (10, 2, 13, 5, "#D4D4DC"),
        (9, 2, 10, 6, "#2C2C34"),
        (9, 5, 13, 6, "#2C2C34"),
        (5, 8, 11, 9, "#6E6E78"),
        (5, 11, 10, 12, "#6E6E78"),
    ),
}


def compute_icon_px(tk_scaling: float) -> int:
    """Compute startup-DPI icon pixel size (16/20/24 at 100%/125%/150% DPI)."""
    try:
        scaling = float(tk_scaling)
    except (TypeError, ValueError):
        scaling = STANDARD_TK_SCALING
    if scaling <= 0:
        scaling = STANDARD_TK_SCALING
    px = int(round(16.0 * scaling / STANDARD_TK_SCALING))
    return max(MIN_ICON_PX, min(MAX_ICON_PX, px))


def compute_explorer_rowheight(linespace: int, icon_px: int) -> int:
    """Compute DPI-safe Treeview rowheight so icons and text never clip."""
    safe_linespace = max(1, int(linespace))
    safe_icon = max(MIN_ICON_PX, int(icon_px))
    return max(safe_linespace + 6, safe_icon + 6)


def resolve_treeview_font_linespace(widget: Any, style: Any | None = None) -> int:
    """Read the effective Treeview font linespace safely, handling empty font lookups."""
    candidates: list[Any] = []
    if style is not None:
        for style_name in ("Explorer.Treeview", "Treeview"):
            try:
                spec = style.lookup(style_name, "font")
                if spec is not None and str(spec).strip():
                    candidates.append(spec)
            except (tk.TclError, AttributeError):
                continue
    candidates.append("TkDefaultFont")

    for spec in candidates:
        try:
            if isinstance(spec, str) and spec in tkfont.names(root=widget):
                fobj = tkfont.nametofont(spec, root=widget)
            else:
                fobj = tkfont.Font(root=widget, font=spec)
            ls = int(fobj.metrics("linespace"))
            if ls > 0:
                return ls
        except (tk.TclError, AttributeError, ValueError, RuntimeError):
            continue
    return 16


def scale_rect(rect: IconRect, px: int) -> tuple[int, int, int, int]:
    """Scale a 16-unit icon rectangle to ``px`` pixels with strict >=1px strokes."""
    size = max(1, int(px))
    factor = float(size) / ICON_GRID_SIZE
    x0 = max(0, min(size - 1, int(round(rect[0] * factor))))
    y0 = max(0, min(size - 1, int(round(rect[1] * factor))))
    x1 = max(x0 + 1, min(size, int(round(rect[2] * factor))))
    y1 = max(y0 + 1, min(size, int(round(rect[3] * factor))))
    return (x0, y0, x1, y1)


def rasterize_icon_grid(key: str, px: int) -> list[list[str | None]]:
    """Pure headless rasterizer mirroring ``build_icon_images`` for unit testing."""
    size = max(1, int(px))
    grid: list[list[str | None]] = [[None for _ in range(size)] for _ in range(size)]
    for rect in ICON_SPECS[key]:
        x0, y0, x1, y1 = scale_rect(rect, size)
        color = rect[4]
        for y in range(y0, y1):
            row = grid[y]
            for x in range(x0, x1):
                row[x] = color
    return grid


def build_icon_images(master: Any, px: int) -> dict[str, tk.PhotoImage]:
    """Lazily build per-instance stdlib ``tk.PhotoImage`` icons for a real Tk master."""
    if not isinstance(master, tk.Misc):
        return {}
    size = max(MIN_ICON_PX, min(MAX_ICON_PX, int(px)))
    images: dict[str, tk.PhotoImage] = {}
    for key in EXPLORER_ICON_KEYS:
        img = tk.PhotoImage(master=master, width=size, height=size)
        for rect in ICON_SPECS[key]:
            x0, y0, x1, y1 = scale_rect(rect, size)
            img.put(rect[4], to=(x0, y0, x1, y1))
        images[key] = img
    return images


__all__ = [
    "EXPLORER_ICON_KEYS",
    "ICON_BORDER_COLORS",
    "ICON_GRID_SIZE",
    "ICON_SPECS",
    "IconRect",
    "MAX_ICON_PX",
    "MIN_ICON_PX",
    "STANDARD_TK_SCALING",
    "build_icon_images",
    "compute_explorer_rowheight",
    "compute_icon_px",
    "rasterize_icon_grid",
    "resolve_treeview_font_linespace",
    "scale_rect",
]
