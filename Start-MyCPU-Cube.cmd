@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" tools\ram_cube.py
if errorlevel 1 pause
