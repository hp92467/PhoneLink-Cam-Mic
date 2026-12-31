@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py --tray-silent %*
) else (
    echo [INFO] .venv\Scripts\pythonw.exe not found, starting with start.bat...
    call start.bat %*
)
