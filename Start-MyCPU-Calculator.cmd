@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" tools\ram_float.py
if errorlevel 1 pause
