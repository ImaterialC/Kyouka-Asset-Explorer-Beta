@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

echo ========================================================
echo   PriconneRe:TL - Kyouka: Asset Explorer [GUI]
echo ========================================================

set "PY_CMD="
set "FAST_READY=0"

REM 1. Fast path: find Python 3.10-3.14 with package specs present (no heavy UnityPy import)
where py >nul 2>&1
if errorlevel 1 goto :check_default_ready
for %%V in (3.12 3.13 3.11 3.14 3.10) do (
    if "!PY_CMD!"=="" (
        py -%%V -c "import importlib.util as u; raise SystemExit(0 if (u.find_spec('requests') and u.find_spec('PIL') and u.find_spec('UnityPy')) else 1)" >nul 2>&1
        if not errorlevel 1 (
            set "PY_CMD=py -%%V"
            set "FAST_READY=1"
        )
    )
)
if "!FAST_READY!"=="1" goto :launch_app

:check_default_ready
python -c "import importlib.util as u; raise SystemExit(0 if (u.find_spec('requests') and u.find_spec('PIL') and u.find_spec('UnityPy')) else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=python"
    set "FAST_READY=1"
    goto :launch_app
)

REM 2. Prefer Python 3.10-3.14 so UnityPy/lz4 can use prebuilt wheels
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
REM 3. Fall back to the system default Python 3
py -3 -V >nul 2>&1
if not errorlevel 1 set "PY_CMD=py -3"
if not "!PY_CMD!"=="" goto :found_python

python -V >nul 2>&1
if not errorlevel 1 set "PY_CMD=python"
if not "!PY_CMD!"=="" goto :found_python

echo [ERROR] Python 3 was not found on PATH!
echo Please install Python 3.12 or 3.13 from https://www.python.org/downloads/
echo Make sure to check "Add Python to PATH" during installation.
pause
exit /b 1

:found_python
set "PY_VER=unknown"
for /f "tokens=2" %%I in ('!PY_CMD! -V 2^>^&1') do set "PY_VER=%%I"
echo [INFO] Using Python !PY_VER! [!PY_CMD!]

REM 4. Ensure the core requests and Pillow packages are installed
!PY_CMD! -c "import importlib.util as u; raise SystemExit(0 if (u.find_spec('requests') and u.find_spec('PIL')) else 1)" >nul 2>&1
if not errorlevel 1 goto :check_unitypy

echo [INFO] Installing core packages: requests and Pillow...
!PY_CMD! -m pip install "requests>=2.31.0" "Pillow>=10.0.0"
if errorlevel 1 goto :core_install_failed
goto :check_unitypy

:core_install_failed
echo [ERROR] Unable to install core packages [requests / Pillow].
echo Check your internet connection or run: !PY_CMD! -m pip install requests Pillow
pause
exit /b 1

:check_unitypy
REM 5. Check/install UnityPy - the GUI still opens if this fails on Python 3.15+
!PY_CMD! -c "import importlib.util as u; raise SystemExit(0 if u.find_spec('UnityPy') else 1)" >nul 2>&1
if not errorlevel 1 goto :launch_app

echo [INFO] Installing UnityPy for .unity3d extraction...
!PY_CMD! -m pip install "UnityPy>=1.10.18"
if errorlevel 1 goto :unitypy_install_failed
!PY_CMD! -c "import UnityPy" >nul 2>&1
if not errorlevel 1 goto :launch_app

:unitypy_install_failed

echo.
echo ====================================================================
echo [WARNING] UnityPy could not be installed/imported on Python !PY_VER!.
echo.
echo Reason: Python 3.15+ may not have prebuilt UnityPy and lz4 wheels yet
echo on Windows, so pip may require Microsoft C++ Build Tools.
echo.
echo Easiest solution without C++ Build Tools:
echo   Install Python 3.12 or 3.13 from https://www.python.org/downloads/
echo   Then run run_gui.bat again - the launcher automatically selects 3.12/3.13.
echo.
echo Kyouka Asset Explorer will now open in Raw Download mode
echo + Manifest Browser + Glossary + Audio/Video Conversion.
echo ====================================================================
echo.

:launch_app
echo [INFO] Launching Kyouka: Asset Explorer GUI [!PY_CMD!]...
!PY_CMD! kyouka_asset_explorer.py --gui
set "APP_EXIT=!ERRORLEVEL!"
if not "!APP_EXIT!"=="0" (
    echo.
    echo [ERROR] Application exited with error code !APP_EXIT!.
    pause
)
endlocal
