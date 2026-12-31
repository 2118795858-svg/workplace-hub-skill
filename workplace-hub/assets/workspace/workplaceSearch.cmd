@echo off
setlocal DisableDelayedExpansion
python -I -B -X utf8 "%~dp0system\indexes\workplaceSearch\desktop.py"
if errorlevel 1 (pause & exit /b 1)
