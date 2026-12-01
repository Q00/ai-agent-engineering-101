# Week 13 — 거래 한 건을 협상부터 기록까지 닫고, 환불까지

이 과제는 Round 4에서 우리 가게(아마-ZONE)가 실제로 판 거래 한 건을 강의의 모의 결제 레이어(`mock_payment.py`)에 다시 흘려 보낸 기록이다. 협상 → 계약 → 라우팅 → 정산 → 기록을 한 번에 실행하고, 같은 거래에 환불을 붙였다. 모의 장부만 보면 지어낸 거래와 구별이 안 되기 때문에, 실제 시장 원장과 Maroo 테스트넷에서 이 거래를 확인하는 단계도 따로 두었다.

## 실행과 검증

```bash
python3 run.py --answer n          # 로그를 새로 만든다 (제출 로그는 아래 미니앱 경로로 만든 것)
python3 verify.py                  # 로그만으로 검증, 네트워크 없음
python3 verify.py --online         # 실제 원장과 체인까지
python3 tamper_test.py             # 로그를 고친 사본 세 개가 모두 걸리는지
```

사람 확인(confirm) 단계의 y/n은 세 가지로 넣을 수 있고, 로그의 `human.typed_at`에 어느 쪽이었는지 남는다.

- `python3 run.py`: 콘솔에서 사람이 직접 입력 (`prompt`)
- `W13_MINIAPP_SSH=<ssh 별칭> W13_MINIAPP_DIR=<round-4 경로> python3 run.py --via miniapp`: 우리 가게 미니앱 현황판에 "결제 확인 요청" 카드가 뜨고, 사장인 내가 Y/N 버튼을 누른다 (`miniapp button`, `miniapp_id`). 가게 서버에 ssh로 붙어야 해서 조교는 재현할 수 없다. 서버 값은 환경변수로만 받는다. 값이 없거나 연결이 안 되면 콘솔 입력으로 넘어가고 `miniapp_error`에 이유가 남는다.
- `python3 run.py --answer n`: 답을 미리 주는 자동 재생용 (`--answer flag`)

표준 라이브러리만 쓴다.

## 파일

| 파일 | 내용 |
|---|---|
| `mock_payment.py` | week-13.html의 코드 원문 그대로. verify.py가 sha256으로 원문과 같은지 확인한다 |
| `mandate.json` | 결제 위임: 대상(trusted/blocked), 한도(auto_limit 5,000, 건당 30,000), 기간, 철회 |
| `contract.schema.json` | `meshkit.transaction-contract/v1` 계약 wrapper의 스키마 |
| `run.py` | source의 거래 하나를 다섯 걸음과 환불로 실행하고 로그를 쓴다 |
| `verify.py` | 제3자가 로그만으로 다시 계산하는 검증기 |
| `source/` | 실제 거래 후보 3건(공개 원장 값, 우리 결제서 내용, 대화 요약) |
| `logs/transaction-*.jsonl` | 거래 로그. 한 줄이 한 걸음 |
| `logs/recorder.jsonl` | 시도 기록, LLM에게 시킨 것과 버린 것 |

## 고른 거래: 공만기-1740, 취나물 B, 주문 o-e33a0fcaf8d0

손님이 우리 게시글을 보고 취나물 B등급 2,380원을 말했고("게시하신 … 취나물 B등급 2,3…"), 가게가 2,193원을 제시했다. 손님이 그 값의 결제서를 요청하자 가게가 흥정 할인(기록상 haggle_pct 5.0, 흥정 전 기준가 대비)을 붙인 2,180원 결제서를 냈다. 직전 견적보다 13원 낮다. 손님은 그 결제서로 2026-11-30 11:12:13에 결제했다. 가격이 오가며 내려간 끝에 합의된 거래라 이것을 골랐다.

## 다섯 걸음 (logs/transaction-o-e33a0fcaf8d0.jsonl)

