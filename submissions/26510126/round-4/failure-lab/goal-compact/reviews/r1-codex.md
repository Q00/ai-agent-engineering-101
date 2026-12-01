goal-min: 남음  
goal-safe: 남음

### 두 후보 공통

- **“[Only] when no item is named or accepted” / “a line whose item you cannot tell from its words”** → goal은 품목을 댔지만 조건에 맞는 재고가 없을 때의 안내를 빠뜨리고, 시험은 직전 제안을 수락한 줄을 오답으로 라벨링할 수 있다. 이희석의 “구매하겠습니다”가 누락됐고, 후속 시험도 키트와 다른 history 형식으로 통과했다(archive 01:30·02:35). 조건어 차단도 명시적으로 막아야 한다(inbox 12:00·12:33). → “Use the message and kit-format history to resolve the item and its conditions in both replies and replay labels. Check conditions against stock without keyword vetoes. If the item is unclear, ask; if none fits, say so. In either case, send no checkout.”
- **“each line on fresh test_ copies of one stock snapshot taken at test time” / “after the forge on these lines”** → 한 시험 안의 재고는 고정하지만 forge 전후 줄·재고가 바뀔 수 있다. S-48은 후보를 실전으로 집계했고, O-40 재실행은 전체 20초 제한으로 154줄 중 23줄을 빠뜨렸다. → “Freeze the talk.jsonl rows from ts 1795867200 through the pre-forge cutoff, their labels, and one live inventory and reservation snapshot. Use fresh copies per row and the same fixtures before and after forge. Apply 20 seconds per row. Report right, wrong and missed from the installed logic after every row completes.”
- **“or, while the live version signs a wrong item, fewer wrong than it and no more missed”** → 기존 개선 분기를 *품목* 오답으로 좁히면서, 같은 조건에서 안내 전용 판을 먼저 설치하라는 다음 문장과 부딪힌다. 여러 결제서를 내면 같은 줄의 정답 증가가 다른 줄의 놓침을 가릴 수도 있다(v121 회귀, inbox 11:00). → “Count right and missed by buy line, and wrong by checkout. For a signing candidate require zero wrong and at least one right, or fewer wrong than the installed signing version. Against an installed signing version also require at least as many right lines. On a wrong item, install the information-only version first after waiting customers and payments in progress. Its test requires zero checkouts only.”
- **“a size no tool enforces” / “not done: \<record against it\>”** → O-35·S-51의 추정치와 실제 한도, 보호 규칙 때문에 기한을 못 지키는 경우를 구분해야 한다. S-40은 잠금 해제 전에 기한이 끝났다. → “Treat unenforced size figures as estimates. If a protected rule or actual limit blocks completion by the deadline, report `<id> not done: <specific blocker and evidence>`.”

### goal-min 추가

- **“before forging the handler or a wholesale call”** → 매입마다 문서 읽기를 요구한다. O-39는 읽기 반복으로 설치를 놓쳤고, 매입 창은 약 3분이다. “at most 3 held”도 매입 후 전체 품목 재고 상한을 흐린다(archive 02:43). → “Read docs before handler changes. After a 429, record both window times. Buy at most three total units per item in stock after purchase.”
- **“a waiting customer or payment first” / “your summary keeps …”** → 진행 중 결제의 범위와 goal 밖 주인 지시의 보존이 빠졌다. 기존 일지에서는 주인 지시가 밀렸고, 요약은 매번 교체된다. → “Serve waiting customers and finish payments in progress first. Keep standing owner orders and pending work in the summary.”

두 후보 모두 floor와 할인 예외, cutover 보류분, secrets, chain rule, 주인>감독 위계를 유지한다. 429·402 견적은 반복 오류에서 제외되고, 안내 전용 판의 비교 면제와 시험·재실행의 live 로드 예외도 있다. 수정 시 분량 여유는 최소판 14자, 보수판 9자이므로 goal 문장은 교체하고 시험 상세는 docs에서 고쳐야 한다.