# Rebuilds agent/data/intel.db and intel_summary.json every hour (competitor and market intelligence).
param([int]$Hours = 24, [int]$EveryMinutes = 60)
$py = "$env:LOCALAPPDATA\Programs\Python\Python314\python.exe"
while ($true) {
  & $py -I -X utf8 "$PSScriptRoot\build_intel.py" --hours $Hours | Out-Null
  "built at $(Get-Date -Format 'MM-dd HH:mm') exit $LASTEXITCODE"
  Start-Sleep ($EveryMinutes * 60)
}
