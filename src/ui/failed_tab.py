"""Failure list widgets and record rendering for the Failed tab."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Mapping, Sequence


class FailedTab:
    """Own the Failed tab's list and count display."""

    def __init__(
        self,
        parent: ttk.Notebook,
        *,
        on_retry_all: Callable[[], None],
        on_reload: Callable[[], None],
        on_clear: Callable[[], None],
        register_tooltip: Callable[[tk.Misc], None],
    ) -> None:
        self.frame = ttk.Frame(parent, padding=10)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(1, weight=1)

        top = ttk.Frame(self.frame, style="Card.TFrame", padding=8)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.btn_retry_all = ttk.Button(
            top,
            text="Retry All Failed Files",
            style="Primary.TButton",
            command=on_retry_all,
        )
        top.columnconfigure(3, weight=1)
        self.btn_retry_all.grid(row=0, column=0, padx=(0, 8))
        ttk.Button(top, text="Reload List", command=on_reload).grid(
            row=0, column=1, padx=(0, 8)
        )
        clear_button = ttk.Button(top, text="Clear Failed List", command=on_clear)
        clear_button.grid(row=0, column=2)
        register_tooltip(clear_button)
        self.count_var = tk.StringVar(master=self.frame, value="0 failed files")
        ttk.Label(top, textvariable=self.count_var, style="Muted.TLabel").grid(
            row=0, column=3, sticky="e"
        )

        table_frame = ttk.Frame(self.frame)
        table_frame.grid(row=1, column=0, sticky="nsew")
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            table_frame,
            columns=("name", "source", "kind", "stage", "size", "error"),
            show="headings",
        )
        for key, title in (
            ("name", "File Name"),
            ("source", "Source"),
            ("kind", "Type"),
            ("stage", "Failed Stage"),
            ("size", "Size"),
            ("error", "Last Error"),
        ):
            self.tree.heading(key, text=title)
        self.tree.column("name", width=220, anchor="w")
        self.tree.column("source", width=75, anchor="center", stretch=False)
        self.tree.column("kind", width=105, anchor="center", stretch=False)
        self.tree.column("stage", width=105, anchor="center", stretch=False)
        self.tree.column("size", width=85, anchor="e", stretch=False)
        self.tree.column("error", width=390, anchor="w")
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

    def clear_rows(self) -> None:
        for child in self.tree.get_children():
            self.tree.delete(child)

    def show_records(self, records: Sequence[Mapping[str, object]], format_bytes: Callable[[int], str]) -> None:
        for rec in records:
            self.tree.insert(
                "",
                "end",
                values=(
                    rec.get("name", ""),
                    rec.get("source", "cdn"),
                    rec.get("kind", ""),
                    rec.get("failure_stage", "download"),
                    format_bytes(int(rec.get("size", 0))),
                    rec.get("error", ""),
                ),
            )
        self.count_var.set(f"{len(records)} failed tasks")

    def show_recovery_error(self) -> None:
        self.count_var.set("Failed-task queue needs recovery")
