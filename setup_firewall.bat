@echo off
setlocal
chcp 65001 >nul
title PhoneLink Firewall Setup
echo This script allows inbound TCP ports 18443, 28443, 38443, 8443 on Private networks for PhoneLink.
echo Please right-click setup_firewall.bat and choose Run as administrator.
echo.
pause

netsh advfirewall firewall delete rule name="PhoneLink Cam and Mic HTTPS 8443" >nul 2>&1
netsh advfirewall firewall delete rule name="PhoneLink Cam and Mic HTTPS" >nul 2>&1
netsh advfirewall firewall add rule name="PhoneLink Cam and Mic HTTPS" dir=in action=allow protocol=TCP localport=18443,28443,38443,8443 profile=private
if errorlevel 1 (
    echo [FAILED] Administrator privileges required. Right-click and Run as administrator.
) else (
    echo [OK] Firewall rule added for Private network TCP 18443, 28443, 38443, 8443.
)
echo.
pause
