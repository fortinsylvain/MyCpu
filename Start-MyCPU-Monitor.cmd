@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" tools\ram_monitor.py --demo
if errorlevel 1 pause
