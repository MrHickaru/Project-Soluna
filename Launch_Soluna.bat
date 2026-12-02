@echo off
cd /d "%~dp0"
pythonw run_gui.py
if errorlevel 1 (
    python run_gui.py
    pause
)
