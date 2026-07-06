@echo off
REM Set the console code page to UTF-8
chcp 65001 > nul

REM Directory that contains this .bat file (i.e. ./setup)
set "CurrentDir=%~dp0"

REM Project root (one level up from ./setup)
for %%I in ("%CurrentDir%..") do set "RootDir=%%~fI"

REM Paths relative to the project root
set "ActivateScript=%RootDir%\setup\python_env\activate.ps1"
set "RequirementsFile=%RootDir%\requirements.txt"

REM Check that the activation script exists
if not exist "%ActivateScript%" (
    echo [ERROR] Activation script not found at: "%ActivateScript%"
    pause
    exit /b 1
)

REM Check that requirements.txt exists
if not exist "%RequirementsFile%" (
    echo [WARNING] File not found: "%RequirementsFile%"
    pause
    exit /b 1
)

echo Activating the Python environment (portable or system)...
echo Installing packages from: "%RequirementsFile%"
echo.

REM Activate the environment, then install requirements with the resolved Python
powershell -NoProfile -ExecutionPolicy Bypass -Command "Set-Location -LiteralPath '%RootDir%\setup\python_env'; & '%ActivateScript%'; & $env:PYTHON -m pip install -r '%RequirementsFile%'"

REM Check the install result
if %ERRORLEVEL% equ 0 (
    echo.
    echo [SUCCESS] All packages installed successfully.
) else (
    echo.
    echo [ERROR] A problem occurred while installing pip packages.
)

pause
