@echo off
set "REDACTOR_GUEST=%USERPROFILE%\Desktop\Redactor"
robocopy "C:\PilotBundle" "%REDACTOR_GUEST%" /E /R:0 /W:0 /XD Results
if errorlevel 8 goto copy_failed
explorer "%REDACTOR_GUEST%"
exit /b 0

:copy_failed
echo Copy failed. Check the mapped bundle and free disk space.
pause
exit /b 1
