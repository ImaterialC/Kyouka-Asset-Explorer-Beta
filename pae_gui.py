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
import traceback


def _show_error_dialog(title: str, message: str) -> None:
    print(message, file=sys.stderr)
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(title, message)
        root.destroy()
    except Exception:
        pass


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
        _show_error_dialog("Dependensi Belum Terpasang — PAE Studio", msg)
        sys.exit(1)

    try:
        from src.gui import launch_gui

        launch_gui()
    except Exception:
        err_trace = traceback.format_exc()
        _show_error_dialog(
            "Error Menjalankan PAE Studio",
            "Terjadi kesalahan saat membuka PAE Studio GUI:\n\n" + err_trace,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
