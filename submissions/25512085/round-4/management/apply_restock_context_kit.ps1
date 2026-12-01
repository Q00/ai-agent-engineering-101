$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$root='C:\ProgramData\AquariumMarketApproval'
$kit="$root\client-app\round4"
$project="$root\project"
$forge="$root\tool-forge\approved-forge"
$stage=$PSScriptRoot
$shop='Aquarium Market Shop'
$target="$kit\agent_kit.py"
$module="$kit\shop_restock_context.py"
$oldModule="$kit\shop_auto_restock.py"
$oldModuleHash='D25D213884B7851B25019E74BCD65A3982378B14F231408BA4A1ACAC15C7B4BF'
$old='5A671D4FC016974A446BF7D453B4C13A7D2C6EF76592563ACDADF847202AE17D'
$new='D90339B0BDE3BF1C151FAB81273A1D890F665645FCBBDAE1B49F0BF75B46D49F'
$moduleHash='2E229BF9A9C5DEC81E62723C112E2CE6FA15FD26C6C4894C19ADC10B9A809960'
$safeBaseline='C:\Users\Aquarium\AppData\Local\Temp\kit-auto-restock-ba1815f510614a068f20dfe5119b41a7\agent_kit.rollback.py'
$baselineHash='9FDE9300297CBFF33FDFAAF4A6E03B3F8DB331D2F8372379768E6B133969A532'
function Hash($path){ (Get-FileHash -LiteralPath $path).Hash }
function Quiet {
    $owner=@(Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort 8800 -State Listen -ErrorAction SilentlyContinue)
    if($owner.Count -ne 1){return $false}
    $ownerId=$owner[0].OwningProcess
    $ports=@(Get-NetTCPConnection -OwningProcess $ownerId -State Listen|Where-Object LocalPort -ne 8800)
    return ($ports.Count -gt 0 -and -not (Get-NetTCPConnection -OwningProcess $ownerId -ErrorAction SilentlyContinue |
        Where-Object {$_.LocalPort -in $ports.LocalPort -and $_.State -in 'Established','SynReceived','CloseWait'}))
}
$code=@'
import json,sys,time,urllib.request
from pathlib import Path
forge,proj=map(Path,sys.argv[1:3])
sys.path.insert(0,str(forge/'runtime'))
from tool_versions import read_version

def doc(f): return json.loads(f.read_bytes())
def check(condition,reason):
    if not condition: raise SystemExit(reason)

now=time.time()
check('[\uacfc\uac70\u00b7\ud574\uc81c\ub428 15:03]' in (proj/'notes.md').read_text(encoding='utf-8-sig'),
      'historical OFF note mark missing')
if True:
    check(now-(proj/'logs/talk.jsonl').stat().st_mtime>=90,'customer quiet time below 90s')
    res=doc(forge/'shop-state/reservations.json')
    check(res['active']==0 and 0<=now-res['sampled_at']<10,'reservation summary unusable')
    check(not any(x['until']>now for x in doc(proj/'reserved_units.json').values()),'active checkout')
    with urllib.request.urlopen('https://market.ourolabs.ai/api/restock',timeout=4) as f:
        w=json.load(f)
    check(w['open'] is False and abs(w['now']-time.time())<15 and w['opens_at']-time.time()>20,
          'restock window not closed for restart')
    registry=doc(proj/'logs/tool_registry.json')
    active=registry['active']
    batch=active['supply_batch']
    sha='88a3e39072e80675fbaaafa9e30abe67dabaa997f6a51c5638c132858a8d174a'
    check(batch['version']==2 and batch['bundle_sha']==sha,'approved batch changed')
    for name,row in active.items():
        v=read_version(proj/'tools',name)
        check((v.version,v.sha,v.bundle_sha)==(row['version'],row['sha'],row['bundle_sha']),'registry drift: '+name)
    check(any(x.get('bundle_sha')==sha and x.get('passed') is True
              for x in map(json.loads,(proj/'logs/forge.jsonl').read_bytes().splitlines())),'no forge evidence')
    print('restart gate: quiet + no reservations + closed + verified tools='+str(len(active)),flush=True)
'@
function PythonCheck {
    $code | & "$root\client-app\runtime\python.exe" -I -B -X utf8 - $forge $project
}
if((Hash $target) -ne $old -or (Hash "$stage\agent_kit.context.py") -ne $new -or
   (Hash $oldModule) -ne $oldModuleHash -or (Hash $safeBaseline) -ne $baselineHash -or
   (Hash "$stage\shop_restock_context.py") -ne $moduleHash -or (Test-Path $module)){throw 'source hash/path guard'}
$task=Get-ScheduledTask $shop
if($task.State -ne 'Running' -or $task.Settings.RestartCount -lt 1){throw 'shop or retry unavailable'}
$until=(Get-Date).AddMinutes(9)
do {
    PythonCheck
    if($LASTEXITCODE -eq 0 -and (Quiet) -and !(Get-ChildItem "$forge\results" -Filter '*.testing')){break}
    if((Get-Date) -ge $until){throw 'restart gate timed out'}
    Start-Sleep -Seconds 8
} while($true)
$acl=(Get-Acl -LiteralPath $target).Sddl
Copy-Item -LiteralPath $target -Destination "$stage\agent_kit.rollback.py"
if((Hash "$stage\agent_kit.rollback.py") -ne $old -or !(Quiet) -or
   ((Get-Date)-(Get-Item "$project\logs\talk.jsonl").LastWriteTime).TotalSeconds -lt 90){throw 'gate changed'}
Stop-ScheduledTask $shop
try {
    $expires=(Get-Date).AddSeconds(15)
    while((Get-ScheduledTask $shop).State -ne 'Ready' -or
          (Get-NetTCPConnection -LocalPort 8800 -State Listen -ErrorAction SilentlyContinue)) {
        if((Get-Date) -ge $expires){throw 'shop did not stop'}
        Start-Sleep -Milliseconds 400
    }
    [IO.File]::WriteAllBytes($module,[IO.File]::ReadAllBytes("$stage\shop_restock_context.py"))
    [IO.File]::WriteAllBytes($target,[IO.File]::ReadAllBytes("$stage\agent_kit.context.py"))
    Move-Item -LiteralPath $oldModule -Destination "$stage\shop_auto_restock.off.py"
    foreach($stem in 'agent_kit','shop_auto_restock'){
        Get-ChildItem "$kit\__pycache__\$stem.*.pyc" -ErrorAction SilentlyContinue |
            ForEach-Object {Move-Item -LiteralPath $_.FullName -Destination $stage}
    }
    if((Hash $target) -ne $new -or (Hash $module) -ne $moduleHash -or
       (Get-Acl -LiteralPath $target).Sddl -cne $acl){throw 'install hash/ACL mismatch'}
    Start-ScheduledTask $shop
    $at=[DateTimeOffset]::Now.ToString('o')
    [IO.File]::WriteAllText("$stage\restart-at.txt",$at)
    "restart=$at retries=$($task.Settings.RestartCount) retry_interval=$($task.Settings.RestartInterval)"
} catch {
    if((Get-ScheduledTask $shop).State -eq 'Ready'){
        [IO.File]::WriteAllBytes($target,[IO.File]::ReadAllBytes($safeBaseline))
        if(Test-Path $module){Move-Item -LiteralPath $module -Destination "$stage\module.rollback.py"}
        Start-ScheduledTask $shop
    }
    throw
}
