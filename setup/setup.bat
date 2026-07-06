@echo off

REM =========================================================
REM KioskMode System Installer
REM =========================================================

powershell.exe -ExecutionPolicy Bypass -File Setup_kioskmode.ps1

REM =========================================================
REM DONE
REM =========================================================
echo KioskMode System setup completed successfully.
echo Please restart the computer to apply all changes.
pause
