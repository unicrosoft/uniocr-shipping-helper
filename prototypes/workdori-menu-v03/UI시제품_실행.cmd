@echo off
setlocal
set "UI_TASK_PY=%~dp0..\..\.venv\Scripts\pythonw.exe"
if not exist "%UI_TASK_PY%" (
  echo This UI prototype uses the existing project Python environment.
  echo Open the image review index.html if this environment is unavailable.
  pause
  exit /b 1
)
set "QT_QPA_PLATFORM=windows"
set "QT_SCALE_FACTOR=1"
set "PYTHONDONTWRITEBYTECODE=1"
start "" /D "%~dp0" "%UI_TASK_PY%" "%~dp0app.py"
endlocal
