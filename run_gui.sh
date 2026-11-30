#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

PY_CMD=""
for candidate in python3.12 python3.13 python3.11 python3.14 python3.10 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1; then
    if "$candidate" -c "import requests, UnityPy" >/dev/null 2>&1; then
      PY_CMD="$candidate"
      break
    fi
  fi
done

if [ -z "$PY_CMD" ]; then
  for candidate in python3.12 python3.13 python3.11 python3.14 python3.10 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
      PY_CMD="$candidate"
      break
    fi
  done
fi

if [ -z "$PY_CMD" ]; then
  echo "[ERROR] Python 3 tidak ditemukan. Install Python 3.12 atau 3.13 terlebih dahulu."
  exit 1
fi

echo "[INFO] Menggunakan $PY_CMD ($("$PY_CMD" -V 2>&1))"

if ! "$PY_CMD" -c "import requests, PIL" >/dev/null 2>&1; then
  echo "[INFO] Memasang paket inti (requests, Pillow)..."
  "$PY_CMD" -m pip install "requests>=2.31.0" "Pillow>=10.0.0"
fi

if ! "$PY_CMD" -c "import UnityPy" >/dev/null 2>&1; then
  echo "[INFO] Memasang UnityPy..."
  if ! "$PY_CMD" -m pip install "UnityPy>=1.10.18"; then
    echo "[PERINGATAN] UnityPy gagal dipasang (disarankan Python 3.12/3.13). Membuka PAE Studio dalam mode Download Mentah..."
  fi
fi

exec "$PY_CMD" pae_gui.py "$@"
