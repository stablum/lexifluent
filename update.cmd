@echo off
setlocal
pushd "%~dp0" || exit /b 1
if /i not "%~1"=="--from-app" echo Close Lexifluent before updating, including its tray icon.
if not exist ".git" (
    echo This folder is not a Git checkout. Download the latest release archive instead.
    goto failed
)
set "branch="
for /f "delims=" %%b in ('git branch --show-current') do set "branch=%%b"
if not "%branch%"=="main" (
    echo Git is required. Run this updater from the main branch.
    goto failed
)
git diff --quiet HEAD --
if errorlevel 1 (
    echo Check your local changes before updating. No files have been discarded.
    goto failed
)
rem Parse the whole block before Git can replace this script.
(
    git pull --ff-only origin main
    if errorlevel 1 (
        echo Git pull failed. Installation skipped.
        goto failed
    )
    call ".\install.cmd" --refresh-tools
    rem Return failures outside the block so the PowerShell caller receives a nonzero exit code.
    if errorlevel 1 goto install_failed
    if /i "%~1"=="--from-app" exit /b 0
    echo Lexifluent is ready. Open launch.cmd to start.
    pause
    exit /b 0
)
:failed
pause
:install_failed
exit /b 1
