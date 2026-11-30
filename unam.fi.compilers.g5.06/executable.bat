@echo off
rem Opens the compiler GUI on Windows (double click this file).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup\setup_and_run.ps1"
if errorlevel 1 pause
