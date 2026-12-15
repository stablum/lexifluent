@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not defined UV_PROJECT_ENVIRONMENT set "UV_PROJECT_ENVIRONMENT=.venv"
set "launcher=%CD%\tools\launch-windows.ps1"
set "ps=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%launcher%" goto incomplete
if /i "%~1"=="--check-startup" goto check
if exist "%UV_PROJECT_ENVIRONMENT%\Scripts\python.exe" goto launch
echo Lexifluent is not installed in this folder.
"%SystemRoot%\System32\choice.exe" /m "Install and open Lexifluent now"
if not "%errorlevel%"=="1" exit /b 1
call ".\install.cmd"
if errorlevel 1 exit /b 1
:launch
start "" "%ps%" -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "%launcher%" "%UV_PROJECT_ENVIRONMENT%" %*
exit /b %errorlevel%
:check
"%ps%" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%launcher%" "%UV_PROJECT_ENVIRONMENT%" %*
exit /b %errorlevel%
:incomplete
echo Extract the complete Lexifluent archive before opening launch.cmd.
pause
exit /b 1
