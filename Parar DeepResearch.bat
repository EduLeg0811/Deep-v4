@echo off
setlocal
where pwsh >nul 2>nul
if errorlevel 1 (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0DeepResearch.ps1" -Stop
) else (
    pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0DeepResearch.ps1" -Stop
)
set "launch_status=%errorlevel%"
if not "%launch_status%"=="0" timeout /t 3 >nul 2>nul
exit /b %launch_status%
