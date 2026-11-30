@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

set "PY_CMD="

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
    pause
    exit /b 1
)

!PY_CMD! -c "import requests, PIL" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Memasang paket inti (requests, Pillow)...
    !PY_CMD! -m pip install "requests>=2.31.0" "Pillow>=10.0.0"
)

!PY_CMD! -c "import UnityPy" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Memasang UnityPy...
    !PY_CMD! -m pip install "UnityPy>=1.10.18"
    if errorlevel 1 (
        echo [PERINGATAN] UnityPy gagal dipasang (gunakan Python 3.12/3.13 untuk ekstraksi .unity3d).
        echo Melanjutkan CLI dalam mode Download Mentah...
    )
)

!PY_CMD! priconne_asset_extractor.py --cli
pause
endlocal
