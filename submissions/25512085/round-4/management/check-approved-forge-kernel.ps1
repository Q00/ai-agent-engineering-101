# Isolated experiment only: unique clone task, never use the Shop task or files for execution.
param([Parameter(Mandatory=$true)][string]$Stage,[switch]$WorkerRoundTrip,
      [ValidateSet('supply_stock','supply_batch')][string]$ReplacementTool)
$replacement=[bool]$ReplacementTool
if($replacement -and $WorkerRoundTrip){throw 'Select only one fixture mode'}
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
if($WorkerRoundTrip){
    foreach($n in 'approved_forge_worker_clone.py','approved_forge_control.py'){
        Copy-Item -LiteralPath "$Stage\$n" -Destination $runtime
    }
    Copy-Item -LiteralPath "$a\client-app\round4\forge_runner.py" -Destination $runtime
    if((Get-FileHash "$runtime\forge_runner.py").Hash -ne '0302B77C85EFA223302B4C0CEB6192C9BF1CDDC50F1A3F332E07D814BA4A6002'){
        throw 'permission parser changed; review before reuse'
    }
}
$candidate=if($replacement){"$Stage\replacement\$ReplacementTool"}else{"$Stage\supply_batch"}
foreach($n in 'logic.py','test.py','permission.yml'){
    Copy-Item -LiteralPath "$candidate\$n" -Destination "$job\input"
}
$baseStock=if($replacement){"$Stage\replacement\supply_stock\logic.py"}else{"$a\project\tools\supply_stock\logic.py"}
Copy-Item -LiteralPath $baseStock -Destination "$job\work\tools\supply_stock"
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
name='$ReplacementTool' or 'supply_batch'
version,base=1,None
if '$ReplacementTool':
    APPROVED=json.loads((Path(r'$Stage')/'replacement'/'verification.json').read_bytes())['sha256'][name]
    version,base={'supply_stock':(8,'46a79f968271b4c84d0f741f836d9ad741e1a60125e42e02ed290c24cf6d3dbb'),
                  'supply_batch':(2,'3e58d61762e260e17f40c9b678dd623dc61d37d98948ff8284a0bedbbc625c45')}[name]
files={f:(p/f).read_bytes() for f in APPROVED}
meta=dict(schema=1,request_id='$id',tool=name,expires_at=now+600,base_bundle_sha=base,
          version=version,sha256=APPROVED,review_sha='0'*64)
pack=validate(meta,files,now)
with (p/'dispatch.json').open('xb') as f:
    f.write(canonical(dict(approval=meta,bundle_sha=pack.bundle_sha,validated_at=now,kernel_probes=True,
                           loopback_probe_port=$probePort)))
