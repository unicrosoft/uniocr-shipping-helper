@echo off
setlocal
set QT_QPA_PLATFORM=windows
set QT_SCALE_FACTOR=1
"%~dp0..\.venv\Scripts\python.exe" "%~dp0preview-shipping-design.py"
endlocal
