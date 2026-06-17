@echo off
title Database Map Designer
cd /d "%~dp0"

:: ── Check Python ────────────────────────────────────────────────────────────
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not on your PATH.
    echo Download it from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during install.
    pause
    exit /b 1
)

:: ── Install / upgrade dependencies ──────────────────────────────────────────
echo Installing dependencies...
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt
if errorlevel 1 (
    echo ERROR: Failed to install dependencies. See output above.
    pause
    exit /b 1
)
echo Dependencies OK.

:: ── Launch app ───────────────────────────────────────────────────────────────
echo Starting Database Map Designer...
python app.py
pause
