# Set_Enviroment_Path.ps1
#
# Stores the project's root path in the user's KioskSystemPath environment
# variable so the run scripts and any scheduled services can reliably locate the
# project no matter which drive/folder the portable copy is running from.

Write-Host "Setting the KioskSystemPath environment variable..." -ForegroundColor Cyan

# Project root = the folder that contains this setup/ directory
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootPath = (Resolve-Path (Join-Path $ScriptDir "..")).Path

# Store it for the current user (persists across reboots)
[Environment]::SetEnvironmentVariable("KioskSystemPath", $RootPath, "User")

# Also set it for the current session so it is usable immediately
$env:KioskSystemPath = $RootPath

Write-Host "KioskSystemPath set to: $RootPath" -ForegroundColor Green
