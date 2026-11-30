#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pae_gui.py
==========
Dedicated desktop GUI launcher for Princess Connect! Re:Dive Asset Extractor.
Double-click `run_gui.bat` (Windows) or run `python pae_gui.py`.

Note: Only `requests` is strictly required to open the GUI. If `UnityPy` is
missing (for example on bleeding-edge Python 3.15+ without C++ Build Tools),
the GUI still opens cleanly in Download-Only / Audio-Video / Glossary mode
with a clear status badge and guidance.
"""

from __future__ import annotations

import importlib.util
import sys


def _check_core_dependencies() -> list[str]:
    missing: list[str] = []
    for pkg in ("requests",):
        if importlib.util.find_spec(pkg) is None:
            missing.append(pkg)
    return missing


def main() -> None:
    missing = _check_core_dependencies()
    if missing:
        msg = (
            "Dependensi Python inti berikut belum terpasang: "
            + ", ".join(missing)
            + "\n\nJalankan perintah berikut di terminal:\n"
            + "    python -m pip install requests Pillow\n\n"
            + "Untuk ekstraksi .unity3d, disarankan memakai Python 3.12 atau 3.13 "
            + "lalu klik dua kali 'run_gui.bat'."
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
