@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo First-time setup: creating virtual environment and installing dependencies...
    python -m venv .venv
    if errorlevel 1 (
        echo Failed to create .venv. Make sure Python is installed and on PATH.
        pause
        exit /b 1
    )
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    ".venv\Scripts\playwright.exe" install chromium
)

start "" ".venv\Scripts\pythonw.exe" app.py
