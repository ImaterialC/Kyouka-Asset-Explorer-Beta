"""Decoupled Metadata tab view and shared state helpers.

Must remain free of ``src.gui``, ``src.config``, ``src.dataminer``, ``PIL``,
``pystray``, and ``UnityPy`` imports. Reuses ``src.ui.metadata_footer`` directly,
keeps the alias banner strictly outside the results ``Treeview``, and preserves
1:1 ``iid=str(index)`` alignment for app-owned selection and export handlers.
"""
from __future__ import annotations

import sys
import tkinter as tk
from collections.abc import Callable, Mapping, Sequence
from tkinter import ttk
from typing import Any

from .metadata_footer import MetadataFooterWidgets, build_metadata_footer
from .palette import COLORS
from .tooltips import HoverTooltip

METADATA_DB_MISSING_NOTICE = (
    "Master DB is not installed. Metadata search, database exports, and DB-to-Unity linking are disabled. "
    "Click the Master DB indicator in the header to check the selected source and install a validated copy. "
    "CDN downloads, manifests, and local Unity tools remain available."
)
METADATA_DB_MISSING_COUNT = (
    "Master DB missing · install a database source to browse metadata."
)
METADATA_DB_MISSING_DETAIL = (
    "The external Master DB is not installed.\n\n"
    "Choose a provider in Settings, then click the Master DB indicator in the top header. "
    "The updater validates the SQLite database before making it active."
)


def apply_metadata_alias_banner(
    banner_var: Any | None,
    banner_label: Any | None,
    text: str,
) -> None:
    """Display or hide the dedicated alias-resolution banner outside ``metadata_tree``."""
    clean = str(text or "").strip()
    if banner_var is not None:
        banner_var.set(clean)
    if banner_label is not None:
        try:
            if clean:
                banner_label.grid()
            else:
                banner_label.grid_remove()
        except (tk.TclError, AttributeError):
            pass


def apply_metadata_category_controls(
    category: str,
    *,
    skill_level_bar: Any | None = None,
    unit_label: Any | None = None,
    unit_combo: Any | None = None,
    query_label: Any | None = None,
) -> bool:
    """Toggle category-specific controls and return whether Unit choices should refresh."""
    if skill_level_bar is not None:
        if category == "Unit skills":
            skill_level_bar.grid()
        else:
            skill_level_bar.grid_remove()

    if unit_combo is None:
        return False
    if category == "Specific Unit (ID)":
        if unit_label is not None:
            unit_label.grid()
        unit_combo.grid()
        if query_label is not None:
            query_label.configure(text="Optional Japanese / English filter:")
        return True
    if unit_label is not None:
        unit_label.grid_remove()
    unit_combo.grid_remove()
    if query_label is not None:
        query_label.configure(text="ID / Japanese / English text:")
    return False


def write_metadata_detail(detail_text: Any, content: str) -> None:
    """Replace the read-only Metadata detail pane text safely."""
    detail_text.configure(state="normal")
    detail_text.delete("1.0", "end")
    detail_text.insert("1.0", content)
    detail_text.configure(state="disabled")


def populate_metadata_tree(
    tree: Any,
    rows: Sequence[tuple[Any, ...]],
) -> None:
    """Clear selection and rebuild result rows with exact ``iid=str(index)`` identity."""
    existing_selection = tree.selection()
    if existing_selection:
        tree.selection_remove(*existing_selection)
    existing_rows = tree.get_children()
    if existing_rows:
        tree.delete(*existing_rows)
    for idx, values in enumerate(rows):
        tree.insert("", "end", iid=str(idx), values=values)


