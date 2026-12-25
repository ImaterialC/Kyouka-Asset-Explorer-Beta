"""Decoupled Settings tab controller (paths, codecs, TypeTree, DB source, defaults).

Must remain free of ``src.gui``, ``src.config``, ``src.dataminer``,
``src.db_updater``, ``src.typetree_provider``, ``PIL``, ``pystray``, and
``UnityPy`` imports. All constants, initial values, and side-effecting actions
are injected by the caller.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import ttk
from typing import Any


def apply_master_db_custom_url_state(entry: Any, source_label: str) -> None:
    """Enable the custom HTTPS URL entry only when ``Custom URL`` is selected."""
    entry.configure(state="normal" if source_label == "Custom URL" else "disabled")


class SettingsTab:
    """Own the Settings tab layout, Tk variables, custom-URL gating, and tooltips."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        download_modes: Sequence[str],
        default_download_mode: str,
        image_formats: Sequence[str],
        master_db_provider_labels: Sequence[str],
        default_master_db_source: str,
        max_download_workers: int,
        effective_process_limit: int,
        max_conversion_workers_cap: int = 8,
        initial_max_workers: int,
        initial_max_convert_workers: int,
        on_browse_output_dir: Callable[[], None],
        on_browse_vgm: Callable[[], None],
        on_browse_usm: Callable[[], None],
        on_auto_detect_codecs: Callable[[], None],
        on_codec_entry_changed: Callable[[str, tk.StringVar], None],
        on_browse_typetree_file: Callable[[], None],
        on_browse_typetree_folder: Callable[[], None],
        on_clear_typetree_path: Callable[[], None],
        on_save_settings: Callable[[], None],
        on_reset_settings: Callable[[], None],
        register_tooltip: Callable[[tk.Misc, str], None],
    ) -> None:
        self._vgm_trace_id: str | None = None
        self._usm_trace_id: str | None = None

        self.frame = ttk.Frame(parent, padding=(8, 6))
        self.frame.columnconfigure(0, weight=1)
        self.frame.columnconfigure(1, weight=1)

        # Left: Paths & Stability
        left = ttk.LabelFrame(
            self.frame, text="Output Folder, External Tools & Stability", padding=(8, 6)
        )
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        left.columnconfigure(1, weight=1)

        self.set_output_dir = tk.StringVar(master=self.frame)
        self.set_vgm_path = tk.StringVar(master=self.frame)
        self.set_usm_path = tk.StringVar(master=self.frame)
        self.set_typetree_path = tk.StringVar(master=self.frame)
        self.set_workers = tk.IntVar(master=self.frame, value=initial_max_workers)
        self.set_convert_workers = tk.IntVar(
            master=self.frame, value=initial_max_convert_workers
        )
        self.set_conn_timeout = tk.IntVar(master=self.frame, value=15)
        self.set_read_timeout = tk.IntVar(master=self.frame, value=45)
        self.set_retries = tk.IntVar(master=self.frame, value=4)
        self.set_conv_timeout = tk.IntVar(master=self.frame, value=180)
        self.set_version = tk.StringVar(master=self.frame, value="auto")
        self.set_master_db_source = tk.StringVar(
            master=self.frame, value=default_master_db_source
        )
        self.set_master_db_custom_url = tk.StringVar(master=self.frame, value="")

        out_dir_label = ttk.Label(left, text="Output Folder:", style="Card.TLabel")
        out_dir_label.grid(row=0, column=0, sticky="w", pady=2)
        self.set_output_dir_entry = ttk.Entry(
            left, textvariable=self.set_output_dir, width=14
        )
        self.set_output_dir_entry.grid(row=0, column=1, sticky="ew", padx=6)
        self.btn_browse_output_dir = ttk.Button(
            left, text="Browse...", command=on_browse_output_dir
        )
        self.btn_browse_output_dir.grid(row=0, column=2)

        ext_tools_box = ttk.LabelFrame(left, text="External Media Tools", padding=(6, 4))
        ext_tools_box.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(2, 4))
        ext_tools_box.columnconfigure(1, weight=1)

        self.audio_codec_label = ttk.Label(
            ext_tools_box, text="Audio Codec:", style="Card.TLabel"
        )
        self.audio_codec_label.grid(row=0, column=0, sticky="w", pady=2)
        self.set_vgm_entry = ttk.Entry(
            ext_tools_box, textvariable=self.set_vgm_path, width=14
        )
        self.set_vgm_entry.grid(row=0, column=1, sticky="ew", padx=6, pady=2)
        self.btn_browse_vgm = ttk.Button(
            ext_tools_box, text="Browse...", command=on_browse_vgm
        )
        self.btn_browse_vgm.grid(row=0, column=2, pady=2)

        self.video_codec_label = ttk.Label(
            ext_tools_box, text="Video Codec:", style="Card.TLabel"
        )
        self.video_codec_label.grid(row=1, column=0, sticky="w", pady=2)
        self.set_usm_entry = ttk.Entry(
            ext_tools_box, textvariable=self.set_usm_path, width=14
        )
        self.set_usm_entry.grid(row=1, column=1, sticky="ew", padx=6, pady=2)
        self.btn_browse_usm = ttk.Button(
            ext_tools_box, text="Browse...", command=on_browse_usm
        )
        self.btn_browse_usm.grid(row=1, column=2, pady=2)

        self.btn_auto_detect_codecs = ttk.Button(
            ext_tools_box, text="Auto-Detect", command=on_auto_detect_codecs
        )
        self.btn_auto_detect_codecs.grid(row=2, column=0, sticky="w", pady=(4, 0))

        self._vgm_trace_id = self.set_vgm_path.trace_add(
            "write", lambda *_: on_codec_entry_changed("audio", self.set_vgm_path)
        )
        self._usm_trace_id = self.set_usm_path.trace_add(
            "write", lambda *_: on_codec_entry_changed("video", self.set_usm_path)
        )

        spin_rows = [
            (
                f"Parallel Download Threads (1-{max_download_workers}):",
                self.set_workers,
                1,
                max_download_workers,
                (
                    f"Maximum concurrent HTTP download threads (1-{max_download_workers}). "
                    "Network I/O concurrency; does not affect CPU parsing/conversion worker count."
                ),
            ),
            (
                f"Parse / Convert Processes (1-{effective_process_limit}, max {max_conversion_workers_cap}):",
                self.set_convert_workers,
                1,
                effective_process_limit,
                (
                    f"Maximum separate Python worker processes for Unity bundle inspection and asset conversion "
                    f"(1-{effective_process_limit}, application safety cap {max_conversion_workers_cap}). "
                    "Higher counts speed up CPU work but use more RAM."
                ),
            ),
            (
                "Connect Timeout (seconds):",
                self.set_conn_timeout,
                3,
                120,
                "Maximum seconds to wait when opening a CDN or Master DB TCP/TLS connection before retrying.",
            ),
            (
                "Read Timeout (seconds):",
                self.set_read_timeout,
                5,
                300,
                "Maximum seconds to wait for the next response chunk while streaming a manifest, bundle, or media file.",
            ),
            (
                "Maximum Auto-Retries:",
                self.set_retries,
                0,
                10,
                "Number of automatic retry attempts (0-10) for transient HTTP or network errors before recording a failed download.",
            ),
            (
                "Converter Timeout (seconds):",
                self.set_conv_timeout,
                15,
                900,
                "Maximum seconds allowed per external audio/video converter invocation (vgmstream-cli or UsmToolkit) before cancellation.",
            ),
        ]
        settings_widgets: list[tk.Misc] = [
            out_dir_label,
            self.set_output_dir_entry,
            self.btn_browse_output_dir,
            self.audio_codec_label,
            self.set_vgm_entry,
            self.btn_browse_vgm,
            self.video_codec_label,
            self.set_usm_entry,
            self.btn_browse_usm,
            self.btn_auto_detect_codecs,
        ]
        for idx, (label, var, lo, hi, tip) in enumerate(spin_rows, start=2):
            spin_lbl = ttk.Label(left, text=label, style="Card.TLabel")
            spin_lbl.grid(row=idx, column=0, sticky="w", pady=2)
            spin_box = ttk.Spinbox(left, from_=lo, to=hi, textvariable=var, width=10)
            spin_box.grid(row=idx, column=1, sticky="w", padx=6)
            register_tooltip(spin_lbl, tip)
            register_tooltip(spin_box, tip)
            settings_widgets.extend((spin_lbl, spin_box))

        version_lbl = ttk.Label(
            left, text="TruthVersion ('auto' / number):", style="Card.TLabel"
        )
        version_lbl.grid(row=8, column=0, sticky="w", pady=2)
        self.set_version_entry = ttk.Entry(
            left, textvariable=self.set_version, width=16
        )
        self.set_version_entry.grid(row=8, column=1, sticky="w", padx=6)

        db_source_box = ttk.LabelFrame(left, text="Master DB Source", padding=(6, 4))
        db_source_box.grid(row=9, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        db_source_box.columnconfigure(1, weight=1)
        db_provider_lbl = ttk.Label(
            db_source_box, text="Provider:", style="Card.TLabel"
        )
        db_provider_lbl.grid(row=0, column=0, sticky="w", padx=(0, 8), pady=2)
        self.master_db_source_combo = ttk.Combobox(
            db_source_box,
            textvariable=self.set_master_db_source,
            values=tuple(master_db_provider_labels),
            state="readonly",
            width=24,
        )
        self.master_db_source_combo.grid(row=0, column=1, sticky="w", pady=2)
        self.master_db_source_combo.bind(
            "<<ComboboxSelected>>", self.update_custom_url_state
        )
        db_provider_tip = (
            "Choose which provider supplies the Master DB. Official Direct CDN (0003.cdb) is the default "
            "(derives a read-only SQLite cache in master_cdb_derived.db from the official JP CDN). "
            "Third-Party Mirror and Custom URL store a separate master.db and remain selectable fallback providers. "
            "Custom URL accepts a direct HTTPS download endpoint returning a valid SQLite Master DB."
        )
        db_url_lbl = ttk.Label(
            db_source_box, text="Custom HTTPS URL:", style="Card.TLabel"
        )
        db_url_lbl.grid(row=1, column=0, sticky="w", padx=(0, 8), pady=3)
        self.master_db_custom_url_entry = ttk.Entry(
            db_source_box, textvariable=self.set_master_db_custom_url, width=14
        )
        self.master_db_custom_url_entry.grid(
            row=1, column=1, columnspan=2, sticky="ew", pady=3
        )
        db_url_tip = (
            "Enabled only when Custom URL is selected. Enter a direct HTTPS URL that returns the SQLite database file itself, "
            "not a web page or repository landing page. The updater checks HEAD headers before downloading, then validates SQLite integrity and required schema."
        )
        self.update_custom_url_state()

        # Right: Default Conversion & Save
        right = ttk.LabelFrame(
            self.frame, text="Default Conversion & Format", padding=(8, 6)
        )
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(1, weight=1)

        self.set_mode = tk.StringVar(master=self.frame, value=default_download_mode)
        self.set_img_fmt = tk.StringVar(
            master=self.frame,
            value=image_formats[0] if image_formats else ".png",
        )
        self.set_enable_conv = tk.BooleanVar(master=self.frame, value=False)
        self.set_conv_img = tk.BooleanVar(master=self.frame, value=True)
        self.set_conv_story = tk.BooleanVar(master=self.frame, value=True)
        self.set_conv_text = tk.BooleanVar(master=self.frame, value=True)
        self.set_conv_spine = tk.BooleanVar(master=self.frame, value=False)
        self.set_conv_audio = tk.BooleanVar(master=self.frame, value=False)
        self.set_conv_video = tk.BooleanVar(master=self.frame, value=False)
        self.set_minimize_to_tray_on_close = tk.BooleanVar(
            master=self.frame, value=False
        )
        self.set_bring_to_front_on_finish = tk.BooleanVar(
            master=self.frame, value=False
        )

        mode_lbl = ttk.Label(right, text="Existing File Mode:", style="Card.TLabel")
        mode_lbl.grid(row=0, column=0, sticky="w", pady=2)
        self.set_mode_combo = ttk.Combobox(
            right,
            textvariable=self.set_mode,
            state="readonly",
            values=list(download_modes),
            width=16,
        )
        self.set_mode_combo.grid(row=0, column=1, sticky="w", padx=6)

        img_fmt_lbl = ttk.Label(right, text="Image Format:", style="Card.TLabel")
        img_fmt_lbl.grid(row=1, column=0, sticky="w", pady=2)
        self.set_img_fmt_combo = ttk.Combobox(
            right,
            textvariable=self.set_img_fmt,
            state="readonly",
            values=list(image_formats),
            width=16,
        )
        self.set_img_fmt_combo.grid(row=1, column=1, sticky="w", padx=6)

        toggles = [
            (
                "Enable automatic conversion after download",
                self.set_enable_conv,
                "Master conversion switch: run enabled extractors/converters after each raw file is verified. Disable to keep raw downloads only.",
            ),
            (
                "Convert Unity Images (.unity3d -> png/webp)",
                self.set_conv_img,
                "Extract Texture2D and Sprite assets from Unity AssetBundles (plus NGUI UIAtlas .atlas.json metadata when present).",
            ),
            (
                "Convert Storydata Dialog (.unity3d -> .json)",
                self.set_conv_story,
                "Deserialize Story dialogue scripts and Elements.SubtitleData movie subtitles into structured JSON alongside raw files.",
            ),
            (
                "Extract TextAssets (.txt)",
                self.set_conv_text,
                "Export readable Unity TextAsset payloads (including consttext, .lipsync.json, .atlas, and .subtitle.json exports) without replacing raw bundles.",
            ),
            (
                "Extract Spine (.cysp/.skel)",
                self.set_conv_spine,
                "Extract Spine skeleton files (.cysp, .skel, .skel.bytes) and companion assets from Unity AssetBundles.",
            ),
            (
                "Convert Audio (.awb -> .wav, requires vgmstream)",
                self.set_conv_audio,
                "Decode Criware .awb audio archives to .wav using the configured or auto-detected Audio Codec (vgmstream-cli).",
            ),
            (
                "Convert Video (.usm -> .mp4, requires UsmToolkit)",
                self.set_conv_video,
                "Remux Criware .usm cutscene videos to .mp4 using the configured or auto-detected Video Codec (UsmToolkit).",
            ),
        ]
        self.set_conv_checks: list[ttk.Checkbutton] = []
        for idx, (label, var, tip) in enumerate(toggles, start=2):
            cb = ttk.Checkbutton(right, text=label, variable=var)
            cb.grid(row=idx, column=0, columnspan=2, sticky="w", pady=1)
            register_tooltip(cb, tip)
            self.set_conv_checks.append(cb)
            settings_widgets.append(cb)

        ttk.Separator(right, orient="horizontal").grid(
            row=9, column=0, columnspan=2, sticky="ew", pady=(4, 4)
        )
        self.set_minimize_tray_check = ttk.Checkbutton(
            right,
            text="Minimize to tray when closing window (X)",
            variable=self.set_minimize_to_tray_on_close,
        )
        self.set_minimize_tray_check.grid(
            row=10, column=0, columnspan=2, sticky="w", pady=1
        )
        minimize_tray_tip = (
            "Opt-in: when enabled, clicking the window Close (X) button hides Kyouka to the system tray "
            "instead of exiting. Use Options -> Exit Kyouka or the tray menu to quit."
        )
        register_tooltip(self.set_minimize_tray_check, minimize_tray_tip)
        settings_widgets.append(self.set_minimize_tray_check)

        self.set_bring_front_check = ttk.Checkbutton(
            right,
            text="Bring window to front when datamine finishes",
            variable=self.set_bring_to_front_on_finish,
        )
        self.set_bring_front_check.grid(
            row=11, column=0, columnspan=2, sticky="w", pady=1
        )
        bring_front_tip = (
            "Opt-in: when enabled, finishing a background datamine restores a minimized or tray-hidden "
            "window to the front and raises the completion summary. When disabled (default), Kyouka sends "
            "a tray toast and flashes the taskbar without stealing focus."
        )
        register_tooltip(self.set_bring_front_check, bring_front_tip)
        settings_widgets.append(self.set_bring_front_check)

        ttk.Separator(right, orient="horizontal").grid(
            row=12, column=0, columnspan=2, sticky="ew", pady=(4, 4)
        )
        typetree_box = ttk.Frame(right, style="Card.TFrame")
        typetree_box.grid(row=13, column=0, columnspan=2, sticky="ew")
        typetree_box.columnconfigure(1, weight=1)
        self.typetree_label = ttk.Label(
            typetree_box, text="TypeTree / DummyDll:", style="Card.TLabel"
        )
        self.typetree_label.grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.set_typetree_entry = ttk.Entry(
            typetree_box, textvariable=self.set_typetree_path, width=18
        )
        self.set_typetree_entry.grid(row=0, column=1, sticky="ew")
        typetree_btns = ttk.Frame(typetree_box, style="Card.TFrame")
        typetree_btns.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.btn_browse_typetree_file = ttk.Button(
            typetree_btns,
            text="Browse File...",
            width=12,
            command=on_browse_typetree_file,
        )
        self.btn_browse_typetree_file.grid(row=0, column=0, sticky="w", padx=(0, 4))
        self.btn_browse_typetree_folder = ttk.Button(
            typetree_btns,
            text="Browse Folder...",
            width=14,
            command=on_browse_typetree_folder,
        )
        self.btn_browse_typetree_folder.grid(row=0, column=1, sticky="w", padx=(0, 4))
        self.btn_clear_typetree = ttk.Button(
            typetree_btns,
            text="Clear",
            width=6,
            command=on_clear_typetree_path,
        )
        self.btn_clear_typetree.grid(row=0, column=2, sticky="w")

        btn_save_row = ttk.Frame(self.frame, style="Card.TFrame", padding=(6, 4))
        btn_save_row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.btn_save_settings = ttk.Button(
            btn_save_row,
            text="Save Settings to kyouka_config.json",
            style="Primary.TButton",
            command=on_save_settings,
        )
        self.btn_save_settings.pack(side="left", padx=(0, 8))
        self.btn_reset_settings = ttk.Button(
            btn_save_row,
            text="Reset to Defaults",
            command=on_reset_settings,
        )
        self.btn_reset_settings.pack(side="left")

        output_tip = (
            "Root folder where downloaded raw CDN files, manifests, Delta state, and extracted/converted derivatives are stored."
        )
        audio_codec_tip = (
            "Optional explicit path to the Audio Codec executable (vgmstream-cli) used to convert .awb audio to .wav. "
            "Leave blank to auto-detect from PATH or the application directory."
        )
        video_codec_tip = (
            "Optional explicit path to the Video Codec executable (UsmToolkit) used to convert .usm cutscenes to .mp4. "
            "Leave blank to auto-detect from bundled usmtoolkit/ or PATH. "
            "ADX-audio .usm files also require vgmstream\\test.exe beside UsmToolkit.exe "
            "(copy vgmstream-cli.exe to vgmstream\\test.exe if missing)."
        )
        auto_detect_tip = (
            "Probe bundled directories and system PATH for Audio Codec (vgmstream-cli) and Video Codec (UsmToolkit) "
            "executable files (file presence check only), populating blank fields while preserving any valid custom override."
        )
        version_tip = (
            "Pin a specific game TruthVersion number, or enter 'auto' to detect the latest published CDN TruthVersion at startup."
        )
        mode_tip = (
            "⚠️ Default Existing File Mode for downloads: skip verifies size/MD5, skip_any trusts any non-empty local file, "
            "and redownload always fetches and replaces."
        )
        img_fmt_tip = (
            "Target image file format (.png, .webp, or .jpg) used when extracting Texture2D and Sprite images from AssetBundles."
        )
        save_settings_tip = (
            "Validate paths, worker limits, and Master DB source, then persist all Settings tab values to kyouka_config.json."
        )
        reset_settings_tip = (
            "⚠️ Restore default application settings and save them to kyouka_config.json. Downloaded assets on disk are not deleted."
        )
        typetree_tip = (
            "Opt-in read-only TypeTree JSON file/folder or DummyDll folder/file for stripped Unity MonoBehaviours. "
            "Leave blank to use default built-in inspection without TypeTree generation. Changing or clearing this path re-indexes cached bundle scans."
        )
        typetree_file_tip = (
            "Browse for a canonical TypeTree .json file or a single DummyDll .dll file (read-only)."
        )
        typetree_folder_tip = (
            "Browse for a folder containing canonical TypeTree .json files or non-recursive DummyDll .dll files (read-only)."
        )
        typetree_clear_tip = (
            "Clear the TypeTree / DummyDll path to restore default built-in inspection on Save Settings."
        )

        explicit_pairs: list[tuple[tk.Misc, str]] = [
            (out_dir_label, output_tip),
            (self.set_output_dir_entry, output_tip),
            (
                self.btn_browse_output_dir,
                "Choose the root Output Folder using a directory picker. Saved when you click Save Settings.",
            ),
            (self.audio_codec_label, audio_codec_tip),
            (self.set_vgm_entry, audio_codec_tip),
            (
                self.btn_browse_vgm,
                "Browse for a custom vgmstream-cli executable for Audio (.awb -> .wav) conversion.",
            ),
            (self.video_codec_label, video_codec_tip),
            (self.set_usm_entry, video_codec_tip),
            (
                self.btn_browse_usm,
                "Browse for a custom UsmToolkit executable for Video (.usm -> .mp4) conversion.",
            ),
            (self.btn_auto_detect_codecs, auto_detect_tip),
            (version_lbl, version_tip),
            (self.set_version_entry, version_tip),
            (db_provider_lbl, db_provider_tip),
            (self.master_db_source_combo, db_provider_tip),
            (db_url_lbl, db_url_tip),
            (self.master_db_custom_url_entry, db_url_tip),
            (mode_lbl, mode_tip),
            (self.set_mode_combo, mode_tip),
            (img_fmt_lbl, img_fmt_tip),
            (self.set_img_fmt_combo, img_fmt_tip),
            (self.typetree_label, typetree_tip),
            (self.set_typetree_entry, typetree_tip),
            (self.btn_browse_typetree_file, typetree_file_tip),
            (self.btn_browse_typetree_folder, typetree_folder_tip),
            (self.btn_clear_typetree, typetree_clear_tip),
            (self.btn_save_settings, save_settings_tip),
            (self.btn_reset_settings, reset_settings_tip),
        ]
        for widget, tip in explicit_pairs:
            register_tooltip(widget, tip)
        settings_widgets.extend(
            [
                version_lbl,
                self.set_version_entry,
                db_provider_lbl,
                self.master_db_source_combo,
                db_url_lbl,
                self.master_db_custom_url_entry,
                mode_lbl,
                self.set_mode_combo,
                img_fmt_lbl,
                self.set_img_fmt_combo,
                self.typetree_label,
                self.set_typetree_entry,
                self.btn_browse_typetree_file,
                self.btn_browse_typetree_folder,
                self.btn_clear_typetree,
                self.btn_save_settings,
                self.btn_reset_settings,
            ]
        )
        self.widgets: list[tk.Misc] = settings_widgets
        self.frame.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, event: Any) -> None:
        if getattr(event, "widget", None) is self.frame:
            self.dispose()

    def update_custom_url_state(self, _event: Any = None) -> None:
        """Toggle the custom HTTPS URL input based on the selected Master DB provider."""
        apply_master_db_custom_url_state(
            self.master_db_custom_url_entry, self.set_master_db_source.get()
        )

    def dispose(self) -> None:
        """Detach codec path variable traces cleanly."""
        if self._vgm_trace_id is not None:
            try:
                self.set_vgm_path.trace_remove("write", self._vgm_trace_id)
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._vgm_trace_id = None
        if self._usm_trace_id is not None:
            try:
                self.set_usm_path.trace_remove("write", self._usm_trace_id)
            except (tk.TclError, AttributeError, ValueError):
                pass
            self._usm_trace_id = None
