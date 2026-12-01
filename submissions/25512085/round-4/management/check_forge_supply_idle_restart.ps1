$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$root='C:\ProgramData\AquariumMarketApproval'
$stage=$PSScriptRoot
$project="$root\project"
$forge="$root\tool-forge\approved-forge"
$stamp="$stage\restart-at.txt"
if(!(Test-Path -LiteralPath $stamp)){ 'restart_receipt_pending'; return }
$started=[DateTimeOffset]::Parse([IO.File]::ReadAllText($stamp))
$mini=$null
foreach($task in Get-CimInstance Win32_Process -Filter "Name='cloudflared.exe'"){
    if($task.CommandLine -notmatch '--url\s+http://127\.0\.0\.1:8800(?:\s|$)'){continue}
    foreach($port in Get-NetTCPConnection -OwningProcess $task.ProcessId -State Listen -ErrorAction SilentlyContinue |
            Where-Object LocalAddress -eq '127.0.0.1'){
        try{
            $r=Invoke-WebRequest -Uri "http://127.0.0.1:$($port.LocalPort)/quicktunnel" -UseBasicParsing -TimeoutSec 2
            $hostMatch=[regex]::Match([string]$r.Content,'[a-z0-9-]+\.trycloudflare\.com').Value
            if($hostMatch){$mini="https://$hostMatch";break}
        }catch{}
    }
}
$c=@'
import datetime, json, re, sys, urllib.request, urllib.error, time
from pathlib import Path
from hashlib import sha256
root=Path(sys.argv[1]); restart=datetime.datetime.fromisoformat(sys.argv[2]); mini=sys.argv[3]
project=root/"project"; forge=root/"tool-forge/approved-forge"; kit=root/"client-app/round4"
def doc(p): return json.loads(p.read_bytes())
def http(url):
    try:
        with urllib.request.urlopen(url,timeout=4) as f: return f.status,json.load(f)
    except urllib.error.HTTPError as e:
        try:return e.code,json.load(e)
        except ValueError:return e.code,{}
    except (OSError,ValueError):return None,{}
lines=(project/"logs/agent-kit.log").read_text(encoding="utf-8",errors="replace").splitlines()
recent=[l for l in lines if len(l)>8 and restart.strftime("%H:%M:%S")<=l[:8]]
shop=""
allowed=[]
for l in recent:
    if "[market] shop joined" in l or "[tunnel]" in l and "joined again" in l:
        match=re.search(r"https://[a-z0-9.-]+",l)
        if match:shop=match.group()
    if "[approved-forge] " in l:
        try: r=json.loads(l.split("[approved-forge] ",1)[1])
        except ValueError:continue
        if r.get("event")=="gate" and r.get("allowed") is True and r.get("supply_idle") is True:allowed.append(l[:8])
mini_ok=False
if mini!="none":
    code,data=http(mini+"/api/state")
    mini_ok=code==401 and data=={"error":"this app needs its access code"}
card=shop+"/.well-known/agent-card.json" if shop else None
card_status=http(card)[0] if card else None
_,market=http("https://market.ourolabs.ai/api/shops")
registered=bool(shop) and any(s.get("name")=="\uc628\uc885\uc77c\ub9c8\ud2b8" and s.get("url","").rstrip("/")==shop
                               for s in market.get("shops",[]))
proof=forge/"shop-state/supply-activity.json"
status=doc(proof) if proof.exists() else {}
_,window=http("https://market.ourolabs.ai/api/restock")
view={"mini":mini if mini_ok else None,"card":card,"card_http":card_status,"registered":registered,
      "allowed_at":allowed[-1] if allowed else None,
      "proof_idle":status.get("idle"),"proof_age":round(time.time()-status["sampled_at"],1) if status else None,
      "policy_on":doc(project/"policy.json")["allow_restock"],
      "context_unchanged":'shop_restock_context.status_prefix(self.root)' in (kit/"agent_kit.py").read_text(encoding="utf-8"),
      "shop_context_sha":sha256((kit/"shop_restock_context.py").read_bytes()).hexdigest(),
      "next_window":[window.get(k) for k in ("open","opens_at","closes_at")]}
print(json.dumps(view))
'@
if(!$mini){$mini='none'}
$c | & "$root\client-app\runtime\python.exe" -I -B -X utf8 - $root $started.ToString('o') $mini
if($LASTEXITCODE){exit $LASTEXITCODE}
Get-ScheduledTask 'Aquarium Market Shop','Aquarium Approved Forge Worker' | ForEach-Object {
    "$($_.TaskName): $($_.State), $((Get-ScheduledTaskInfo $_.TaskName).LastRunTime.ToString('o'))"
}
