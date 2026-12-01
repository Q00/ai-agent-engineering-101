# Week 13 — 결제·정산·기록: 거래 하나를 끝까지, 그리고 환불 하나

13주차 HW. 판매자 에이전트는 내 Round 4 가게(yeonsong2)의 실제 재고(2026-11-29의 우유 24팩·양털토퍼·LG 모니터, 정가와 원가 그대로)이고,
유저 에이전트가 흥정해 계약을 봉인하고, 강의 페이지의 모의 결제 레이어(`mock_payment.py`, 코드 그대로)로 라우팅→정산→이벤트까지 간다.
모든 단계는 **덧붙이기만 하는 해시 체인 기록** `logs/trade-record.jsonl`에 한 줄씩 남고, 제3자는 `verify.py`로 그 파일만 읽어 재생·검사한다.

| 과제 항목 | 어디에 |
|---|---|
| 제출물 1 — 끝까지 간 거래 | 계약 `ctr-20261129T152902Z-c43dd5` (우유 24팩 ×2, 39,456 크레딧), 기록 1~9번 줄. 화면: `logs/run-01-trade-auto.txt` |
| 제출물 2 — 환불 | 계약 `ctr-20261129T152902Z-797bd0` (토퍼 1개), 기록 29~41번 줄(정산 29~37, 환불 38~41). 화면: `logs/run-05-trade-auto.txt`, `logs/run-06-refund.txt` |
| 한도 초과 → 사람 확인 | 모니터 254,803 > auto_limit 50,000: 11~16번 줄(사람이 n → canceled), 18~26번 줄(y → settled). `logs/run-02-*`, `run-03-*` |
| 결렬(폐기 시도) | 27~28번 줄: 예산 10,000이 판매자 하한 아래라 no_deal. `logs/run-04-no-deal.txt` |
| 환불 재시도 거부 | 42번 줄. `logs/run-07-refund-again-refused.txt` |
| 제3자 재생 | `python verify.py --head 295baa263a1e20e5d7bccafae8db6daa97042b4276a1f350db6d05161b64b3c3` → `logs/verify.txt` ("OK: every check passed") |
| 코드·mandate·스키마 | `contract.py` `trade.py` `verify.py` `mock_payment.py` `mandate.json`, 시험 `test_week13.py`(8개, `logs/tests.txt`) |

## 다시 돌려 보기 (Python 3.10+, 표준 라이브러리만, 이 폴더에서)

```bash
python verify.py --head 295baa263a1e20e5d7bccafae8db6daa97042b4276a1f350db6d05161b64b3c3     # 제출한 기록 재생·검사, 통과하면 종료 코드 0
python -m unittest -v test_week13
python trade.py trade --qty 2 --budget 22000          # 기록 끝에 거래 1건을 덧붙인다
python trade.py trade --sku G58b20aad --budget 290000 # 한도 초과 → y/n을 묻는다 (--yes/--no로 대신 답할 수 있다)
python trade.py refund --contract <id>
python trade.py status                                # 잔고, 상태, Recorder 숫자(반복 시간·폐기율·인간 개입)
```
제출한 기록을 건드리지 않으려면 `--record /tmp/x.jsonl`을 준다. `trade.py`는 줄을 덧붙일 뿐 지우거나 고치지 않는다.

## 제출물 1: 다섯 걸음이 기록에 있는 순서

| 순서 | 과제 항목 | 줄 | 내용 |
|---|---|---|---|
| (1) | 협상 합의문 | 1 `negotiation` | 판매자 정가 23,230에서 4 %씩 양보(하한 = 원가 ÷ 0.97, 수수료를 내고도 원가 이상), 유저 70 %에서 6 %씩 올림. 합의 19,728 ×2 = 39,456. 제안 전부와 합의문, 그 해시 |
| (2) | 계약 wrapper | 2 `contract` | `meshkit.transaction-contract/v1`: `body`(contract_id, parties, offer, negotiation_hash), `hash` = sha256(canonical body), `auth_tags`(판매자·유저 HMAC). body는 이후 어느 줄도 고치지 않는다 |
| | 상태 | 3 | 없음 → created |
| (3) | 라우팅 판정 | 4 `routing` | `auto`: 39,456 ≤ 50,000이고 yeonsong2가 trusted. 판정에 쓴 mandate를 같이 적음 |
| | 상태 | 5 | created → paid |
| (4) | 장부 항목과 잔고 합 | 6 `ledger` | user −39,456 / seller +38,272 / platform +1,184(3 %), 합 0. 세 계정 잔고도 적음 |
| (5) | 정산 이벤트 | 7 `event` | `meshkit.transaction-event/v1` `settled`: contract_id, contract_hash, amount, fee, `platform_auth_tag`(HMAC) |
| | 상태 | 8 | paid → settled |
| | Recorder | 9 `attempt` | outcome settled, 걸린 시간 |

## 제출물 2: 환불은 지우지 않고 덧붙인다

계약 797bd0(토퍼 22,048 크레딧)의 정산 줄(34: user −22,048 / seller +21,387 / platform +661)은 그대로 두고, 38번 줄에 **반대 항목**
(user +22,048 / seller −21,387 / platform −661, 합 0)을 덧붙였다. 39번 줄은 `refunded` 이벤트(같은 contract_id·hash, 플랫폼 태그), 40번 줄은 상태 settled → refunded.
검산 한 줄(`logs/run-06-refund.txt`):
```
[check] user -318636 -> -294259 (before trade -294259), seller 309077 -> 285431 (before trade 285431), sum of all entries 0, match=True
```
환불 뒤 유저·판매자 잔고가 이 거래 전과 같고, 전체 항목의 합은 여전히 0이다. 같은 계약을 다시 환불하면 거부된다(42번 줄).

## verify.py가 검사하는 것 (trade.py를 import하지 않는다)

체인(줄마다 prev·hash, `--head`로 잘림 감지) · 계약 hash와 두 당사자 태그 · 계약이 인용한 협상이 기록에 있는지 · total = 단가×수량 ·
라우팅을 `mandate.json`으로 다시 판정 · 상태 전이가 허용된 화살표만 따르는지 · 장부 줄마다 합 0, 재생 잔고 = 기록 잔고, 정산 금액 = 계약 total과 3 % 수수료 ·
이벤트의 플랫폼 태그와 계약 참조 · 환불은 정산의 정확한 반대 항목 + refunded 상태 · 전체 합 0. 변조한 기록은 시험(`test_tampered_record_fails_verify`)에서 실패한다.

## 정직하게 적는 한계

- 당사자 태그는 HMAC(공유 키)이라 무결성과 "키 보유자가 만들었다"까지만 보이고 부인 방지는 아니다 — 강의의 플랫폼 태그와 같은 수준. 실제 지갑 서명(EIP-191)은 Round 4 키트가 한다.
- 모의 원장은 메모리에만 있어 매 실행마다 기록의 ledger 줄을 재생해 만든다. 그래서 잔고는 항상 "항목의 합"이다.
- 흥정은 규칙(모델 없음)이라 재현된다. LLM은 쓰지 않았고, 기록에 모델 호출은 없다.
