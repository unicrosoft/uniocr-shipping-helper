@echo off
setlocal
cd /d "%~dp0\..\.."
set QT_SCALE_FACTOR=1
".venv\Scripts\python.exe" "prototypes\closing-annual-step7-v1\preview.py"
endlocal
