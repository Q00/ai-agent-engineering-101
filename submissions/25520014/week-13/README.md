# week-13 — 결제, 정산, 기록 (25520014)

유저 에이전트(`user.25520014`)가 가게(`shop.inextro`)와 흥정해 햅쌀 10kg을 36,800 credits에 사고,
`meshkit.transaction-contract/v1` 계약 → 라우팅 `auto` → 정산 → `meshkit.transaction-event/v1` 이벤트까지 간 뒤,
같은 거래를 환불했다. 결제는 강의의 `mock_payment.py`를 **고치지 않고** 그대로 쓴 모의 원장이다 (실제 송금 없음).

- 레포에 meshkit 패키지가 없어 계약 필드는 강의 mock이 읽는 필드(`body.schema`, `contract_id`, `offer.total`,
  `parties.seller`, wrapper `body`·`hash`·`auth_tags`)에 맞춰 `contract_schema.json`으로 적었다.
- 흥정은 규칙 기반이다. LLM 흥정을 버린 이유와 버린 시도는 `RECORDER.md`.

## 다시 돌리기

표준 라이브러리만 쓴다 (Python 3.13, 레포 공용 `.venv`나 uv 파이썬 아무것).

```bash
cd submissions/25520014/week-13
python run_trade.py demo --dir /tmp/w13-rerun      # 거래 4건 + 환불 + 재환불 거부 + verify를 새 기록에
python verify.py logs/trade-record.jsonl --head 13ccf5f6e2f0053765b39be8b39dbfabbb65cc37b4982ec6a412355376c7023a
python tamper_test.py logs/trade-record.jsonl      # 변조 3가지를 verify가 모두 거부하는지
```

`demo`는 새 폴더에 `trade-record.jsonl`, `run.txt`, `verify.txt`를 쓴다 (계약 ID와 시각만 바뀐다).
한 단계씩: `python run_trade.py trade --scenario rice`, `... trade --scenario cooker` (y/n을 묻는다),
`... refund --contract-id <id>`, `... status`.

## 제출물 1 — 거래 한 건 (`logs/trade-record.jsonl` 9~16줄, 화면은 `logs/run.txt`)

| 순서 | 줄 | 내용 |
|---|---|---|
| (1) 협상 합의문 | 9 | 라운드 3에서 판매자가 유저 제안 36,800 수락, `agreement_hash` |
| (2) 계약 wrapper | 10~11 | `ctr-20261130T175841-rice-559e`, hash `4863ac74…99d3ee`, buyer·seller HMAC 태그, 상태 created |
| (3) 라우팅 | 12~13 | `auto`: 36,800 ≤ auto_limit 50,000, 신뢰 판매자. 적용한 mandate 전문과 hash 포함 |
| (4) 장부 | 14 | user −36,800 / seller +35,696 / platform +1,104 (수수료 3%), 세 계정 잔고 −45,400 / 44,038 / 1,362, 합 0 |
| (5) 이벤트 | 15~16 | `settled`, contract_id·contract_hash, platform_auth_tag `46736a0e…17f954`, 상태 settled |

같은 기록에 라우팅의 나머지 두 갈래도 있다: `cooker` 168,000 > 한도 → `confirm` → n → cancelled (17~22줄),
`shop.flagged-scam` → `reject` → cancelled (23~27줄). 1~8줄의 계란 거래는 환불 검산이 0→0이 되지 않도록 먼저
정산해 둔 거래다. 한도 초과에 y로 답해 정산까지 간 경우는 `logs/confirm-y/`.

## 제출물 2 — 환불 (28~32줄)

- 28: 같은 txn_id로 반대 항목 user +36,800 / seller −35,696 / platform −1,104를 **덧붙임**. 14줄의 원 정산 항목은 그대로, 이 txn의 항목은 6개.
- 29~30: `refunded` 이벤트 (`refund_of` = settled 이벤트의 hash), 상태 settled → refunded.
- 31, 검산 한 줄: `[check] user -8600 before trade -> -8600 after refund, seller 8342 -> 8342, sum of all entries 0, match=True`
- 32: 같은 거래 재환불은 불법 전이(refunded → refunded)로 거부, 장부에 아무것도 안 씀.

## verify.py가 보는 것 (`logs/verify.txt`: 64 PASS, 0 FAIL)

기록 파일과 공개된 코드만으로 다시 계산한다: 줄 해시 체인과 head, 흥정 rounds 재생, 계약 hash·당사자 태그,
계약 조건 = 합의문, 기록된 mandate로 라우팅 재판정과 `mandate.json` 일치, confirm이면 사람 답 y가 있어야 paid,
정산·환불 항목이 금액 규칙과 같고 합 0, 기록된 잔고 = 재생한 잔고, 환불 = 정산의 정반대, 이벤트의
계약 ID·hash·금액·수수료·플랫폼 태그, 상태 전이의 합법성, 환불 후 user·seller 잔고 = 거래 전 잔고.
`logs/tamper-test.txt`: 정산 금액을 바꾸면(체인 재계산 포함) 장부 규칙과 head에서, 환불 이벤트 금액을 바꾸면 플랫폼 태그에서 FAIL.

한계: HMAC 키(강의 `PLATFORM_SECRET`, `contract.py`의 당사자 키)는 제3자가 태그를 다시 계산하도록 공개한 데모 키라,
누가 만들었는지까지는 증명하지 못한다(부인 방지 아님). 해시 체인은 파일 통째 재작성을 막지 못해 위의 `--head` 값을 함께 둔다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `mock_payment.py` | 강의 코드 그대로 (라우팅, 원장, 정산 이벤트) |
| `contract.py`, `contract_schema.json` | 계약 body·hash·당사자 태그, 스키마 |
| `mandate.json` | auto_limit 50,000, trusted, blocked, 만료 시각 |
| `negotiate.py` | 규칙 기반 흥정 시나리오 4개 |
| `settlement.py` | mandate 만료 검사 + route_payment, 상태 기계, 환불 |
| `record.py` | append-only 해시 체인 기록, 잔고는 기록에서 계산 |
| `run_trade.py` | 실행 CLI, `demo` |
| `verify.py`, `tamper_test.py` | 제3자 검증, 변조 시험 |
| `logs/attempts/` | 버린 시도 두 번의 출력 |
| `RECORDER.md` | LLM에게 시킨 것, 버린 것, 반복 시간·폐기율·인간 개입 |
