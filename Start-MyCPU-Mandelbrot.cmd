@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" tools\ram_mandel.py
if errorlevel 1 pause
