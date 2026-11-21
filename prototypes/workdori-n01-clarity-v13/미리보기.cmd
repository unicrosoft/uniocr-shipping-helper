@echo off
cd /d "%~dp0..\.."
".venv\Scripts\python.exe" "prototypes\workdori-n01-clarity-v13\app.py"
if errorlevel 1 pause
