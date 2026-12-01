# Week 13 — 거래를 끝까지 닫는다 (26510124)

협상 → 계약 → 결제 → 정산 → 기록을 한 번에 통과하는 거래 한 건과, 그 거래에 적용한 환불 한 건이다.
외부 패키지와 API 키가 필요 없다. Python 3.12 표준 라이브러리만 쓴다.

## 제출물이 있는 곳

| 과제가 요구한 것 | 파일 |
|---|---|
| 제출물 1: 엔드투엔드 거래 기록 | `logs/trade-auto.jsonl` 의 0~7번 줄 |
| 제출물 2: 환불 케이스 | `logs/trade-auto.jsonl` 의 8~10번 줄, 콘솔 출력은 `logs/refund-auto-1201-1850.txt` |
| 실행 코드 | `contract.py`, `record.py`, `trade.py`, `verify.py`, `tamper_check.py` |
| 결제 레이어 | `mock_payment.py` (13주차 강의노트의 코드 그대로) |
| mandate | `mandate.json` |
| 계약 스키마 | 아래 "계약 wrapper" 절, 만드는 코드는 `contract.py` 의 `seal()` |
| 과정 기록 | `RECORDER.md` |

## 거래 기록 읽는 법

거래 한 건이 JSONL 파일 한 개다. 한 줄은 `{seq, kind, prev, data}` 이고, `prev` 는 바로 앞 줄의 SHA-256이다.
`logs/trade-auto.jsonl` 의 줄 순서는 과제가 요구한 순서와 같다.

| seq | kind | 내용 |
|---|---|---|
| 0 | negotiation | 협상 입력과 합의문 (계란 20구 2판, 7,900에서 시작해 7,000에 합의, 합계 14,000) |
| 1 | contract | `meshkit.transaction-contract/v1` 계약 wrapper |
| 2 | state | → created |
| 3 | routing | 라우팅 판정 `auto` 와 그때 쓴 mandate |
| 4 | state | created → paid |
| 5 | ledger | 정산 항목 셋: user -14,000, seller +13,580, platform +420 (합 0) |
| 6 | event | `meshkit.transaction-event/v1` settled 이벤트 (계약 ID·해시, 플랫폼 인증 태그) |
| 7 | state | paid → settled |
| 8 | ledger | 환불 항목 셋: user +14,000, seller -13,580, platform -420 (같은 txn, 합 0) |
| 9 | event | `meshkit.transaction-event/v1` refunded 이벤트 |
| 10 | state | settled → refunded |

환불 후 검산 한 줄 (`logs/refund-auto-1201-1850.txt` 끝):

```
검산: 환불 후 user 0 == 거래 전 0, seller 0 == 거래 전 0, 장부 항목 6개(원 결제 3개 그대로) -> 일치
```

거래마다 원장을 새로 시작하므로 거래 전 잔고는 셋 다 0이다.

## 재생해서 확인하기

```
cd submissions/26510124/week-13
python verify.py logs/trade-auto.jsonl        # 17/17 통과, 종료 코드 0
python tamper_check.py logs/trade-auto.jsonl  # 변조한 사본 셋을 verify가 모두 거부
```

`verify.py` 는 `trade.py` 를 쓰지 않는다. 기록만 읽어서 다음을 다시 계산한다.

- 줄 사슬(`seq`, `prev`)
- 기록된 입력으로 협상을 다시 돌린 결과가 합의문과 같은지
- 계약 해시, 계약 ID, 인증 태그 셋
- 기록된 mandate로 `route_payment` 를 다시 부른 결과가 판정과 같은지
- 상태 전이가 전부 허용된 전이인지
- 장부 묶음마다 합이 0인지, 정산 항목이 금액·수수료 3%와 맞는지
- 이벤트의 스키마, 인증 태그, 계약 ID·해시·금액
- 환불이 원 결제의 정확한 반대 항목인지, 원 항목 셋이 남아 있는지, 환불 후 잔고가 0인지

새 거래를 직접 만들려면:

```
python trade.py run --qty 2 --out logs/my-trade.jsonl   # 14,000원, 한도 안 -> auto
python trade.py run --qty 5 --out logs/my-big.jsonl     # 35,000원, 한도 초과 -> y/n을 묻는다
python trade.py refund logs/my-trade.jsonl
python verify.py logs/my-trade.jsonl
```

## 계약 wrapper

```
{
  "body": {
    "schema": "meshkit.transaction-contract/v1",
    "contract_id": "c-" + body 해시 앞 16자 (contract_id를 넣기 전의 body로 계산),
    "parties": {"user": ..., "seller": ...},
    "offer": {"item_id", "item_name", "qty", "unit_price", "total", "currency"},
    "negotiation_hash": 합의문의 SHA-256,
    "created_at": 유닉스 시각
  },
  "hash": body의 SHA-256 (키 정렬, 공백 없는 JSON),
  "auth_tags": {"user", "seller", "platform"}   각자의 데모 키로 만든 body의 HMAC-SHA256
}
```

결제 쪽 코드는 계약을 읽기만 한다. 정산과 환불은 계약 ID와 해시를 참조하는 이벤트를 덧붙인다.

## 실행한 경로 넷

| 기록 | 조건 | 판정 | 최종 상태 | verify |
|---|---|---|---|---|
| `trade-auto.jsonl` | 14,000원, 신뢰 판매자 | auto | settled → refunded | 17/17 |
| `trade-confirm-yes.jsonl` | 35,000원, 한도 20,000 초과 | confirm, 답 y | settled | 16/16 |
| `trade-confirm-no.jsonl` | 35,000원 | confirm, 답 n | cancelled | 11/11 |
| `trade-reject.jsonl` | 금지 목록의 판매자 | reject | cancelled | 10/10 |

거부된 시도도 로그로 남겼다.

- `logs/refund-twice-1201-1850.txt`: 이미 환불한 거래를 다시 환불 → `refunded -> refunded` 전이 거부
- `logs/refund-cancelled-1201-1850.txt`: 취소된 거래를 환불 → `cancelled -> refunded` 전이 거부

## 한계

- **협상은 모델이 아니라 규칙이다.** 가게는 정가에서 300원씩 내리고 손님은 300원씩 올린다. Round 4에서 돌고 있는 실제 가게(살림채움) 미니앱의 대화에 연결한 것이 아니고, 가게 이름과 품목만 빌린 독립 실행 코드다.
- **confirm 경로의 y/n은 사람이 키보드로 친 것이 아니다.** `echo y | python trade.py run ...` 으로 표준 입력에 넣었다. 기록의 `human.source` 는 `stdin` 이다.
- **HMAC은 부인 방지가 아니다.** 데모 키가 코드에 공개돼 있어 누구나 같은 태그를 만들 수 있다. 태그는 변조 탐지 실습용이다.
- **기록 끝을 통째로 잘라내는 것은 못 잡는 경우가 있다.** 환불 세 줄(8~10)을 모두 지우면 settled로 끝난 정상 기록과 구별되지 않는다. 마지막 한 줄만 자르는 것은 잡는다. 잡으려면 기록 바깥에 마지막 줄의 해시를 따로 고정해 둬야 한다.
- 온체인(Maroo testnet) 선택 트랙은 하지 않았다.
- `logs/tamper-*-1201-1851.txt` 세 개는 `tamper_check.py` 를 만들기 전에 일회용 스크립트로 만든 사본을 검증한 출력이다. 같은 변조를 다시 만드는 코드가 `tamper_check.py` 이고 그 출력은 `logs/tamper-check-1201-1851.txt` 다.
