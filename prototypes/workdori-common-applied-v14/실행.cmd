@echo off
setlocal
cd /d "%~dp0\..\.."
set "QT_QPA_PLATFORM=windows"
set "QT_SCALE_FACTOR=1"
".venv\Scripts\python.exe" "prototypes\workdori-common-applied-v14\app.py"
endlocal
