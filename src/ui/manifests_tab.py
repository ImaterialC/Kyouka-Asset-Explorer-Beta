"""Decoupled Manifests tab view and filtering controller.

Must remain free of ``src.gui``, ``src.config``, ``src.dataminer``, ``PIL``,
``pystray``, and ``UnityPy`` imports. Preserves original manifest indices in
Treeview ``iid`` values across live filtering so app-owned selection and
TruthVersion provenance always resolve exact manifest objects.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import ttk
from typing import Any

from ..glossary import explain_manifest_name


class ManifestsTab:
    """Own the Manifests tab widgets, live search filter, and row-index identity."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        on_load: Callable[[], None],
        on_refresh: Callable[[], None],
        on_inspect: Callable[[], None],
        on_send_to_download: Callable[[], None],
        on_download_selected: Callable[[], None],
        format_bytes: Callable[[int], str],
    ) -> None:
        self._manifests: tuple[Any, ...] = ()
        self._format_bytes = format_bytes
        self._search_trace_id: str | None = None

        self.frame = ttk.Frame(parent, padding=10)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(1, weight=1)

        top = ttk.Frame(self.frame, style="Card.TFrame", padding=8)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        top.columnconfigure(3, weight=1)

        self.btn_load = ttk.Button(
            top,
            text="Load Manifests",
            style="Primary.TButton",
            command=on_load,
        )
        self.btn_load.grid(row=0, column=0, padx=(0, 6))
        self.btn_refresh = ttk.Button(
            top,
            text="Force Refresh",
            command=on_refresh,
        )
        self.btn_refresh.grid(row=0, column=1, padx=(0, 12))

        ttk.Label(top, text="Search:", style="Card.TLabel").grid(
            row=0, column=2, padx=(0, 6)
        )
        self.search_var = tk.StringVar(master=self.frame)
        self._search_trace_id = self.search_var.trace_add(
            "write", lambda *_: self.filter_rows()
        )
        self.search_entry = ttk.Entry(top, textvariable=self.search_var)
        self.search_entry.grid(row=0, column=3, sticky="ew")

        self.count_var = tk.StringVar(master=self.frame, value="Not loaded")
        ttk.Label(top, textvariable=self.count_var, style="Muted.TLabel").grid(
            row=0, column=4, padx=(10, 0)
        )

        table_frame = ttk.Frame(self.frame)
        table_frame.grid(row=1, column=0, sticky="nsew")
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)

        self.tree = ttk.Treeview(
            table_frame,
            columns=("name", "size", "desc"),
            show="headings",
            selectmode="extended",
        )
        self.tree.heading("name", text="CDN Manifest")
        self.tree.heading("size", text="Manifest Size")
        self.tree.heading("desc", text="Category Description")
        self.tree.column("name", width=260, anchor="w")
        self.tree.column("size", width=120, anchor="e", stretch=False)
        self.tree.column("desc", width=520, anchor="w")

        m_scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=m_scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        m_scroll.grid(row=0, column=1, sticky="ns")

        bottom = ttk.Frame(self.frame, style="Card.TFrame", padding=8)
        bottom.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.btn_inspect = ttk.Button(
            bottom, text="Inspect Manifest", command=on_inspect
        )
        self.btn_inspect.pack(side="left", padx=(0, 8))
        self.btn_send_to_download = ttk.Button(
            bottom,
            text="Send to Download Tab (Edit Filters)",
            command=on_send_to_download,
        )
        self.btn_send_to_download.pack(side="left", padx=(0, 8))
        self.btn_download_selected = ttk.Button(
            bottom,
            text="Download Selected Manifests",
            style="Primary.TButton",
            command=on_download_selected,
        )
        self.btn_download_selected.pack(side="left")

        self.frame.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, event: Any) -> None:
        if getattr(event, "widget", None) is self.frame:
            self.dispose()

    def set_manifests(self, manifests: Sequence[Any]) -> None:
        """Replace the displayed manifest sequence and re-apply the current filter."""
        self._manifests = tuple(manifests)
        self.filter_rows()

    def clear(self) -> None:
        """Clear all displayed manifest rows and update the counter to 0 / 0."""
        self._manifests = ()
        self.filter_rows()

    def filter_rows(self) -> None:
        """Re-render matching rows while preserving original ``iid=str(index)``."""
        kw = self.search_var.get().strip().lower()
        for item in self.tree.get_children():
            self.tree.delete(item)
        shown = 0
        for idx, manifest in enumerate(self._manifests):
            desc = explain_manifest_name(manifest.name)
            if kw and kw not in manifest.name.lower() and kw not in desc.lower():
                continue
            size = getattr(manifest, "size", 0)
            size_str = self._format_bytes(size) if size > 0 else "-"
            self.tree.insert(
                "", "end", iid=str(idx), values=(manifest.name, size_str, desc)
            )
            shown += 1
        self.count_var.set(f"{shown} / {len(self._manifests)} manifests")

    def get_selected_indices(self) -> tuple[int, ...]:
        """Return original manifest indices for the currently selected Treeview rows."""
        indices: list[int] = []
        for item in self.tree.selection():
            try:
                idx = int(item)
            except (TypeError, ValueError):
                continue
            if idx >= 0:
                indices.append(idx)
        return tuple(indices)

    def dispose(self) -> None:
        """Detach the search StringVar trace cleanly."""
        if self._search_trace_id is not None:
            try:
                self.search_var.trace_remove("write", self._search_trace_id)
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._search_trace_id = None
