@echo off
setlocal
chcp 65001 >nul
set "trial_data=%~dp0시험용자료"
if not exist "%trial_data%" mkdir "%trial_data%"
set "LOCALAPPDATA=%trial_data%\appdata"
set "APPDATA=%trial_data%\roaming"
"%~dp0업무돌이-0.2.34.exe" --module menu --database "%trial_data%\shipping.sqlite3" --settings "%trial_data%\settings.ini" --journal-database "%trial_data%\journal.sqlite3" --calendar-database "%trial_data%\calendar.sqlite3" --namespace WorkdoriUI034Trial --no-tray
set "trial_exit=%errorlevel%"
endlocal & exit /b %trial_exit%
