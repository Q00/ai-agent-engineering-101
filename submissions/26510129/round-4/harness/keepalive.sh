#!/usr/bin/env bash
# Keep the Round 4 agent and the meta-harness running; meant for cron (@reboot and every 10 min). Added 12-07 01:50 when
# the user asked to keep the agent from dropping off ("에이전트 부팅 이런것도 하고 ... 끊기지 않게") after the 12-06 22:01
# reboot left it off the market for 27 min. The harness runs until 2026-12-15 00:00 only (extended 12-08 19:0x: close moved to 12-14 23:59); the agent part has no end date.
# Remove with: crontab -l | grep -v round-4/harness/keepalive.sh | crontab -
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"
export CLAUDE_CONFIG_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude-jiseok}"
R4="$(cd "$(dirname "$0")/.." && pwd)"
cd "$R4" || exit 1
mkdir -p harness/out
if ! ./run.sh status | head -1 | grep -q '^running'; then
  echo "$(date '+%F %T') keepalive: agent not running, starting (NO_APP_TUNNEL=1)" >> harness/out/keepalive.log
  NO_APP_TUNNEL=1 ./run.sh start >> harness/out/keepalive.log 2>&1
fi
PIDF=harness/out/harness.pid
if [ "$(date +%s)" -lt "$(date -d '2026-12-15 00:00' +%s)" ] && ! { [ -f "$PIDF" ] && kill -0 "$(cat "$PIDF")" 2>/dev/null; }; then
  echo "$(date '+%F %T') keepalive: starting meta_harness" >> harness/out/keepalive.log
  setsid nohup python3 harness/meta_harness.py --until "2026-12-15 00:00" >> harness/out/harness.log 2>&1 < /dev/null &
  echo $! > "$PIDF"
fi
