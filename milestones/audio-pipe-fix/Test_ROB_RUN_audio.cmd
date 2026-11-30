@echo off
setlocal
set "MASTERCUT_SOURCE_WAV=%~dp0recordings\diagnostics"
echo Audio comparison enabled. The first ten seconds of source samples go into recordings\diagnostics.
call "%~dp0Play_ROB_RUN.cmd"
