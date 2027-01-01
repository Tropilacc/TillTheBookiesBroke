@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Python virtual environment not found. Set up .venv first.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "app\gui\launcher.py"
