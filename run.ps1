# run.ps1 - Launch the KioskMode System.
#
# Resolves the project root (prefers the KioskSystemPath environment variable if
# set by the installer, otherwise uses this script's folder), activates the
# Python environment (portable or system), and runs main.py.

# Default to this script's directory
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path

# Override with KioskSystemPath if it is set and valid
if ($env:KioskSystemPath -and (Test-Path $env:KioskSystemPath)) {
    $RootDir = $env:KioskSystemPath
}

# Activate the Python environment (sets $env:PYTHON to portable or system Python)
. (Join-Path $RootDir "setup\python_env\activate.ps1")

# Run main.py, forwarding any arguments (e.g. --no-kiosk, --debug, --validate)
& $env:PYTHON (Join-Path $RootDir "main.py") @args
