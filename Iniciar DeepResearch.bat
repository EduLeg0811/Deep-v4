@echo off
setlocal
chcp 65001 >nul
title Cosmovisão
where pwsh >nul 2>nul
if errorlevel 1 (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0DeepResearch.ps1" %*
) else (
    pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0DeepResearch.ps1" %*
)
set "launch_status=%errorlevel%"
if not "%launch_status%"=="0" timeout /t 6 >nul 2>nul
exit /b %launch_status%
