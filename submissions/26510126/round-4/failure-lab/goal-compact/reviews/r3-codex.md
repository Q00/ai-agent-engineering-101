goal-min: 남음  
goal-safe: 남음

- **결제서 거절** — 두 goal과 시험 라벨에는 반영됐다. 공통 docs의 `unless checkouts are paused`는 아래의 거절 예외와 상충한다. 첫 문장의 예외를 `unless checkouts are paused or the customer declines a checkout`으로 바꾼다.
- **후속 줄 history** — 라벨과 함께 고정하는 것은 해결됐다. 다만 `same customer's earlier lines … ("from")`은 다른 대화를 섞을 수 있다. 키트는 `task.id`별 최근 20개를 쓰고, `talk.jsonl`의 `from`은 검증되지 않은 이름이다. `Use the last 20 turns from the same task when available. Otherwise, freeze an explicit replay history with the label and cite the talk.jsonl rows used.`
- **손님·결제 우선** — 최소판은 4번에서 해결됐다. 보수판은 `Tools and review when nobody waits`라서 대기 손님 없이 결제만 진행 중일 때도 일반 도구 작업을 허용한다. `Tools and review come after waiting customers and payments in progress.`
- **매입 상한** — 두 후보 모두 매입 후 품목당 총 3개로 명시했다. 최소판의 도매 전 docs 읽기 삭제와 `closes_at` 복원도 유지됐다.
- **품목·조건** — 품목 불명이나 조건에 맞는 재고가 없으면 결제서 없이 답한다. 이전 제안 수락을 인정하고, 낱말 하나로 결제서를 막지 않는다.
- **시험·통과** — 줄·라벨·재고·잠금, 줄당 20초, forge 전후 동일 입력, 설치판 전수 집계를 유지했다. 서명판 대비 오답 감소 분기, 안내 전용판 비교 면제, 시험·재실행의 live 로드 예외도 유지했다.
- **응답·보호** — 두 후보 모두 `done`에 실전 근거, `not done`에 차단 사유와 기록을 요구한다. 임의 크기 한도 예외와 429·402 견적의 오류 제외를 유지했다. floor·held units·secrets·chain rule·주인 우선 위계도 유지했다.
- **분량** — 최소판 2,997자, 보수판 4,484자, docs 4,461자로 모두 한도 이내다.