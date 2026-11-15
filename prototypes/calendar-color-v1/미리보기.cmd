@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0..\.."
if not exist ".venv\Scripts\python.exe" (
  echo 기존 개발 환경이 필요합니다. index.html에서 화면을 먼저 확인하세요.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -B "prototypes\calendar-color-v1\preview.py"
endlocal
