@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem env.bat - Activate the Python environment for KioskMode System (cmd version).
rem Prefers a portable Python in the project's .\python folder; otherwise falls
rem back to a system-installed Python on PATH.

rem === optional env.ini (portable Python metadata) ===
if exist "%~dp0env.ini" (
    for /F "usebackq tokens=1,* delims==" %%G in ("%~dp0env.ini") do (
        call set "%%G=%%H"
    )
)

rem === project root (two levels up from setup\python_env) ===
pushd "%~dp0..\.."
set "WINPYDIRBASE=%CD%"
popd

if "%WINPYDIRBASE:~-1%"=="\" set "WINPYDIRBASE=%WINPYDIRBASE:~0,-1%"

set "WINPYDIR=%WINPYDIRBASE%\python"
set "PYTHONIOENCODING=utf-8"

if exist "%WINPYDIR%\python.exe" (
    rem --- Portable Python found ---
    set "PYTHON=%WINPYDIR%\python.exe"

    rem Prepend the portable interpreter to PATH if not already present
    set "PATH_CLEANED=%PATH:"=%"
    echo ;%PATH_CLEANED%; | "%WINDIR%\System32\find.exe" /I ";%WINPYDIR%;" >nul
    if errorlevel 1 (
        set "PATH=%WINPYDIR%;%WINPYDIR%\Scripts;%PATH%"
    )
    set "PATH_CLEANED="
) else (
    rem --- No portable Python; use system Python from PATH ---
    set "PYTHON=python"
)

endlocal & (
    set "WINPYDIRBASE=%WINPYDIRBASE%"
    set "WINPYDIR=%WINPYDIR%"
    set "PYTHON=%PYTHON%"
    set "PYTHONIOENCODING=%PYTHONIOENCODING%"
    set "PATH=%PATH%"
)
