@echo off
rem ool wrapper for cmd.exe / powershell.exe: runs the ol function from aireb-lanes.ps1 (PowerShell 7 if present, else 5.1)
where pwsh >nul 2>nul && (pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0ool.ps1" %*) || (powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ool.ps1" %*)
exit /b %ERRORLEVEL%

