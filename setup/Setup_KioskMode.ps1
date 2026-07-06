# =========================================================
# KioskMode System Installer
# =========================================================
# Configures a Windows machine as a kiosk:
#   - Auto-login for a chosen user
#   - Disables sleep / display timeout
#   - Disables notifications
#   - Sets run.bat as the login shell (kiosk mode)
#   - Optionally applies custom login/lock-screen images (setup/assets)
#
# This is an ADVANCED, OPTIONAL, machine-wide setup. Review it before running.
# You can also just run "python main.py" without any of this.
#
# Run as Administrator.
# =========================================================

# ------------------------- CONFIGURE ME -------------------------
# Active Directory domain for the auto-login user. Leave empty ("") for a
# local account (the local computer name is used automatically).
$Domain = ""
# ----------------------------------------------------------------

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host "Run as Administrator" -ForegroundColor Red
    pause
    exit
}

Write-Host "=== KioskMode Installer ===" -ForegroundColor Cyan

# Activate the Python environment (portable or system)
. (Join-Path $PSScriptRoot "python_env\activate.ps1")

# ---------------------------------------------------------
# USER DATA
# ---------------------------------------------------------
$AutoLoginUser = Read-Host "Enter Windows username for auto login"

$SecurePassword = Read-Host "Enter password" -AsSecureString
$BSTR = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecurePassword)
$AutoLoginPassword = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($BSTR)

# ---------------------------------------------------------
# CURRENT USER SID (for HKEY_USERS writes)
# ---------------------------------------------------------
# Use the SID of the user running this script. For a kiosk you normally run the
# installer while logged in as the kiosk user (with admin rights).
$user_id = ([System.Security.Principal.WindowsIdentity]::GetCurrent()).User.Value
Write-Host "Current user SID: $user_id" -ForegroundColor Green

# ---------------------------------------------------------
# PATHS
# ---------------------------------------------------------
# Project root = the folder that contains this setup/ directory.
$RootPath = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

# Store the root path so run scripts and services can locate the project.
[Environment]::SetEnvironmentVariable("KioskSystemPath", $RootPath, "User")

$RunBat = Join-Path $RootPath "run.bat"
$ConfigEditor = Join-Path $RootPath "tools\ConfigEditor.bat"

# $RecoveryService = Join-Path $RootPath "setup\services\recovery_service.ps1"
# $WatchdogService = Join-Path $RootPath "setup\services\watchdog_service.ps1"

# ---------------------------------------------------------
# CHECK FILES
# ---------------------------------------------------------
if (-not (Test-Path $RunBat)) {
    Write-Host "run.bat not found:" -ForegroundColor Red
    Write-Host $RunBat
    pause
    exit
}

if (-not (Test-Path $ConfigEditor)) {
    Write-Host "ConfigEditor not found" -ForegroundColor Yellow
}

# ---------------------------------------------------------
# CHECK BROWSERS
# ---------------------------------------------------------
Write-Host "Checking browsers..." -ForegroundColor Cyan

$EdgeFound = Test-Path "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
$FirefoxFound = Test-Path "$env:ProgramFiles\Mozilla Firefox\firefox.exe"

Write-Host ("Edge: " + $(if ($EdgeFound) { "OK" } else { "MISSING" })) -ForegroundColor Gray
Write-Host ("Firefox: " + $(if ($FirefoxFound) { "OK" } else { "MISSING" })) -ForegroundColor Gray

# ---------------------------------------------------------
# POWER SETTINGS (never sleep, never turn off the display)
# ---------------------------------------------------------
Write-Host "Power settings..." -ForegroundColor Cyan

powercfg /change standby-timeout-ac 0
powercfg /change monitor-timeout-ac 0
powercfg /change standby-timeout-dc 0
powercfg /change monitor-timeout-dc 0

# ---------------------------------------------------------
# AUTO LOGIN
# ---------------------------------------------------------
Write-Host "Configuring auto login..." -ForegroundColor Cyan

# For a local account, the domain is the computer name.
$LoginDomain = if ([string]::IsNullOrWhiteSpace($Domain)) { $env:COMPUTERNAME } else { $Domain }

Set-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" AutoAdminLogon "1"
Set-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" ForceAutoLogon "0"
Set-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" ForceUnlockLogon "0"
Set-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" DefaultUserName $AutoLoginUser
Set-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" DefaultPassword $AutoLoginPassword
Set-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" DefaultDomainName $LoginDomain

