@echo off
setlocal
call "%~dp0install.cmd" --component-menu
exit /b %ERRORLEVEL%
