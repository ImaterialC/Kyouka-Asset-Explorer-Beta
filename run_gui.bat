@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

echo ========================================================
echo   PAE Studio - Princess Connect Asset Extractor (GUI)
echo ========================================================

set "PY_CMD="

REM 1) Cek apakah ada Python 3.10-3.14 atau default yang SUDAH lengkap (requests + UnityPy)
where py >nul 2>&1
if not errorlevel 1 (
    for %%V in (3.12 3.13 3.11 3.14 3.10) do (
        if "!PY_CMD!"=="" (
            py -%%V -c "import requests, UnityPy" >nul 2>&1
            if not errorlevel 1 set "PY_CMD=py -%%V"
        )
    )
)
if "!PY_CMD!"=="" (
    where python >nul 2>&1
    if not errorlevel 1 (
        python -c "import requests, UnityPy" >nul 2>&1
        if not errorlevel 1 set "PY_CMD=python"
    )
)

REM 2) Jika belum ada yang lengkap, utamakan Python 3.10-3.14 (punya prebuilt wheel UnityPy/lz4)
if "!PY_CMD!"=="" (
    where py >nul 2>&1
    if not errorlevel 1 (
        for %%V in (3.12 3.13 3.11 3.14 3.10) do (
            if "!PY_CMD!"=="" (
                py -%%V -V >nul 2>&1
                if not errorlevel 1 set "PY_CMD=py -%%V"
            )
        )
    )
)

REM 3) Fallback ke Python 3 default yang tersedia di sistem
if "!PY_CMD!"=="" (
    where py >nul 2>&1
    if not errorlevel 1 set "PY_CMD=py -3"
)
if "!PY_CMD!"=="" (
    where python >nul 2>&1
    if not errorlevel 1 set "PY_CMD=python"
)

if "!PY_CMD!"=="" (
    echo [ERROR] Python 3 tidak ditemukan di PATH!
    echo Silakan install Python 3.12 atau 3.13 dari https://www.python.org/downloads/
    echo Pastikan mencentang "Add Python to PATH" saat instalasi.
    pause
    exit /b 1
)

set "PY_VER=unknown"
for /f "delims=" %%I in ('!PY_CMD! -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')"') do set "PY_VER=%%I"
echo [INFO] Menggunakan Python !PY_VER! (!PY_CMD!)

REM 4) Pasang paket inti wajib (requests & Pillow) — memiliki wheel untuk semua versi Python
!PY_CMD! -c "import requests, PIL" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Memasang paket inti (requests, Pillow)...
    !PY_CMD! -m pip install "requests>=2.31.0" "Pillow>=10.0.0"
    if errorlevel 1 (
        echo [ERROR] Gagal memasang paket inti. Periksa koneksi internet Anda.
        pause
        exit /b 1
    )
)

REM 5) Pasang UnityPy (opsional jika Python terlalu baru seperti 3.15+ tanpa MSVC Build Tools)
!PY_CMD! -c "import UnityPy" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Memasang UnityPy untuk ekstraksi .unity3d...
    !PY_CMD! -m pip install "UnityPy>=1.10.18"
    if errorlevel 1 (
        echo.
        echo ====================================================================
        echo [PERINGATAN] UnityPy gagal dipasang pada Python !PY_VER!.
        echo.
        echo Penyebab: Python 3.15+ belum memiliki prebuilt wheel untuk UnityPy
        echo dan lz4 di Windows, sehingga pip mencoba compile dari source yang
        echo membutuhkan Microsoft C++ Build Tools.
        echo.
        echo Solusi termudah (tanpa install C++ Build Tools):
        echo   Install Python 3.12 atau 3.13 dari https://www.python.org/downloads/
        echo   Lalu klik run_gui.bat lagi — launcher akan otomatis memilih 3.12/3.13.
        echo.
        echo PAE Studio tetap akan dibuka sekarang dalam mode Download Mentah
        echo + Browser Manifest + Glosarium + Konversi Audio/Video.
        echo ====================================================================
        echo.
        timeout /t 5 /nobreak >nul
    )
)

echo [INFO] Membuka PAE Studio GUI...
!PY_CMD! pae_gui.py
if errorlevel 1 (
    echo.
    echo [ERROR] Aplikasi ditutup dengan kode error !ERRORLEVEL!.
    pause
)
endlocal
