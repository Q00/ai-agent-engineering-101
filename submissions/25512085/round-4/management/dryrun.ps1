. "$PSScriptRoot\approved-forge-ops.ps1"
if(SwitchState){throw 'Dry run requires explicit false'}
if((Get-ScheduledTask -TaskName $Worker).State -ne 'Disabled'){throw 'Dry run requires disabled worker'}
AssertSwitchRead
$switchHash=(Get-FileHash -LiteralPath $Switch).Hash
$switchAcl=(Get-Acl -LiteralPath $Switch).Sddl
$pointer="$Project\tools\.active\supply_batch.json"
$journal="$Project\logs\forge.jsonl"
if(Test-Path -LiteralPath $pointer){throw 'Unexpected pre-pilot pointer'}
$before=(Get-FileHash -LiteralPath $journal).Hash
$code=@'
import json,math,sys,time
sys.path.insert(0,sys.argv[1])
from approved_forge import RID,quiet
from approved_forge_broker import Broker
from approved_forge_market import fetch_market
from approved_forge_worker import PROJECT,checked,local_inputs
b=Broker.live(lambda: False,lambda _: {})
if b.enabled(): raise RuntimeError("worker must be disabled")
reviewed=[checked(p)[2].request_id for p in b.inbox.iterdir() if RID.fullmatch(p.name)]
published=[checked(p)[2].request_id for p in b.approvals.iterdir() if RID.fullmatch(p.name)]
with (PROJECT / "logs" / "talk.jsonl").open("rb") as talk:
    talk.read(1)
age,reservations=local_inputs()
m=fetch_market()
if (not isinstance(reservations,dict) or type(m.get("now")) not in (int,float)
        or not math.isfinite(m["now"]) or abs(time.time()-m["now"])>15):
    raise RuntimeError("invalid or stale live inputs")
print(json.dumps(dict(reviewed=len(reviewed),approved=len(published),restock_open=m["open"],
                      quiet_snapshot=quiet(False,age,reservations,m,time.time()))))
'@
$probe=$code | & "$Runtime\python.exe" -I -B -X utf8 - $Runtime
if($LASTEXITCODE -ne 0){throw "Live inputs probe failed: $LASTEXITCODE"}
$result=$probe|ConvertFrom-Json
$probe

# Exercise the same control implementation on an ACL-matched disposable copy.
# Never replace the live switch while performing a dry run.
$scratch="$Forge\.dryrun-$([guid]::NewGuid().ToString('N'))"
$liveForge=$Forge
$liveSwitch=$Switch
try{
    [void][IO.Directory]::CreateDirectory($scratch,(Get-Acl -LiteralPath $liveForge))
    [void][IO.Directory]::CreateDirectory("$scratch\results")
    $Forge=$scratch
    $Switch="$scratch\switch.json"
    [IO.File]::Copy($liveSwitch,$Switch,$false)
    Set-Acl -LiteralPath $Switch -AclObject (Get-Acl -LiteralPath $liveSwitch)
    if((Get-Acl -LiteralPath $Switch).Sddl -cne $switchAcl){throw 'Cannot reproduce live switch ACL'}
    WriteSwitch $false
    'Switch ACL probe passed on exact-ACL copy; live switch untouched'
}finally{
    $Forge=$liveForge
    $Switch=$liveSwitch
    if(Test-Path -LiteralPath $scratch){Remove-Item -LiteralPath $scratch -Recurse}
}
if((SwitchState) -or (Get-FileHash -LiteralPath $Switch).Hash -ne $switchHash -or
   (Get-Acl -LiteralPath $Switch).Sddl -cne $switchAcl -or (Test-Path -LiteralPath $pointer) -or
   (Get-FileHash -LiteralPath $journal).Hash -ne $before){
    throw 'Dry run changed publication evidence'
}
'Publication 0: pointer absent and forge journal unchanged'
if(($result.reviewed + $result.approved) -eq 0){throw 'No reviewed approval input; full dry run not passed'}
'Dry run passed: approval and live inputs readable, Shop SID read ACL retained, publication 0'