def apply_metadata_availability(
    available: bool,
    *,
    notice_var: Any | None = None,
    notice_label: Any | None = None,
    db_controls: Sequence[Any] = (),
    footer: MetadataFooterWidgets | None = None,
    category_combo: Any | None = None,
    query_entry: Any | None = None,
    unit_combo: Any | None = None,
    unit_var: Any | None = None,
    unit_values: Sequence[str] = (),
    banner_var: Any | None = None,
    banner_label: Any | None = None,
    count_var: Any | None = None,
    detail_text: Any | None = None,
) -> None:
    """Enable or disable DB-dependent controls while keeping Unity export active."""
    if available:
        if notice_label is not None:
            notice_label.grid_remove()
    else:
        if notice_var is not None:
            notice_var.set(METADATA_DB_MISSING_NOTICE)
        if notice_label is not None:
            notice_label.grid()
    for widget in db_controls:
        try:
            widget.configure(state="normal" if available else "disabled")
        except (tk.TclError, AttributeError):
            continue
    if footer is not None:
        footer.set_db_export_enabled(available)
    if category_combo is not None:
        category_combo.configure(state="readonly" if available else "disabled")
    if query_entry is not None:
        query_entry.configure(state="normal" if available else "disabled")
    if unit_combo is not None:
        values = tuple(unit_values)
        unit_combo.configure(
            state="readonly" if available and values else "disabled",
            values=values if available else (),
        )
        if not available and unit_var is not None:
            unit_var.set("")
    if not available:
        apply_metadata_alias_banner(banner_var, banner_label, "")
        if count_var is not None:
            count_var.set(METADATA_DB_MISSING_COUNT)
        if detail_text is not None:
            write_metadata_detail(detail_text, METADATA_DB_MISSING_DETAIL)


