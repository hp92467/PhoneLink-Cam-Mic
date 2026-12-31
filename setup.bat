@echo off
setlocal EnableExtensions
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
title PhoneLink Cam and Mic - Setup
cd /d "%~dp0"

echo ================================================================
echo   PhoneLink Cam and Mic - One-Click Environment Setup
echo ================================================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.10+ not found in PATH. Please install Python first.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating virtual environment .venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create .venv.
        pause
        exit /b 1
    )
) else (
    echo [1/3] Virtual environment .venv already exists.
)

echo [2/3] Installing Python dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [WARN] Default PyPI failed, retrying with Tsinghua mirror...
    ".venv\Scripts\python.exe" -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Dependency installation failed. Check your network and retry.
        pause
        exit /b 1
    )
)

echo [3/3] Downloading optional AI selfie segmentation model (~451 KB)...
".venv\Scripts\python.exe" download_model.py

echo.
echo [DONE] Setup complete!
echo   - Launch with tray + log window: start.bat
echo   - Launch silent tray only:       start_tray.bat
echo   - Optional virtual mic driver:   install_vbcable.bat
echo.
pause
