"""Paginated Manifest Contents inspection dialog and shared page-index helper.

Must remain free of ``src.gui``, ``src.config``, ``src.dataminer``, ``PIL``,
``pystray``, and ``UnityPy`` imports. Dispatches target handoffs exclusively on
validated double-click of a unique entry with a preserved original CDN path.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

from .palette import COLORS

DELTA_REVIEW_PAGE_SIZE = 250
MAX_PAGE_SIZE = 1000


def delta_review_page_indices(
    targets: Sequence[Any],
    query: str = "",
    page: int = 0,
    page_size: int = DELTA_REVIEW_PAGE_SIZE,
) -> tuple[list[int], int, int, int]:
    """Return bounded visible row indices while retaining complete target selection."""
    size = max(1, min(int(page_size), MAX_PAGE_SIZE))
    needle = str(query or "").strip().casefold()
    matches: list[int] = []
    for index, target in enumerate(targets):
        if needle:
            searchable = " ".join(
                str(value)
                for value in (
                    getattr(target, "asset_name", "") or getattr(target, "name", ""),
                    getattr(target, "manifest_name", ""),
                    getattr(target, "kind", ""),
                    getattr(target, "cdn_path", "") or getattr(target, "raw_path", ""),
                    getattr(target, "reason", ""),
                    *getattr(target, "tags", ()),
                    *getattr(target, "evidence", ()),
                )
            ).casefold()
            if needle not in searchable:
                continue
        matches.append(index)

    match_count = len(matches)
    page_count = (match_count + size - 1) // size
    if not match_count:
        return [], 0, 0, 0
    current_page = max(0, min(int(page), page_count - 1))
    start = current_page * size
    return matches[start:start + size], current_page, page_count, match_count


def _path_text(value: Any) -> str:
    if value is None:
        return "Unavailable"
    as_posix = getattr(value, "as_posix", None)
    return str(as_posix() if callable(as_posix) else value)


def _format_local_relative(file_entry: Any, base_dir: Path | str | None) -> str:
    local_value = getattr(file_entry, "path", None)
    if local_value is None:
        return "Unavailable"
    local_path = Path(local_value)
    try:
        return (
            local_path.relative_to(Path(base_dir)).as_posix()
            if base_dir is not None
            else local_path.as_posix()
        )
    except (ValueError, OSError):
        return local_path.as_posix()


class ManifestInspectDialog:
    """Paginated read-only Manifest Contents window with guarded target handoff."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        manifest_name: str,
        files: Sequence[Any],
        base_dir: Path | str | None,
        format_bytes: Callable[[int], str],
        on_select_target: Callable[[str, str, str], bool],
        on_install_tooltips: Callable[[tk.Misc], None] | None = None,
        on_warning: Callable[[str, str, tk.Misc], None] | None = None,
        colors: Mapping[str, str] = COLORS,
        page_size: int = DELTA_REVIEW_PAGE_SIZE,
    ) -> None:
        self._manifest_name = manifest_name
        self._files: tuple[Any, ...] = tuple(files)
        self._base_dir = base_dir
        self._format_bytes = format_bytes
        self._on_select_target = on_select_target
        self._on_warning = on_warning
        self._page_size = max(1, min(int(page_size), MAX_PAGE_SIZE))
        self._page = 0
        self._query_trace_id: str | None = None

        self.win = tk.Toplevel(parent)
        if on_install_tooltips is not None:
            self.win.after_idle(lambda window=self.win: on_install_tooltips(window))
        self.win.title(f"Manifest Contents: {manifest_name} ({len(self._files)} files)")
        self.win.geometry("1240x600")
        self.win.minsize(900, 460)
        self.win.configure(bg=colors["bg"])
        self.win.columnconfigure(0, weight=1)
        self.win.rowconfigure(1, weight=1)
        self.win.transient(parent)

        top = ttk.Frame(self.win, style="Card.TFrame", padding=8)
        top.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Search name or CDN path:", style="Card.TLabel").grid(
            row=0, column=0, padx=(0, 6)
        )
        self.query_var = tk.StringVar(master=self.win)
        self.query_entry = ttk.Entry(top, textvariable=self.query_var)
        self.query_entry.grid(row=0, column=1, sticky="ew")
        self.page_info_var = tk.StringVar(master=self.win, value="")
        ttk.Label(top, textvariable=self.page_info_var, style="Muted.TLabel").grid(
            row=0, column=2, padx=(8, 8)
        )
        self.previous_button = ttk.Button(
            top, text="Previous", state="disabled", command=lambda: self.change_page(-1)
        )
        self.previous_button.grid(row=0, column=3, padx=(0, 4))
        self.next_button = ttk.Button(
            top, text="Next", state="disabled", command=lambda: self.change_page(1)
        )
        self.next_button.grid(row=0, column=4)

        self.tree = ttk.Treeview(
            self.win,
            columns=("name", "cdn_path", "local_path", "size"),
            show="headings",
        )
        self.tree.heading("name", text="File Name / Bundle")
        self.tree.heading("cdn_path", text="Original CDN Path")
        self.tree.heading("local_path", text="Local Output Path")
        self.tree.heading("size", text="Size")
        self.tree.column("name", width=260, anchor="w")
        self.tree.column("cdn_path", width=300, anchor="w")
        self.tree.column("local_path", width=520, anchor="w")
        self.tree.column("size", width=100, anchor="e", stretch=False)
        sb = ttk.Scrollbar(self.win, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.grid(row=1, column=0, sticky="nsew", padx=(8, 0), pady=4)
        sb.grid(row=1, column=1, sticky="ns", pady=4, padx=(0, 8))

        footer = ttk.Frame(self.win, style="Card.TFrame", padding=8)
        footer.grid(row=2, column=0, columnspan=2, sticky="ew", padx=8, pady=(4, 8))
        ttk.Label(
            footer,
            text=(
                "Double-click a unique entry to prepare its exact CDN-root filter. "
                "No download starts until Preview and Start Download."
            ),
            style="Muted.TLabel",
        ).pack(side="left")

        self._query_trace_id = self.query_var.trace_add("write", self._on_search_changed)
        self.tree.bind("<Double-1>", self._on_double_click)
        self.win.bind("<Escape>", lambda _event: self.close())
        self.win.bind("<Destroy>", self._on_destroy, add="+")

        self.render_page()
        self.query_entry.focus_set()

    def _warn(self, title: str, message: str) -> None:
        if self._on_warning is not None:
            self._on_warning(title, message, self.win)
        else:
            messagebox.showwarning(title, message, parent=self.win)

    def _on_search_changed(self, *_: Any) -> None:
        self._page = 0
        self.render_page()

    def _on_destroy(self, event: Any) -> None:
        if getattr(event, "widget", None) is self.win:
            self.dispose()

    def render_page(self) -> None:
        """Render the current page of matching entries with original ``iid=str(index)``."""
        indices, current_page, page_count, match_count = delta_review_page_indices(
            self._files,
            self.query_var.get(),
            self._page,
            self._page_size,
        )
        self._page = current_page
        old_rows = self.tree.get_children()
        if old_rows:
            self.tree.delete(*old_rows)
        for index in indices:
            file_entry = self._files[index]
            raw_path = getattr(file_entry, "raw_path", None)
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    file_entry.name,
                    _path_text(raw_path) if raw_path is not None else "Unavailable",
                    _format_local_relative(file_entry, self._base_dir),
                    self._format_bytes(getattr(file_entry, "size", 0)),
                ),
            )
        if match_count:
            first = current_page * self._page_size + 1
            last = first + len(indices) - 1
            self.page_info_var.set(
                f"Showing {first:,}–{last:,} of {match_count:,} · "
                f"Page {current_page + 1}/{page_count}"
            )
        else:
            self.page_info_var.set("No matching entries")
        self.previous_button.configure(
            state="normal" if current_page > 0 else "disabled"
        )
        self.next_button.configure(
            state="normal" if current_page + 1 < page_count else "disabled"
        )

    def change_page(self, offset: int) -> None:
        """Advance or rewind the current page offset and re-render."""
        self._page += offset
        self.render_page()

    def _on_double_click(self, event: Any) -> str | None:
        row = self.tree.identify_row(event.y)
        if not row:
            return None
        try:
            index = int(row)
        except (TypeError, ValueError):
            return None
        if index < 0 or index >= len(self._files):
            return None
        file_entry = self._files[index]
        same_name_entries = [
            entry
            for entry in self._files
            if str(getattr(entry, "name", "")) == str(file_entry.name)
        ]
        if len(same_name_entries) > 1:
            self._warn(
                "Filename Is Not Unique",
                "This manifest contains multiple entries with the same filename. "
                "The Download filename filter cannot distinguish their full paths, "
                "so the handoff was cancelled to prevent an unintended download.",
            )
            return "break"
        raw_path = getattr(file_entry, "raw_path", None)
        if raw_path is None:
            self._warn(
                "Original CDN Path Unavailable",
                "This entry has no preserved original CDN path. It cannot be safely handed off.",
            )
            return "break"
        if self._on_select_target(
            self._manifest_name, file_entry.name, _path_text(raw_path)
        ):
            self.close()
        return "break"

    def close(self) -> None:
        """Destroy the inspection window."""
        self.win.destroy()

    def dispose(self) -> None:
        """Detach the search StringVar trace cleanly."""
        if self._query_trace_id is not None:
            try:
                self.query_var.trace_remove("write", self._query_trace_id)
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._query_trace_id = None
