@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

echo ========================================================
echo   PAE Studio - Princess Connect Asset Extractor [CLI]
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
pause
exit /b 1

:found_python
set "PY_VER=unknown"
for /f "tokens=2" %%I in ('!PY_CMD! -V 2^>^&1') do set "PY_VER=%%I"
echo [INFO] Menggunakan Python !PY_VER! [!PY_CMD!]

!PY_CMD! -c "import requests, PIL" >nul 2>&1
if not errorlevel 1 goto :check_unitypy

echo [INFO] Memasang paket inti: requests dan Pillow...
!PY_CMD! -m pip install "requests>=2.31.0" "Pillow>=10.0.0"
if errorlevel 1 goto :core_install_failed
goto :check_unitypy

:core_install_failed
echo [ERROR] Gagal memasang paket inti [requests / Pillow].
pause
exit /b 1

:check_unitypy
!PY_CMD! -c "import UnityPy" >nul 2>&1
if not errorlevel 1 goto :launch_cli

echo [INFO] Memasang UnityPy...
!PY_CMD! -m pip install "UnityPy>=1.10.18"
if not errorlevel 1 goto :launch_cli
echo [PERINGATAN] UnityPy gagal dipasang - disarankan Python 3.12/3.13 untuk ekstraksi .unity3d.
echo Melanjutkan CLI dalam mode Download Mentah...

:launch_cli
!PY_CMD! priconne_asset_extractor.py --cli
pause
endlocal
