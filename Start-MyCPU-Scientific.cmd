@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" tools\ram_scientific.py
if errorlevel 1 pause
