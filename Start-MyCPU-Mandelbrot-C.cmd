@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" tools\c_mandelbrot.py
if errorlevel 1 pause
