"""Modular Tkinter/ttk 2-pane Windows-Explorer-style CDN Explorer tab (Wave 5C, #161).

This module must never import ``src/gui.py`` or ``PIL``. It communicates strictly
through injected callbacks, pure icon specs in ``src/ui/explorer_icons.py``, and
the pure headless ``src/cdn_explorer_tree.py`` model.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Literal, Sequence

from ..cdn_explorer_tree import (
    CHECK_MARKERS,
    CdnExplorerTree,
    ExplorerFilterResult,
    ExplorerHandoffPlan,
    ExplorerItemPage,
    ItemSortKey,
    MAX_ITEM_PAGE_SIZE,
    ROOT_ALL_ID,
    build_explorer_handoff_plan,
    format_bytes,
    icon_key_for_target,
)
from ..intent_resolver import (
    CharacterVariantInfo,
    FACET_ORDER,
    FACET_SPECS,
    FacetKey,
    detect_query_facet,
)
from .explorer_icons import (
    STANDARD_TK_SCALING,
    build_icon_images,
    compute_explorer_rowheight,
    compute_icon_px,
    resolve_treeview_font_linespace,
)

DEFAULT_CHILDREN_PAGE_SIZE = MAX_ITEM_PAGE_SIZE
BACK_STACK_LIMIT = 50
BREADCRUMB_SLOT_COUNT = 4
BREADCRUMB_MAX_LABEL_CHARS = 15
SEARCH_DEBOUNCE_MS = 150
DEFAULT_EXPLORER_BORDER_COLOR = "#D8CDE9"
DEFAULT_EXPLORER_SURFACE_COLOR = "#FFFFFF"
DEFAULT_EXPLORER_ACCENT_COLOR = "#9474C8"
DEFAULT_LEFT_PANE_MIN_PX = 216
DEFAULT_RIGHT_PANE_MIN_PX = 320
DEFAULT_SASH_WIDTH_PX = 6
MAX_VARIANT_CHIPS = 10
MAX_CHIP_WRAP_ROWS = 4
DEFAULT_INITIAL_BANNER_WRAPLENGTH = 420
DEFAULT_CHIP_GAP_PX = 4

# Deprecated since Wave 5C (1.0.112): kept exported for backward compatibility only.
# The 2-pane Explorer never materializes placeholder or load-more sentinel rows.
PLACEHOLDER_PREFIX = "__placeholder__:"
LOAD_MORE_PREFIX = "__more__:"

ScopeMode = Literal["folder", "narrowed", "global"]
FilterOrigin = Literal["query", "facet_chip", "variant_chip", "refresh"]

_TYPE_DISPLAY_LABELS: dict[str, str] = {
    "unity_bundle": "Unity3D",
    "audio": "Audio",
    "video": "Video",
    "cdb_raw": "CDB Raw",
    "generic": "File",
}

_RIGHT_BASE_HEADINGS: dict[str, str] = {
    "#0": "Name / Path",
    "size": "Size",
    "type": "Type",
    "manifest": "Manifest",
    "folder": "Folder / Group",
}

_RIGHT_HEADING_TOOLTIPS: dict[str, str] = {
    "#0": "Click to sort files by display name (or raw CDN path when Raw CDN Path is checked).",
    "#1": "Click to sort files by byte size.",
    "#2": "Click to sort files by asset type (Unity3D, Audio, Video, CDB Raw, File).",
    "#3": "Click to sort files by CDN manifest name.",
    "#4": "Click to sort files by virtual CDN folder group.",
}

_LEFT_HEADING_TOOLTIPS: dict[str, str] = {
    "#0": "Virtual CDN folder hierarchy. Click any folder to browse its files in the right pane.",
    "#1": "Selection state ([ ], [-], [x]). Click this column to check or uncheck all matching files in a folder.",
    "#2": "Total or filter-matched file count inside each folder.",
}


def compute_banner_wraplength(width: int) -> int:
    """Compute dynamic alias-banner wraplength that never exceeds container width."""
    return max(1, int(width) - 36)


def compute_chip_grid_layout(
    chip_widths: Sequence[int],
    max_width: int,
    *,
    gap_px: int = DEFAULT_CHIP_GAP_PX,
    max_rows: int = MAX_CHIP_WRAP_ROWS,
) -> tuple[tuple[int, int], ...]:
    """Compute deterministic wrapped ``(row_idx, col_idx)`` placements for chip buttons."""
    if not chip_widths:
        return ()
    limit = max(1, int(max_width))
    gap = max(0, int(gap_px))
    row_cap = max(1, int(max_rows))
    placements: list[tuple[int, int]] = []
    row = 0
    col = 0
    cursor_x = 0
    for raw_w in chip_widths:
        w = max(1, int(raw_w))
        needed = w if col == 0 else (cursor_x + gap + w)
        if col > 0 and needed > limit and row + 1 < row_cap:
            row += 1
            col = 0
            cursor_x = 0
        placements.append((row, col))
        cursor_x = w if col == 0 else (cursor_x + gap + w)
        col += 1
    return tuple(placements)


def truncate_breadcrumb_label(
    text: str,
    max_chars: int = BREADCRUMB_MAX_LABEL_CHARS,
) -> str:
    """Truncate a visible breadcrumb segment label while preserving full tooltip text."""
    clean = str(text or "")
    limit = int(max_chars)
    if limit <= 0:
        return ""
    if len(clean) <= limit:
        return clean
    if limit <= 3:
        return clean[:limit]
    return f"{clean[: limit - 3].rstrip()}..."


def compute_initial_sash(
    width: int,
    left_min: int = DEFAULT_LEFT_PANE_MIN_PX,
    right_min: int = DEFAULT_RIGHT_PANE_MIN_PX,
    sash_width: int = DEFAULT_SASH_WIDTH_PX,
) -> int:
    """Compute initial horizontal sash x-offset, degrading proportionally on narrow widths."""
    w = max(2, int(width))
    lm = max(1, int(left_min))
    rm = max(1, int(right_min))
    sw = max(0, int(sash_width))
    target = int(round(w * 0.28))
    if w < lm + rm + sw:
        return max(1, min(w - 1, target))
    max_x = w - rm - sw
    return max(lm, min(target, max_x))


def _scale_px(base_px: int, tk_scaling: float) -> int:
    try:
        scaling = float(tk_scaling)
    except (TypeError, ValueError):
        scaling = STANDARD_TK_SCALING
    if scaling <= 0:
        scaling = STANDARD_TK_SCALING
    return max(1, int(round(float(base_px) * scaling / STANDARD_TK_SCALING)))


def build_bordered_tree_frame(
    parent: tk.Misc,
    *,
    border_color: str = DEFAULT_EXPLORER_BORDER_COLOR,
    surface_color: str = DEFAULT_EXPLORER_SURFACE_COLOR,
) -> tk.Frame:
    """Wrap a Treeview and its scrollbars in a crisp 1px contrast-bordered tk.Frame."""
    frame = tk.Frame(
        parent,
        bg=surface_color,
        bd=0,
        highlightthickness=1,
        highlightbackground=border_color,
        highlightcolor=border_color,
    )
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(0, weight=1)
    return frame


def is_sentinel_iid(iid: str) -> bool:
    """Deprecated (1.0.112): return True if ``iid`` carries a legacy sentinel prefix."""
    text = str(iid or "")
    return text.startswith(PLACEHOLDER_PREFIX) or text.startswith(LOAD_MORE_PREFIX)


def parse_load_more_iid(iid: str) -> tuple[str, int] | None:
    """Deprecated (1.0.112): decode a legacy ``__more__:<parent_id>:<offset>`` sentinel."""
    text = str(iid or "")
    if not text.startswith(LOAD_MORE_PREFIX):
        return None
    body = text[len(LOAD_MORE_PREFIX) :]
    parent_id, sep, raw_offset = body.rpartition(":")
    if not sep or not parent_id:
        return None
    try:
        offset = int(raw_offset)
    except ValueError:
        return None
    if offset < 0:
        return None
    return parent_id, offset


@dataclass
class ExplorerTabWidgets:
    """Widgets and headless-testable controller state for the 2-pane Explorer tab."""

    container: Any
    btn_load_manifests: Any
    btn_refresh_manifests: Any
    truth_version_var: Any
    truth_version_label: Any
    search_var: Any
    search_entry: Any
    btn_clear_search: Any
    raw_path_var: Any
    raw_path_check: Any
    btn_expand_groups: Any
    btn_collapse_all: Any
    btn_clear_selection: Any
    alias_banner_var: Any
    alias_banner_label: Any
    tree: Any  # Right-pane item list Treeview (kept name for compatibility)
    selection_summary_var: Any
    selection_summary_label: Any
    btn_send_to_download: Any
    on_load_manifests: Callable[[bool], None]
    on_send_selection: Callable[[ExplorerHandoffPlan], None]
    resolve_alias_catalog: Callable[[], Any] | None = None
    resolve_intent_resolver: Callable[[], Any] | None = None
    on_open_alias_inspector: Callable[[], None] | None = None
    on_edit_user_aliases: Callable[[], None] | None = None
    page_size: int = DEFAULT_CHILDREN_PAGE_SIZE
    is_busy: Callable[[], bool] | None = None
    btn_toggle_check: Any = None
    alias_banner_frame: Any = None
    btn_alias_inspector: Any = None
    btn_edit_aliases: Any = None
    chip_toolbar_frame: Any = None
    what_chip_container: Any = None
    what_row_frames: tuple[Any, ...] = ()
    what_chip_buttons: dict[FacetKey, Any] = field(default_factory=dict)
    variant_chip_container: Any = None
    variant_row_frames: tuple[Any, ...] = ()
    variant_all_button: Any = None
    variant_chip_buttons: tuple[Any, ...] = ()
    variant_overflow_label: Any = None
    variant_overflow_var: Any = None
    tree_frame: Any = None  # Right-pane bordered tk.Frame
    folder_tree: Any = None  # Left-pane folder Treeview
    folder_tree_frame: Any = None  # Left-pane bordered tk.Frame
    paned: Any = None
    btn_back: Any = None
    btn_up: Any = None
    breadcrumb_var: Any = None
    breadcrumb_buttons: tuple[Any, ...] = ()
    breadcrumb_separators: tuple[Any, ...] = ()
    breadcrumb_search_label: Any = None
    right_header_var: Any = None
    right_header_label: Any = None
    pager_frame: Any = None
    btn_first_page: Any = None
    btn_prev_page: Any = None
    btn_next_page: Any = None
    btn_last_page: Any = None
    page_status_var: Any = None
    page_status_label: Any = None
    left_min_px: int = DEFAULT_LEFT_PANE_MIN_PX
    right_min_px: int = DEFAULT_RIGHT_PANE_MIN_PX
    sash_width_px: int = DEFAULT_SASH_WIDTH_PX
    icon_px: int = 16
    rowheight_px: int = 24
    _icon_images: dict[str, Any] = field(default_factory=dict)

    model: CdnExplorerTree | None = field(default=None, init=False)
    filter_result: ExplorerFilterResult | None = field(default=None, init=False)
    current_folder_id: str = field(default=ROOT_ALL_ID, init=False)
    _pre_filter_folder_id: str | None = field(default=None, init=False)
    _search_scope_folder_id: str = field(default=ROOT_ALL_ID, init=False)
    _navigated_during_filter: bool = field(default=False, init=False)
    back_stack: deque[str] = field(
        default_factory=lambda: deque(maxlen=BACK_STACK_LIMIT), init=False
    )
    _filter_back_stack: deque[str] = field(
        default_factory=lambda: deque(maxlen=BACK_STACK_LIMIT), init=False
    )
    model_generation: int = field(default=0, init=False)
    page_offset: int = field(default=0, init=False)
    sort_key: ItemSortKey = field(default="path", init=False)
    sort_desc: bool = field(default=False, init=False)
    _user_sorted_primary_col: bool = field(default=False, init=False)
    current_page: ExplorerItemPage | None = field(default=None, init=False)
    _materialized_folder_iids: set[str] = field(default_factory=set, init=False)
    _materialized_iids: set[str] = field(default_factory=set, init=False)
    _suppress_folder_select_echo: bool = field(default=False, init=False)
    _programmatic_left_iids: set[str] = field(default_factory=set, init=False)
    _last_focus_pane: Literal["folders", "items"] = field(default="items", init=False)
    _search_after_id: Any = field(default=None, init=False)
    _sash_after_id: Any = field(default=None, init=False)
    _chip_reflow_after_id: Any = field(default=None, init=False)
    _search_trace_id: str | None = field(default=None, init=False)
    _sash_placed: bool = field(default=False, init=False)
    _last_wraplength: int = field(default=0, init=False)
    _last_chip_reflow_width: int = field(default=0, init=False)
    active_facet: FacetKey = field(default="all", init=False)
    _explicit_facet: FacetKey | None = field(default=None, init=False)
    selected_variant_ids: frozenset[int] | None = field(default=None, init=False)
    _variant_override_all: bool = field(default=False, init=False)
    _total_variant_count: int = field(default=0, init=False)
    _active_variant_ids: tuple[int, ...] = field(default=(), init=False)
    _last_applied_query: str = field(default="", init=False)
    _last_variant_signature: tuple[str, str, int | None] = field(
        default=("", "", None), init=False
    )
    _displayed_variants: tuple[CharacterVariantInfo, ...] = field(default=(), init=False)
    _variant_slot_unit_ids: list[int | None] = field(
        default_factory=lambda: [None] * MAX_VARIANT_CHIPS, init=False
    )
    _variant_slot_tooltips: list[str] = field(
        default_factory=lambda: [""] * MAX_VARIANT_CHIPS, init=False
    )
    _breadcrumb_slot_targets: list[str | None] = field(
        default_factory=lambda: [None] * BREADCRUMB_SLOT_COUNT, init=False
    )
    _breadcrumb_slot_labels: list[str] = field(
        default_factory=lambda: [""] * BREADCRUMB_SLOT_COUNT, init=False
    )
    _suppress_search_trace: bool = field(default=False, init=False)
    _busy: bool = field(default=False, init=False)

    def __post_init__(self) -> None:
        try:
            raw_ps = int(self.page_size)
        except (TypeError, ValueError):
            raw_ps = MAX_ITEM_PAGE_SIZE
        self.page_size = max(1, min(raw_ps, MAX_ITEM_PAGE_SIZE))

    # ------------------------------------------------------------------
    # State helpers
    # ------------------------------------------------------------------
    def _is_busy(self) -> bool:
        if self._busy:
            return True
        if callable(self.is_busy):
            try:
                return bool(self.is_busy())
            except Exception:
                return False
        return False

    def set_busy(self, busy: bool) -> None:
        """Synchronize Explorer controls with the application's busy state (G-12)."""
        self._busy = bool(busy)
        ctrl_state = "disabled" if self._is_busy() else "normal"
        for btn in (
            self.btn_load_manifests,
            self.btn_refresh_manifests,
            self.variant_all_button,
            self.btn_alias_inspector,
            self.btn_edit_aliases,
            *self.what_chip_buttons.values(),
            *self.variant_chip_buttons,
        ):
            if btn is None:
                continue
            try:
                btn.configure(state=ctrl_state)
            except (tk.TclError, AttributeError):
                pass
        self.update_selection_bar()

    def has_active_filter(self) -> bool:
        """Return True if search text, facet chip, or variant chip filter is active."""
        try:
            text = str(self.search_var.get() or "").strip()
        except (tk.TclError, AttributeError):
            text = ""
        if text:
            return True
        if self.active_facet != "all":
            return True
        if self._explicit_facet not in (None, "all"):
            return True
        if self.selected_variant_ids is not None:
            return True
        return self._is_filtered()

    def _is_filtered(self) -> bool:
        return self.filter_result is not None and self.filter_result.is_filtered

    def _active_visible_node_ids(self) -> frozenset[str] | None:
        if self.filter_result is not None and self.filter_result.is_filtered:
            return self.filter_result.visible_node_ids
        return None

    def _active_visible_leaf_ids(self) -> frozenset[str] | None:
        if self.filter_result is not None and self.filter_result.is_filtered:
            return self.filter_result.visible_leaf_ids
        return None

    def _show_raw_path(self) -> bool:
        try:
            return bool(self.raw_path_var.get())
        except (tk.TclError, AttributeError):
            return False

    def _icon_for(self, key: str) -> Any:
        return self._icon_images.get(key, "")

    def _set_var(self, var: Any, value: str) -> None:
        if var is None:
            return
        try:
            var.set(value)
        except (tk.TclError, AttributeError):
            pass

    def _set_widget_state(self, widget: Any, state: str) -> None:
        if widget is None:
            return
        try:
            widget.configure(state=state)
        except (tk.TclError, AttributeError):
            pass

    def _set_alias_banner(self, text: str) -> None:
        clean = str(text or "").strip()
        self._set_var(self.alias_banner_var, clean)
        target = self.alias_banner_frame if self.alias_banner_frame is not None else self.alias_banner_label
        try:
            if clean:
                target.grid()
            else:
                target.grid_remove()
        except (tk.TclError, AttributeError):
            pass

    def _reset_chip_and_variant_state(self) -> None:
        self._cancel_pending_chip_reflow()
        self.active_facet = "all"
        self._explicit_facet = None
        self.selected_variant_ids = None
        self._variant_override_all = False
        self._total_variant_count = 0
        self._active_variant_ids = ()
        self._last_applied_query = ""
        self._last_variant_signature = ("", "", None)
        self._displayed_variants = ()
        for idx in range(MAX_VARIANT_CHIPS):
            self._variant_slot_unit_ids[idx] = None
            self._variant_slot_tooltips[idx] = ""
        self._update_what_chip_styles()
        self._render_variant_chips((), total_count=0, active_ids=())

    def _update_what_chip_styles(self) -> None:
        for fkey, btn in self.what_chip_buttons.items():
            if btn is None:
                continue
            style_name = (
                "ExplorerChipActive.TButton"
                if fkey == self.active_facet
                else "ExplorerChip.TButton"
            )
            try:
                btn.configure(style=style_name)
            except (tk.TclError, AttributeError):
                pass

    def _estimate_chip_width(self, widget: Any) -> int:
        """Compute deterministic chip width (safe before Tk idle geometry updates)."""
        req_w = 0
        try:
            req_w = int(widget.winfo_reqwidth())
        except (tk.TclError, AttributeError, ValueError):
            req_w = 0
        text = ""
        try:
            text = str(widget.cget("text") or "")
        except (tk.TclError, AttributeError):
            text = ""
        measured = 0
        if text:
            try:
                from tkinter import font as tkfont

                base_font = tkfont.nametofont("TkDefaultFont")
                measured = int(round(base_font.measure(text) * 1.12)) + 28
            except Exception:
                measured = len(text) * 8 + 28
        return max(44, req_w, measured)

    def _cancel_pending_chip_reflow(self) -> None:
        if self._chip_reflow_after_id is not None:
            try:
                self.container.after_cancel(self._chip_reflow_after_id)
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._chip_reflow_after_id = None

    def _schedule_chip_reflow(self) -> None:
        self._cancel_pending_chip_reflow()
        after_idle_fn = getattr(self.container, "after_idle", None)
        if callable(after_idle_fn):
            try:
                self._chip_reflow_after_id = after_idle_fn(self._run_scheduled_chip_reflow)
            except (tk.TclError, AttributeError):
                self._chip_reflow_after_id = None

    def _run_scheduled_chip_reflow(self) -> None:
        self._chip_reflow_after_id = None
        try:
            exists_fn = getattr(self.container, "winfo_exists", None)
            if callable(exists_fn) and not exists_fn():
                return
            w = int(self.container.winfo_width())
        except (tk.TclError, AttributeError, ValueError):
            w = 0
        reflow_w = (
            w
            if w >= 200
            else (self._last_chip_reflow_width if self._last_chip_reflow_width > 0 else 560)
        )
        self._reflow_all_chips(reflow_w)

    def _reflow_chip_pool(
        self,
        buttons: Sequence[Any],
        row_frames: Sequence[Any],
        max_width: int,
    ) -> None:
        if not buttons or not row_frames:
            return
        widths = [self._estimate_chip_width(btn) for btn in buttons]
        placements = compute_chip_grid_layout(
            widths,
            max_width,
            gap_px=DEFAULT_CHIP_GAP_PX,
            max_rows=len(row_frames),
        )
        used_rows: set[int] = set()
        for btn, (r_idx, c_idx) in zip(buttons, placements):
            used_rows.add(r_idx)
            try:
                btn.grid(
                    in_=row_frames[r_idx],
                    row=0,
                    column=c_idx,
                    padx=(0, DEFAULT_CHIP_GAP_PX),
                    pady=1,
                    sticky="w",
                )
            except (tk.TclError, AttributeError):
                pass
        for r_idx, rframe in enumerate(row_frames):
            try:
                if r_idx in used_rows:
                    rframe.grid()
                else:
                    rframe.grid_remove()
            except (tk.TclError, AttributeError):
                pass

    def _reflow_all_chips(self, container_width: int) -> None:
        usable = min(840, max(240, int(container_width) - 72))
        what_btns = [
            self.what_chip_buttons[k]
            for k in FACET_ORDER
            if k in self.what_chip_buttons and self.what_chip_buttons[k] is not None
        ]
        self._reflow_chip_pool(what_btns, self.what_row_frames, usable)
        if self._displayed_variants and self.variant_chip_container is not None:
            active_var_btns: list[Any] = []
            if self.variant_all_button is not None:
                active_var_btns.append(self.variant_all_button)
            for idx in range(len(self._displayed_variants)):
                if idx < len(self.variant_chip_buttons) and self.variant_chip_buttons[idx] is not None:
                    active_var_btns.append(self.variant_chip_buttons[idx])
            if (
                self.variant_overflow_label is not None
                and self.variant_overflow_var is not None
                and str(self.variant_overflow_var.get() or "").strip()
            ):
                active_var_btns.append(self.variant_overflow_label)
            self._reflow_chip_pool(active_var_btns, self.variant_row_frames, usable)

    def _render_variant_chips(
        self,
        variants: Sequence[CharacterVariantInfo],
        *,
        total_count: int,
        active_ids: Sequence[int],
    ) -> None:
        self._total_variant_count = max(0, int(total_count))
        self._active_variant_ids = tuple(active_ids)
        if self.variant_chip_container is None:
            self._displayed_variants = tuple(variants[:MAX_VARIANT_CHIPS])
            return
        if len(variants) < 2:
            self._displayed_variants = ()
            self._total_variant_count = 0
            self._active_variant_ids = ()
            for idx in range(MAX_VARIANT_CHIPS):
                self._variant_slot_unit_ids[idx] = None
                self._variant_slot_tooltips[idx] = ""
            for btn in self.variant_chip_buttons:
                try:
                    btn.grid_remove()
                except (tk.TclError, AttributeError):
                    pass
            if self.variant_all_button is not None:
                try:
                    self.variant_all_button.grid_remove()
                except (tk.TclError, AttributeError):
                    pass
            if self.variant_overflow_label is not None:
                self._set_var(self.variant_overflow_var, "")
                try:
                    self.variant_overflow_label.grid_remove()
                except (tk.TclError, AttributeError):
                    pass
            try:
                self.variant_chip_container.grid_remove()
            except (tk.TclError, AttributeError):
                pass
            return

        # Tempering Lock 3: always include active/typed variants in visible MAX_VARIANT_CHIPS pool.
        active_set = set(active_ids)
        if len(variants) > MAX_VARIANT_CHIPS:
            pinned = [v for v in variants if v.unit_id in active_set]
            others = [v for v in variants if v.unit_id not in active_set]
            visible_variants = tuple(
                sorted((pinned + others)[:MAX_VARIANT_CHIPS], key=lambda v: v.unit_id)
            )
        else:
            visible_variants = tuple(variants)

        self._displayed_variants = visible_variants
        full_count = max(len(variants), int(total_count))
        all_selected = self._variant_override_all or (
            self.selected_variant_ids is None
            and (not active_set or len(active_set) >= full_count)
        )

        if self.variant_all_button is not None:
            all_style = (
                "ExplorerChipActive.TButton" if all_selected else "ExplorerChip.TButton"
            )
            try:
                self.variant_all_button.configure(
                    text=f"All ({total_count})",
                    style=all_style,
                )
            except (tk.TclError, AttributeError):
                pass

        for idx, btn in enumerate(self.variant_chip_buttons):
            if idx < len(visible_variants):
                vinfo = visible_variants[idx]
                self._variant_slot_unit_ids[idx] = vinfo.unit_id
                self._variant_slot_tooltips[idx] = (
                    f"Filter to costume variant {vinfo.variant_tag} (unit_id {vinfo.unit_id}). "
                    "Click again to toggle; click All to include every variant."
                )
                is_active = (not all_selected) and (vinfo.unit_id in active_set)
                chip_style = (
                    "ExplorerChipActive.TButton" if is_active else "ExplorerChip.TButton"
                )
                short_tag = truncate_breadcrumb_label(vinfo.variant_tag, 14)
                try:
                    btn.configure(text=short_tag, style=chip_style)
                except (tk.TclError, AttributeError):
                    pass
            else:
                self._variant_slot_unit_ids[idx] = None
                self._variant_slot_tooltips[idx] = ""
                try:
                    btn.grid_remove()
                except (tk.TclError, AttributeError):
                    pass

        hidden_more = max(0, int(total_count) - len(visible_variants))
        if self.variant_overflow_label is not None:
            if hidden_more > 0:
                self._set_var(self.variant_overflow_var, f"+{hidden_more} more")
            else:
                self._set_var(self.variant_overflow_var, "")
                try:
                    self.variant_overflow_label.grid_remove()
                except (tk.TclError, AttributeError):
                    pass

        try:
            self.variant_chip_container.grid()
        except (tk.TclError, AttributeError):
            pass

        reflow_w = self._last_chip_reflow_width if self._last_chip_reflow_width > 0 else 560
        self._reflow_all_chips(reflow_w)
        self._schedule_chip_reflow()

    def _variant_slot_tooltip(self, slot_idx: int) -> str:
        if 0 <= slot_idx < len(self._variant_slot_tooltips) and self._variant_slot_tooltips[slot_idx]:
            return self._variant_slot_tooltips[slot_idx]
        return "Toggle this costume variant filter for the resolved character."

    def select_facet(self, facet_key: FacetKey) -> ExplorerFilterResult | None:
        """Select a What facet chip explicitly (supports explicit All override)."""
        if self._is_busy() or facet_key not in FACET_SPECS:
            return None
        self._explicit_facet = facet_key
        if facet_key == "event":
            cur_intent = (
                self.filter_result.intent_resolution
                if self.filter_result is not None
                else None
            )
            if cur_intent is not None and cur_intent.collision_kind == "char_vs_event":
                self.selected_variant_ids = None
                self._variant_override_all = False
        return self.apply_filter(origin="facet_chip")

    def toggle_variant(self, unit_id: int) -> ExplorerFilterResult | None:
        """Toggle a single costume variant chip in the active variant set."""
        if self._is_busy() or not self._displayed_variants:
            return None
        displayed_ids = {v.unit_id for v in self._displayed_variants}
        if unit_id not in displayed_ids:
            return None
        total_count = max(self._total_variant_count, len(displayed_ids))
        active_set = set(self._active_variant_ids)
        currently_all = self._variant_override_all or (
            self.selected_variant_ids is None
            and (not active_set or len(active_set) >= total_count)
        )
        if currently_all:
            self.selected_variant_ids = frozenset({unit_id})
            self._variant_override_all = False
        else:
            next_set = (
                set(self.selected_variant_ids)
                if self.selected_variant_ids is not None
                else set(active_set)
            )
            if unit_id in next_set:
                next_set.discard(unit_id)
            else:
                next_set.add(unit_id)
            if not next_set or len(next_set) >= total_count:
                self.selected_variant_ids = None
                self._variant_override_all = True
            else:
                self.selected_variant_ids = frozenset(next_set)
                self._variant_override_all = False
        return self.apply_filter(origin="variant_chip")

    def _on_variant_slot_click(self, slot_idx: int) -> None:
        if 0 <= slot_idx < len(self._variant_slot_unit_ids):
            uid = self._variant_slot_unit_ids[slot_idx]
            if uid is not None:
                self.toggle_variant(uid)

    def select_all_variants(self) -> ExplorerFilterResult | None:
        """Reset Variant chip selection back to all costume variants (overriding typed variant)."""
        if self._is_busy():
            return None
        self.selected_variant_ids = None
        self._variant_override_all = True
        return self.apply_filter(origin="variant_chip")

    def _is_navigable_in_scope(self, folder_id: str) -> bool:
        """Return True iff ``folder_id`` is a valid navigable destination in the active scope."""
        if self.model is None or not self.model.is_folder(folder_id):
            return False
        if not self._is_filtered() or folder_id == ROOT_ALL_ID:
            return True
        assert self.filter_result is not None
        return self.filter_result.filtered_counts.get(folder_id, (0, 0))[0] > 0

    def _active_back_stack(self) -> deque[str]:
        return self._filter_back_stack if self._is_filtered() else self.back_stack

    def _is_valid_back_candidate(self, folder_id: str, eff_folder: str) -> bool:
        return folder_id != eff_folder and self._is_navigable_in_scope(folder_id)

    def resolve_item_scope(self) -> tuple[str, frozenset[str] | None, ScopeMode]:
        """Resolve (effective_folder_id, visible_leaf_ids_or_None, mode) purely."""
        if not self._is_filtered():
            return (self.current_folder_id, None, "folder")
        assert self.filter_result is not None
        vis_leaves = self.filter_result.visible_leaf_ids
        scope_fid = self._search_scope_folder_id
        if scope_fid == ROOT_ALL_ID or not self._is_navigable_in_scope(scope_fid):
            return (ROOT_ALL_ID, vis_leaves, "global")
        return (scope_fid, vis_leaves, "narrowed")

    # ------------------------------------------------------------------
    # Rendering helpers (Left folder tree & Right bounded item list)
    # ------------------------------------------------------------------
    def _clear_treeview(self, tv: Any) -> None:
        if tv is None:
            return
        try:
            existing = tv.get_children("")
        except TypeError:
            existing = tv.get_children()
        except (tk.TclError, AttributeError):
            return
        if not existing:
            return
        try:
            tv.delete(*existing)
        except TypeError:
            for iid in list(existing):
                try:
                    tv.delete(iid)
                except (tk.TclError, AttributeError):
                    continue
        except (tk.TclError, AttributeError):
            for iid in list(existing):
                try:
                    tv.delete(iid)
                except (tk.TclError, AttributeError):
                    continue

    def _clear_all_panes(self) -> None:
        self._materialized_folder_iids.clear()
        self._materialized_iids.clear()
        self.current_page = None
        self._clear_treeview(self.folder_tree)
        self._clear_treeview(self.tree)
        self._set_var(self.right_header_var, "")
        self._update_pager_ui()
        self._update_address_bar()

    def _folder_row_payload(self, fid: str) -> tuple[str, tuple[str, str]]:
        assert self.model is not None
        node = self.model.get_node(fid)
        if node is None:
            return ("", ("[ ]", "0"))
        show_raw = self._show_raw_path()
        label = node.raw_label if show_raw else node.friendly_label
        state = self.model.get_check_state(
            fid, visible_leaf_ids=self._active_visible_leaf_ids()
        )
        compact = self.model.format_folder_compact_count(
            fid, filter_result=self.filter_result
        )
        return (label, (CHECK_MARKERS[state], compact))

    def _render_folder_pane(self) -> None:
        self._materialized_folder_iids.clear()
        self._clear_treeview(self.folder_tree)
        if self.model is None or self.folder_tree is None:
            return

        visible_nodes = self._active_visible_node_ids()
        is_filtered = self._is_filtered()
        folder_icon = self._icon_for("folder")

        def _insert_folder(parent_iid: str, fid: str) -> None:
            node = self.model.get_node(fid)  # type: ignore[union-attr]
            if node is None:
                return
            child_folders = self.model.folder_children(  # type: ignore[union-attr]
                fid, visible_node_ids=visible_nodes
            )
            if fid == ROOT_ALL_ID:
                open_node = True
            elif is_filtered:
                open_node = bool(child_folders)
            else:
                open_node = node.node_kind == "root"

            label, values = self._folder_row_payload(fid)
            self._insert_tv_row(
                self.folder_tree,
                parent_iid,
                fid,
                text=label,
                image=folder_icon,
                values=values,
                open_node=open_node,
            )
            self._materialized_folder_iids.add(fid)
            for child_fid in child_folders:
                _insert_folder(fid, child_fid)

        _insert_folder("", ROOT_ALL_ID)
        eff_folder, _vis, _mode = self.resolve_item_scope()
        highlight_target = (
            eff_folder if eff_folder in self._materialized_folder_iids else ROOT_ALL_ID
        )
        self._highlight_left_folder(highlight_target)

    def _insert_tv_row(
        self,
        tv: Any,
        parent_iid: str,
        iid: str,
        *,
        text: str,
        image: Any,
        values: tuple[str, ...],
        open_node: bool = False,
    ) -> None:
        try:
            tv.insert(
                parent_iid,
                "end",
                iid=iid,
                text=text,
                image=image,
                values=values,
                open=open_node,
            )
        except TypeError:
            tv.insert(
                parent_iid,
                "end",
                iid=iid,
                text=text,
                values=values,
                open=open_node,
            )

    def _highlight_left_folder(self, fid: str) -> None:
        """Select and focus ``fid`` in the Left pane while guarding async Tk echoes.

        Tk queues ``<<TreeviewSelect>>`` asynchronously and may deliver multiple
        queued notifications for sequential ``selection_set()`` calls; tracking
        pending targets in ``_programmatic_left_iids`` suppresses stale echoes.
        """
        if self.folder_tree is None or fid not in self._materialized_folder_iids:
            return
        self._suppress_folder_select_echo = True
        try:
            sel_get = getattr(self.folder_tree, "selection", None)
            current_sel = tuple(sel_get()) if callable(sel_get) else ()
            if current_sel != (fid,):
                self._programmatic_left_iids.add(fid)
                sel_fn = getattr(self.folder_tree, "selection_set", None)
                if callable(sel_fn):
                    sel_fn(fid)
            focus_fn = getattr(self.folder_tree, "focus", None)
            if callable(focus_fn):
                focus_fn(fid)
            see_fn = getattr(self.folder_tree, "see", None)
            if callable(see_fn):
                see_fn(fid)
        except (tk.TclError, AttributeError):
            pass
        finally:
            self._suppress_folder_select_echo = False

    def _should_show_folder_column(self, eff_folder: str, mode: ScopeMode) -> bool:
        if mode == "global":
            return True
        if self.model is None:
            return False
        return bool(self.model.folder_children(eff_folder))

    def _configure_right_displaycolumns(self, show_folder: bool) -> None:
        if self.tree is None:
            return
        cols = (
            ("size", "type", "manifest", "folder")
            if show_folder
            else ("size", "type", "manifest")
        )
        try:
            self.tree.configure(displaycolumns=cols)
        except (tk.TclError, AttributeError, TypeError):
            pass

    def _update_sort_headings(self) -> None:
        if self.tree is None:
            return
        heading_fn = getattr(self.tree, "heading", None)
        if not callable(heading_fn):
            return
        arrow = " v" if self.sort_desc else " ^"
        active_col = "#0" if self.sort_key in ("path", "name") else self.sort_key
        for col_id, base_text in _RIGHT_BASE_HEADINGS.items():
            title = f"{base_text}{arrow}" if col_id == active_col else base_text
            try:
                heading_fn(col_id, text=title)
            except (tk.TclError, AttributeError, TypeError):
                continue

    def _item_row_payload(self, leaf_id: str, folder_id: str, target: Any) -> tuple[str, Any, tuple[str, ...]]:
        assert self.model is not None
        show_raw = self._show_raw_path()
        state = self.model.get_check_state(leaf_id)
        name_text = target.raw_path if show_raw else target.asset_name
        label = f"{CHECK_MARKERS[state]} {name_text}"
        ikey = icon_key_for_target(target)
        img = self._icon_for(ikey)
        values = (
            format_bytes(target.size),
            _TYPE_DISPLAY_LABELS.get(ikey, "File"),
            target.manifest_name,
            self.model.qualified_folder_label(folder_id, show_raw_path=show_raw),
        )
        return (label, img, values)

    def _render_item_page(self, *, scroll_top: bool = True) -> None:
        self._materialized_iids.clear()
        self._clear_treeview(self.tree)
        if self.model is None:
            self.current_page = None
            self._set_var(self.right_header_var, "")
            self._update_pager_ui()
            return

        eff_folder, vis_leaves, mode = self.resolve_item_scope()
        show_folder_col = self._should_show_folder_column(eff_folder, mode)
        self._configure_right_displaycolumns(show_folder_col)

        page = self.model.get_item_page(
            eff_folder,
            offset=self.page_offset,
            limit=self.page_size,
            visible_leaf_ids=vis_leaves,
            sort_key=self.sort_key,
            sort_desc=self.sort_desc,
            show_raw_path=self._show_raw_path(),
        )
        self.page_offset = page.offset
        self.current_page = page

        if self.tree is not None:
            for row in page.rows:
                label, img, values = self._item_row_payload(
                    row.leaf_id, row.folder_id, row.target
                )
                self._insert_tv_row(
                    self.tree,
                    "",
                    row.leaf_id,
                    text=label,
                    image=img,
                    values=values,
                    open_node=False,
                )
                self._materialized_iids.add(row.leaf_id)
            if scroll_top:
                yview_fn = getattr(self.tree, "yview_moveto", None)
                if callable(yview_fn):
                    try:
                        yview_fn(0.0)
                    except (tk.TclError, AttributeError):
                        pass

        self._update_right_header(eff_folder, mode, page.total)
        self._update_sort_headings()
        self._update_pager_ui()

    def _update_right_header(self, eff_folder: str, mode: ScopeMode, total: int) -> None:
        if self.model is None:
            self._set_var(self.right_header_var, "")
            return
        node = self.model.get_node(eff_folder)
        show_raw = self._show_raw_path()
        folder_lbl = (
            (node.raw_label if show_raw else node.friendly_label)
            if node is not None
            else "CDN"
        )
        query = self.filter_result.query if self.filter_result is not None else ""
        facet_lbl = (
            FACET_SPECS[self.active_facet].label
            if self.active_facet != "all"
            else ""
        )
        if query and facet_lbl:
            scope_desc = f"'{query}' · {facet_lbl}"
        elif query:
            scope_desc = f"'{query}'"
        elif facet_lbl:
            scope_desc = facet_lbl
        else:
            scope_desc = ""

        if mode == "global":
            if scope_desc:
                text = f"CDN Search ({total:,}): {scope_desc}"
            else:
                text = f"CDN Search ({total:,})"
        elif mode == "narrowed":
            if scope_desc:
                text = f"Matches ({total:,}): {folder_lbl} · {scope_desc}"
            else:
                text = f"Matches ({total:,}): {folder_lbl}"
        else:
            text = f"{folder_lbl} ({total:,})"
        self._set_var(self.right_header_var, text)

    def _update_pager_ui(self) -> None:
        page = self.current_page
        if page is None or page.total <= self.page_size:
            if page is not None and page.total > 0:
                self._set_var(
                    self.page_status_var,
                    f"Page 1 / 1 ({page.start_display:,}-{page.end_display:,} of {page.total:,})",
                )
            else:
                self._set_var(self.page_status_var, "Page 1 / 1 (0 of 0)")
            for btn in (
                self.btn_first_page,
                self.btn_prev_page,
                self.btn_next_page,
                self.btn_last_page,
            ):
                self._set_widget_state(btn, "disabled")
            if self.pager_frame is not None:
                try:
                    self.pager_frame.grid_remove()
                except (tk.TclError, AttributeError):
                    pass
            return

        if self.pager_frame is not None:
            try:
                self.pager_frame.grid()
            except (tk.TclError, AttributeError):
                pass
        self._set_var(
            self.page_status_var,
            f"Page {page.page_index + 1:,} / {page.page_count:,} "
            f"({page.start_display:,}-{page.end_display:,} of {page.total:,})",
        )
        prev_state = "normal" if page.has_prev else "disabled"
        next_state = "normal" if page.has_next else "disabled"
        self._set_widget_state(self.btn_first_page, prev_state)
        self._set_widget_state(self.btn_prev_page, prev_state)
        self._set_widget_state(self.btn_next_page, next_state)
        self._set_widget_state(self.btn_last_page, next_state)

    # ------------------------------------------------------------------
    # Breadcrumb & Back / Up navigation state machine
    # ------------------------------------------------------------------
    def breadcrumb_segments(self) -> tuple[tuple[str, str], ...]:
        """Return ordered ``(folder_id, display_label)`` segments for the active address bar."""
        if self.model is None:
            return ()
        eff_folder, _vis, _mode = self.resolve_item_scope()
        path = self.model.folder_path(eff_folder)
        show_raw = self._show_raw_path()
        result: list[tuple[str, str]] = []
        for fid in path[:BREADCRUMB_SLOT_COUNT]:
            node = self.model.get_node(fid)
            if node is None:
                continue
            label = node.raw_label if show_raw else node.friendly_label
            result.append((fid, label))
        return tuple(result)

    def _update_address_bar(self) -> None:
        if self.model is None:
            self._set_widget_state(self.btn_back, "disabled")
            self._set_widget_state(self.btn_up, "disabled")
            self._set_var(self.breadcrumb_var, "")
            for idx in range(BREADCRUMB_SLOT_COUNT):
                self._breadcrumb_slot_targets[idx] = None
                self._breadcrumb_slot_labels[idx] = ""
            for btn in self.breadcrumb_buttons:
                try:
                    btn.grid_remove()
                except (tk.TclError, AttributeError):
                    pass
            for sep in self.breadcrumb_separators:
                try:
                    sep.grid_remove()
                except (tk.TclError, AttributeError):
                    pass
            if self.breadcrumb_search_label is not None:
                try:
                    self.breadcrumb_search_label.grid_remove()
                except (tk.TclError, AttributeError):
                    pass
            return

        eff_folder, _vis, mode = self.resolve_item_scope()
        active_stack = self._active_back_stack()
        has_valid_back = any(
            self._is_valid_back_candidate(fid, eff_folder) for fid in active_stack
        )
        can_go_up = self.model.folder_parent(eff_folder) is not None
        self._set_widget_state(self.btn_back, "normal" if has_valid_back else "disabled")
        self._set_widget_state(self.btn_up, "normal" if can_go_up else "disabled")

        segments = self.breadcrumb_segments()
        labels = [lbl for _fid, lbl in segments]
        show_search_tail = mode in ("global", "narrowed")
        text_parts = [*labels, "Search Results"] if show_search_tail else labels
        self._set_var(self.breadcrumb_var, " > ".join(text_parts))

        seg_count = len(segments)
        for idx in range(BREADCRUMB_SLOT_COUNT):
            if idx < seg_count:
                fid, lbl = segments[idx]
                self._breadcrumb_slot_targets[idx] = fid
                self._breadcrumb_slot_labels[idx] = lbl
                if idx < len(self.breadcrumb_buttons):
                    btn = self.breadcrumb_buttons[idx]
                    short_lbl = truncate_breadcrumb_label(lbl, BREADCRUMB_MAX_LABEL_CHARS)
                    try:
                        btn.configure(text=short_lbl, state="normal")
                        btn.grid()
                    except (tk.TclError, AttributeError):
                        pass
                if idx < seg_count - 1 and idx < len(self.breadcrumb_separators) - 1:
                    try:
                        self.breadcrumb_separators[idx].grid()
                    except (tk.TclError, AttributeError):
                        pass
                elif idx < len(self.breadcrumb_separators) - 1:
                    try:
                        self.breadcrumb_separators[idx].grid_remove()
                    except (tk.TclError, AttributeError):
                        pass
            else:
                self._breadcrumb_slot_targets[idx] = None
                self._breadcrumb_slot_labels[idx] = ""
                if idx < len(self.breadcrumb_buttons):
                    try:
                        self.breadcrumb_buttons[idx].grid_remove()
                    except (tk.TclError, AttributeError):
                        pass
                if idx < len(self.breadcrumb_separators) - 1:
                    try:
                        self.breadcrumb_separators[idx].grid_remove()
                    except (tk.TclError, AttributeError):
                        pass

        # Last separator (slot 3) precedes the fixed "Search Results" tail label.
        tail_sep = (
            self.breadcrumb_separators[BREADCRUMB_SLOT_COUNT - 1]
            if len(self.breadcrumb_separators) >= BREADCRUMB_SLOT_COUNT
            else None
        )
        if show_search_tail and seg_count > 0:
            if tail_sep is not None:
                try:
                    tail_sep.grid()
                except (tk.TclError, AttributeError):
                    pass
            if self.breadcrumb_search_label is not None:
                try:
                    self.breadcrumb_search_label.grid()
                except (tk.TclError, AttributeError):
                    pass
        else:
            if tail_sep is not None:
                try:
                    tail_sep.grid_remove()
                except (tk.TclError, AttributeError):
                    pass
            if self.breadcrumb_search_label is not None:
                try:
                    self.breadcrumb_search_label.grid_remove()
                except (tk.TclError, AttributeError):
                    pass

    def _on_breadcrumb_slot_click(self, slot_idx: int) -> bool:
        if 0 <= slot_idx < len(self._breadcrumb_slot_targets):
            target_fid = self._breadcrumb_slot_targets[slot_idx]
            if target_fid:
                return self.navigate_to(target_fid, push_history=True)
        return False

    def _breadcrumb_slot_tooltip(self, slot_idx: int) -> str:
        if 0 <= slot_idx < len(self._breadcrumb_slot_labels):
            lbl = self._breadcrumb_slot_labels[slot_idx]
            fid = self._breadcrumb_slot_targets[slot_idx]
            if lbl and fid:
                if self._is_filtered() and fid == ROOT_ALL_ID:
                    return f"Widen active search results back to '{lbl}' (all CDN roots)."
                return f"Jump directly to folder '{lbl}' without changing selection."
        return "Navigate to this folder segment in the CDN Explorer address bar."

    def navigate_to(self, folder_id: str, *, push_history: bool = True) -> bool:
        """Navigate to a valid folder node in the active scope without altering selection."""
        if not self._is_navigable_in_scope(folder_id):
            return False

        eff_folder, _vis, _mode = self.resolve_item_scope()
        if self._is_filtered():
            if folder_id == eff_folder == self._search_scope_folder_id:
                return False
            if push_history and eff_folder != folder_id:
                if not self._filter_back_stack or self._filter_back_stack[-1] != eff_folder:
                    self._filter_back_stack.append(eff_folder)
            self.current_folder_id = folder_id
            self._search_scope_folder_id = folder_id
            self._navigated_during_filter = True
            self.page_offset = 0
        else:
            if folder_id == self.current_folder_id:
                return False
            if push_history:
                if not self.back_stack or self.back_stack[-1] != self.current_folder_id:
                    self.back_stack.append(self.current_folder_id)
            self.current_folder_id = folder_id
            self.page_offset = 0

        next_eff, _next_vis, _next_mode = self.resolve_item_scope()
        highlight_target = (
            next_eff if next_eff in self._materialized_folder_iids else ROOT_ALL_ID
        )
        self._highlight_left_folder(highlight_target)
        self._render_item_page(scroll_top=True)
        self._update_address_bar()
        return True

    def go_up(self) -> bool:
        """Navigate up one folder level toward the virtual ``CDN`` root."""
        if self.model is None:
            return False
        eff_folder, _vis, _mode = self.resolve_item_scope()
        parent_id = self.model.folder_parent(eff_folder)
        if parent_id is None:
            return False
        return self.navigate_to(parent_id, push_history=True)

    def go_back(self) -> bool:
        """Navigate back through the active bounded history stack without dead pops."""
        if self.model is None:
            return False
        eff_folder, _vis, _mode = self.resolve_item_scope()
        stack = self._active_back_stack()
        if not any(self._is_valid_back_candidate(fid, eff_folder) for fid in stack):
            self._update_address_bar()
            return False
        while stack:
            prev_fid = stack.pop()
            if not self._is_valid_back_candidate(prev_fid, eff_folder):
                continue
            return self.navigate_to(prev_fid, push_history=False)
        self._update_address_bar()
        return False

    # ------------------------------------------------------------------
    # Pagination & sorting controls
    # ------------------------------------------------------------------
    def go_to_page(self, page_index: int) -> bool:
        if self.model is None or self.current_page is None:
            return False
        max_idx = max(0, self.current_page.page_count - 1)
        clamped_idx = max(0, min(int(page_index), max_idx))
        new_offset = clamped_idx * self.page_size
        if new_offset == self.page_offset:
            return False
        self.page_offset = new_offset
        self._render_item_page(scroll_top=True)
        return True

    def go_first_page(self) -> bool:
        return self.go_to_page(0)

    def go_prev_page(self) -> bool:
        if self.current_page is None:
            return False
        return self.go_to_page(self.current_page.page_index - 1)

    def go_next_page(self) -> bool:
        if self.current_page is None:
            return False
        return self.go_to_page(self.current_page.page_index + 1)

    def go_last_page(self) -> bool:
        if self.current_page is None:
            return False
        return self.go_to_page(self.current_page.page_count - 1)

    def sort_by_column(self, col_id: str) -> None:
        """Sort the Right-pane item list by heading click without touching history."""
        if col_id == "#0":
            mapped: ItemSortKey = "path" if self._show_raw_path() else "name"
            self._user_sorted_primary_col = True
            if self.sort_key in ("path", "name"):
                self.sort_desc = not self.sort_desc
                self.sort_key = mapped
            else:
                self.sort_key = mapped
                self.sort_desc = False
        elif col_id in ("size", "type", "manifest", "folder"):
            mapped = col_id  # type: ignore[assignment]
            self._user_sorted_primary_col = False
            if self.sort_key == mapped:
                self.sort_desc = not self.sort_desc
            else:
                self.sort_key = mapped
                self.sort_desc = False
        else:
            return

        self.page_offset = 0
        if self.model is not None:
            self._render_item_page(scroll_top=True)
        else:
            self._update_sort_headings()

    # ------------------------------------------------------------------
    # Model lifecycle: set_tree / reset_tree / apply_filter
    # ------------------------------------------------------------------
    def set_tree(self, model: CdnExplorerTree) -> None:
        """Install a newly built ``CdnExplorerTree`` and sync both panes safely."""
        self._cancel_pending_search()
        previous = self.model
        previous_tv = previous.truth_version if previous is not None else None
        same_tv = (
            previous is not None
            and previous_tv is not None
            and model.truth_version == previous_tv
        )

        if same_tv:
            assert previous is not None
            if not model.get_checked_leaf_ids():
                model.restore_checked_leaf_ids(previous.get_checked_leaf_ids())
            old_current = self.current_folder_id
            old_path = previous.folder_path(self.current_folder_id)
            self.current_folder_id = model.nearest_existing_folder(old_path)
            if self.current_folder_id != old_current:
                self.page_offset = 0
            if self._pre_filter_folder_id is not None:
                pre_path = previous.folder_path(self._pre_filter_folder_id)
                self._pre_filter_folder_id = model.nearest_existing_folder(pre_path)
            if self._search_scope_folder_id != ROOT_ALL_ID:
                old_scope = self._search_scope_folder_id
                scope_path = previous.folder_path(self._search_scope_folder_id)
                self._search_scope_folder_id = model.nearest_existing_folder(scope_path)
                if self._search_scope_folder_id != old_scope:
                    self.page_offset = 0

            filtered_history: list[str] = []
            for fid in self.back_stack:
                if not model.is_folder(fid):
                    continue
                if filtered_history and filtered_history[-1] == fid:
                    continue
                filtered_history.append(fid)
            while filtered_history and filtered_history[-1] == self.current_folder_id:
                filtered_history.pop()
            self.back_stack.clear()
            self.back_stack.extend(filtered_history[-BACK_STACK_LIMIT:])

            filtered_scope_history: list[str] = []
            for fid in self._filter_back_stack:
                if not model.is_folder(fid):
                    continue
                if filtered_scope_history and filtered_scope_history[-1] == fid:
                    continue
                filtered_scope_history.append(fid)
            self._filter_back_stack.clear()
            self._filter_back_stack.extend(filtered_scope_history[-BACK_STACK_LIMIT:])
        else:
            self.model_generation += 1
            model.clear_selection()
            self.filter_result = None
            self.current_folder_id = ROOT_ALL_ID
            self._pre_filter_folder_id = None
            self._search_scope_folder_id = ROOT_ALL_ID
            self._navigated_during_filter = False
            self.back_stack.clear()
            self._filter_back_stack.clear()
            self.page_offset = 0
            self._reset_chip_and_variant_state()

        self.model = model
        if model.truth_version is not None:
            self._set_var(
                self.truth_version_var,
                f"TruthVersion: {model.truth_version} · "
                f"{model.total_file_count:,} files ({format_bytes(model.total_bytes)})",
            )
        else:
            self._set_var(
                self.truth_version_var,
                f"Loaded: {model.total_file_count:,} files ({format_bytes(model.total_bytes)})",
            )

        self.apply_filter(_preserve_same_tv_state=same_tv, origin="refresh")
        if same_tv and self._is_filtered():
            scope_changed = False
            if (
                self._search_scope_folder_id != ROOT_ALL_ID
                and not self._is_navigable_in_scope(self._search_scope_folder_id)
            ):
                self._search_scope_folder_id = ROOT_ALL_ID
                self.current_folder_id = ROOT_ALL_ID
                self.page_offset = 0
                scope_changed = True
            eff_folder, _vis, _mode = self.resolve_item_scope()
            pruned_filter_stack: list[str] = []
            for fid in self._filter_back_stack:
                if not self._is_navigable_in_scope(fid):
                    continue
                if pruned_filter_stack and pruned_filter_stack[-1] == fid:
                    continue
                pruned_filter_stack.append(fid)
            while pruned_filter_stack and pruned_filter_stack[-1] == eff_folder:
                pruned_filter_stack.pop()
            if list(self._filter_back_stack) != pruned_filter_stack:
                self._filter_back_stack.clear()
                self._filter_back_stack.extend(pruned_filter_stack[-BACK_STACK_LIMIT:])
                scope_changed = True
            if scope_changed:
                self._highlight_left_folder(
                    eff_folder if eff_folder in self._materialized_folder_iids else ROOT_ALL_ID
                )
                self._render_item_page(scroll_top=True)
                self._update_address_bar()

    def reset_tree(self, notice: str = "TruthVersion changed — click Load Manifests") -> None:
        """Clear a stale Explorer tree when Settings changes TruthVersion or output dir."""
        self._cancel_pending_search()
        self.model_generation += 1
        self.model = None
        self.filter_result = None
        self.current_folder_id = ROOT_ALL_ID
        self._pre_filter_folder_id = None
        self._search_scope_folder_id = ROOT_ALL_ID
        self._navigated_during_filter = False
        self._programmatic_left_iids.clear()
        self.back_stack.clear()
        self._filter_back_stack.clear()
        self.page_offset = 0
        self._reset_chip_and_variant_state()
        self._set_var(self.truth_version_var, str(notice or "TruthVersion: not loaded"))
        self._set_alias_banner("")
        self._clear_all_panes()
        self.update_selection_bar()

    def apply_filter(
        self,
        query: str | None = None,
        *,
        _preserve_same_tv_state: bool = False,
        origin: FilterOrigin = "query",
    ) -> ExplorerFilterResult | None:
        """Apply global literal + IntentResolver + facet/variant filtering across all roots."""
        self._cancel_pending_search()
        if query is not None:
            self._suppress_search_trace = True
            try:
                self.search_var.set(query)
            finally:
                self._suppress_search_trace = False

        active_query = str(self.search_var.get() or "").strip()

        # Preserve a locked non-"all" What chip when typing a character/literal query;
        # clear _explicit_facet only when the new query specifies a What facet or overrides "all".
        query_changed = active_query != self._last_applied_query
        if origin == "query" and query_changed:
            if self._explicit_facet == "all":
                self._explicit_facet = None
            elif self._explicit_facet is not None:
                if detect_query_facet(active_query) != "all":
                    self._explicit_facet = None
        self._last_applied_query = active_query

        if self.model is None:
            self.filter_result = None
            self.active_facet = self._explicit_facet or "all"
            self._update_what_chip_styles()
            self._render_variant_chips((), total_count=0, active_ids=())
            self._set_alias_banner("")
            self._clear_all_panes()
            self.update_selection_bar()
            return None

        was_filtered = self._is_filtered()
        intent_resolver = None
        alias_catalog = None
        if callable(self.resolve_intent_resolver):
            try:
                intent_resolver = self.resolve_intent_resolver()
            except Exception:
                intent_resolver = None
        if intent_resolver is None and (active_query or self._explicit_facet not in (None, "all")) and callable(self.resolve_alias_catalog):
            try:
                alias_catalog = self.resolve_alias_catalog()
            except Exception:
                alias_catalog = None

        # Check variant reset signature before applying selected_variant_ids on query changes
        # so same-character edits (e.g. "kyouka" -> "kyouka ub") stay synchronized.
        effective_selected_variants = self.selected_variant_ids
        effective_override_all = self._variant_override_all
        if origin == "query" and query_changed:
            if (
                intent_resolver is not None
                and self._last_variant_signature != ("", "", None)
                and (effective_selected_variants is not None or effective_override_all)
            ):
                try:
                    probe = intent_resolver.resolve_intent(
                        active_query,
                        facet_filter=self._explicit_facet,
                    )
                    if (
                        probe.variant_reset_signature != self._last_variant_signature
                        or len(probe.all_variants) < 2
                    ):
                        effective_selected_variants = None
                        effective_override_all = False
                except Exception:
                    effective_selected_variants = None
                    effective_override_all = False
            else:
                effective_selected_variants = None
                effective_override_all = False

        result = self.model.filter_tree(
            active_query,
            alias_catalog=alias_catalog,
            intent_resolver=intent_resolver,
            facet_filter=self._explicit_facet,
            selected_variant_ids=effective_selected_variants,
            variant_override_all=effective_override_all,
        )

        # Sync What & Variant chips from IntentResolution without mutating search_var.
        intent = result.intent_resolution
        self.active_facet = result.active_facet
        self._update_what_chip_styles()

        if intent is not None and len(intent.all_variants) >= 2:
            if effective_selected_variants is not None:
                active_set = frozenset(intent.active_variant_ids)
                if (
                    active_set
                    and active_set <= effective_selected_variants
                    and len(active_set) < intent.total_variant_count
                ):
                    self.selected_variant_ids = active_set
                    self._variant_override_all = False
                else:
                    self.selected_variant_ids = None
                    self._variant_override_all = False
            else:
                self.selected_variant_ids = None
                self._variant_override_all = bool(effective_override_all)
            self._last_variant_signature = intent.variant_reset_signature
            self._render_variant_chips(
                intent.all_variants,
                total_count=intent.total_variant_count,
                active_ids=intent.active_variant_ids,
            )
        else:
            self.selected_variant_ids = None
            self._variant_override_all = False
            self._last_variant_signature = ("", "", None)
            self._render_variant_chips((), total_count=0, active_ids=())

        self.filter_result = result
        self._set_alias_banner(result.alias_banner_text)

        if result.is_filtered:
            if not was_filtered:
                self._pre_filter_folder_id = self.current_folder_id
                self._navigated_during_filter = False
                self._filter_back_stack.clear()
                self._search_scope_folder_id = ROOT_ALL_ID
                self.page_offset = 0
            elif origin in ("facet_chip", "variant_chip"):
                # Tempering Lock 3: preserve narrowed in-filter folder if still non-empty.
                cur_scope = self._search_scope_folder_id
                if cur_scope != ROOT_ALL_ID and result.filtered_counts.get(cur_scope, (0, 0))[0] > 0:
                    self.page_offset = 0
                else:
                    self._search_scope_folder_id = ROOT_ALL_ID
                    self.current_folder_id = ROOT_ALL_ID
                    self.page_offset = 0
            elif not _preserve_same_tv_state:
                self._filter_back_stack.clear()
                self._search_scope_folder_id = ROOT_ALL_ID
                self._navigated_during_filter = False
                self.page_offset = 0
        else:
            self._filter_back_stack.clear()
            if was_filtered and not _preserve_same_tv_state:
                if (
                    not self._navigated_during_filter
                    and self._pre_filter_folder_id is not None
                    and self.model.is_folder(self._pre_filter_folder_id)
                ):
                    self.current_folder_id = self._pre_filter_folder_id
                elif (
                    self._navigated_during_filter
                    and self._pre_filter_folder_id is not None
                    and self.model.is_folder(self._pre_filter_folder_id)
                    and self._pre_filter_folder_id != self.current_folder_id
                ):
                    if not self.back_stack or self.back_stack[-1] != self._pre_filter_folder_id:
                        self.back_stack.append(self._pre_filter_folder_id)
            self._pre_filter_folder_id = None
            self._search_scope_folder_id = ROOT_ALL_ID
            self._navigated_during_filter = False
            if not _preserve_same_tv_state:
                self.page_offset = 0

        self._render_folder_pane()
        self._render_item_page(scroll_top=not _preserve_same_tv_state)
        self._update_address_bar()
        self.update_selection_bar()
        return result

    def clear_search(self) -> None:
        self._cancel_pending_search()
        self._explicit_facet = None
        self.selected_variant_ids = None
        self._variant_override_all = False
        self._last_variant_signature = ("", "", None)
        self.apply_filter("", origin="query")

    def _cancel_pending_search(self) -> None:
        if self._search_after_id is not None:
            try:
                self.container.after_cancel(self._search_after_id)
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._search_after_id = None

    def _cancel_pending_sash(self) -> None:
        if self._sash_after_id is not None:
            try:
                self.container.after_cancel(self._sash_after_id)
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._sash_after_id = None

    def schedule_filter(self) -> None:
        if self._suppress_search_trace:
            return
        self._cancel_pending_search()
        expected_gen = self.model_generation
        after_fn = getattr(self.container, "after", None)
        if callable(after_fn):
            try:
                self._search_after_id = after_fn(
                    SEARCH_DEBOUNCE_MS,
                    lambda gen=expected_gen: self._run_debounced_filter(gen),
                )
                return
            except (tk.TclError, AttributeError):
                pass
        self.apply_filter()

    def _run_debounced_filter(self, expected_gen: int | None = None) -> None:
        self._search_after_id = None
        if expected_gen is not None and expected_gen != self.model_generation:
            return
        self.apply_filter()

    # ------------------------------------------------------------------
    # Selection toggles & in-place row refreshes (zero reinsert)
    # ------------------------------------------------------------------
    def handle_folder_toggle(self, folder_id: str | None = None) -> bool:
        """Explicitly toggle tri-state selection for a Left-pane folder."""
        if self.model is None:
            return False
        target_id = folder_id
        if target_id is None and self.folder_tree is not None:
            try:
                target_id = str(self.folder_tree.focus() or "")
            except (tk.TclError, AttributeError):
                return False
        if not target_id or is_sentinel_iid(target_id) or not self.model.is_folder(target_id):
            return False
        return self.handle_item_activate(target_id)

    def toggle_focused_check(self) -> bool:
        """Toggle check state for the focused row in whichever pane last held focus."""
        if self.model is None:
            return False
        if self._last_focus_pane == "folders" and self.folder_tree is not None:
            try:
                fid = str(self.folder_tree.focus() or "")
            except (tk.TclError, AttributeError):
                fid = ""
            if fid and self.model.is_folder(fid):
                return self.handle_item_activate(fid)
        if self.tree is not None:
            try:
                iid = str(self.tree.focus() or "")
            except (tk.TclError, AttributeError):
                iid = ""
            if iid:
                return self.handle_item_activate(iid)
        if self.folder_tree is not None:
            try:
                fid = str(self.folder_tree.focus() or "")
            except (tk.TclError, AttributeError):
                fid = ""
            if fid:
                return self.handle_item_activate(fid)
        return False

    def handle_item_activate(self, iid: str | None = None) -> bool:
        """Toggle selection for one file leaf or folder and update both panes in place."""
        if self.model is None:
            return False
        target_iid = iid
        if target_iid is None:
            return self.toggle_focused_check()
        if not target_iid or is_sentinel_iid(target_iid):
            return False

        node = self.model.get_node(target_iid)
        if node is None:
            return False
        affected = self.model.toggle_node(
            target_iid,
            visible_leaf_ids=self._active_visible_leaf_ids(),
        )
        if not affected:
            return False

        if node.node_kind == "file":
            self._refresh_item_rows((target_iid,))
            self._refresh_folder_rows(affected)
        else:
            self._refresh_folder_rows(affected)
            self._refresh_item_rows(None)
        self.update_selection_bar()
        return True

    def _refresh_folder_rows(self, node_ids: tuple[str, ...] | None = None) -> None:
        if self.model is None or self.folder_tree is None:
            return
        if node_ids is None:
            candidates = list(self._materialized_folder_iids)
        else:
            # Always include ROOT_ALL_ID when materialized so top-level state stays exact.
            cand_set = [
                nid for nid in node_ids if nid in self._materialized_folder_iids
            ]
            if ROOT_ALL_ID in self._materialized_folder_iids and ROOT_ALL_ID not in cand_set:
                cand_set.append(ROOT_ALL_ID)
            candidates = cand_set

        for fid in candidates:
            label, values = self._folder_row_payload(fid)
            try:
                self.folder_tree.item(fid, text=label, values=values)
            except (tk.TclError, AttributeError, KeyError):
                self._materialized_folder_iids.discard(fid)
                continue

    def _refresh_item_rows(self, node_ids: tuple[str, ...] | None = None) -> None:
        if self.model is None or self.tree is None:
            return
        if node_ids is None:
            candidates = [
                iid for iid in self._materialized_iids if not is_sentinel_iid(iid)
            ]
        else:
            candidates = [
                iid
                for iid in node_ids
                if not is_sentinel_iid(iid) and iid in self._materialized_iids
            ]

        show_raw = self._show_raw_path()
        for iid in candidates:
            node = self.model.get_node(iid)
            if node is None or node.target is None:
                continue
            state = self.model.get_check_state(iid)
            name_text = node.target.raw_path if show_raw else node.target.asset_name
            label = f"{CHECK_MARKERS[state]} {name_text}"
            folder_lbl = self.model.qualified_folder_label(
                node.parent_id or ROOT_ALL_ID, show_raw_path=show_raw
            )
            ikey = icon_key_for_target(node.target)
            values = (
                format_bytes(node.target.size),
                _TYPE_DISPLAY_LABELS.get(ikey, "File"),
                node.target.manifest_name,
                folder_lbl,
            )
            try:
                self.tree.item(iid, text=label, values=values)
            except (tk.TclError, AttributeError, KeyError):
                self._materialized_iids.discard(iid)
                continue

    def refresh_rendered_labels(self, node_ids: tuple[str, ...] | None = None) -> None:
        """Refresh materialized rows across both panes in place without re-inserting."""
        self._refresh_folder_rows(node_ids)
        self._refresh_item_rows(node_ids)

    # ------------------------------------------------------------------
    # Pure event routers (Left folder pane & Right item pane)
    # ------------------------------------------------------------------
    def handle_folder_click(
        self,
        *,
        region: str,
        column: str,
        iid: str,
        element: str = "",
    ) -> str | None:
        """Left-pane click router: #1 (Sel) toggles check; #0/#2 navigate only."""
        if not iid or is_sentinel_iid(iid) or self.model is None:
            return None
        if region == "heading":
            return None
        elem_lower = str(element or "").casefold()
        if "indicator" in elem_lower or "disclosure" in elem_lower:
            return None
        if not self.model.is_folder(iid):
            return None
        self._last_focus_pane = "folders"
        if column == "#1":
            # Move Treeview keyboard focus without selection_set() so Space and
            # Toggle Check act on the clicked row without triggering navigation.
            if self.folder_tree is not None:
                focus_fn = getattr(self.folder_tree, "focus", None)
                if callable(focus_fn):
                    try:
                        focus_fn(iid)
                    except (tk.TclError, AttributeError):
                        pass
                focus_set_fn = getattr(self.folder_tree, "focus_set", None)
                if callable(focus_set_fn):
                    try:
                        focus_set_fn()
                    except (tk.TclError, AttributeError):
                        pass
            self.handle_folder_toggle(iid)
            return "break"
        self._programmatic_left_iids.clear()
        self.navigate_to(iid, push_history=True)
        return None

    def handle_folder_double_click(
        self,
        *,
        region: str,
        column: str,
        iid: str,
        element: str = "",
    ) -> str | None:
        """Suppress Tk expand/collapse on rapid double/triple clicks in Left #1 (Sel)."""
        if not iid or is_sentinel_iid(iid) or self.model is None:
            return None
        if region == "heading":
            return None
        elem_lower = str(element or "").casefold()
        if "indicator" in elem_lower or "disclosure" in elem_lower:
            return None
        if column == "#1":
            return "break"
        return None

    def on_folder_select(self, iid: str | None = None) -> bool:
        """Handle keyboard/selection changes in Left folder pane while suppressing echoes."""
        if self._suppress_folder_select_echo or self.model is None:
            return False
        target_iid = iid
        if target_iid is None and self.folder_tree is not None:
            try:
                sel = self.folder_tree.selection()
                target_iid = str(sel[0]) if sel else ""
            except (tk.TclError, AttributeError, IndexError):
                return False
        if not target_iid or is_sentinel_iid(target_iid):
            return False
        if target_iid in self._programmatic_left_iids:
            self._programmatic_left_iids.discard(target_iid)
            return False
        if not self._is_navigable_in_scope(target_iid):
            return False
        self._last_focus_pane = "folders"
        return self.navigate_to(target_iid, push_history=True)

    def handle_folder_key(self, keysym: str, iid: str | None = None) -> str | None:
        """Keyboard router for Left folder pane."""
        key = str(keysym or "").casefold()
        if key == "backspace":
            self.go_back()
            return "break"
        target_iid = iid
        if target_iid is None and self.folder_tree is not None:
            try:
                target_iid = str(self.folder_tree.focus() or "")
            except (tk.TclError, AttributeError):
                return "break"
        if key == "space":
            self._last_focus_pane = "folders"
            if target_iid:
                self.handle_folder_toggle(target_iid)
            return "break"
        if key in ("return", "kp_enter"):
            self._last_focus_pane = "folders"
            if target_iid and self._is_navigable_in_scope(target_iid):
                self._programmatic_left_iids.clear()
                self.navigate_to(target_iid, push_history=True)
            return "break"
        return None

    def handle_tree_click(
        self,
        *,
        region: str,
        iid: str,
        element: str = "",
    ) -> str | None:
        """Right-pane click router: single-click in #0 toggles file check in place."""
        if not iid:
            return None
        elem_lower = str(element or "").casefold()
        if "indicator" in elem_lower or "disclosure" in elem_lower:
            return None
        if is_sentinel_iid(iid):
            return "break"
        self._last_focus_pane = "items"
        if region == "tree" and self.model is not None:
            node = self.model.get_node(iid)
            if node is not None and node.node_kind == "file":
                self.handle_item_activate(iid)
        return None

    def handle_tree_double_click(
        self,
        *,
        region: str,
        iid: str,
        element: str = "",
    ) -> str | None:
        """Right-pane double-click router: prevents double-toggle in #0, toggles in cell."""
        if not iid:
            return None
        elem_lower = str(element or "").casefold()
        if "indicator" in elem_lower or "disclosure" in elem_lower:
            return None
        if is_sentinel_iid(iid):
            return "break"
        node = self.model.get_node(iid) if self.model is not None else None
        if node is not None and node.node_kind == "file":
            if region == "cell":
                self.handle_item_activate(iid)
            return "break"
        return None

    def handle_tree_triple_click(self, *, iid: str) -> str | None:
        """Prevent accidental triple-clicks on files from triple-toggling."""
        if not iid:
            return None
        if is_sentinel_iid(iid):
            return "break"
        node = self.model.get_node(iid) if self.model is not None else None
        if node is not None and node.node_kind == "file":
            return "break"
        return None

    def handle_tree_key(self, keysym: str, iid: str | None = None) -> str | None:
        """Right-pane keyboard router: Space/Return toggle file; BackSpace goes back."""
        key = str(keysym or "").casefold()
        if key == "backspace":
            self.go_back()
            return "break"
        target_iid = iid
        if target_iid is None:
            try:
                target_iid = str(self.tree.focus() or "")
            except (tk.TclError, AttributeError):
                return "break"
        if key == "space":
            self._last_focus_pane = "items"
            if target_iid:
                self.handle_item_activate(target_iid)
            return "break"
        if key in ("return", "kp_enter"):
            if not target_iid or is_sentinel_iid(target_iid):
                return "break"
            node = self.model.get_node(target_iid) if self.model is not None else None
            if node is None:
                return "break"
            if node.node_kind == "file":
                self._last_focus_pane = "items"
                self.handle_item_activate(target_iid)
                return "break"
            if self.model is not None and self.model.is_folder(target_iid):
                self.navigate_to(target_iid, push_history=True)
            return "break"
        return None

    # ------------------------------------------------------------------
    # Toolbar & selection bar actions
    # ------------------------------------------------------------------
    def _iter_materialized_iids(self) -> list[str]:
        """Return materialized iids across both panes (used by hygiene/smoke tests)."""
        result: list[str] = []
        for tv in (self.folder_tree, self.tree):
            if tv is None:
                continue
            try:
                stack = list(tv.get_children(""))
            except TypeError:
                stack = list(tv.get_children())
            except (tk.TclError, AttributeError):
                continue
            while stack:
                iid = stack.pop()
                result.append(iid)
                try:
                    stack.extend(tv.get_children(iid))
                except (TypeError, tk.TclError, AttributeError):
                    continue
        return result

    def toggle_raw_path(self) -> None:
        """Switch folder/breadcrumb/item labels between friendly and raw CDN paths."""
        if self.model is None:
            return
        needs_resort = False
        if self._user_sorted_primary_col and self.sort_key in ("path", "name"):
            new_key: ItemSortKey = "path" if self._show_raw_path() else "name"
            if new_key != self.sort_key:
                self.sort_key = new_key
                needs_resort = True
        elif self.sort_key == "folder":
            needs_resort = True

        self._refresh_folder_rows(None)
        if needs_resort:
            self.page_offset = 0
            self._render_item_page(scroll_top=True)
        else:
            self._refresh_item_rows(None)
            eff_folder, _vis, mode = self.resolve_item_scope()
            total = self.current_page.total if self.current_page is not None else 0
            self._update_right_header(eff_folder, mode, total)
        self._update_address_bar()

    def expand_groups(self) -> None:
        """Expand CDN roots and nested folder groups in the Left pane."""
        if self.model is None or self.folder_tree is None:
            return
        for fid in list(self._materialized_folder_iids):
            if self.model.folder_children(fid, visible_node_ids=self._active_visible_node_ids()):
                try:
                    self.folder_tree.item(fid, open=True)
                except (tk.TclError, AttributeError, KeyError):
                    continue

    def collapse_all(self) -> None:
        """Collapse nested folders in the Left pane while keeping ``CDN`` open."""
        if self.model is None or self.folder_tree is None:
            return
        for fid in list(self._materialized_folder_iids):
            try:
                self.folder_tree.item(fid, open=(fid == ROOT_ALL_ID))
            except (tk.TclError, AttributeError, KeyError):
                continue

    def clear_selection(self) -> None:
        if self.model is None:
            return
        self.model.clear_selection()
        self.refresh_rendered_labels(None)
        self.update_selection_bar()

    def update_selection_bar(self) -> None:
        """Update bottom selection summary in O(1) using incremental model stats."""
        busy = self._is_busy()
        if self.model is None:
            self._set_var(self.selection_summary_var, "Selected: 0 files (0 B)")
            for btn in (
                self.btn_send_to_download,
                self.btn_clear_selection,
                self.btn_toggle_check,
            ):
                self._set_widget_state(btn, "disabled")
            return

        stats = self.model.get_selection_stats(
            visible_leaf_ids=self._active_visible_leaf_ids()
        )
        notes: list[str] = []
        if stats.hidden_selected_count > 0:
            notes.append(f"{stats.hidden_selected_count:,} outside current filter")
        if stats.cdb_selected_count > 0:
            notes.append(f"{stats.cdb_selected_count:,} CDB/sig isolated")
        suffix = f" · {'; '.join(notes)}" if notes else ""
        self._set_var(
            self.selection_summary_var,
            f"Selected: {stats.selected_count:,} file(s) "
            f"({format_bytes(stats.selected_bytes)}){suffix}",
        )
        btn_state = "disabled" if busy or stats.selected_count <= 0 else "normal"
        toggle_state = "disabled" if busy else "normal"
        self._set_widget_state(self.btn_send_to_download, btn_state)
        self._set_widget_state(self.btn_clear_selection, btn_state)
        self._set_widget_state(self.btn_toggle_check, toggle_state)

    def send_selection(self) -> ExplorerHandoffPlan:
        """Build sorted target tuples ONLY when sending selection to Download."""
        if self._is_busy() or self.model is None:
            return ExplorerHandoffPlan(action="empty")
        targets = self.model.get_selected_targets()
        plan = build_explorer_handoff_plan(targets)
        if plan.action != "empty":
            self.on_send_selection(plan)
        return plan

    # ------------------------------------------------------------------
    # Sash placement, dynamic wraplength, and lifecycle cleanup
    # ------------------------------------------------------------------
    def place_initial_sash(self, width_override: int | None = None) -> int | None:
        """Place the 2-pane sash once the PanedWindow has a real width (>= 200px)."""
        self._sash_after_id = None
        if self._sash_placed or self.paned is None:
            return None
        try:
            exists_fn = getattr(self.paned, "winfo_exists", None)
            if callable(exists_fn) and not exists_fn():
                return None
            if width_override is None:
                mapped_fn = getattr(self.paned, "winfo_ismapped", None)
                if callable(mapped_fn) and not mapped_fn():
                    return None
                width = int(self.paned.winfo_width())
            else:
                width = int(width_override)
        except (tk.TclError, AttributeError, ValueError):
            return None
        if width < 200:
            return None
        sash_x = compute_initial_sash(
            width,
            self.left_min_px,
            self.right_min_px,
            self.sash_width_px,
        )
        try:
            self.paned.sash_place(0, sash_x, 1)
            if width >= self.left_min_px + self.right_min_px + self.sash_width_px:
                self._sash_placed = True
            return sash_x
        except (tk.TclError, AttributeError):
            return None

    def _schedule_sash_placement(self) -> None:
        if self._sash_placed or self.paned is None or self._sash_after_id is not None:
            return
        after_idle_fn = getattr(self.container, "after_idle", None)
        if callable(after_idle_fn):
            try:
                self._sash_after_id = after_idle_fn(self.place_initial_sash)
                return
            except (tk.TclError, AttributeError):
                pass
        self.place_initial_sash()

    def handle_container_configure(self, width: int) -> None:
        action_reserve = 0
        for btn in (self.btn_alias_inspector, self.btn_edit_aliases):
            if btn is not None:
                try:
                    if btn.winfo_manager():
                        action_reserve += max(60, int(btn.winfo_reqwidth()) + 6)
                except (tk.TclError, AttributeError, ValueError):
                    pass
        wrap = min(700, compute_banner_wraplength(max(120, int(width) - action_reserve - 24)))
        if wrap != self._last_wraplength:
            self._last_wraplength = wrap
            try:
                self.alias_banner_label.configure(wraplength=wrap)
            except (tk.TclError, AttributeError):
                pass
        if abs(int(width) - self._last_chip_reflow_width) >= 12:
            self._last_chip_reflow_width = int(width)
            self._reflow_all_chips(int(width))
        if not self._sash_placed:
            self._schedule_sash_placement()

    def dispose(self) -> None:
        """Cancel pending timers, detach traces, and release Tk PhotoImage references."""
        self._cancel_pending_search()
        self._cancel_pending_sash()
        self._cancel_pending_chip_reflow()
        if self._search_trace_id is not None and self.search_var is not None:
            trace_remove = getattr(self.search_var, "trace_remove", None)
            if callable(trace_remove):
                try:
                    trace_remove("write", self._search_trace_id)
                except (tk.TclError, AttributeError, ValueError):
                    pass
            self._search_trace_id = None
        self._icon_images.clear()
        self._programmatic_left_iids.clear()
        self.back_stack.clear()
        self._filter_back_stack.clear()


