#!/bin/sh
# Owner's order 12/06: retry draft I forge once in 12/07 03:00-05:30, same rules (hash only, no retry, v29 kept + ref
# restored on failure). The order is sent only after the agent's last 5 model calls succeeded (12/03 attempt hit
# a model desk outage 03:51-03:56). On success: 24 h signature-complaint check. Run from anywhere.
cd "$(dirname "$0")/.." || exit 9
O=ops
OUT="$O/out/night_forge4.txt"
while [ "$(date +%s)" -lt 1796580000 ]; do sleep 60; done
while [ "$(date +%s)" -lt 1796588400 ]; do
  n=$(grep '\[mind\]' logs/agent-kit.log | tail -5 | grep -c 'model call failed')
  [ "$n" -eq 0 ] && break
  sleep 60
done
python "$O/forge_job3.py" . shop_handler "$O/msg_forge_liq.txt" "$(date +%s)" 1796589000 > "$OUT" 2>&1
rc=$?
if [ $rc -ne 0 ]; then git checkout c8ebf1f -- app/ref/shop_handler/logic.py; fi
{ echo; echo "## $(date '+%m/%d %H:%M') 야간 forge 재시도 (초안 I: 결제서 답장에 buy 안내, 2,897토큰) 결과: exit $rc ($( [ $rc -eq 0 ] && echo 성공 || echo '실패/미실행 → v29 유지, ref 복구, 재시도 없음'))"; echo '```'; grep -v '^  ' "$OUT" | cut -c1-220; echo '```'; } >> reports/away_2026-11-30.md
cat "$OUT"
if [ $rc -eq 0 ]; then
  FE=$(grep '^FORGE_EPOCH' "$OUT" | awk '{print $2}')
  python "$O/sig24.py" . "$FE"
fi
exit $rc
