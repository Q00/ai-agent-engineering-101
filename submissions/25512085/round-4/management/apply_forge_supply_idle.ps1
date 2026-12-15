$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$root='C:\ProgramData\AquariumMarketApproval'
$project="$root\project"
$forge="$root\tool-forge\approved-forge"
$kit="$root\client-app\round4"
$runtime="$forge\runtime"
$py="$root\client-app\runtime\python.exe"
$stage=$PSScriptRoot
$shop='Aquarium Market Shop'
$worker='Aquarium Approved Forge Worker'
$plan=@(
    @('shop','agent_kit.py','agent_kit.candidate.py','F78E7F6C2F8B95666DD1EC275F40A756EBC30B82DA8D44817F531DD06D730579'),
    @('shop','approved_forge.py','approved_forge.py','251F3562AF80A5AD41C5A72B7E65EAE86025C6AC32B89AD3D4144CAFAE5EA20B'),
    @('worker','approved_forge.py','approved_forge.py','251F3562AF80A5AD41C5A72B7E65EAE86025C6AC32B89AD3D4144CAFAE5EA20B'),
    @('worker','approved_forge_worker.py','approved_forge_worker.py','5ADD8337B26F2888DA504D22779FDDCC8E142D1C50EC0529F0DAC46CEF6C9E1C'),
    @('worker','approved_forge_market.py','approved_forge_market.py','8FD18DB62237EB1FE0C40350381A83EC81241FB73C1EFC9386CC70137059C5F4'),
    @('shop','approved_forge_supply_idle.py','approved_forge_supply_idle.py','8AA2809AC2C0A9B75CDE5E4E2F6BDA1F36B88C79A12154B15140B3E34263D688'),
    @('worker','approved_forge_supply_idle.py','approved_forge_supply_idle.py','8AA2809AC2C0A9B75CDE5E4E2F6BDA1F36B88C79A12154B15140B3E34263D688')
)
$paths=@{shop=$kit;worker=$runtime}
$acl=@{}
function Hash($p){(Get-FileHash -LiteralPath $p).Hash}
function SafePath($p){
    if((Get-Item -LiteralPath $p).Attributes -band [IO.FileAttributes]::ReparsePoint){throw "Redirected: $p"}
}
function VerifySources {
    foreach($line in $plan){
        $scope,$name,$src,$sha=$line
        $dest=Join-Path $paths[$scope] $name
        SafePath "$stage\$src"
        if((Hash "$stage\$src") -ne $sha){throw "Candidate mismatch: $src"}
        if($name -eq 'approved_forge_supply_idle.py'){
            if(Test-Path -LiteralPath $dest){throw "New module already exists: $dest"}
        }else{
            SafePath $dest
            if((Hash $dest) -ne (Hash "$stage\backup\$scope\$name")){throw "Baseline mismatch: $dest"}
            $acl[$dest]=(Get-Acl -LiteralPath $dest).Sddl
        }
    }
    if((Hash "$runtime\approved_forge_broker.py") -ne (Hash "$stage\backup\worker\approved_forge_broker.py")){
        throw 'Broker drift'
    }
}
function QuietTcp {
    $socket=@(Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort 8800 -State Listen -ErrorAction SilentlyContinue)
    if($socket.Count -ne 1){return $false}
    $owner=$socket[0].OwningProcess
    $ports=@(Get-NetTCPConnection -OwningProcess $owner -State Listen|Where-Object LocalPort -ne 8800)
    return ($ports.Count -gt 0 -and -not (Get-NetTCPConnection -OwningProcess $owner -ErrorAction SilentlyContinue |
        Where-Object {$_.LocalPort -in $ports.LocalPort -and $_.State -in 'Established','SynReceived','CloseWait'}))
}
$pre=@'
import json, sys, time, urllib.request
from pathlib import Path
stage, root = map(Path, sys.argv[1:])
forge = root / "tool-forge/approved-forge"
project = root / "project"
sys.path[:0] = [str(stage), str(forge / "runtime")]
from approved_forge import quiet
from approved_forge_supply_idle import journal_idle
from tool_versions import read_version

def doc(p): return json.loads(p.read_bytes())
def must(value, reason):
    if not value: raise SystemExit(reason)

with urllib.request.urlopen("https://market.ourolabs.ai/api/restock", timeout=4) as f:
    market = json.load(f)
now = time.time()
must(quiet(False, 90, {}, market, now) and market["opens_at"]-now >= 25, "window not safely closed")
must(now-(project/"logs/talk.jsonl").stat().st_mtime >= 90, "recent customer inquiry")
res = doc(forge/"shop-state/reservations.json")
must(res["active"] == 0 and 0 <= now-res["sampled_at"] < 10, "invalid/nonzero reservation summary")
must(not any(x["until"] > now for x in doc(project/"reserved_units.json").values()), "active checkout")
must(journal_idle(project/"market_input/supply_batch_progress.jsonl", now), "purchase journal busy/recent")
must(doc(project/"policy.json")["allow_restock"] is True, "restock must remain ON")
must(doc(forge/"switch.json")["enabled"] is True, "forge switch not enabled")
for folder in ("requests", "shop-inbox"):
    for f in (forge/folder).glob("*.json"):
        if (forge/"results"/f.name).exists(): continue
        a = forge/"approvals"/f.stem/"approval.json"
        must(a.is_file() and doc(a)["expires_at"] <= now, "live pending forge request")
must(not any((forge/"results").glob("*.testing")) and not (forge/"results/.publisher.lock").exists(),
     "forge test/publication active")
