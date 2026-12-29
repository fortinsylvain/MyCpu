@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" tools\c_race.py
if errorlevel 1 pause
