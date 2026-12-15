. "$PSScriptRoot\approved-forge-ops.ps1"
if(-not (Test-Path -LiteralPath "$Forge\.installed")){throw 'Missing protected installation'}
if((Get-Content -LiteralPath "$Project\policy.json" -Raw|ConvertFrom-Json).allow_restock -ne $false){
    throw 'Purchasing must be explicitly paused for this pilot'
}
if((Get-ScheduledTask -TaskName $Worker).State -notin 'Ready','Disabled'){throw 'Worker not stopped'}
WriteSwitch $true
try{
    Enable-ScheduledTask -TaskName $Worker | Out-Null
    Start-ScheduledTask -TaskName $Worker
}catch{
    WriteSwitch $false
    throw
}
