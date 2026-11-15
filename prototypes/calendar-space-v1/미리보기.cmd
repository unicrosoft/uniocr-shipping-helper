@echo off
setlocal
cd /d "%~dp0..\.."
".venv\Scripts\python.exe" "prototypes\calendar-space-v1\preview.py" %*
endlocal
