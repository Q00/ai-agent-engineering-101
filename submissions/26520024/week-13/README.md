# Week 13: 거래를 끝까지 닫는다

학번 26520024. Round 4 가게 에이전트 "정직한 Daintlab마트"의 미니앱에서 한 협상 하나를 계약, 결제, 정산,
기록까지 이어 붙이고, 그 거래에 환불을 적용했다.

## 제출물

| 과제 요구 | 파일 |
|---|---|
| 제출물 1: 엔드투엔드 거래 기록 | `logs/trade-c-906a9a598012c44a-20261201T212345.jsonl`의 1~7줄 |
| 제출물 2: 환불 케이스 | 같은 파일의 8~9줄 (`refund_settlement`, `event: refunded`) |
| 협상 원본 | `logs/miniapp_chat_20261201.json`(미니앱 화면의 대화 그대로), `negotiation.json`(합의문 포함) |
| 실행 코드 | `trade.py`, `contract.py`, `record.py`, `mock_payment.py`(강의 자료 그대로) |
| mandate 설정 | `mandate.json` |
| 계약 스키마 | `CONTRACT_SCHEMA.md` |
| 검증 스크립트 | `verify.py` |
| 과정 기록 | `PROCESS.md` |

## 이 거래

| 항목 | 내용 |
|---|---|
| 협상 | 2026-12-01 21:18~21:22, 미니앱에서 사람이 가게 에이전트와 한 대화 10턴 |
| 합의 | WOW 원터치 플라스틱 휴지통세트 2P, C등급, 818 크레딧. 깎아 달라는 요청은 에이전트가 거절했고 구매자가 그 값을 받아들임 |
| 계약 | `c-906a9a598012c44a` |
| 라우팅 | auto (818 ≤ 자율 한도 20,000, 신뢰 판매자) |
| 정산 | user -818, seller +793, platform +25 (수수료 3%), 합 0 |
| 환불 | user +818, seller -793, platform -25를 추가. 환불 후 세 계정 잔고 모두 0으로 거래 전과 같음 |

## 다시 확인하는 방법

파이썬 표준 라이브러리만 쓴다. 이 폴더에서 실행한다.

```
python verify.py logs/trade-c-906a9a598012c44a-20261201T212345.jsonl   # 기록만 읽어 다시 계산. 모두 맞으면 종료 코드 0
python -m pytest -q tests                    # 라우팅 세 경로, 환불, 변조 검출 등 7개 테스트
```

처음부터 다시 만들려면:

```
python trade.py run --negotiation negotiation.json      # 협상 -> 계약 -> 라우팅 -> 정산 -> 이벤트
python trade.py refund --record logs/<기록 파일>.jsonl   # 같은 파일 끝에 환불을 추가
```

## 기록 파일의 구조

한 줄이 한 사건이고, 줄은 추가만 된다. 각 줄은 앞줄의 해시(`prev`)와 자기 해시(`entry_hash`)를 가진다.

| 순서 | `type` | 내용 | 상태 |
|---|---|---|---|
| 1 | `negotiation` | 미니앱 대화 전체 | negotiated |
| 2 | `agreement` | 합의문: 구매자, 판매자, 품목, 금액, 제안과 수락이 나온 대화 순번 | negotiated |
| 3 | `contract` | `meshkit.transaction-contract/v1` 계약 wrapper | contracted |
| 4 | `routing` | mandate와 판정 결과(auto / confirm / reject), confirm이면 사람의 답 | authorized |
| 5 | `settlement` | 세 계정의 장부 항목, 정산 전후 잔고, 항목 합(0) | settled |
| 6 | `event` | `meshkit.transaction-event/v1` settled 이벤트: 계약 id, 계약 해시, 플랫폼 인증 태그 | settled |
| 7 | `run` | 실행에 걸린 시간 | settled |
| 8 | `refund_settlement` | 반대 항목 3개, 환불 후 잔고, 항목 합(0), 한 줄 검산 | refunded |
| 9 | `event` | refunded 이벤트: 같은 계약 id와 해시 | refunded |

## `verify.py`가 확인하는 것

1. 줄 번호, `prev`, `entry_hash`가 끊기지 않고, 상태가 정해진 순서로만 바뀌었는가.
2. 합의한 금액과 품목이 실제 대화에 나왔고, 마지막 수락이 구매자의 말인가.
3. 계약의 스키마, 해시, 양쪽 인증 태그, 협상 해시, 금액이 맞는가.
4. `route_payment`를 다시 돌린 결과가 기록된 판정과 같은가.
5. 장부 항목이 `user -금액`, `seller 금액-수수료`, `platform 수수료`이고 합이 0인가.
6. 정산 이벤트가 계약 id와 해시를 가리키고 플랫폼 태그가 맞는가.
7. 환불이 원 항목을 지우지 않고 반대 항목을 추가했는가. 합이 0이고, 모든 잔고가 거래 전 값으로 돌아왔는가.

## 범위

- 결제는 강의의 모의 결제 레이어로만 한다. 실제 돈은 움직이지 않고, 이 폴더의 코드는 Round 4 시장이나
  실행 중인 가게에 접속하지 않는다.
- 계약은 만든 뒤 고치지 않는다. 결제 레이어는 계약을 읽기만 하고 이벤트를 추가한다
  (`tests/test_week13.py::test_the_contract_is_not_changed_by_the_payment_layer`).
- 인증 태그는 HMAC이다. 변조를 드러내지만 누가 승인했는지를 제3자에게 증명하지는 못한다.
