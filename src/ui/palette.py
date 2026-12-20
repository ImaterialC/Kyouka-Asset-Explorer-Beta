"""Shared GUI colors and tooltip warning classification."""
from __future__ import annotations

COLORS = {
    "bg": "#F6F3FB",
    "surface": "#FFFFFF",
    "surface_alt": "#EEE9F7",
    "input_bg": "#FCFAFF",
    "border": "#D8CDE9",
    "text": "#29243A",
    "muted": "#766D89",
    "accent": "#9474C8",
    "accent_hover": "#805FB8",
    "accent_soft": "#E5DDF4",
    "blue": "#BFD7F2",
    "navy": "#39334F",
    "gold": "#D7B45D",
    "success": "#2E6A4D",
    "warn": "#805812",
    "danger": "#B84F67",
    "danger_hover": "#A33F58",
    "skip": "#8B839A",
}


DANGER_TOOLTIP_COLORS = ("#FFF5F5", "#991B1B", "#DC2626")


def is_danger_tooltip(content: str, *, danger: bool = False) -> bool:
    return danger or content.lstrip().startswith("⚠")
