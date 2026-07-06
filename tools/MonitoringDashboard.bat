@echo off

call "%~dp0\..\setup\python_env\env.bat"

cd /d "%~dp0"
python .\src\MonitoringDashboard.py
if %errorlevel% neq 0 pause
