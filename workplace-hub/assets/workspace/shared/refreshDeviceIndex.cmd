@echo off
setlocal DisableDelayedExpansion
python -I -B -X utf8 "%~dp0..\system\indexes\deviceSearch\buildDeviceIndex.py"
if errorlevel 1 (pause & exit /b 1)
