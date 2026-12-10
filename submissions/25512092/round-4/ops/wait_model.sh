#!/bin/sh
# usage: sh ops/wait_model.sh <end epoch>. After a model-desk outage (503/429) stopped the monitor: wait until the agent's last 5 model calls succeeded, note the outage in the away log, restart the monitor until <end epoch>.
cd "$(dirname "$0")/.." || exit 9
START=$(date +%H:%M)
while [ "$(date +%s)" -lt "${1:?end epoch}" ]; do
  n=$(grep '\[mind\]' logs/agent-kit.log | tail -5 | grep -c 'model call failed')
  [ "$n" -eq 0 ] && break
  sleep 60
done
{ echo; echo "## $(date '+%m/%d %H:%M') 시장 모델 응답 실패(HTTP 503, upstream 429) $(date +%m/%d) $START경부터 $(date '+%H:%M') 회복 확인까지. 감시는 회복 뒤 다시 켬. 우리 쪽 변경 없음."; } >> reports/away_2026-11-30.md
exec python ops/alert.py . "$1"
