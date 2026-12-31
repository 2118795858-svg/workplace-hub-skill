@echo off
setlocal DisableDelayedExpansion
if "%~1"=="" (echo Usage: scanVm.cmd "folder to scan" & exit /b 2)
set "tool=%~dp0system\tiaManager"
set "csc=%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%csc%" set "csc=%SystemRoot%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%csc%" (echo Install .NET Framework 4.8. & exit /b 2)
set "job=%TEMP%\wpScan_%RANDOM%_%RANDOM%"
mkdir "%job%" || exit /b 1
"%csc%" /nologo /r:System.IO.Compression.dll /r:System.Web.Extensions.dll /out:"%job%\inventory.exe" "%tool%\scanVm.cs" || exit /b 1
"%job%\inventory.exe" "%~f1" "%tool%"
set "status=%errorlevel%"
del /q "%job%\inventory.exe"
rmdir "%job%"
exit /b %status%
