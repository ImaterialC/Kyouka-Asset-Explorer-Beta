#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pae_gui.py
==========
Dedicated desktop GUI launcher for Princess Connect! Re:Dive Asset Extractor.
Double-click `run_gui.bat` (Windows) or run `python pae_gui.py`.
"""

from __future__ import annotations

import importlib.util
import sys


def _check_dependencies() -> list[str]:
    missing: list[str] = []
    for pkg in ("requests", "UnityPy"):
        if importlib.util.find_spec(pkg) is None:
            missing.append(pkg)
    return missing


def main() -> None:
    missing = _check_dependencies()
    if missing:
        msg = (
            "Dependensi Python berikut belum terpasang: "
            + ", ".join(missing)
            + "\n\nJalankan perintah berikut di terminal:\n"
            + "    python -m pip install -r requirements.txt\n\n"
            + "Atau klik dua kali file 'run_gui.bat' (Windows) untuk instalasi otomatis."
        )
        try:
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("Dependensi Belum Terpasang — PAE Studio", msg)
            root.destroy()
        except Exception:
            print(msg, file=sys.stderr)
        sys.exit(1)

    from src.gui import launch_gui

    launch_gui()


if __name__ == "__main__":
    main()