"@
$code|& "$runtime\python.exe" -I -B -X utf8 -
if($LASTEXITCODE -ne 0){throw 'fixture preparation failed'}
if($WorkerRoundTrip){
    $setup=@"
import json,shutil,sys
from pathlib import Path
sys.path.insert(0,r'$runtime')
from approved_forge import canonical,digest
p=Path(r'$root'); b=p/'broker'
for name in ('approvals','requests','results','shop-inbox','logs','tools/.active','tools/.versions'):
    (b/name).mkdir(parents=True,exist_ok=True)
(b/'.approved-forge-clone').touch()
(b/'switch.json').write_bytes(b'{"enabled":false}')
(b/'idle.fixture').write_bytes(b'closed-and-idle')
src=p/'job'/'input'
meta=json.loads((src/'dispatch.json').read_bytes())['approval']
review=dict(replay_turns=300,real_utterances=True,wrong_issuances=0,fixture=True)
meta['review_sha']=digest(canonical(review))
(b/'reviewed.json').write_bytes(canonical(meta))
(b/'review.json').write_bytes(canonical(review))
shutil.copytree(src,b/'inbox'/meta['request_id'],ignore=shutil.ignore_patterns('dispatch.json'))
"@
    $setup|& "$runtime\python.exe" -I -B -X utf8 -
    if($LASTEXITCODE -ne 0){throw 'worker fixture preparation failed'}
}
$app=& "$runtime\python.exe" -I -B -X utf8 "$runtime\approved_forge_kernel_clone.py" --sid
if($LASTEXITCODE -ne 0 -or $app -notmatch '^S-1-15-2-(\d+-){6}\d+$'){throw 'clone package SID failed'}
    $principal=New-ScheduledTaskPrincipal -UserId 'LOCAL SERVICE' -LogonType ServiceAccount -ProcessTokenSidType Unrestricted
    $entry=if($WorkerRoundTrip){'approved_forge_worker_clone.py'}else{'approved_forge_kernel_clone.py'}
    $action=New-ScheduledTaskAction -Execute "$runtime\python.exe" -WorkingDirectory $runtime `
        -Argument "-I -B -X utf8 `"$runtime\$entry`""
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
    if($WorkerRoundTrip){
        Grant "$root\broker" $sid '(RX)'
        foreach($n in 'reviewed.json','review.json','idle.fixture','switch.json','.approved-forge-clone'){
            Grant "$root\broker\$n" $sid '(R)'
        }
        Grant "$root\broker\inbox" $sid '(OI)(CI)(RX)'
        foreach($n in 'approvals','requests','results','shop-inbox','logs','tools'){
            Grant "$root\broker\$n" $sid '(OI)(CI)(M)'
        }
        function InvokeWorker($records){
            Start-ScheduledTask -TaskName $task
            $until=(Get-Date).AddSeconds(35)
            do{
                Start-Sleep -Milliseconds 400
                $rows=@(Get-Content -LiteralPath "$job\receipt\worker.jsonl" -ErrorAction SilentlyContinue)
                if($rows.Count -ge $records -and (Get-ScheduledTask -TaskName $task).State -eq 'Ready'){
                    return $rows
                }
            }while((Get-Date) -lt $until)
            if(Test-Path "$job\receipt\child.log"){Get-Content "$job\receipt\child.log" -Tail 8 | Out-Host}
            throw "worker probe incomplete: $((Get-ScheduledTaskInfo -TaskName $task).LastTaskResult)"
        }
        $disabled=@(InvokeWorker 1)
        if(($disabled[0]|ConvertFrom-Json).status -ne 'disabled'){throw 'default off not observed'}
        $control="import runpy,sys; p=sys.argv.pop(1); sys.path.insert(0,p); runpy.run_path(p+'/approved_forge_control.py',run_name='__main__')"
        & "$runtime\python.exe" -I -B -X utf8 -c $control $runtime --clone "$root\broker" enable
        if($LASTEXITCODE -ne 0){throw 'clone enable failed'}
        Grant "$root\broker\switch.json" $sid '(R)'
        $rows=@(InvokeWorker 3)
        $done=$rows[2]|ConvertFrom-Json
        $pointer="$root\broker\tools\.active\supply_batch.json"
        if($done.status -ne 'published_once' -or -not (Test-Path $pointer) -or $listener.Pending()){
            throw 'worker publish failed'
        }
        $out=Get-Content "$job\work\report.json" -Raw|ConvertFrom-Json
        if($out.bundle_sha -ne $done.bundle_sha -or @($out.cases).Count -ne 9 -or $out.paid -ne 0){
            throw 'worker sandbox result mismatch'
        }
        & "$runtime\python.exe" -I -B -X utf8 -c $control $runtime --clone "$root\broker" disable
        if($LASTEXITCODE -ne 0){throw 'clone disable failed'}
        & "$runtime\python.exe" -I -B -X utf8 -c $control $runtime --clone "$root\broker" rollback-pointer $id $done.bundle_sha
        if($LASTEXITCODE -ne 0 -or (Test-Path $pointer)){throw 'clone pointer rollback failed'}
        "worker_roundtrip=passed cases=9 paid=0 bundle=$($done.bundle_sha)"
        return
    }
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
    $expectedCases=if($ReplacementTool -eq 'supply_stock'){0}else{9}
    if($listener.Pending() -or -not $fixture.passed -or $fixture.paid -ne 0 -or $fixture.bundle_sha -ne $dispatch.bundle_sha -or @($fixture.cases).Count -ne $expectedCases){
        throw 'Test digest or result mismatch'
    }
    $fixture|ConvertTo-Json -Compress
} finally {
    $listener.Stop()
    if($registered){
        if((Get-ScheduledTask -TaskName $task).State -eq 'Running'){Stop-ScheduledTask -TaskName $task}
        Unregister-ScheduledTask -TaskName $task -Confirm:$false
        if($WorkerRoundTrip -and (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue)){
            throw 'clone worker was not unregistered'
        }
    }
}
