"""Paginated Delta Update target review modal dialog.

Must remain free of ``src.gui``, ``src.config``, ``src.dataminer``, ``PIL``,
``pystray``, and ``UnityPy`` imports. Reuses ``DELTA_REVIEW_PAGE_SIZE`` and
``delta_review_page_indices`` from ``src.ui.manifest_inspect_dialog``. Selection
changes, ``<Escape>``, and closing the dialog never dispatch downloads; only an
explicit confirmation invokes the caller's callback.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping, Sequence
from tkinter import messagebox, ttk
from typing import Any

from .manifest_inspect_dialog import DELTA_REVIEW_PAGE_SIZE, delta_review_page_indices
from .palette import COLORS


def format_delta_evidence(target: Any) -> str:
    """Join non-empty target tags and evidence strings for table display."""
    return (
        " · ".join(
            str(value)
            for value in (
                *getattr(target, "tags", ()),
                *getattr(target, "evidence", ()),
            )
            if str(value).strip()
        )
        or "—"
    )


def build_delta_review_row(
    target: Any,
    selected: bool,
    format_bytes: Callable[[int], str],
) -> tuple[str, str, str, str, str, str, str]:
    """Build the 7-column display tuple for one Delta review row."""
    return (
        "✓" if selected else "—",
        str(getattr(target, "kind", "")),
        str(getattr(target, "asset_name", "")),
        str(getattr(target, "cdn_path", "")),
        str(getattr(target, "reason", "") or "pending"),
        format_bytes(getattr(target, "size", 0)),
        format_delta_evidence(target),
    )


class DeltaReviewDialog:
    """Paginated searchable modal dialog for reviewing Delta targets before download."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        targets: Sequence[Any],
        truth_version: Any,
        notes: str,
        format_bytes: Callable[[int], str],
        on_confirm_selected: Callable[[DeltaReviewDialog, list[Any]], None],
        on_install_tooltips: Callable[[tk.Misc], None] | None = None,
        on_track_window: Callable[[tk.Toplevel], None] | None = None,
        on_info: Callable[[str, str, tk.Misc], None] | None = None,
        colors: Mapping[str, str] = COLORS,
        page_size: int = DELTA_REVIEW_PAGE_SIZE,
        grab: bool = True,
    ) -> None:
        self._targets: tuple[Any, ...] = tuple(targets)
        self._format_bytes = format_bytes
        self._on_confirm_selected = on_confirm_selected
        self._on_info = on_info
        self._page_size = max(1, int(page_size))
        self._selected_indexes: set[int] = set(range(len(self._targets)))
        self._selected_total_bytes: int = sum(
            getattr(target, "size", 0) for target in self._targets
        )
        self._current_page: int = 0
        self._search_trace_id: str | None = None
        self._tooltip_after_id: str | None = None
        self._disposed = False

        self.win = tk.Toplevel(parent)
        if on_install_tooltips is not None:
            self._tooltip_after_id = self.win.after_idle(
                lambda window=self.win: self._run_install_tooltips(
                    window, on_install_tooltips
                )
            )
        self.win.title("Delta Update — Review Targets")
        self.win.geometry("1240x700")
        self.win.minsize(900, 520)
        self.win.configure(bg=colors["bg"])
        self.win.transient(parent)
        self.win.columnconfigure(0, weight=1)
        self.win.rowconfigure(3, weight=1)

        header = ttk.Frame(self.win, style="Card.TFrame", padding=10)
        header.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))
        header.columnconfigure(0, weight=1)
        ttk.Label(
            header,
            text=f"Review {len(self._targets):,} Delta target(s) · TruthVersion {truth_version}",
            style="Title.TLabel",
        ).grid(row=0, column=0, sticky="w")
        self.selection_var = tk.StringVar(master=self.win)
        ttk.Label(header, textvariable=self.selection_var, style="Section.TLabel").grid(
            row=1, column=0, sticky="w", pady=(4, 0)
        )

        note_frame = ttk.Frame(self.win, style="Card.TFrame", padding=(10, 6))
        note_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 6))
        ttk.Label(
            note_frame,
            text=notes,
            style="Muted.TLabel",
            justify="left",
            wraplength=1160,
        ).pack(fill="x", anchor="w")

        filter_frame = ttk.Frame(self.win, style="Card.TFrame", padding=(8, 6))
        filter_frame.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 4))
        filter_frame.columnconfigure(1, weight=1)
        ttk.Label(filter_frame, text="Search targets:", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        self.search_var = tk.StringVar(master=self.win)
        self.search_entry = ttk.Entry(filter_frame, textvariable=self.search_var)
        self.search_entry.grid(row=0, column=1, sticky="ew")
        self.page_info_var = tk.StringVar(master=self.win, value="")
        ttk.Label(
            filter_frame, textvariable=self.page_info_var, style="Muted.TLabel"
        ).grid(row=0, column=2, sticky="e", padx=(10, 8))
        self.previous_button = ttk.Button(
            filter_frame,
            text="Previous",
            state="disabled",
            command=lambda: self.change_page(-1),
        )
        self.previous_button.grid(row=0, column=3, padx=(0, 4))
        self.next_button = ttk.Button(
            filter_frame,
            text="Next",
            state="disabled",
            command=lambda: self.change_page(1),
        )
        self.next_button.grid(row=0, column=4)

        table_frame = ttk.Frame(self.win, style="Card.TFrame", padding=8)
        table_frame.grid(row=3, column=0, sticky="nsew", padx=10, pady=4)
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        columns = ("include", "kind", "name", "cdn_path", "change", "size", "evidence")
        self.tree = ttk.Treeview(
            table_frame, columns=columns, show="headings", selectmode="browse"
        )
        headers = (
            ("include", "Download", 78, False),
            ("kind", "Type", 105, False),
            ("name", "File Name", 255, True),
            ("cdn_path", "Original CDN Path", 300, True),
            ("change", "Change", 105, False),
            ("size", "Size", 95, False),
            ("evidence", "Candidate Evidence", 260, True),
        )
        for key, label, width, stretch in headers:
            self.tree.heading(key, text=label)
            self.tree.column(
                key,
                width=width,
                minwidth=65,
                stretch=stretch,
                anchor="e" if key == "size" else "w",
            )
        y_scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        x_scroll = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")

        footer = ttk.Frame(self.win, style="Card.TFrame", padding=10)
        footer.grid(row=4, column=0, sticky="ew", padx=10, pady=(6, 10))
        footer.columnconfigure(0, weight=1)
        tools = ttk.Frame(footer, style="Card.TFrame")
        tools.grid(row=0, column=0, sticky="w")
        self.select_all_button = ttk.Button(
            tools,
            text="Select All Targets",
            command=lambda: self.set_all(True),
        )
        self.select_all_button.pack(side="left", padx=(0, 6))
        self.select_none_button = ttk.Button(
            tools,
            text="Select No Targets",
            command=lambda: self.set_all(False),
        )
        self.select_none_button.pack(side="left")
        actions = ttk.Frame(footer, style="Card.TFrame")
        actions.grid(row=0, column=1, sticky="e")
        self.cancel_button = ttk.Button(actions, text="Cancel", command=self.close)
        self.cancel_button.pack(side="left", padx=(0, 6))
        self.download_button = ttk.Button(
            actions,
            text="Download Selected",
            style="Primary.TButton",
            command=self.confirm_selected,
        )
        self.download_button.pack(side="left")

        self._search_trace_id = self.search_var.trace_add(
            "write", self._on_search_changed
        )
        self.tree.bind("<Button-1>", self._on_tree_click)
        self.win.bind("<Escape>", lambda _event: self.close())
        self.win.bind("<Destroy>", self._on_destroy, add="+")

        self.render_page()
        self.search_entry.focus_set()
        self.win.update_idletasks()
        x = max(
            0,
            parent.winfo_rootx() + (parent.winfo_width() - self.win.winfo_width()) // 2,
        )
        y = max(
            0,
            parent.winfo_rooty() + (parent.winfo_height() - self.win.winfo_height()) // 2,
        )
        self.win.geometry(f"+{x}+{y}")
        if grab:
            self.win.grab_set()
        self.win.focus_set()
        if on_track_window is not None:
            on_track_window(self.win)

    @property
    def selected_indexes(self) -> frozenset[int]:
        """Return an immutable snapshot of selected target indices."""
        return frozenset(self._selected_indexes)

    @property
    def selected_total_bytes(self) -> int:
        """Return the estimated download size of all currently selected targets."""
        return self._selected_total_bytes

    @property
    def current_page(self) -> int:
        """Return the clamped 0-based visible page index."""
        return self._current_page

    def _run_install_tooltips(
        self, window: tk.Toplevel, installer: Callable[[tk.Misc], None]
    ) -> None:
        self._tooltip_after_id = None
        if self._disposed:
            return
        try:
            if window.winfo_exists():
                installer(window)
        except tk.TclError:
            return

    def _info(self, title: str, message: str) -> None:
        if self._on_info is not None:
            self._on_info(title, message, self.win)
        else:
            messagebox.showinfo(title, message, parent=self.win)

    def _update_selection_summary(self) -> None:
        count = len(self._selected_indexes)
        self.selection_var.set(
            f"Selected {count:,} / {len(self._targets):,} · "
            f"Estimated download {self._format_bytes(self._selected_total_bytes)}"
        )
        self.download_button.configure(
            text=f"Download Selected ({count:,})",
            state="normal" if count else "disabled",
        )

    def render_page(self) -> None:
        """Render the bounded current page while preserving full-set selection."""
        indices, current_page, page_count, match_count = delta_review_page_indices(
            self._targets,
            self.search_var.get(),
            self._current_page,
            self._page_size,
        )
        self._current_page = current_page
        existing_rows = self.tree.get_children()
        if existing_rows:
            self.tree.delete(*existing_rows)
        for index in indices:
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=build_delta_review_row(
                    self._targets[index],
                    index in self._selected_indexes,
                    self._format_bytes,
                ),
            )
        if match_count:
            first = current_page * self._page_size + 1
            last = first + len(indices) - 1
            self.page_info_var.set(
                f"Showing {first:,}–{last:,} of {match_count:,} match(es) · "
                f"Page {current_page + 1}/{page_count}"
            )
        else:
            self.page_info_var.set("No matching targets")
        self.previous_button.configure(
            state="normal" if current_page > 0 else "disabled"
        )
        self.next_button.configure(
            state="normal" if current_page + 1 < page_count else "disabled"
        )
        self._update_selection_summary()

    def change_page(self, offset: int) -> None:
        """Advance or rewind the visible page index and re-render."""
        self._current_page += offset
        self.render_page()

    def _on_search_changed(self, *_: Any) -> None:
        self._current_page = 0
        self.render_page()

    def set_all(self, selected: bool) -> None:
        """Select or clear all targets across every page, then refresh the visible page."""
        self._selected_indexes.clear()
        if selected:
            self._selected_indexes.update(range(len(self._targets)))
            self._selected_total_bytes = sum(
                getattr(target, "size", 0) for target in self._targets
            )
        else:
            self._selected_total_bytes = 0
        self.render_page()

    def toggle_index(self, index: int) -> bool:
        """Toggle selection for one target index and refresh its row if visible."""
        if not (0 <= index < len(self._targets)):
            return False
        size = getattr(self._targets[index], "size", 0)
        if index in self._selected_indexes:
            self._selected_indexes.remove(index)
            self._selected_total_bytes -= size
            selected = False
        else:
            self._selected_indexes.add(index)
            self._selected_total_bytes += size
            selected = True
        row = str(index)
        if self.tree.exists(row):
            current = list(self.tree.item(row, "values"))
            if current:
                current[0] = "✓" if selected else "—"
                self.tree.item(row, values=current)
        self._update_selection_summary()
        return selected

    def _on_tree_click(self, event: Any) -> str | None:
        row = self.tree.identify_row(event.y)
        if not row or self.tree.identify_column(event.x) != "#1":
            return None
        try:
            index = int(row)
        except (TypeError, ValueError):
            return None
        if not (0 <= index < len(self._targets)):
            return None
        self.toggle_index(index)
        return "break"

    def confirm_selected(self) -> None:
        """Validate non-empty selection and hand off selected targets to the caller."""
        selected_targets = [
            target
            for index, target in enumerate(self._targets)
            if index in self._selected_indexes
        ]
        if not selected_targets:
            self._info(
                "No Delta Targets Selected",
                "Select at least one target. Unselected targets remain pending.",
            )
            return
        self._on_confirm_selected(self, selected_targets)

    def close(self) -> None:
        """Destroy the review dialog without dispatching any download."""
        self.win.destroy()

    def _on_destroy(self, event: Any = None) -> None:
        if getattr(event, "widget", None) in (None, self.win):
            self.dispose()

    def dispose(self) -> None:
        """Detach the search variable trace and cancel any idle tooltip callback."""
        if self._disposed:
            return
        self._disposed = True
        if self._tooltip_after_id is not None:
            try:
                self.win.after_cancel(self._tooltip_after_id)
            except (tk.TclError, AttributeError):
                pass
            self._tooltip_after_id = None
        if self._search_trace_id is not None:
            try:
                self.search_var.trace_remove("write", self._search_trace_id)
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._search_trace_id = None
