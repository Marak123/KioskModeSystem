@echo off
REM Modern Log Viewer Launcher - Hidden Console Version
REM This script launches the log viewer without showing any console window

call "%~dp0\..\setup\python_env\env.bat"

REM Change to the script directory silently
cd /d "%~dp0"

REM Launch the application with completely hidden console using VBScript
echo Set WshShell = CreateObject("WScript.Shell") > "%temp%\run_hidden.vbs"
echo WshShell.Run "pythonw .\src\LogViewer.py", 0, False >> "%temp%\run_hidden.vbs"
cscript //nologo "%temp%\run_hidden.vbs"
del "%temp%\run_hidden.vbs"

REM Exit silently
exit /b 0@echo off
REM Modern Log Viewer Launcher
REM This script launches the log viewer with hidden console window

REM Set title for the console window (briefly visible)
title Modern Log Viewer

REM Change to the script directory
cd /d "%~dp0"

REM Check if Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo Python is not installed or not in PATH
    echo Please install Python 3.7+ and add it to your PATH
    pause
    exit /b 1
)

REM Check if LogViewer.py exists
if not exist "LogViewer.py" (
    echo LogViewer.py not found in current directory
    echo Please ensure all files are in the same directory
    pause
    exit /b 1
)

REM Launch the application with hidden console
REM Using pythonw to hide the console window completely
pythonw LogViewer.py

REM Alternative method if pythonw is not available:
REM python LogViewer.py

REM If there was an error, show it briefly
if errorlevel 1 (
    echo An error occurred while starting the Log Viewer
    pause
)

exit /b 0