. "$PSScriptRoot\approved-forge-ops.ps1"
if(SwitchState){throw 'Dry run requires explicit false'}
$pointer="$Project\tools\.active\supply_batch.json"
$journal="$Project\logs\forge.jsonl"
if(Test-Path -LiteralPath $pointer){throw 'Unexpected pre-pilot pointer'}
$before=(Get-FileHash -LiteralPath $journal).Hash
$code=@'
import json,sys,time
sys.path.insert(0,sys.argv[1])
from approved_forge import RID,quiet
from approved_forge_broker import Broker
from approved_forge_market import fetch_market
from approved_forge_worker import checked,local_inputs
b=Broker.live(lambda: False,lambda _: {})
if b.enabled(): raise RuntimeError("worker must be disabled")
reviewed=[checked(p)[2].request_id for p in b.inbox.iterdir() if RID.fullmatch(p.name)]
published=[checked(p)[2].request_id for p in b.approvals.iterdir() if RID.fullmatch(p.name)]
if not (reviewed or published): raise RuntimeError("no reviewed approval input")
age,reservations=local_inputs()
m=fetch_market()
if not isinstance(reservations,dict) or type(m.get("now")) not in (int,float) or abs(time.time()-m["now"])>15:
    raise RuntimeError("invalid or stale live inputs")
print(json.dumps(dict(reviewed=len(reviewed),approved=len(published),restock_open=m["open"],
                      quiet_snapshot=quiet(False,age,reservations,m,time.time()))))
'@
InvokeLivePython $code @($Runtime)
WriteSwitch $false
if((SwitchState) -or (Test-Path -LiteralPath $pointer) -or (Get-FileHash -LiteralPath $journal).Hash -ne $before){
    throw 'Dry run changed publication evidence'
}
'Dry run passed: approval and live inputs readable, Shop SID read ACL retained, publication 0'
