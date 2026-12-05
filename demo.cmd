@echo off
rem Start the Demo Day dashboard (scripts\windows\demo.ps1). Double-click or run from cmd.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\windows\demo.ps1" %*
if errorlevel 1 pause
