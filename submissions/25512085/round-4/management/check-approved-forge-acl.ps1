# Disposable ACL proof only: two distinct scheduled-task SIDs, no live paths or tasks.
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$tag='AquariumForgeAcl-'+[guid]::NewGuid().ToString('N')
$root=Join-Path 'C:\ProgramData' $tag
$registered=@()
$acl=[Security.AccessControl.DirectorySecurity]::new()
$acl.SetAccessRuleProtection($true,$false)
foreach($id in 'S-1-5-18','S-1-5-32-544'){
    $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
        [Security.Principal.SecurityIdentifier]::new($id),'FullControl','ContainerInherit, ObjectInherit','None','Allow'))
}
[void][IO.Directory]::CreateDirectory($root,$acl)
foreach($n in 'approvals','shop-inbox','results','pointers','runner'){
    [void][IO.Directory]::CreateDirectory("$root\$n")
}
foreach($n in 'switch.json','approvals\approved.json','results\state.json','pointers\active.json'){
    [IO.File]::WriteAllText("$root\$n",'fixture')
}
function Grant($path,$sid,$mask){
    & icacls.exe $path /grant "*${sid}:$mask" /q | Out-Null
    if($LASTEXITCODE -ne 0){throw 'ACL grant failed'}
}
function Probe($role,$body){
    $task="$tag-$role"
    $path="$root\runner\$role.ps1"
    $script=@'
$ErrorActionPreference='Stop'
function NoWrite($path){
    try { [IO.File]::Open($path,'Open','Write').Dispose() }
    catch { if($_.Exception.GetBaseException() -is [UnauthorizedAccessException]){return};throw }
    throw 'unexpected write permission'
}
'@
    [IO.File]::WriteAllText($path,"$script`n"+'$root='+ "'$root'`ntry { $body ; exit 0 } catch { exit 10 }")
    $principal=New-ScheduledTaskPrincipal -UserId 'LOCAL SERVICE' -LogonType ServiceAccount -ProcessTokenSidType Unrestricted
    $action=New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
        -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$path`""
    $settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Seconds 45)
    Register-ScheduledTask -TaskName $task -Principal $principal -Action $action -Settings $settings | Out-Null
    $script:registered+=@($task)
    $sid=([Security.Principal.NTAccount]::new('NT TASK',$task)).Translate([Security.Principal.SecurityIdentifier]).Value
    Grant $root $sid '(RX)'
    Grant "$root\runner" $sid '(RX)'
    Grant $path $sid '(RX)'
    return $sid
}
function RunProbe($task){
    Start-ScheduledTask -TaskName $task
    $until=(Get-Date).AddSeconds(20)
    do{
        Start-Sleep -Milliseconds 300
        $info=Get-ScheduledTaskInfo -TaskName $task
        if($info.LastRunTime.Year -gt 2000 -and $info.LastTaskResult -notin 267009,267011 `
            -and (Get-ScheduledTask -TaskName $task).State -eq 'Ready'){
            if($info.LastTaskResult -ne 0){throw "$task failed: $($info.LastTaskResult)"}
            return
        }
    }while((Get-Date) -lt $until)
    throw "$task did not finish"
}
try {
    $shop=Probe 'shop' @'
foreach($p in 'switch.json','approvals\approved.json','pointers\active.json'){
    if([IO.File]::ReadAllText("$root\$p") -ne 'fixture'){throw 'required read denied'}
    NoWrite "$root\$p"
}
NoWrite "$root\results\state.json"
[IO.File]::Open("$root\shop-inbox\request.json",'CreateNew','Write').Dispose()
NoWrite "$root\shop-inbox\request.json"
'@
    $worker=Probe 'worker' @'
if(-not (Test-Path -LiteralPath "$root\shop-inbox\request.json")){throw 'missing request'}
[IO.File]::ReadAllBytes("$root\shop-inbox\request.json") | Out-Null
NoWrite "$root\shop-inbox\request.json"
NoWrite "$root\switch.json"
foreach($p in 'results\state.json','pointers\active.json','approvals\approved.json'){
    [IO.File]::Open("$root\$p",'Open','Write').Dispose()
}
'@
    if($shop -eq $worker){throw 'task SIDs were not distinct'}
    foreach($sid in $shop,$worker){Grant "$root\switch.json" $sid '(R)'}
    foreach($n in 'approvals','pointers'){Grant "$root\$n" $shop '(OI)(CI)(RX)'}
    Grant "$root\shop-inbox" $shop '(RX,WD)'
    Grant "$root\shop-inbox" $shop '(OI)(IO)(R)'
    Grant "$root\shop-inbox" 'S-1-3-4' '(OI)(IO)(RC)'
    Grant "$root\shop-inbox" $worker '(OI)(CI)(RX)'
    foreach($n in 'approvals','pointers','results'){Grant "$root\$n" $worker '(OI)(CI)(M)'}
    RunProbe "$tag-shop"
    RunProbe "$tag-worker"
    'Clone ACL proof passed: distinct task SIDs; production unchanged'
}finally{
    foreach($task in $registered){Unregister-ScheduledTask -TaskName $task -Confirm:$false}
}
