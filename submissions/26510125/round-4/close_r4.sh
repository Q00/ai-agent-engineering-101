#!/usr/bin/env bash
# Round 4 close (run once after 2026-12-14 14:59 UTC): stop the keepers first so nothing restarts the kit, then the kit,
# tunnels and guards; commit the logs exactly as they are; refuse to commit if a wallet key string appears in them.
HERE="$(cd "$(dirname "$0")" && pwd)"; G=/nas/home/lys0426/.conda/envs/uground/bin/git
# gate: the market clock runs ~12 min behind this host; stop only once the server itself is past 14:59 UTC
SRV=$(/opt/conda/bin/python -c "import json,urllib.request;print(int(json.load(urllib.request.urlopen(urllib.request.Request('https://market.ourolabs.ai/api/restock',headers={'User-Agent':'Mozilla/5.0'}),timeout=30))['now']))" 2>/dev/null || echo 0)
[ "$SRV" -ge 1797260340 ] || { echo "close: server time $SRV is before 2026-12-14 14:59 UTC (1797260340) - not closing yet"; exit 1; }
# snapshot the board and the ledger tail before anything stops (the basis for the final numbers in the PR)
mkdir -p "$HERE/evidence/close"
/opt/conda/bin/python - "$HERE/evidence/close" <<'PY'
import json,sys,urllib.request,time
H={'User-Agent':'Mozilla/5.0'}; req=lambda u:json.load(urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=30))
d=sys.argv[1]; b=req('https://market.ourolabs.ai/api/board'); json.dump(b,open(d+'/board_at_close.json','w'),ensure_ascii=False,indent=1)
tail=req('https://market.ourolabs.ai/api/ledger?after=-500'); json.dump(tail,open(d+'/ledger_tail_at_close.json','w'),ensure_ascii=False)
me=[s for s in b['shops'] if s['name']=='yeonsong2']; print('close: board saved, my rank',me[0]['rank'] if me else '?','of',len(b['shops']),'| ledger tail seq',tail[-1]['seq'] if tail else None,'saved at',time.strftime('%F %T UTC',time.gmtime()))
PY
for s in keeper.sh watchdog_r4.sh breaker.sh sa_guard.sh bl_guard.sh; do
  for p in $(ps -eo pid,cmd | grep "[b]ash .*$s" | awk '{print $1}'); do kill "$p"; done
done
for p in $(ps -eo pid,ppid,cmd | grep 'agent_kit.p[y]' | awk '$2==1{print $1}'); do kill "$p"; done
for p in $(ps -eo pid,ppid,cmd | grep "cloudflared.rea[l]" | awk '$2==1{print $1}'); do kill "$p"; done
sleep 5
echo "$(date -u '+%F %T') close: kits $(ps -eo pid,ppid,cmd | grep 'agent_kit.p[y]' | awk '$2==1' | wc -l), guards $(ps -eo pid,cmd | awk '/(watchdog_r4|breaker|keeper|sa_guard|bl_guard)\.sh/ && !/awk/' | wc -l)" | tee -a "$HERE/logs/restart.log"
# key scan: the two wallet private keys must not appear anywhere that gets committed
cd "$HERE" || exit 1
for k in shop_wallet.key buyer_wallet.key; do
  key=$(tr -d ' \n' < "$k" | sed 's/^0x//')
  if [ -n "$key" ] && $G grep -q -I -- "$key" -- . ':!*.key' 2>/dev/null; then echo "close: KEY STRING FOUND in tracked files - not committing"; exit 1; fi
  if grep -rIl --exclude='*.key' -- "$key" . 2>/dev/null | grep -v '^./.kit/' | grep -q .; then echo "close: KEY STRING FOUND in working tree - not committing"; exit 1; fi
done
# shop token (Bearer ...) must not be in the logs either
if grep -rIqoh --exclude='*.key' "Bearer [A-Za-z0-9._-]\{20,\}" logs/ tools/ notes.md agent.json card.json 2>/dev/null; then echo "close: a Bearer token string appears in the submission - stopping"; exit 1; fi
$G status --short | grep -i "\.key$\|meshkit.json\|\.kit/" && { echo "close: forbidden file staged - stopping"; exit 1; }
$G add -A . && $G commit -q -m "round-4: 26510125 - final snapshot at close (logs untouched)

Co-Authored-By: Claude Fable 5.1 <noreply@anthropic.com>" && $G push -q new-origin round4-26510125 && echo "close: committed and pushed $($G log --oneline -1)"
