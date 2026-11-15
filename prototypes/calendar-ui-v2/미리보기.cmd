@echo off
setlocal
pushd "%~dp0..\.."
if not exist ".venv\Scripts\pythonw.exe" (
    echo Preview environment is unavailable. Please open index.html to review the screenshots.
    pause
    popd
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "%~dp0preview.py" --scene baseline --view month
popd