# -------------------------------
# DISABLE NOTIFICATIONS
# -------------------------------
$explorer = "Registry::HKEY_USERS\$user_id\Software\Policies\Microsoft\Windows\Explorer"

if (-not (Test-Path $explorer)) {
    New-Item $explorer -Force | Out-Null
}

Set-ItemProperty $explorer DisabledNotificationCenter 1 -Type DWord

Set-ItemProperty "Registry::HKEY_USERS\$user_id\Software\Microsoft\Windows\CurrentVersion\PushNotifications" ToastEnabled 0 -Type DWord
Set-ItemProperty "Registry::HKEY_USERS\$user_id\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings" NOC_GLOBAL_SETTING_ALLOW_TOASTS 0 -Type DWord

# ---------------------------------------------------------
# REGISTER SERVICES (TASK SCHEDULER) - optional, disabled by default
# ---------------------------------------------------------
# Uncomment to auto-start the recovery/watchdog services on login.
# $TargetUser = if ([string]::IsNullOrWhiteSpace($Domain)) { $AutoLoginUser } else { "$Domain\$AutoLoginUser" }
#
# schtasks /create /tn "KioskRecoveryService" `
#     /tr "powershell.exe -ExecutionPolicy Bypass -File $RecoveryService" `
#     /sc onlogon /ru $TargetUser /rl highest /f | Out-Null
#
# schtasks /create /tn "KioskWatchdogService" `
#     /tr "powershell.exe -ExecutionPolicy Bypass -File $WatchdogService" `
#     /sc onlogon /ru $TargetUser /rl highest /f | Out-Null

# =========================================================
# SHELL = run.bat (KIOSK MODE)
# =========================================================
$Shell = Join-Path $RootPath "run.bat"
Set-ItemProperty -Path "Registry::HKEY_USERS\$user_id\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" -Name "Shell" -Value `"$Shell`" -Type String

# =========================================================
# CUSTOM USER PICTURES & LOCK SCREEN (optional)
# =========================================================
# Only runs if you supply your own images in setup/assets/. This folder is not
# shipped with the project - create it and add your own branding if you want it.
$distPath = Join-Path $PSScriptRoot "assets"

if (Test-Path $distPath) {
    # Source and destination paths
    $userPicturesPath = "C:\ProgramData\Microsoft\User Account Pictures"
    $backupPath = Join-Path $userPicturesPath "backup"
    $lockScreenDest = "C:\Windows\Resources\Themes\DesktopBackground\kiosk_wallpaper.jpg"

    # 1. Create the backup folder if it does not exist
    if (-not (Test-Path $backupPath)) {
        New-Item -ItemType Directory -Path $backupPath -Force | Out-Null
        Write-Host "Backup path created: $backupPath" -ForegroundColor Cyan
    }

    # 2. Back up and replace the default User Account Pictures
    $images = Get-ChildItem -Path $userPicturesPath -File | Where-Object { $_.Extension -match "bmp|png|jpg" }

    foreach ($img in $images) {
        # Copy to backup
        Copy-Item -Path $img.FullName -Destination $backupPath -Force

        # If assets/ contains a file with the same name, replace it
        $customImg = Join-Path $distPath $img.Name
        if (Test-Path $customImg) {
            Copy-Item -Path $customImg -Destination $img.FullName -Force
            Write-Host "Updated image: $($img.Name)" -ForegroundColor Green
        }
    }

    # 3. Replace the lock-screen wallpaper (assets/wallpaper.jpg)
    $wallpaperSrc = Join-Path $distPath "wallpaper.jpg"

    if (Test-Path $wallpaperSrc) {
        $lockScreenDir = Split-Path $lockScreenDest
        if (-not (Test-Path $lockScreenDir)) {
            New-Item -ItemType Directory -Path $lockScreenDir -Force | Out-Null
        }
        Copy-Item -Path $wallpaperSrc -Destination $lockScreenDest -Force
        Write-Host "Updated lock screen wallpaper: $lockScreenDest" -ForegroundColor Green
    }
}
else {
    Write-Host "No setup/assets folder - skipping custom images." -ForegroundColor Gray
}

# ---------------------------------------------------------
# DONE
# ---------------------------------------------------------
Write-Host ""
Write-Host "INSTALL COMPLETE" -ForegroundColor Green
Write-Host ""
