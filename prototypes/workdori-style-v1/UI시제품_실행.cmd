@echo off
setlocal
set "UI_TASK_PY=%~dp0..\..\.venv\Scripts\pythonw.exe"
if not exist "%UI_TASK_PY%" (
  echo Existing project Python environment is not available.
  echo Open the design review index.html to compare images instead.
  pause
  exit /b 1
)
set "QT_QPA_PLATFORM=windows"
set "QT_SCALE_FACTOR=1"
set "PYTHONDONTWRITEBYTECODE=1"
start "" /D "%~dp0" "%UI_TASK_PY%" "%~dp0app.py"
endlocal
