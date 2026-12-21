"""F1 Quick Guide content and dialog-scoped scrolling."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Any

from .palette import COLORS

QUICK_GUIDE_SECTIONS: tuple[tuple[str, str], ...] = (
    (
        "Find One Character or Event (Explorer Tab)",
        ("1. Open the Explorer tab or click Browse in Explorer… on Download to hunt a specific character (UB / Bond Story / CG / Unit / Spine / Voice) or event without writing RegEx.\n"
        "2. Type a character name, nickname, Romaji/Kana, costume prefix (e.g. s.kyouka or 6* kyouka), or event title/ID in the search box.\n"
        "3. Click What chips (All, UB / Char, Bond Story, CG / Still, Unit / Icon, Spine, Voice, Event) and Variant chips to narrow matches.\n"
        "4. Check the files or folders you want, inspect exact counts and byte sizes, and click Send to Download.\n"
        "5. Review the From Explorer Download Queue. Use Preview Queue, then Download Queue (N), or Return to Explorer to add more. Clear Queue removes the selection only.\n"
        "6. Click Alias Inspector or Edit Aliases... in the search status banner to review Candidate DB/Event links or add custom nicknames."),
    ),
    (
        "What's New After a Game Patch (Delta Update)",
        ("1. Select `Delta Update — New / Changed Content` at the top of Quick Target Presets in the Download tab.\n"
        "2. Optionally check Include A/V (.awb / .usm), then configure Filter by Bundle Content and Download Options.\n"
        "3. Click Run Delta Update to compare live CDN manifests and Master DB snapshots against saved baselines.\n"
        "4. Review the paginated target breakdown, adjust checkmarks, and confirm.\n"
        "Unselected, failed, or content-filtered bundles stay queued in .kyouka_delta_state.json for later runs."),
    ),
    (
        "Master Data (CDB) & Master DB Search",
        ("• Raw CDN Master Data: select `Master Data (CDB) — Raw CDN acquisition` to preview and download locked raw .cdb/.sig files, or run read-only 0003.cdb SQLite decode and non-Story text export (0004.cdb and .sig remain opaque raw files).\n"
        "• Master DB search & exports: use the Metadata tab to search master.db or derived 0003.cdb tables, inspect Candidate DB-to-CDN links, and export translation files via Export..."),
    ),
    (
        "Bulk Translation & UI Assets (Download Presets)",
        ("Double-click any ordinary built-in preset to verify matches against the active TruthVersion and populate filters (never auto-downloads), then click Preview Targets and Start Download:\n"
        "• Story dialogue scripts: `Story Dialogue Scripts (storydata -> .json)` (~76.9 MiB scripts only; enable Storydata (.json)).\n"
        "• Anime & cutscene subtitles: `Movie Subtitles (storydata_movie_)` (~1.17 MiB; enable Storydata (.json) or TextAssets (.txt) to export .subtitle.json).\n"
        "• UI & system constant text: `UI & System Text (consttext)` (~0.19 MiB; pair with Text only content profile and TextAssets (.txt)).\n"
        "• Bond & gacha dialogue: `Bond Dialogue (lipsync_love_)` (~1.5 MiB; swap love for gacha in AssetBundle Filter for gacha lines; enable TextAssets (.txt) to export .lipsync.json).\n"
        "• NGUI UI texture atlases: `NGUI UI Texture Atlases (atlasngui)` (~138.4 MiB; enable Images to export sprites + .atlas.json)."),
    ),
    (
        "Bulk CG Illustrations, Backgrounds & Spine Rigs",
        ("• Static story & bond CGs: `Story & Bond CG Illustrations (storydata_still_*)` (~714.7 MiB static CGs only, excluding Spine stills; enable Images (.png/.webp) or use Explorer for one character).\n"
        "• Visual novel & menu backgrounds: `Visual Novel Backgrounds (bg_bg_*)` (~1,372.2 MiB backgrounds only; enable Images (.png/.webp)).\n"
        "• 2D chibi skeletal rigs: `Spine2D Chibi Rigs (spine)` (~856.4 MiB; assemble .skel rigs in the Spine tab, or pick one character in Explorer).\n"
        "• Other art & Guildhouse families: browse Explorer's CG / Still or Story Scripts folders for storydata_spine_* (or AssetBundle Filter ^storydata_spine_ on ^storydata2_assetmanifest$), Backgrounds (bg) or character search for bg_still_unit_* (or ^bg_still_unit_ on ^bg2_assetmanifest$), and Guildhouse / Room (room) for room assets (or Manifest Filter ^room2_assetmanifest$)."),
    ),
    (
        "Bulk Audio & Video Cutscenes (v/ b/ s/ m/)",
        ("• Character voices: `Character Voice Audio (v/ - vo_*)` (~30.2 GiB total — narrow File Filter, e.g. ^vo_cmn_ or ^vo_.*1036, or use Explorer for one character).\n"
        "• Background music: `Background Music / BGM (b/ - bgm_*)` (~4.0 GiB).\n"
        "• Sound effects: `Sound Effects / SE (s/ - se_*)` (~1.5 GiB; excludes ambient loops).\n"
        "  Enable Audio (.wav) and configure Audio Codec via Settings -> Auto-Detect to convert downloaded .awb files.\n"
        "• Union Burst cut-ins: `Union Burst Cut-Ins (m/ - cutin_*)` (~993.5 MiB; for per-character 3*/6* character_* animations, use Explorer's UB / Char chip).\n"
        "• Story cutscene videos: `Story Cutscene Videos (m/ - story_*)` (~63.7 GiB total — preview, filter, or pick episodes in Explorer; subtitles live in Movie Subtitles).\n"
        "  Enable Video (.mp4) and configure Video Codec via Settings -> Auto-Detect to convert downloaded .usm files."),
    ),
    (
        "Custom Filters, Saved Recipes & Glossary Search Aliases",
        ("• Expand Advanced Filters to edit CDN Path, RegEx or literal filters and Exclude keywords. Check the badge and File Filter scope before previewing.\n"
        "• Custom RegEx or literal filters: double-click `All CDN Targets (* — clear filters)` to clear every filter and include all CDN roots, or save your active filters and conversion flags as a reusable recipe in user_presets.json.\n"
        "• Glossary -> Search Aliases: inspect Official Codenames, Built-in Aliases & Intents, User Aliases, and Event Registry / DB entries with Candidate provenance.\n"
        "• Edit user_aliases.json via Options -> Edit User Aliases (user_aliases.json)... and apply changes live with Options -> Reload Aliases."),
    ),
    (
        "Other Workspaces, Settings & Shortcuts",
        ("• Manifests inspects raw CDN manifest indices and sends individual exact targets to Download; Preview lists exact matched files and byte sizes.\n"
        "• Converter converts local .unity3d, .awb, and .usm files already on disk; Spine assembles .cysp/.skel rigs.\n"
        "• Failed lists retryable download/conversion errors without discarding valid raw files.\n"
        "• Glossary decodes Unit IDs, Story IDs, and asset paths (ID Decoder) alongside the Search Aliases sub-tab.\n"
        "• Settings configures output paths, Audio/Video Codec Auto-Detect, workers, timeouts, tray behavior, and Master DB source.\n"
        "Hover any control for a tooltip, or press F1 anytime to reopen this Quick Guide."),
    ),
)


def show_quick_guide(
    parent: tk.Misc,
    *,
    install_tooltips: Callable[[tk.Misc], None],
) -> None:
    """Open a scrollable guide and install the app's tooltips once the widgets exist."""
    win = tk.Toplevel(parent)
    win.after_idle(install_tooltips, win)
    win.title("Kyouka Asset Explorer Beta — Quick Guide")
    win.geometry("740x620")
    win.minsize(560, 440)
    win.configure(bg=COLORS["bg"])
    win.transient(parent)

    outer = ttk.Frame(win, style="Card.TFrame", padding=18)
    outer.pack(fill="both", expand=True, padx=12, pady=12)
    outer.columnconfigure(0, weight=1)
    outer.rowconfigure(1, weight=1)

    header = ttk.Frame(outer, style="Card.TFrame")
    header.grid(row=0, column=0, sticky="ew")
    ttk.Label(header, text="Quick Guide", style="Title.TLabel").pack(anchor="w")
    ttk.Label(
        header,
        text="A practical overview of the main tools and their workflows.",
        style="Muted.TLabel",
    ).pack(anchor="w", pady=(4, 0))

    content_frame = tk.Frame(outer, bg=COLORS["surface"], highlightthickness=0, bd=0)
    content_frame.grid(row=1, column=0, sticky="nsew", pady=(14, 12))
    content_frame.columnconfigure(0, weight=1)
    content_frame.rowconfigure(0, weight=1)

    canvas = tk.Canvas(
        content_frame,
        bg=COLORS["surface"],
        highlightthickness=0,
        bd=0,
        relief="flat",
    )
    scrollbar = ttk.Scrollbar(content_frame, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.grid(row=0, column=0, sticky="nsew")
    scrollbar.grid(row=0, column=1, sticky="ns")

    inner = tk.Frame(canvas, bg=COLORS["surface"], padx=14, pady=12)
    inner_id = canvas.create_window((0, 0), window=inner, anchor="nw")
    descriptions: list[tk.Label] = []

    for heading, description in QUICK_GUIDE_SECTIONS:
        title_label = tk.Label(
            inner,
            text=heading,
            anchor="w",
            justify="left",
            font=("Segoe UI", 10, "bold"),
            fg=COLORS["text"],
            bg=COLORS["surface"],
            bd=0,
            highlightthickness=0,
            padx=0,
            pady=5,
        )
        title_label.pack(fill="x", anchor="w")
        body_label = tk.Label(
            inner,
            text=description,
            anchor="w",
            justify="left",
            font=("Segoe UI", 10),
            fg=COLORS["text"],
            bg=COLORS["surface"],
            bd=0,
            highlightthickness=0,
            padx=0,
            pady=0,
        )
        body_label.pack(fill="x", anchor="w", pady=(0, 8))
        descriptions.append(body_label)

    def _update_scroll_region(_event: Any = None) -> None:
        try:
            bbox = canvas.bbox("all")
            if bbox is not None:
                canvas.configure(scrollregion=bbox)
        except tk.TclError:
            pass

    def _resize_content(event: tk.Event) -> None:
        canvas.itemconfigure(inner_id, width=event.width)
        wrap = max(300, event.width - 30)
        for label in descriptions:
            label.configure(wraplength=wrap)
        _update_scroll_region()

    def _on_mousewheel(event: Any) -> str | None:
        delta = getattr(event, "delta", 0)
        if delta:
            step = int(-delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
            canvas.yview_scroll(step, "units")
            return "break"
        return None

    def _on_scroll_up(_event: Any) -> str:
        canvas.yview_scroll(-1, "units")
        return "break"

    def _on_scroll_down(_event: Any) -> str:
        canvas.yview_scroll(1, "units")
        return "break"

    canvas.bind("<Configure>", _resize_content)
    inner.bind("<Configure>", _update_scroll_region)

    footer = ttk.Frame(outer, style="Card.TFrame")
    footer.grid(row=2, column=0, sticky="e")
    ttk.Button(footer, text="Close", command=win.destroy).pack(side="right")

    guide_bindtag = f"kyouka_quick_guide_{id(win)}"
    if hasattr(win, "bind_class"):
        win.bind_class(guide_bindtag, "<MouseWheel>", _on_mousewheel, add="+")
        win.bind_class(guide_bindtag, "<Button-4>", _on_scroll_up, add="+")
        win.bind_class(guide_bindtag, "<Button-5>", _on_scroll_down, add="+")

        def _attach_guide_bindtag(root_widget: Any) -> None:
            stack = [root_widget]
            while stack:
                item = stack.pop()
                if hasattr(item, "winfo_children"):
                    try:
                        stack.extend(item.winfo_children())
                    except tk.TclError:
                        pass
                if hasattr(item, "bindtags"):
                    try:
                        current_tags = tuple(item.bindtags())
                        if guide_bindtag not in current_tags:
                            item.bindtags((guide_bindtag, *current_tags))
                    except tk.TclError:
                        pass

        _attach_guide_bindtag(win)

        def _cleanup_guide_bindtag(event: Any = None) -> None:
            if event is not None and getattr(event, "widget", win) is not win:
                return
            if hasattr(win, "unbind_class"):
                for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                    try:
                        win.unbind_class(guide_bindtag, sequence)
                    except tk.TclError:
                        pass

        win.bind("<Destroy>", _cleanup_guide_bindtag, add="+")
    else:
        canvas.bind("<MouseWheel>", _on_mousewheel)
        canvas.bind("<Button-4>", _on_scroll_up)
        canvas.bind("<Button-5>", _on_scroll_down)

    win.bind("<Escape>", lambda _event: win.destroy())
    win.update_idletasks()
    _update_scroll_region()
    win.after_idle(_update_scroll_region)
    width, height = win.winfo_width(), win.winfo_height()
    x = max(0, parent.winfo_rootx() + (parent.winfo_width() - width) // 2)
    y = max(0, parent.winfo_rooty() + (parent.winfo_height() - height) // 2)
    win.geometry(f"+{x}+{y}")
