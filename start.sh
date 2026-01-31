#!/bin/bash

# Advanced File Zipper Bot - Linux/macOS Launcher
echo "====================================================="
echo "   ADVANCED FILE ZIPPER BOT - LAUNCHER"
echo "====================================================="

# 1. Check for Python
if ! command -v python3 &> /dev/null
then
    echo "[ERROR] Python3 could not be found. Please install it."
    exit
fi

# 2. Create Virtual Environment
if [ ! -d "venv" ]; then
    echo "[INFO] Creating Virtual Environment..."
    python3 -m venv venv
fi

# 3. Activate and Install
echo "[INFO] Installing dependencies..."
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# 4. Run Bot
echo "[INFO] Starting Bot..."
python3 bot.py
