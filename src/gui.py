#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
src/gui.py
==========
Modern desktop GUI ("PAE Studio") for Princess Connect! Re:Dive Asset Extractor.
Built on Python's built-in Tkinter/ttk so it works out-of-the-box without heavy
extra GUI dependencies, while remaining non-blocking via background worker threads.
"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable

from . import version_finder
from .cli import PRESETS, _format_bytes
from .config import (
    Config,
    DownloadMode,
    HAS_UNITYPY,
    RuntimeSettings,
    SETTINGS_PATH,
)
from .dataminer import (
    DatamineCallbacks,
    DataminePreview,
    Dataminer,
    DatamineSummary,
)
from .files.file_container import compile_filter
from .glossary import (
    ASSET_GLOSSARY,
    decode_unit_id,
    explain_asset_name,
    explain_manifest_name,
    search_glossary,
)

# Modern Dark Slate & Indigo color palette
COLORS = {
    "bg": "#0f172a",
    "surface": "#1e293b",
    "surface_alt": "#263449",
    "input_bg": "#0b1220",
    "border": "#334155",
    "text": "#f8fafc",
    "muted": "#94a3b8",
    "accent": "#6366f1",
    "accent_hover": "#4f46e5",
    "success": "#10b981",
    "warn": "#f59e0b",
    "danger": "#ef4444",
    "danger_hover": "#dc2626",
    "skip": "#64748b",
}


def _open_folder_in_os(folder: Path) -> None:
    target = folder.resolve()
    target.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(str(target))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target)])


