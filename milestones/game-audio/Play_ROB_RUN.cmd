@echo off
setlocal
cd /d "%~dp0"
set "MC_PY=%USERPROFILE%\Downloads\MasterCut-recorder-step2\MasterCut\.venv-build\Scripts\python.exe"
if exist ".venv-build\Scripts\python.exe" set "MC_PY=%CD%\.venv-build\Scripts\python.exe"
if not exist "%MC_PY%" (
    python -m venv .venv-audio
    if errorlevel 1 goto failed
    set "MC_PY=%CD%\.venv-audio\Scripts\python.exe"
)
"%MC_PY%" -m pip install --only-binary=:all: -r requirements-monitor.txt -r requirements-game-audio.txt
if errorlevel 1 goto failed
"%MC_PY%" -m src.MasterCut --windows-capture wgc --game-audio --match glob --target "ROB RUN.exe" --replay recordings
if errorlevel 1 goto failed
exit /b 0
:failed
echo MasterCut stopped. Read the message above.
pause
exit /b 1
