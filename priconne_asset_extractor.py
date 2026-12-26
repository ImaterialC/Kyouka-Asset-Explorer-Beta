#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
priconne_asset_extractor.py
===========================
Main entry point for Kyouka Asset Explorer Beta.

- Default (no flags): launches the Desktop GUI (falls back to interactive CLI
  automatically if a display / Tkinter is unavailable).
- `--cli`: opens the interactive terminal menu.
- `--manifest ...`, `--retry-failed`, `--explain ...`: runs non-interactive CLI.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path


def _read_application_version_fallback() -> str:
    try:
        init_text = (Path(__file__).resolve().parent / "src" / "__init__.py").read_text(
            encoding="utf-8"
        )
        match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', init_text)
        if match:
            return match.group(1)
    except OSError:
        pass
    return "unknown"


def _ensure_requests(args: Sequence[str] = ()) -> None:
    if importlib.util.find_spec("requests") is None:
        if "--update-master-db" in args and "--json" in args:
            if hasattr(sys.stdout, "reconfigure"):
                try:
                    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
                except Exception:  # noqa: BLE001, S110
                    pass
            payload = {
                "schema_version": 1,
                "application_version": _read_application_version_fallback(),
                "status": "error",
                "updated": False,
                "provider": "official_cdb",
                "db_path": "",
                "previous_truth_version": None,
                "truth_version": None,
                "previous_sha256": None,
                "sha256": None,
                "adapter_schema_version": None,
                "adapter_contract_sha256": None,
                "table_count": None,
                "rsa_signature_status": None,
                "aes_gcm_status": None,
                "warnings": [],
                "error": (
                    "The 'requests' package is not installed. "
                    "Run: python -m pip install -r requirements.txt"
                ),
            }
            print(json.dumps(payload, ensure_ascii=False))
            sys.exit(1)
        print(
            "[ERROR] The 'requests' package is not installed.\n"
            "Run the following command first:\n"
            "  python -m pip install -r requirements.txt\n"
            "Or double-click 'run_gui.bat' on Windows.",
            file=sys.stderr,
        )
        sys.exit(1)


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    _ensure_requests(args)

    # Explicit GUI flag or zero arguments -> launch Desktop GUI with CLI fallback
    if not args or ("--gui" in args and "--update-master-db" not in args):
        try:
            from src.gui import launch_gui

            launch_gui()
            return
        except Exception as exc:
            if "--gui" in args:
                print(f"[ERROR] Unable to open the GUI: {exc}", file=sys.stderr)
                sys.exit(1)
            print(
                f"[INFO] GUI is unavailable ({exc}). Falling back to the interactive CLI...\n"
            )
            from src.cli import run_interactive

            run_interactive()
            return

    if "--cli" in args and "--update-master-db" not in args:
        args = [a for a in args if a != "--cli"]

    from src.cli import main as cli_main

    cli_main(args)


if __name__ == "__main__":
    main()
