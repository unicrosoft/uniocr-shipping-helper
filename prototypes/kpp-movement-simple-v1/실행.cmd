@echo off
setlocal
cd /d "%~dp0\..\.."
".venv\Scripts\python.exe" "%~dp0preview.py"
endlocal
