@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

echo ========================================================
echo   PAE Studio - Princess Connect Asset Extractor [GUI]
echo ========================================================

set "PY_CMD="

REM 1. Cari Python 3.10-3.14 yang sudah punya requests + UnityPy
where py >nul 2>&1
if errorlevel 1 goto :check_default_ready
for %%V in (3.12 3.13 3.11 3.14 3.10) do (
    if "!PY_CMD!"=="" (
        py -%%V -c "import requests, UnityPy" >nul 2>&1
        if not errorlevel 1 set "PY_CMD=py -%%V"
    )
)
if not "!PY_CMD!"=="" goto :found_python

:check_default_ready
python -c "import requests, UnityPy" >nul 2>&1
if not errorlevel 1 set "PY_CMD=python"
if not "!PY_CMD!"=="" goto :found_python

REM 2. Pilih Python 3.10-3.14 terlebih dahulu agar UnityPy/lz4 punya wheel
where py >nul 2>&1
if errorlevel 1 goto :fallback_python
for %%V in (3.12 3.13 3.11 3.14 3.10) do (
    if "!PY_CMD!"=="" (
        py -%%V -V >nul 2>&1
        if not errorlevel 1 set "PY_CMD=py -%%V"
    )
)
if not "!PY_CMD!"=="" goto :found_python

:fallback_python
REM 3. Fallback ke Python 3 default sistem
py -3 -V >nul 2>&1
if not errorlevel 1 set "PY_CMD=py -3"
if not "!PY_CMD!"=="" goto :found_python

python -V >nul 2>&1
if not errorlevel 1 set "PY_CMD=python"
if not "!PY_CMD!"=="" goto :found_python

echo [ERROR] Python 3 tidak ditemukan di PATH!
echo Silakan install Python 3.12 atau 3.13 dari https://www.python.org/downloads/
echo Pastikan mencentang "Add Python to PATH" saat instalasi.
pause
exit /b 1

:found_python
set "PY_VER=unknown"
for /f "tokens=2" %%I in ('!PY_CMD! -V 2^>^&1') do set "PY_VER=%%I"
echo [INFO] Menggunakan Python !PY_VER! [!PY_CMD!]

REM 4. Pastikan paket inti requests dan Pillow terpasang
!PY_CMD! -c "import requests, PIL" >nul 2>&1
if not errorlevel 1 goto :check_unitypy

echo [INFO] Memasang paket inti: requests dan Pillow...
!PY_CMD! -m pip install "requests>=2.31.0" "Pillow>=10.0.0"
if errorlevel 1 goto :core_install_failed
goto :check_unitypy

:core_install_failed
echo [ERROR] Gagal memasang paket inti [requests / Pillow].
echo Periksa koneksi internet atau jalankan: !PY_CMD! -m pip install requests Pillow
pause
exit /b 1

:check_unitypy
REM 5. Cek / pasang UnityPy - jika gagal di Python 3.15+, GUI tetap dibuka
!PY_CMD! -c "import UnityPy" >nul 2>&1
if not errorlevel 1 goto :launch_app

echo [INFO] Memasang UnityPy untuk ekstraksi .unity3d...
!PY_CMD! -m pip install "UnityPy>=1.10.18"
if not errorlevel 1 goto :launch_app

echo.
echo ====================================================================
echo [PERINGATAN] UnityPy gagal dipasang pada Python !PY_VER!.
echo.
echo Penyebab: Python 3.15+ belum punya prebuilt wheel UnityPy dan lz4
echo di Windows, sehingga pip butuh Microsoft C++ Build Tools.
echo.
echo Solusi termudah tanpa C++ Build Tools:
echo   Install Python 3.12 atau 3.13 dari https://www.python.org/downloads/
echo   Lalu jalankan run_gui.bat lagi - launcher otomatis memilih 3.12/3.13.
echo.
echo PAE Studio tetap akan dibuka sekarang dalam mode Download Mentah
echo + Browser Manifest + Glosarium + Konversi Audio/Video.
echo ====================================================================
echo.

:launch_app
echo [INFO] Membuka PAE Studio GUI...
!PY_CMD! pae_gui.py
set "APP_EXIT=!ERRORLEVEL!"
if not "!APP_EXIT!"=="0" (
    echo.
    echo [ERROR] Aplikasi ditutup dengan kode error !APP_EXIT!.
    pause
)
endlocal
