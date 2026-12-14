#!/usr/bin/env bash
# keeper loop (detached with setsid; the NAS has no cron/systemd): every 5 min, under flock, start a kit if none is
# alive, kill duplicates (keep kit.pid), and re-arm the breaker if its loop ended. The 12/05 11:47 outage was an
# interrupted operator command that killed the kit and the watchdog together; this loop is the second, independent net.
HERE="$(cd "$(dirname "$0")" && pwd)"
while true; do
  (
    flock -n 9 || exit 0
    kits=$(ps -eo pid,ppid,cmd | grep 'agent_kit.p[y]' | awk '$2==1' | wc -l)
    if [ "$kits" -eq 0 ]; then
      for p in $(ps -eo pid,ppid,cmd | grep "cloudflared.rea[l]" | awk '$2==1{print $1}'); do kill "$p"; done
      echo "$(date '+%F %T') keeper: no kit, starting"; "$HERE/run_r4.sh" 9>&-   # 9>&- : the kit must not inherit the lock fd
    elif [ "$kits" -gt 1 ]; then
      keep=$(cat "$HERE/kit.pid"); for p in $(ps -eo pid,ppid,cmd | grep 'agent_kit.p[y]' | awk '$2==1{print $1}'); do [ "$p" != "$keep" ] && kill "$p" && echo "$(date '+%F %T') keeper: killed duplicate kit $p"; done
    fi
    if ! ps -eo pid,cmd | grep -q 'breaker\.s[h]'; then (setsid nohup "$HERE/breaker.sh" >> "$HERE/logs/breaker.log" 2>&1 < /dev/null 9>&- &); echo "$(date '+%F %T') keeper: breaker re-armed"; fi
    if ! ps -eo pid,cmd | grep -q 'sa_guard\.s[h]'; then (setsid nohup "$HERE/sa_guard.sh" >> "$HERE/logs/sa_guard.log" 2>&1 < /dev/null 9>&- &); echo "$(date '+%F %T') keeper: guard re-armed"; fi
    if ! ps -eo pid,cmd | grep -q 'bl_guard\.s[h]'; then (setsid nohup "$HERE/bl_guard.sh" >> "$HERE/logs/guard.log" 2>&1 < /dev/null 9>&- &); echo "$(date '+%F %T') keeper: bl_guard re-armed"; fi
  ) 9>/tmp/r4keeper.lock
  sleep 300
done
