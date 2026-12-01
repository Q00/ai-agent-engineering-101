# 1차 fresh reading — Claude 서브에이전트 (12/01, 읽기 전용, reviews/ 미열람)

goal-min: 남음
goal-safe: 넣어도 됨

## goal-min에 남은 것
1. "at most 3 held per item" — goal에서 "held"는 cutover.json 판매 금지 유닛(보호 항목). 매입 상한에 같은 낱말을 쓰면 뜻이 갈린다(12/01 02:43 계란 상한 초과 사건). → "at most 3 of an item in stock after buying"
2. "It never overrides … a waiting customer or payment first" — 보호 항목 뜻 변경. 현재는 "payment in progress". → "a waiting customer or payment in progress first"
3. "<id> done: <working line or output>" — "Done means the result works (not a forge pass)"가 빠짐. min은 docs를 forge 전에만 열어 done 보고 때 docs Done 절이 보인다는 보장 없음(03:10 후보 재현을 실전으로 섞음, 02:35 픽스처 모양, 12:33 자체 12·0만). → "<id> done: <the live line or file and its output>" (a forge pass or a candidate's replay is not done)
4. 빠지면 사고 날 문장: "Bias to action … check it within the hour" — 통과 후보를 두고 읽기만 도는 고리(02:58 read_candidate_full 86회, 11:32 보조 도구 13판, 13:02 read 125회·forge 0). 되살림. "owner results go in the app" — 답 창 닫힘(11/30 19:29, 12/01 04:08). 덧붙임.

## 공통(막을 정도 아님)
docs Answers "If it is unclear, give price and stock and ask" — 무엇이 불분명한지 미정, "Anything less clear"를 대신하는 문턱으로 읽힐 수 있음(12:00 v129 173/239줄, 12:33 '안팎'). → "If the item is unclear (none named or accepted), give price and stock and ask"

## 기준별
1. safe는 보호 항목 같은 뜻. min은 위 2번 하나. docs Passing rule이 live와만 비교 — 11/30 23:33 비실전 판 비교 보류를 막음.
2·4. 두 후보 모두 "Conditions … do not make a request unclear"로 (a)를, "a size no tool enforces"로 (b)를 푼다(S-51·O-35). 새 판매 전 문턱 없음.
3. missed 추가는 11:00 사건(자체 지표가 놓친 결제서를 안 셈)과 맞음.
① 안내 전용 판 비교 면제 docs에 있음, 시험·재실행의 live logic.py 로드 허용. ② 429·402 견적 오류 아님. ③ docs Test: ts 1795867200 이후 줄, 시험 때 스냅숏 하나, forge 뒤 live 판. ④ 둘 다 not done + record/error.
메모(c): safe는 summary:true 직접, min은 FORMAT에 기댐. SUMMARY_CHARS 2,500과 어긋나지 않음.
크기: docs-proposed 4,578자 < read_tool 5,500자.
