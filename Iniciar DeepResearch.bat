@echo off
chcp 65001 >nul
title Cosmovisão
where pwsh >nul 2>nul && (pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0DeepResearch.ps1" %*) || (powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0DeepResearch.ps1" %*)
timeout /t 6 >nul
