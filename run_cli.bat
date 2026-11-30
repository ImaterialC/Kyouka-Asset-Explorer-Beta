@echo off
setlocal
cd /d "%~dp0"

set "PY_CMD="
where py >nul 2>&1 && set "PY_CMD=py -3"
if "%PY_CMD%"=="" (
    where python >nul 2>&1 && set "PY_CMD=python"
)

if "%PY_CMD%"=="" (
    echo [ERROR] Python 3 tidak ditemukan di PATH!
    pause
    exit /b 1
)

%PY_CMD% -c "import requests, UnityPy" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Memasang paket dari requirements.txt...
    %PY_CMD% -m pip install -r requirements.txt
)

%PY_CMD% priconne_asset_extractor.py --cli
pause
endlocal
