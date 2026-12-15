# Called only by the phase-2 cutover after its manifest and baseline checks.
function ForgeGrant($path,$sid,$mask){
    & icacls.exe $path /grant "*${sid}:$mask" /q | Out-Null
    if($LASTEXITCODE -ne 0){throw "ACL grant failed: $path"}
}
function InstallForgeWorker($stage){
    if(Test-Path -LiteralPath $Forge){throw 'Existing broker root'}
    if(Get-ScheduledTask -TaskName $Worker -ErrorAction SilentlyContinue){throw 'Existing approved worker task'}
    $acl=[Security.AccessControl.DirectorySecurity]::new()
    $acl.SetAccessRuleProtection($true,$false)
    foreach($id in 'S-1-5-18','S-1-5-32-544'){
        $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
            [Security.Principal.SecurityIdentifier]::new($id),'FullControl','ContainerInherit,ObjectInherit','None','Allow'))
    }
    [void][IO.Directory]::CreateDirectory($Forge,$acl)
    foreach($dir in 'runtime','inbox','approvals','shop-inbox','requests','results','state','diagnostics','job\input','job\work\tools\supply_stock'){
        [void][IO.Directory]::CreateDirectory((Join-Path $Forge $dir))
    }
    $source="$live\tool-forge\isolation\runtime"
    foreach($name in 'DLLs','Lib','python.exe','python3.dll','python312.dll','vcruntime140.dll','vcruntime140_1.dll','isolated_run.py'){
        Copy-Item -LiteralPath "$source\$name" -Destination $Runtime -Recurse
    }
    [IO.File]::WriteAllLines("$Runtime\python312._pth",@('.','Lib','DLLs','Lib/site-packages','import site'),[Text.Encoding]::ASCII)
    foreach($name in 'approved_forge.py','approved_forge_broker.py','approved_forge_market.py','approved_forge_worker.py','approved_forge_fixture_runner.py'){
        Copy-Item -LiteralPath "$stage\$name" -Destination $Runtime
        RequireHash "$Runtime\$name" $manifest.$name
    }
    foreach($name in 'approved-forge-ops.ps1','switch-on.ps1','switch-off.ps1','dryrun.ps1','restore-pointer.ps1'){
        Copy-Item -LiteralPath "$stage\$name" -Destination $Forge
        RequireHash "$Forge\$name" $manifest.$name
    }
    Copy-Item -LiteralPath "$kit\forge_runner.py" -Destination $Runtime
    RequireHash "$Runtime\forge_runner.py" $runnerHash
    RequireHash "$Runtime\isolated_run.py" $isolationHash
    Copy-Item -LiteralPath "$Project\tools\supply_stock\logic.py" -Destination "$Forge\job\work\tools\supply_stock"
    RequireHash "$Forge\job\work\tools\supply_stock\logic.py" $stockHash
    [IO.File]::WriteAllText("$Forge\job\work\policy.json",'{"allow_restock":false}')
    Copy-Item -LiteralPath "$stage\approved-forge-switch.default.json" -Destination $Switch
    if(SwitchState){throw 'Not default-off'}
    $app=& "$Runtime\python.exe" -I -B -X utf8 "$Runtime\approved_forge_worker.py" --sid
    if($LASTEXITCODE -ne 0 -or $app -notmatch '^S-1-15-2-(\d+-){6}\d+$'){throw 'AppContainer SID unavailable'}
    $principal=New-ScheduledTaskPrincipal -UserId 'LOCAL SERVICE' -LogonType ServiceAccount -ProcessTokenSidType Unrestricted
    $action=New-ScheduledTaskAction -Execute "$Runtime\python.exe" -WorkingDirectory $Runtime `
        -Argument "-I -B -X utf8 `"$Runtime\approved_forge_worker.py`""
    $settings=New-ScheduledTaskSettingsSet -Disable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([timespan]::Zero) `
        -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    Register-ScheduledTask -TaskName $Worker -Action $action -Principal $principal -Settings $settings `
        -Trigger (New-ScheduledTaskTrigger -AtStartup) | Out-Null
    $wsid=(TaskSid $Worker).Value
    $ssid=(TaskSid $Shop).Value
    foreach($sid in $wsid,$ssid){
        ForgeGrant $Forge $sid '(RX)'
        ForgeGrant $Switch $sid '(R)'
    }
    ForgeGrant "$Forge\approvals" $ssid '(OI)(CI)(RX)'
    ForgeGrant "$Forge\state" $ssid '(RX)'
    # Snapshot replacements inherit Shop read; private sandbox diagnostics are elsewhere.
    ForgeGrant "$Forge\state" $ssid '(OI)(IO)(R)'
    ForgeGrant "$Forge\shop-inbox" $ssid '(RX,WD)'
    ForgeGrant "$Forge\shop-inbox" $ssid '(OI)(IO)(R)'
    ForgeGrant "$Forge\shop-inbox" 'S-1-3-4' '(OI)(IO)(RC)'
    foreach($name in 'inbox','shop-inbox','runtime'){
        ForgeGrant "$Forge\$name" $wsid '(OI)(CI)(RX)'
    }
    foreach($name in 'approvals','requests','results','state','diagnostics','job\input','job\work'){
        ForgeGrant "$Forge\$name" $wsid '(OI)(CI)(M)'
    }
    ForgeGrant "$Forge\job" $wsid '(RX)'
    foreach($dir in $Forge,"$Forge\job"){ForgeGrant $dir $app '(RX)'}
    ForgeGrant "$Forge\runtime" $app '(OI)(CI)(RX)'
    ForgeGrant "$Forge\job\input" $app '(OI)(CI)(RX)'
    ForgeGrant "$Forge\job\work" $app '(OI)(CI)(M)'
    & icacls.exe "$Forge\job\work" /setintegritylevel '(OI)(CI)L' /q | Out-Null
    if($LASTEXITCODE -ne 0){throw 'AppContainer work integrity failed'}
    $active="$Project\tools\.active"
    $versions="$Project\tools\.versions"
    $pilot="$versions\supply_batch"
    if((Test-Path -LiteralPath $pilot) -or (Test-Path -LiteralPath "$active\supply_batch.json") -or
       (Test-Path -LiteralPath "$Project\tools\supply_batch")){throw 'Pilot baseline exists'}
    [void][IO.Directory]::CreateDirectory($pilot)
    foreach($dir in $versions,"$Project\tools","$Project\logs"){ForgeGrant $dir $wsid '(RX)'}
    ForgeGrant $Project $wsid '(RA)'
    ForgeGrant $pilot $wsid '(OI)(CI)(M)'
    ForgeGrant $active $wsid '(RX,WD)'
    ForgeGrant $active 'S-1-3-0' '(OI)(IO)(M)'
    ForgeGrant "$Project\logs\talk.jsonl" $wsid '(R)'
    ForgeGrant "$Project\reserved_units.json" $wsid '(R)'
    ForgeGrant "$Project\policy.json" $wsid '(R)'
    ForgeGrant "$Project\logs\forge.jsonl" $wsid '(AD,S)'
    AssertSwitchRead
    if((Get-ScheduledTask -TaskName $Worker).State -ne 'Disabled'){throw 'Worker unexpectedly enabled'}
    [IO.File]::WriteAllText("$Forge\.installed",'approved-forge-phase2')
    ForgeGrant "$Forge\.installed" $wsid '(R)'
}
