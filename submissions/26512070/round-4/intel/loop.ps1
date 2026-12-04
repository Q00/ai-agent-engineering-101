# Operator loop (meta-harness). Every 15 min: health watch (ops/HEALTH.md) and experiment log (ops/EXPERIMENTS.md).
# Every hour: market intelligence (data/intel.db), data catalog (data/CATALOG.md), today's report so far.
# After midnight: yesterday's final daily report (ops/reports/daily-YYYY-MM-DD.md).
param([int]$Hours = 24, [int]$TickMinutes = 15)
$py = "$env:LOCALAPPDATA\Programs\Python\Python314\python.exe"
$n = 0
while ($true) {
  & $py -I -X utf8 "$PSScriptRoot\people_check.py" | Out-Null
  & $py -I -X utf8 "$PSScriptRoot\health.py" | Out-Null
  & $py -I -X utf8 "$PSScriptRoot\experiments.py" | Out-Null
  if ($n % 4 -eq 0) {
    & $py -I -X utf8 "$PSScriptRoot\build_intel.py" --hours $Hours | Out-Null
    & $py -I -X utf8 "$PSScriptRoot\catalog.py" | Out-Null
    & $py -I -X utf8 "$PSScriptRoot\daily_report.py" | Out-Null
    $y = (Get-Date).AddDays(-1).ToString("yyyy-MM-dd")
    if (-not (Test-Path "$PSScriptRoot\..\agent\ops\reports\daily-$y.final")) {
      & $py -I -X utf8 "$PSScriptRoot\daily_report.py" --day $y | Out-Null
      New-Item -ItemType File "$PSScriptRoot\..\agent\ops\reports\daily-$y.final" -Force | Out-Null
    }
  }
  "tick $n at $(Get-Date -Format 'MM-dd HH:mm')"
  $n++
  Start-Sleep ($TickMinutes * 60)
}
