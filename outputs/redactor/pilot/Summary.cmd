@echo off
chcp 65001 >nul
"%~dp0..\runtime\python\python.exe" -B "%~dp0Summarize.py" "%~dp0Results"
set "REDACTOR_EXIT=%ERRORLEVEL%"
pause
exit /b %REDACTOR_EXIT%