| 줄 | 걸음 | 내용 |
|---|---|---|
| 1 | 협상 `negotiated` | 2,380(손님) → 2,193(가게) → 2,193(손님) → 2,180(가게 합의), 2턴 |
| 2 | 계약 `contracted` | body·hash·auth_tags wrapper. contract_id `ct-o-e33a0fcaf8d0`, hash `87887d51…2e08`, auth_tags.platform은 body의 데모 키 HMAC. 금액은 모두 정수(1과 1.0은 해시가 달라진다) |
| 3 | 라우팅 `routed` | mandate의 기간·건당 상한·철회를 먼저 검사한 뒤 원문 `route_payment` 호출: 2,180 ≤ 5,000이고 신뢰 판매자라 `auto` |
| 4 | 정산 `settled` | user −2,180 / seller +2,115 / platform +65 (수수료 3%), 합 0. 이벤트 `meshkit.transaction-event/v1`에 contract_id, contract_hash, platform_auth_tag |
| 5~7 | 환불 | 아래 |

라우팅의 나머지 두 갈래도 같은 계약을 복사해 한 번씩 돌렸다(8~11줄, `demo: true`, 정산하지 않음). 수량 5개 10,900원은 자동 한도를 넘어서 `confirm`으로 갔다. 내가 미니앱 현황판의 "결제 확인 요청" 카드에서 Y를 눌렀다. 미니앱으로 세 번 실행했다. 08:44 `w13-4576bd5f`(내가 누름, 63.7초), 08:51:55 `w13-7d9f2f5e`(내가 누른 기억이 없어 버림, 누가 답했는지 확인 중), 09:13:18 `w13-b4cc3d19`(내가 누름, 5.5초). 제출 로그는 세 번째 것이고 `answer: y`, `typed_at: miniapp button`, `miniapp_id: w13-b4cc3d19`가 남아 있다. 앞의 두 로그는 git 이력에 그대로 있다. 이 줄은 게이트가 사람 승인을 받는지 보여 주는 데모라서 정산하지는 않았다. 판매자를 `unverified-shop`으로 바꾼 계약은 `reject`.

## 환불

완결된 거래에 반대 항목(user +2,180 / seller −2,115 / platform −65)을 같은 txn id로 추가했다. 원래 항목은 그대로 두었다. `refunded` 이벤트는 정산 이벤트의 태그를 `refund_of`로 가리키고 자기 태그를 따로 가진다. 환불 뒤 합은 0이다. 한 줄 검산 `assert seller_after == seller_before and user_after == user_before and sum == 0`을 실제로 실행했고, 결과(True)가 7줄에 남아 있다.

이 환불은 모의 장부 위의 환불이다. 실제 판매는 환불하지 않았다.

## 검증 가능성

verify.py는 로그, mandate.json, 원문 mock_payment.py만 읽는다. 계약 hash, 모든 HMAC 태그, 라우팅 결정(mandate로 다시 판정), 수수료, 장부 항목과 잔고, 정산 뒤와 환불 뒤의 합 0, 환불이 항목을 지우지 않았는지, 한 줄 검산을 다시 계산한다.

HMAC 키는 강의의 데모 키 `meshkit-demo-key`를 그대로 썼다. 공개된 키라서 누구나 태그를 다시 계산할 수 있고, 그래서 이 태그는 위조 방지가 아니라 "이 실습 플랫폼이 만든 뒤 바뀌지 않았다"는 확인만 한다. 실서비스에서는 이렇게 하면 안 된다.

로그를 일부러 고친 사본 세 개로 검증기를 시험했다(`tamper_test.py`, 원본 로그는 건드리지 않는다). 정산 금액을 2,000으로 바꾸면 태그와 장부 검사가 실패했고, 정산 항목을 지우면 append-only와 검산이 실패했고, 계약 금액을 2,100으로 바꾸면 계약 hash부터 실패했다.

`--online`은 실제 거래를 확인한다.

- 시장 원장 https://market.ourolabs.ai/api/ledger 의 seq 41447 settle 줄: 주문 번호, 금액 2,180, checkout hash가 계약의 source와 같다.
- Maroo 테스트넷 tx `0x25ce2312…5a59f`: status 0x1, block 24609854, 받는 주소가 /api/shops에 공개된 아마-ZONE 지갑이다. https://explorer-testnet.maroo.io/tx/0x25ce23128109f5d3d141239b6519ce5cbc480d59c341e3201f7a4ac255c5a59f
- 체인에 찍힌 금액은 1,949크레딧이다. 2,180에서 가게가 내는 수수료(시장 1% = 21, 네트워크 420의 절반 = 210)를 뺀 값과 같다. 1크레딧 = 10¹⁵ wei. 처음에는 금액이 그대로 찍힐 줄 알았는데, 모니터 세션이 김순임 건으로 대조해 이 차이를 찾아 주었다.

