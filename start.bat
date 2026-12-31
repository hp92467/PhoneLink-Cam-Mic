@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
title PhoneLink Cam and Mic
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py %*
) else (
    echo [INFO] .venv not found, using system python...
    python main.py %*
)

if errorlevel 1 (
    echo.
    echo [ERROR] Server exited with an error. Press any key to close...
    pause >nul
)
