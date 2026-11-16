@echo off
rem Double-click: generate today's D-Plan (see run_daily.ps1). Extra arguments are passed through, e.g. run_daily.cmd -FirstDay
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_daily.ps1" %*
set code=%errorlevel%
pause
exit /b %code%
