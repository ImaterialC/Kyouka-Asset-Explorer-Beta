#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pae_gui.py
==========
Dedicated desktop GUI launcher for Kyouka Asset Explorer Beta.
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
            "The following required Python packages are missing: "
            + ", ".join(missing)
            + "\n\nRun the following command in a terminal:\n"
            + "    python -m pip install requests Pillow\n\n"
            + "For .unity3d extraction, Python 3.12 or 3.13 is recommended "
            + "lalu klik dua kali 'run_gui.bat'."
        )
        _show_error_dialog("Missing Dependencies — Kyouka Asset Explorer", msg)
        sys.exit(1)

    try:
        from src.gui import launch_gui

        launch_gui()
    except Exception:
        err_trace = traceback.format_exc()
        _show_error_dialog(
            "Kyouka Asset Explorer Startup Error",
            "An error occurred while opening the Kyouka Asset Explorer GUI:\n\n" + err_trace,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
