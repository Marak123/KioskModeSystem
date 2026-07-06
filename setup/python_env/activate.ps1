# activate.ps1 - Activate the Python environment for KioskMode System.
#
# Prefers a portable Python bundled in the project's ./python folder. If no
# portable Python is present, falls back to a system-installed Python (python /
# py launcher on PATH).

# Get script directory
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

# Project root (two levels up from setup/python_env/)
$RootDir = (Resolve-Path (Join-Path $ScriptDir "..\..")).Path

$PortablePython = Join-Path $RootDir "python\python.exe"

$env:PYTHONIOENCODING = "utf-8"

if (Test-Path $PortablePython) {
    # --- Portable Python found in ./python ---
    $env:WINPYDIRBASE = $RootDir
    $env:WINPYDIR = Join-Path $RootDir "python"
    $env:PYTHON = $PortablePython

    # Redirect all __pycache__ output into the project folder
    $env:PYTHONPYCACHEPREFIX = Join-Path $RootDir ".pycache"

    # Prepend the portable interpreter to PATH
    $env:PATH = "$env:WINPYDIR;$env:WINPYDIR\Scripts;$env:PATH"

    Set-Alias python $env:PYTHON -Scope Global
    Set-Alias pip "$env:WINPYDIR\Scripts\pip.exe" -Scope Global

    Write-Host ""
    Write-Host "Portable Python activated" -ForegroundColor Green
    Write-Host "Python: $env:PYTHON"
    Write-Host ""
}
else {
    # --- No portable Python; use a system-installed interpreter ---
    $sys = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $sys) { $sys = (Get-Command py -ErrorAction SilentlyContinue).Source }

    if ($sys) {
        $env:PYTHON = $sys
        Write-Host ""
        Write-Host "Using system Python: $env:PYTHON" -ForegroundColor Yellow
        Write-Host ""
    }
    else {
        Write-Host ""
        Write-Host "ERROR: No portable Python in ./python and no system Python found." -ForegroundColor Red
        Write-Host "Install Python 3.9+ (https://www.python.org/downloads/) or place a" -ForegroundColor Red
        Write-Host "portable build in the project's ./python folder." -ForegroundColor Red
        Write-Host ""
    }
}
