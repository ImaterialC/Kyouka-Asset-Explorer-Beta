@echo off
setlocal
cd /d "%~dp0"

echo ========================================================
echo   PAE Studio - Princess Connect Asset Extractor (GUI)
echo ========================================================

set "PY_CMD="
where py >nul 2>&1 && set "PY_CMD=py -3"
if "%PY_CMD%"=="" (
    where python >nul 2>&1 && set "PY_CMD=python"
)

if "%PY_CMD%"=="" (
    echo [ERROR] Python 3 tidak ditemukan di PATH!
    echo Silakan install Python 3.10+ dari https://www.python.org/downloads/
    echo Pastikan mencentang "Add Python to PATH" saat instalasi.
    pause
    exit /b 1
)

echo [INFO] Memeriksa dependensi Python...
%PY_CMD% -c "import requests, UnityPy" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Memasang paket yang diperlukan dari requirements.txt...
    %PY_CMD% -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Gagal menginstall dependensi. Periksa koneksi internet Anda.
        pause
        exit /b 1
    )
)

echo [INFO] Membuka PAE Studio GUI...
%PY_CMD% pae_gui.py
if errorlevel 1 (
    echo.
    echo [ERROR] Aplikasi ditutup dengan kode error %ERRORLEVEL%.
    pause
)
endlocal
