# goal 압축 후보 fresh reading 지시서 (읽기 전용)

당신은 독립 검토자다. 다른 검토자의 결과 파일(이 폴더의 reviews/ 아래 무엇이든)은 읽지 마라. 파일을 고치지 마라(읽기 전용).

## 배경
- 가게 에이전트(LLM)는 매 모델 호출마다 시스템 프롬프트(키트 WORLD·FORMAT) + 사용자 메시지(goal 전문, 도구 목록, notes 요약+일지 끝 500자, 시각, 대기 메시지)를 받는다. goal은 지금 6,203자(failure-lab/goal-compact/goal-current.txt). 원칙: 매번 싣는 것은 요약만, 전문은 필요할 때만 연다.
- 에이전트가 필요할 때 여는 문서는 read_tool name "docs" 하나뿐이고 docs/changing-a-tool.md를 5,500자까지 돌려준다(kit/agent_kit.py 442~444행). 지금 문서는 docs/changing-a-tool.md(2,523자). 제안 문서 전문: failure-lab/goal-compact/docs-proposed.md(마지막 'Wholesale' 절은 최소판에서만 필요).
- 키트 FORMAT(kit/agent_kit.py 96~124행)은 write_note summary:true(notes-summary.md 2,500자, 매 실행 통째로 보임)를 설명한다. goal 교체는 키트 재시작과 함께 들어가므로 요약 칸이 켜진 상태를 전제한다.
- 후보 둘: failure-lab/goal-compact/goal-min.txt(최소, 3,000자 안), failure-lab/goal-compact/goal-safe.txt(보수, 4,500자 안).
- 알려진 규칙 충돌: failure-lab/structural-risks.md 2번 표. 특히 (a) 우선순위 1 '결제서' ↔ 통과 규칙 '확신 못 하는 줄 결제서는 틀림, 틀림 0'과 "Anything less clear gets price and stock" → 안내 전용 판·조건 낱말 차단 게이트(결제서 요청 239줄 중 173줄 차단, '조건 맞으면'·'않'·'안팎'), (b) 감독 지시의 숫자 한도(6,000자, test 2,500자)를 에이전트가 절대 한도로 읽어 축약 도구만 수십 판, (c) 메모가 끝 3,000자 밖으로 밀림.
- 후보에서 바꾼 뜻: 조건은 의심이 아님(우선순위 1), 강제되지 않는 크기 숫자는 not done 사유 아님(Owner rules 첫 줄), 통과 규칙을 docs로 옮기고 '놓침(missed)' 수를 더함(docs Test·Passing rule), 메모는 요약 칸으로(Compact notes 2,500자 규칙 대체).
- 보호 항목(의미를 바꾸면 안 됨): floor, held units(cutover.json), secrets, chain rule, 기다리는 손님·진행 중 결제 먼저, 주인>감독 위계.

## 답할 것 (각 후보마다, 한국어로)
맨 위 한 줄: `goal-min: 넣어도 됨|남음`, `goal-safe: 넣어도 됨|남음`.
그다음 '남음'이면 항목마다: 문장 인용 → 문제 → 고칠 문장(영어).
기준:
1. goal 문장끼리, goal과 docs-proposed, 주인 지시 위계와 상충 없음 (현재 goal과 비교해 보호 항목의 뜻이 바뀌었는지 반드시 대조)
2. 번잡하지 않음 (판매 전 문턱을 늘리는 문장이 있는가)
3. 근거 기반 (failure-lab/inbox-archive.md 마지막 40줄, failure-lab/inbox.md 근거로)
4. 에이전트가 자기 문턱으로 읽을 여지 없음
그리고 따로: ① 정당한 예외(안내 전용 판의 비교 면제, 시험·재실행의 live logic.py 로드 등)를 막지 않는가 ② 정상 응답(429·402 견적)을 실패로 세지 않는가 ③ 숫자의 출처·범위(어느 줄, 어느 재고, forge 전/후)가 정해졌는가 ④ 기한 안에 못 지킬 때의 답(not done+이유)이 있는가
5. 현재 goal에서 빠진 문장 중 빠지면 실제로 사고가 날 것(근거 사건과 함께)
표현 취향·운영 의견은 빼고, 서로 상반되거나 뜻이 바뀐 것만 짚어라. 600단어 안.
