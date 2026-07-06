# =========================================================
# Kiosk Watchdog Service
# =========================================================
# Role: ensure Recovery Service is always running
# =========================================================

$RecoveryScriptPath = Join-Path $env:KioskSystemPath "setup\services\recovery_service.ps1"
$CheckInterval = 10

Write-Host "[Watchdog] Started" -ForegroundColor Green

function Is-RecoveryRunning {
    return Get-CimInstance Win32_Process |
        Where-Object {
            $_.CommandLine -like "*recovery_service.ps1*"
        }
}

while ($true) {

    Start-Sleep -Seconds $CheckInterval

    $running = Is-RecoveryRunning

    if (-not $running) {

        Write-Host "[Watchdog] Recovery Service DOWN -> restarting" -ForegroundColor Yellow

        Start-Process powershell.exe `
            -ArgumentList "-ExecutionPolicy Bypass -File `"$RecoveryScriptPath`"" `
            -WindowStyle Hidden
    }
}