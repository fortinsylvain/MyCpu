@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" tools\c_snake.py
if errorlevel 1 pause
