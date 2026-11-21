@echo off
setlocal
cd /d "%~dp0\..\.."
set "QT_QPA_PLATFORM=windows"
set "QT_SCALE_FACTOR=1"
".venv\Scripts\python.exe" "prototypes\workdori-parts-v1\app.py"
endlocal
