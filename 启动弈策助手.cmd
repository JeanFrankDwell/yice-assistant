@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH=%~dp0src"
set "JCC_HOME=%~dp0var"
set "PYTHONUTF8=1"
if not exist "%~dp0.venv\Scripts\pythonw.exe" (
  echo [jcc] .venv\Scripts\pythonw.exe not found.
  echo [jcc] Create the virtual environment and install dependencies first ^(see README^).
  pause
  exit /b 1
)
start "" "%~dp0.venv\Scripts\pythonw.exe" -m jccassistant.cli
