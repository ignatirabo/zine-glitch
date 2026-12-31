@echo off
setlocal
uv run --locked --project "%~dp0." python "%~dp0zine_glitch.py" %*
if errorlevel 1 (
    pause
    exit /b 1
)