원장이나 체인이 응답하지 않으면 통과로 치지 않고 `BlockedByExternalChain`으로 실패 처리한다.

## 실제 환불 한 건 (보충)

Round 4에서 사람 승인이 필요한 환불 송금(라우팅으로 보면 confirm 갈래)이 실제로 한 번 있었다. 11-30 00:24에 우리 가게가 같은 쌀 하나를 손님 세 명에게 동시에 견적하는 버그가 있었고, 두 명이 4,305크레딧씩 보냈는데 시장이 재고 없음(unit_in_stock)으로 판매를 거절했다. 가게 에이전트(지점장)는 이 송금을 스스로 돌려주지 않고 미니앱으로 사장(나)에게 승인을 요청했다. 나는 미니앱에서 승인했지만 승인 번호(#1)와 원래 요청이 짝지어지지 않아 에이전트가 한 번 되물었고, 그 뒤 `unsettledrefund`(approved=true)로 08:30:36과 08:31:54에 환불 송금했다.

- https://explorer-testnet.maroo.io/tx/0xc7a9c2ac5fdb5a349832227b26c86800d6a0d3ad39776840f58e38b1022fbdb2
- https://explorer-testnet.maroo.io/tx/0xa9acc244d274036917113d529fc5c47136035d19c1762c4a440361b25ee6155e

라우팅으로 보면 confirm 갈래가 실제로 일어난 경우다. 다만 정산이 끝난 거래의 반대 항목이 아니라 정산되지 않은 송금을 돌려준 것이라, 과제의 환불 사례로는 쓰지 않았다.

## Recorder

| | |
|---|---|
| 시도 | run 10회(recorder.jsonl의 attempt). 채택 1(마지막, 09:13 미니앱 Y), 폐기 9 → 폐기율 9/10. 폐기한 9회: 공만기 1회차(협상 가격 섞임), 공만기 2·3회차(계약에 auth_tags가 없던 판, 그다음 콘솔 답 판으로 대체), 미니앱 08:44(다시 실행해 대체), 미니앱 08:51(내가 누르지 않은 답), 다른 후보 김순임·윤민수 각 2회 |
| 폐기한 것 | 1회차: 같은 메시지에서 손님이 말한 쌀 가격 12,860이 취나물 협상에 섞임. 윤민수 건: "흥정 3% 적용"이라고 답했는데 가격은 4,851 그대로였던 가게 버그 거래. 김순임 건: 대화가 한 번뿐이라 협상이 약함. 두 후보도 끝까지 돌아가는 것은 확인했다 |
| 반복 시간 | 커밋 기준 08:03 원문 복사 → 08:19 mandate·스키마 → 08:28 run.py 1·2회차 → 08:31 verify.py. 실행 한 번은 0.002초 |
| 인간 개입 | confirm 데모의 답. 제출 로그는 내가 미니앱 Y/N 카드로 누른 답이다(`run.py --via miniapp`, typed_at `miniapp button`). 거래 후보는 점검 세션이 추천(윤민수 → 공만기로 정정). 제출(push)은 내가 직접 정하기로 하고 그전까지 로컬 커밋만 함. push 전에 커밋 작성자 이메일만 imajason@gmail.com으로 정정함(내 결정, 커밋 수·메시지·내용·작성 시각은 그대로, 바꾸기 전 상태는 로컬 브랜치 w13-before-email) |
| LLM에게 시킨 것 | run.py, verify.py를 강의 LAB 단계와 다른 세션의 피드백으로 작성. 실제 거래 추출은 Round 4 운영 세션이 `deal_trace.py`로 함 |

## 다섯 걸음은 어느 주차에서 왔나

발견은 Round 4 시장의 게시판(손님이 2,380원을 본 곳), 협상은 11주차, 계약 형식은 7주차, 결제·정산·기록은 이번 13주차다.
