@echo off
rem Avoid goto and call labels: GitHub serves this file with LF line endings, which break them.
setlocal
set "ps=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if exist "%~dp0tools\windows-setup.ps1" (
    "%ps%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
) else (
    rem This file was downloaded alone. The current install.ps1 gets Git and the project.
    "%ps%" -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; [Net.ServicePointManager]::SecurityProtocol = 'Tls12'; & ([scriptblock]::Create((Invoke-RestMethod 'https://raw.githubusercontent.com/stablum/lexifluent/main/install.ps1'))) %*; exit $LASTEXITCODE"
)
set "LEXIFLUENT_INSTALL_EXIT=%ERRORLEVEL%"
if "%LEXIFLUENT_INSTALL_EXIT%"=="0" exit /b 0
echo(
echo Lexifluent installation failed. If created, the log is:
echo "%LOCALAPPDATA%\lexifluent\logs\install.log"
pause
exit /b %LEXIFLUENT_INSTALL_EXIT%
