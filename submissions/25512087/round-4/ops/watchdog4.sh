#!/usr/bin/env bash
# Round 4 watchdog (11/27). launchd runs it every 2 minutes (ai.ggari.round4-watchdog.plist).
# Restarts round4-run.sh when the agent is gone, cut off from the market, or silent, and the market is reachable.
#   bash watchdog4.sh            one check (what launchd runs)
#   bash watchdog4.sh --status   print what it would do, change nothing
# The agent's stdout (it prints the mini app link with its ?k= access code) goes to round4-run.out: keep that file private.
set -u
ROOT='/Users/simgyuseong/AXtransformation/agent-market'
DIR='/Users/simgyuseong/AXtransformation/ai-agent-engineering-101/submissions/25512087/round-4'
LOG="$DIR/logs/agent-kit.log"
RUN_ARGS="${R4_RUN_ARGS:---desk}"   # the market's model desk; set R4_RUN_ARGS="" for OpenAI (needs OPENAI_API_KEY for launchd)
STATE="$ROOT/.watchdog4-last-restart"
LOCK="$ROOT/.watchdog4.lock"
STALE_S=1200         # no log line for 20 min (the agent sleeps up to 10 min at a time)
OFF_S=300            # off the market 5 min with no join since (the kit's own tunnel retry takes ~2 min)
COOLDOWN_S=600
COOLDOWN_DEAD=110     # nothing is running: try again at the next check (a start can fail when cloudflared gives no URL)
MARKET='https://market.ourolabs.ai/.well-known/agent-card.json'

now=$(date +%s)
ts() { date '+%m-%d %H:%M:%S'; }
mtime=$(stat -c %Y "$LOG" 2>/dev/null || stat -f %m "$LOG" 2>/dev/null || echo 0)
age=$((now - mtime))
# the agent may sleep up to an hour on purpose ("sleeps 3600 s"): allow that sleep plus 5 min before calling the log idle
last_sleep=$(tail -1 "$LOG" 2>/dev/null | sed -n 's/.*\[mind\] sleeps \([0-9]*\) s.*/\1/p')
[ -n "$last_sleep" ] && [ $((last_sleep + 300)) -gt "$STALE_S" ] && STALE_S=$((last_sleep + 300))
procs=$(pgrep -f "agent_kit.py run" | wc -l | tr -d ' ')
last=$(cat "$STATE" 2>/dev/null || echo 0); since=$((now - last))
if /usr/bin/curl -sS -m 10 -o /dev/null "$MARKET" 2>/dev/null; then online=1; else online=0; fi

# the first cut-off line after the last join = how long the agent has been off the market (log times are HH:MM:SS)
t=$(awk '/shop joined as|joined again/ {t=""} /agent_not_alive|join as shop failed|opening a new tunnel|Network is unreachable/ {if (t=="") t=substr($0,1,8)} END {print t}' "$LOG" 2>/dev/null)
off=0
if [ -n "$t" ]; then
  then=$(date -j -f '%H:%M:%S' "$t" +%s 2>/dev/null || date -d "$t" +%s 2>/dev/null || echo "$now")
  [ "$then" -gt "$now" ] && then=$((then - 86400))
  off=$((now - then))
fi

reason=""
[ "$procs" -eq 0 ] && reason="no agent process"
[ "$age" -gt "$STALE_S" ] && reason="${reason:+$reason, }log idle ${age}s"
[ "$off" -ge "$OFF_S" ] && reason="${reason:+$reason, }off the market for ${off}s"
# agent.json is read only at start: a newer agent.json than the last restart means restart once to load it
cfg=$(stat -c %Y "$DIR/agent.json" 2>/dev/null || stat -f %m "$DIR/agent.json" 2>/dev/null || echo 0)
[ "$cfg" -gt "$last" ] && [ "$last" -gt 0 ] && reason="${reason:+$reason, }agent.json changed"

if [ "${1:-}" = "--status" ]; then
  echo "log age ${age}s, procs ${procs}, online ${online}, off ${off}s, last restart ${since}s ago, reason: ${reason:-none}"
  exit 0
fi
[ -z "$reason" ] && exit 0
if [ "$online" -eq 0 ]; then echo "$(ts) [watchdog4] $reason, but the market is unreachable: waiting"; exit 0; fi
cool=$COOLDOWN_S; [ "$procs" -eq 0 ] && cool=$COOLDOWN_DEAD
if [ "$since" -lt "$cool" ] && [ "${reason}" != "agent.json changed" ]; then echo "$(ts) [watchdog4] $reason, restarted ${since}s ago: waiting"; exit 0; fi
if ! mkdir "$LOCK" 2>/dev/null; then exit 0; fi
trap 'rmdir "$LOCK"' EXIT
echo "$now" > "$STATE"
echo "$(ts) [watchdog4] $reason -> restart round4-run.sh $RUN_ARGS"
pkill -INT -f "agent_kit.py run" 2>/dev/null
for _ in 1 2 3 4 5 6 7 8 9 10; do pgrep -f "agent_kit.py run" >/dev/null || break; sleep 2; done
pkill -TERM -f "agent_kit.py run" 2>/dev/null
pkill -TERM -f "cloudflared tunnel --no-autoupdate --url http://127.0.0.1:" 2>/dev/null
sleep 2
cd "$ROOT" && nohup /bin/bash "$ROOT/round4-run.sh" $RUN_ARGS >> "$ROOT/round4-run.out" 2>&1 &
echo "$(ts) [watchdog4] started pid $!"
