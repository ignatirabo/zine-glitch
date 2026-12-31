@echo off
setlocal
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" "%~dp0zine_glitch.py" %*
if errorlevel 1 (
    pause
    exit /b 1
)
