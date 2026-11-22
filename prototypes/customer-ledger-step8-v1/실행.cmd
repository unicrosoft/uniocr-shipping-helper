@echo off
setlocal
cd /d "%~dp0\..\.."
set QT_SCALE_FACTOR=1
".venv\Scripts\python.exe" "prototypes\customer-ledger-step8-v1\preview.py"
endlocal
