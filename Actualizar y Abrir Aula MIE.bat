@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\open_aula.ps1" -Update
if errorlevel 1 (
  echo.
  echo Hubo un problema al actualizar o abrir el Aula MIE.
  pause
)
