"""Metadata companion result dialogs (Unity cross-reference and CDN asset matches).

Must remain free of ``src.gui``, ``src.config``, ``src.dataminer``, ``PIL``,
``pystray``, and ``UnityPy`` imports. Selection changes, ``<Escape>``, and
closing a dialog never dispatch downloads or handoffs; only explicit user
actions invoke the caller's callbacks.
"""
from __future__ import annotations

import json
import os
import sys
import tkinter as tk
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

from .palette import COLORS
from .tooltips import HoverTooltip


def _format_cross_ref_detail(link: Mapping[str, Any], default_version: Any) -> str:
    """Format provenance and evidence layers for one DB-to-Unity link row."""
    lines = [
        str(link.get("evidence_label", "")),
        "",
        str(link.get("evidence_note", "")),
        "",
        "CDN / bundle provenance:",
        f"  Manifest: {link.get('manifest_name', '')}",
        f"  CDN path: {link.get('path', '')}",
        f"  CDN pool token: {link.get('pool_token', link.get('hash', ''))}",
        f"  Manifest content MD5: {link.get('manifest_content_md5', '')}",
        f"  Expected size: {link.get('expected_size') or link.get('cdn_size') or ''}",
        f"  Actual local size: {link.get('actual_size') or ''}",
        f"  Local MD5: {link.get('local_md5', '')}",
        f"  Local SHA-256: {link.get('local_sha256', '')}",
        f"  TruthVersion: {link.get('truth_version') or default_version}",
        f"  Local path: {link.get('local_path', '')}",
    ]
    if link.get("matched_queries"):
        lines.extend(["", "DB-derived CDN candidate evidence:"])
        for query, role, evidence in zip(
            link.get("matched_queries", []) or [],
            link.get("match_roles", []) or [],
            link.get("match_evidence", []) or [],
        ):
            lines.append(f"  {role}={query} — {evidence}")
    if link.get("metadata_fields"):
        lines.extend(["", "Exact master.db source fields:"])
        for item in link["metadata_fields"][:20]:
            lines.extend(
                [
                    f"  {item.get('source_table')} · {item.get('record_key')}",
                    f"  {item.get('field_path')}: {item.get('source_text')}",
                ]
            )
        if len(link["metadata_fields"]) > 20:
            lines.append(
                f"  … {len(link['metadata_fields']) - 20} more source field(s) omitted from this view"
            )
    if link.get("unity_identifier_matches"):
        lines.extend(["", "Typed Unity identifier token matches:"])
        for item in link["unity_identifier_matches"][:30]:
            lines.extend(
                [
                    (
                        f"  {item.get('match_role')}={item.get('matched_query')} · "
                        f"{item.get('object_type')} · path_id={item.get('path_id')}"
                    ),
                    f"  Matched field: {item.get('matched_field')}",
                    f"  Matched value: {item.get('matched_value')}",
                    f"  Object name: {item.get('object_name')}",
                    f"  Container: {item.get('container')}",
                    (
                        f"  Script: {item.get('script_namespace') or ''}."
                        f"{item.get('script_name') or '(not available)'}"
                    ),
                    f"  DB link note: {item.get('match_evidence')}",
                ]
            )
            if item.get("content_parser"):
                lines.append(
                    f"  Story payload parser: {item.get('content_parser')} · "
                    f"status={item.get('content_parse_status') or 'unknown'}"
                )
            if item.get("content_parse_error"):
                lines.append(f"  Story parse note: {item.get('content_parse_error')}")
            story_fields = item.get("japanese_text_fields", ()) or ()
            if story_fields:
                lines.append("  Parsed Story Japanese source fields:")
                for field in story_fields[:20]:
                    lines.append(
                        f"    {field.get('field_path')}: {field.get('source_text')}"
                    )
                if len(story_fields) > 20:
                    lines.append(
                        f"    … {len(story_fields) - 20} more Story field(s) omitted from this view"
                    )
        if len(link["unity_identifier_matches"]) > 30:
            lines.append(
                f"  … {len(link['unity_identifier_matches']) - 30} more object identifier match(es) omitted from this view"
            )
    if link.get("unity_text_matches"):
        lines.extend(["", "Serialized Unity text matches:"])
        for item in link["unity_text_matches"][:20]:
            lines.extend(
                [
                    (
                        f"  {item.get('object_type')} · path_id={item.get('path_id')} · "
                        f"{item.get('object_name')}"
                    ),
                    f"  Script: {item.get('script_name') or '(not available)'}",
                    f"  Unity field: {item.get('field_path')}",
                    f"  Exact Japanese text: {item.get('source_text')}",
                    f"  Container: {item.get('container')}",
                ]
            )
            if item.get("content_parser"):
                lines.append(
                    f"  Payload parser: {item.get('content_parser')} · "
                    f"status={item.get('content_parse_status') or 'unknown'}"
                )
            if item.get("content_parse_error"):
                lines.append(f"  Parse note: {item.get('content_parse_error')}")
        if len(link["unity_text_matches"]) > 20:
            lines.append(
                f"  … {len(link['unity_text_matches']) - 20} more Unity field match(es) omitted from this view"
            )
    return "\n".join(lines)


