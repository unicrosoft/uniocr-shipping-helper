@echo off
setlocal
cd /d "%~dp0\..\.."
set "QT_QPA_PLATFORM=windows"
set "QT_SCALE_FACTOR=1"
set "PYTHONUTF8=1"
".venv\Scripts\python.exe" "prototypes\workdori-date-center-v13\app.py"
endlocal
