@echo off
REM run.bat - Launch the KioskMode System (delegates to run.ps1).
REM Self-locating: works regardless of the current directory.

powershell.exe -ExecutionPolicy Bypass -File "%~dp0run.ps1" %*
