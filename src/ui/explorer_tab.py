"""Modular Tkinter/ttk Explorer tab with lazy virtual CDN folder tree (Stage 3, #146).

This module must never import ``src/gui.py``. It communicates strictly through
injected callbacks and the pure headless ``src/cdn_explorer_tree.py`` model.
"""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass, field
from tkinter import ttk
from typing import Any, Callable

from ..cdn_explorer_tree import (
    CdnExplorerTree,
    ExplorerFilterResult,
    ExplorerHandoffPlan,
    build_explorer_handoff_plan,
    format_bytes,
)

DEFAULT_CHILDREN_PAGE_SIZE = 250
PLACEHOLDER_PREFIX = "__placeholder__:"
LOAD_MORE_PREFIX = "__more__:"
SEARCH_DEBOUNCE_MS = 150
DEFAULT_EXPLORER_BORDER_COLOR = "#D8CDE9"
DEFAULT_EXPLORER_SURFACE_COLOR = "#FFFFFF"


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
    """Return True if ``iid`` is a lazy placeholder or pagination sentinel row."""
    text = str(iid or "")
    return text.startswith(PLACEHOLDER_PREFIX) or text.startswith(LOAD_MORE_PREFIX)


def parse_load_more_iid(iid: str) -> tuple[str, int] | None:
    """Decode ``__more__:<parent_id>:<offset>`` safely."""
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
    """Widgets and headless-testable controller state for the Explorer tab."""

    container: ttk.Frame
    btn_load_manifests: ttk.Button
    btn_refresh_manifests: ttk.Button
    truth_version_var: Any
    truth_version_label: ttk.Label
    search_var: Any
    search_entry: ttk.Entry
    btn_clear_search: ttk.Button
    raw_path_var: Any
    raw_path_check: ttk.Checkbutton
    btn_expand_groups: ttk.Button
    btn_collapse_all: ttk.Button
    btn_clear_selection: ttk.Button
    alias_banner_var: Any
    alias_banner_label: ttk.Label
    tree: Any
    selection_summary_var: Any
    selection_summary_label: ttk.Label
    btn_send_to_download: ttk.Button
    on_load_manifests: Callable[[bool], None]
    on_send_selection: Callable[[ExplorerHandoffPlan], None]
    resolve_alias_catalog: Callable[[], Any] | None = None
    page_size: int = DEFAULT_CHILDREN_PAGE_SIZE
    is_busy: Callable[[], bool] | None = None
    btn_toggle_check: Any = None
    tree_frame: Any = None

    model: CdnExplorerTree | None = field(default=None, init=False)
    filter_result: ExplorerFilterResult | None = field(default=None, init=False)
    _populated_parents: set[str] = field(default_factory=set, init=False)
    _materialized_iids: set[str] = field(default_factory=set, init=False)
    _search_after_id: Any = field(default=None, init=False)
    _suppress_search_trace: bool = field(default=False, init=False)
    _busy: bool = field(default=False, init=False)
    _suppress_next_double_click: bool = field(default=False, init=False)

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
        load_state = "disabled" if self._is_busy() else "normal"
        for btn in (self.btn_load_manifests, self.btn_refresh_manifests):
            try:
                btn.configure(state=load_state)
            except (tk.TclError, AttributeError):
                pass
        self.update_selection_bar()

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

    def _set_alias_banner(self, text: str) -> None:
        clean = str(text or "").strip()
        self.alias_banner_var.set(clean)
        try:
            if clean:
                self.alias_banner_label.grid()
            else:
                self.alias_banner_label.grid_remove()
        except (tk.TclError, AttributeError):
            pass

    def _clear_tree_widget(self) -> None:
        self._populated_parents.clear()
        self._materialized_iids.clear()
        try:
            existing = self.tree.get_children("")
        except TypeError:
            existing = self.tree.get_children()
        except (tk.TclError, AttributeError):
            return
        for iid in list(existing):
            try:
                self.tree.delete(iid)
            except (tk.TclError, AttributeError):
                continue

    def _delete_tree_iid(self, iid: str) -> None:
        was_tracked = iid in self._materialized_iids
        self._materialized_iids.discard(iid)
        if not was_tracked and not self._tree_exists(iid):
            return
        try:
            self.tree.delete(iid)
        except (tk.TclError, AttributeError):
            pass

    def _insert_node_row(self, parent_iid: str, node_id: str, *, open_node: bool = False) -> None:
        if self.model is None:
            return
        node = self.model.get_node(node_id)
        if node is None:
            return
        if node_id in self._materialized_iids:
            return

        visible_leaves = self._active_visible_leaf_ids()
        label = self.model.format_node_label(
            node_id,
            show_raw_path=self._show_raw_path(),
            visible_leaf_ids=visible_leaves,
        )
        count_size = self.model.format_node_count_size(
            node_id,
            filter_result=self.filter_result,
        )
        self.tree.insert(
            parent_iid,
            "end",
            iid=node_id,
            text=label,
            values=(count_size, node.manifest_label),
            open=open_node,
        )
        self._materialized_iids.add(node_id)

    def _tree_exists(self, iid: str) -> bool:
        exists_fn = getattr(self.tree, "exists", None)
        if callable(exists_fn):
            try:
                return bool(exists_fn(iid))
            except (tk.TclError, AttributeError):
                return False
        return False

    def _insert_placeholder_if_needed(self, parent_id: str) -> None:
        if self.model is None:
            return
        children = self.model.get_children(
            parent_id,
            visible_node_ids=self._active_visible_node_ids(),
        )
        if not children:
            return
        placeholder_iid = f"{PLACEHOLDER_PREFIX}{parent_id}"
        if placeholder_iid not in self._materialized_iids:
            self.tree.insert(
                parent_id,
                "end",
                iid=placeholder_iid,
                text="Loading...",
                values=("", ""),
            )
            self._materialized_iids.add(placeholder_iid)

    def _render_tree(self) -> None:
        self._clear_tree_widget()
        if self.model is None:
            self._set_alias_banner("")
            self.update_selection_bar()
            return

        visible_nodes = self._active_visible_node_ids()
        for root_id in self.model.root_ids:
            if visible_nodes is not None and root_id not in visible_nodes:
                continue
            self._insert_node_row("", root_id, open_node=True)
            self._populated_parents.add(root_id)
            group_ids = self.model.get_children(root_id, visible_node_ids=visible_nodes)
            for group_id in group_ids:
                self._insert_node_row(root_id, group_id, open_node=False)
                self._insert_placeholder_if_needed(group_id)

        self.update_selection_bar()

    def set_tree(self, model: CdnExplorerTree) -> None:
        """Install a newly built ``CdnExplorerTree`` and render roots + prefix groups."""
        previous = self.model
        previous_tv = previous.truth_version if previous is not None else None
        self.model = model
        if previous is not None and previous_tv is not None:
            if model.truth_version == previous_tv:
                if not model.get_checked_leaf_ids():
                    model.restore_checked_leaf_ids(previous.get_checked_leaf_ids())
            else:
                model.clear_selection()

        if model.truth_version is not None:
            self.truth_version_var.set(
                f"TruthVersion: {model.truth_version} · "
                f"{model.total_file_count:,} files ({format_bytes(model.total_bytes)})"
            )
        else:
            self.truth_version_var.set(
                f"Loaded: {model.total_file_count:,} files ({format_bytes(model.total_bytes)})"
            )

        self.apply_filter()

    def reset_tree(self, notice: str = "TruthVersion changed — click Load Manifests") -> None:
        """Clear a stale Explorer tree when Settings changes TruthVersion or output dir."""
        self._cancel_pending_search()
        self.model = None
        self.filter_result = None
        self.truth_version_var.set(str(notice or "TruthVersion: not loaded"))
        self._set_alias_banner("")
        self._clear_tree_widget()
        self.update_selection_bar()

    def apply_filter(self, query: str | None = None) -> ExplorerFilterResult | None:
        """Apply the active literal + Stage 1 AliasCatalog + glossary filter."""
        self._cancel_pending_search()
        if query is not None:
            self._suppress_search_trace = True
            try:
                self.search_var.set(query)
            finally:
                self._suppress_search_trace = False

        if self.model is None:
            self.filter_result = None
            self._set_alias_banner("")
            self.update_selection_bar()
            return None

        active_query = str(self.search_var.get() or "").strip()
        alias_catalog = None
        if active_query and callable(self.resolve_alias_catalog):
            try:
                alias_catalog = self.resolve_alias_catalog()
            except Exception:
                alias_catalog = None

        result = self.model.filter_tree(active_query, alias_catalog=alias_catalog)
        self.filter_result = result
        self._set_alias_banner(result.alias_banner_text)
        self._render_tree()
        return result

    def clear_search(self) -> None:
        self._cancel_pending_search()
        self.apply_filter("")

    def _cancel_pending_search(self) -> None:
        if self._search_after_id is not None:
            try:
                self.container.after_cancel(self._search_after_id)
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._search_after_id = None

    def schedule_filter(self) -> None:
        if self._suppress_search_trace:
            return
        self._cancel_pending_search()
        after_fn = getattr(self.container, "after", None)
        if callable(after_fn):
            try:
                self._search_after_id = after_fn(SEARCH_DEBOUNCE_MS, self._run_debounced_filter)
                return
            except (tk.TclError, AttributeError):
                pass
        self.apply_filter()

    def _run_debounced_filter(self) -> None:
        self._search_after_id = None
        self.apply_filter()

    def on_tree_open(self, node_id: str | None = None) -> int:
        """Lazily populate the first bounded page of children when a folder opens."""
        if self.model is None:
            return 0
        target_id = node_id
        if target_id is None:
            try:
                target_id = str(self.tree.focus() or "")
            except (tk.TclError, AttributeError):
                return 0
        if not target_id or is_sentinel_iid(target_id):
            return 0
        if target_id in self._populated_parents:
            return 0
        node = self.model.get_node(target_id)
        if node is None or node.node_kind == "file":
            return 0

        placeholder_iid = f"{PLACEHOLDER_PREFIX}{target_id}"
        self._delete_tree_iid(placeholder_iid)

        self._populated_parents.add(target_id)
        return self.load_more_children(target_id, 0)

    def load_more_children(self, parent_id: str, offset: int) -> int:
        """Insert the next bounded page of children and append a ``__more__`` sentinel if needed."""
        if self.model is None or is_sentinel_iid(parent_id):
            return 0
        sentinel_iid = f"{LOAD_MORE_PREFIX}{parent_id}:{offset}"
        self._delete_tree_iid(sentinel_iid)

        visible_nodes = self._active_visible_node_ids()
        all_children = self.model.get_children(parent_id, visible_node_ids=visible_nodes)
        start = max(0, int(offset))
        step = max(1, int(self.page_size))
        batch = all_children[start : start + step]

        inserted = 0
        for child_id in batch:
            if child_id in self._materialized_iids:
                continue
            self._insert_node_row(parent_id, child_id, open_node=False)
            child_node = self.model.get_node(child_id)
            if child_node is not None and child_node.node_kind != "file":
                self._insert_placeholder_if_needed(child_id)
            inserted += 1

        next_offset = start + len(batch)
        remaining = len(all_children) - next_offset
        if remaining > 0:
            next_sentinel = f"{LOAD_MORE_PREFIX}{parent_id}:{next_offset}"
            next_chunk = min(step, remaining)
            self.tree.insert(
                parent_id,
                "end",
                iid=next_sentinel,
                text=f"... Show next {next_chunk:,} item(s) ({remaining:,} remaining)",
                values=("", "Click or press Enter to load more"),
            )
            self._materialized_iids.add(next_sentinel)
        return inserted

    def handle_item_activate(self, iid: str | None = None) -> bool:
        """Handle explicit toggle / pagination activation on a Treeview row safely."""
        if self.model is None:
            return False
        target_iid = iid
        if target_iid is None:
            try:
                target_iid = str(self.tree.focus() or "")
            except (tk.TclError, AttributeError):
                return False
        if not target_iid:
            return False

        # Refinement #3: __placeholder__ is always a safe no-op.
        if target_iid.startswith(PLACEHOLDER_PREFIX):
            return False

        # Refinement #3: __more__ streams the next bounded page without toggling selection.
        parsed_more = parse_load_more_iid(target_iid)
        if parsed_more is not None:
            parent_id, offset = parsed_more
            self.load_more_children(parent_id, offset)
            return True

        node = self.model.get_node(target_iid)
        if node is None:
            return False
        affected = self.model.toggle_node(
            target_iid,
            visible_leaf_ids=self._active_visible_leaf_ids(),
        )
        if not affected:
            return False
        # File toggles touch <= 4 rows; folder toggles refresh only materialized rows in O(materialized).
        if node.node_kind == "file":
            self.refresh_rendered_labels(affected)
        else:
            self.refresh_rendered_labels(None)
        self.update_selection_bar()
        return True

    def handle_tree_click(
        self,
        *,
        region: str,
        iid: str,
        element: str = "",
    ) -> str | None:
        """Pure click router: single-click checks files in #0, never bulk-checks folders."""
        self._suppress_next_double_click = False
        if not iid:
            return None
        elem_lower = str(element or "").casefold()
        if "indicator" in elem_lower or "disclosure" in elem_lower:
            return None
        if iid.startswith(LOAD_MORE_PREFIX):
            self.handle_item_activate(iid)
            self._suppress_next_double_click = True
            return "break"
        if iid.startswith(PLACEHOLDER_PREFIX):
            return "break"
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
        """Pure double-click router: prevents file double-toggle and lets folders expand cleanly."""
        if self._suppress_next_double_click:
            self._suppress_next_double_click = False
            return "break"
        if not iid:
            return None
        elem_lower = str(element or "").casefold()
        if "indicator" in elem_lower or "disclosure" in elem_lower:
            return None
        if iid.startswith(PLACEHOLDER_PREFIX):
            return "break"
        if iid.startswith(LOAD_MORE_PREFIX):
            self.handle_item_activate(iid)
            return "break"
        node = self.model.get_node(iid) if self.model is not None else None
        if node is not None and node.node_kind == "file":
            # Click 1 in region=="tree" already toggled this file; do not undo on double-click.
            if region == "cell":
                self.handle_item_activate(iid)
            return "break"
        return None

    def handle_tree_triple_click(self, *, iid: str) -> str | None:
        """Prevent accidental triple-clicks on files or sentinels from triple-toggling."""
        if not iid:
            return None
        if is_sentinel_iid(iid):
            return "break"
        node = self.model.get_node(iid) if self.model is not None else None
        if node is not None and node.node_kind == "file":
            return "break"
        return None

    def handle_tree_key(self, keysym: str, iid: str | None = None) -> str:
        """Keyboard router: Space toggles file or folder; Return expands folders & toggles files."""
        target_iid = iid
        if target_iid is None:
            try:
                target_iid = str(self.tree.focus() or "")
            except (tk.TclError, AttributeError):
                return "break"
        key = str(keysym or "").casefold()
        if key == "space":
            self.handle_item_activate(target_iid)
            return "break"
        if key in ("return", "kp_enter"):
            if not target_iid or target_iid.startswith(PLACEHOLDER_PREFIX):
                return "break"
            if target_iid.startswith(LOAD_MORE_PREFIX):
                self.handle_item_activate(target_iid)
                return "break"
            node = self.model.get_node(target_iid) if self.model is not None else None
            if node is None:
                return "break"
            if node.node_kind == "file":
                self.handle_item_activate(target_iid)
                return "break"
            try:
                current_open = bool(self.tree.item(target_iid, "open"))
            except TypeError:
                current_open = bool(self.tree.item(target_iid).get("open", False))
            except (tk.TclError, AttributeError, KeyError):
                current_open = False
            new_open = not current_open
            if new_open:
                self.on_tree_open(target_iid)
            try:
                self.tree.item(target_iid, open=new_open)
            except (tk.TclError, AttributeError, KeyError):
                pass
            return "break"
        return "break"

    def refresh_rendered_labels(self, node_ids: tuple[str, ...] | None = None) -> None:
        """Refresh checkbox markers and friendly/raw text for materialized rows in O(materialized)."""
        if self.model is None:
            return
        visible_leaves = self._active_visible_leaf_ids()
        show_raw = self._show_raw_path()

        if node_ids is None or len(node_ids) > len(self._materialized_iids):
            candidates = [
                iid for iid in self._materialized_iids if not is_sentinel_iid(iid)
            ]
        else:
            candidates = [
                iid
                for iid in node_ids
                if not is_sentinel_iid(iid) and iid in self._materialized_iids
            ]

        for iid in candidates:
            label = self.model.format_node_label(
                iid,
                show_raw_path=show_raw,
                visible_leaf_ids=visible_leaves,
            )
            try:
                self.tree.item(iid, text=label)
            except (tk.TclError, AttributeError, KeyError):
                self._materialized_iids.discard(iid)
                continue

    def _iter_materialized_iids(self) -> list[str]:
        result: list[str] = []
        try:
            stack = list(self.tree.get_children(""))
        except TypeError:
            stack = list(self.tree.get_children())
        except (tk.TclError, AttributeError):
            return result
        while stack:
            iid = stack.pop()
            result.append(iid)
            try:
                stack.extend(self.tree.get_children(iid))
            except (TypeError, tk.TclError, AttributeError):
                continue
        return result

    def toggle_raw_path(self) -> None:
        """Switch node display labels in-place between friendly names and raw CDN paths."""
        self.refresh_rendered_labels(None)

    def expand_groups(self) -> None:
        """Expand roots (and catch-all subgroup containers) without expanding leaf files."""
        if self.model is None:
            return
        visible_nodes = self._active_visible_node_ids()
        for root_id in self.model.root_ids:
            if root_id not in self._materialized_iids:
                continue
            try:
                self.tree.item(root_id, open=True)
            except (tk.TclError, AttributeError):
                pass
            for group_id in self.model.get_children(root_id, visible_node_ids=visible_nodes):
                if group_id not in self._materialized_iids:
                    continue
                group_children = self.model.get_children(
                    group_id, visible_node_ids=visible_nodes
                )
                # Expand only folder-of-subgroups containers (e.g., catch-all "other"),
                # never recursively expanding thousands of file leaves.
                has_subgroups = any(
                    (self.model.get_node(cid) is not None and self.model.get_node(cid).node_kind == "subgroup")
                    for cid in group_children
                )
                if has_subgroups:
                    self.on_tree_open(group_id)
                    try:
                        self.tree.item(group_id, open=True)
                    except (tk.TclError, AttributeError):
                        pass

    def collapse_all(self) -> None:
        """Collapse all expanded folders back to the three top-level roots."""
        if self.model is None:
            return
        for iid in list(self._materialized_iids):
            if is_sentinel_iid(iid):
                continue
            node = self.model.get_node(iid)
            if node is None or node.node_kind == "file":
                continue
            try:
                self.tree.item(iid, open=False)
            except (tk.TclError, AttributeError, KeyError):
                continue

    def clear_selection(self) -> None:
        if self.model is None:
            return
        self.model.clear_selection()
        self.refresh_rendered_labels(None)
        self.update_selection_bar()

    def update_selection_bar(self) -> None:
        busy = self._is_busy()
        if self.model is None:
            self.selection_summary_var.set("Selected: 0 files (0 B)")
            for btn in (
                self.btn_send_to_download,
                self.btn_clear_selection,
                self.btn_toggle_check,
            ):
                if btn is None:
                    continue
                try:
                    btn.configure(state="disabled")
                except (tk.TclError, AttributeError):
                    pass
            return

        summary = self.model.get_selection_summary(
            visible_leaf_ids=self._active_visible_leaf_ids()
        )
        notes: list[str] = []
        if summary.hidden_selected_count > 0:
            notes.append(f"{summary.hidden_selected_count:,} outside current filter")
        if summary.cdb_targets:
            notes.append(f"{len(summary.cdb_targets):,} CDB/sig isolated")
        suffix = f" · {'; '.join(notes)}" if notes else ""
        self.selection_summary_var.set(
            f"Selected: {summary.file_count:,} file(s) ({format_bytes(summary.total_bytes)}){suffix}"
        )
        btn_state = "disabled" if busy or summary.file_count <= 0 else "normal"
        toggle_state = "disabled" if busy else "normal"
        try:
            self.btn_send_to_download.configure(state=btn_state)
            self.btn_clear_selection.configure(state=btn_state)
            if self.btn_toggle_check is not None:
                self.btn_toggle_check.configure(state=toggle_state)
        except (tk.TclError, AttributeError):
            pass

    def send_selection(self) -> ExplorerHandoffPlan:
        if self._is_busy() or self.model is None:
            return ExplorerHandoffPlan(action="empty")
        targets = self.model.get_selected_targets()
        plan = build_explorer_handoff_plan(targets)
        if plan.action != "empty":
            self.on_send_selection(plan)
        return plan

    def dispose(self) -> None:
        """Cancel any pending debounced search timer cleanly on widget destroy."""
        self._cancel_pending_search()


