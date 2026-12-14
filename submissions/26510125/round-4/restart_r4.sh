#!/usr/bin/env bash
# One-shot restart that cannot be half-done: run it detached ("setsid nohup ./restart_r4.sh &") so an interrupted operator
# command cannot stop it between the kill and the start. Holds the keeper's flock so neither the keeper nor the watchdog
# starts a second instance meanwhile. Steps: stop kit (+orphan tunnels) -> confirm none alive -> start one -> wait for the join.
HERE="$(cd "$(dirname "$0")" && pwd)"
exec 9>/tmp/r4keeper.lock; flock -w 120 9 || { echo "$(date '+%F %T') restart: lock held for 120 s by $(fuser /tmp/r4keeper.lock 2>/dev/null) - giving up"; exit 1; }
# Refuse to restart on a damaged goal (12/10 an edit cut 6k chars of agent.json and the kit ran 4 min without the price table).
/opt/conda/bin/python - "$HERE" <<'PY' || { echo "$(date '+%F %T') restart: goal check failed - not restarting"; exit 1; }
import json,subprocess,sys
h=sys.argv[1]; g=json.load(open(h+'/agent.json',encoding='utf-8'))['goal']
prev=json.loads(subprocess.run(['/nas/home/lys0426/.conda/envs/uground/bin/git','-C',h,'show','HEAD:./agent.json'],capture_output=True,text=True).stdout or '{"goal":""}')['goal']
need=['[최상위 목표]','[금지]','[매입]','[판매]','[마감]','[운영]','[회고]','max_cost']
missing=[k for k in need if k not in g]
ok=not missing and len(g)>=0.8*len(prev)
print("goal check: chars %d (HEAD %d) missing %s -> %s"%(len(g),len(prev),missing,"ok" if ok else "REJECT"))
sys.exit(0 if ok else 1)
PY
for p in $(ps -eo pid,ppid,cmd | grep 'agent_kit.p[y]' | awk '$2==1{print $1}'); do kill "$p"; done
for p in $(ps -eo pid,ppid,cmd | grep "cloudflared.rea[l]" | awk '$2==1{print $1}'); do kill "$p"; done
for i in $(seq 1 10); do sleep 1; [ "$(ps -eo pid,ppid,cmd | grep 'agent_kit.p[y]' | awk '$2==1' | wc -l)" = "0" ] && break; done
echo "$(date '+%F %T') restart: $(ps -eo pid,ppid,cmd | grep 'agent_kit.p[y]' | awk '$2==1' | wc -l) kits alive after stop"
sleep 20
"$HERE/run_r4.sh" 9>&-   # the kit must not inherit the lock fd (on 12/06 it did and blocked every later restart)
for i in $(seq 1 30); do sleep 5; grep -q "shop joined" <(tail -n 40 "$HERE/logs/kit.out") && break; done
echo "$(date '+%F %T') restart: $(ps -eo pid,ppid,cmd | grep 'agent_kit.p[y]' | awk '$2==1' | wc -l) kit(s), $(grep 'shop joined' "$HERE/logs/kit.out" | tail -n 1 | cut -c1-90)"
