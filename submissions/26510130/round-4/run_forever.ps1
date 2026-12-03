# Restarts run.ps1 whenever the kit exits (crash, tunnel timeout). Added 12-03 after the kit died silently at 12-02 20:15 and the shop was offline for 14 hours.
# Backoff: quick tunnels answer 429 when asked too often, so each fast failure doubles the wait (60 s up to 10 min); a run that lasted 10 min+ resets it.
$wait = 60
while ($true) {
    $start = Get-Date
    & powershell -ExecutionPolicy Bypass -File "$PSScriptRoot\run.ps1"
    if (((Get-Date) - $start).TotalMinutes -ge 10) { $wait = 60 } else { $wait = [Math]::Min($wait * 2, 600) }
    Write-Host "$(Get-Date -Format HH:mm:ss) [run_forever] kit exited with $LASTEXITCODE; restarting in $wait s"
    Start-Sleep -Seconds $wait
}
