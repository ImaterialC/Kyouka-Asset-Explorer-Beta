@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Kyouka Bundle Renamer (Canonical Plugin Naming + Revert)

set "TARGET="
set "CLI_MODE="

:PARSE_ARGS
if "%~1"=="" goto :ARGS_DONE
if /i "%~1"=="--revert" (set "CLI_MODE=4"& shift& goto :PARSE_ARGS)
if /i "%~1"=="/revert"  (set "CLI_MODE=4"& shift& goto :PARSE_ARGS)
if /i "%~1"=="-r"       (set "CLI_MODE=4"& shift& goto :PARSE_ARGS)
if /i "%~1"=="--auto"   (set "CLI_MODE=1"& shift& goto :PARSE_ARGS)
if /i "%~1"=="/auto"    (set "CLI_MODE=1"& shift& goto :PARSE_ARGS)
if "%TARGET%"=="" set "TARGET=%~1"
shift
goto :PARSE_ARGS

:ARGS_DONE
if "%TARGET%"=="" goto :ASK_DIR
goto :CHECK_DIR

:ASK_DIR
echo =======================================================================
echo  Kyouka Bundle Renamer (storydata ^& lipsyncothers2 -^> Plugin Canonical)
echo =======================================================================
echo  Usage: rename_plugin_bundles.bat [--auto ^| --revert] "D:\CDN"
echo.
set /p "TARGET=Enter target folder path (or drag-and-drop, then press Enter): "

:CHECK_DIR
set "TARGET=%TARGET:"=%"
if "%TARGET%"=="" (
    echo [ERROR] Target folder path is empty.
    pause
    exit /b 1
)
if not "%TARGET:~-2%"==":\" if "%TARGET:~-1%"=="\" set "TARGET=%TARGET:~0,-1%"
if not exist "%TARGET%\" (
    echo [ERROR] Directory not found: "%TARGET%"
    pause
    exit /b 1
)

set "UNDO_LOG=%TARGET%\.kyouka_bundle_rename_undo.log"

if not "%CLI_MODE%"=="" (
    set "MODE=%CLI_MODE%"
    goto :VALIDATE_MODE
)

echo.
echo Target: "%TARGET%"
echo Select operation:
echo   [1] Auto-scan CDN root (a\storydata + a\lipsyncothers -^> canonical names)
echo   [2] Force folder as STORYDATA      (-^> storydata_^<name^>.unity3d)
echo   [3] Force folder as LIPSYNCOTHERS2 (-^> lipsyncothers_lipsync_^<name^>.unity3d)
echo   [4] REVERT (Exact Undo from .kyouka_bundle_rename_undo.log)
echo   [5] REVERT (Manual prefix strip: remove storydata_ / lipsyncothers_)
echo.
set /p "MODE=Choice [1-5]: "

:VALIDATE_MODE
if "%MODE%"=="1" goto :RUN_PREVIEW
if "%MODE%"=="2" goto :RUN_PREVIEW
if "%MODE%"=="3" goto :RUN_PREVIEW
if "%MODE%"=="4" goto :CHECK_UNDO_LOG
if "%MODE%"=="5" goto :RUN_PREVIEW
echo [ERROR] Invalid choice: "%MODE%"
pause
exit /b 1

:CHECK_UNDO_LOG
if not exist "%UNDO_LOG%" (
    echo [ERROR] Undo log not found: "%UNDO_LOG%"
    echo         Run a rename first, or use option [5] for manual prefix strip.
    pause
    exit /b 1
)

:RUN_PREVIEW
echo.
echo --- STEP 1: DRY-RUN PREVIEW (NO FILES MODIFIED YET) ---
set "APPLY=0"
call :EXECUTE_PASS

echo.
echo Preview Summary:
echo   Planned renames : %COUNT_RENAME%
echo   Already matched : %COUNT_SKIP%
echo   Conflicts (skip): %COUNT_CONFLICT%
echo   Missing (skip)  : %COUNT_MISSING%
echo.

if "%COUNT_RENAME%"=="0" (
    echo Nothing to rename. Exiting.
    pause
    exit /b 0
)

set /p "CONFIRM=Apply %COUNT_RENAME% rename(s) shown above? [Y/N]: "
if /i not "%CONFIRM%"=="Y" (
    echo Cancelled. No files were modified.
    pause
    exit /b 0
)

echo.
echo --- STEP 2: APPLYING RENAMES ---
if not "%MODE%"=="4" type nul > "%UNDO_LOG%"
set "APPLY=1"
call :EXECUTE_PASS

if "%MODE%"=="4" (
    if "%COUNT_ERROR%"=="0" if "%COUNT_CONFLICT%"=="0" if "%COUNT_MISSING%"=="0" (
        del /f /q "%UNDO_LOG%" >nul 2>&1
        echo [INFO] Undo log cleared after clean revert.
    ) else (
        echo [WARN] Undo log preserved at "%UNDO_LOG%" due to skipped/failed items.
    )
) else (
    echo [INFO] Undo log saved to "%UNDO_LOG%" (re-run with --revert or option [4] to undo).
)

echo.
echo Done:
echo   Renamed         : %COUNT_RENAME%
echo   Skipped         : %COUNT_SKIP%
echo   Conflicts (skip): %COUNT_CONFLICT%
echo   Missing (skip)  : %COUNT_MISSING%
echo   Errors          : %COUNT_ERROR%
echo.
pause
exit /b 0

