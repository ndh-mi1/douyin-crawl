@echo off
cd /d "%~dp0.."
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0launch_webui.ps1"
if errorlevel 1 (
  echo.
  echo VI Dub launch failed. Press any key to close.
  pause >nul
)
