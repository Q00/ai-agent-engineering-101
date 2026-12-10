#!/bin/sh
# forge draft G once in 03:00-05:30, log to away_2026-11-30.md; on failure restore v28 ref (no retry)
S="C:/Users/108/AppData/Local/Temp/claude/957522f89e1a9e7d/f88bb339-1ccc-4774-8c65-ec889af03b03/scratchpad"
cd "c:/Users/108/Desktop/AX/ai-agent-engineering-101/submissions/25512092/round-4" || exit 9
OUT="$S/night_forge2.txt"
python "$S/forge_job3.py" . shop_handler "$S/msg_forge_liq.txt" 1796148000 1796157000 > "$OUT" 2>&1
rc=$?
if [ $rc -ne 0 ]; then git checkout f32467c -- app/ref/shop_handler/logic.py app/ref/shop_handler/test.py; fi
{ echo; echo "## $(date '+%m/%d %H:%M') 야간 forge 재시도 (초안 G, test 오타 방지판, 2,871토큰) 결과: exit $rc ($( [ $rc -eq 0 ] && echo 성공 || echo '실패/미실행 → ref v28 복구, 재시도 없음'))"; echo '```'; grep -v '^  ' "$OUT" | cut -c1-220; echo '```'; } >> reports/away_2026-11-30.md
cat "$OUT"; exit $rc