:: ---------------------------------------------------------------------
:EXECUTE_PASS
set /a COUNT_RENAME=0
set /a COUNT_SKIP=0
set /a COUNT_CONFLICT=0
set /a COUNT_MISSING=0
set /a COUNT_ERROR=0

if "%MODE%"=="1" goto :PASS_AUTO
if "%MODE%"=="2" goto :PASS_STORY_ALL
if "%MODE%"=="3" goto :PASS_LIPSYNC_ALL
if "%MODE%"=="4" goto :PASS_REVERT_LOG
if "%MODE%"=="5" goto :PASS_REVERT_STRIP
goto :EOF

:PASS_AUTO
if exist "%TARGET%\a\storydata\" (
    for /r "%TARGET%\a\storydata" %%F in (*.unity3d) do call :PROCESS_ADD "%%~fF" storydata
) else (
    echo [INFO] Subfolder not found, skipping: "%TARGET%\a\storydata"
)
if exist "%TARGET%\a\lipsyncothers\" (
    for /r "%TARGET%\a\lipsyncothers" %%F in (*.unity3d) do call :PROCESS_ADD "%%~fF" lipsyncothers
) else (
    echo [INFO] Subfolder not found, skipping: "%TARGET%\a\lipsyncothers"
)
goto :EOF

:PASS_STORY_ALL
for /r "%TARGET%" %%F in (*.unity3d) do call :PROCESS_ADD "%%~fF" storydata
goto :EOF

:PASS_LIPSYNC_ALL
for /r "%TARGET%" %%F in (*.unity3d) do call :PROCESS_ADD "%%~fF" lipsyncothers
goto :EOF

:PASS_REVERT_LOG
for /f "usebackq tokens=1-3 delims=|" %%A in ("%UNDO_LOG%") do call :PROCESS_UNDO_LINE "%%~A" "%%~B" "%%~C"
goto :EOF

:PASS_REVERT_STRIP
for /r "%TARGET%" %%F in (*.unity3d) do call :PROCESS_STRIP "%%~fF"
goto :EOF

:: ---------------------------------------------------------------------
:PROCESS_ADD
set "FULL=%~1"
set "DIR=%~dp1"
set "NAME=%~nx1"
set "FAMILY=%~2"
set "NEWNAME="

if /i "%FAMILY%"=="storydata" goto :CALC_STORY
if /i "%FAMILY%"=="lipsyncothers" goto :CALC_LIPSYNC
goto :EOF

:CALC_STORY
if /i "%NAME:~0,10%"=="storydata_" goto :MARK_SKIP
set "NEWNAME=storydata_%NAME%"
goto :DO_RENAME

:CALC_LIPSYNC
if /i "%NAME:~0,14%"=="lipsyncothers_" goto :MARK_SKIP
if /i "%NAME:~0,8%"=="lipsync_" goto :CALC_LIPSYNC_ROOT
set "NEWNAME=lipsyncothers_lipsync_%NAME%"
goto :DO_RENAME

:CALC_LIPSYNC_ROOT
set "NEWNAME=lipsyncothers_%NAME%"
goto :DO_RENAME

:: ---------------------------------------------------------------------
:PROCESS_STRIP
set "FULL=%~1"
set "DIR=%~dp1"
set "NAME=%~nx1"
set "NEWNAME="

if /i "%NAME:~0,10%"=="storydata_" (
    set "NEWNAME=%NAME:~10%"
    goto :DO_RENAME
)
if /i "%NAME:~0,14%"=="lipsyncothers_" (
    set "NEWNAME=%NAME:~14%"
    goto :DO_RENAME
)
goto :MARK_SKIP

:: ---------------------------------------------------------------------
:PROCESS_UNDO_LINE
set "DIR=%~1"
set "OLDNAME=%~2"
set "CURNAME=%~3"
if "%DIR%"=="" goto :EOF
if "%OLDNAME%"=="" goto :EOF
if "%CURNAME%"=="" goto :EOF

set "FULL=%DIR%%CURNAME%"
set "NAME=%CURNAME%"
set "NEWNAME=%OLDNAME%"

if not exist "%FULL%" goto :MARK_MISSING
goto :DO_RENAME

:: ---------------------------------------------------------------------
:DO_RENAME
if "%NEWNAME%"=="" goto :MARK_SKIP
if /i "%NAME%"=="%NEWNAME%" goto :MARK_SKIP
if exist "%DIR%%NEWNAME%" goto :MARK_CONFLICT

if "%APPLY%"=="0" goto :SHOW_PREVIEW
ren "%FULL%" "%NEWNAME%"
if errorlevel 1 goto :MARK_ERROR
if not "%MODE%"=="4" >>"%UNDO_LOG%" echo %DIR%^|%NAME%^|%NEWNAME%
set /a COUNT_RENAME+=1
echo [RENAMED ] "%NAME%" -^> "%NEWNAME%"
goto :EOF

:SHOW_PREVIEW
set /a COUNT_RENAME+=1
echo [PREVIEW ] "%NAME%" -^> "%NEWNAME%"  ^(%DIR%^)
goto :EOF

:MARK_SKIP
set /a COUNT_SKIP+=1
goto :EOF

:MARK_MISSING
set /a COUNT_MISSING+=1
echo [MISSING ] Source not found: "%FULL%"
goto :EOF

:MARK_CONFLICT
set /a COUNT_CONFLICT+=1
echo [CONFLICT] Skipping "%NAME%" -^> "%NEWNAME%" ^(destination exists in %DIR%^)
goto :EOF

:MARK_ERROR
set /a COUNT_ERROR+=1
echo [ERROR   ] Failed to rename "%FULL%"
goto :EOF