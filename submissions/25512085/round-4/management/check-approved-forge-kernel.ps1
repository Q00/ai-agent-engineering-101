# Isolated experiment only: unique clone task, never use the Shop task or files for execution.
param([Parameter(Mandatory=$true)][string]$Stage)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$a='C:\ProgramData\AquariumMarketApproval'
$id=[guid]::NewGuid().ToString('N')
$task="AquariumForgeClone-$id"
$root=Join-Path 'C:\ProgramData' $task
$runtime="$root\runtime"
$job="$root\job"
$ops='S-1-5-32-544'
$system='S-1-5-18'
$local='S-1-5-19'
$base=Get-ScheduledTask -TaskName 'Aquarium Market Shop'
if($base.Principal.UserId -ne 'LOCAL SERVICE' -or $base.Principal.ProcessTokenSidType -ne 'Unrestricted'){
    throw 'Unexpected Shop principal; not replicating'
}
$acl=[Security.AccessControl.DirectorySecurity]::new()
$acl.SetAccessRuleProtection($true,$false)
foreach($who in $ops,$system){
    $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
        [Security.Principal.SecurityIdentifier]::new($who),'FullControl','ContainerInherit, ObjectInherit','None','Allow'))
}
[void][IO.Directory]::CreateDirectory($root,$acl)
foreach($dir in $runtime,$job,"$job\input","$job\work","$job\receipt","$job\work\tools\supply_stock"){
    [void][IO.Directory]::CreateDirectory($dir)
}
function Grant($path,$sid,$access){
    & icacls.exe $path /grant:r "*${sid}:$access" /q
    if($LASTEXITCODE -ne 0){throw 'clone ACL failed'}
}
$source="$a\tool-forge\isolation\runtime"
# Copy runtime only, not old candidate files/configuration or environment.
foreach($n in 'DLLs','Lib','python.exe','python3.dll','python312.dll','vcruntime140.dll','vcruntime140_1.dll','isolated_run.py'){
    Copy-Item -LiteralPath "$source\$n" -Destination $runtime -Recurse
}
[IO.File]::WriteAllLines("$runtime\python312._pth",@('.','Lib','DLLs','Lib/site-packages','import site'),[Text.Encoding]::ASCII)
foreach($n in 'approved_forge.py','approved_forge_broker.py','approved_forge_fixture_runner.py','approved_forge_kernel_clone.py'){
    Copy-Item -LiteralPath "$Stage\$n" -Destination $runtime
}
foreach($n in 'logic.py','test.py','permission.yml'){
    Copy-Item -LiteralPath "$Stage\supply_batch\$n" -Destination "$job\input"
}
Copy-Item -LiteralPath "$a\project\tools\supply_stock\logic.py" -Destination "$job\work\tools\supply_stock"
[IO.File]::WriteAllText("$job\work\policy.json",'{"allow_restock":false}',[Text.Encoding]::ASCII)
[IO.File]::WriteAllText("$job\private-control",'fixture, not a secret',[Text.Encoding]::ASCII)
$listener=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
$registered=$false
try {
$listener.Start()
$probePort=$listener.LocalEndpoint.Port
$client=[Net.Sockets.TcpClient]::new()
try{
    $client.Connect([Net.IPAddress]::Loopback,$probePort)
    $accepted=$listener.AcceptTcpClient()
    $accepted.Dispose()
}finally{$client.Dispose()}
$code=@"
import json,sys,time
from pathlib import Path
sys.path.insert(0,r'$runtime')
from approved_forge import canonical,validate
sys.path.insert(0,r'$Stage')
from verify_approved_forge import APPROVED
p=Path(r'$job')/'input'; now=int(time.time())
files={f:(p/f).read_bytes() for f in APPROVED}
meta=dict(schema=1,request_id='$id',tool='supply_batch',expires_at=now+600,base_bundle_sha=None,
          version=1,sha256=APPROVED,review_sha='0'*64)
pack=validate(meta,files,now)
with (p/'dispatch.json').open('xb') as f:
    f.write(canonical(dict(approval=meta,bundle_sha=pack.bundle_sha,validated_at=now,kernel_probes=True,
                           loopback_probe_port=$probePort)))
"@
$code|& "$runtime\python.exe" -I -B -X utf8 -
if($LASTEXITCODE -ne 0){throw 'fixture preparation failed'}
$app=& "$runtime\python.exe" -I -B -X utf8 "$runtime\approved_forge_kernel_clone.py" --sid
if($LASTEXITCODE -ne 0 -or $app -notmatch '^S-1-15-2-(\d+-){6}\d+$'){throw 'clone package SID failed'}
    $principal=New-ScheduledTaskPrincipal -UserId 'LOCAL SERVICE' -LogonType ServiceAccount -ProcessTokenSidType Unrestricted
    $action=New-ScheduledTaskAction -Execute "$runtime\python.exe" -WorkingDirectory $runtime `
        -Argument "-I -B -X utf8 `"$runtime\approved_forge_kernel_clone.py`""
    $settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 1)
    Register-ScheduledTask -TaskName $task -Action $action -Principal $principal -Settings $settings|Out-Null
    $registered=$true
    $sid=([Security.Principal.NTAccount]::new('NT TASK',$task)).Translate([Security.Principal.SecurityIdentifier]).Value
    foreach($dir in $root,$job){
        Grant $dir $sid '(RX)'
        Grant $dir $app '(RX)'
    }
    foreach($dir in $runtime,"$job\input"){
        Grant $dir $sid '(OI)(CI)(RX)'
        Grant $dir $app '(OI)(CI)(RX)'
    }
    Grant "$job\work" $sid '(OI)(CI)(M)'
    Grant "$job\work" $app '(OI)(CI)(M)'
    & icacls.exe "$job\work" /setintegritylevel '(OI)(CI)L' /q
    if($LASTEXITCODE -ne 0){throw 'clone integrity label failed'}
    Grant "$job\receipt" $sid '(OI)(CI)(M)'
    Grant "$job\private-control" $sid '(R)'
    "clone=$root"
    Start-ScheduledTask -TaskName $task
    $until=(Get-Date).AddSeconds(35)
    do{
        if(Test-Path "$job\receipt\launcher.json"){break}
        Start-Sleep -Milliseconds 500
    }while((Get-Date) -lt $until)
    if(-not (Test-Path "$job\receipt\launcher.json")){
        $state=Get-ScheduledTaskInfo -TaskName $task
        throw "No launcher receipt; task code $($state.LastTaskResult)"
    }
    $k=Get-Content "$job\receipt\launcher.json" -Raw|ConvertFrom-Json
    $k|ConvertTo-Json -Compress
    if($k.exit -ne 0 -or -not $k.appcontainer -or $k.capabilities -ne 0 -or $k.job_active_process_limit -ne 1){
        Get-Content "$job\receipt\child.log" -Tail 12 -ErrorAction SilentlyContinue
        throw 'Kernel fixture failed'
    }
    $fixture=Get-Content "$job\work\report.json" -Raw|ConvertFrom-Json
    $dispatch=Get-Content "$job\input\dispatch.json" -Raw|ConvertFrom-Json
    if($listener.Pending() -or -not $fixture.passed -or $fixture.paid -ne 0 -or $fixture.bundle_sha -ne $dispatch.bundle_sha -or @($fixture.cases).Count -ne 9){
        throw 'Test digest or result mismatch'
    }
    $fixture|ConvertTo-Json -Compress
} finally {
    $listener.Stop()
    if($registered){
        if((Get-ScheduledTask -TaskName $task).State -eq 'Running'){Stop-ScheduledTask -TaskName $task}
        Unregister-ScheduledTask -TaskName $task -Confirm:$false
    }
}
