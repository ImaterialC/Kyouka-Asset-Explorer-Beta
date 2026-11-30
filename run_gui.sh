#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

PY_CMD=""
if command -v python3 >/dev/null 2>&1; then
  PY_CMD="python3"
elif command -v python >/dev/null 2>&1; then
  PY_CMD="python"
else
  echo "[ERROR] Python 3 tidak ditemukan. Install Python 3.10+ terlebih dahulu."
  exit 1
fi

if ! "$PY_CMD" -c "import requests, UnityPy" >/dev/null 2>&1; then
  echo "[INFO] Memasang paket yang diperlukan dari requirements.txt..."
  "$PY_CMD" -m pip install -r requirements.txt
fi

exec "$PY_CMD" pae_gui.py "$@"
