"""Decoupled Glossary tab controller (Instant Decoder, Codenames, Search Aliases).

Must remain free of ``src.gui``, ``src.config``, ``src.dataminer``, ``PIL``,
``pystray``, and ``UnityPy`` imports. Populates the in-memory Developer Codenames
table on init and keeps Search Aliases lazily populated until its sub-tab is opened.
"""
from __future__ import annotations

import sys
import tkinter as tk
from collections.abc import Callable, Mapping
from tkinter import ttk
from typing import Any

from ..glossary import ASSET_GLOSSARY, explain_asset_name, search_glossary
from ..intent_resolver import IntentResolver
from .glossary_aliases_panel import (
    GlossaryAliasesPanelWidgets,
    build_glossary_aliases_panel,
)
from .palette import COLORS

DEFAULT_DECODER_INPUT = "a/storydata_storydata_5001001.unity3d"
EMPTY_DECODER_MESSAGE = "Enter an asset path or numeric ID."


class GlossaryTab:
    """Own the Glossary tab's Decoder card, Codenames table, and nested Aliases tab."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        resolve_intent_resolver: Callable[[], IntentResolver],
        on_edit_user_aliases: Callable[[], None],
        on_open_alias_folder: Callable[[], None],
        on_reload_aliases: Callable[[], None],
        bind_tooltip: Callable[[tk.Widget, Callable[[Any], str]], None] | None = None,
        colors: Mapping[str, str] = COLORS,
    ) -> None:
        self._search_trace_id: str | None = None

        self.frame = ttk.Frame(parent, padding=10)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(1, weight=1)

        # Decoder Card
        dec = ttk.LabelFrame(
            self.frame,
            text="Instant Decoder: Asset Path / Codename / Story ID (7 digits) / Unit ID (6 digits)",
            padding=10,
        )
        dec.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        dec.columnconfigure(0, weight=1)

        in_row = ttk.Frame(dec, style="Card.TFrame")
        in_row.grid(row=0, column=0, sticky="ew")
        in_row.columnconfigure(0, weight=1)

        self.decode_input_var = tk.StringVar(
            master=self.frame, value=DEFAULT_DECODER_INPUT
        )
        self.decode_entry = ttk.Entry(in_row, textvariable=self.decode_input_var)
        self.decode_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.decode_entry.bind("<Return>", lambda _e: self.run_decoder())
        self.btn_decode = ttk.Button(
            in_row, text="Decode", style="Primary.TButton", command=self.run_decoder
        )
        self.btn_decode.grid(row=0, column=1)

        mono_font = ("Consolas", 9) if sys.platform == "win32" else ("Monospace", 9)
        self.decode_output = tk.Text(
            dec,
            height=4,
            bg=colors["input_bg"],
            fg=colors["success"],
            relief="flat",
            wrap="word",
            state="disabled",
            font=mono_font,
        )
        self.decode_output.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        self.run_decoder()

        # Inner Notebook: Developer Codenames + Search Aliases (lazy-populated on first open)
        self.subnotebook = ttk.Notebook(self.frame)
        self.subnotebook.grid(row=1, column=0, sticky="nsew")

        # Sub-tab 1: Developer Codenames
        gloss = ttk.Frame(self.subnotebook, padding=8)
        gloss.columnconfigure(0, weight=1)
        gloss.rowconfigure(1, weight=1)
        self.subnotebook.add(gloss, text="Developer Codenames")

        search_row = ttk.Frame(gloss, style="Card.TFrame")
        search_row.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        search_row.columnconfigure(1, weight=1)
        ttk.Label(search_row, text="Search Terms:", style="Card.TLabel").grid(
            row=0, column=0, padx=(0, 8)
        )
        self.search_var = tk.StringVar(master=self.frame)
        self._search_trace_id = self.search_var.trace_add(
            "write", lambda *_: self.populate_glossary_table(self.search_var.get())
        )
        self.search_entry = ttk.Entry(search_row, textvariable=self.search_var)
        self.search_entry.grid(row=0, column=1, sticky="ew")

        t_frame = ttk.Frame(gloss)
        t_frame.grid(row=1, column=0, sticky="nsew")
        t_frame.columnconfigure(0, weight=1)
        t_frame.rowconfigure(0, weight=1)

        self.tree = ttk.Treeview(
            t_frame,
            columns=("scope", "code", "meaning", "notes"),
            show="headings",
        )
        self.tree.heading("scope", text="Scope")
        self.tree.heading("code", text="Code / Prefix")
        self.tree.heading("meaning", text="Meaning")
        self.tree.heading("notes", text="Notes")
        self.tree.column("scope", width=100, anchor="center", stretch=False)
        self.tree.column("code", width=130, anchor="w", stretch=False)
        self.tree.column("meaning", width=250, anchor="w")
        self.tree.column("notes", width=440, anchor="w")

        g_scroll = ttk.Scrollbar(t_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=g_scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        g_scroll.grid(row=0, column=1, sticky="ns")

        # Sub-tab 2: Search Aliases (lazy-populated on first open)
        self.aliases_widgets: GlossaryAliasesPanelWidgets = build_glossary_aliases_panel(
            self.subnotebook,
            resolve_intent_resolver=resolve_intent_resolver,
            on_edit_user_aliases=on_edit_user_aliases,
            on_open_alias_folder=on_open_alias_folder,
            on_reload_aliases=on_reload_aliases,
            bind_tooltip=bind_tooltip,
            border_color=colors["border"],
            surface_color=colors["surface"],
        )
        self.subnotebook.add(self.aliases_widgets.container, text="Search Aliases")
        self.subnotebook.bind(
            "<<NotebookTabChanged>>", self._on_subtab_changed, add="+"
        )

        self.populate_glossary_table("")
        self.frame.bind("<Destroy>", self._on_destroy, add="+")

    def _on_subtab_changed(self, _event: Any = None) -> None:
        try:
            selected_id = str(self.subnotebook.select() or "")
            if selected_id == str(self.aliases_widgets.container):
                self.aliases_widgets.ensure_populated()
        except (tk.TclError, AttributeError):
            pass

    def _on_destroy(self, event: Any) -> None:
        if getattr(event, "widget", None) is self.frame:
            self.dispose()

    def run_decoder(self) -> None:
        """Decode the current asset path, codename, or numeric ID into the output pane."""
        target = self.decode_input_var.get().strip()
        lines = explain_asset_name(target) if target else [EMPTY_DECODER_MESSAGE]
        self.decode_output.configure(state="normal")
        try:
            self.decode_output.delete("1.0", "end")
            self.decode_output.insert("1.0", "\n".join(f"• {line}" for line in lines))
        finally:
            self.decode_output.configure(state="disabled")

    def populate_glossary_table(self, keyword: str) -> None:
        """Render matching Developer Codenames rows from the in-memory glossary."""
        for child in self.tree.get_children():
            self.tree.delete(child)
        terms = search_glossary(keyword) if keyword.strip() else ASSET_GLOSSARY
        for term in terms:
            self.tree.insert(
                "", "end", values=(term.scope, term.code, term.meaning, term.notes)
            )

    def select_search_aliases(self) -> None:
        """Switch to the nested Search Aliases sub-tab and populate it if needed."""
        try:
            self.subnotebook.select(self.aliases_widgets.container)
            self.aliases_widgets.ensure_populated()
        except (tk.TclError, AttributeError):
            pass

    def refresh_aliases_if_populated(self) -> None:
        """Refresh Search Aliases rows only if the sub-tab has already been opened."""
        if getattr(self.aliases_widgets, "is_populated", False):
            try:
                self.aliases_widgets.refresh()
            except (tk.TclError, AttributeError):
                pass

    def dispose(self) -> None:
        """Detach variable traces and dispose the nested aliases controller cleanly."""
        if self._search_trace_id is not None:
            try:
                self.search_var.trace_remove("write", self._search_trace_id)
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._search_trace_id = None
        self.aliases_widgets.dispose()