class PAEStudioApp:
    """Main Tkinter desktop application for Princess Connect Asset Extractor."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("PAE Studio — Princess Connect! Re:Dive Asset Extractor")
        self.root.geometry("1180x820")
        self.root.minsize(980, 680)
        self.root.configure(bg=COLORS["bg"])

        self.settings: RuntimeSettings = RuntimeSettings.load()
        self._dm: Dataminer | None = None
        self._dm_lock = threading.Lock()
        self._ui_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._cancel_event = threading.Event()
        self._worker_thread: threading.Thread | None = None
        self._busy: bool = False
        self._last_preview: DataminePreview | None = None
        self._last_preview_key: tuple[str, str, str, bool] | None = None
        self._loaded_manifests: list[Any] = []
        self._local_paths: list[Path] = []

        self._setup_style()
        self._build_layout()
        self._sync_settings_to_widgets()
        self._refresh_tool_badges()
        self._refresh_failed_table()
        self._populate_glossary_table("")

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(60, self._drain_queue)

        # Show cached version immediately & detect latest in background without freezing UI
        cached = self.settings.version or version_finder.get_cached_version(Config.host)
        if cached:
            self.version_var.set(str(cached))
        else:
            self.version_var.set("Mendeteksi...")
        if self.settings.version is None:
            self._start_version_detection(silent_if_cached=True)

        if not HAS_UNITYPY:
            self._append_log(
                "warn",
                "UnityPy belum terpasang! Download mentah tetap berjalan, tetapi konversi .unity3d memerlukan: python -m pip install -r requirements.txt",
            )
        else:
            self._append_log(
                "info",
                "PAE Studio siap digunakan. Pilih preset di tab Download atau jelajahi Manifest CDN.",
            )

    # ------------------------------------------------------------------
    # Styling
    # ------------------------------------------------------------------
    def _setup_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        base_font = ("Segoe UI", 10) if sys.platform == "win32" else ("Helvetica", 10)
        bold_font = (base_font[0], 10, "bold")
        title_font = (base_font[0], 13, "bold")

        style.configure(".", background=COLORS["bg"], foreground=COLORS["text"], font=base_font)
        style.configure("TFrame", background=COLORS["bg"])
        style.configure("Card.TFrame", background=COLORS["surface"], relief="flat")
        style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text"])
        style.configure("Card.TLabel", background=COLORS["surface"], foreground=COLORS["text"])
        style.configure("Muted.TLabel", background=COLORS["surface"], foreground=COLORS["muted"])
        style.configure("MutedBg.TLabel", background=COLORS["bg"], foreground=COLORS["muted"])
        style.configure("Title.TLabel", background=COLORS["surface"], foreground=COLORS["text"], font=title_font)
        style.configure("Section.TLabel", background=COLORS["surface"], foreground=COLORS["text"], font=bold_font)

        style.configure("TLabelframe", background=COLORS["surface"], foreground=COLORS["text"], bordercolor=COLORS["border"])
        style.configure("TLabelframe.Label", background=COLORS["surface"], foreground=COLORS["text"], font=bold_font)

        style.configure(
            "TNotebook",
            background=COLORS["bg"],
            borderwidth=0,
            tabmargins=(6, 4, 6, 0),
        )
        style.configure(
            "TNotebook.Tab",
            background=COLORS["surface"],
            foreground=COLORS["muted"],
            padding=(14, 7),
            font=bold_font,
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", COLORS["accent"]), ("active", COLORS["surface_alt"])],
            foreground=[("selected", "#ffffff"), ("active", COLORS["text"])],
        )

        style.configure(
            "TButton",
            background=COLORS["surface_alt"],
            foreground=COLORS["text"],
            padding=(12, 6),
            borderwidth=0,
            font=bold_font,
        )
        style.map(
            "TButton",
            background=[("active", COLORS["border"]), ("disabled", "#172033")],
            foreground=[("disabled", "#475569")],
        )

        style.configure(
            "Primary.TButton",
            background=COLORS["accent"],
            foreground="#ffffff",
            padding=(14, 7),
            borderwidth=0,
            font=bold_font,
        )
        style.map(
            "Primary.TButton",
            background=[("active", COLORS["accent_hover"]), ("disabled", "#312e81")],
            foreground=[("disabled", "#94a3b8")],
        )

        style.configure(
            "Danger.TButton",
            background=COLORS["danger"],
            foreground="#ffffff",
            padding=(12, 7),
            borderwidth=0,
            font=bold_font,
        )
        style.map(
            "Danger.TButton",
            background=[("active", COLORS["danger_hover"]), ("disabled", "#451a1a")],
            foreground=[("disabled", "#94a3b8")],
        )

        style.configure(
            "TCheckbutton",
            background=COLORS["surface"],
            foreground=COLORS["text"],
        )
        style.map(
            "TCheckbutton",
            background=[("active", COLORS["surface"])],
            foreground=[("disabled", COLORS["muted"])],
        )

        style.configure(
            "TEntry",
            fieldbackground=COLORS["input_bg"],
            foreground=COLORS["text"],
            insertcolor=COLORS["text"],
            bordercolor=COLORS["border"],
            padding=5,
        )
        style.configure(
            "TCombobox",
            fieldbackground=COLORS["input_bg"],
            background=COLORS["surface_alt"],
            foreground=COLORS["text"],
            arrowcolor=COLORS["text"],
            bordercolor=COLORS["border"],
            padding=4,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", COLORS["input_bg"])],
            foreground=[("readonly", COLORS["text"])],
        )
        style.configure(
            "TSpinbox",
            fieldbackground=COLORS["input_bg"],
            foreground=COLORS["text"],
            arrowcolor=COLORS["text"],
            bordercolor=COLORS["border"],
            padding=4,
        )

        style.configure(
            "Treeview",
            background=COLORS["input_bg"],
            foreground=COLORS["text"],
            fieldbackground=COLORS["input_bg"],
            bordercolor=COLORS["border"],
            rowheight=26,
        )
        style.configure(
            "Treeview.Heading",
            background=COLORS["surface_alt"],
            foreground=COLORS["text"],
            font=bold_font,
            relief="flat",
        )
        style.map(
            "Treeview",
            background=[("selected", COLORS["accent"])],
            foreground=[("selected", "#ffffff")],
        )

        style.configure(
            "Horizontal.TProgressbar",
            troughcolor=COLORS["input_bg"],
            background=COLORS["accent"],
            bordercolor=COLORS["border"],
            thickness=14,
        )

    # ------------------------------------------------------------------
    # Top-level Layout
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        # Header Bar
        header = ttk.Frame(self.root, style="Card.TFrame", padding=(14, 10))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)

        title_box = ttk.Frame(header, style="Card.TFrame")
        title_box.grid(row=0, column=0, sticky="w")
        ttk.Label(
            title_box,
            text="PAE Studio — Priconne Asset Extractor",
            style="Title.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            title_box,
            text="Datamine, Browser Manifest CDN, Glosarium Cygames & Konverter Offline",
            style="Muted.TLabel",
        ).pack(anchor="w")

        # Tool status badges + version controls
        right_box = ttk.Frame(header, style="Card.TFrame")
        right_box.grid(row=0, column=2, sticky="e")

        badge_row = ttk.Frame(right_box, style="Card.TFrame")
        badge_row.pack(anchor="e")
        self.badge_unity = tk.Label(
            badge_row, text="UnityPy", padx=8, pady=2, font=("Segoe UI", 8, "bold")
        )
        self.badge_unity.pack(side="left", padx=3)
        self.badge_vgm = tk.Label(
            badge_row, text="vgmstream", padx=8, pady=2, font=("Segoe UI", 8, "bold")
        )
        self.badge_vgm.pack(side="left", padx=3)
        self.badge_usm = tk.Label(
            badge_row, text="UsmToolkit", padx=8, pady=2, font=("Segoe UI", 8, "bold")
        )
        self.badge_usm.pack(side="left", padx=3)

        ver_row = ttk.Frame(right_box, style="Card.TFrame")
        ver_row.pack(anchor="e", pady=(6, 0))
        ttk.Label(ver_row, text="TruthVersion:", style="Muted.TLabel").pack(side="left", padx=(0, 4))
        self.version_var = tk.StringVar(value="-")
        ttk.Label(
            ver_row,
            textvariable=self.version_var,
            style="Section.TLabel",
        ).pack(side="left", padx=(0, 8))
        self.btn_detect_ver = ttk.Button(
            ver_row,
            text="Deteksi Versi",
            command=lambda: self._start_version_detection(silent_if_cached=False),
        )
        self.btn_detect_ver.pack(side="left", padx=3)
        ttk.Button(
            ver_row,
            text="Buka Folder Output",
            command=self._open_output_folder,
        ).pack(side="left", padx=3)

        # Main Vertical Split: Notebook (top) + Activity/Log Dock (bottom)
        paned = ttk.Panedwindow(self.root, orient="vertical")
        paned.grid(row=1, column=0, sticky="nsew", padx=10, pady=(8, 10))

        self.notebook = ttk.Notebook(paned)
        paned.add(self.notebook, weight=4)

        self._build_tab_download()
        self._build_tab_manifests()
        self._build_tab_local_converter()
        self._build_tab_glossary()
        self._build_tab_retry()
        self._build_tab_spine()
        self._build_tab_settings()

        # Bottom Activity & Log Dock
        dock = ttk.Frame(paned, style="Card.TFrame", padding=10)
        paned.add(dock, weight=2)
        dock.columnconfigure(0, weight=1)
        dock.rowconfigure(2, weight=1)

        prog_top = ttk.Frame(dock, style="Card.TFrame")
        prog_top.grid(row=0, column=0, sticky="ew")
        prog_top.columnconfigure(0, weight=1)

        self.stage_var = tk.StringVar(value="Siap.")
        ttk.Label(prog_top, textvariable=self.stage_var, style="Section.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        self.stats_var = tk.StringVar(value="DL: 0  |  SKIP: 0  |  FAIL: 0  |  CONV: 0")
        ttk.Label(prog_top, textvariable=self.stats_var, style="Muted.TLabel").grid(
            row=0, column=1, sticky="e", padx=(10, 0)
        )

        prog_row = ttk.Frame(dock, style="Card.TFrame")
        prog_row.grid(row=1, column=0, sticky="ew", pady=(6, 6))
        prog_row.columnconfigure(0, weight=1)

        self.progress_bar = ttk.Progressbar(
            prog_row, mode="determinate", maximum=100
        )
        self.progress_bar.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.progress_pct_var = tk.StringVar(value="0%")
        ttk.Label(
            prog_row, textvariable=self.progress_pct_var, style="Card.TLabel", width=12, anchor="e"
        ).grid(row=0, column=1, padx=(0, 8))

        self.btn_cancel = ttk.Button(
            prog_row,
            text="Berhenti / Cancel",
            style="Danger.TButton",
            command=self._request_cancel,
            state="disabled",
        )
        self.btn_cancel.grid(row=0, column=2)

        # Log viewer
        log_frame = ttk.Frame(dock, style="Card.TFrame")
        log_frame.grid(row=2, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        mono_font = ("Consolas", 9) if sys.platform == "win32" else ("Monospace", 9)
        self.log_text = tk.Text(
            log_frame,
            height=8,
            bg=COLORS["input_bg"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            relief="flat",
            wrap="word",
            font=mono_font,
            state="disabled",
        )
        log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        log_scroll.grid(row=0, column=1, sticky="ns")

        self.log_text.tag_configure("info", foreground="#e2e8f0")
        self.log_text.tag_configure("success", foreground="#34d399")
        self.log_text.tag_configure("skip", foreground="#94a3b8")
        self.log_text.tag_configure("warn", foreground="#fbbf24")
        self.log_text.tag_configure("error", foreground="#f87171")

        log_btns = ttk.Frame(dock, style="Card.TFrame")
        log_btns.grid(row=3, column=0, sticky="e", pady=(6, 0))
        ttk.Button(log_btns, text="Bersihkan Log", command=self._clear_log).pack(side="left", padx=4)
        ttk.Button(log_btns, text="Simpan Log...", command=self._save_log).pack(side="left")

    # ------------------------------------------------------------------
    # Tab 1: Quick Download & Presets
    # ------------------------------------------------------------------
    def _build_tab_download(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="  Download & Preset  ")
        tab.columnconfigure(0, weight=5)
        tab.columnconfigure(1, weight=6)
        tab.rowconfigure(0, weight=1)

        # Left Card: Preset List
        left = ttk.LabelFrame(tab, text="1. Pilih Preset Cepat (berbasis Glosarium CDN)", padding=8)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)

        self.preset_tree = ttk.Treeview(
            left,
            columns=("cdn", "label"),
            show="headings",
            selectmode="browse",
        )
        self.preset_tree.heading("cdn", text="CDN")
        self.preset_tree.heading("label", text="Kategori Target")
        self.preset_tree.column("cdn", width=48, anchor="center", stretch=False)
        self.preset_tree.column("label", width=320, anchor="w")

        p_scroll = ttk.Scrollbar(left, orient="vertical", command=self.preset_tree.yview)
        self.preset_tree.configure(yscrollcommand=p_scroll.set)
        self.preset_tree.grid(row=0, column=0, sticky="nsew")
        p_scroll.grid(row=0, column=1, sticky="ns")

        for idx, preset in enumerate(PRESETS):
            self.preset_tree.insert(
                "", "end", iid=str(idx), values=(preset["cdn"], preset["label"])
            )
        self.preset_tree.bind("<<TreeviewSelect>>", self._on_preset_selected)

        self.preset_desc_var = tk.StringVar(
            value="Klik salah satu preset di atas untuk mengisi filter secara otomatis."
        )
        ttk.Label(
            left,
            textvariable=self.preset_desc_var,
            style="Muted.TLabel",
            wraplength=360,
        ).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))

        # Right Card: Filter & Run Options
        right = ttk.Frame(tab)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(2, weight=1)

        filter_box = ttk.LabelFrame(right, text="2. Filter Target Download", padding=10)
        filter_box.grid(row=0, column=0, sticky="ew")
        filter_box.columnconfigure(1, weight=1)

        self.manifest_filter_var = tk.StringVar(value="story")
        self.bundle_filter_var = tk.StringVar(value="storydata")
        self.file_filter_var = tk.StringVar(value="")
        self.extra_filter_var = tk.StringVar(value="")
        self.literal_search_var = tk.BooleanVar(value=False)

        rows = [
            ("Manifest Filter:", self.manifest_filter_var, "Contoh: story, bg, hatsune, sound, movie"),
            ("AssetBundle Filter:", self.bundle_filter_var, "Contoh: storydata, still, 1001"),
            ("File Filter:", self.file_filter_var, "Contoh: vo_, bgm_, cysp (opsional)"),
            ("ID / Kata Tambahan:", self.extra_filter_var, "Opsional: ID karakter (1001) atau ID story"),
        ]
        for r_idx, (label, var, hint) in enumerate(rows):
            ttk.Label(filter_box, text=label, style="Card.TLabel").grid(
                row=r_idx, column=0, sticky="w", pady=3, padx=(0, 8)
            )
            entry = ttk.Entry(filter_box, textvariable=var)
            entry.grid(row=r_idx, column=1, sticky="ew", pady=3)
            ttk.Label(filter_box, text=hint, style="Muted.TLabel").grid(
                row=r_idx, column=2, sticky="w", padx=(8, 0)
            )
            var.trace_add("write", lambda *_: self._validate_filters_live())

        opt_row = ttk.Frame(filter_box, style="Card.TFrame")
        opt_row.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        ttk.Checkbutton(
            opt_row,
            text="Pencarian Biasa / Literal (tanpa Regex — cocok untuk pemula)",
            variable=self.literal_search_var,
            command=self._validate_filters_live,
        ).pack(side="left")
        self.filter_status_label = tk.Label(
            opt_row,
            text="Filter valid",
            bg=COLORS["surface"],
            fg=COLORS["success"],
            font=("Segoe UI", 9, "bold"),
        )
        self.filter_status_label.pack(side="right")

        # Quick Run Settings Box
        run_box = ttk.LabelFrame(right, text="3. Mode File & Konversi Cepat", padding=10)
        run_box.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        run_box.columnconfigure(1, weight=1)

        ttk.Label(run_box, text="Mode File Lama:", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        self.quick_mode_var = tk.StringVar(value=DownloadMode.SKIP.value)
        mode_combo = ttk.Combobox(
            run_box,
            textvariable=self.quick_mode_var,
            state="readonly",
            values=[
                "skip  — Lewati jika ukuran cocok (disarankan)",
                "skip_any  — Lewati semua file yg sudah ada",
                "redownload  — Paksa download ulang & timpa",
            ],
        )
        mode_combo.grid(row=0, column=1, sticky="ew")
        mode_combo.bind("<<ComboboxSelected>>", self._on_quick_mode_changed)
        self.quick_mode_combo = mode_combo

        self.quick_enable_conv_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            run_box,
            text="Aktifkan Konversi setelah Download selesai (matikan jika ingin file mentah saja)",
            variable=self.quick_enable_conv_var,
            command=self._on_quick_conv_toggled,
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 4))

        sub_conv = ttk.Frame(run_box, style="Card.TFrame")
        sub_conv.grid(row=2, column=0, columnspan=2, sticky="w", padx=(18, 0))
        self.quick_conv_img = tk.BooleanVar(value=True)
        self.quick_conv_story = tk.BooleanVar(value=True)
        self.quick_conv_text = tk.BooleanVar(value=True)
        self.quick_conv_audio = tk.BooleanVar(value=False)
        self.quick_conv_video = tk.BooleanVar(value=False)

        self._quick_conv_checks = [
            ttk.Checkbutton(sub_conv, text="Gambar (.png/.webp)", variable=self.quick_conv_img, command=self._push_quick_settings),
            ttk.Checkbutton(sub_conv, text="Storydata (.json)", variable=self.quick_conv_story, command=self._push_quick_settings),
            ttk.Checkbutton(sub_conv, text="Text / .cysp", variable=self.quick_conv_text, command=self._push_quick_settings),
            ttk.Checkbutton(sub_conv, text="Audio (.wav)", variable=self.quick_conv_audio, command=self._push_quick_settings),
            ttk.Checkbutton(sub_conv, text="Video (.mp4)", variable=self.quick_conv_video, command=self._push_quick_settings),
        ]
        for cb in self._quick_conv_checks:
            cb.pack(side="left", padx=(0, 10))

        # Action Buttons + Preview Summary Card
        act_box = ttk.LabelFrame(right, text="4. Preview & Eksekusi", padding=10)
        act_box.grid(row=2, column=0, sticky="nsew", pady=(8, 0))
        act_box.columnconfigure(0, weight=1)
        act_box.rowconfigure(1, weight=1)

        btn_row = ttk.Frame(act_box, style="Card.TFrame")
        btn_row.grid(row=0, column=0, sticky="ew")
        self.btn_preview = ttk.Button(
            btn_row,
            text="1. Preview Target (Cek Jumlah & Ukuran)",
            command=self._start_preview,
        )
        self.btn_preview.pack(side="left", padx=(0, 8))
        self.btn_download = ttk.Button(
            btn_row,
            text="2. Mulai Download",
            style="Primary.TButton",
            command=self._start_download,
        )
        self.btn_download.pack(side="left")

        self.preview_text = tk.Text(
            act_box,
            height=6,
            bg=COLORS["input_bg"],
            fg=COLORS["text"],
            relief="flat",
            wrap="word",
            state="disabled",
            font=("Consolas", 9) if sys.platform == "win32" else ("Monospace", 9),
        )
        self.preview_text.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        self._set_preview_text(
            "Klik 'Preview Target' terlebih dahulu untuk melihat jumlah file & total ukuran (MB/GB) sebelum mengunduh."
        )

        # Select first preset by default
        self.preset_tree.selection_set("0")
        self._on_preset_selected()

    # ------------------------------------------------------------------
    # Tab 2: Manifest Browser
    # ------------------------------------------------------------------
    def _build_tab_manifests(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="  Jelajah Manifest CDN  ")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)

        top = ttk.Frame(tab, style="Card.TFrame", padding=8)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        top.columnconfigure(3, weight=1)

        self.btn_load_manifests = ttk.Button(
            top,
            text="Muat Daftar Manifest",
            style="Primary.TButton",
            command=lambda: self._start_load_manifests(force_refresh=False),
        )
        self.btn_load_manifests.grid(row=0, column=0, padx=(0, 6))
        self.btn_refresh_manifests = ttk.Button(
            top,
            text="Refresh Paksa",
            command=lambda: self._start_load_manifests(force_refresh=True),
        )
        self.btn_refresh_manifests.grid(row=0, column=1, padx=(0, 12))

        ttk.Label(top, text="Cari:", style="Card.TLabel").grid(row=0, column=2, padx=(0, 6))
        self.manifest_search_var = tk.StringVar()
        self.manifest_search_var.trace_add("write", lambda *_: self._filter_manifest_tree())
        ttk.Entry(top, textvariable=self.manifest_search_var).grid(row=0, column=3, sticky="ew")

        self.manifest_count_var = tk.StringVar(value="Belum dimuat")
        ttk.Label(top, textvariable=self.manifest_count_var, style="Muted.TLabel").grid(
            row=0, column=4, padx=(10, 0)
        )

        # Manifest Table
        table_frame = ttk.Frame(tab)
        table_frame.grid(row=1, column=0, sticky="nsew")
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)

        self.manifest_tree = ttk.Treeview(
            table_frame,
            columns=("name", "size", "desc"),
            show="headings",
            selectmode="extended",
        )
        self.manifest_tree.heading("name", text="Nama Manifest CDN")
        self.manifest_tree.heading("size", text="Ukuran Manifest")
        self.manifest_tree.heading("desc", text="Penjelasan Kategori (Glosarium)")
        self.manifest_tree.column("name", width=260, anchor="w")
        self.manifest_tree.column("size", width=120, anchor="e", stretch=False)
        self.manifest_tree.column("desc", width=520, anchor="w")

        m_scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.manifest_tree.yview)
        self.manifest_tree.configure(yscrollcommand=m_scroll.set)
        self.manifest_tree.grid(row=0, column=0, sticky="nsew")
        m_scroll.grid(row=0, column=1, sticky="ns")

        bottom = ttk.Frame(tab, style="Card.TFrame", padding=8)
        bottom.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.btn_inspect_manifest = ttk.Button(
            bottom, text="Lihat Isi Manifest", command=self._inspect_selected_manifest
        )
        self.btn_inspect_manifest.pack(side="left", padx=(0, 8))
        ttk.Button(
            bottom,
            text="Kirim ke Tab Download (Edit Filter)",
            command=self._send_manifest_to_download_tab,
        ).pack(side="left", padx=(0, 8))
        self.btn_dl_selected_manifest = ttk.Button(
            bottom,
            text="Download Manifest Terpilih",
            style="Primary.TButton",
            command=self._download_selected_manifests,
        )
        self.btn_dl_selected_manifest.pack(side="left")

    # ------------------------------------------------------------------
    # Tab 3: Local Offline Converter
    # ------------------------------------------------------------------
    def _build_tab_local_converter(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="  Konverter Lokal (Offline)  ")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)

        info = ttk.LabelFrame(
            tab,
            text="Konversi File Mentah yang Sudah Ada di Disk (.unity3d, .awb, .usm) Tanpa Internet",
            padding=10,
        )
        info.grid(row=0, column=0, sticky="ew")
        btn_bar = ttk.Frame(info, style="Card.TFrame")
        btn_bar.pack(fill="x")

        ttk.Button(btn_bar, text="Tambah File...", command=self._add_local_files).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(btn_bar, text="Tambah Folder...", command=self._add_local_folder).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(btn_bar, text="Hapus Daftar", command=self._clear_local_files).pack(
            side="left"
        )

        # Selected files list
        list_frame = ttk.Frame(tab)
        list_frame.grid(row=1, column=0, sticky="nsew", pady=8)
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)

        self.local_listbox = tk.Listbox(
            list_frame,
            bg=COLORS["input_bg"],
            fg=COLORS["text"],
            selectbackground=COLORS["accent"],
            relief="flat",
        )
        l_scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.local_listbox.yview)
        self.local_listbox.configure(yscrollcommand=l_scroll.set)
        self.local_listbox.grid(row=0, column=0, sticky="nsew")
        l_scroll.grid(row=0, column=1, sticky="ns")

        # Options & Start
        opt = ttk.LabelFrame(tab, text="Opsi Konversi Lokal", padding=10)
        opt.grid(row=2, column=0, sticky="ew")
        opt.columnconfigure(1, weight=1)

        ttk.Label(opt, text="Filter Nama File (opsional):", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        self.local_filter_var = tk.StringVar()
        ttk.Entry(opt, textvariable=self.local_filter_var).grid(row=0, column=1, sticky="ew")

        self.local_overwrite_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            opt, text="Timpa hasil konversi yang sudah ada (Overwrite)", variable=self.local_overwrite_var
        ).grid(row=0, column=2, padx=(12, 0))

        chk_row = ttk.Frame(opt, style="Card.TFrame")
        chk_row.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 8))
        self.local_img_var = tk.BooleanVar(value=True)
        self.local_story_var = tk.BooleanVar(value=True)
        self.local_text_var = tk.BooleanVar(value=True)
        self.local_audio_var = tk.BooleanVar(value=True)
        self.local_video_var = tk.BooleanVar(value=False)
        for text, var in [
            ("Gambar (.png/.webp)", self.local_img_var),
            ("Storydata (.json)", self.local_story_var),
            ("Text / .cysp", self.local_text_var),
            ("Audio (.awb -> .wav)", self.local_audio_var),
            ("Video (.usm -> .mp4)", self.local_video_var),
        ]:
            ttk.Checkbutton(chk_row, text=text, variable=var).pack(side="left", padx=(0, 12))

        self.btn_run_local_convert = ttk.Button(
            opt,
            text="Mulai Konversi Offline",
            style="Primary.TButton",
            command=self._start_local_convert,
        )
        self.btn_run_local_convert.grid(row=2, column=0, sticky="w")

    # ------------------------------------------------------------------
    # Tab 4: Glossary & ID Decoder
    # ------------------------------------------------------------------
    def _build_tab_glossary(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="  Glosarium & Decoder ID  ")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)

        # Decoder Card
        dec = ttk.LabelFrame(
            tab,
            text="Decoder Instan: Path Aset / Codename / Story ID (7 digit) / Unit ID (6 digit)",
            padding=10,
        )
        dec.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        dec.columnconfigure(0, weight=1)

        in_row = ttk.Frame(dec, style="Card.TFrame")
        in_row.grid(row=0, column=0, sticky="ew")
        in_row.columnconfigure(0, weight=1)

        self.decode_input_var = tk.StringVar(value="a/storydata_storydata_5001001.unity3d")
        ent = ttk.Entry(in_row, textvariable=self.decode_input_var)
        ent.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ent.bind("<Return>", lambda _e: self._run_decoder())
        ttk.Button(in_row, text="Decode", style="Primary.TButton", command=self._run_decoder).grid(
            row=0, column=1
        )

        self.decode_output = tk.Text(
            dec,
            height=4,
            bg=COLORS["input_bg"],
            fg="#34d399",
            relief="flat",
            wrap="word",
            state="disabled",
            font=("Consolas", 9) if sys.platform == "win32" else ("Monospace", 9),
        )
        self.decode_output.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        self._run_decoder()

        # Glossary Table Card
        gloss = ttk.LabelFrame(tab, text="Kamus Folder CDN & Codename Developer Cygames", padding=10)
        gloss.grid(row=1, column=0, sticky="nsew")
        gloss.columnconfigure(0, weight=1)
        gloss.rowconfigure(1, weight=1)

        search_row = ttk.Frame(gloss, style="Card.TFrame")
        search_row.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        search_row.columnconfigure(1, weight=1)
        ttk.Label(search_row, text="Cari Istilah:", style="Card.TLabel").grid(row=0, column=0, padx=(0, 8))
        self.gloss_search_var = tk.StringVar()
        self.gloss_search_var.trace_add(
            "write", lambda *_: self._populate_glossary_table(self.gloss_search_var.get())
        )
        ttk.Entry(search_row, textvariable=self.gloss_search_var).grid(row=0, column=1, sticky="ew")

        t_frame = ttk.Frame(gloss)
        t_frame.grid(row=1, column=0, sticky="nsew")
        t_frame.columnconfigure(0, weight=1)
        t_frame.rowconfigure(0, weight=1)

        self.gloss_tree = ttk.Treeview(
            t_frame,
            columns=("scope", "code", "meaning", "notes"),
            show="headings",
        )
        self.gloss_tree.heading("scope", text="Cakupan")
        self.gloss_tree.heading("code", text="Kode / Prefix")
        self.gloss_tree.heading("meaning", text="Arti")
        self.gloss_tree.heading("notes", text="Catatan")
        self.gloss_tree.column("scope", width=100, anchor="center", stretch=False)
        self.gloss_tree.column("code", width=130, anchor="w", stretch=False)
        self.gloss_tree.column("meaning", width=250, anchor="w")
        self.gloss_tree.column("notes", width=440, anchor="w")

        g_scroll = ttk.Scrollbar(t_frame, orient="vertical", command=self.gloss_tree.yview)
        self.gloss_tree.configure(yscrollcommand=g_scroll.set)
        self.gloss_tree.grid(row=0, column=0, sticky="nsew")
        g_scroll.grid(row=0, column=1, sticky="ns")

    # ------------------------------------------------------------------
    # Tab 5: Retry Failed Downloads
    # ------------------------------------------------------------------
    def _build_tab_retry(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="  Retry File Gagal  ")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)

        top = ttk.Frame(tab, style="Card.TFrame", padding=8)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        self.btn_retry_all = ttk.Button(
            top,
            text="Retry Semua File Gagal",
            style="Primary.TButton",
            command=self._start_retry_failed,
        )
        self.btn_retry_all.pack(side="left", padx=(0, 8))
        ttk.Button(top, text="Muat Ulang Daftar", command=self._refresh_failed_table).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(top, text="Hapus Daftar Gagal", command=self._clear_failed_list).pack(
            side="left"
        )
        self.failed_count_var = tk.StringVar(value="0 file gagal")
        ttk.Label(top, textvariable=self.failed_count_var, style="Muted.TLabel").pack(side="right")

        t_frame = ttk.Frame(tab)
        t_frame.grid(row=1, column=0, sticky="nsew")
        t_frame.columnconfigure(0, weight=1)
        t_frame.rowconfigure(0, weight=1)

        self.failed_tree = ttk.Treeview(
            t_frame,
            columns=("name", "kind", "size", "error"),
            show="headings",
        )
        self.failed_tree.heading("name", text="Nama File")
        self.failed_tree.heading("kind", text="Tipe")
        self.failed_tree.heading("size", text="Ukuran")
        self.failed_tree.heading("error", text="Pesan Error Terakhir")
        self.failed_tree.column("name", width=260, anchor="w")
        self.failed_tree.column("kind", width=110, anchor="center", stretch=False)
        self.failed_tree.column("size", width=100, anchor="e", stretch=False)
        self.failed_tree.column("error", width=460, anchor="w")

        f_scroll = ttk.Scrollbar(t_frame, orient="vertical", command=self.failed_tree.yview)
        self.failed_tree.configure(yscrollcommand=f_scroll.set)
        self.failed_tree.grid(row=0, column=0, sticky="nsew")
        f_scroll.grid(row=0, column=1, sticky="ns")

    # ------------------------------------------------------------------
    # Tab 6: Spine .skel Builder
    # ------------------------------------------------------------------
    def _build_tab_spine(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="  Spine .skel Builder  ")
        tab.columnconfigure(0, weight=1)

        card = ttk.LabelFrame(
            tab,
            text="Perakit Animasi Spine2D (.cysp -> .skel) untuk Karakter SD",
            padding=14,
        )
        card.grid(row=0, column=0, sticky="ew")
        card.columnconfigure(1, weight=1)

        ttk.Label(card, text="6-Digit Unit ID:", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=4
        )
        self.spine_unit_var = tk.StringVar(value="100111")
        self.spine_unit_var.trace_add("write", lambda *_: self._update_spine_hint())
        ttk.Entry(card, textvariable=self.spine_unit_var, width=20).grid(
            row=0, column=1, sticky="w", pady=4
        )

        self.spine_hint_var = tk.StringVar()
        ttk.Label(card, textvariable=self.spine_hint_var, style="Muted.TLabel").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(2, 12)
        )
        self._update_spine_hint()

        steps = ttk.Frame(card, style="Card.TFrame")
        steps.grid(row=2, column=0, columnspan=2, sticky="w")

        self.btn_spine_deps = ttk.Button(
            steps,
            text="Langkah 1: Download Aset Spine Wajib (000000 + common + unit)",
            command=self._start_download_spine_deps,
        )
        self.btn_spine_deps.pack(side="left", padx=(0, 10))
        self.btn_spine_build = ttk.Button(
            steps,
            text="Langkah 2: Rakit File .skel",
            style="Primary.TButton",
            command=self._start_build_skel,
        )
        self.btn_spine_build.pack(side="left")

        ttk.Label(
            card,
            text=(
                "Catatan: master.db akan diunduh otomatis saat merakit .skel. "
                "Hasil akan disimpan ke a/spine/sdnormal/spine_<unit_id>/<unit_id>.skel."
            ),
            style="Muted.TLabel",
            wraplength=820,
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(12, 0))

    # ------------------------------------------------------------------
    # Tab 7: Settings (pae_config.json)
    # ------------------------------------------------------------------
    def _build_tab_settings(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="  Pengaturan  ")
        tab.columnconfigure(0, weight=1)
        tab.columnconfigure(1, weight=1)

        # Left: Paths & Stability
        left = ttk.LabelFrame(tab, text="Folder Output, Tool Eksternal & Stabilitas", padding=10)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.columnconfigure(1, weight=1)

        self.set_output_dir = tk.StringVar()
        self.set_vgm_path = tk.StringVar()
        self.set_usm_path = tk.StringVar()
        self.set_workers = tk.IntVar(value=4)
        self.set_conn_timeout = tk.IntVar(value=15)
        self.set_read_timeout = tk.IntVar(value=45)
        self.set_retries = tk.IntVar(value=4)
        self.set_conv_timeout = tk.IntVar(value=180)
        self.set_version = tk.StringVar(value="auto")

        ttk.Label(left, text="Folder Output:", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(left, textvariable=self.set_output_dir).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(left, text="Pilih...", command=self._browse_output_dir).grid(row=0, column=2)

        ttk.Label(left, text="vgmstream-cli:", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(left, textvariable=self.set_vgm_path).grid(row=1, column=1, sticky="ew", padx=6)
        ttk.Button(left, text="Pilih...", command=lambda: self._browse_exe(self.set_vgm_path, "vgmstream-cli")).grid(row=1, column=2)

        ttk.Label(left, text="UsmToolkit:", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Entry(left, textvariable=self.set_usm_path).grid(row=2, column=1, sticky="ew", padx=6)
        ttk.Button(left, text="Pilih...", command=lambda: self._browse_exe(self.set_usm_path, "UsmToolkit")).grid(row=2, column=2)

        spin_rows = [
            ("Thread Download Paralel (1-12):", self.set_workers, 1, 12),
            ("Connect Timeout (detik):", self.set_conn_timeout, 3, 120),
            ("Read Timeout (detik):", self.set_read_timeout, 5, 300),
            ("Maksimal Auto-Retry:", self.set_retries, 0, 10),
            ("Timeout Converter (detik):", self.set_conv_timeout, 15, 900),
        ]
        for idx, (label, var, lo, hi) in enumerate(spin_rows, start=3):
            ttk.Label(left, text=label, style="Card.TLabel").grid(row=idx, column=0, sticky="w", pady=4)
            ttk.Spinbox(left, from_=lo, to=hi, textvariable=var, width=10).grid(
                row=idx, column=1, sticky="w", padx=6
            )

        ttk.Label(left, text="TruthVersion ('auto' / angka):", style="Card.TLabel").grid(
            row=8, column=0, sticky="w", pady=4
        )
        ttk.Entry(left, textvariable=self.set_version, width=16).grid(row=8, column=1, sticky="w", padx=6)

        # Right: Default Conversion & Save
        right = ttk.LabelFrame(tab, text="Konversi Default & Format", padding=10)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(1, weight=1)

        self.set_mode = tk.StringVar(value=DownloadMode.SKIP.value)
        self.set_img_fmt = tk.StringVar(value=".png")
        self.set_enable_conv = tk.BooleanVar(value=False)
        self.set_conv_img = tk.BooleanVar(value=True)
        self.set_conv_story = tk.BooleanVar(value=True)
        self.set_conv_text = tk.BooleanVar(value=True)
        self.set_conv_audio = tk.BooleanVar(value=False)
        self.set_conv_video = tk.BooleanVar(value=False)

        ttk.Label(right, text="Mode File Lama:", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Combobox(
            right,
            textvariable=self.set_mode,
            state="readonly",
            values=[m.value for m in DownloadMode],
            width=16,
        ).grid(row=0, column=1, sticky="w", padx=6)

        ttk.Label(right, text="Format Gambar:", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Combobox(
            right,
            textvariable=self.set_img_fmt,
            state="readonly",
            values=[".png", ".webp", ".jpg"],
            width=16,
        ).grid(row=1, column=1, sticky="w", padx=6)

        toggles = [
            ("Aktifkan konversi otomatis setelah download", self.set_enable_conv),
            ("Convert Gambar Unity (.unity3d -> png/webp)", self.set_conv_img),
            ("Convert Storydata Dialog (.unity3d -> .json)", self.set_conv_story),
            ("Extract Text & Spine .cysp", self.set_conv_text),
            ("Convert Audio (.awb -> .wav, butuh vgmstream)", self.set_conv_audio),
            ("Convert Video (.usm -> .mp4, butuh UsmToolkit)", self.set_conv_video),
        ]
        for idx, (label, var) in enumerate(toggles, start=2):
            ttk.Checkbutton(right, text=label, variable=var).grid(
                row=idx, column=0, columnspan=2, sticky="w", pady=3
            )

        btn_save_row = ttk.Frame(tab, style="Card.TFrame", padding=8)
        btn_save_row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(
            btn_save_row,
            text="Simpan Pengaturan ke pae_config.json",
            style="Primary.TButton",
            command=self._save_settings_from_tab,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            btn_save_row,
            text="Reset ke Default",
            command=self._reset_settings_to_default,
        ).pack(side="left")

    # ------------------------------------------------------------------
    # State Sync & Validation Helpers
    # ------------------------------------------------------------------
    def _sync_settings_to_widgets(self) -> None:
        s = self.settings
        # Settings tab
        self.set_output_dir.set(s.output_dir)
        self.set_vgm_path.set(s.vgmstream_path)
        self.set_usm_path.set(s.usmtoolkit_path)
        self.set_workers.set(s.max_workers)
        self.set_conn_timeout.set(s.connect_timeout)
        self.set_read_timeout.set(s.read_timeout)
        self.set_retries.set(s.max_retries)
        self.set_conv_timeout.set(s.converter_timeout)
        self.set_version.set(str(s.version) if s.version else "auto")
        self.set_mode.set(s.download_mode)
        self.set_img_fmt.set(s.image_format)
        self.set_enable_conv.set(s.enable_convert)
        self.set_conv_img.set(s.convert_images)
        self.set_conv_story.set(s.convert_storydata)
        self.set_conv_text.set(s.convert_text)
        self.set_conv_audio.set(s.convert_audio)
        self.set_conv_video.set(s.convert_video)

        # Quick download tab
        mode_idx = {
            DownloadMode.SKIP.value: 0,
            DownloadMode.SKIP_ANY.value: 1,
            DownloadMode.REDOWNLOAD.value: 2,
        }.get(s.download_mode, 0)
        self.quick_mode_combo.current(mode_idx)
        self.quick_enable_conv_var.set(s.enable_convert)
        self.quick_conv_img.set(s.convert_images)
        self.quick_conv_story.set(s.convert_storydata)
        self.quick_conv_text.set(s.convert_text)
        self.quick_conv_audio.set(s.convert_audio)
        self.quick_conv_video.set(s.convert_video)
        self._update_quick_conv_state()

    def _update_quick_conv_state(self) -> None:
        state = "normal" if self.quick_enable_conv_var.get() else "disabled"
        for cb in self._quick_conv_checks:
            cb.configure(state=state)

    def _on_quick_mode_changed(self, _event: Any = None) -> None:
        selected = self.quick_mode_combo.get().split(" ", 1)[0].strip()
        self.settings.download_mode = selected
        self.set_mode.set(selected)
        self.settings.save()

    def _on_quick_conv_toggled(self) -> None:
        self._update_quick_conv_state()
        self._push_quick_settings()

    def _push_quick_settings(self) -> None:
        self.settings.enable_convert = self.quick_enable_conv_var.get()
        self.settings.convert_images = self.quick_conv_img.get()
        self.settings.convert_storydata = self.quick_conv_story.get()
        self.settings.convert_text = self.quick_conv_text.get()
        self.settings.convert_audio = self.quick_conv_audio.get()
        self.settings.convert_video = self.quick_conv_video.get()
        self.set_enable_conv.set(self.settings.enable_convert)
        self.set_conv_img.set(self.settings.convert_images)
        self.set_conv_story.set(self.settings.convert_storydata)
        self.set_conv_text.set(self.settings.convert_text)
        self.set_conv_audio.set(self.settings.convert_audio)
        self.set_conv_video.set(self.settings.convert_video)
        self.settings.save()

    def _save_settings_from_tab(self) -> None:
        s = self.settings
        s.output_dir = self.set_output_dir.get().strip() or "."
        s.vgmstream_path = self.set_vgm_path.get().strip()
        s.usmtoolkit_path = self.set_usm_path.get().strip()
        s.max_workers = max(1, min(12, int(self.set_workers.get())))
        s.connect_timeout = max(3, int(self.set_conn_timeout.get()))
        s.read_timeout = max(5, int(self.set_read_timeout.get()))
        s.max_retries = max(0, min(10, int(self.set_retries.get())))
        s.converter_timeout = max(10, int(self.set_conv_timeout.get()))
        ver_raw = self.set_version.get().strip()
        if ver_raw.lower() in ("", "auto"):
            s.version = None
        elif ver_raw.isdigit():
            s.version = int(ver_raw)
            self.version_var.set(str(s.version))
        else:
            messagebox.showwarning("Versi Tidak Valid", "TruthVersion harus angka atau 'auto'.")
            return
        s.download_mode = self.set_mode.get()
        s.image_format = self.set_img_fmt.get() or ".png"
        Config.image_format = s.image_format
        s.enable_convert = self.set_enable_conv.get()
        s.convert_images = self.set_conv_img.get()
        s.convert_storydata = self.set_conv_story.get()
        s.convert_text = self.set_conv_text.get()
        s.convert_audio = self.set_conv_audio.get()
        s.convert_video = self.set_conv_video.get()
        s.save()

        # Reset Dataminer instance if version or output dir changed
        with self._dm_lock:
            self._dm = None
        self._sync_settings_to_widgets()
        self._refresh_tool_badges()
        self._append_log("success", f"Pengaturan disimpan ke {SETTINGS_PATH.resolve()}")
        messagebox.showinfo("Tersimpan", "Pengaturan berhasil disimpan.")

    def _reset_settings_to_default(self) -> None:
        self.settings = RuntimeSettings()
        self.settings.save()
        with self._dm_lock:
            self._dm = None
        self._sync_settings_to_widgets()
        self._refresh_tool_badges()
        self._append_log("info", "Pengaturan di-reset ke default.")

    def _refresh_tool_badges(self) -> None:
        vgm_ok = self.settings.resolve_vgmstream_path() is not None
        usm_ok = self.settings.resolve_usmtoolkit_path() is not None

        def _style_badge(lbl: tk.Label, name: str, ok: bool) -> None:
            if ok:
                lbl.configure(text=f"{name}: OK", bg="#064e3b", fg="#6ee7b7")
            else:
                lbl.configure(text=f"{name}: Tidak Ada", bg="#451a03", fg="#fcd34d")

        _style_badge(self.badge_unity, "UnityPy", HAS_UNITYPY)
        _style_badge(self.badge_vgm, "Audio(vgmstream)", vgm_ok)
        _style_badge(self.badge_usm, "Video(UsmToolkit)", usm_ok)

    def _on_preset_selected(self, _event: Any = None) -> None:
        sel = self.preset_tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        preset = PRESETS[idx]
        self.preset_desc_var.set(f"[{preset['cdn']}] {preset['desc']}")
        if preset["manifest_filter"] != "__CUSTOM__":
            self.manifest_filter_var.set(preset["manifest_filter"])
            self.bundle_filter_var.set(preset["assetbundle_filter"])
            self.file_filter_var.set(preset["file_filter"])
        self._last_preview = None
        self._last_preview_key = None

    def _effective_filters(self) -> tuple[str, str, str, bool]:
        mf = self.manifest_filter_var.get().strip()
        bf = self.bundle_filter_var.get().strip()
        ff = self.file_filter_var.get().strip()
        extra = self.extra_filter_var.get().strip()
        literal = self.literal_search_var.get()

        if extra:
            is_media = any(tok in mf.lower() for tok in ("sound", "movie"))
            if is_media:
                ff = f"{ff}.*{extra}" if (ff and not literal) else (extra if not ff else f"{ff}{extra}")
            else:
                bf = f"{bf}.*{extra}" if (bf and not literal) else (extra if not bf else f"{bf}{extra}")
        return mf, bf, ff, literal

    def _validate_filters_live(self) -> bool:
        mf, bf, ff, literal = self._effective_filters()
        try:
            compile_filter(mf, literal=literal)
            compile_filter(bf, literal=literal)
            compile_filter(ff, literal=literal)
            mode_tag = "Literal" if literal else "Regex"
            self.filter_status_label.configure(
                text=f"Filter valid ({mode_tag})", fg=COLORS["success"]
            )
            return True
        except ValueError as exc:
            self.filter_status_label.configure(text=str(exc), fg=COLORS["danger"])
            return False

    # ------------------------------------------------------------------
    # Threading & Queue Dispatcher
    # ------------------------------------------------------------------
    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        for btn in (
            self.btn_detect_ver,
            self.btn_preview,
            self.btn_download,
            self.btn_load_manifests,
            self.btn_refresh_manifests,
            self.btn_inspect_manifest,
            self.btn_dl_selected_manifest,
            self.btn_run_local_convert,
            self.btn_retry_all,
            self.btn_spine_deps,
            self.btn_spine_build,
        ):
            btn.configure(state=state)
        self.btn_cancel.configure(state="normal" if busy else "disabled")

    def _run_in_background(
        self,
        task_fn: Callable[[DatamineCallbacks, threading.Event], Any],
        *,
        on_done: Callable[[Any], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
    ) -> None:
        if self._busy:
            messagebox.showinfo("Sedang Berjalan", "Tunggu proses saat ini selesai atau klik Berhenti.")
            return

        self._cancel_event.clear()
        self._set_busy(True)
        self.progress_bar.configure(mode="indeterminate")
        self.progress_bar.start(12)
        self.progress_pct_var.set("...")

        callbacks = DatamineCallbacks(
            on_log=lambda lvl, msg: self._ui_queue.put(("log", (lvl, msg))),
            on_stage=lambda st: self._ui_queue.put(("stage", st)),
            on_progress=lambda stg, done, tot, item, summ: self._ui_queue.put(
                ("progress", (stg, done, tot, item, summ))
            ),
        )

        def _worker() -> None:
            try:
                result = task_fn(callbacks, self._cancel_event)
                self._ui_queue.put(("done", (on_done, result)))
            except Exception as exc:
                self._ui_queue.put(("error", (on_error, exc)))

        self._worker_thread = threading.Thread(target=_worker, daemon=True)
        self._worker_thread.start()

    def _drain_queue(self) -> None:
        try:
            for _ in range(80):
                kind, payload = self._ui_queue.get_nowait()
                if kind == "log":
                    lvl, msg = payload
                    self._append_log(lvl, msg)
                elif kind == "stage":
                    self.stage_var.set(str(payload))
                elif kind == "progress":
                    stg, done, tot, _item, summ = payload
                    if tot > 0:
                        self.progress_bar.stop()
                        self.progress_bar.configure(mode="determinate", maximum=tot, value=done)
                        pct = int((done / tot) * 100)
                        self.progress_pct_var.set(f"{pct}% ({done}/{tot})")
                    self.stats_var.set(
                        f"DL: {summ.downloaded}  |  SKIP: {summ.skipped}  |  "
                        f"FAIL: {summ.failed_downloads}  |  CONV: {summ.converted}"
                    )
                elif kind == "version":
                    self.version_var.set(str(payload))
                elif kind == "done":
                    self.progress_bar.stop()
                    self.progress_bar.configure(mode="determinate")
                    self._set_busy(False)
                    cb, res = payload
                    if cb is not None:
                        cb(res)
                elif kind == "error":
                    self.progress_bar.stop()
                    self.progress_bar.configure(mode="determinate")
                    self._set_busy(False)
                    cb, exc = payload
                    self._append_log("error", f"[ERROR] {exc}")
                    self.stage_var.set("Terjadi error.")
                    if cb is not None:
                        cb(exc)
                    else:
                        messagebox.showerror("Error", str(exc))
        except queue.Empty:
            pass
        self.root.after(60, self._drain_queue)

    def _get_dataminer(
        self,
        callbacks: DatamineCallbacks | None = None,
        cancel_event: threading.Event | None = None,
    ) -> Dataminer:
        with self._dm_lock:
            if (
                self._dm is None
                or (self.settings.version is not None and self._dm.version != self.settings.version)
            ):
                self._dm = Dataminer(
                    version=self.settings.version,
                    settings=self.settings,
                    on_log=callbacks.on_log if callbacks else None,
                    cancel_event=cancel_event,
                )
                self._ui_queue.put(("version", self._dm.version))
            else:
                self._dm.settings = self.settings
            return self._dm

    def _request_cancel(self) -> None:
        self._cancel_event.set()
        self.stage_var.set("Menghentikan proses dengan aman...")
        self._append_log("warn", "Permintaan berhenti diterima. Menunggu worker aktif selesai & membersihkan .part...")

    # ------------------------------------------------------------------
    # Actions: Version, Preview, Download
    # ------------------------------------------------------------------
    def _start_version_detection(self, *, silent_if_cached: bool) -> None:
        if self._busy:
            return

        def _detect(cb: DatamineCallbacks, cancel: threading.Event) -> int:
            cb.on_stage("Mendeteksi TruthVersion terbaru...")
            ver = version_finder.get_latest_version(
                Config.host, on_log=cb.on_log, cancel_event=cancel
            )
            with self._dm_lock:
                self._dm = None
            return ver

        def _done(ver: int) -> None:
            self.version_var.set(str(ver))
            self.stage_var.set(f"Siap (TruthVersion {ver}).")
            self.progress_pct_var.set("100%")
            self.progress_bar.configure(maximum=100, value=100)

        def _err(exc: Exception) -> None:
            if not silent_if_cached:
                messagebox.showwarning("Deteksi Versi Gagal", str(exc))

        self._run_in_background(_detect, on_done=_done, on_error=_err)

    def _start_preview(self) -> None:
        if not self._validate_filters_live():
            messagebox.showwarning("Filter Tidak Valid", self.filter_status_label.cget("text"))
            return
        mf, bf, ff, literal = self._effective_filters()

        def _task(cb: DatamineCallbacks, cancel: threading.Event) -> DataminePreview:
            dm = self._get_dataminer(cb, cancel)
            return dm.preview_targets(
                manifest_filter=mf,
                assetbundle_filter=bf,
                file_filter=ff,
                literal=literal,
                settings=self.settings,
                callbacks=cb,
                cancel_event=cancel,
            )

        def _done(preview: DataminePreview) -> None:
            self._last_preview = preview
            self._last_preview_key = (mf, bf, ff, literal)
            self.progress_bar.configure(maximum=100, value=100)
            self.progress_pct_var.set("Selesai")
            self.stage_var.set(
                f"Preview selesai: {preview.total_files} file ({_format_bytes(preview.total_bytes)})"
            )
            lines = [
                f"Manifest cocok : {len(preview.matched_manifests)}",
                f"Total file     : {preview.total_files} "
                f"(Bundle: {len(preview.bundles)}, Audio: {len(preview.sounds)}, Video: {len(preview.movies)})",
                f"Estimasi ukuran: {_format_bytes(preview.total_bytes)}",
                "",
                "Manifest:",
            ]
            for mname in preview.matched_manifests[:8]:
                lines.append(f"  - {mname} ({explain_manifest_name(mname)})")
            if len(preview.matched_manifests) > 8:
                lines.append(f"  ... +{len(preview.matched_manifests) - 8} manifest lainnya")

            samples = (
                [b.name for b in preview.bundles[:4]]
                + [s.name for s in preview.sounds[:4]]
                + [m.name for m in preview.movies[:4]]
            )[:6]
            if samples:
                lines.append("\nContoh file:")
                for s_name in samples:
                    lines.append(f"  * {s_name}")

            self._set_preview_text("\n".join(lines))
            self._append_log(
                "info",
                f"Preview: {preview.total_files} file cocok, estimasi {_format_bytes(preview.total_bytes)}.",
            )

        self._run_in_background(_task, on_done=_done)

    def _start_download(self) -> None:
        if not self._validate_filters_live():
            messagebox.showwarning("Filter Tidak Valid", self.filter_status_label.cget("text"))
            return
        mf, bf, ff, literal = self._effective_filters()
        if not mf and not bf and not ff:
            if not messagebox.askyesno(
                "Konfirmasi Download Semua",
                "Semua filter kosong! Ini akan mencoba mengunduh SELURUH aset game (bisa puluhan GB). Lanjutkan?",
            ):
                return

        cached_preview = (
            self._last_preview
            if self._last_preview is not None and self._last_preview_key == (mf, bf, ff, literal)
            else None
        )
        run_settings = replace(self.settings)

        def _task(cb: DatamineCallbacks, cancel: threading.Event) -> DatamineSummary:
            dm = self._get_dataminer(cb, cancel)
            return dm.datamine(
                manifest_filter=mf,
                assetbundle_filter=bf,
                file_filter=ff,
                literal=literal,
                settings=run_settings,
                preview=cached_preview,
                callbacks=cb,
                cancel_event=cancel,
            )

        self._run_in_background(_task, on_done=self._on_pipeline_finished)

    def _on_pipeline_finished(self, summary: DatamineSummary) -> None:
        self._refresh_failed_table()
        self.stats_var.set(
            f"DL: {summary.downloaded}  |  SKIP: {summary.skipped}  |  "
            f"FAIL: {summary.failed_downloads}  |  CONV: {summary.converted}"
        )
        status_txt = "Dibatalkan" if summary.cancelled else "Selesai"
        self.stage_var.set(
            f"{status_txt} — DL: {summary.downloaded}, Skip: {summary.skipped}, "
            f"Gagal: {summary.failed_downloads}, Konversi: {summary.converted}"
        )
        self._append_log(
            "warn" if (summary.failed_downloads or summary.cancelled) else "success",
            f"=== RINGKASAN ({status_txt}) === Target: {summary.total_targets} | "
            f"DL: {summary.downloaded} | SKIP: {summary.skipped} | "
            f"FAIL DL: {summary.failed_downloads} | CONV: {summary.converted} | "
            f"FAIL CONV: {summary.failed_converts}",
        )

    # ------------------------------------------------------------------
    # Actions: Manifest Browser
    # ------------------------------------------------------------------
    def _start_load_manifests(self, *, force_refresh: bool) -> None:
        def _task(cb: DatamineCallbacks, cancel: threading.Event) -> list[Any]:
            dm = self._get_dataminer(cb, cancel)
            cb.on_stage("Mengambil daftar manifest dari CDN...")
            return dm.list_available_manifests(
                settings=self.settings,
                force_refresh=force_refresh,
                callbacks=cb,
                cancel_event=cancel,
            )

        def _done(manifests: list[Any]) -> None:
            self._loaded_manifests = manifests
            self._filter_manifest_tree()
            self.stage_var.set(f"Berhasil memuat {len(manifests)} manifest.")
            self.progress_bar.configure(maximum=100, value=100)
            self.progress_pct_var.set("100%")
            self._append_log("success", f"Dimuat {len(manifests)} manifest dari CDN.")

        self._run_in_background(_task, on_done=_done)

    def _filter_manifest_tree(self) -> None:
        kw = self.manifest_search_var.get().strip().lower()
        for item in self.manifest_tree.get_children():
            self.manifest_tree.delete(item)
        shown = 0
        for idx, m in enumerate(self._loaded_manifests):
            desc = explain_manifest_name(m.name)
            if kw and kw not in m.name.lower() and kw not in desc.lower():
                continue
            size_str = _format_bytes(m.size) if getattr(m, "size", 0) > 0 else "-"
            self.manifest_tree.insert("", "end", iid=str(idx), values=(m.name, size_str, desc))
            shown += 1
        self.manifest_count_var.set(f"{shown} / {len(self._loaded_manifests)} manifest")

    def _get_selected_manifests(self) -> list[Any]:
        sels = self.manifest_tree.selection()
        return [self._loaded_manifests[int(i)] for i in sels if int(i) < len(self._loaded_manifests)]

    def _inspect_selected_manifest(self) -> None:
        selected = self._get_selected_manifests()
        if not selected:
            messagebox.showinfo("Pilih Manifest", "Pilih satu manifest dari tabel terlebih dahulu.")
            return
        manifest = selected[0]

        def _task(cb: DatamineCallbacks, cancel: threading.Event) -> list[Any]:
            cb.on_stage(f"Membaca isi {manifest.name}...")
            dm = self._get_dataminer(cb, cancel)
            # Re-resolve manifest with active downloader
            ms = dm.get_manifests(
                f"^{manifest.name}$",
                base_dir=self.settings.resolve_output_dir(),
            )
            if not ms:
                return []
            return ms[0].get_files("")

        def _done(files: list[Any]) -> None:
            self.stage_var.set(f"Isi {manifest.name}: {len(files)} file.")
            win = tk.Toplevel(self.root)
            win.title(f"Isi Manifest: {manifest.name} ({len(files)} file)")
            win.geometry("760x500")
            win.configure(bg=COLORS["bg"])
            win.columnconfigure(0, weight=1)
            win.rowconfigure(1, weight=1)

            top = ttk.Frame(win, style="Card.TFrame", padding=8)
            top.grid(row=0, column=0, sticky="ew")
            top.columnconfigure(1, weight=1)
            ttk.Label(top, text="Filter cepat:", style="Card.TLabel").grid(row=0, column=0, padx=(0, 6))
            q_var = tk.StringVar()
            ttk.Entry(top, textvariable=q_var).grid(row=0, column=1, sticky="ew")

            tree = ttk.Treeview(win, columns=("name", "size"), show="headings")
            tree.heading("name", text="Nama File / Bundle")
            tree.heading("size", text="Ukuran")
            tree.column("name", width=560, anchor="w")
            tree.column("size", width=120, anchor="e", stretch=False)
            sb = ttk.Scrollbar(win, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=sb.set)
            tree.grid(row=1, column=0, sticky="nsew", padx=(8, 0), pady=8)
            sb.grid(row=1, column=1, sticky="ns", pady=8, padx=(0, 8))

            def _refill(*_: Any) -> None:
                q = q_var.get().strip().lower()
                for child in tree.get_children():
                    tree.delete(child)
                count = 0
                for f in files:
                    if q and q not in f.name.lower():
                        continue
                    tree.insert("", "end", values=(f.name, _format_bytes(getattr(f, "size", 0))))
                    count += 1
                    if count >= 2000:
                        break

            q_var.trace_add("write", _refill)
            _refill()

        self._run_in_background(_task, on_done=_done)

    def _send_manifest_to_download_tab(self) -> None:
        selected = self._get_selected_manifests()
        if not selected:
            messagebox.showinfo("Pilih Manifest", "Pilih minimal satu manifest terlebih dahulu.")
            return
        pattern = "|".join(f"^{m.name}$" for m in selected)
        self.literal_search_var.set(False)
        self.manifest_filter_var.set(pattern)
        self.bundle_filter_var.set("")
        self.file_filter_var.set("")
        self.extra_filter_var.set("")
        self._last_preview = None
        self.notebook.select(0)
        self._append_log("info", f"Manifest dikirim ke tab Download: {pattern}")

    def _download_selected_manifests(self) -> None:
        selected = self._get_selected_manifests()
        if not selected:
            messagebox.showinfo("Pilih Manifest", "Pilih minimal satu manifest terlebih dahulu.")
            return
        pattern = "|".join(f"^{m.name}$" for m in selected)
        names = ", ".join(m.name for m in selected[:5])
        if len(selected) > 5:
            names += f" (+{len(selected) - 5} lainnya)"
        if not messagebox.askyesno(
            "Konfirmasi Download",
            f"Download seluruh isi dari {len(selected)} manifest terpilih?\n({names})",
        ):
            return
        run_settings = replace(self.settings)

        def _task(cb: DatamineCallbacks, cancel: threading.Event) -> DatamineSummary:
            dm = self._get_dataminer(cb, cancel)
            return dm.datamine(
                manifest_filter=pattern,
                assetbundle_filter="",
                file_filter="",
                literal=False,
                settings=run_settings,
                callbacks=cb,
                cancel_event=cancel,
            )

        self._run_in_background(_task, on_done=self._on_pipeline_finished)

    # ------------------------------------------------------------------
    # Actions: Local Offline Converter
    # ------------------------------------------------------------------
    def _add_local_files(self) -> None:
        picked = filedialog.askopenfilenames(
            title="Pilih file mentah PAE",
            filetypes=[
                ("Priconne Raw Assets", "*.unity3d *.awb *.usm"),
                ("Unity AssetBundle", "*.unity3d"),
                ("Audio Archive", "*.awb"),
                ("Criware Video", "*.usm"),
                ("Semua File", "*.*"),
            ],
        )
        for p_str in picked:
            p = Path(p_str)
            if p not in self._local_paths:
                self._local_paths.append(p)
                self.local_listbox.insert("end", str(p))

    def _add_local_folder(self) -> None:
        folder = filedialog.askdirectory(title="Pilih folder berisi file .unity3d / .awb / .usm")
        if folder:
            p = Path(folder)
            if p not in self._local_paths:
                self._local_paths.append(p)
                self.local_listbox.insert("end", f"[FOLDER] {p}")

    def _clear_local_files(self) -> None:
        self._local_paths.clear()
        self.local_listbox.delete(0, "end")

    def _start_local_convert(self) -> None:
        if not self._local_paths:
            messagebox.showinfo("Daftar Kosong", "Tambahkan minimal satu file atau folder terlebih dahulu.")
            return
        conv_settings = replace(
            self.settings,
            enable_convert=True,
            download_mode=(
                DownloadMode.REDOWNLOAD.value
                if self.local_overwrite_var.get()
                else DownloadMode.SKIP.value
            ),
            convert_images=self.local_img_var.get(),
            convert_storydata=self.local_story_var.get(),
            convert_text=self.local_text_var.get(),
            convert_audio=self.local_audio_var.get(),
            convert_video=self.local_video_var.get(),
        )
        targets = list(self._local_paths)
        flt = self.local_filter_var.get().strip()

        def _task(cb: DatamineCallbacks, cancel: threading.Event) -> DatamineSummary:
            return Dataminer.convert_local_files(
                targets,
                file_filter=flt,
                literal=False,
                settings=conv_settings,
                callbacks=cb,
                cancel_event=cancel,
            )

        self._run_in_background(_task, on_done=self._on_pipeline_finished)

    # ------------------------------------------------------------------
    # Actions: Glossary & Decoder
    # ------------------------------------------------------------------
    def _run_decoder(self) -> None:
        target = self.decode_input_var.get().strip()
        lines = explain_asset_name(target) if target else ["Masukkan path aset atau ID numerik."]
        self.decode_output.configure(state="normal")
        self.decode_output.delete("1.0", "end")
        self.decode_output.insert("1.0", "\n".join(f"• {line}" for line in lines))
        self.decode_output.configure(state="disabled")

    def _populate_glossary_table(self, keyword: str) -> None:
        for child in self.gloss_tree.get_children():
            self.gloss_tree.delete(child)
        terms = search_glossary(keyword) if keyword.strip() else ASSET_GLOSSARY
        for term in terms:
            self.gloss_tree.insert(
                "", "end", values=(term.scope, term.code, term.meaning, term.notes)
            )

    # ------------------------------------------------------------------
    # Actions: Retry Failed
    # ------------------------------------------------------------------
    def _refresh_failed_table(self) -> None:
        for child in self.failed_tree.get_children():
            self.failed_tree.delete(child)
        records = Dataminer.load_failed_records()
        for rec in records:
            self.failed_tree.insert(
                "",
                "end",
                values=(
                    rec.get("name", ""),
                    rec.get("kind", ""),
                    _format_bytes(int(rec.get("size", 0))),
                    rec.get("error", ""),
                ),
            )
        self.failed_count_var.set(f"{len(records)} file gagal")

    def _clear_failed_list(self) -> None:
        Dataminer.clear_failed_records()
        self._refresh_failed_table()
        self._append_log("info", "Daftar file gagal (failed_tasks.json) telah dihapus.")

    def _start_retry_failed(self) -> None:
        if not Dataminer.load_failed_records():
            messagebox.showinfo("Kosong", "Tidak ada file gagal di failed_tasks.json.")
            return
        run_settings = replace(self.settings)

        def _task(cb: DatamineCallbacks, cancel: threading.Event) -> DatamineSummary:
            dm = self._get_dataminer(cb, cancel)
            return dm.retry_failed(
                settings=run_settings, callbacks=cb, cancel_event=cancel
            )

        self._run_in_background(_task, on_done=self._on_pipeline_finished)

    # ------------------------------------------------------------------
    # Actions: Spine .skel Builder
    # ------------------------------------------------------------------
    def _update_spine_hint(self) -> None:
        uid = self.spine_unit_var.get().strip()
        if uid.isdigit() and len(uid) == 6:
            self.spine_hint_var.set(f"Info Unit: {decode_unit_id(uid)}")
        else:
            self.spine_hint_var.set("Masukkan 6 digit angka Unit ID (contoh: 100111 untuk Hiyori).")

    def _validate_spine_uid(self) -> int | None:
        uid = self.spine_unit_var.get().strip()
        if not uid.isdigit() or len(uid) != 6:
            messagebox.showwarning("Unit ID Tidak Valid", "Unit ID harus 6 digit angka (misal: 100111).")
            return None
        return int(uid)

    def _start_download_spine_deps(self) -> None:
        uid = self._validate_spine_uid()
        if uid is None:
            return
        run_settings = replace(self.settings)

        def _task(cb: DatamineCallbacks, cancel: threading.Event) -> DatamineSummary:
            dm = self._get_dataminer(cb, cancel)
            return dm.download_spine_dependencies(
                uid, settings=run_settings, callbacks=cb, cancel_event=cancel
            )

        self._run_in_background(_task, on_done=self._on_pipeline_finished)

    def _start_build_skel(self) -> None:
        uid = self._validate_spine_uid()
        if uid is None:
            return

        def _task(cb: DatamineCallbacks, cancel: threading.Event) -> Path | None:
            cb.on_stage(f"Merakit Spine .skel untuk Unit {uid}...")
            dm = self._get_dataminer(cb, cancel)
            return dm.get_skel(uid, on_log=cb.on_log)

        def _done(path: Path | None) -> None:
            self.progress_bar.configure(maximum=100, value=100)
            if path is not None:
                self.stage_var.set(f"Berhasil merakit: {path.name}")
                messagebox.showinfo("Berhasil", f"File .skel berhasil dibuat:\n{path.resolve()}")
            else:
                self.stage_var.set("Gagal merakit .skel (lihat log).")
                messagebox.showwarning(
                    "Gagal Merakit .skel",
                    "File .cysp wajib belum lengkap atau Unit ID tidak ditemukan. Lihat detail di log bawah.",
                )

        self._run_in_background(_task, on_done=_done)

    # ------------------------------------------------------------------
    # Miscellaneous Helpers
    # ------------------------------------------------------------------
    def _browse_output_dir(self) -> None:
        chosen = filedialog.askdirectory(title="Pilih Folder Output PAE")
        if chosen:
            self.set_output_dir.set(chosen)

    def _browse_exe(self, target_var: tk.StringVar, tool_name: str) -> None:
        chosen = filedialog.askopenfilename(
            title=f"Pilih executable {tool_name}",
            filetypes=[("Executable", "*.exe"), ("Semua File", "*.*")],
        )
        if chosen:
            target_var.set(chosen)

    def _open_output_folder(self) -> None:
        try:
            _open_folder_in_os(self.settings.resolve_output_dir())
        except Exception as exc:
            messagebox.showerror("Gagal Membuka Folder", str(exc))

    def _set_preview_text(self, text: str) -> None:
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", "end")
        self.preview_text.insert("1.0", text)
        self.preview_text.configure(state="disabled")

    def _append_log(self, level: str, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        tag = level if level in ("info", "success", "skip", "warn", "error") else "info"
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{ts}] {message}\n", tag)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _save_log(self) -> None:
        dest = filedialog.asksaveasfilename(
            title="Simpan Log Aktivitas",
            defaultextension=".txt",
            initialfile="pae_log.txt",
            filetypes=[("Text File", "*.txt"), ("Semua File", "*.*")],
        )
        if dest:
            Path(dest).write_text(self.log_text.get("1.0", "end"), encoding="utf-8")
            self._append_log("success", f"Log disimpan ke {dest}")

    def _on_close(self) -> None:
        if self._busy:
            if not messagebox.askyesno(
                "Proses Masih Berjalan",
                "Download/konversi masih berjalan. Hentikan proses dan keluar?",
            ):
                return
            self._cancel_event.set()
        self.root.destroy()


def launch_gui() -> None:
    """Launch the PAE Studio desktop GUI."""
    root = tk.Tk()
    PAEStudioApp(root)
    root.mainloop()


if __name__ == "__main__":
    launch_gui()
