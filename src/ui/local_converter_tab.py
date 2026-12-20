"""Decoupled offline Converter tab controller and immutable request snapshot.

Must remain free of ``src.gui``, ``src.config``, ``src.dataminer``, ``PIL``,
and ``pystray`` imports (including type-only imports). All side effects outside
the tab's own widgets flow through explicit callbacks.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Mapping, Sequence

from .palette import COLORS

LOCAL_ASSET_FILETYPES: tuple[tuple[str, str], ...] = (
    ("Game Raw Assets", "*.unity3d *.awb *.usm"),
    ("Unity AssetBundle", "*.unity3d"),
    ("Audio Archive", "*.awb"),
    ("Criware Video", "*.usm"),
    ("All Files", "*.*"),
)

CLEAR_LIST_TOOLTIP = (
    "⚠️ Remove the selected local conversion queue. This does not delete source files."
)
OVERWRITE_TOOLTIP = (
    "⚠️ Replace existing converted files. Local source files are always kept."
)

EMPTY_LIST_TITLE = "Empty List"
EMPTY_LIST_MESSAGE = "Add at least one file or folder first."

_CONVERSION_OPTION_SPECS: tuple[tuple[str, str, bool], ...] = (
    ("convert_images", "Images (.png/.webp)", True),
    ("convert_storydata", "Storydata (.json)", True),
    ("convert_text", "TextAssets (.txt)", True),
    ("convert_spine", "Spine (.cysp)", False),
    ("convert_audio", "Audio (.awb -> .wav)", True),
    ("convert_video", "Video (.usm -> .mp4)", False),
)


@dataclass(frozen=True)
class LocalConvertRequest:
    """Immutable snapshot emitted when the user submits offline conversion."""

    paths: tuple[Path, ...]
    file_filter: str
    overwrite: bool
    convert_images: bool
    convert_storydata: bool
    convert_text: bool
    convert_spine: bool
    convert_audio: bool
    convert_video: bool


def _default_pick_files() -> Sequence[str]:
    return filedialog.askopenfilenames(
        title="Select Raw Asset Files",
        filetypes=list(LOCAL_ASSET_FILETYPES),
    )


def _default_pick_folder() -> str:
    return filedialog.askdirectory(
        title="Select a folder containing .unity3d / .awb / .usm files"
    )


def _default_notify_empty(title: str, message: str) -> None:
    messagebox.showinfo(title, message)


class LocalConverterTab:
    """Owns the offline Converter tab widgets, local path queue, and 8 Tk vars."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        on_submit: Callable[[LocalConvertRequest], None],
        register_tooltip: Callable[[tk.Misc, str], None] | None = None,
        colors: Mapping[str, str] = COLORS,
        pick_files: Callable[[], Sequence[str]] | None = None,
        pick_folder: Callable[[], str] | None = None,
        notify_empty: Callable[[str, str], None] | None = None,
    ) -> None:
        self._on_submit = on_submit
        self._pick_files = pick_files
        self._pick_folder = pick_folder
        self._notify_empty = notify_empty
        self._paths: list[Path] = []

        self.frame = ttk.Frame(parent, padding=10)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(1, weight=1)

        info = ttk.LabelFrame(
            self.frame,
            text="Convert existing raw files (.unity3d, .awb, .usm) locally without an internet connection",
            padding=10,
        )
        info.grid(row=0, column=0, sticky="ew")
        info.columnconfigure(0, weight=1)

        btn_bar = ttk.Frame(info, style="Card.TFrame")
        btn_bar.grid(row=0, column=0, sticky="ew")

        self.btn_add_files = ttk.Button(
            btn_bar, text="Add Files...", command=self.add_files
        )
        self.btn_add_files.grid(row=0, column=0, padx=(0, 6))

        self.btn_add_folder = ttk.Button(
            btn_bar, text="Add Folder...", command=self.add_folder
        )
        self.btn_add_folder.grid(row=0, column=1, padx=(0, 6))

        self.btn_clear = ttk.Button(
            btn_bar, text="Clear List", command=self.clear_files
        )
        self.btn_clear.grid(row=0, column=2)
        if register_tooltip is not None:
            register_tooltip(self.btn_clear, CLEAR_LIST_TOOLTIP)

        list_frame = ttk.Frame(self.frame)
        list_frame.grid(row=1, column=0, sticky="nsew", pady=8)
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)

        self.listbox = tk.Listbox(
            list_frame,
            bg=colors["input_bg"],
            fg=colors["text"],
            selectbackground=colors["accent"],
            relief="flat",
        )
        scroll = ttk.Scrollbar(
            list_frame, orient="vertical", command=self.listbox.yview
        )
        self.listbox.configure(yscrollcommand=scroll.set)
        self.listbox.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

        opt = ttk.LabelFrame(self.frame, text="Local Conversion Options", padding=10)
        opt.grid(row=2, column=0, sticky="ew")
        opt.columnconfigure(1, weight=1)

        ttk.Label(opt, text="File Name Filter (optional):", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        self.filter_var = tk.StringVar()
        self.filter_entry = ttk.Entry(opt, textvariable=self.filter_var)
        self.filter_entry.grid(row=0, column=1, sticky="ew")

        self.overwrite_var = tk.BooleanVar(value=False)
        self.overwrite_check = ttk.Checkbutton(
            opt,
            text="Overwrite existing converted files",
            variable=self.overwrite_var,
        )
        self.overwrite_check.grid(row=0, column=2, padx=(12, 0))
        if register_tooltip is not None:
            register_tooltip(self.overwrite_check, OVERWRITE_TOOLTIP)

        chk_row = ttk.Frame(opt, style="Card.TFrame")
        chk_row.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 8))

        self.conversion_vars: dict[str, tk.BooleanVar] = {}
        self.conversion_checks: dict[str, ttk.Checkbutton] = {}
        for field_name, label, default in _CONVERSION_OPTION_SPECS:
            var = tk.BooleanVar(value=default)
            check = ttk.Checkbutton(chk_row, text=label, variable=var)
            check.pack(side="left", padx=(0, 12))
            self.conversion_vars[field_name] = var
            self.conversion_checks[field_name] = check

        self.btn_run = ttk.Button(
            opt,
            text="Start Offline Conversion",
            style="Primary.TButton",
            command=self.submit,
        )
        self.btn_run.grid(row=2, column=0, sticky="w")

    @property
    def paths(self) -> tuple[Path, ...]:
        """Read-only copy of the currently queued local paths."""
        return tuple(self._paths)

    def add_files(self) -> None:
        picker = self._pick_files if self._pick_files is not None else _default_pick_files
        for p_str in picker():
            p = Path(p_str)
            if p not in self._paths:
                self._paths.append(p)
                self.listbox.insert("end", str(p))

    def add_folder(self) -> None:
        picker = self._pick_folder if self._pick_folder is not None else _default_pick_folder
        folder = picker()
        if folder:
            p = Path(folder)
            if p not in self._paths:
                self._paths.append(p)
                self.listbox.insert("end", f"[FOLDER] {p}")

    def clear_files(self) -> None:
        self._paths.clear()
        self.listbox.delete(0, "end")

    def build_request(self) -> LocalConvertRequest:
        """Capture an immutable snapshot of queued paths and current options."""
        return LocalConvertRequest(
            paths=tuple(self._paths),
            file_filter=self.filter_var.get().strip(),
            overwrite=bool(self.overwrite_var.get()),
            convert_images=bool(self.conversion_vars["convert_images"].get()),
            convert_storydata=bool(self.conversion_vars["convert_storydata"].get()),
            convert_text=bool(self.conversion_vars["convert_text"].get()),
            convert_spine=bool(self.conversion_vars["convert_spine"].get()),
            convert_audio=bool(self.conversion_vars["convert_audio"].get()),
            convert_video=bool(self.conversion_vars["convert_video"].get()),
        )

    def submit(self) -> bool:
        """Validate non-empty queue and emit an immutable request via callback."""
        if not self._paths:
            notify = self._notify_empty if self._notify_empty is not None else _default_notify_empty
            notify(EMPTY_LIST_TITLE, EMPTY_LIST_MESSAGE)
            return False
        self._on_submit(self.build_request())
        return True
