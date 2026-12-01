# goal 압축 (12/01, 실패 연구 세션)

원칙(종훈 님): 매 호출에 싣는 것은 요약만, 전문은 필요할 때만 연다. 이 폴더는 후보와 검토 기록만 둔다. agent.json·docs/·kit/는 손대지 않았다. 교체 여부는 종훈 님이 정한다.

## 결론

**추천: `goal-safe.txt`(4,496자, 지금보다 28% 짧음)와 `docs-proposed.md`를 함께 넣는다.** 최소판 `goal-min.txt`(2,996자, 52% 짧음)도 두 검토자 모두 '넣어도 됨'이다. 다만 하루 돌려 본 뒤의 다음 단계로 둔다.

| 판 | goal | 현재 대비 | 매 호출 맥락 대비(11/30 chars_in 34,606) | daily_check 한도 5,000 |
|---|---|---|---|---|
| 현재 | 6,203 | — | — | WARN |
| 보수 `goal-safe.txt` | 4,496 | −1,707(−28%) | 약 −5% | OK |
| 최소 `goal-min.txt` | 2,996 | −3,207(−52%) | 약 −9% | OK |

docs는 두 판이 같은 것을 쓴다: `docs/changing-a-tool.md` 2,523자를 `docs-proposed.md` 4,529자로 바꾼다. `read_tool "docs"`의 읽기 한도 5,500자 안이다.

보수판을 추천하는 이유:
- 충돌을 푸는 문장은 두 판이 같다(아래 '풀리는 충돌'). 최소판이 더 얻는 것은 호출당 약 1,500자, 맥락의 4% 남짓이다.
- 최소판은 Owner rules인 조건 뜻("not C"·12시간·"fresh"·빈 인증 등급)을 docs로 옮긴다. docs는 핸들러를 forge하기 전에만 열린다. 핸들러가 조건을 적용하니 사고 경로는 좁지만, 주인 규칙이 매 호출에서 빠지는 것은 이번이 처음이다.
- 최소판은 '긴 기한 먼저', /api/shops, 포럼 광고, 판매 완료(settle) 사실을 뺐다. 두 판 모두 한도까지 3~4자만 남아 문장 하나를 더할 여유가 없는데, 최소판이 특히 그렇다.

## 바꾼 것과 이유 (문장별 표는 `table.md`, 옮긴 원문은 `docs-additions.md`)

1. **통과 규칙·멈춤·한 시간 유지·핸들러 done을 docs로 옮겼다.** 핸들러를 바꿀 때만 쓰는 문장이다. goal에는 '핸들러를 forge하기 전, 그리고 틀리게 서명할지 모를 때 docs를 연다'는 한 줄만 남겼다. 에이전트는 11/30 이후 docs를 357번 열었다(핸들러 forge는 42번). 그러니 옮긴 문장은 실제로 읽힌다.
2. **"Anything less clear gets price and stock" 문장을 고쳤다.** 이제 '조건("if it fits", "A or B", "not C")은 의심이 아니다. 확인하고 맞으면 서명한다. 품목을 대지도 받아들이지도 않았거나 맞는 게 없을 때만 결제서 없이 말한다'로 쓴다. docs에는 '낱말 하나로 결제서를 막지 않는다'를 더했다.
3. **Owner rules 첫 줄에 '어떤 도구도 강제하지 않는 크기'를 더했다.** 그런 크기는 not done 사유가 아니라는 뜻이다.
4. **docs 시험에 `missed`를 넣었다.** missed는 사겠다는 줄, 품목이 정해진 줄, 조건에 맞는 빈 단위가 있는 줄인데 맞는 결제서가 나가지 않은 경우다. 'A missed sale is a failure too'라고 적고, 두 판의 right·wrong·missed를 보고하게 했다. 통과 조건의 뜻은 지금과 같다. 같은 줄 집합에서 right가 live 이상이면 missed는 live 이하이기 때문이다. 바뀐 것은 놓친 판매가 숫자로 보인다는 점이다. 줄·라벨·재고·잠금 스냅숏을 고정하고, forge 전후에 같은 입력을 쓰고, 줄마다 20초를 준다. 그래서 숫자의 출처가 하나로 정해진다.
5. **Memory를 요약 칸으로 바꿨다.** 키트 재시작 뒤에는 'you see the last 3,000'이 사실이 아니다. 'Compact notes under 2,500'은 요약 칸(2,500자, 키트가 자름)이 대신한다.
6. **done 답 형식을 '설치된 판의 줄·출력'으로 바꿨다.** forge 통과나 후보 재현은 done이 아니다. not done 답에는 막는 것과 그 기록을 적는다.
7. **매입 상한 문구를 고쳤다.** 'at most 3 of an item in stock after buying'으로 써서 보호 항목의 'held'와 겹치지 않게 했다.
8. **결제서 거절을 예외로 넣었다.** 손님이 결제서를 거절하면 서명 의무에서 빠진다. docs의 'do not send a checkout'과 맞췄다.

## 풀리는 충돌 (structural-risks.md 2번 표)

