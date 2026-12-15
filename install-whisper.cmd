@echo off
setlocal
call "%~dp0install.cmd" --whisper
if errorlevel 1 exit /b 1
echo Whisper is ready. Open launch.cmd to start.
pause
