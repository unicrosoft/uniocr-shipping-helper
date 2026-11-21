@echo off
cd /d "%~dp0..\.."
".venv\Scripts\python.exe" "prototypes\workdori-readable-light-v13-all\app.py"
if errorlevel 1 pause
