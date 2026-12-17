@echo off
setlocal
cd /d "%~dp0"
title FlowPilot Web Observer

echo ===================================================
echo   FlowPilot Unified Launcher (Windows)
echo ===================================================

if exist ".venv\Scripts\python.exe" (
    echo [*] Using virtual environment: .venv\Scripts\python.exe
    ".venv\Scripts\python.exe" run.py %*
) else (
    echo [!] Warning: Local .venv not found, using system python.
    python run.py %*
)

if %ERRORLEVEL% neq 0 (
    echo [!] Server exited with code %ERRORLEVEL%
    pause
)
