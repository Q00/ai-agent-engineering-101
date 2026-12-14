#!/usr/bin/env bash
# Round 4 close (run once after 2026-12-14 14:59 UTC): stop the keepers first so nothing restarts the kit, then the kit,
# tunnels and guards; commit the logs exactly as they are; refuse to commit if a wallet key string appears in them.
HERE="$(cd "$(dirname "$0")" && pwd)"; G=/nas/home/lys0426/.conda/envs/uground/bin/git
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
$G status --short | grep -i "\.key$\|meshkit.json\|\.kit/" && { echo "close: forbidden file staged - stopping"; exit 1; }
$G add -A . && $G commit -q -m "round-4: 26510125 - final snapshot at close (logs untouched)

Co-Authored-By: Claude Fable 5.1 <noreply@anthropic.com>" && $G push -q new-origin round4-26510125 && echo "close: committed and pushed $($G log --oneline -1)"
