@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop_panel.ps1"
if errorlevel 1 (
  echo.
  echo Hubo un problema al cerrar MIE.
  pause
)
