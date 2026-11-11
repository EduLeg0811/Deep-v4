@echo off
where pwsh >nul 2>nul && (pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0DeepResearch.ps1" -Stop) || (powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0DeepResearch.ps1" -Stop)
timeout /t 3 >nul
