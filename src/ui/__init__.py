"""Modular Tkinter/ttk panel builders and controllers for Kyouka Asset Explorer.

Modules in this package must remain decoupled from ``src/gui.py`` and accept
explicit callbacks and pure capability profiles instead.
"""
from __future__ import annotations

from .completion_dialog import (
    DEFAULT_DONE_GIF_PATH,
    DownloadCompleteDialog,
    MAX_GIF_FRAMES,
    build_completion_header,
    format_elapsed_duration,
    resolve_completion_output_dir,
)
from .download_right_panel import DownloadRightPanelWidgets, build_download_right_panel
from .metadata_footer import (
    METADATA_EXPORT_DESCRIPTIONS,
    METADATA_EXPORT_LABELS,
    MetadataFooterWidgets,
    build_metadata_footer,
)
from .tray_controller import (
    CLOSE_ACTION_CANCEL_AND_EXIT,
    CLOSE_ACTION_EXIT,
    CLOSE_ACTION_MINIMIZE_TO_TRAY,
    CLOSE_ACTION_PROMPT_BUSY,
    DEFAULT_TRAY_ICON_PATH,
    TRAY_ACTION_QUIT,
    TRAY_ACTION_RESTORE,
    TrayController,
    flash_window,
    resolve_close_action,
    resolve_completion_attention,
)

__all__ = [
    "CLOSE_ACTION_CANCEL_AND_EXIT",
    "CLOSE_ACTION_EXIT",
    "CLOSE_ACTION_MINIMIZE_TO_TRAY",
    "CLOSE_ACTION_PROMPT_BUSY",
    "DEFAULT_DONE_GIF_PATH",
    "DEFAULT_TRAY_ICON_PATH",
    "DownloadCompleteDialog",
    "DownloadRightPanelWidgets",
    "MAX_GIF_FRAMES",
    "METADATA_EXPORT_DESCRIPTIONS",
    "METADATA_EXPORT_LABELS",
    "MetadataFooterWidgets",
    "TRAY_ACTION_QUIT",
    "TRAY_ACTION_RESTORE",
    "TrayController",
    "build_completion_header",
    "build_download_right_panel",
    "build_metadata_footer",
    "flash_window",
    "format_elapsed_duration",
    "resolve_close_action",
    "resolve_completion_attention",
    "resolve_completion_output_dir",
]
