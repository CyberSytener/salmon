@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0guest_qa.ps1" %*
