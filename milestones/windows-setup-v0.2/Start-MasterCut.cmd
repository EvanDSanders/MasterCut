@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup\Start-MasterCut.ps1"
if errorlevel 1 (
  echo.
  echo Setup could not finish. Read the error above, then run this launcher again.
  pause
)
endlocal
