@echo off
setlocal
call "%~dp0install.cmd" --uv-only
if errorlevel 1 exit /b 1
echo uv is ready. Close all terminal windows and open a new one from Start.
echo If uv is still unavailable, sign out of Windows and sign back in.
pause
