@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
if exist ".venv-build\Scripts\python.exe" set "PY=.venv-build\Scripts\python.exe"
"%PY%" app_gui.py
if errorlevel 1 pause
endlocal
