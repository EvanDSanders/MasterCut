@echo off
setlocal
call "%~dp0run.bat" --windows-capture wgc --game-audio --match glob --target "ROB RUN.exe" --replay recordings
exit /b %errorlevel%
