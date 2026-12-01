# Week 13 — 거래를 끝까지 닫는다 (26510124)

Round 4에서 우리 가게(살림채움)가 실제로 판 거래 한 건을 강의의 모의 결제 레이어에 연결해
협상 → 계약 → 결제 → 정산 → 기록을 한 번에 닫고, 같은 거래에 환불을 적용했다.
외부 패키지와 API 키가 필요 없다. Python 3.12 표준 라이브러리만 쓴다.

## 제출물이 있는 곳

| 과제가 요구한 것 | 파일 |
|---|---|
| 제출물 1: 엔드투엔드 거래 기록 | `logs/trade-market.jsonl` 의 0~8번 줄 |
| 제출물 2: 환불 케이스 | `logs/trade-market.jsonl` 의 9~12번 줄, 콘솔 출력은 `logs/refund-market-1201-1919.txt` |
| 실행 코드 | `contract.py`, `record.py`, `trade.py`, `verify.py`, `tamper_check.py` |
| 결제 레이어 | `mock_payment.py` (13주차 강의노트의 코드 그대로) |
| mandate | `mandate-market.json` (실제 거래용), `mandate.json` (규칙 협상용) |
| 계약 스키마 | `contract_schema.json`, 만드는 코드는 `contract.py` 의 `seal()` |
| 실제 거래 근거 | `source/market-o-13de96329a1c.json` |
| 과정 기록 | `RECORDER.md` |

## 근거가 된 실제 거래

- 2026-11-29, 손님 김연수-075b가 살림채움에서 "[모던하우스] ON 비스트로 프라이팬 IH 24cm" B등급 1개를 14,510 credits에 샀다.
- 시장 장부 36380번(주문 `o-13de96329a1c`)과 36381번(정산)이다. 정산 줄에 Maroo testnet tx hash가 있다.
- `source/` 의 두 줄은 가게 서버의 장부 사본에서 가져왔고, 공개 장부 `https://market.ourolabs.ai/api/ledger?after=36379` 의 첫 두 줄과 필드 하나까지 같다(2026-12-01 확인).
- 주문이 열리고 5초 뒤에 정산됐다. 흥정은 없었고 손님이 가게의 결제서 가격을 받아들였다.

실제 정산은 근거일 뿐이다. 이 과제의 결제·정산은 모의 장부에서 강의의 수수료 3%로 다시 계산한다(시장의 실제 수수료와 다르다).

## 거래 기록 읽는 법

거래 한 건이 JSONL 파일 한 개다. 한 줄은 `{seq, kind, prev, data}` 이고, `prev` 는 바로 앞 줄의 SHA-256이다.

| seq | kind | 내용 |
|---|---|---|
| 0 | negotiation | 근거가 된 시장 장부 두 줄과 합의문 (프라이팬 1개, 14,510) |
| 1 | contract | `meshkit.transaction-contract/v1` 계약 wrapper |
| 2 | state | → created |
| 3 | routing | 라우팅 판정 `auto` 와 그때 쓴 mandate (14,510 ≤ 한도 20,000, 신뢰 판매자) |
| 4 | state | created → paid |
| 5 | ledger | 정산 항목 셋: user -14,510, seller +14,075, platform +435 |
| 6 | balances | 정산 후 세 계정 잔고와 합 0 |
| 7 | event | `meshkit.transaction-event/v1` settled 이벤트 (계약 ID·해시, 플랫폼 인증 태그) |
| 8 | state | paid → settled |
| 9 | ledger | 환불 항목 셋: user +14,510, seller -14,075, platform -435 (같은 txn) |
| 10 | balances | 환불 후 잔고 셋(모두 0), 합 0, 거래 전 잔고, 일치 여부 |
| 11 | event | `meshkit.transaction-event/v1` refunded 이벤트 |
| 12 | state | settled → refunded |

환불 후 검산 한 줄 (`logs/refund-market-1201-1919.txt` 끝, 같은 값이 10번 줄에도 있다):

```
검산: 환불 후 user 0 == 거래 전 0, seller 0 == 거래 전 0, 장부 항목 6개(원 결제 3개 그대로) -> 일치
```

거래마다 원장을 새로 시작하므로 거래 전 잔고는 셋 다 0이다.

## 재생해서 확인하기

```
cd submissions/26510124/week-13
python verify.py logs/trade-market.jsonl        # 21/21 통과, 종료 코드 0
python tamper_check.py logs/trade-market.jsonl  # 변조한 사본 셋을 verify가 모두 거부
```

`verify.py` 는 `trade.py` 를 쓰지 않는다. 기록만 읽어서 다음을 다시 계산한다.