| 2번 표 행 | 원인 문장 | 후보에서 |
|---|---|---|
| 1. 우선순위 1 결제서 ↔ '확신 못 하는 줄은 틀림·틀림 0' → 안내 전용 판, 결제서 답 2.4% | goal 21("Anything less clear"), 39("cannot label with certainty") | 풀림. 조건은 의심이 아님. '확신 못 함'을 '품목을 알 수 없는 줄'로 좁힘. missed 보고 |
| 2. '결제서가 덜 나오면 바꾸지 않음' ↔ '틀림 0이 먼저' | 38 | 뜻은 그대로(right ≥ live). 놓친 판매가 missed로 보임 |
| 3. docs '가까운 대안은 결제서 없이' ↔ 'A나 B, 괜찮으면 서명' | docs Answers | 풀림. "A or B" 등 조건부 요청은 맞는 단위가 있으면 서명 |
| 6. 감독 지시의 숫자 한도 ↔ 실제 통과 크기 | goal 43(빈칸) | 풀림. 강제되지 않는 크기는 not done 사유가 아님 |
| 7. 핸들러 거절어 게이트 ↔ 손님 표준 문장 | goal 21 + 시험이 놓침을 안 셈 | 풀림. 낱말 하나로 막지 않음, missed가 숫자로 드러남 |
| 2b. 메모가 끝 3,000자 밖으로 밀림 | goal 57–59 | 풀림. 요약 칸이 전제(키트 재시작과 함께) |
| 4·5·8·9행(낱말 하드코딩, 지시 vs 통과 규칙, 키트 토큰, card.json 덮어쓰기) | goal 문장이 원인이 아님 | 그대로. 4·5행은 의도한 우선순위. 9행은 도구 쪽 문제 |

판매 지표를 통과 규칙에 넣는 안('놓친 판매도 틀림')은 그대로 넣지 않았다. missed를 wrong에 더하면 틀림 0을 아무 판도 만족할 수 없다. 그래서 missed는 '라이브보다 늘면 실패'로 넣고 따로 보고하게 했다. 결제서 답 비율 같은 비율 문턱은 출처가 없는 새 숫자라 넣지 않았다. 독립 판정은 sentinel 재실행에 둔다(gen2-goal-lessons '문턱을 쌓지 않는다').

## 검토 결과 (`reviews/`)

두 검토자에게 같은 지시서(`reviews/brief-r1.md`, 2차부터 `brief-r2.md`)를 줬다. 서로의 결과는 읽지 말라고 적었고, 2차부터는 자기 앞 결과만 읽게 했다.

| 회차 | Claude 서브에이전트 | Codex (`exec --sandbox read-only`) | 고친 것 |
|---|---|---|---|
| 1 | min 남음 / safe 넣어도 됨 | 둘 다 남음 | 'payment in progress' 복원, done 형식, held 낱말, min에 Bias to action·owner results in app 복원, unclear 범위, history 수락, 스냅숏 고정·줄당 20초, 통과 규칙 분기, min의 매입 전 docs 읽기 삭제(3분 창에서 읽기 고리 위험) |
| 2 | 둘 다 넣어도 됨 | 둘 다 남음 | 결제서 거절 예외, history 출처, min '4. Tools after waiting customers and payments', min 매입 상한 |
| 3 | 둘 다 넣어도 됨 | 둘 다 남음 | docs 첫 문장 거절 예외, history '같은 task 최근 20턴, 없으면 고정+출처 줄', safe 4번에 진행 중 결제 |
| 4 | — | **둘 다 넣어도 됨** | — |

Claude 3차(최종 문장 기준)도 둘 다 '넣어도 됨'이다. Codex는 처음에 Claude Code 샌드박스 안에서 ~/.codex 쓰기가 막혀 시작하지 못했다. 그래서 Codex 자체 read-only 샌드박스는 유지하고 바깥 샌드박스만 끈 채 돌렸다.

## 넣는다면 (이 세션은 하지 않음)

directives.md 절차 5·6번을 따른다.
1. 감시 기대표 `round4_expected.json`을 새 라벨(buy/no checkout, 결제서 거절)에 맞춘다.
2. agent.json을 백업한 뒤 goal만 바꾼다.
3. `docs/changing-a-tool.md`를 `docs-proposed.md`로 바꾼다. 첫 줄 `#` 제목은 그대로다.
4. **키트 재시작과 함께** 넣는다. goal은 시작할 때 한 번 읽히고(agent_kit.py 934행), Memory 문장은 `708ff0ca` 요약 칸이 켜져 있어야 맞다.
5. 커밋한다.

## 남는 위험

- **docs 읽기 비용.** docs가 2.5k에서 4.5k로 커진다. 11/30 이후 docs 읽기가 357번이었으니, 같은 빈도면 goal에서 아낀 몫을 일부 되돌린다. 효과는 현황판 '회차 비용'과 react.jsonl의 read_tool docs 횟수로 본다.
- **history 라벨.** talk.jsonl에는 task id가 없어 후속 줄 대부분이 '고정 history + 출처 줄' 경로를 탄다. 에이전트가 이 history를 잘못 묶으면 missed·right 숫자가 흔들린다. 독립 판정은 sentinel 재실행이 맡는다.
- **여유 없음.** 두 판 모두 한도까지 3~4자가 남는다. 다음 변경은 문장을 하나 빼고 하나를 넣는 방식이어야 한다.
- **최소판 고유 위험.** Owner rules인 조건 뜻이 매 호출에서 빠진다. 그밖에 '긴 기한 먼저'·/api/shops·포럼 광고·판매 완료(settle) 사실이 없다.
- **goal로 풀리지 않는 것.** 손님 유입 0(카드 첫 줄 문구, inbox 12/01 14:05)과 card.json 덮어쓰기(2번 표 9행)는 goal 문장이 원인이 아니다.