class MetadataTab:
    """Own the Master DB Metadata Explorer tab layout and presentation controls."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        categories: Sequence[str],
        on_category_changed: Callable[[], None],
        on_search: Callable[[], None],
        on_audit: Callable[[], None],
        on_inventory: Callable[[], None],
        on_comment_fields: Callable[[], None],
        on_record_selected: Callable[[Any], None],
        on_record_double_click: Callable[[Any], str | None],
        on_export_results: Callable[[], None],
        on_export_translation: Callable[[], None],
        on_export_all_japanese: Callable[[], None],
        on_export_category_corpus: Callable[[], None],
        on_export_unity_text: Callable[[], None],
        on_find_related_cdn: Callable[[], None],
        on_cross_reference_unity: Callable[[], None],
        on_menu_hint: Callable[[str], None],
        bind_tooltip: Callable[[tk.Widget, Callable[[Any], str]], Any] | None = None,
        colors: Mapping[str, str] = COLORS,
        default_category: str = "All metadata categories",
    ) -> None:
        def _attach_tooltip(widget: tk.Widget, provider: Callable[[Any], str]) -> Any:
            if bind_tooltip is not None:
                return bind_tooltip(widget, provider)
            return HoverTooltip(widget, provider, delay_ms=90)

        self.frame = ttk.Frame(parent, padding=10)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(1, weight=1)

        intro = ttk.LabelFrame(
            self.frame, text="Master Database — Metadata Explorer", padding=10
        )
        intro.grid(row=0, column=0, sticky="ew")
        intro.columnconfigure(1, weight=1)
        intro.columnconfigure(3, weight=1)

        self.db_notice_var = tk.StringVar(master=self.frame, value="")
        self.db_notice_label = ttk.Label(
            intro,
            textvariable=self.db_notice_var,
            style="MutedBg.TLabel",
            wraplength=980,
            justify="left",
        )
        self.db_notice_label.grid(
            row=0, column=0, columnspan=5, sticky="ew", pady=(0, 6)
        )

        ttk.Label(intro, text="Category:", style="Card.TLabel").grid(
            row=1, column=0, sticky="w", padx=(0, 6)
        )
        self.category_var = tk.StringVar(master=self.frame, value=default_category)
        self.category_combo = ttk.Combobox(
            intro,
            textvariable=self.category_var,
            state="readonly",
            values=list(categories),
            width=29,
        )
        self.category_combo.grid(row=1, column=1, sticky="ew", padx=(0, 8))
        self._category_tooltip = _attach_tooltip(
            self.category_combo,
            lambda _event: (
                "All Japanese text scans the actual text values in every database table, "
                "including fields not named comment or description. Story ID prefixes: "
                "0 system/other, 1 character, 2 main, 3 guild, 4 special, 5 event, "
                "6 dear/intimacy, 7 Luna Tower, 9 anniversary/raid. Prefix 5 searches "
                "both event_story_detail and seven_story_data. Unit Skills follows "
                "unit_skill_data → skill_data → skill_action."
            ),
        )
        self.category_combo.bind(
            "<<ComboboxSelected>>",
            lambda _event: on_category_changed(),
            add="+",
        )

        self.unit_var = tk.StringVar(master=self.frame, value="")
        self.unit_label = ttk.Label(intro, text="Unit:", style="Card.TLabel")
        self.unit_label.grid(row=1, column=2, sticky="w", padx=(8, 6))
        self.unit_combo = ttk.Combobox(
            intro,
            textvariable=self.unit_var,
            state="disabled",
            values=(),
            width=39,
        )
        self.unit_combo.grid(row=1, column=3, columnspan=2, sticky="ew", padx=(0, 0))
        self._unit_tooltip = _attach_tooltip(
            self.unit_combo,
            lambda _event: (
                "Choose a playable Unit from the current Master DB. The list is rebuilt "
                "from unit_data after the database changes; each choice displays its "
                "English/Japanese name and exact Unit ID."
            ),
        )
        self.unit_label.grid_remove()
        self.unit_combo.grid_remove()

        self.query_label = ttk.Label(
            intro, text="ID / Japanese / English text:", style="Card.TLabel"
        )
        self.query_label.grid(
            row=2, column=0, sticky="w", padx=(0, 6), pady=(6, 0)
        )
        self.query_var = tk.StringVar(master=self.frame)
        self.query_entry = ttk.Entry(intro, textvariable=self.query_var)
        self.query_entry.grid(
            row=2, column=1, sticky="ew", padx=(0, 8), pady=(6, 0)
        )
        self.query_entry.bind("<Return>", lambda _event: on_search())

        actions = ttk.Frame(intro, style="Card.TFrame")
        actions.grid(row=2, column=2, columnspan=3, sticky="e", padx=(8, 0))
        self.btn_search = ttk.Button(
            actions,
            text="Search Metadata",
            style="Primary.TButton",
            command=on_search,
        )
        self.btn_search.pack(side="left")
        self._search_tooltip = _attach_tooltip(
            self.btn_search,
            lambda _event: (
                "Search the validated local master.db by ID, Japanese/English name, or text keyword. "
                "Leave the query empty to browse the first 250 records in the selected category. "
                "Choose Specific Unit (ID) to browse records linked to a Unit selected from the current unit_data table."
            ),
        )

        secondary_actions = ttk.Frame(intro, style="Card.TFrame")
        secondary_actions.grid(
            row=3, column=0, columnspan=5, sticky="w", pady=(6, 0)
        )
        self.btn_audit = ttk.Button(
            secondary_actions, text="Audit Tables", command=on_audit
        )
        self.btn_audit.pack(side="left", padx=(0, 6))
        self.btn_inventory = ttk.Button(
            secondary_actions, text="All DB Tables", command=on_inventory
        )
        self.btn_inventory.pack(side="left", padx=(0, 6))
        self.btn_comment_fields = ttk.Button(
            secondary_actions,
            text="Find Comment Fields",
            command=on_comment_fields,
        )
        self.btn_comment_fields.pack(side="left")
        self._action_tooltips = (
            _attach_tooltip(
                self.btn_audit,
                lambda _event: "Check whether expected metadata tables and lookup columns exist.",
            ),
            _attach_tooltip(
                self.btn_inventory,
                lambda _event: "Browse every SQLite table and its columns.",
            ),
            _attach_tooltip(
                self.btn_comment_fields,
                lambda _event: "Discover candidate comment/text fields across all database tables.",
            ),
        )

        self.skill_level_bar = ttk.Frame(intro, style="Card.TFrame")
        self.skill_level_bar.grid(
            row=4, column=0, columnspan=5, sticky="w", pady=(6, 0)
        )
        ttk.Label(
            self.skill_level_bar, text="Skill Level:", style="Card.TLabel"
        ).pack(side="left")
        self.skill_level_var = tk.StringVar(master=self.frame, value="1")
        self.skill_level_spinbox = ttk.Spinbox(
            self.skill_level_bar,
            from_=1,
            to=999,
            increment=1,
            width=7,
            textvariable=self.skill_level_var,
        )
        self.skill_level_spinbox.pack(side="left", padx=(6, 12))
        self._skill_level_tooltip = _attach_tooltip(
            self.skill_level_spinbox,
            lambda _event: (
                "Unit Skills only. Known formula patterns are calculated; unsupported "
                "action types retain their original raw parameters."
            ),
        )
        self.skill_level_bar.grid_remove()

        body = ttk.Frame(self.frame)
        body.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        results_box = ttk.LabelFrame(body, text="Matching Database Records", padding=8)
        results_box.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        results_box.columnconfigure(0, weight=1)
        results_box.rowconfigure(2, weight=1)

        self.count_var = tk.StringVar(
            master=self.frame, value="No metadata search has been run yet."
        )
        self.count_label = ttk.Label(
            results_box,
            textvariable=self.count_var,
            style="Muted.TLabel",
            anchor="e",
        )
        self.count_label.grid(row=0, column=0, sticky="e", pady=(0, 4))
        self._count_tooltip = _attach_tooltip(
            self.count_label,
            lambda _event: (
                "Search status and result count for the current Master DB query. "
                "A new search replaces the currently displayed records."
            ),
        )

        self.alias_banner_var = tk.StringVar(master=self.frame, value="")
        self.alias_banner_label = ttk.Label(
            results_box,
            textvariable=self.alias_banner_var,
            style="MutedBg.TLabel",
            anchor="w",
            wraplength=760,
            justify="left",
        )
        self.alias_banner_label.grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=(0, 6)
        )
        self.alias_banner_label.grid_remove()

        self.tree = ttk.Treeview(
            results_box,
            columns=("table", "key", "title", "preview"),
            show="headings",
            selectmode="browse",
        )
        for name, label, width in (
            ("table", "Source Table", 150),
            ("key", "Record ID", 105),
            ("title", "Title / Name", 190),
            ("preview", "Text Preview", 310),
        ):
            self.tree.heading(name, text=label)
            self.tree.column(
                name,
                width=width,
                minwidth=70,
                anchor="w",
                stretch=(name in ("title", "preview")),
            )
        meta_scroll = ttk.Scrollbar(
            results_box, orient="vertical", command=self.tree.yview
        )
        self.tree.configure(yscrollcommand=meta_scroll.set)
        self.tree.grid(row=2, column=0, sticky="nsew")
        meta_scroll.grid(row=2, column=1, sticky="ns")

        self.footer: MetadataFooterWidgets = build_metadata_footer(
            results_box,
            on_export_results=on_export_results,
            on_export_translation=on_export_translation,
            on_export_all_japanese=on_export_all_japanese,
            on_export_category_corpus=on_export_category_corpus,
            on_export_unity_text=on_export_unity_text,
            on_find_related_cdn=on_find_related_cdn,
            on_cross_reference_unity=on_cross_reference_unity,
            on_menu_hint=on_menu_hint,
            bind_tooltip=_attach_tooltip,
        )
        self.footer.container.grid(
            row=3, column=0, columnspan=2, sticky="ew", pady=(8, 0)
        )
        self.btn_export_menu = self.footer.btn_export_menu
        self.export_menu = self.footer.export_menu
        self.btn_find_related_cdn = self.footer.btn_find_related_cdn
        self.btn_cross_reference_unity = self.footer.btn_cross_reference_unity

        self.tree.bind("<<TreeviewSelect>>", on_record_selected)
        self.tree.bind("<Double-1>", on_record_double_click)

        detail_box = ttk.LabelFrame(body, text="Complete Record", padding=8)
        detail_box.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        detail_box.columnconfigure(0, weight=1)
        detail_box.rowconfigure(0, weight=1)
        mono_font = ("Consolas", 9) if sys.platform == "win32" else ("Monospace", 9)
        self.detail_text = tk.Text(
            detail_box,
            wrap="word",
            bg=colors["input_bg"],
            fg=colors["text"],
            insertbackground=colors["text"],
            relief="flat",
            font=mono_font,
            state="disabled",
        )
        detail_scroll = ttk.Scrollbar(
            detail_box, orient="vertical", command=self.detail_text.yview
        )
        self.detail_text.configure(yscrollcommand=detail_scroll.set)
        self.detail_text.grid(row=0, column=0, sticky="nsew")
        detail_scroll.grid(row=0, column=1, sticky="ns")

        self.db_controls: list[tk.Misc] = [
            self.category_combo,
            self.query_entry,
            self.btn_search,
            self.btn_audit,
            self.btn_inventory,
            self.btn_comment_fields,
            self.skill_level_spinbox,
            self.btn_find_related_cdn,
            self.btn_cross_reference_unity,
        ]
        self.set_detail(
            "Select a matching database record to inspect its complete fields."
        )
        self.frame.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, event: Any) -> None:
        if getattr(event, "widget", None) is self.frame:
            self.dispose()

    def set_alias_banner(self, text: str) -> None:
        """Show or hide the dedicated alias-resolution banner outside the tree."""
        apply_metadata_alias_banner(self.alias_banner_var, self.alias_banner_label, text)

    def set_db_available(
        self, available: bool, *, unit_values: Sequence[str] = ()
    ) -> None:
        """Toggle DB-dependent controls and footer menu entries while preserving Unity export."""
        apply_metadata_availability(
            available,
            notice_var=self.db_notice_var,
            notice_label=self.db_notice_label,
            db_controls=self.db_controls,
            footer=self.footer,
            category_combo=self.category_combo,
            query_entry=self.query_entry,
            unit_combo=self.unit_combo,
            unit_var=self.unit_var,
            unit_values=unit_values,
            banner_var=self.alias_banner_var,
            banner_label=self.alias_banner_label,
            count_var=self.count_var,
            detail_text=self.detail_text,
        )

    def update_category_controls(self, category: str | None = None) -> bool:
        """Toggle skill-level / Unit picker widgets for the selected category."""
        selected = self.category_var.get() if category is None else category
        return apply_metadata_category_controls(
            selected,
            skill_level_bar=self.skill_level_bar,
            unit_label=self.unit_label,
            unit_combo=self.unit_combo,
            query_label=self.query_label,
        )

    def set_results(
        self,
        rows: Sequence[tuple[Any, ...]],
        *,
        count_text: str,
        alias_summary: str = "",
        select_first: bool = True,
    ) -> None:
        """Replace result rows with ``iid=str(index)`` alignment and update banner/count."""
        populate_metadata_tree(self.tree, rows)
        self.count_var.set(count_text)
        self.set_alias_banner(alias_summary)
        if rows and select_first:
            children = self.tree.get_children()
            if children:
                first = children[0]
                self.tree.selection_set(first)
                self.tree.focus(first)

    def get_selected_index(self) -> int | None:
        """Return the integer index of the selected result row, or ``None``."""
        selected = self.tree.selection()
        if not selected:
            return None
        try:
            index = int(selected[0])
        except (TypeError, ValueError):
            return None
        return index if index >= 0 else None

    def set_detail(self, content: str) -> None:
        """Update the read-only detail text pane."""
        write_metadata_detail(self.detail_text, content)

    def dispose(self) -> None:
        """Cleanup hook matching other decoupled tab controllers."""
        return