class MetadataUnityCrossRefDialog:
    """Display DB-to-Unity evidence rows with explicit guarded bundle inspection."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        report: Mapping[str, Any],
        has_unitypy: bool,
        can_inspect: bool,
        on_inspect_bundle: Callable[[MetadataUnityCrossRefDialog, dict[str, Any]], None]
        | None = None,
        on_install_tooltips: Callable[[tk.Misc], None] | None = None,
        bind_tooltip: Callable[[tk.Widget, Callable[[Any], str]], Any] | None = None,
        colors: Mapping[str, str] = COLORS,
    ) -> None:
        self._report = report
        self._has_unitypy = bool(has_unitypy)
        self._can_inspect = bool(can_inspect)
        self._on_inspect_bundle = on_inspect_bundle
        self._version = report.get("truth_version", "")
        self._links: list[dict[str, Any]] = list(report.get("links", []) or [])
        self._link_count = int(report.get("link_count", 0) or 0)

        entity_label = str(report.get("entity_label", "Selected metadata record"))
        self.win = tk.Toplevel(parent)
        if on_install_tooltips is not None:
            self.win.after_idle(lambda window=self.win: on_install_tooltips(window))
        self.win.title(f"DB ↔ Unity Evidence — {entity_label}")
        self.win.geometry("1280x760")
        self.win.minsize(960, 560)
        self.win.configure(bg=colors["bg"])
        self.win.columnconfigure(0, weight=1)
        self.win.rowconfigure(1, weight=3)
        self.win.rowconfigure(2, weight=2)

        reference_count = int(report.get("metadata_text_reference_count", 0) or 0)
        exact_count = int(report.get("exact_text_match_count", 0) or 0)
        object_identifier_count = int(
            report.get("object_identifier_match_count", 0) or 0
        )
        candidate_count = int(report.get("cdn_candidate_count", 0) or 0)
        inventory_available = bool(report.get("inventory_available"))

        summary_parts = [
            f"TruthVersion {self._version}",
            f"{reference_count} DB Japanese field(s)",
            f"{exact_count} exact Unity field match(es)",
            f"{object_identifier_count} Unity object ID token hit(s)",
            f"{candidate_count} CDN candidate(s)",
            f"{self._link_count} evidence row(s)",
        ]
        if not inventory_available:
            summary_parts.append("Unity text inventory not built")
        if report.get("metadata_text_references_truncated"):
            summary_parts.append("DB text reference cap reached")
        if report.get("cdn_error"):
            summary_parts.append("CDN lookup failed; local text checks retained")
        if report.get("cdn_lookup_skipped"):
            summary_parts.append("No DB identifier; text-only local comparison")
        if report.get("inventory_error"):
            summary_parts.append("Unity inventory could not be searched")
        inspection = report.get("inspection_summary")
        if isinstance(inspection, dict):
            summary_parts.append(
                "Inspection: "
                f"{inspection.get('downloaded', 0)} downloaded / "
                f"{inspection.get('skipped', 0)} skipped / "
                f"{inspection.get('failed_downloads', 0)} failed; "
                f"{inspection.get('indexed_objects', 0)} Unity object(s) indexed"
            )
        ttk.Label(
            self.win,
            text=" · ".join(summary_parts),
            style="Section.TLabel",
            wraplength=1220,
        ).grid(row=0, column=0, sticky="ew", padx=12, pady=12)

        self.tree = ttk.Treeview(
            self.win,
            columns=(
                "evidence",
                "asset",
                "manifest",
                "text_count",
                "object_ids",
                "matched_by",
                "path",
            ),
            show="headings",
            selectmode="browse",
        )
        for key, label, width in (
            ("evidence", "Evidence", 200),
            ("asset", "CDN / Unity Bundle", 200),
            ("manifest", "Manifest", 160),
            ("text_count", "Exact Text Fields", 85),
            ("object_ids", "Object ID Hits", 85),
            ("matched_by", "CDN Matched By", 150),
            ("path", "Manifest-relative Path", 280),
        ):
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, minwidth=75, anchor="w")
        self.tree.grid(row=1, column=0, sticky="nsew", padx=(12, 0), pady=(0, 6))
        y_scroll = ttk.Scrollbar(
            self.win, orient="vertical", command=self.tree.yview
        )
        y_scroll.grid(row=1, column=1, sticky="ns", padx=(0, 12), pady=(0, 6))
        self.tree.configure(yscrollcommand=y_scroll.set)

        for index, link in enumerate(self._links):
            queries = [
                f"{role}={query}"
                for query, role in zip(
                    link.get("matched_queries", []) or [],
                    link.get("match_roles", []) or [],
                )
            ]
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    link.get("evidence_label", link.get("evidence_level", "")),
                    link.get("asset_name", ""),
                    link.get("manifest_name", ""),
                    link.get("matched_text_count", 0),
                    link.get("matched_identifier_count", 0),
                    ", ".join(queries),
                    link.get("path", ""),
                ),
            )

        mono_font = ("Consolas", 9) if sys.platform == "win32" else ("Monospace", 9)
        self.detail_text = tk.Text(
            self.win,
            wrap="word",
            bg=colors["input_bg"],
            fg=colors["text"],
            insertbackground=colors["text"],
            relief="flat",
            font=mono_font,
            state="disabled",
        )
        self.detail_text.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 8))
        detail_scroll = ttk.Scrollbar(
            self.win, orient="vertical", command=self.detail_text.yview
        )
        detail_scroll.grid(row=2, column=1, sticky="ns", padx=(0, 12), pady=(0, 8))
        self.detail_text.configure(yscrollcommand=detail_scroll.set)

        footer = ttk.Frame(self.win, style="Card.TFrame", padding=8)
        footer.grid(row=3, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 12))
        footer.columnconfigure(0, weight=1)

        status_messages = [
            str(report.get("evidence_policy", "")),
            "Japanese text matches use exact equality. Object IDs are complete tokens in object_name/container only; their typed DB role is not semantic proof.",
        ]
        if report.get("cdn_error"):
            status_messages.append(
                "CDN manifest lookup error: " + str(report["cdn_error"])
            )
        if report.get("cdn_lookup_skipped"):
            status_messages.append(
                "No supported DB identifier was found; CDN filename lookup was skipped."
            )
        if report.get("inventory_error"):
            status_messages.append(
                "Unity inventory error: " + str(report["inventory_error"])
            )
        if isinstance(inspection, dict):
            status_messages.append(
                "Selected bundle inspection: "
                f"{inspection.get('downloaded', 0)} downloaded, "
                f"{inspection.get('skipped', 0)} skipped, "
                f"{inspection.get('failed_downloads', 0)} failed; "
                f"{inspection.get('indexed_bundles', 0)} bundle(s) and "
                f"{inspection.get('indexed_objects', 0)} object(s) indexed."
            )
            if inspection.get("inventory_failures"):
                status_messages.append(
                    f"{inspection['inventory_failures']} inventory indexing warning(s)."
                )
        self.status_var = tk.StringVar(
            master=self.win, value=" ".join(item for item in status_messages if item)
        )
        ttk.Label(
            footer,
            textvariable=self.status_var,
            style="Muted.TLabel",
            wraplength=720,
            justify="left",
        ).grid(row=0, column=0, sticky="w")

        self.inspect_button = ttk.Button(
            footer,
            text="Download & Inspect Selected Bundle",
            style="Primary.TButton",
            command=self._handle_inspect_click,
            state="disabled",
        )
        self.inspect_button.grid(row=0, column=1, sticky="e", padx=(8, 0))
        inspect_tip = lambda _event: (
            "Download only the selected identifier-only Unity AssetBundle, inspect its serialized objects "
            "with UnityPy, and refresh the DB ↔ Unity evidence report. Requires UnityPy; audio/video and "
            "bundles already matched by exact Japanese text are not eligible."
        )
        if bind_tooltip is not None:
            bind_tooltip(self.inspect_button, inspect_tip)
        else:
            HoverTooltip(self.inspect_button, inspect_tip, delay_ms=90)

        self.export_button = ttk.Button(
            footer,
            text="Export Evidence Report (JSON)",
            command=self.export_report,
        )
        self.export_button.grid(row=0, column=2, sticky="e", padx=(8, 0))

        self.tree.bind("<<TreeviewSelect>>", self._on_selection_changed)
        self.win.bind("<Escape>", lambda _event: self.close())

        if self._links:
            first = self.tree.get_children()[0]
            self.tree.selection_set(first)
            self.tree.focus(first)
            self._show_link_detail()
            self.update_inspect_button()
        else:
            note_parts = [
                "No cross-reference row was found.",
                f"DB Japanese source fields collected: {reference_count}.",
                f"CDN filename candidates: {candidate_count}.",
            ]
            if report.get("cdn_error"):
                note_parts.append(
                    "CDN manifest lookup failed: " + str(report["cdn_error"])
                )
            if report.get("inventory_error"):
                note_parts.append(
                    "Unity inventory search failed: " + str(report["inventory_error"])
                )
            if not inventory_available:
                note_parts.append(
                    "Build the local Unity text inventory with a content-aware bundle inspection first."
                )
            elif not reference_count:
                note_parts.append(
                    "The selected master.db row did not contain Japanese scalar text fields to compare."
                )
            else:
                note_parts.append(
                    "No exact source-text string was found in the active TruthVersion inventory."
                )
            self._set_detail("\n".join(note_parts))

    def _set_detail(self, value: str) -> None:
        self.detail_text.configure(state="normal")
        self.detail_text.delete("1.0", "end")
        self.detail_text.insert("1.0", value)
        self.detail_text.configure(state="disabled")

    def _show_link_detail(self) -> None:
        link = self.get_selected_link()
        if link is None:
            return
        self._set_detail(_format_cross_ref_detail(link, self._version))

    def _on_selection_changed(self, _event: Any = None) -> None:
        self._show_link_detail()
        self.update_inspect_button()

    def _handle_inspect_click(self) -> None:
        if self._on_inspect_bundle is None:
            return
        link = self.get_selected_link()
        if link is None:
            messagebox.showinfo(
                "Select a Bundle Candidate",
                "Select one identifier-only Unity AssetBundle candidate first.",
                parent=self.win,
            )
            return
        self._on_inspect_bundle(self, link)

    def get_selected_link(self) -> dict[str, Any] | None:
        """Return the selected evidence row dictionary, or ``None``."""
        selected_rows = self.tree.selection()
        if not selected_rows:
            return None
        try:
            index = int(selected_rows[0])
        except (TypeError, ValueError):
            return None
        return self._links[index] if 0 <= index < len(self._links) else None

    def set_status(self, text: str) -> None:
        """Update the dialog footer status line."""
        self.status_var.set(text)

    def set_inspect_enabled(self, enabled: bool) -> None:
        """Explicitly toggle the Download & Inspect button state."""
        self.inspect_button.configure(state="normal" if enabled else "disabled")

    def update_inspect_button(self) -> None:
        """Recompute inspection eligibility for the currently selected evidence row."""
        link = self.get_selected_link()
        eligible = (
            self._has_unitypy
            and self._can_inspect
            and self._on_inspect_bundle is not None
            and link is not None
            and str(link.get("evidence_level", "")) == "identifier_candidate"
            and str(link.get("kind", "")) == "asset_bundle"
            and bool(link.get("manifest_name"))
            and bool(link.get("asset_name"))
            and bool(link.get("path"))
        )
        self.set_inspect_enabled(eligible)
        if not self._has_unitypy:
            self.set_status(
                "UnityPy is unavailable; this application cannot inspect selected Unity bundles."
            )

    def export_report(self) -> None:
        """Atomically export the current cross-reference report payload to JSON."""
        target = filedialog.asksaveasfilename(
            parent=self.win,
            title="Export DB to Unity Cross-reference Report",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            initialfile="metadata_unity_cross_reference.json",
        )
        if not target:
            return
        output = Path(target)
        temporary = output.with_name(output.name + ".tmp")
        try:
            with temporary.open("w", encoding="utf-8") as stream:
                json.dump(self._report, stream, ensure_ascii=False, indent=2, default=str)
                stream.write("\n")
            os.replace(temporary, output)
        except Exception as exc:  # noqa: BLE001 - report any export failure to the user
            temporary.unlink(missing_ok=True)
            messagebox.showerror(
                "Cross-reference Export Failed", str(exc), parent=self.win
            )
            return
        messagebox.showinfo(
            "Cross-reference Exported",
            f"Saved {self._link_count} evidence row(s) to:\n{output}",
            parent=self.win,
        )

    def is_open(self) -> bool:
        """Return ``True`` while the underlying Toplevel window still exists."""
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        """Destroy the cross-reference dialog without dispatching any action."""
        self.win.destroy()


class MetadataAssetMatchesDialog:
    """Display supporting CDN asset matches and local indexed Unity object hits."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        entity_label: str,
        matches: Sequence[Any],
        indexed_objects: Sequence[Mapping[str, Any]] | None,
        format_bytes: Callable[[int], str],
        on_use_target: Callable[[int], bool],
        on_queue_selected: Callable[[tuple[int, ...]], bool],
        on_download_selected: Callable[[tuple[int, ...]], bool],
        on_install_tooltips: Callable[[tk.Misc], None] | None = None,
        on_copy_text: Callable[[str], None] | None = None,
        colors: Mapping[str, str] = COLORS,
    ) -> None:
        self._matches: tuple[Any, ...] = tuple(matches)
        self._indexed_objects: tuple[Mapping[str, Any], ...] | None = (
            None if indexed_objects is None else tuple(indexed_objects)
        )
        self._on_use_target = on_use_target
        self._on_queue_selected = on_queue_selected
        self._on_download_selected = on_download_selected
        self._on_copy_text = on_copy_text

        object_count = len(self._indexed_objects or ())
        if self._indexed_objects is None:
            object_tab_label = "Indexed Unity objects (not built)"
        else:
            object_tab_label = f"Indexed Unity objects ({object_count})"

        self.win = tk.Toplevel(parent)
        if on_install_tooltips is not None:
            self.win.after_idle(lambda window=self.win: on_install_tooltips(window))
        self.win.title(f"Resource References — {entity_label}")
        self.win.geometry("1220x680")
        self.win.minsize(900, 520)
        self.win.configure(bg=colors["bg"])
        self.win.columnconfigure(0, weight=1)
        self.win.rowconfigure(0, weight=1)

        self.tabs = ttk.Notebook(self.win)
        self.tabs.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        cdn_tab = ttk.Frame(self.tabs, style="Card.TFrame")
        object_tab = ttk.Frame(self.tabs, style="Card.TFrame")
        self.tabs.add(cdn_tab, text=f"CDN filename matches ({len(self._matches)})")
        self.tabs.add(object_tab, text=object_tab_label)

        # Tab 1: CDN manifest filename matches (exact downloadable manifest targets)
        cdn_tab.columnconfigure(0, weight=1)
        cdn_tab.rowconfigure(1, weight=1)
        ttk.Label(
            cdn_tab,
            text=(
                f"{len(self._matches)} CDN filename match(es) for the selected identifiers. "
                "These entries are verified against the active TruthVersion manifests."
                if self._matches
                else "No matching filename was found in the active CDN manifests."
            ),
            style="Section.TLabel",
            wraplength=1050,
        ).grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=12)

        self.tree = ttk.Treeview(
            cdn_tab,
            columns=("manifest", "asset", "matched_by", "path", "kind", "size"),
            show="headings",
            selectmode="extended",
        )
        for key, label, width in (
            ("manifest", "CDN Manifest", 160),
            ("asset", "Target File", 260),
            ("matched_by", "Matched By", 190),
            ("path", "Manifest-relative Path", 330),
            ("kind", "Type", 85),
            ("size", "Size", 90),
        ):
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, minwidth=70, anchor="w")
        scroll = ttk.Scrollbar(cdn_tab, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=1, column=0, sticky="nsew", padx=(12, 0), pady=(0, 8))
        scroll.grid(row=1, column=1, sticky="ns", padx=(0, 12), pady=(0, 8))
        for index, match in enumerate(self._matches):
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    match.manifest_name,
                    match.asset_name,
                    ", ".join(
                        f"{role}={query}"
                        for query, role in zip(match.matched_queries, match.match_roles)
                    ),
                    match.path,
                    match.kind,
                    format_bytes(match.size),
                ),
            )

        footer = ttk.Frame(cdn_tab, style="Card.TFrame", padding=8)
        footer.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 12))
        self.status_var = tk.StringVar(
            master=self.win,
            value=(
                "Double-click a match to queue that exact manifest path/hash for Download. "
                "Use the filename handoff only when a regex filter is needed."
                if self._matches
                else "There are no CDN targets to queue or download."
            ),
        )
        ttk.Label(
            footer, textvariable=self.status_var, style="Muted.TLabel", wraplength=1120
        ).pack(side="left")

        self.tree.bind("<<TreeviewSelect>>", self._on_candidate_select)
        self.tree.bind("<Double-1>", self._on_candidate_double_click)

        self.btn_download_selected: ttk.Button | None = None
        self.btn_queue_selected: ttk.Button | None = None
        self.btn_use_target: ttk.Button | None = None
        if self._matches:
            self.btn_download_selected = ttk.Button(
                footer,
                text="Download Selected CDN Files",
                style="Primary.TButton",
                command=self._handle_download_selected,
            )
            self.btn_download_selected.pack(side="right")
            self.btn_queue_selected = ttk.Button(
                footer,
                text="Add Selected to Download Queue",
                style="Primary.TButton",
                command=self._handle_queue_selected,
            )
            self.btn_queue_selected.pack(side="right", padx=(0, 8))
            self.btn_use_target = ttk.Button(
                footer,
                text="Use as Download Target",
                command=self._handle_use_selected_target,
            )
            self.btn_use_target.pack(side="right", padx=(0, 8))

        # Tab 2: Local indexed Unity object candidates (heuristic/name/path view)
        object_tab.columnconfigure(0, weight=1)
        object_tab.rowconfigure(1, weight=1)
        self.object_tree: ttk.Treeview | None = None
        self.object_status_var: tk.StringVar | None = None
        self.btn_copy_local_path: ttk.Button | None = None

        if self._indexed_objects is None:
            note = (
                "The local object inventory has not been generated. Run a content-aware "
                "preview/download using a profile other than All to inspect local bundles. "
                "This inventory is optional and is stored in the selected output folder."
            )
            ttk.Label(
                object_tab,
                text=note,
                style="Muted.TLabel",
                wraplength=1050,
                justify="left",
            ).grid(row=0, column=0, sticky="ew", padx=14, pady=16)
        elif not self._indexed_objects:
            ttk.Label(
                object_tab,
                text=(
                    "The local inventory exists, but no indexed object name, container path, "
                    "or bundle filename contained the selected identifiers."
                ),
                style="Muted.TLabel",
                wraplength=1050,
                justify="left",
            ).grid(row=0, column=0, sticky="ew", padx=14, pady=16)
        else:
            ttk.Label(
                object_tab,
                text=(
                    f"{len(self._indexed_objects)} local object candidate(s). These are literal "
                    "identifier/name/path matches only; they are not proof of a semantic "
                    "Master DB relationship. Inspect the bundle before treating a match as verified."
                ),
                style="Section.TLabel",
                wraplength=1050,
            ).grid(row=0, column=0, sticky="ew", padx=12, pady=12)

            self.object_tree = ttk.Treeview(
                object_tab,
                columns=(
                    "matched",
                    "object",
                    "type",
                    "script",
                    "japanese_fields",
                    "path_id",
                    "truth_version",
                    "bundle",
                    "manifest",
                    "cdn_path",
                    "container",
                    "local_path",
                ),
                show="headings",
                selectmode="browse",
            )
            object_columns = (
                ("matched", "Matched IDs", 125),
                ("object", "Unity Object Name", 190),
                ("type", "Unity Type", 115),
                ("script", "Script Class", 180),
                ("japanese_fields", "Japanese Fields", 95),
                ("path_id", "Path ID", 85),
                ("truth_version", "TruthVersion", 100),
                ("bundle", "Original Bundle Filename", 230),
                ("manifest", "Manifest", 190),
                ("cdn_path", "CDN-relative Path", 270),
                ("container", "Unity Container", 330),
                ("local_path", "Local Bundle Path", 330),
            )
            for key, label, width in object_columns:
                self.object_tree.heading(key, text=label)
                self.object_tree.column(key, width=width, minwidth=70, anchor="w")
            y_scroll = ttk.Scrollbar(
                object_tab, orient="vertical", command=self.object_tree.yview
            )
            x_scroll = ttk.Scrollbar(
                object_tab, orient="horizontal", command=self.object_tree.xview
            )
            self.object_tree.configure(
                yscrollcommand=y_scroll.set,
                xscrollcommand=x_scroll.set,
            )
            self.object_tree.grid(row=1, column=0, sticky="nsew", padx=(12, 0), pady=(0, 0))
            y_scroll.grid(row=1, column=1, sticky="ns", padx=(0, 12), pady=(0, 0))
            x_scroll.grid(row=2, column=0, sticky="ew", padx=(12, 0), pady=(0, 8))

            self.object_status_var = tk.StringVar(
                master=self.win,
                value="Select a candidate and copy its local bundle path for inspection.",
            )
            object_footer = ttk.Frame(object_tab, style="Card.TFrame", padding=8)
            object_footer.grid(
                row=3, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 12)
            )
            ttk.Label(
                object_footer,
                textvariable=self.object_status_var,
                style="Muted.TLabel",
            ).pack(side="left")
            self.btn_copy_local_path = ttk.Button(
                object_footer,
                text="Copy Local Bundle Path",
                command=self._copy_selected_local_path,
            )
            self.btn_copy_local_path.pack(side="right")

            for index, row in enumerate(self._indexed_objects):
                matched_queries = row.get("matched_queries", ())
                self.object_tree.insert(
                    "",
                    "end",
                    iid=str(index),
                    values=(
                        ", ".join(str(item) for item in matched_queries)
                        if isinstance(matched_queries, (list, tuple))
                        else str(matched_queries),
                        row.get("object_name") or "(name unavailable)",
                        row.get("object_type", ""),
                        ".".join(
                            item
                            for item in (
                                str(row.get("script_namespace", "") or ""),
                                str(row.get("script_name", "") or ""),
                            )
                            if item
                        ),
                        row.get("japanese_text_count", 0),
                        row.get("path_id", ""),
                        row.get("truth_version", ""),
                        row.get("original_name", ""),
                        row.get("manifest_name", ""),
                        row.get("raw_path", ""),
                        row.get("container", ""),
                        row.get("local_path", ""),
                    ),
                )

        self.win.bind("<Escape>", lambda _event: self.close())

    def _selected_match_indices(self) -> tuple[int, ...]:
        indices: list[int] = []
        for item in self.tree.selection():
            try:
                index = int(item)
            except (TypeError, ValueError):
                continue
            if 0 <= index < len(self._matches):
                indices.append(index)
        return tuple(indices)

    def _on_candidate_select(self, _event: Any = None) -> None:
        indices = self._selected_match_indices()
        if not indices:
            return
        match = self._matches[indices[0]]
        matched_by = (
            ", ".join(
                f"{role}={query}"
                for query, role in zip(match.matched_queries, match.match_roles)
            )
            or "unclassified identifier"
        )
        evidence = " ".join(dict.fromkeys(match.match_evidence))
        self.status_var.set(
            f"Matched by {matched_by}. {evidence} "
            "A filename match is a candidate, not proof of semantic ownership."
        )

    def _handle_use_selected_target(self) -> None:
        indices = self._selected_match_indices()
        if not indices:
            messagebox.showinfo(
                "Select a CDN Match",
                "Select one metadata-related CDN match first.",
                parent=self.win,
            )
            return
        if self._on_use_target(indices[0]):
            self.close()

    def _on_candidate_double_click(self, event: Any) -> str | None:
        row = self.tree.identify_row(event.y)
        if not row:
            return None
        try:
            index = int(row)
        except (TypeError, ValueError):
            return None
        if not 0 <= index < len(self._matches):
            return None
        if self._on_queue_selected((index,)):
            self.close()
        return "break"

    def _handle_queue_selected(self) -> None:
        indices = self._selected_match_indices()
        if not indices:
            messagebox.showinfo(
                "Select CDN Files",
                "Select one or more related CDN files first.",
                parent=self.win,
            )
            return
        if self._on_queue_selected(indices):
            self.close()

    def _handle_download_selected(self) -> None:
        indices = self._selected_match_indices()
        if not indices:
            messagebox.showinfo(
                "Select CDN Files",
                "Select at least one CDN file from the list.",
                parent=self.win,
            )
            return
        if self._on_download_selected(indices):
            self.close()

    def _copy_selected_local_path(self) -> None:
        if (
            self.object_tree is None
            or self._indexed_objects is None
            or self.object_status_var is None
        ):
            return
        selected_ids = self.object_tree.selection()
        if not selected_ids:
            messagebox.showinfo(
                "Select a Unity Object",
                "Select an indexed object first.",
                parent=self.win,
            )
            return
        row = self._indexed_objects[int(selected_ids[0])]
        local_path = str(row.get("local_path", "") or "")
        if not local_path:
            self.object_status_var.set(
                "No local path was recorded for this inventory row."
            )
            return
        if self._on_copy_text is not None:
            self._on_copy_text(local_path)
        else:
            self.win.clipboard_clear()
            self.win.clipboard_append(local_path)
        self.object_status_var.set("Copied local bundle path.")

    def set_status(self, text: str) -> None:
        """Update the CDN matches tab status line."""
        self.status_var.set(text)

    def close(self) -> None:
        """Destroy the asset matches dialog without dispatching any action."""
        self.win.destroy()
