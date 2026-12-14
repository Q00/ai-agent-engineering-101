#!/usr/bin/env bash
# Keep the Round 4 agent alive: every 5 min, restart if the process is gone or the kit log is silent for 60 min (the agent sleeps up to 30 min).
#   setsid nohup ./watchdog_r4.sh > logs/watchdog.log 2>&1 &
HERE="$(cd "$(dirname "$0")" && pwd)"; LOG="$HERE/logs/agent-kit.log"
while true; do
  pid=$(cat "$HERE/kit.pid" 2>/dev/null); alive=0; [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && alive=1
  age=$(( $(date +%s) - $(stat -c %Y "$LOG" 2>/dev/null || echo 0) ))
  if [ "$alive" = 0 ] || [ "$age" -gt 3600 ]; then
    echo "$(date '+%F %T') restart: alive=$alive log_age=${age}s"
    ( flock -n 9 || exit 0; [ -n "$pid" ] && kill "$pid" 2>/dev/null; sleep 5; "$HERE/run_r4.sh" 9>&- ) 9>/tmp/r4keeper.lock   # 9>&- : the kit must not inherit the lock fd; sleep 180
  fi
  # the kit rotates logs at 20 MB and the head is lost: keep a copy of the ReAct trace once it passes 15 MB (one copy per hour at most)
  if [ "$(stat -c %s "$HERE/logs/react.jsonl" 2>/dev/null || echo 0)" -gt 15000000 ]; then cp -p "$HERE/logs/react.jsonl" "$HERE/logs/react-latest.jsonl.bak"; fi
  sleep 300
done
