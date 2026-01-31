@echo off
cd /d "%~dp0"
title Advanced File Zipper Bot
color 0a
cls

:: Force close any existing Python instances to prevent "Database Locked" errors
taskkill /F /IM python.exe >nul 2>&1
taskkill /F /IM py.exe >nul 2>&1

echo =====================================================
echo    ADVANCED FILE ZIPPER BOT - LAUNCHER
echo =====================================================
echo.

:: 1. Check if Python is installed
py --version >nul 2>&1
if %errorlevel% equ 0 (
    set PYTHON_CMD=py
    goto :FOUND_PYTHON
)

python --version >nul 2>&1
if %errorlevel% equ 0 (
    set PYTHON_CMD=python
    goto :FOUND_PYTHON
)

echo [ERROR] Python is not installed or not in your PATH.
pause
exit

:FOUND_PYTHON
echo [INFO] Python found!
echo.

:: 2. Create/Check Virtual Environment
if not exist "venv" (
    echo [INFO] Creating Virtual Environment...
    %PYTHON_CMD% -m venv venv
)

:: 3. Install/Update Dependencies in venv
echo [INFO] Checking and installing dependencies...
call venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Failed to install dependencies.
    pause
    exit
)
echo [INFO] Dependencies are ready.
echo.

:: 4. Run the Bot
echo [INFO] Starting Bot...
echo.
echo -----------------------------------------------------
echo Bot is running in VIRTUAL ENV. Close to stop.
echo -----------------------------------------------------
echo.
python bot.py

if %errorlevel% neq 0 (
    echo.
    echo [CRITICAL] The bot crashed or stopped with an error.
    pause
)
