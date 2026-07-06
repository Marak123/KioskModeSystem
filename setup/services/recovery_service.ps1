# =========================================================
# Kiosk Recovery Service
# =========================================================
# Role: restart KioskMode app if it crashes
# =========================================================

$KioskProcessName = "python"
$KioskStartCommand = "cmd.exe /c $env:KioskSystemPath\run.bat"
$CheckInterval = 5

Write-Host "[RecoveryService] Started" -ForegroundColor Green

while ($true) {

    Start-Sleep -Seconds $CheckInterval

    $kiosk = Get-Process $KioskProcessName -ErrorAction SilentlyContinue

    if (-not $kiosk) {

        Write-Host "[RecoveryService] Kiosk DOWN -> restarting" -ForegroundColor Red

        Start-Process cmd.exe -ArgumentList "/c $KioskStartCommand"
    }
}