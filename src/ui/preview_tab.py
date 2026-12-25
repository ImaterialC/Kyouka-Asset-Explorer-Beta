"""Decoupled Preview tab view with generation-guarded batched row insertion.

Must remain free of ``src.gui``, ``src.config``, ``src.dataminer``, ``PIL``,
``pystray``, and ``UnityPy`` imports.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import ttk
from typing import Any

from .tooltips import HoverTooltip


def clear_preview_tree(tree: Any) -> None:
    """Remove all existing rows from a preview Treeview if present."""
    existing_rows = tree.get_children()
    if existing_rows:
        tree.delete(*existing_rows)


def populate_preview_rows(
    tree: Any,
    rows: Sequence[tuple[str, str, str, str]],
    *,
    batch_size: int = 500,
    is_current: Callable[[], bool],
    schedule: Callable[..., Any],
    on_handle: Callable[[Any], None] | None = None,
) -> None:
    """Insert every preview row in UI-sized batches guarded by ``is_current``."""
    clear_preview_tree(tree)
    step = max(1, int(batch_size))

    def _insert_batch(offset: int = 0) -> None:
        if on_handle is not None:
            on_handle(None)
        try:
            if not is_current() or not tree.winfo_exists():
                return
            end = min(len(rows), offset + step)
            for index in range(offset, end):
                tree.insert("", "end", iid=f"preview-{index}", values=rows[index])
            if end < len(rows):
                handle = schedule(1, _insert_batch, end)
                if on_handle is not None:
                    on_handle(handle)
            elif rows:
                tree.yview_moveto(0)
        except tk.TclError:
            return

    _insert_batch()


class PreviewTab:
    """Own the Preview tab summary, table, scrollbars, and batched row lifecycle."""

    def __init__(self, parent: tk.Misc) -> None:
        self.render_generation: int = 0
        self._batch_after_id: str | None = None
        self._disposed = False

        self.frame = ttk.Frame(parent, padding=10)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=1)

        preview_box = ttk.LabelFrame(
            self.frame, text="Target Preview & Download Estimate", padding=10
        )
        preview_box.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        preview_box.columnconfigure(0, weight=1)
        preview_box.rowconfigure(1, weight=1)

        self.summary_var = tk.StringVar(master=self.frame, value="No preview generated.")
        ttk.Label(
            preview_box,
            textvariable=self.summary_var,
            style="Section.TLabel",
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))

        self.tree = ttk.Treeview(
            preview_box,
            columns=("kind", "name", "path", "size"),
            show="headings",
            selectmode="browse",
        )
        for key, label, width, stretch in (
            ("kind", "Target Type", 175, False),
            ("name", "File Name", 260, True),
            ("path", "Resolved Local Path", 620, True),
            ("size", "Size", 100, False),
        ):
            self.tree.heading(key, text=label)
            self.tree.column(
                key,
                width=width,
                minwidth=80,
                anchor="e" if key == "size" else "w",
                stretch=stretch,
            )
        preview_y_scroll = ttk.Scrollbar(
            preview_box, orient="vertical", command=self.tree.yview
        )
        preview_x_scroll = ttk.Scrollbar(
            preview_box, orient="horizontal", command=self.tree.xview
        )
        self.tree.configure(
            yscrollcommand=preview_y_scroll.set,
            xscrollcommand=preview_x_scroll.set,
        )
        self.tree.grid(row=1, column=0, sticky="nsew")
        preview_y_scroll.grid(row=1, column=1, sticky="ns")
        preview_x_scroll.grid(row=2, column=0, sticky="ew")
        self._preview_tooltip = HoverTooltip(
            self.tree,
            lambda _event: (
                "This table lists every target returned by the current preview. "
                "No sample-only or first-N truncation is applied."
            ),
            delay_ms=90,
        )
        self.frame.bind("<Destroy>", self._on_destroy, add="+")

    def _set_batch_handle(self, handle: Any) -> None:
        self._batch_after_id = handle

    def cancel_pending(self) -> None:
        """Cancel any scheduled batched row insertion callback."""
        if self._batch_after_id is not None:
            try:
                self.tree.after_cancel(self._batch_after_id)
            except (tk.TclError, AttributeError):
                pass
            self._batch_after_id = None

    def clear(self, summary_text: str | None = None) -> int:
        """Invalidate pending inserts, clear preview rows, and optionally update summary."""
        self.render_generation += 1
        self.cancel_pending()
        try:
            if self.tree.winfo_exists():
                clear_preview_tree(self.tree)
        except tk.TclError:
            pass
        if summary_text is not None:
            self.summary_var.set(summary_text)
        return self.render_generation

    def populate_rows(
        self,
        rows: Sequence[tuple[str, str, str, str]],
        *,
        batch_size: int = 500,
    ) -> int:
        """Populate preview rows in bounded batches guarded by ``render_generation``."""
        self.render_generation += 1
        generation = self.render_generation
        self.cancel_pending()
        populate_preview_rows(
            self.tree,
            rows,
            batch_size=batch_size,
            is_current=lambda: not self._disposed and generation == self.render_generation,
            schedule=self.tree.after,
            on_handle=self._set_batch_handle,
        )
        return generation

    def _on_destroy(self, event: Any = None) -> None:
        if getattr(event, "widget", None) in (None, self.frame):
            self.dispose()

    def dispose(self) -> None:
        """Invalidate active batches and cancel any pending ``after`` callback."""
        if self._disposed:
            return
        self._disposed = True
        self.render_generation += 1
        self.cancel_pending()
