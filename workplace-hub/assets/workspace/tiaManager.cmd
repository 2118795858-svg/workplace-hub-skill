@echo off
setlocal DisableDelayedExpansion
python -I -B -X utf8 "%~dp0system\tiaManager\catalog.py"
if errorlevel 1 (pause & exit /b 1)
start "" "%~dp0tiaManager.html"
