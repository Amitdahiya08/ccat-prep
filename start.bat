@echo off
rem Start CCAT Prep on Windows: double-click this file.
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
if errorlevel 1 (
  echo.
  echo [ccat-prep] CCAT Prep stopped with a problem. Read the lines above.
  echo [ccat-prep] Press any key to close this window.
  pause >nul
)
endlocal
