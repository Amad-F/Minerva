@echo off
title Minerva
cd /d "%~dp0"

if not exist venv (
    echo Creating virtual environment...
    python -m venv venv
    call venv\Scripts\activate.bat
    pip install -r requirements.txt
) else (
    call venv\Scripts\activate.bat
)

if not exist .env (
    copy .env.example .env >nul
    echo Created .env - add your API key and DOCUMENT_DIRECTORY, then run this again.
    pause
    exit /b
)

echo Starting Minerva on http://127.0.0.1:5001
start "" http://127.0.0.1:5001
python app.py
pause