def build_explorer_tab(
    parent: ttk.Widget,
    *,
    on_load_manifests: Callable[[bool], None],
    on_send_selection: Callable[[ExplorerHandoffPlan], None],
    resolve_alias_catalog: Callable[[], Any] | None = None,
    resolve_intent_resolver: Callable[[], Any] | None = None,
    on_open_alias_inspector: Callable[[], None] | None = None,
    on_edit_user_aliases: Callable[[], None] | None = None,
    bind_tooltip: Callable[[tk.Widget, Callable[[Any], str]], None] | None = None,
    page_size: int = DEFAULT_CHILDREN_PAGE_SIZE,
    is_busy: Callable[[], bool] | None = None,
    border_color: str = DEFAULT_EXPLORER_BORDER_COLOR,
    surface_color: str = DEFAULT_EXPLORER_SURFACE_COLOR,
) -> ExplorerTabWidgets:
    """Build the decoupled 2-pane Explorer tab using pure grid + PanedWindow.add()."""
    container = ttk.Frame(parent, padding=10)
    container.columnconfigure(0, weight=1)
    container.rowconfigure(4, weight=1)

    # Startup-DPI metrics & dedicated Explorer.Treeview style (no icon clipping).
    try:
        tk_scaling = float(container.tk.call("tk", "scaling"))
    except (tk.TclError, AttributeError, ValueError):
        tk_scaling = STANDARD_TK_SCALING
    icon_px = compute_icon_px(tk_scaling)
    style = ttk.Style(container)
    linespace = resolve_treeview_font_linespace(container, style)
    rowheight_px = compute_explorer_rowheight(linespace, icon_px)
    try:
        style.configure("Explorer.Treeview", rowheight=rowheight_px)
    except tk.TclError:
        pass
    try:
        card_bg = str(style.lookup("Card.TFrame", "background") or "").strip()
    except tk.TclError:
        card_bg = ""
    crumb_bg = card_bg or surface_color
    try:
        style.configure(
            "ExplorerBreadcrumb.Toolbutton",
            background=crumb_bg,
            padding=(4, 2),
        )
        style.map(
            "ExplorerBreadcrumb.Toolbutton",
            background=[
                ("pressed", border_color),
                ("active", border_color),
                ("disabled", crumb_bg),
            ],
        )
        style.configure("ExplorerPager.TButton", padding=(3, 2))
        accent_bg = (
            str(style.lookup("Primary.TButton", "background") or "").strip()
            or DEFAULT_EXPLORER_ACCENT_COLOR
        )
        accent_fg = (
            str(style.lookup("Primary.TButton", "foreground") or "").strip()
            or "#FFFFFF"
        )
        try:
            from tkinter import font as tkfont

            base_f = tkfont.nametofont("TkDefaultFont")
            actual = base_f.actual()
            chip_bold_font: Any = (
                actual.get("family", "TkDefaultFont"),
                actual.get("size", 9),
                "bold",
            )
        except Exception:
            chip_bold_font = ("TkDefaultFont", 9, "bold")
        style.configure("ExplorerChip.TButton", padding=(5, 1))
        style.configure(
            "ExplorerChipActive.TButton",
            padding=(5, 1),
            background=accent_bg,
            foreground=accent_fg,
            font=chip_bold_font,
        )
        style.map(
            "ExplorerChipActive.TButton",
            background=[("active", accent_bg), ("!disabled", accent_bg)],
            foreground=[("active", accent_fg), ("!disabled", accent_fg)],
        )
        style.configure("ExplorerLink.Toolbutton", background=crumb_bg, padding=(4, 1))
    except tk.TclError:
        pass
    left_min_px = _scale_px(DEFAULT_LEFT_PANE_MIN_PX, tk_scaling)
    right_min_px = _scale_px(DEFAULT_RIGHT_PANE_MIN_PX, tk_scaling)
    sash_width_px = _scale_px(DEFAULT_SASH_WIDTH_PX, tk_scaling)
    icon_images = build_icon_images(container, icon_px)

    # Row 0: Toolbar (two compact grid rows inside Card.TFrame)
    toolbar = ttk.Frame(container, style="Card.TFrame", padding=8)
    toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
    toolbar.columnconfigure(3, weight=1)

    btn_load_manifests = ttk.Button(
        toolbar,
        text="Load Manifests",
        style="Primary.TButton",
        command=lambda: on_load_manifests(False),
    )
    btn_load_manifests.grid(row=0, column=0, padx=(0, 6), pady=(0, 6), sticky="w")

    btn_refresh_manifests = ttk.Button(
        toolbar,
        text="Refresh",
        command=lambda: on_load_manifests(True),
    )
    btn_refresh_manifests.grid(row=0, column=1, padx=(0, 12), pady=(0, 6), sticky="w")

    truth_version_var = tk.StringVar(value="TruthVersion: not loaded")
    truth_version_label = ttk.Label(
        toolbar,
        textvariable=truth_version_var,
        style="Muted.TLabel",
        width=1,
        anchor="w",
    )
    truth_version_label.grid(row=0, column=2, columnspan=3, sticky="ew", padx=(0, 6), pady=(0, 6))

    raw_path_var = tk.BooleanVar(value=False)
    raw_path_check = ttk.Checkbutton(
        toolbar,
        text="Raw CDN Path",
        variable=raw_path_var,
    )
    raw_path_check.grid(row=0, column=5, padx=(8, 6), pady=(0, 6), sticky="e")

    btn_expand_groups = ttk.Button(toolbar, text="Expand Groups")
    btn_expand_groups.grid(row=0, column=6, padx=(0, 6), pady=(0, 6), sticky="e")

    btn_collapse_all = ttk.Button(toolbar, text="Collapse All")
    btn_collapse_all.grid(row=0, column=7, pady=(0, 6), sticky="e")

    ttk.Label(toolbar, text="Filter / Alias:", style="Card.TLabel").grid(
        row=1, column=0, sticky="w", padx=(0, 6)
    )
    search_var = tk.StringVar(value="")
    search_entry = ttk.Entry(toolbar, textvariable=search_var)
    search_entry.grid(row=1, column=1, columnspan=5, sticky="ew", padx=(0, 6))

    btn_clear_search = ttk.Button(toolbar, text="Clear Filter")
    btn_clear_search.grid(row=1, column=6, padx=(0, 6), sticky="e")

    btn_clear_selection = ttk.Button(toolbar, text="Clear Selection", state="disabled")
    btn_clear_selection.grid(row=1, column=7, sticky="e")

    # Row 1: Wrap-aware What & Dynamic Variant Chip Toolbar (per-row ttk.Frames)
    chip_toolbar_frame = ttk.Frame(container, style="Card.TFrame", padding=(6, 4))
    chip_toolbar_frame.grid(row=1, column=0, sticky="ew", pady=(0, 4))
    chip_toolbar_frame.columnconfigure(0, weight=1)

    what_chip_container = ttk.Frame(chip_toolbar_frame, style="Card.TFrame")
    what_chip_container.grid(row=0, column=0, sticky="ew")
    what_row_frames = tuple(
        ttk.Frame(what_chip_container, style="Card.TFrame")
        for _ in range(MAX_CHIP_WRAP_ROWS)
    )
    for r_idx, rframe in enumerate(what_row_frames):
        rframe.grid(row=r_idx, column=0, sticky="w")
        if r_idx > 1:
            rframe.grid_remove()

    what_chip_buttons: dict[FacetKey, ttk.Button] = {}
    for idx, fkey in enumerate(FACET_ORDER):
        spec = FACET_SPECS[fkey]
        btn = ttk.Button(
            what_chip_container,
            text=spec.label,
            width=0,
            style="ExplorerChipActive.TButton" if fkey == "all" else "ExplorerChip.TButton",
        )
        # Conservative initial 2-row wrap (4 chips/row) keeps 150%-DPI reqwidth <= 940.
        init_r = 0 if idx < 4 else 1
        init_c = idx if idx < 4 else (idx - 4)
        btn.grid(
            in_=what_row_frames[init_r],
            row=0,
            column=init_c,
            padx=(0, DEFAULT_CHIP_GAP_PX),
            pady=1,
            sticky="w",
        )
        what_chip_buttons[fkey] = btn

    variant_chip_container = ttk.Frame(chip_toolbar_frame, style="Card.TFrame")
    variant_chip_container.grid(row=1, column=0, sticky="ew", pady=(3, 0))
    variant_row_frames = tuple(
        ttk.Frame(variant_chip_container, style="Card.TFrame")
        for _ in range(MAX_CHIP_WRAP_ROWS)
    )
    for r_idx, rframe in enumerate(variant_row_frames):
        rframe.grid(row=r_idx, column=0, sticky="w")
        rframe.grid_remove()

    variant_all_button = ttk.Button(
        variant_chip_container,
        text="All",
        width=0,
        style="ExplorerChipActive.TButton",
    )
    variant_chip_buttons = tuple(
        ttk.Button(
            variant_chip_container,
            text="",
            width=0,
            style="ExplorerChip.TButton",
        )
        for _ in range(MAX_VARIANT_CHIPS)
    )
    variant_overflow_var = tk.StringVar(value="")
    variant_overflow_label = ttk.Label(
        variant_chip_container,
        textvariable=variant_overflow_var,
        style="Muted.TLabel",
    )
    variant_chip_container.grid_remove()

    # Row 2: Dedicated alias/intent banner strictly OUTSIDE both Treeviews (G-06)
    alias_banner_frame = ttk.Frame(container, padding=(4, 0))
    alias_banner_frame.grid(row=2, column=0, sticky="ew", pady=(0, 4))
    alias_banner_frame.columnconfigure(0, weight=1)

    alias_banner_var = tk.StringVar(value="")
    alias_banner_label = ttk.Label(
        alias_banner_frame,
        textvariable=alias_banner_var,
        style="Muted.TLabel",
        wraplength=DEFAULT_INITIAL_BANNER_WRAPLENGTH,
        justify="left",
    )
    alias_banner_label.grid(row=0, column=0, sticky="ew", padx=(0, 6))

    btn_alias_inspector: ttk.Button | None = None
    btn_edit_aliases: ttk.Button | None = None
    if callable(on_open_alias_inspector):
        btn_alias_inspector = ttk.Button(
            alias_banner_frame,
            text="Alias Inspector",
            width=0,
            style="ExplorerLink.Toolbutton",
            command=on_open_alias_inspector,
        )
        btn_alias_inspector.grid(row=0, column=1, sticky="e", padx=(0, 4))
    if callable(on_edit_user_aliases):
        btn_edit_aliases = ttk.Button(
            alias_banner_frame,
            text="Edit Aliases...",
            width=0,
            style="ExplorerLink.Toolbutton",
            command=on_edit_user_aliases,
        )
        btn_edit_aliases.grid(row=0, column=2, sticky="e")
    alias_banner_frame.grid_remove()

    # Row 3: Top Read-Only Clickable Breadcrumb Address Bar (fixed 4-slot pool)
    address_bar = ttk.Frame(container, style="Card.TFrame", padding=(6, 4))
    address_bar.grid(row=3, column=0, sticky="ew", pady=(0, 6))
    address_bar.columnconfigure(11, weight=1)

    btn_back = ttk.Button(address_bar, text="< Back", width=7, state="disabled")
    btn_back.grid(row=0, column=0, padx=(0, 4), sticky="w")

    btn_up = ttk.Button(address_bar, text="^ Up", width=6, state="disabled")
    btn_up.grid(row=0, column=1, padx=(0, 8), sticky="w")

    breadcrumb_var = tk.StringVar(value="")
    breadcrumb_buttons_list: list[ttk.Button] = []
    breadcrumb_seps_list: list[ttk.Label] = []
    for slot_idx in range(BREADCRUMB_SLOT_COUNT):
        btn_col = 2 + slot_idx * 2
        sep_col = btn_col + 1
        seg_btn = ttk.Button(
            address_bar,
            text="",
            style="ExplorerBreadcrumb.Toolbutton",
        )
        seg_btn.grid(row=0, column=btn_col, padx=(0, 2), sticky="w")
        seg_btn.grid_remove()
        breadcrumb_buttons_list.append(seg_btn)

        sep_lbl = ttk.Label(address_bar, text=">", style="Muted.TLabel")
        sep_lbl.grid(row=0, column=sep_col, padx=(2, 2), sticky="w")
        sep_lbl.grid_remove()
        breadcrumb_seps_list.append(sep_lbl)

    breadcrumb_search_label = ttk.Label(
        address_bar,
        text="Search Results",
        style="Section.TLabel",
    )
    breadcrumb_search_label.grid(row=0, column=10, padx=(2, 4), sticky="w")
    breadcrumb_search_label.grid_remove()

    # Row 4: 2-Pane Horizontal Split (classic tk.PanedWindow supports per-pane minsize)
    paned = tk.PanedWindow(
        container,
        orient="horizontal",
        sashwidth=sash_width_px,
        bg=surface_color,
        bd=0,
        relief="flat",
        showhandle=False,
    )
    paned.grid(row=4, column=0, sticky="nsew")

    # Left Pane: Virtual CDN Folder Tree (folders only, zero sentinels)
    folder_tree_frame = build_bordered_tree_frame(
        paned,
        border_color=border_color,
        surface_color=surface_color,
    )
    folder_tree = ttk.Treeview(
        folder_tree_frame,
        columns=("check", "count"),
        show="tree headings",
        selectmode="browse",
        style="Explorer.Treeview",
    )
    folder_tree.heading("#0", text="Folder", anchor="w")
    folder_tree.heading("check", text="Sel", anchor="center")
    folder_tree.heading("count", text="Items", anchor="e")
    folder_tree.column("#0", width=_scale_px(96, tk_scaling), minwidth=_scale_px(80, tk_scaling), anchor="w", stretch=True)
    folder_tree.column("check", width=_scale_px(34, tk_scaling), minwidth=_scale_px(30, tk_scaling), anchor="center", stretch=False)
    folder_tree.column("count", width=_scale_px(60, tk_scaling), minwidth=_scale_px(50, tk_scaling), anchor="e", stretch=False)

    f_vscroll = ttk.Scrollbar(folder_tree_frame, orient="vertical", command=folder_tree.yview)
    f_hscroll = ttk.Scrollbar(folder_tree_frame, orient="horizontal", command=folder_tree.xview)
    folder_tree.configure(yscrollcommand=f_vscroll.set, xscrollcommand=f_hscroll.set)
    folder_tree.grid(row=0, column=0, sticky="nsew")
    f_vscroll.grid(row=0, column=1, sticky="ns")
    f_hscroll.grid(row=1, column=0, sticky="ew")

    # Right Pane: Header + Bounded Item Treeview (<= 250 rows) + Compact Pager Strip
    right_pane = ttk.Frame(paned)
    right_pane.columnconfigure(0, weight=1)
    right_pane.rowconfigure(1, weight=1)

    right_header_var = tk.StringVar(value="")
    right_header_label = ttk.Label(
        right_pane,
        textvariable=right_header_var,
        style="Muted.TLabel",
        width=1,
        anchor="w",
    )
    right_header_label.grid(row=0, column=0, sticky="ew", padx=2, pady=(0, 4))

    tree_frame = build_bordered_tree_frame(
        right_pane,
        border_color=border_color,
        surface_color=surface_color,
    )
    tree_frame.grid(row=1, column=0, sticky="nsew")

    tree = ttk.Treeview(
        tree_frame,
        columns=("size", "type", "manifest", "folder"),
        show="tree headings",
        selectmode="browse",
        style="Explorer.Treeview",
    )
    tree.heading("#0", text="Name / Path", anchor="w")
    tree.heading("size", text="Size", anchor="e")
    tree.heading("type", text="Type", anchor="w")
    tree.heading("manifest", text="Manifest", anchor="w")
    tree.heading("folder", text="Folder / Group", anchor="w")
    tree.column("#0", width=_scale_px(110, tk_scaling), minwidth=_scale_px(84, tk_scaling), anchor="w", stretch=True)
    tree.column("size", width=_scale_px(56, tk_scaling), minwidth=_scale_px(48, tk_scaling), anchor="e", stretch=False)
    tree.column("type", width=_scale_px(54, tk_scaling), minwidth=_scale_px(48, tk_scaling), anchor="w", stretch=False)
    tree.column("manifest", width=_scale_px(70, tk_scaling), minwidth=_scale_px(56, tk_scaling), anchor="w", stretch=False)
    tree.column("folder", width=_scale_px(70, tk_scaling), minwidth=_scale_px(56, tk_scaling), anchor="w", stretch=False)

    v_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
    h_scroll = ttk.Scrollbar(tree_frame, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)
    tree.grid(row=0, column=0, sticky="nsew")
    v_scroll.grid(row=0, column=1, sticky="ns")
    h_scroll.grid(row=1, column=0, sticky="ew")

    # Compact Right-pane fixed-window pagination bar (hidden when total <= page_size)
    pager_frame = ttk.Frame(right_pane, padding=(2, 4, 2, 0))
    pager_frame.grid(row=2, column=0, sticky="ew")
    pager_frame.columnconfigure(2, weight=1)

    btn_first_page = ttk.Button(
        pager_frame, text="|<", width=3, style="ExplorerPager.TButton", state="disabled"
    )
    btn_first_page.grid(row=0, column=0, padx=(0, 2), sticky="w")

    btn_prev_page = ttk.Button(
        pager_frame, text="< Prev", width=6, style="ExplorerPager.TButton", state="disabled"
    )
    btn_prev_page.grid(row=0, column=1, padx=(0, 4), sticky="w")

    page_status_var = tk.StringVar(value="Page 1 / 1 (0 of 0)")
    page_status_label = ttk.Label(
        pager_frame,
        textvariable=page_status_var,
        style="Muted.TLabel",
        width=1,
        anchor="w",
    )
    page_status_label.grid(row=0, column=2, sticky="ew")

    btn_next_page = ttk.Button(
        pager_frame, text="Next >", width=6, style="ExplorerPager.TButton", state="disabled"
    )
    btn_next_page.grid(row=0, column=3, padx=(4, 2), sticky="e")

    btn_last_page = ttk.Button(
        pager_frame, text=">|", width=3, style="ExplorerPager.TButton", state="disabled"
    )
    btn_last_page.grid(row=0, column=4, sticky="e")
    pager_frame.grid_remove()

    paned.add(folder_tree_frame, minsize=left_min_px, stretch="never")
    paned.add(right_pane, minsize=right_min_px, stretch="always")

    # Row 5: Bottom selection summary bar
    bottom = ttk.Frame(container, style="Card.TFrame", padding=8)
    bottom.grid(row=5, column=0, sticky="ew", pady=(6, 0))
    bottom.columnconfigure(0, weight=1)

    selection_summary_var = tk.StringVar(value="Selected: 0 files (0 B)")
    selection_summary_label = ttk.Label(
        bottom,
        textvariable=selection_summary_var,
        style="Section.TLabel",
        width=1,
        anchor="w",
    )
    selection_summary_label.grid(row=0, column=0, sticky="ew", padx=(0, 6))

    btn_toggle_check = ttk.Button(
        bottom,
        text="Toggle Check (Space)",
        state="disabled",
    )
    btn_toggle_check.grid(row=0, column=1, sticky="e", padx=(10, 6))

    btn_send_to_download = ttk.Button(
        bottom,
        text="Send Selection to Download",
        style="Primary.TButton",
        state="disabled",
    )
    btn_send_to_download.grid(row=0, column=2, sticky="e")

    widgets = ExplorerTabWidgets(
        container=container,
        btn_load_manifests=btn_load_manifests,
        btn_refresh_manifests=btn_refresh_manifests,
        truth_version_var=truth_version_var,
        truth_version_label=truth_version_label,
        search_var=search_var,
        search_entry=search_entry,
        btn_clear_search=btn_clear_search,
        raw_path_var=raw_path_var,
        raw_path_check=raw_path_check,
        btn_expand_groups=btn_expand_groups,
        btn_collapse_all=btn_collapse_all,
        btn_clear_selection=btn_clear_selection,
        alias_banner_var=alias_banner_var,
        alias_banner_label=alias_banner_label,
        tree=tree,
        selection_summary_var=selection_summary_var,
        selection_summary_label=selection_summary_label,
        btn_send_to_download=btn_send_to_download,
        on_load_manifests=on_load_manifests,
        on_send_selection=on_send_selection,
        resolve_alias_catalog=resolve_alias_catalog,
        resolve_intent_resolver=resolve_intent_resolver,
        on_open_alias_inspector=on_open_alias_inspector,
        on_edit_user_aliases=on_edit_user_aliases,
        page_size=page_size,
        is_busy=is_busy,
        btn_toggle_check=btn_toggle_check,
        alias_banner_frame=alias_banner_frame,
        btn_alias_inspector=btn_alias_inspector,
        btn_edit_aliases=btn_edit_aliases,
        chip_toolbar_frame=chip_toolbar_frame,
        what_chip_container=what_chip_container,
        what_row_frames=what_row_frames,
        what_chip_buttons=what_chip_buttons,
        variant_chip_container=variant_chip_container,
        variant_row_frames=variant_row_frames,
        variant_all_button=variant_all_button,
        variant_chip_buttons=variant_chip_buttons,
        variant_overflow_label=variant_overflow_label,
        variant_overflow_var=variant_overflow_var,
        tree_frame=tree_frame,
        folder_tree=folder_tree,
        folder_tree_frame=folder_tree_frame,
        paned=paned,
        btn_back=btn_back,
        btn_up=btn_up,
        breadcrumb_var=breadcrumb_var,
        breadcrumb_buttons=tuple(breadcrumb_buttons_list),
        breadcrumb_separators=tuple(breadcrumb_seps_list),
        breadcrumb_search_label=breadcrumb_search_label,
        right_header_var=right_header_var,
        right_header_label=right_header_label,
        pager_frame=pager_frame,
        btn_first_page=btn_first_page,
        btn_prev_page=btn_prev_page,
        btn_next_page=btn_next_page,
        btn_last_page=btn_last_page,
        page_status_var=page_status_var,
        page_status_label=page_status_label,
        left_min_px=left_min_px,
        right_min_px=right_min_px,
        sash_width_px=sash_width_px,
        icon_px=icon_px,
        rowheight_px=rowheight_px,
        _icon_images=icon_images,
    )

    # Wire widget callbacks
    raw_path_check.configure(command=widgets.toggle_raw_path)
    btn_expand_groups.configure(command=widgets.expand_groups)
    btn_collapse_all.configure(command=widgets.collapse_all)
    btn_clear_search.configure(command=widgets.clear_search)
    btn_clear_selection.configure(command=widgets.clear_selection)
    btn_toggle_check.configure(command=widgets.toggle_focused_check)
    btn_send_to_download.configure(command=widgets.send_selection)
    btn_back.configure(command=widgets.go_back)
    btn_up.configure(command=widgets.go_up)
    btn_first_page.configure(command=widgets.go_first_page)
    btn_prev_page.configure(command=widgets.go_prev_page)
    btn_next_page.configure(command=widgets.go_next_page)
    btn_last_page.configure(command=widgets.go_last_page)
    for fkey, chip_btn in what_chip_buttons.items():
        chip_btn.configure(command=lambda fk=fkey: widgets.select_facet(fk))
    variant_all_button.configure(command=widgets.select_all_variants)
    for v_idx, v_btn in enumerate(variant_chip_buttons):
        v_btn.configure(command=lambda idx=v_idx: widgets._on_variant_slot_click(idx))
    for slot_idx, seg_btn in enumerate(breadcrumb_buttons_list):
        seg_btn.configure(command=lambda idx=slot_idx: widgets._on_breadcrumb_slot_click(idx))

    for col_id in ("#0", "size", "type", "manifest", "folder"):
        tree.heading(col_id, command=lambda c=col_id: widgets.sort_by_column(c))

    widgets._search_trace_id = search_var.trace_add(
        "write", lambda *_args: widgets.schedule_filter()
    )

    # Left folder pane bindings
    def _on_folder_click(event: Any) -> str | None:
        try:
            region = str(folder_tree.identify_region(event.x, event.y) or "")
            column = str(folder_tree.identify_column(event.x) or "")
            iid = str(folder_tree.identify_row(event.y) or "")
            element = str(folder_tree.identify_element(event.x, event.y) or "")
        except (tk.TclError, AttributeError):
            return None
        return widgets.handle_folder_click(
            region=region, column=column, iid=iid, element=element
        )

    def _on_folder_double_click(event: Any) -> str | None:
        try:
            region = str(folder_tree.identify_region(event.x, event.y) or "")
            column = str(folder_tree.identify_column(event.x) or "")
            iid = str(folder_tree.identify_row(event.y) or "")
            element = str(folder_tree.identify_element(event.x, event.y) or "")
        except (tk.TclError, AttributeError):
            return None
        return widgets.handle_folder_double_click(
            region=region, column=column, iid=iid, element=element
        )

    def _on_folder_key(event: Any) -> str | None:
        keysym = str(getattr(event, "keysym", "") or "")
        return widgets.handle_folder_key(keysym)

    folder_tree.bind("<FocusIn>", lambda _e: setattr(widgets, "_last_focus_pane", "folders"), add="+")
    folder_tree.bind("<Button-1>", _on_folder_click, add="+")
    folder_tree.bind("<Double-Button-1>", _on_folder_double_click, add="+")
    folder_tree.bind("<Triple-Button-1>", _on_folder_double_click, add="+")
    folder_tree.bind("<<TreeviewSelect>>", lambda _e: widgets.on_folder_select(), add="+")
    folder_tree.bind("<space>", _on_folder_key, add="+")
    folder_tree.bind("<Return>", _on_folder_key, add="+")
    folder_tree.bind("<BackSpace>", _on_folder_key, add="+")
    folder_tree.bind("<Alt-Left>", lambda _e: (widgets.go_back(), "break")[1], add="+")
    folder_tree.bind("<Alt-Up>", lambda _e: (widgets.go_up(), "break")[1], add="+")

    # Right item list bindings
    def _on_tree_click(event: Any) -> str | None:
        try:
            region = str(tree.identify_region(event.x, event.y) or "")
            iid = str(tree.identify_row(event.y) or "")
            element = str(tree.identify_element(event.x, event.y) or "")
        except (tk.TclError, AttributeError):
            return None
        return widgets.handle_tree_click(region=region, iid=iid, element=element)

    def _on_tree_double_click(event: Any) -> str | None:
        try:
            region = str(tree.identify_region(event.x, event.y) or "")
            iid = str(tree.identify_row(event.y) or "")
            element = str(tree.identify_element(event.x, event.y) or "")
        except (tk.TclError, AttributeError):
            return None
        return widgets.handle_tree_double_click(region=region, iid=iid, element=element)

    def _on_tree_triple_click(event: Any) -> str | None:
        try:
            iid = str(tree.identify_row(event.y) or "")
        except (tk.TclError, AttributeError):
            return None
        return widgets.handle_tree_triple_click(iid=iid)

    def _on_tree_key(event: Any) -> str | None:
        keysym = str(getattr(event, "keysym", "") or "")
        return widgets.handle_tree_key(keysym)

    tree.bind("<FocusIn>", lambda _e: setattr(widgets, "_last_focus_pane", "items"), add="+")
    tree.bind("<Button-1>", _on_tree_click, add="+")
    tree.bind("<Double-Button-1>", _on_tree_double_click, add="+")
    tree.bind("<Triple-Button-1>", _on_tree_triple_click, add="+")
    tree.bind("<space>", _on_tree_key, add="+")
    tree.bind("<Return>", _on_tree_key, add="+")
    tree.bind("<BackSpace>", _on_tree_key, add="+")
    tree.bind("<Alt-Left>", lambda _e: (widgets.go_back(), "break")[1], add="+")
    tree.bind("<Alt-Up>", lambda _e: (widgets.go_up(), "break")[1], add="+")

    # Dynamic wraplength, post-map sash placement, and clean destroy
    def _on_container_configure(event: Any) -> None:
        if getattr(event, "widget", None) is container:
            width = int(getattr(event, "width", 0) or 0)
            if width > 0:
                widgets.handle_container_configure(width)

    def _on_paned_map_or_configure(_event: Any) -> None:
        if not widgets._sash_placed:
            widgets._schedule_sash_placement()

    def _on_container_destroy(event: Any) -> None:
        if getattr(event, "widget", None) is container:
            widgets.dispose()

    container.bind("<Configure>", _on_container_configure, add="+")
    container.bind("<Destroy>", _on_container_destroy, add="+")
    paned.bind("<Map>", _on_paned_map_or_configure, add="+")
    paned.bind("<Configure>", _on_paned_map_or_configure, add="+")

    if callable(bind_tooltip):
        bind_tooltip(
            btn_load_manifests,
            lambda _e: (
                "Load the active TruthVersion CDN manifest indexes into the 2-pane Explorer. "
                "Only small manifest index files are fetched; no game assets are downloaded."
            ),
        )
        bind_tooltip(
            btn_refresh_manifests,
            lambda _e: "Force-refresh CDN manifest indexes from the server and rebuild the Explorer model.",
        )
        bind_tooltip(
            search_entry,
            lambda _e: (
                "Search globally across all CDN roots by filename, raw path, numeric ID, glossary term "
                "(e.g. guildhouse, hatsune, subtitle), or character alias (e.g. karyl, s.kyouka). "
                "Click any folder on the left to narrow matches."
            ),
        )
        bind_tooltip(
            btn_clear_search,
            lambda _e: "Clear the Filter / Alias search box and restore unfiltered folder browsing.",
        )
        bind_tooltip(
            raw_path_check,
            lambda _e: (
                "Toggle between friendly grouped labels and exact raw CDN paths (a/, v/, b/, s/, m/) "
                "across folders, breadcrumbs, and items without changing underlying target identities."
            ),
        )
        bind_tooltip(
            btn_expand_groups,
            lambda _e: "Expand all CDN roots and prefix subgroups in the left folder pane.",
        )
        bind_tooltip(
            btn_collapse_all,
            lambda _e: "Collapse nested folders in the left pane back to the top-level CDN roots.",
        )
        bind_tooltip(
            btn_clear_selection,
            lambda _e: "Clear every checked file across the entire CDN Explorer.",
        )
        bind_tooltip(
            btn_back,
            lambda _e: "Return to the previously viewed CDN folder (Alt+Left or Backspace).",
        )
        bind_tooltip(
            btn_up,
            lambda _e: "Move up one level to the parent CDN folder (Alt+Up).",
        )
        for fkey, chip_btn in what_chip_buttons.items():
            desc = FACET_SPECS[fkey].description
            bind_tooltip(
                chip_btn,
                lambda _e, d=desc, lbl=FACET_SPECS[fkey].label: (
                    f"Filter Explorer results by '{lbl}': {d}"
                ),
            )
        bind_tooltip(
            variant_all_button,
            lambda _e: "Include all enumerated costume variants for the resolved character.",
        )
        for v_idx, v_btn in enumerate(variant_chip_buttons):
            bind_tooltip(
                v_btn,
                lambda _e, idx=v_idx: widgets._variant_slot_tooltip(idx),
            )
        if btn_alias_inspector is not None:
            bind_tooltip(
                btn_alias_inspector,
                lambda _e: "Open the Glossary Search Aliases sub-tab to inspect official codenames, built-in intents, user aliases, and Event Registry entries.",
            )
        if btn_edit_aliases is not None:
            bind_tooltip(
                btn_edit_aliases,
                lambda _e: "Open user_aliases.json in your editor to add or customize character, variant, feature, or event aliases.",
            )
        for slot_idx, seg_btn in enumerate(breadcrumb_buttons_list):
            bind_tooltip(
                seg_btn,
                lambda _e, idx=slot_idx: widgets._breadcrumb_slot_tooltip(idx),
            )

        def _folder_tree_tooltip(event: Any) -> str:
            if event is not None:
                try:
                    region = str(folder_tree.identify_region(event.x, event.y) or "")
                    if region == "heading":
                        col = str(folder_tree.identify_column(event.x) or "")
                        return _LEFT_HEADING_TOOLTIPS.get(
                            col, "Virtual CDN folder hierarchy."
                        )
                except (tk.TclError, AttributeError):
                    pass
            return (
                "Click a folder name or icon to browse its files in the right pane without bulk-selecting. "
                "Click the Sel ([ ] / [-] / [x]) column or press Space (or Toggle Check) to check or uncheck "
                "all matching files in a folder. Click a disclosure arrow to expand or collapse subfolders."
            )

        def _right_tree_tooltip(event: Any) -> str:
            if event is not None:
                try:
                    region = str(tree.identify_region(event.x, event.y) or "")
                    if region == "heading":
                        col = str(tree.identify_column(event.x) or "")
                        return _RIGHT_HEADING_TOOLTIPS.get(
                            col, "Click a column heading to sort items."
                        )
                except (tk.TclError, AttributeError):
                    pass
            return (
                "Files inside the active CDN folder (bounded to <=250 rows per page). "
                "Single-click column #0 or double-click a row to toggle its checkbox, or press Space. "
                "Click column headings to sort. Checked [x] items—not just the focused/highlighted row—are "
                "sent to Download."
            )

        bind_tooltip(folder_tree, _folder_tree_tooltip)
        bind_tooltip(tree, _right_tree_tooltip)
        bind_tooltip(
            btn_first_page,
            lambda _e: "Jump to the first page of items in the current folder or search results.",
        )
        bind_tooltip(
            btn_prev_page,
            lambda _e: "Show the previous page of items (up to 250 items per page).",
        )
        bind_tooltip(
            btn_next_page,
            lambda _e: "Show the next page of items (up to 250 items per page).",
        )
        bind_tooltip(
            btn_last_page,
            lambda _e: "Jump to the last page of items in the current folder or search results.",
        )
        bind_tooltip(
            btn_toggle_check,
            lambda _e: (
                "Check or uncheck the currently focused file (right pane) or entire folder (left pane), "
                "same as pressing Space. Clicking a folder name navigates without bulk-selecting files."
            ),
        )
        bind_tooltip(
            truth_version_label,
            lambda _e: str(
                widgets.truth_version_var.get()
                or "Loaded TruthVersion and manifest file count."
            ),
        )
        bind_tooltip(
            right_header_label,
            lambda _e: str(
                widgets.right_header_var.get()
                or "Active CDN folder or search result summary."
            ),
        )
        bind_tooltip(
            page_status_label,
            lambda _e: str(
                widgets.page_status_var.get()
                or "Current bounded item page status."
            ),
        )
        bind_tooltip(
            selection_summary_label,
            lambda _e: str(
                widgets.selection_summary_var.get()
                or "Currently checked CDN files ready for Download handoff."
            ),
        )
        bind_tooltip(
            btn_send_to_download,
            lambda _e: (
                "Send checked targets to the Download tab for preview or queued download without starting "
                "a download automatically. Master Data (.cdb/.sig) files remain isolated to the CDB panel."
            ),
        )

    return widgets


