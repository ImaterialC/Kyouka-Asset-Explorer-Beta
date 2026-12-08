"""Modular Tkinter/ttk panel builders and controllers for Kyouka Asset Explorer.

Modules in this package must remain decoupled from ``src/gui.py`` and accept
explicit callbacks and pure capability profiles instead.
"""
from __future__ import annotations

from .completion_dialog import (
    DEFAULT_DONE_GIF_PATH,
    DownloadCompleteDialog,
    MAX_GIF_FRAMES,
    MAX_GIF_SIZE,
    build_completion_header,
    compute_gif_budget,
    format_elapsed_duration,
    resolve_completion_output_dir,
)
from .download_right_panel import DownloadRightPanelWidgets, build_download_right_panel
from .explorer_tab import (
    DEFAULT_CHILDREN_PAGE_SIZE,
    ExplorerTabWidgets,
    LOAD_MORE_PREFIX,
    PLACEHOLDER_PREFIX,
    build_bordered_tree_frame,
    build_explorer_tab,
    is_sentinel_iid,
    parse_load_more_iid,
)
from .metadata_footer import (
    METADATA_EXPORT_DESCRIPTIONS,
    METADATA_EXPORT_LABELS,
    MetadataFooterWidgets,
    build_metadata_footer,
)
from .progress_telemetry import (
    ANIM_INTERVAL_MS,
    ConnectionSignalCanvas,
    DEFAULT_GRADIENT_SEGMENTS,
    GRADIENT_STOPS,
    GradientProgressBar,
    ProgressBarFacade,
    ProgressTelemetryFooter,
    SIGNAL_BAR_COLORS,
    build_gradient_palette,
    build_progress_telemetry_footer,
    format_compact_bytes,
)
from .scroll_helper import (
    DEFAULT_IDLE_RESET_SECONDS,
    DEFAULT_SCROLL_STEP_PX,
    DEFAULT_UNITS_PER_NOTCH,
    SubtreeScrollController,
    attach_subtree_mousewheel,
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
    "ANIM_INTERVAL_MS",
    "CLOSE_ACTION_CANCEL_AND_EXIT",
    "CLOSE_ACTION_EXIT",
    "CLOSE_ACTION_MINIMIZE_TO_TRAY",
    "CLOSE_ACTION_PROMPT_BUSY",
    "ConnectionSignalCanvas",
    "DEFAULT_CHILDREN_PAGE_SIZE",
    "DEFAULT_DONE_GIF_PATH",
    "DEFAULT_GRADIENT_SEGMENTS",
    "DEFAULT_IDLE_RESET_SECONDS",
    "DEFAULT_SCROLL_STEP_PX",
    "DEFAULT_TRAY_ICON_PATH",
    "DEFAULT_UNITS_PER_NOTCH",
    "DownloadCompleteDialog",
    "DownloadRightPanelWidgets",
    "ExplorerTabWidgets",
    "GRADIENT_STOPS",
    "GradientProgressBar",
    "LOAD_MORE_PREFIX",
    "MAX_GIF_FRAMES",
    "MAX_GIF_SIZE",
    "METADATA_EXPORT_DESCRIPTIONS",
    "METADATA_EXPORT_LABELS",
    "MetadataFooterWidgets",
    "PLACEHOLDER_PREFIX",
    "ProgressBarFacade",
    "ProgressTelemetryFooter",
    "SIGNAL_BAR_COLORS",
    "SubtreeScrollController",
    "TRAY_ACTION_QUIT",
    "TRAY_ACTION_RESTORE",
    "TrayController",
    "attach_subtree_mousewheel",
    "build_bordered_tree_frame",
    "build_completion_header",
    "build_download_right_panel",
    "build_explorer_tab",
    "build_gradient_palette",
    "build_metadata_footer",
    "build_progress_telemetry_footer",
    "compute_gif_budget",
    "flash_window",
    "format_compact_bytes",
    "is_sentinel_iid",
    "parse_load_more_iid",
    "format_elapsed_duration",
    "resolve_close_action",
    "resolve_completion_attention",
    "resolve_completion_output_dir",
]
