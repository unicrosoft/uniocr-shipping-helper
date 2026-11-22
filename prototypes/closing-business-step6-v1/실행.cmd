@echo off
setlocal
cd /d "%~dp0\..\.."
set QT_SCALE_FACTOR=1
".venv\Scripts\python.exe" "prototypes\closing-business-step6-v1\preview.py"
endlocal
