#!/bin/bash
# owner 11-29 06:35 "3시간뒤 2,3 을 하도록 예약 걸어줘": at ~09:35 KST
#  3) stop buying perishables (perish_off on; staples allowed)  2) ask the agent to buy food lots in grade A only
cd /home/yooms/ai-agent-engineering-101/.worktrees/round-4/submissions/23530007/round-4 || exit 1
sleep 10800
.venv/bin/python - <<'PY'
import json
f='ops/params.json';p=json.load(open(f,encoding='utf-8'))
po=p['depth']['flow']['perish_off'];po['on']=True
po['why_1129']="owner 11-29 06:35 scheduled for 09:35 (3번): stop buying food that keeps < 168 h except the staples in allow; owner extras (tofu, milk, yogurt, apple, bread x1) stay"
p.setdefault('plan',{})['buy_grades_food']=["A"]
p['plan']['buy_grades_food_why']="owner 11-29 06:35 scheduled for 09:35 (2번): like Kiro, buy food (list < 30,000) in grade A only; B ages into C and the C pile grew 195 -> 202"
open(f,'w',encoding='utf-8').write(json.dumps(p,ensure_ascii=False,indent=2)+"\n")
PY
git add ops/params.json && git commit -qm "params: scheduled 09:35 (owner 06:35): perish_off on, plan.buy_grades_food [A]

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
cat > /tmp/step23_tell.txt <<'TXT'
[사장 지시] 식품은 A등급만 매입 (끝나면 [조치 보고])

Kiro처럼 A등급만 들이겠습니다. B등급은 금방 C등급이 되어 쌓입니다(C 202개). 매입 도구(state/restock_v35.py 와 tools/restock)가 ops/params.json plan.buy_grades_food (지금 ["A"])를 읽어, 정가 30,000원 미만 상품(식품)은 그 등급 단위만 들어 있는 묶음만 사게 해 주세요. 정가 30,000원 이상(가전·가구)은 지금처럼 A/B 모두. 키가 없으면 지금과 같게. 백업 _bak_aonly.
시험: 식품 B 묶음은 'grade' 사유로 거절, 식품 A 묶음은 통과, 냉장고 B 묶음은 통과.
TXT
.venv/bin/python ops/tell.py --file /tmp/step23_tell.txt --timeout 120 > logs/scheduled_step23.txt 2>&1
echo "done $(date -u)" >> logs/scheduled_step23.txt
