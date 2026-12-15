. "$PSScriptRoot\approved-forge-ops.ps1"
WriteSwitch $false
Disable-ScheduledTask -TaskName $Worker | Out-Null