__all__ = [
    "BACK_STACK_LIMIT",
    "BREADCRUMB_MAX_LABEL_CHARS",
    "BREADCRUMB_SLOT_COUNT",
    "DEFAULT_CHILDREN_PAGE_SIZE",
    "DEFAULT_CHIP_GAP_PX",
    "DEFAULT_EXPLORER_BORDER_COLOR",
    "DEFAULT_EXPLORER_SURFACE_COLOR",
    "DEFAULT_INITIAL_BANNER_WRAPLENGTH",
    "DEFAULT_LEFT_PANE_MIN_PX",
    "DEFAULT_RIGHT_PANE_MIN_PX",
    "DEFAULT_SASH_WIDTH_PX",
    "ExplorerTabWidgets",
    "FilterOrigin",
    "LOAD_MORE_PREFIX",
    "MAX_CHIP_WRAP_ROWS",
    "MAX_ITEM_PAGE_SIZE",
    "MAX_VARIANT_CHIPS",
    "PLACEHOLDER_PREFIX",
    "SEARCH_DEBOUNCE_MS",
    "ScopeMode",
    "build_bordered_tree_frame",
    "build_explorer_tab",
    "compute_banner_wraplength",
    "compute_chip_grid_layout",
    "compute_initial_sash",
    "is_sentinel_iid",
    "parse_load_more_iid",
    "truncate_breadcrumb_label",
]
