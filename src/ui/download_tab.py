"""Decoupled Download tab outer shell (preset list, scroll host, action bar).

Must remain free of ``src.gui``, ``src.config``, ``src.dataminer``, ``PIL``,
``pystray``, and ``UnityPy`` imports. Reuses ``src.ui.download_right_panel``
and ``src.ui.scroll_helper`` directly; all domain logic, state machines, and
side-effecting actions are injected by the caller.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping, Sequence
from tkinter import ttk
from typing import Any

from .download_right_panel import DownloadRightPanelWidgets, build_download_right_panel
from .palette import COLORS
from .scroll_helper import SubtreeScrollController, attach_subtree_mousewheel
from .tooltips import HoverTooltip

_WHEEL_BINDINGS: tuple[tuple[str, int | None, bool], ...] = (
    ("<MouseWheel>", None, False),
    ("<Shift-MouseWheel>", None, True),
    ("<Button-4>", -1, False),
    ("<Button-5>", 1, False),
    ("<Shift-Button-4>", -1, True),
    ("<Shift-Button-5>", 1, True),
)


def apply_preset_tree_rows(
    tree: Any,
    entries: Sequence[Mapping[str, Any]],
    tag_for_entry: Callable[[Mapping[str, Any]], str],
    *,
    preserve_selection: bool = False,
    previous_entries: Sequence[Mapping[str, Any]] = (),
    default_cdn: str = "CUSTOM",
    default_label: str = "Preset",
) -> None:
    """Rebuild ``preset_tree`` rows with ``iid=str(index)`` and optional ID reselection."""
    selected_entry_id: Any = None
    if preserve_selection:
        selected_id = tree.selection()
        if selected_id:
            try:
                selected_entry_id = previous_entries[int(selected_id[0])].get("id")
            except (IndexError, TypeError, ValueError):
                selected_entry_id = None

    children = tree.get_children()
    if children:
        tree.delete(*children)
    for index, preset in enumerate(entries):
        tree.insert(
            "",
            "end",
            iid=str(index),
            values=(
                preset.get("cdn", default_cdn),
                preset.get("label", preset.get("name", default_label)),
            ),
            tags=(tag_for_entry(preset),),
        )
    if selected_entry_id:
        for index, preset in enumerate(entries):
            if preset.get("id") == selected_entry_id:
                tree.selection_set(str(index))
                break


class DownloadTab:
    """Own the outer Download tab layout, scroll lifecycle, and action footer."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        preset_entries: Sequence[Mapping[str, Any]],
        tag_for_entry: Callable[[Mapping[str, Any]], str],
        preset_tooltip_text: Callable[[Any], str],
        on_preset_selected: Callable[[Any], None],
        on_preset_double_click: Callable[[Any], str | None],
        on_browse_explorer: Callable[[], None],
        on_save_preset: Callable[[], None],
        on_delete_preset: Callable[[], None],
        cdn_path_choices: Sequence[tuple[str, str]],
        bundle_content_options: Mapping[str, str],
        initial_filter_scope: str,
        initial_mode: str,
        on_apply_selected_preset: Callable[[], None],
        on_toggle_advanced: Callable[[], None],
        on_except_filter_edit: Callable[[], None],
        on_queue_resume: Callable[[], None],
        on_queue_clear: Callable[[], None],
        on_queue_return: Callable[[], None],
        on_manual_filter_edit: Callable[[], None],
        on_validate_filters: Callable[[], Any],
        on_content_profile_changed: Callable[[], None],
        on_quick_mode_changed: Callable[[], None],
        on_quick_conv_toggled: Callable[[], None],
        on_push_quick_settings: Callable[[], None],
        on_run_delta: Callable[[], None],
        on_run_cdb_local: Callable[[], None],
        on_flatten_toggled: Callable[[], None],
        on_preview: Callable[[], None],
        on_download: Callable[[], None],
        preview_tooltip_provider: Callable[[Any], str],
        download_tooltip_provider: Callable[[Any], str],
        on_filter_scope_changed: Callable[[], None] | None = None,
        bind_tooltip: Callable[[tk.Widget, Callable[[Any], str]], Any] | None = None,
        colors: Mapping[str, str] = COLORS,
    ) -> None:
        self._scroll_after_id: str | None = None
        self._refresh_after_id: str | None = None
        self._manifest_trace_id: str | None = None
        self._cdn_trace_id: str | None = None
        self._disposed = False

        def _attach_tooltip(widget: tk.Widget, provider: Callable[[Any], str]) -> Any:
            if bind_tooltip is not None:
                return bind_tooltip(widget, provider)
            return HoverTooltip(widget, provider, delay_ms=90)

        self.frame = ttk.Frame(parent, padding=8)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=1)

        self.targets_tab = ttk.Frame(self.frame, padding=6)
        self.targets_tab.grid(row=0, column=0, sticky="nsew")
        self.targets_tab.columnconfigure(0, weight=5)
        self.targets_tab.columnconfigure(1, weight=6)
        self.targets_tab.rowconfigure(0, weight=1)

        # Left pane: preset list and actions
        left = ttk.LabelFrame(
            self.targets_tab, text="Quick Target Presets — instant shortcuts", padding=6
        )
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)

        self.preset_tree = ttk.Treeview(
            left,
            columns=("cdn", "label"),
            show="headings",
            selectmode="browse",
        )
        self.preset_tree.heading("cdn", text="CDN Path")
        self.preset_tree.heading("label", text="Target Category")
        self.preset_tree.column("cdn", width=66, minwidth=58, anchor="center", stretch=False)
        self.preset_tree.column("label", width=235, minwidth=155, anchor="w", stretch=True)
        p_scroll = ttk.Scrollbar(
            left, orient="vertical", command=self.preset_tree.yview
        )
        self.preset_tree.configure(yscrollcommand=p_scroll.set)
        self.preset_tree.grid(row=0, column=0, sticky="nsew")
        p_scroll.grid(row=0, column=1, sticky="ns")

        self.preset_tree.tag_configure(
            "special_delta", background="#F4ECDC", foreground=colors["navy"]
        )
        self.preset_tree.tag_configure(
            "special_cdb", background="#E6EFFA", foreground=colors["navy"]
        )
        self.preset_tree.tag_configure(
            "saved_recipe", background=colors["surface_alt"], foreground=colors["text"]
        )
        self.preset_tree.tag_configure(
            "common_preset", background=colors["input_bg"], foreground=colors["text"]
        )
        self.populate_presets(
            preset_entries,
            tag_for_entry,
            default_cdn="CUSTOM",
            default_label="Saved preset",
        )
        self.preset_tree.bind("<<TreeviewSelect>>", on_preset_selected)
        self.preset_tree.bind("<Double-1>", on_preset_double_click)
        self._preset_tooltip = HoverTooltip(
            self.preset_tree, preset_tooltip_text, delay_ms=90
        )

        self.btn_browse_explorer = ttk.Button(
            left, text="Browse in Explorer…", command=on_browse_explorer
        )
        self.btn_browse_explorer.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        _attach_tooltip(
            self.btn_browse_explorer,
            lambda _event: "Browse individual CDN files without loading manifests automatically.",
        )

        preset_actions = ttk.Frame(left)
        preset_actions.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        for column in range(2):
            preset_actions.columnconfigure(column, weight=1)
        self.btn_save_preset = ttk.Button(
            preset_actions, text="Save Preset…", command=on_save_preset
        )
        self.btn_save_preset.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.btn_delete_preset = ttk.Button(
            preset_actions,
            text="Delete Preset",
            command=on_delete_preset,
            state="disabled",
        )
        self.btn_delete_preset.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        _attach_tooltip(
            self.btn_delete_preset,
            lambda _event: "⚠️ Delete the selected saved recipe. Built-in presets are kept.",
        )

        # Right pane: scrollable canvas hosting DownloadRightPanelWidgets
        right_host = ttk.Frame(self.targets_tab)
        right_host.grid(row=0, column=1, sticky="nsew")
        right_host.columnconfigure(0, weight=1)
        right_host.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(
            right_host, background=colors["bg"], highlightthickness=0, borderwidth=0
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar = ttk.Scrollbar(
            right_host, orient="vertical", command=self.canvas.yview
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.right_content = ttk.Frame(self.canvas)
        self._right_window = self.canvas.create_window(
            (0, 0), window=self.right_content, anchor="nw"
        )

        self.right_panel: DownloadRightPanelWidgets = build_download_right_panel(
            self.right_content,
            colors=colors,
            cdn_path_choices=cdn_path_choices,
            bundle_content_options=bundle_content_options,
            initial_filter_scope=initial_filter_scope,
            on_apply_selected_preset=on_apply_selected_preset,
            on_toggle_advanced=on_toggle_advanced,
            on_except_filter_edit=on_except_filter_edit,
            on_queue_resume=on_queue_resume,
            on_queue_clear=on_queue_clear,
            on_queue_return=on_queue_return,
            initial_mode=initial_mode,
            on_manual_filter_edit=on_manual_filter_edit,
            on_validate_filters=on_validate_filters,
            on_content_profile_changed=on_content_profile_changed,
            on_quick_mode_changed=on_quick_mode_changed,
            on_quick_conv_toggled=on_quick_conv_toggled,
            on_push_quick_settings=on_push_quick_settings,
            on_run_delta=on_run_delta,
            on_run_cdb_local=on_run_cdb_local,
            bind_tooltip=_attach_tooltip,
            on_flatten_toggled=on_flatten_toggled,
        )
        if on_filter_scope_changed is not None:
            self._manifest_trace_id = self.right_panel.manifest_filter_var.trace_add(
                "write", lambda *_: on_filter_scope_changed()
            )
            self._cdn_trace_id = self.right_panel.cdn_path_display_var.trace_add(
                "write", lambda *_: on_filter_scope_changed()
            )

        self.scroll_controller: SubtreeScrollController = attach_subtree_mousewheel(
            self.canvas,
            self.right_content,
            on_scroll=HoverTooltip.hide_all,
        )
        # Forward wheel events from preset_tree when Windows Tk focus sits on the tree
        # while the pointer hovers over the right panel.
        for sequence, direction, horizontal in _WHEEL_BINDINGS:
            if direction is None:
                self.preset_tree.bind(
                    sequence,
                    lambda event, horiz=horizontal: self.scroll_controller.route_external_wheel(
                        event, horizontal=horiz
                    ),
                    add="+",
                )
            else:
                self.preset_tree.bind(
                    sequence,
                    lambda event, d=direction, horiz=horizontal: self.scroll_controller.route_external_button_scroll(
                        event, direction=d, horizontal=horiz
                    ),
                    add="+",
                )

        self.right_content.bind("<Configure>", self.sync_scroll)
        self.canvas.bind("<Configure>", self._resize_content)
        self.canvas.bind("<Destroy>", self._on_destroy, add="+")
        self.frame.bind("<Destroy>", self._on_destroy, add="+")
        self._scroll_after_id = self.canvas.after_idle(self.sync_scroll)

        # Persistent bottom action bar
        self.action_bar = ttk.Frame(self.frame, style="Card.TFrame", padding=(10, 8))
        self.action_bar.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        self.action_bar.columnconfigure(0, weight=1)
        action_summary = ttk.Frame(self.action_bar, style="Card.TFrame")
        action_summary.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        action_summary.columnconfigure(0, weight=1)
        self.action_target_summary_var = tk.StringVar(
            master=self.frame, value="Targets: preparing filter summary..."
        )
        self.action_preview_summary_var = tk.StringVar(
            master=self.frame, value="Preview: not generated for the current filters."
        )
        self.action_target_summary_label = ttk.Label(
            action_summary,
            textvariable=self.action_target_summary_var,
            style="Section.TLabel",
        )
        self.action_target_summary_label.grid(row=0, column=0, sticky="w")
        self.action_preview_summary_label = ttk.Label(
            action_summary,
            textvariable=self.action_preview_summary_var,
            style="Muted.TLabel",
        )
        self.action_preview_summary_label.grid(row=1, column=0, sticky="w", pady=(3, 0))

        self.action_buttons = ttk.Frame(self.action_bar, style="Card.TFrame")
        self.action_buttons.grid(row=0, column=1, sticky="e")
        self.action_bar.bind("<Configure>", self._wrap_footer)
        self.action_buttons.bind("<Configure>", self._wrap_footer)

        self.btn_preview = ttk.Button(
            self.action_buttons,
            text="Preview Targets",
            command=on_preview,
        )
        self.btn_preview.grid(row=0, column=0, padx=(0, 8))
        self.btn_download = ttk.Button(
            self.action_buttons,
            text="Start Download",
            style="Primary.TButton",
            command=on_download,
        )
        self.btn_download.grid(row=0, column=1)
        _attach_tooltip(self.btn_preview, preview_tooltip_provider)
        _attach_tooltip(self.btn_download, download_tooltip_provider)

    def _wrap_footer(self, _event: Any = None) -> None:
        try:
            width = max(
                200,
                self.action_bar.winfo_width() - self.action_buttons.winfo_reqwidth() - 36,
            )
            for label in (
                self.action_target_summary_label,
                self.action_preview_summary_label,
            ):
                if int(label.cget("wraplength") or 0) != width:
                    label.configure(wraplength=width)
        except tk.TclError:
            return

    def sync_scroll(self, _event: Any = None) -> None:
        """Recompute right-panel scrollregion, wraplengths, scrollbar, and top reset."""
        try:
            if not self.canvas.winfo_exists() or not self.right_content.winfo_exists():
                return
            bbox = self.canvas.bbox("all")
            if bbox is not None:
                self.canvas.configure(scrollregion=bbox)
            canvas_width = self.canvas.winfo_width()
            if canvas_width > 1:
                self.right_panel.update_wraplengths(canvas_width)
            needs_scroll = (
                self.right_content.winfo_reqheight() > self.canvas.winfo_height() + 2
            )
            if needs_scroll and not self.scrollbar.winfo_ismapped():
                self.scrollbar.grid(row=0, column=1, sticky="ns")
            elif not needs_scroll:
                if self.scrollbar.winfo_ismapped():
                    self.scrollbar.grid_remove()
                self.canvas.yview_moveto(0.0)
        except tk.TclError:
            return

    def _resize_content(self, event: Any) -> None:
        try:
            if not self.canvas.winfo_exists():
                return
            width = max(1, int(event.width))
            self.canvas.itemconfigure(self._right_window, width=width)
            self.right_panel.update_wraplengths(width)
            if self._scroll_after_id is not None:
                try:
                    self.canvas.after_cancel(self._scroll_after_id)
                except (tk.TclError, AttributeError):
                    pass
            self._scroll_after_id = self.canvas.after_idle(self.sync_scroll)
        except tk.TclError:
            return

    def schedule_refresh(
        self,
        *,
        on_after_refresh: Callable[[tk.Canvas], None] | None = None,
    ) -> None:
        """Schedule an idle scroll, bindtag, and optional tooltip refresh."""
        if self._disposed:
            return
        if self._refresh_after_id is not None:
            try:
                self.canvas.after_cancel(self._refresh_after_id)
            except (tk.TclError, AttributeError):
                pass
            self._refresh_after_id = None

        def _refresh() -> None:
            self._refresh_after_id = None
            try:
                if self._disposed or not self.canvas.winfo_exists():
                    return
                self.sync_scroll()
                self.scroll_controller.tag_subtree()
                if on_after_refresh is not None:
                    on_after_refresh(self.canvas)
            except tk.TclError:
                return

        try:
            if not self.canvas.winfo_exists():
                return
            self._refresh_after_id = self.canvas.after_idle(_refresh)
        except (tk.TclError, AttributeError):
            self._refresh_after_id = None

    def populate_presets(
        self,
        entries: Sequence[Mapping[str, Any]],
        tag_for_entry: Callable[[Mapping[str, Any]], str],
        *,
        preserve_selection: bool = False,
        previous_entries: Sequence[Mapping[str, Any]] = (),
        default_cdn: str = "CUSTOM",
        default_label: str = "Preset",
    ) -> None:
        """Rebuild the preset Treeview rows using the shared helper."""
        apply_preset_tree_rows(
            self.preset_tree,
            entries,
            tag_for_entry,
            preserve_selection=preserve_selection,
            previous_entries=previous_entries,
            default_cdn=default_cdn,
            default_label=default_label,
        )

    def _on_destroy(self, event: Any = None) -> None:
        widget = getattr(event, "widget", None)
        if widget not in (None, self.frame, self.canvas):
            return
        self.dispose()

    def dispose(self) -> None:
        """Cancel pending idle handles, detach traces, and clean up scrolling."""
        if self._disposed:
            return
        self._disposed = True
        for attr in ("_refresh_after_id", "_scroll_after_id"):
            pending = getattr(self, attr, None)
            if pending is not None:
                try:
                    self.canvas.after_cancel(pending)
                except (tk.TclError, AttributeError):
                    pass
                setattr(self, attr, None)
        if self._manifest_trace_id is not None:
            try:
                self.right_panel.manifest_filter_var.trace_remove(
                    "write", self._manifest_trace_id
                )
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._manifest_trace_id = None
        if self._cdn_trace_id is not None:
            try:
                self.right_panel.cdn_path_display_var.trace_remove(
                    "write", self._cdn_trace_id
                )
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._cdn_trace_id = None
        self.scroll_controller.cleanup()