active = doc(project/"logs/tool_registry.json")["active"]
for name, row in active.items():
    snap = read_version(project/"tools", name)
    must((snap.version, snap.sha, snap.bundle_sha) == (row["version"], row["sha"], row["bundle_sha"]),
         "registry drift: "+name)
pack = active["supply_batch"]
must(pack["version"] == 3 and pack["bundle_sha"] == "1f9e01f86bd92032ed8c5c334185f5a6a49538f06050c8d6c704e751360577c4",
     "supply_batch approved bundle changed")
with (project/"logs/forge.jsonl").open("rb") as f:
    must(any(row.get("bundle_sha") == pack["bundle_sha"] and row.get("passed") is True
             for row in map(json.loads, f)), "missing forge evidence")
print("preflight OK: customer quiet, zero reservations/A2A, closed, purchase idle, verified tools="+str(len(active)))
'@
function Preflight {
    $pre | & $py -I -B -X utf8 - $stage $root
}
function TaskState($task){(Get-ScheduledTask $task).State}
function WaitStopped($task){
    $deadline=(Get-Date).AddSeconds(20)
    while((TaskState $task) -ne 'Ready'){
        if((Get-Date) -ge $deadline){throw "$task did not stop"}
        Start-Sleep -Milliseconds 300
    }
}
VerifySources
$sidShop=([Security.Principal.NTAccount]::new('NT TASK',$shop)).Translate([Security.Principal.SecurityIdentifier]).Value
$sidWorker=([Security.Principal.NTAccount]::new('NT TASK',$worker)).Translate([Security.Principal.SecurityIdentifier]).Value
function InheritAllows($dir,$sid,$rights){
    $object=[Security.AccessControl.InheritanceFlags]::ObjectInherit
    return [bool]((Get-Acl -LiteralPath $dir).GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]) |
        Where-Object {$_.IdentityReference.Value -eq $sid -and $_.AccessControlType -eq 'Allow' -and
            ($_.FileSystemRights -band $rights) -eq $rights -and ($_.InheritanceFlags -band $object)})
}
$read=[Security.AccessControl.FileSystemRights]::Read
$modify=[Security.AccessControl.FileSystemRights]::Modify
foreach($pair in @(@($kit,$sidShop,$read),@($runtime,$sidWorker,$read),
    @("$forge\shop-state",$sidShop,$modify),@("$forge\shop-state",$sidWorker,$read))){
    SafePath $pair[0]
    if(!(InheritAllows $pair[0] $pair[1] $pair[2])){throw "Missing scoped ACL: $($pair[0])"}
}
$deadline=(Get-Date).AddMinutes(20)
do {
    if((TaskState $shop) -ne 'Running' -or (TaskState $worker) -ne 'Running'){throw 'Unexpected task state'}
    Preflight
    if($LASTEXITCODE -eq 0 -and (QuietTcp)){break}
    if((Get-Date) -ge $deadline){throw 'Restart conditions not met; no changes'}
    Start-Sleep -Seconds 10
}while($true)
VerifySources
$cache="$stage\quarantine-$([guid]::NewGuid().ToString('N'))"
[void][IO.Directory]::CreateDirectory($cache)
$stopped=@()
$touched=@()
try {
    Stop-ScheduledTask $worker
    $stopped+=,$worker
    WaitStopped $worker
    Preflight
    if($LASTEXITCODE -ne 0 -or !(QuietTcp)){throw 'Gate changed before Shop stop'}
    Stop-ScheduledTask $shop
    $stopped+=,$shop
    WaitStopped $shop
    if(Get-NetTCPConnection -LocalPort 8800 -State Listen -ErrorAction SilentlyContinue){throw 'Shop still listening'}
    foreach($line in $plan){
        $scope,$name,$src,$sha=$line
        $dest=Join-Path $paths[$scope] $name
        $touched+=,($line)
        [IO.File]::WriteAllBytes($dest,[IO.File]::ReadAllBytes("$stage\$src"))
        if((Hash $dest) -ne $sha -or ($acl.ContainsKey($dest) -and (Get-Acl -LiteralPath $dest).Sddl -cne $acl[$dest])){
            throw "Hash or ACL differs: $dest"
        }
        $stem=[IO.Path]::GetFileNameWithoutExtension($dest)
        Get-ChildItem "$($paths[$scope])\__pycache__\$stem.*.pyc" -ErrorAction SilentlyContinue |
            ForEach-Object {Move-Item -LiteralPath $_.FullName -Destination "$cache\$scope-$($_.Name)"}
    }
    Start-ScheduledTask $worker
    Start-ScheduledTask $shop
    $stamp=[DateTimeOffset]::Now.ToString('o')
    [IO.File]::WriteAllText("$stage\restart-at.txt",$stamp)
    Start-Sleep -Seconds 4
    if((TaskState $worker) -ne 'Running'){throw 'Worker did not remain Running'}
    "restart=$stamp worker=Running shop=$(TaskState $shop)"
}catch{
    foreach($name in $stopped){
        if((TaskState $name) -ne 'Ready'){Stop-ScheduledTask $name;WaitStopped $name}
    }
    foreach($line in $touched){
        $scope,$name,$src,$sha=$line
        $dest=Join-Path $paths[$scope] $name
        $old="$stage\backup\$scope\$name"
        if(Test-Path -LiteralPath $old){[IO.File]::WriteAllBytes($dest,[IO.File]::ReadAllBytes($old))}
        elseif(Test-Path -LiteralPath $dest){Move-Item -LiteralPath $dest -Destination "$cache\$scope-$name"}
    }
    foreach($name in $stopped){Start-ScheduledTask $name}
    throw
}
