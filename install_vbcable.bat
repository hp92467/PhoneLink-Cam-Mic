@echo off
setlocal EnableExtensions
chcp 65001 >nul
title PhoneLink - VB-Cable Virtual Microphone Setup
cd /d "%~dp0"

if not exist "drivers\vbcable" mkdir "drivers\vbcable"

echo ================================================================
echo   VB-Audio Virtual Cable Setup
echo ================================================================
echo.
echo After installing VB-Cable and rebooting Windows once:
echo   - PhoneLink outputs phone mic audio to: CABLE Input
echo   - QQ / WeChat / Feishu mic input picks: CABLE Output
echo.

set "ZIP_FILE="
if not "%~1"=="" if exist "%~1" set "ZIP_FILE=%~1"
if not defined ZIP_FILE for %%f in ("drivers\vbcable\VBCABLE_Driver_Pack*.zip") do set "ZIP_FILE=%%~ff"
if not defined ZIP_FILE for %%f in ("%USERPROFILE%\Downloads\VBCABLE_Driver_Pack*.zip") do set "ZIP_FILE=%%~ff"
if not defined ZIP_FILE for %%f in ("%USERPROFILE%\Desktop\VBCABLE_Driver_Pack*.zip") do set "ZIP_FILE=%%~ff"

if not defined ZIP_FILE goto DOWNLOAD_ZIP
goto EXTRACT_ZIP

:DOWNLOAD_ZIP
echo [1/3] Downloading official VBCABLE_Driver_Pack46.zip...
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $p = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue; $reqParams = @{ Uri='https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack46.zip'; OutFile='drivers\vbcable\VBCABLE_Driver_Pack46.zip'; UseBasicParsing=$true; TimeoutSec=25; UserAgent='Mozilla/5.0' }; if ($p -and $p.ProxyEnable -eq 1 -and $p.ProxyServer) { $reqParams.Proxy = 'http://' + ($p.ProxyServer -replace '^https?://','') }; Invoke-WebRequest @reqParams; exit 0 } catch { Write-Host ('[ERROR] ' + $_.Exception.Message); exit 1 }"
if errorlevel 1 goto DOWNLOAD_FAIL
set "ZIP_FILE=%~dp0drivers\vbcable\VBCABLE_Driver_Pack46.zip"
goto EXTRACT_ZIP

:DOWNLOAD_FAIL
echo.
echo [INFO] Cannot reach vb-audio.com on the current network / proxy node.
echo Please download VBCABLE_Driver_Pack46.zip and put it into:
echo   %USERPROFILE%\Downloads\
echo Or:
echo   %~dp0drivers\vbcable\
echo Then run install_vbcable.bat again.
echo.
pause
exit /b 1

:EXTRACT_ZIP
echo [2/3] Extracting: %ZIP_FILE%
if exist "drivers\vbcable\extracted" rmdir /s /q "drivers\vbcable\extracted"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '%ZIP_FILE%' -DestinationPath 'drivers\vbcable\extracted' -Force"
if errorlevel 1 (
    echo [ERROR] Failed to extract zip archive.
    pause
    exit /b 1
)

set "SETUP_EXE=%~dp0drivers\vbcable\extracted\VBCABLE_Setup_x64.exe"
if not exist "%SETUP_EXE%" (
    echo [ERROR] VBCABLE_Setup_x64.exe not found inside the archive.
    pause
    exit /b 1
)

echo [3/3] Checking Authenticode digital signature...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s = Get-AuthenticodeSignature '%SETUP_EXE%'; Write-Host ('Signature Status: ' + $s.Status); if ($s.SignerCertificate) { Write-Host ('Signer: ' + $s.SignerCertificate.Subject) }; if ($s.Status -ne 'Valid') { exit 2 }"
if errorlevel 2 (
    echo [WARNING] Digital signature is NOT Valid. Aborting for safety.
    pause
    exit /b 2
)

if /i "%~2"=="--dry-run" (
    echo [DRY-RUN OK] Ready to launch VBCABLE_Setup_x64.exe
    exit /b 0
)

echo.
echo Launching VBCABLE_Setup_x64.exe as Administrator...
echo Click "Install Driver", then REBOOT Windows once to activate CABLE Output!
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%SETUP_EXE%' -Verb RunAs"
echo.
pause
