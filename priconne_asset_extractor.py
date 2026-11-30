#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
priconne_asset_extractor.py
===========================
Main entry point for Princess Connect! Re:Dive Asset Extractor (PAE Studio).

- Default (no flags): launches the Desktop GUI (falls back to interactive CLI
  automatically if a display / Tkinter is unavailable).
- `--cli`: opens the interactive terminal menu.
- `--manifest ...`, `--retry-failed`, `--explain ...`: runs non-interactive CLI.
"""

from __future__ import annotations

import importlib.util
import sys


def _ensure_requests() -> None:
    if importlib.util.find_spec("requests") is None:
        print(
            "[ERROR] Paket 'requests' belum terpasang.\n"
            "Jalankan perintah berikut terlebih dahulu:\n"
            "  python -m pip install -r requirements.txt\n"
            "Atau klik dua kali 'run_gui.bat' di Windows.",
            file=sys.stderr,
        )
        sys.exit(1)


def main(argv: list[str] | None = None) -> None:
    _ensure_requests()
    args = list(sys.argv[1:] if argv is None else argv)

    # Explicit GUI flag or zero arguments -> launch Desktop GUI with CLI fallback
    if not args or "--gui" in args:
        try:
            from src.gui import launch_gui

            launch_gui()
            return
        except Exception as exc:
            if "--gui" in args:
                print(f"[ERROR] Gagal membuka GUI: {exc}", file=sys.stderr)
                sys.exit(1)
            print(
                f"[INFO] GUI tidak tersedia ({exc}). Beralih ke mode CLI interaktif...\n"
            )
            from src.cli import run_interactive

            run_interactive()
            return

    if "--cli" in args:
        args = [a for a in args if a != "--cli"]

    from src.cli import main as cli_main

    cli_main(args)


if __name__ == "__main__":
    main()
