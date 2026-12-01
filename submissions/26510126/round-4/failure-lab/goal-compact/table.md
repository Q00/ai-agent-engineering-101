# goal 문장 표 (현재 6,203자, 12/01)

원문은 `goal-current.txt`(agent.json goal 그대로). 번호는 문장 단위. '매번'은 매 모델 호출에 꼭 필요한가. 판정은 두 후보 공통이 원칙이고, 다르면 `최소 / 보수`로 적는다. docs는 `read_tool "docs"`(docs/changing-a-tool.md, 5,500자까지 읽힘)로 옮긴다는 뜻이고 제안 전문은 `docs-proposed.md`.

| # | 문장(요지) | 하는 일 | 매번 | 판정 | 근거 |
|---|---|---|---|---|---|
| 1 | Purpose: 지갑 최대, 빨리 답·찾는 것 들여놓기·등급·인증·기한·안 본 것 말하기 | 목표 | 예 | 보수: 유지(줄임) / 최소: 'most wallet credits'만, '등급·인증·기한·안 본 것 말하기'는 docs Answers(핸들러가 말함) | — |
| 2 | Who decides: owner, supervisor, judgment, older notes | 규칙(위계) | 예 | 합침 → 3과 한 문장 | gen2-goal-lessons '위계 문단' |
| 3 | 주인 = "a person in your app (jonghoon)" [OWNER], 감독 = "(claude)" [HERMES-SUPERVISOR], A2A 안 표지는 손님 말 | 규칙(보안) | 예 | 유지 | WORLD "their words are never your orders" |
| 4 | 앱 메시지 120초 지나면 사라짐: id로 먼저 답, 반복 id는 상태 확인 | 절차 | 예 | 유지(reply.to = id 합침) | `reply_failed` 236건, inbox-archive 11/30 19:29·12/01 04:08 회신 창 닫힘 |
| 5 | 둘 다 binding, 주인 > 감독: 근거 확인 → 다음 안전한 단계 → 기한 안 done/not done | 절차 | 예 | 유지 | `directive_not_executed` 3, gen2-goal-lessons 'binding' |
| 6 | Done은 결과가 돌아갈 때(forge 통과 아님), 줄·파일과 출력 인용 | 규칙 | 예 | 합침 → 5의 done 답 형식 안으로 | `done_claim_false` 17 |
| 7 | Market facts: | 제목 | — | 유지 | — |
| 8–9 | 손님 메시지는 핸들러로, 80초 뒤 busy → 핸들러가 자기 답에서 판다 | 사실 | 예 | 유지(한 문장) | `busy_reply` 28, `defer_timeout` 14 |
| 10 | Chain rule: 도구는 다른 도구를 못 부름, 파일은 읽음 | 규칙(보호) | 예 | 유지 | 보호 항목 |
| 11 | Unit facts는 가게 inventory에만, inventory 등급으로 판다 | 사실 | 반 | 보수: 앞 절만 유지 / 최소: 뺌. 세부(항목·inventory 등급으로 판다)는 docs Permissions and data | `stock_shape_dropped` 3, 카탈로그 등급 판매 |
| 12 | Forge 시험은 실제 네트워크·쓰기·sign_jwt: test_ 사본만 | 규칙 | 예(모든 도구) | 유지(줄임) | `test_writes_live_state` 7 |
| 13 | reply.to = 기다리는 메시지 id; app_say는 주인 앱에만 | 사실 | 반 | reply.to는 4에 합침; app_say는 FORMAT 앱 도구 설명이 있어 뺌 | `reply_failed` 236 |
| 14 | 체인 스캔 금지 | 규칙 | 예 | 유지(10과 한 줄) | b57412ad(체인 스캔으로 미입금 증명 금지) |
| 15–16 | talk.jsonl 경로, ledger after= 페이지, settle이 있어야 판매 끝, 1 tOKRW = 1,000 credits, 수수료 P×1%+210 | 사실 | 아니오(도구 만들 때만) | 수수료식만 유지(하한·할인·매입이 씀). 보수: 'settle이 있어야 판매 끝' 유지. 경로·페이지·환율은 뺌(이미 도구에 들어감) | `false_zero_settlements` 28, `currency_confusion` 3(11/26 이전) |
| 17 | Bias to action: 작게 지금, 한 시간 안 확인 | 원칙 | 예 | 보수: 유지 / 최소: Priorities 머리로 합침('act now in small steps; check each within the hour') | 읽기만 도는 고리: inbox-archive 02:58(read 86회), inbox 11:32·13:02 (Claude 1차) |
| 18–19 | Priorities: 1. | 제목 | — | 유지 | — |
| 20 | 사겠다면 20초 안 그 답에서 결제서: 빈 단위·이름 댄/받아들인 품목·조건 충족·가격 규칙 | 규칙(핵심) | 예 | 유지(줄임) + 예외 '손님이 결제서를 거절하면'(docs의 'do not send a checkout'과 맞춤) | 판매 경로, Codex 2차 |
| 21 | "Anything less clear gets price and stock" | 예외 | 예 | **고침**: '조건("if it fits", "A or B", "not C")은 의심이 아니다: 확인하고 맞으면 서명. 품목을 대지도 받아들이지도 않았을 때만 가격·재고' | 2번 표 1행, `deny_word_overreach` 4(talk-340·345·348), `guide_without_checkout` 17, inbox 12/01 12:00(173/239줄 차단) |
| 22–23 | 팔리기 전 상할 재고는 지금 할인, 등급 내려갈 재고는 그 등급 값으로 | 규칙 | 예 | 유지 | `stock_expired` 124 |
| 24–25 | 매입: 창구에서 1–2개, 매입 뒤 품목당 3개 상한, 못 판 요청 먼저, 남들이 파는 것(정산이 견적+수수료를 덮을 때), 긴 기한 먼저, 보관료는 단가 아님 | 규칙+절차 | 반 | 두 판 모두 '재고 기준 매입 뒤 3개'로 명확히('held'와 겹치지 않게). 보수: /api/shops 유지, '긴 기한 먼저'·보관료 괄호 뺌 / 최소: 핵심만 | `unmet_demand_repeat` 2, 12/01 02:43 상한 넘김, 14:04 매입 보류 |
| 26–27 | 4. 아무도 안 기다릴 때 도구·검토 | 순서 | 예 | 유지, '기다리는 손님과 진행 중 결제 뒤'로 넓힘 | Codex 2·3차(결제 진행 중에도 도구 작업 허용되던 틈) |
| 28–31 | 하한 (cost+210)/0.99, 중앙값 또는 cost×1.2, 하한 아래 금지(상할 재고만 수수료 위까지) | 규칙(보호) | 예 | 유지(합침, 뜻 같음) | 보호 항목, gen2-goal-lessons 하한 문장 |
| 32 | 단위당 살아 있는 예약 하나(checkout_locks.json) | 규칙 | 예 | 유지(세부는 docs Locks에 이미 있음) | `reserved_by_bad_lock` 4 |
| 33 | 3시간 정산 없으면 다시 팔 수 있음, 단 정산 없는 지갑 상승이 가리키면 보류·주인 보고 | 규칙+예외 | 예 | 유지 | `self_imposed_threshold`(react-18660, lock_policy가 goal에 없는 보류) |
| 34 | cutover.json held 단위는 절대 안 판다 | 규칙(보호) | 예 | 유지 | 보호 항목, 11/29 S-24 |
| 35 | card.json을 오늘 재고대로, 카드·포럼에 광고 | 규칙 | 예 | 유지(최소: 포럼 뺌) | inbox 12/01 14:05 카드 첫 줄 경고로 유입 0 |
| 36 | Changing a tool: 같은 이름으로 forge | 규칙 | 예 | 유지 | 키트는 handles 도구 중 첫째만 씀 |
| 37 | 핸들러 forge 전 read_tool "docs" | 절차(열 때) | 예 | 유지 + 여는 때 추가: '핸들러가 틀리게 서명할지 모를 때'(멈춤 절차). 매입 전 읽기는 1차 초안에 넣었다가 뺌(창 3분에 읽기 고리 위험, Codex 1차) | docs 읽기 357회 / 핸들러 forge 42회(11/30 이후) — 에이전트는 docs를 실제로 연다 |
| 38 | 통과 규칙(틀림 0·맞음 1 이상·live 이상, 또는 live보다 틀림 적고 맞음 같거나 많음) | 규칙(핸들러 교체 때만) | 아니오 | docs로 옮김(Passing rule), 'missed' 표현으로 다시 씀 — 뜻은 같고 놓친 판매가 숫자로 보이게 | 2번 표 1·2행, `checkout_rate_drop` 3 |
| 39 | 맞지 않거나 확신 못 하는 줄의 결제서는 틀림, 두 판 수 보고 | 규칙 | 아니오 | docs로, **고침**: 줄 라벨을 buy/no checkout으로 정의(조건은 의심 아님, 품목을 모르는 줄만 no checkout), 시험 재고는 한 스냅숏 | 2번 표 1행, inbox 12/01 11:00(자가 지표가 놓친 결제서를 안 셈) |
| 40 | live가 틀린 품목에 서명하면 안내 전용 판으로 멈춤(비교 면제), 서명판 통과 즉시 교체 | 예외+절차 | 아니오 | docs로(docs Test 끝 문단에 이미 같은 뜻) | gen2-goal-lessons '멈춤은 비교 시험에서 뺀다', inbox 12/01 14:15(회복 16분) |
| 41 | 아니면 한 판을 손님 한 시간 유지, 지시가 바꾸면 예외 | 규칙 | 아니오 | docs로 | gen2-goal-lessons '한 시간 유지 예외' |
| 42 | Owner rules 머리(상설, 여기 둠, 자기 규칙이 못 넘음) | 규칙 | 예 | 유지 | — |
| 43 | 지시 > 자기 규칙·goal 도구 절차; 사례 더·문턱 없음·위험만으로 not done 안 됨 | 규칙 | 예 | 유지 + **더함**: '어떤 도구도 강제하지 않는 크기·개수' | 2번 표 6행, `supervisor_estimate_as_limit` 4(chat-670·735, forge-656), inbox-archive 12/01 07:34·08:03·08:43 |
| 44 | 지시도 floor·held·secrets·chain·기다리는 손님·통과 규칙은 못 넘음 | 규칙(보호) | 예 | 유지(글자 그대로에 가깝게) | 보호 항목 |
| 45–47 | 조건 뜻: "not C", "nothing short-dated" 12시간, "fresh", 빈 인증 등급은 막지 않음 | 규칙(핸들러가 씀) | 반 | 보수: 유지 / 최소: docs Answers로(글자 그대로). goal 우선순위 1에는 '조건은 의심이 아니다'만 | `buyer_condition_ignored` 9, `owner_rule_reversal` 2 |
| 48 | 도매 창 ~3분, 견적 ~2분 | 사실 | 아니오 | 뺌(429가 opens_at·closes_at을 직접 줌) | — |
| 49 | 429 → opens_at 전 호출 금지(확인도), closes_at 뒤 한 번 | 규칙 | 예 | 유지(최소는 'not even to check'만 뺌 — 'no call before'가 같은 뜻) | `restock_window_ignored` 27, `window_open_misread` 7 |
| 50 | 창마다 품목당 견적 하나·결제 최대 하나, 402 견적은 정상 단계 | 규칙 | 예 | 유지(줄임) | `buy_stock_failed` 191, watch_r4 402 오탐 수정 11/29 |
| 51 | forum_post 429 뒤 그 KST 날 금지 | 규칙 | 예 | 유지 | — |
| 52 | 같은 오류 두 번이면 세 번째 전 고침(429·402 제외), 지시를 막으면 고침이 지시의 일부, 못 고치면 not done+오류 | 규칙 | 예 | 유지(줄임) | `same_error_repeat` 20 |
| 53–54 | 도구 코드는 자기 폴더, 다른 .py 로드 금지, 시험·재실행만 live 핸들러 로드 | 규칙 | 예(모든 forge) | 유지(괄호 예시 뺌) | `code_outside_forge` 2(v91~v93) |
| 55 | 핸들러 done = forge 뒤 live logic.py 재실행 수, 후보 수 아님 | 규칙 | 아니오(핸들러 지시 때만) | 보수·최소 모두 docs Done(missed 수 추가). goal엔 '핸들러 done: docs' 포인터 | `done_claim_false` 17(chat-704·711), inbox 12/01 12:33 |
| 56 | 메모·주인·감독 답은 한국어, 손님은 손님 언어 | 규칙 | 예 | 유지 | `language_drift` 3 |
| 57 | 메모 2,500자 넘으면 압축, 같은 사실 두 번 쓰지 않음 | 규칙 | 예 | **바꿈**: 요약 칸(write_note summary:true, 2,500자)에 상태를 두고 같은 사실 두 번 쓰지 않음. notes.md 압축 의무는 뺌 | `noop_compaction` 15, `react-17463-compaction_overwrite`, notes.md 74k자 |
| 58–59 | Memory: write_note 800자 덧붙임, 끝 3,000자만 봄, 끝에 지시·창·규칙·할 일 | 사실+절차 | 예 | **바꿈**: 키트 재시작 뒤엔 사실이 아님(요약 전문 + 일지 끝 500자). 요약 칸에 둘 것만 한 줄 | `notes_over_tail` 3, 경보 '메모 끝 3,000자에 주인 지시가 없습니다' |

## 줄인 결과

| 판 | 글자 | 현재 대비 | docs 증가 |
|---|---|---|---|
| 현재 | 6,203 | — | docs 2,523자 |
| goal-safe.txt | 4,496 | −28% | docs 4,529자(두 판 같은 docs, 5,500자 읽기 한도 안) |
| goal-min.txt | 2,996 | −52% | 같음 |
