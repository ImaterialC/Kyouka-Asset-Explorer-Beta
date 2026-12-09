"""Decoupled Glossary 'Search Aliases' sub-tab panel (Explorer UX Stage 1).

Must never import ``src/gui.py``, ``UnityPy``, or ``PIL``. Communicates strictly
through injected callbacks and the headless ``IntentResolver`` / ``ASSET_GLOSSARY``
models. Populates rows lazily on first open to avoid startup DB I/O.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Mapping, Sequence

from ..glossary import ASSET_GLOSSARY
from ..intent_resolver import FACET_ORDER, FACET_SPECS, IntentResolver
from .explorer_tab import (
    DEFAULT_EXPLORER_BORDER_COLOR,
    DEFAULT_EXPLORER_SURFACE_COLOR,
    build_bordered_tree_frame,
)

SECTION_ALL = "All Sections"
SECTION_OFFICIAL = "Official Codenames"
SECTION_BUILTIN = "Built-in Aliases & Intents"
SECTION_USER = "User Aliases"
SECTION_EVENTS = "Event Registry / DB"
SEARCH_DEBOUNCE_MS = 120

GLOSSARY_ALIAS_SECTIONS: tuple[str, ...] = (
    SECTION_ALL,
    SECTION_OFFICIAL,
    SECTION_BUILTIN,
    SECTION_USER,
    SECTION_EVENTS,
)


@dataclass(frozen=True)
class GlossaryAliasRow:
    """Single read-only inspection row shown in the Glossary Search Aliases table."""

    section: str
    key: str
    aliases: str
    source: str
    evidence: str
    notes: str


def build_glossary_alias_rows(
    resolver: IntentResolver,
) -> tuple[tuple[GlossaryAliasRow, ...], tuple[str, ...]]:
    """Build structured rows across all 4 sections plus any status/warning notices."""
    rows: list[GlossaryAliasRow] = []
    notices: list[str] = []

    # 1. Official Cygames Developer Codenames (read-only)
    for term in ASSET_GLOSSARY:
        rows.append(
            GlossaryAliasRow(
                section=SECTION_OFFICIAL,
                key=term.code,
                aliases=term.meaning,
                source="official_glossary",
                evidence="Verified (Read-only)",
                notes=f"[{term.scope}] {term.notes}",
            )
        )

    # 2. Built-in Intent Vocabulary & Packaged Aliases
    for fkey in FACET_ORDER:
        if fkey == "all":
            continue
        spec = FACET_SPECS[fkey]
        rows.append(
            GlossaryAliasRow(
                section=SECTION_BUILTIN,
                key=f"facet:{spec.key} ({spec.label})",
                aliases=", ".join(spec.triggers),
                source="intent_vocabulary",
                evidence="Built-in",
                notes=f"CDN: {', '.join(spec.cdn_prefixes[:4])}. {spec.description}",
            )
        )

    catalog = resolver.alias_catalog
    packaged = catalog.packaged_payload if isinstance(catalog.packaged_payload, Mapping) else {}
    for canonical, aliases in (packaged.get("characters") or {}).items():
        rows.append(
            GlossaryAliasRow(
                section=SECTION_BUILTIN,
                key=str(canonical),
                aliases=", ".join(str(a) for a in aliases),
                source="packaged_aliases",
                evidence="Built-in",
                notes="Character alias mapping (config/aliases.json).",
            )
        )
    for canonical, aliases in (packaged.get("variants") or {}).items():
        rows.append(
            GlossaryAliasRow(
                section=SECTION_BUILTIN,
                key=str(canonical),
                aliases=", ".join(str(a) for a in aliases),
                source="packaged_aliases",
                evidence="Built-in",
                notes="Costume/rarity variant modifier (config/aliases.json).",
            )
        )
    for fkey, fspec in (packaged.get("features") or {}).items():
        if not isinstance(fspec, Mapping):
            continue
        cdn_pfx = ", ".join(str(p) for p in fspec.get("cdn_prefixes", ())[:4])
        tbls = ", ".join(str(t) for t in fspec.get("tables", ())[:3])
        note_parts = []
        if cdn_pfx:
            note_parts.append(f"CDN: {cdn_pfx}")
        if tbls:
            note_parts.append(f"DB: {tbls}")
        rows.append(
            GlossaryAliasRow(
                section=SECTION_BUILTIN,
                key=f"feature:{fkey}",
                aliases=", ".join(str(a) for a in fspec.get("aliases", ())),
                source="packaged_aliases",
                evidence="Built-in",
                notes="; ".join(note_parts) or "Feature alias (config/aliases.json).",
            )
        )

    # 3. User Aliases (user_aliases.json)
    user_payload = catalog.user_payload if isinstance(catalog.user_payload, Mapping) else {}
    if catalog.user_warning:
        notices.append(catalog.user_warning)
    for group_name, note_lbl in (
        ("characters", "User character override (user_aliases.json)."),
        ("variants", "User variant override (user_aliases.json)."),
    ):
        for canonical, aliases in (user_payload.get(group_name) or {}).items():
            rows.append(
                GlossaryAliasRow(
                    section=SECTION_USER,
                    key=str(canonical),
                    aliases=", ".join(str(a) for a in aliases),
                    source="user_aliases",
                    evidence="User Override",
                    notes=note_lbl,
                )
            )
    for fkey, fspec in (user_payload.get("features") or {}).items():
        if not isinstance(fspec, Mapping):
            continue
        rows.append(
            GlossaryAliasRow(
                section=SECTION_USER,
                key=f"feature:{fkey}",
                aliases=", ".join(str(a) for a in fspec.get("aliases", ())),
                source="user_aliases",
                evidence="User Override",
                notes="User feature override (user_aliases.json).",
            )
        )
    for ekey, espec in (user_payload.get("events") or {}).items():
        if not isinstance(espec, Mapping):
            continue
        slug_note = ", ".join(f"a/event_{s}" for s in espec.get("cdn_slugs", ())[:4])
        rows.append(
            GlossaryAliasRow(
                section=SECTION_USER,
                key=f"event:{ekey}",
                aliases=", ".join(str(a) for a in espec.get("aliases", ())),
                source="user_aliases",
                evidence="Candidate",
                notes=slug_note or str(espec.get("notes") or "User event override (user_aliases.json)."),
            )
        )

    # 4. Event Registry / Master DB entries (strictly Candidate)
    event_entries = resolver.get_all_event_entries()
    if not resolver.db_available:
        notices.append("Master DB not loaded — showing packaged/user event entries only.")
    for tnotice in (*resolver.db_table_notices, *resolver.warnings):
        if tnotice and tnotice not in notices:
            notices.append(tnotice)
    for ent in event_entries:
        pattern_parts: list[str] = []
        if ent.story_group_ids:
            pattern_parts.append(
                "storydata_" + "/".join(str(g) for g in ent.story_group_ids[:3]) + "*"
            )
        if ent.shiori_event_ids:
            pattern_parts.append(
                "event_shiori_teaser_" + "/".join(str(s) for s in ent.shiori_event_ids[:3])
            )
        if ent.cdn_slugs:
            pattern_parts.append(
                ", ".join(f"a/event_{sl}" for sl in ent.cdn_slugs[:3])
            )
        if ent.still_ids:
            pattern_parts.append(f"{len(ent.still_ids)} still(s)")
        alias_text = ", ".join(ent.aliases[:4]) if ent.aliases else ent.title
        note_text = "; ".join(part for part in ("; ".join(pattern_parts), ent.notes) if part)
        rows.append(
            GlossaryAliasRow(
                section=SECTION_EVENTS,
                key=ent.key,
                aliases=alias_text,
                source=ent.source,
                evidence=ent.evidence,
                notes=note_text,
            )
        )

    return tuple(rows), tuple(notices)


def filter_glossary_alias_rows(
    rows: Sequence[GlossaryAliasRow],
    *,
    keyword: str = "",
    section: str = SECTION_ALL,
) -> tuple[GlossaryAliasRow, ...]:
    """Filter Search Aliases rows by section and case-insensitive substring.

    In ``All Sections`` mode, user-defined events that appear under both
    ``User Aliases`` and ``Event Registry / DB`` are deduplicated so each
    user event renders once.
    """
    kw = str(keyword or "").strip().casefold()
    sec = str(section or SECTION_ALL).strip()
    dedup_all = not sec or sec == SECTION_ALL
    user_event_keys: set[str] = (
        {
            row.key[len("event:") :]
            for row in rows
            if row.section == SECTION_USER
            and row.source == "user_aliases"
            and row.key.startswith("event:")
        }
        if dedup_all
        else set()
    )
    out: list[GlossaryAliasRow] = []
    for row in rows:
        if sec and sec != SECTION_ALL and row.section != sec:
            continue
        if (
            dedup_all
            and row.section == SECTION_EVENTS
            and row.source == "user_aliases"
            and row.key in user_event_keys
        ):
            continue
        if kw:
            haystack = f"{row.section} {row.key} {row.aliases} {row.source} {row.evidence} {row.notes}".casefold()
            if kw not in haystack:
                continue
        out.append(row)
    return tuple(out)


@dataclass
class GlossaryAliasesPanelWidgets:
    """Controller state for the Glossary 'Search Aliases' sub-tab."""

    container: Any
    search_var: Any
    search_entry: Any
    section_var: Any
    section_combo: Any
    btn_edit_aliases: Any
    btn_open_folder: Any
    btn_reload_aliases: Any
    status_var: Any
    status_label: Any
    tree: Any
    resolve_intent_resolver: Callable[[], IntentResolver]
    on_edit_user_aliases: Callable[[], None]
    on_open_alias_folder: Callable[[], None]
    on_reload_aliases: Callable[[], None]

    _all_rows: tuple[GlossaryAliasRow, ...] = field(default=(), init=False)
    _notices: tuple[str, ...] = field(default=(), init=False)
    _populated: bool = field(default=False, init=False)
    _search_after_id: Any = field(default=None, init=False)
    _search_trace_id: str | None = field(default=None, init=False)

    @property
    def is_populated(self) -> bool:
        return self._populated

    def _cancel_pending_search(self) -> None:
        if self._search_after_id is not None:
            try:
                self.container.after_cancel(self._search_after_id)
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._search_after_id = None

    def _schedule_filtered_render(self) -> None:
        self._cancel_pending_search()
        after_fn = getattr(self.container, "after", None)
        if callable(after_fn):
            try:
                self._search_after_id = after_fn(
                    SEARCH_DEBOUNCE_MS, self._flush_debounced_search
                )
                return
            except (tk.TclError, AttributeError):
                self._search_after_id = None
        self._render_filtered()

    def _flush_debounced_search(self) -> None:
        self._search_after_id = None
        try:
            exists_fn = getattr(self.container, "winfo_exists", None)
            if callable(exists_fn) and not exists_fn():
                return
        except (tk.TclError, AttributeError):
            return
        self._render_filtered()

    def dispose(self) -> None:
        """Cancel pending debounce timers and detach StringVar traces cleanly."""
        self._cancel_pending_search()
        if self._search_trace_id is not None and self.search_var is not None:
            trace_remove = getattr(self.search_var, "trace_remove", None)
            if callable(trace_remove):
                try:
                    trace_remove("write", self._search_trace_id)
                except (tk.TclError, AttributeError, ValueError):
                    pass
            self._search_trace_id = None

    def ensure_populated(self) -> None:
        """Lazily populate rows on first open (avoiding startup SQLite I/O)."""
        if not self._populated:
            self.refresh()

    def refresh(self) -> None:
        """Rebuild rows from the active IntentResolver and re-render the Treeview."""
        self._cancel_pending_search()
        resolver = self.resolve_intent_resolver()
        rows, notices = build_glossary_alias_rows(resolver)
        self._all_rows = rows
        self._notices = notices
        self._populated = True
        self._render_filtered()

    def _render_filtered(self) -> None:
        try:
            kw = str(self.search_var.get() or "")
        except (tk.TclError, AttributeError):
            kw = ""
        try:
            sec = str(self.section_var.get() or SECTION_ALL)
        except (tk.TclError, AttributeError):
            sec = SECTION_ALL

        matched = filter_glossary_alias_rows(self._all_rows, keyword=kw, section=sec)
        if self.tree is not None:
            try:
                existing = self.tree.get_children("")
                if existing:
                    self.tree.delete(*existing)
                for row in matched:
                    self.tree.insert(
                        "",
                        "end",
                        values=(
                            row.section,
                            row.key,
                            row.aliases,
                            row.source,
                            row.evidence,
                            row.notes,
                        ),
                    )
            except (tk.TclError, AttributeError):
                pass

        counts_by_sec = {
            SECTION_OFFICIAL: sum(1 for r in self._all_rows if r.section == SECTION_OFFICIAL),
            SECTION_BUILTIN: sum(1 for r in self._all_rows if r.section == SECTION_BUILTIN),
            SECTION_USER: sum(1 for r in self._all_rows if r.section == SECTION_USER),
            SECTION_EVENTS: sum(1 for r in self._all_rows if r.section == SECTION_EVENTS),
        }
        total_unique = len(filter_glossary_alias_rows(self._all_rows, section=SECTION_ALL))
        summary = (
            f"Showing {len(matched):,} of {total_unique:,} entries "
            f"(Official: {counts_by_sec[SECTION_OFFICIAL]}, "
            f"Built-in: {counts_by_sec[SECTION_BUILTIN]}, "
            f"User: {counts_by_sec[SECTION_USER]}, "
            f"Events: {counts_by_sec[SECTION_EVENTS]})"
        )
        if self._notices:
            joined_notices = " | ".join(self._notices)
            notice_lbl = "Notices" if len(self._notices) > 1 else "Notice"
            summary += f" · {notice_lbl}: {joined_notices}"
        try:
            self.status_var.set(summary)
        except (tk.TclError, AttributeError):
            pass


def build_glossary_aliases_panel(
    parent: ttk.Widget,
    *,
    resolve_intent_resolver: Callable[[], IntentResolver],
    on_edit_user_aliases: Callable[[], None],
    on_open_alias_folder: Callable[[], None],
    on_reload_aliases: Callable[[], None],
    bind_tooltip: Callable[[tk.Widget, Callable[[Any], str]], None] | None = None,
    border_color: str = DEFAULT_EXPLORER_BORDER_COLOR,
    surface_color: str = DEFAULT_EXPLORER_SURFACE_COLOR,
) -> GlossaryAliasesPanelWidgets:
    """Build the pure-grid Glossary 'Search Aliases' panel without importing ``src.gui``."""
    container = ttk.Frame(parent, padding=8)
    container.columnconfigure(0, weight=1)
    container.rowconfigure(2, weight=1)

    # Row 0: Two compact rows (Row 0a: Filter + Section; Row 0b: Edit / Open Folder / Reload)
    bar = ttk.Frame(container, style="Card.TFrame")
    bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
    bar.columnconfigure(1, weight=1)

    ttk.Label(bar, text="Filter Aliases:", style="Card.TLabel").grid(
        row=0, column=0, padx=(0, 6), sticky="w"
    )
    search_var = tk.StringVar(value="")
    search_entry = ttk.Entry(bar, textvariable=search_var)
    search_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8))

    ttk.Label(bar, text="Section:", style="Card.TLabel").grid(
        row=0, column=2, padx=(0, 4), sticky="w"
    )
    section_var = tk.StringVar(value=SECTION_ALL)
    section_combo = ttk.Combobox(
        bar,
        textvariable=section_var,
        values=GLOSSARY_ALIAS_SECTIONS,
        state="readonly",
        width=20,
    )
    section_combo.grid(row=0, column=3, sticky="e")

    actions_row = ttk.Frame(bar, style="Card.TFrame")
    actions_row.grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 0))

    btn_edit_aliases = ttk.Button(
        actions_row, text="Edit User Aliases...", command=on_edit_user_aliases
    )
    btn_edit_aliases.grid(row=0, column=0, padx=(0, 6), sticky="w")

    btn_open_folder = ttk.Button(
        actions_row, text="Open Alias Folder...", command=on_open_alias_folder
    )
    btn_open_folder.grid(row=0, column=1, padx=(0, 6), sticky="w")

    btn_reload_aliases = ttk.Button(
        actions_row, text="Reload Aliases", style="Primary.TButton", command=on_reload_aliases
    )
    btn_reload_aliases.grid(row=0, column=2, sticky="w")

    # Row 1: Section summary & provenance / warning status line
    status_var = tk.StringVar(value="Open this tab to load Search Aliases and Event Registry.")
    status_label = ttk.Label(
        container,
        textvariable=status_var,
        style="Muted.TLabel",
        width=1,
        anchor="w",
    )
    status_label.grid(row=1, column=0, sticky="ew", padx=2, pady=(0, 4))

    # Row 2: Structured 6-column read-only Treeview
    tree_frame = build_bordered_tree_frame(
        container,
        border_color=border_color,
        surface_color=surface_color,
    )
    tree_frame.grid(row=2, column=0, sticky="nsew")

    tree = ttk.Treeview(
        tree_frame,
        columns=("section", "key", "aliases", "source", "evidence", "notes"),
        show="headings",
    )
    tree.heading("section", text="Section", anchor="w")
    tree.heading("key", text="Key / Term", anchor="w")
    tree.heading("aliases", text="Aliases / Meaning", anchor="w")
    tree.heading("source", text="Source", anchor="w")
    tree.heading("evidence", text="Evidence", anchor="w")
    tree.heading("notes", text="Notes / CDN Patterns", anchor="w")

    tree.column("section", width=100, minwidth=80, anchor="w", stretch=False)
    tree.column("key", width=95, minwidth=75, anchor="w", stretch=False)
    tree.column("aliases", width=125, minwidth=95, anchor="w", stretch=True)
    tree.column("source", width=80, minwidth=70, anchor="w", stretch=False)
    tree.column("evidence", width=80, minwidth=70, anchor="w", stretch=False)
    tree.column("notes", width=120, minwidth=95, anchor="w", stretch=True)

    vscroll = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
    hscroll = ttk.Scrollbar(tree_frame, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vscroll.set, xscrollcommand=hscroll.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vscroll.grid(row=0, column=1, sticky="ns")
    hscroll.grid(row=1, column=0, sticky="ew")

    widgets = GlossaryAliasesPanelWidgets(
        container=container,
        search_var=search_var,
        search_entry=search_entry,
        section_var=section_var,
        section_combo=section_combo,
        btn_edit_aliases=btn_edit_aliases,
        btn_open_folder=btn_open_folder,
        btn_reload_aliases=btn_reload_aliases,
        status_var=status_var,
        status_label=status_label,
        tree=tree,
        resolve_intent_resolver=resolve_intent_resolver,
        on_edit_user_aliases=on_edit_user_aliases,
        on_open_alias_folder=on_open_alias_folder,
        on_reload_aliases=on_reload_aliases,
    )

    widgets._search_trace_id = search_var.trace_add(
        "write",
        lambda *_: widgets._schedule_filtered_render() if widgets.is_populated else None,
    )

    def _on_section_selected(_event: Any) -> None:
        if widgets.is_populated:
            widgets._cancel_pending_search()
            widgets._render_filtered()

    section_combo.bind("<<ComboboxSelected>>", _on_section_selected, add="+")

    def _on_container_destroy(event: Any) -> None:
        if getattr(event, "widget", None) is container:
            widgets.dispose()

    container.bind("<Destroy>", _on_container_destroy, add="+")

    if callable(bind_tooltip):
        bind_tooltip(
            search_entry,
            lambda _e: "Filter official codenames, built-in intents, user aliases, and Event Registry entries.",
        )
        bind_tooltip(
            section_combo,
            lambda _e: "Narrow the table to Official Codenames, Built-in Aliases & Intents, User Aliases, or Event Registry / DB.",
        )
        bind_tooltip(
            btn_edit_aliases,
            lambda _e: "Open user_aliases.json (creating a clean template if missing, never overwriting corrupt JSON).",
        )
        bind_tooltip(
            btn_open_folder,
            lambda _e: "Open the runtime folder containing user_aliases.json.",
        )
        bind_tooltip(
            btn_reload_aliases,
            lambda _e: "Reload user_aliases.json and refresh Glossary, Explorer, and Metadata alias caches together.",
        )
        bind_tooltip(
            status_label,
            lambda _e: str(
                widgets.status_var.get()
                or "Search Aliases and Event Registry summary and provenance notices."
            ),
        )
        bind_tooltip(
            tree,
            lambda _e: "Read-only Search Aliases & Event Registry table with explicit source and Candidate evidence provenance.",
        )

    return widgets


__all__ = [
    "GLOSSARY_ALIAS_SECTIONS",
    "GlossaryAliasRow",
    "GlossaryAliasesPanelWidgets",
    "SEARCH_DEBOUNCE_MS",
    "SECTION_ALL",
    "SECTION_BUILTIN",
    "SECTION_EVENTS",
    "SECTION_OFFICIAL",
    "SECTION_USER",
    "build_glossary_alias_rows",
    "build_glossary_aliases_panel",
    "filter_glossary_alias_rows",
]
