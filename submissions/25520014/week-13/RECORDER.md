# RECORDER — week-13

시각은 2026-11-30 KST, 커밋 시각 기준.

## LLM에게 시킨 것

도구: Claude Code (Opus 5.5). 코드·로그·이 문서 모두 Claude Code가 썼고, 사람(소유자)은 커밋 전에 검토한다.

| 무엇을 시켰나 | 결과 |
|---|---|
| week-13.html 강의와 HW를 읽고, 강의 `mock_payment.py`를 고치지 않은 채 협상→계약→라우팅→정산→이벤트 한 거래와 환불 하나를 로그로 남겨라. 제3자가 로그만으로 재생·검증할 수 있게 verify 스크립트도. 다른 학생 코드는 베끼지 말 것. | 이 폴더 전체 |
| meshkit 패키지를 쓸 것, 레포에 없으면 week-13.html 스키마를 따를 것 | 레포(upstream main)에 meshkit 패키지가 없어 mock_payment.py가 읽는 필드에 맞춰 `contract_schema.json`을 적었다 |

## 버린 것

| 시도 | 버린 이유 | 흔적 |
|---|---|---|
| LLM이 매 라운드 가격을 정하는 흥정 | 키 없이 재현이 안 되고, 같은 입력에 다른 흥정이 나와 verify가 rounds를 다시 계산할 수 없다. 규칙 기반으로 바꿨다 (`negotiate.replay`) | 코드로 만들기 전에 버림 |
| demo 1차: 환불 단계에서 `TypeError: Record.find() got multiple values for argument 'kind'` | 검색 인자 이름 `kind`가 ledger_post의 필드 `kind`와 겹쳤다. 인자 이름을 `line_kind`로 바꿈 | 커밋 c11cda6 → d69a4a3, `logs/attempts/01-refund-crash/` (c11cda6 코드로 다시 돌린 출력) |
| demo 2차: 모든 검사 PASS(47), 그러나 환불 검산이 `user 0 -> 0, seller 0 -> 0` | 거래 전 잔고가 0이면 "환불 후 = 거래 전"이 아무것도 증명하지 못한다. 앞에 계란 거래를 하나 정산해 두고 다시 돌림 | `logs/attempts/02-check-trivial/`, 커밋 c6c0f29 |
| 상태 `paid`와 `settled`를 장부 항목 두 번으로 나누기 | 강의 mock은 결제와 정산을 `ledger.post` 한 번으로 한다. mock을 고치지 않기로 했으므로 `paid`는 라우팅 통과 후 집행 시작을 뜻하는 상태 줄로만 남겼다 | 코드로 만들기 전에 버림 |

## 숫자

- 반복 시간: 첫 코드 커밋 17:54 → 제출 run 17:58. demo 1회 실행은 1초 미만.
- 폐기율: demo 실행 4회 중 3회 폐기 (scratch 1차 crash, scratch 2차 0→0, 02-check-trivial), 채택 1회 (`logs/`).
  `attempts/01`은 1차 crash를 증거로 남기려고 같은 코드로 다시 돌린 것이라 세지 않았다.
- 인간 개입: 사람 확인 답 두 번 모두 사람이 치지 않았다. `cooker` n은 `--confirm n` 인자로, `logs/confirm-y`의 y는
  `printf 'y\n' |`로 Claude Code가 넣었다. 소유자가 직접 y/n을 쳐 보려면 `--confirm` 없이 실행하면 된다.