def build_explorer_tab(
    parent: ttk.Widget,
    *,
    on_load_manifests: Callable[[bool], None],
    on_send_selection: Callable[[ExplorerHandoffPlan], None],
    resolve_alias_catalog: Callable[[], Any] | None = None,
    bind_tooltip: Callable[[tk.Widget, Callable[[Any], str]], None] | None = None,
    page_size: int = DEFAULT_CHILDREN_PAGE_SIZE,
    is_busy: Callable[[], bool] | None = None,
    border_color: str = DEFAULT_EXPLORER_BORDER_COLOR,
    surface_color: str = DEFAULT_EXPLORER_SURFACE_COLOR,
) -> ExplorerTabWidgets:
    """Build the decoupled Explorer tab using grid geometry only."""
    container = ttk.Frame(parent, padding=10)
    container.columnconfigure(0, weight=1)
    container.rowconfigure(2, weight=1)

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
    )
    truth_version_label.grid(row=0, column=2, columnspan=3, sticky="w", pady=(0, 6))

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

    # Row 1: Dedicated alias resolution banner strictly OUTSIDE Treeview (G-06)
    alias_banner_var = tk.StringVar(value="")
    alias_banner_label = ttk.Label(
        container,
        textvariable=alias_banner_var,
        style="Muted.TLabel",
        wraplength=920,
        justify="left",
    )
    alias_banner_label.grid(row=1, column=0, sticky="ew", padx=4, pady=(0, 6))
    alias_banner_label.grid_remove()

    # Row 2: Virtual CDN Folder Treeview inside a 1px contrast border wrapper
    tree_frame = build_bordered_tree_frame(
        container,
        border_color=border_color,
        surface_color=surface_color,
    )
    tree_frame.grid(row=2, column=0, sticky="nsew")

    tree = ttk.Treeview(
        tree_frame,
        columns=("count_size", "manifest_type"),
        show="tree headings",
        selectmode="browse",
    )
    tree.heading("#0", text="CDN Folder / Asset")
    tree.heading("count_size", text="Items / Size")
    tree.heading("manifest_type", text="Manifest / Type")
    tree.column("#0", width=520, minwidth=240, anchor="w")
    tree.column("count_size", width=180, minwidth=110, anchor="e", stretch=False)
    tree.column("manifest_type", width=220, minwidth=140, anchor="w", stretch=False)

    v_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
    h_scroll = ttk.Scrollbar(tree_frame, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)
    tree.grid(row=0, column=0, sticky="nsew")
    v_scroll.grid(row=0, column=1, sticky="ns")
    h_scroll.grid(row=1, column=0, sticky="ew")

    # Row 3: Bottom selection summary bar
    bottom = ttk.Frame(container, style="Card.TFrame", padding=8)
    bottom.grid(row=3, column=0, sticky="ew", pady=(6, 0))
    bottom.columnconfigure(0, weight=1)

    selection_summary_var = tk.StringVar(value="Selected: 0 files (0 B)")
    selection_summary_label = ttk.Label(
        bottom,
        textvariable=selection_summary_var,
        style="Section.TLabel",
    )
    selection_summary_label.grid(row=0, column=0, sticky="w")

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
        page_size=page_size,
        is_busy=is_busy,
        btn_toggle_check=btn_toggle_check,
        tree_frame=tree_frame,
    )

    # Wire widget callbacks
    raw_path_check.configure(command=widgets.toggle_raw_path)
    btn_expand_groups.configure(command=widgets.expand_groups)
    btn_collapse_all.configure(command=widgets.collapse_all)
    btn_clear_search.configure(command=widgets.clear_search)
    btn_clear_selection.configure(command=widgets.clear_selection)
    btn_toggle_check.configure(command=widgets.handle_item_activate)
    btn_send_to_download.configure(command=widgets.send_selection)
    search_var.trace_add("write", lambda *_args: widgets.schedule_filter())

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

    def _on_tree_key(event: Any) -> str:
        keysym = str(getattr(event, "keysym", "") or "")
        return widgets.handle_tree_key(keysym)

    def _on_container_destroy(event: Any) -> None:
        if getattr(event, "widget", None) is container:
            widgets.dispose()

    tree.bind("<<TreeviewOpen>>", lambda _e: widgets.on_tree_open(), add="+")
    tree.bind("<Button-1>", _on_tree_click, add="+")
    tree.bind("<Double-Button-1>", _on_tree_double_click, add="+")
    tree.bind("<Triple-Button-1>", _on_tree_triple_click, add="+")
    tree.bind("<space>", _on_tree_key, add="+")
    tree.bind("<Return>", _on_tree_key, add="+")
    container.bind("<Destroy>", _on_container_destroy, add="+")

    if callable(bind_tooltip):
        bind_tooltip(
            btn_load_manifests,
            lambda _e: (
                "Load the active TruthVersion CDN manifest indexes into the virtual folder tree. "
                "Only small manifest index files are fetched; no game assets are downloaded."
            ),
        )
        bind_tooltip(
            btn_refresh_manifests,
            lambda _e: "Force-refresh CDN manifest indexes from the server and rebuild the Explorer tree.",
        )
        bind_tooltip(
            search_entry,
            lambda _e: (
                "Filter CDN folders and files by filename, raw path, numeric ID, glossary term "
                "(e.g. guildhouse, hatsune, subtitle), or character alias (e.g. karyl, s.kyouka)."
            ),
        )
        bind_tooltip(
            btn_clear_search,
            lambda _e: "Clear the Filter / Alias search box and restore the full loaded CDN folder tree.",
        )
        bind_tooltip(
            tree,
            lambda _e: (
                "Click a folder arrow or double-click a folder to expand or collapse it (without bulk-selecting). "
                "Single-click a file row to toggle its checkbox, or press Space (or Toggle Check) to bulk-check "
                "or uncheck the focused folder or file. Checked [x] items—not just the focused/highlighted row—are "
                "sent to Download."
            ),
        )
        bind_tooltip(
            raw_path_check,
            lambda _e: (
                "Toggle between friendly grouped folder labels and exact raw CDN paths (a/, v/, b/, s/, m/) "
                "without changing underlying target identities."
            ),
        )
        bind_tooltip(
            btn_expand_groups,
            lambda _e: "Expand the three CDN roots and catch-all prefix subgroups without expanding all file leaves.",
        )
        bind_tooltip(
            btn_collapse_all,
            lambda _e: "Collapse all virtual CDN folders back to the top-level roots.",
        )
        bind_tooltip(
            btn_clear_selection,
            lambda _e: "Clear every checked file in the Explorer tree.",
        )
        bind_tooltip(
            btn_toggle_check,
            lambda _e: (
                "Check or uncheck the currently focused file or entire folder (same as pressing Space). "
                "Double-clicking a folder expands or collapses it without bulk-selecting files."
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
    "DEFAULT_CHILDREN_PAGE_SIZE",
    "DEFAULT_EXPLORER_BORDER_COLOR",
    "DEFAULT_EXPLORER_SURFACE_COLOR",
    "ExplorerTabWidgets",
    "LOAD_MORE_PREFIX",
    "PLACEHOLDER_PREFIX",
    "SEARCH_DEBOUNCE_MS",
    "build_bordered_tree_frame",
    "build_explorer_tab",
    "is_sentinel_iid",
    "parse_load_more_iid",
]