- 줄 사슬(`seq`, `prev`)
- 기록된 입력으로 합의문을 다시 만든 결과가 기록과 같은지
- 시장 정산 줄의 `prev` 가 주문 줄의 해시인지, 계약의 손님·가게·금액이 정산 줄과 같은지
- 계약 해시, 인증 태그 셋
- 기록된 mandate로 `route_payment` 를 다시 부른 결과가 판정과 같은지
- 상태 전이가 전부 허용된 전이인지
- 장부 묶음마다 합이 0인지, 정산 항목이 금액·수수료 3%와 맞는지
- 기록에 적힌 잔고가 항목을 다시 더한 값과 같은지
- 이벤트의 스키마, 인증 태그, 계약 ID·해시·금액
- 환불이 원 결제의 정확한 반대 항목인지, 원 항목 셋이 남아 있는지, 환불 후 잔고가 0인지

새 거래를 직접 만들려면:

```
python trade.py run --source source/market-o-13de96329a1c.json --mandate mandate-market.json --out logs/my-market.jsonl
python trade.py run --qty 5 --out logs/my-big.jsonl     # 규칙 협상, 35,000원, 한도 초과 -> y/n을 묻는다
python trade.py refund logs/my-market.jsonl
python verify.py logs/my-market.jsonl
```

## 실행한 거래 다섯

| 기록 | 협상 | 판정 | 최종 상태 | verify |
|---|---|---|---|---|
| `trade-market.jsonl` | 실제 거래, 14,510 | auto | settled → refunded | 21/21 |
| `trade-auto.jsonl` | 규칙 협상, 14,000 | auto | settled → refunded | 17/17 |
| `trade-confirm-yes.jsonl` | 규칙 협상, 35,000 (한도 20,000 초과) | confirm, 답 y | settled | 16/16 |
| `trade-confirm-no.jsonl` | 규칙 협상, 35,000 | confirm, 답 n | cancelled | 11/11 |
| `trade-reject.jsonl` | 규칙 협상, 금지 목록의 판매자 | reject | cancelled | 10/10 |

규칙 협상 넷은 실제 거래를 붙이기 전에 먼저 만든 것이다. 가게는 정가에서 300원씩 내리고 손님은 300원씩 올린다.
이 넷의 기록에는 `balances` 줄이 없다(그 뒤에 추가한 기능이다).

거부된 시도도 로그로 남겼다.

- `logs/refund-twice-1201-1850.txt`: 이미 환불한 거래를 다시 환불 → `refunded -> refunded` 전이 거부
- `logs/refund-cancelled-1201-1850.txt`: 취소된 거래를 환불 → `cancelled -> refunded` 전이 거부

## 한계

- **대화 원문이 없다.** 그 손님과 주고받은 문장은 가게 서버 로그(`react.jsonl`, `app.jsonl`, `agent-kit.log`, 서비스 콘솔)에서 찾지 못했다. 합의의 근거는 시장 장부의 주문 줄과 정산 줄뿐이다.
- **실행 중인 미니앱이 결제 레이어를 부른 것이 아니다.** 미니앱이 끝낸 거래의 장부 줄을 나중에 가져와 독립 실행 코드에 넣었다.
- **실제 거래의 mandate는 과제용으로 만든 것이다.** 손님 김연수-075b가 실제로 어떤 위임을 갖고 있었는지는 알 수 없다.
- **환불은 과제용이다.** 실제 손님은 환불을 요청하지 않았고, 기록의 사유에도 그렇게 적었다.
- **confirm 경로의 y/n은 한 번만 사람이 키보드로 쳤다.** `logs/trade-confirm-hand.jsonl` 은 12월 1일 19:25에 본인이 질문에 `y` 를 직접 입력한 실행이다(settled, verify 17/17). `logs/trade-confirm-yes.jsonl` 과 `logs/trade-confirm-no.jsonl` 은 `echo y | python trade.py run ...` 처럼 표준 입력에 넣은 것이고, `n` 은 직접 입력해 보지 않았다. 세 기록 모두 `human.source` 가 `stdin` 이라 로그만으로는 둘을 구분할 수 없다.
- **HMAC은 부인 방지가 아니다.** 데모 키가 코드에 공개돼 있어 누구나 같은 태그를 만들 수 있다. 태그는 변조 탐지 실습용이다.
- **기록 끝을 통째로 잘라내는 것은 못 잡는 경우가 있다.** 환불 줄(9~12)을 모두 지우면 settled로 끝난 정상 기록과 구별되지 않는다. 마지막 한 줄만 자르는 것은 잡는다. 잡으려면 기록 바깥에 마지막 줄의 해시를 따로 고정해 둬야 한다.
- 온체인(Maroo testnet) 선택 트랙은 하지 않았다. tx hash는 시장이 낸 실제 정산의 것이고, 이 과제가 만든 것이 아니다.
- `logs/tamper-*-1201-1851.txt` 세 개는 `tamper_check.py` 를 만들기 전에 일회용 스크립트로 만든 사본을 검증한 출력이다.
