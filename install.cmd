@echo off
setlocal
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
set "LEXIFLUENT_INSTALL_EXIT=%ERRORLEVEL%"
if "%LEXIFLUENT_INSTALL_EXIT%"=="0" exit /b 0
echo(
echo Lexifluent installation failed. If created, the log is:
echo "%LOCALAPPDATA%\lexifluent\logs\install.log"
pause
exit /b %LEXIFLUENT_INSTALL_EXIT%
