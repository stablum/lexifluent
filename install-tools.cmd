@echo off
setlocal
call "%~dp0install.cmd" --install-tools
if errorlevel 1 exit /b 1
echo Lexifluent and video tools are ready. Open launch.cmd to start.
pause
