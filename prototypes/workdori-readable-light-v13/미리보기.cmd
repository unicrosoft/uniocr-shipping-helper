@echo off
cd /d "%~dp0..\.."
".venv\Scripts\python.exe" "prototypes\workdori-readable-light-v13\app.py"
if errorlevel 1 pause
