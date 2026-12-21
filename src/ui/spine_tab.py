"""Widgets and local input validation for the Spine builder tab."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from src.glossary import decode_unit_id


class SpineTab:
    """Own the Spine tab's Unit ID input and validation."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        on_download_dependencies: Callable[[int], None],
        on_build_skeleton: Callable[[int], None],
        warn_invalid: Callable[[str, str], None] | None = None,
    ) -> None:
        self.frame = ttk.Frame(parent, padding=10)
        self.frame.columnconfigure(0, weight=1)

        card = ttk.LabelFrame(
            self.frame,
            text="Build Spine2D (.cysp → .skel) animation files for chibi characters",
            padding=14,
        )
        card.grid(row=0, column=0, sticky="ew")
        card.columnconfigure(1, weight=1)

        ttk.Label(card, text="6-Digit Unit ID:", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=4
        )
        self.unit_var = tk.StringVar(master=self.frame, value="100111")
        self.unit_var.trace_add("write", lambda *_: self.update_hint())
        ttk.Entry(card, textvariable=self.unit_var, width=20).grid(
            row=0, column=1, sticky="w", pady=4
        )

        self.hint_var = tk.StringVar(master=self.frame)
        ttk.Label(card, textvariable=self.hint_var, style="Muted.TLabel").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(2, 12)
        )
        self.update_hint()

        steps = ttk.Frame(card, style="Card.TFrame")
        steps.grid(row=2, column=0, columnspan=2, sticky="w")
        self.btn_download_dependencies = ttk.Button(
            steps,
            text="Step 1: Download Required Spine Assets (000000 + common + unit)",
            command=lambda: self._submit(on_download_dependencies),
        )
        self.btn_download_dependencies.pack(side="left", padx=(0, 10))
        self.btn_build_skeleton = ttk.Button(
            steps,
            text="Step 2: Build .skel File",
            style="Primary.TButton",
            command=lambda: self._submit(on_build_skeleton),
        )
        self.btn_build_skeleton.pack(side="left")

        ttk.Label(
            card,
            text=(
                "The Master DB is checked and updated from your configured Master DB provider (Official Direct CDN 0003.cdb by default) when the builder first needs it. "
                "It is stored beside the application, separate from the asset output folder, and validated before activation. "
                "The current .skel builder reads unit_data and unit_enemy_data. "
                "Output: a/spine/sdnormal/spine_<unit_id>/<unit_id>.skel."
            ),
            style="Muted.TLabel",
            wraplength=820,
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(12, 0))

        self._warn_invalid = warn_invalid

    def _submit(self, callback: Callable[[int], None]) -> None:
        uid = self.validate_unit_id()
        if uid is not None:
            callback(uid)

    def update_hint(self) -> None:
        uid = self.unit_var.get().strip()
        if uid.isdigit() and len(uid) == 6:
            self.hint_var.set(f"Unit Info: {decode_unit_id(uid)}")
        else:
            self.hint_var.set("Enter a 6-digit Unit ID (for example, 100111 for Hiyori).")

    def validate_unit_id(self) -> int | None:
        uid = self.unit_var.get().strip()
        if not uid.isdigit() or len(uid) != 6:
            (self._warn_invalid or messagebox.showwarning)(
                "Invalid Unit ID",
                "Unit ID must contain exactly 6 digits (for example, 100111).",
            )
            return None
        return int(uid)

