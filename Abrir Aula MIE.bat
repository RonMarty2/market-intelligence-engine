@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\open_aula.ps1"
if errorlevel 1 (
  echo.
  echo Hubo un problema al abrir el Aula MIE.
  pause
)
