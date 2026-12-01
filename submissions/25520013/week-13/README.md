# Week 13: 결제, 정산, 기록 (25520013)

Round 4에서 실제로 운영한 상점 `lee-sungsoo`가 판매를 완결한 거래 한 건(market 장부 seq 30062)을 협상 → 계약 → 라우팅 → 정산 → 기록의 다섯 단계로 다시 만들고, 그 거래의 모의 환불을 덧붙여 제출한다. 대화, 서명된 결제서(checkout), market 장부 이벤트, testnet 전송 두 건은 실제 기록이다. 계약 wrapper, mandate, 라우팅, 세 계정 장부, 플랫폼 태그, 환불은 이 과제를 위해 만든 모의 레이어이다. 이 작업에서 testnet 전송이나 실제 환불은 하지 않았다.

## 미니앱: Round 4 상점 lee-sungsoo

미니앱은 Round 4 키트의 상점이다. 상점 에이전트, A2A 엔드포인트, 키트의 `app/`(miniapp.js, `--app 8800`)이 한 프로세스에서 돈다. 운영 위치는 labpc WSL의 `~/r4-v1/agent`이고, market에 등록된 주소는 `https://desktop-6busn3f.tail648d9f.ts.net:8443`, 상점 지갑 주소는 `0x3B9Ef39EdE16a79FE4dec3F9a476332Ab20a9047`(장부 join 이벤트 seq 1190)이다.

## 고른 거래

| 항목 | 값 |
|---|---|
| market 장부 | order seq 30061(`o-f59e2de8f3dc`), settle seq 30062 |
| 구매자 | `유효숙-6df5` (마을 페르소나 이름이라 그대로 적었다) |
| 상품 | `G08f8a849` 독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종, A등급, 단위 `u-2f7ba8b37a80` |
| 금액 | 14,910 credits, 보증 24시간 |
| 결제서 | `checkout-u-2f7ba8b37a80-1795884620`, 서명 시각 2026-11-29 01:50:20 KST |
| 상점 수령 전송 | `0x28456f6ae15d10cca138dcea600f8c41b02a0b32a0db9efb83f4e24a3079b448`, 14,551 credits, block 0x175bd19, status 0x1 |
| 수수료 전송 | `0xb25346663c3aaef770e0fcf4d79feeaf937b64cb3f89eb3c761b41555e204506`, 298 credits(market 주소), block 0x175bd1c, status 0x1 |

고른 이유는 다음과 같다. 상점 로그(`react.jsonl`)에 남은 checkout JWT는 6개였고, 그중 market 장부에서 settle까지 간 것은 이 한 건뿐이었다. 이 거래는 고객이 가격을 묻고 상점이 가격과 결제서로 답한 뒤 고객이 그 결제서를 바꾸지 않고 결제한 흐름이어서, 가격 문의를 거친 거래라는 조건에도 맞는다. 흥정(역제안)은 없었다.

## 데이터를 가져온 방법

`pull_source.py`가 한 번 실행되어 `source/`에 스냅숏을 남겼다. labpc에는 읽기만 했고 아무것도 바꾸지 않았다.

1. `ssh labpc`로 `talk.jsonl`에서 이 거래의 대화 한 줄(ts 1795884621.1)과 `react.jsonl` 353번째 줄(shop_desk 호출과 그 결과의 `checkout_jwt`)을 읽었다.
2. `https://market.ourolabs.ai/api/ledger`에서 join(1190), order(30061), settle(30062) 이벤트를, `/api/chain`에서 market 주소와 수수료 상수를 받았다.
3. `https://rpc-testnet.maroo.io`에서 두 전송의 `eth_getTransactionByHash`와 `eth_getTransactionReceipt`를 받았다.

지갑 키, `secrets/`, `.kit/`, `meshkit.json`은 복사하지 않았다. `source/`에는 공개 지갑 주소만 있다.

| 파일 | 내용 |
|---|---|
| `source/talk_turn.json` | 고객 문의와 상점 답변 한 턴 |
| `source/react_shop_desk.json` | 상점 에이전트의 shop_desk 호출 한 줄(결과에 결제서 JWT) |
| `source/checkout.jwt` | 상점이 서명한 결제서 |
| `source/ledger_events.json` | market 장부 join, order, settle 이벤트 |
| `source/chain_info.json` | market 주소, `credit_wei`, `market_fee_bps` 100, `network_fee_credits` 420 |
| `source/chain_txs.json` | 두 전송의 tx와 receipt |

## 실행

```bash
cd submissions/25520013/week-13
uv run python run.py              # source/에서 logs/e2e.jsonl, logs/refund.jsonl 생성
uv run python verify.py           # 로그와 source/만으로 재생·검증, 통과 시 exit 0
uv run python verify.py --online  # 위에 더해 market 장부와 RPC를 다시 받아 스냅숏과 대조
uv run python tamper_demo.py      # 변조한 사본 네 개를 verify.py가 거절하는지 확인
```

`run.py`는 난수와 LLM을 쓰지 않으므로 같은 `source/`에서 언제나 같은 로그를 만든다. 새 worktree에서 다시 실행해 커밋된 로그와 바이트 단위로 같음을 확인했다.

## 다섯 단계와 실제·모의 구분

| 단계 | 내용 | 실제 / 모의 |
|---|---|---|
| (1) 협상 합의 | 고객 문의, 상점 답변(가격 14,910과 결제서), 결제서 JWT와 그 payload, 서명 검사 결과 | 실제 |
| (2) 계약 | 결제서의 조건을 바꾸지 않고 `meshkit.transaction-contract/v1` wrapper로 봉인, 구매자·판매자 HMAC 태그 | 모의(조건은 실제) |
| (3) 라우팅 | mock mandate로 판정. 14,910 ≤ 자율 한도 20,000이고 신뢰 판매자이므로 auto | 모의 |
| (4) 정산 | 세 계정 장부에 Round 4 수수료 규칙대로 기록, 합 0 | 모의(금액은 실제 전송과 같음) |
| (5) 이벤트 | `meshkit.transaction-event/v1`, 계약 ID·해시, 플랫폼 태그, 실제 장부 seq와 tx 해시 | 이벤트는 모의, 증거는 실제 |
| 환불 | append-only 반대 항목, 합 0, 한 줄 검산 | 모의 |

### (1) 서명 검사

결제서 JWT의 header는 `{"alg":"EIP191","typ":"JWT"}`이다. `header.payload` 문자열에 대한 EIP-191 personal_sign 서명에서 서명자 주소를 복원하면 `0x3B9Ef39EdE16a79FE4dec3F9a476332Ab20a9047`이 나오고, 이는 market 장부 join 이벤트에 적힌 lee-sungsoo의 지갑 주소와 같다. 결과는 valid이다. settle 이벤트의 `checkout_hash`는 `base64url(sha256(JWT))`와 같고, 두 전송의 data는 `0x` + `sha256(JWT)`이다. 따라서 대화에서 건넨 결제서, 장부의 정산, 체인의 전송이 같은 문서를 가리킨다.

### (3) mandate와 인간 확인

고객의 실제 Round 4 예산은 장부에 해시(`order.budget_commitment`)로만 남아 있어 한도를 알 수 없다. 그래서 `mandate.json`은 이 제출을 위해 쓴 모의 위임이다.

| 항목 | 값 |
|---|---|
| 허용 대상, 신뢰 판매자 | `lee-sungsoo` |
| 자율 한도 `auto_limit` | 20,000 credits |
| 1회 상한 `per_tx_max` | 100,000 credits |
| 세션 총한도 | 200,000 credits |
| 유효 기간 | 2026-11-24 19:00 ~ 2026-12-07 23:59 KST, `revoked: false` |

라우팅은 market의 order 시각(2026-11-29 01:50 KST)에 평가한다. 철회, 기간 밖, 금지 판매자, 허용 대상 밖, 1회 상한 초과, 세션 총한도 초과 중 하나라도 있으면 reject, 자율 한도 이하이고 신뢰 판매자이면 auto, 나머지는 confirm이다. 이 거래는 auto이므로 인간 확인 레코드가 없다. `--yes`는 쓰지 않았다. confirm이 나오면 `run.py`가 콘솔에서 묻고, `--yes`로 답한 경우에는 `channel`에 "--yes flag (not a person)"이라고 남긴다. 검증기는 같은 계약의 금액만 자율 한도 + 1로 바꾸면 confirm이 나오는지도 확인한다.

### (4) 수수료 규칙과 세 계정

ROUND4.md의 규칙은 m = floor(P × 100 / 10000), shop_fee = buyer_fee = m + 210, market_fee = 2m이다. P = 14,910이면 m = 149, shop_fee = buyer_fee = 359, market_fee = 298이고, settle 이벤트의 값과 같다.

| id | kind | 계정 | delta | 근거 |
|---|---|---|---|---|
| 1 | payment | 유효숙-6df5 | −14,849 | 두 전송의 합 |
| 2 | payment | lee-sungsoo | +14,551 | P − shop_fee, 상점 수령 전송 |
| 3 | payment | market.ourolabs.ai | +298 | 2m, 수수료 전송 |

세 항목의 합은 0이다. 구매자의 총 부담은 P + buyer_fee = 15,269이고, 그중 세 계정 밖으로 나간 420은 구매자가 네트워크에 낸 gas(표준값 `network_fee_credits`)이다. 이는 market에 가지 않으므로 장부 항목으로 넣지 않고 레코드에 따로 적었다.

### (5) 정산 이벤트

```json
{"amount": 14910, "contract_hash": "bcb853a588e4d17b96847c073ff479f41d503b94bc355b1e0b4612c416629e12",
 "contract_id": "ctr-041c3c3322636e63", "event": "settled", "fee": 298,
 "external_evidence": {"ledger_seq": 30062, "ledger_event_hash": "58b0eef68ddc818f06ff3deb2c1aa8c0e83fa94683e3ddc1a4a55e5f97c43bed",
   "order_seq": 30061, "checkout_hash": "ilmfR9NLrwE03nkJ_gCuVTjgvcdBhG7V137uYZ2pwpU",
   "tx_hash": "0x28456f6ae15d10cca138dcea600f8c41b02a0b32a0db9efb83f4e24a3079b448",
   "fee_tx_hash": "0xb25346663c3aaef770e0fcf4d79feeaf937b64cb3f89eb3c761b41555e204506", "...": "..."},
 "ledger_entry_ids": [1, 2, 3], "mock": false, "occurred_at": "2026-11-29T01:51:05.120000+09:00",
 "platform_auth_tag": "68e1e30755988206259a2214c4df1b3d5411f0f55a09bf9a22ddebd1b1f7c13a",
 "schema": "meshkit.transaction-event/v1", "state_from": "pending", "state_to": "settled"}
```

## 제출물 1: 엔드투엔드 기록 (`logs/e2e.jsonl`)

한 줄이 한 레코드이고, `record_hash = sha256(canonical({seq, step, kind, payload, prev_hash}))`이다. 첫 레코드의 `prev_hash`는 0 64개이다. 첫 레코드(`run-meta`)에는 `source/` 파일 여섯 개, mandate, 두 스키마, 데모 키 파일의 해시와 실제·모의 구분이 들어 있다.

| seq | step | kind | 내용 |
|---|---|---|---|
| 1 | 0 | run-meta | 입력 파일 해시, 난수 없음, LLM 호출 0회 |
| 2 | T1.1 | negotiation-agreement | 대화, 결제서, 서명 검사 valid, 14,910 합의 |
| 3–4 | T1.2 | transaction-contract, state | `ctr-041c3c3322636e63`, 상태 created |
| 5–6 | T1.3 | routing, state | auto, 상태 pending |
| 7 | T1.4 | ledger | −14,849 / +14,551 / +298, 합 0, gas 메모 |
| 8 | T1.5 | transaction-event | settled, 계약 ID·해시, 플랫폼 태그, 장부 seq와 tx 해시 |
| 9 | end | summary | 상태 settled, 장부 합 0 |

## 제출물 2: 모의 환불 (`logs/refund.jsonl`)

실제 환불 요청이나 송금은 없었다. 정산 1시간 뒤(보증 24시간 안)에 고객이 환불을 요청했다고 가정했고, 요청과 이벤트에 `mock: true`를 적었다. 환불 로그의 첫 레코드는 e2e 로그의 마지막 해시를 이어받아 두 파일이 하나의 사슬이 된다.

| seq | step | kind | 내용 |
|---|---|---|---|
| 10 | R1 | refund-request | 계약 ID·해시, 정산 이벤트 해시, 사유, 보증 기간 안인지, 원 거래 전 잔고 |
| 11 | R2 | ledger | 항목 3개 → 6개. 원 항목 1~3을 그대로 두고 반대 항목 4~6을 같은 txn ID로 추가 |
| 12 | R3 | transaction-event | refunded, `refund_of` = 정산 이벤트 해시, 상태 settled → refunded |
| 13 | R4 | balance-check | 한 줄 검산 |
| 14 | R5 | second-refund-attempt | 같은 계약의 두 번째 환불을 상태 기계가 거절 |

환불 항목(+14,849 / −14,551 / −298)의 합은 0이고, 환불 뒤 장부 전체 합도 0이다.

```text
CHECK seller 0 == 0 and user 0 == 0 (after refund == before original trade) -> OK
```

## 검증 결과

`verify.py`는 `miniapp/`과 `run.py`를 import하지 않고, `logs/`, `source/`, `mandate.json`, `schemas/`, `config/demo_keys.json`만 읽는다. 검사는 두 묶음이다.

- 원천 검사: market 장부 이벤트 해시 재계산과 order → settle 연결, EIP-191 서명자 = 상점 주소, `checkout_hash`, 결제서와 settle의 SKU·단위·가격·등급·보증 일치, 수수료 규칙, 두 전송의 성공·수신 주소·금액·data, 대화의 구매자·가격·시각, react 로그의 JWT 일치
- 기록 검사: 해시 사슬, 입력 파일 해시, 합의문 해시, 계약 스키마·해시·태그, 계약의 금액과 SKU가 서명된 결제서 및 장부 settle 이벤트와 같은지, 라우팅 재계산, 장부 항목이 수수료 규칙과 실제 전송 금액과 같은지, 합 0과 append-only, 이벤트의 참조와 외부 증거, 상태 전이, 환불 전체

결과는 72/72 통과이다(`logs/verify-output.txt`). `--online`으로 market 장부 세 이벤트와 두 전송을 다시 받아 대조하면 77/77이다.

`tamper_demo.py`는 `logs/`와 `source/`의 사본을 임시 폴더에서 변조하고 `verify.py`를 돌린다(`logs/tamper-output.txt`). 원본은 exit 0이고, 네 변조는 모두 exit 1이다.

| 변조 | 결과 | 걸린 검사 |
|---|---|---|
| 상점 장부 항목 +1,000, 해시는 그대로 | 67/73 | 해시 사슬, 수수료 규칙, 실제 전송 금액, 합 0 |
| 환불을 원 결제 항목 삭제로 처리하고 사슬 재계산 | 67/72 | append-only, 반대 항목, 계약별 합 0, 한 줄 검산 |
| 계약 금액 −10,000, 계약 해시·HMAC 태그·사슬 모두 재계산 | 67/72 | 계약과 결제서 일치, 계약과 settle 일치, 이벤트·환불 참조 |
| `source/checkout.jwt`의 가격을 −10,000으로 고침(서명은 그대로) | 58/72 | EIP-191 서명자 불일치, `checkout_hash`, 전송 data, 입력 파일 해시 등 |

세 번째 경우는 공개된 데모 키로 태그까지 다시 만든 위조이다. 그래도 계약의 금액이 서명된 결제서와 market 장부의 금액과 달라 거절된다.

## 확인된 불일치

`react.jsonl` 353번째 줄의 shop_desk 호출 인자는 `claimed_from: 강종민-504f`이고 질문 문장도 다르다(강아지 사료 등). 그런데 그 호출 결과에 담긴 결제서 JWT는 이 거래의 것이고, `talk.jsonl`의 같은 시각 턴과 market 장부의 order·settle은 모두 구매자를 `유효숙-6df5`로 적는다. 원인은 확인하지 못했다. 이 제출은 장부와 talk.jsonl을 따랐고, 검증기는 이 불일치를 NOTE로 출력한다.

## 한계

- 계약 wrapper의 HMAC 태그와 플랫폼 태그는 공개 데모 키로 만든다. 부인 방지는 상점의 EIP-191 결제서 서명과 testnet 전송이 맡고, 데모 태그는 기록 내부의 무결성 확인용이다.
- mandate는 모의이다. 실제 고객 에이전트의 한도는 해시로만 공개되어 있어 대조할 수 없다.
- 세 계정 장부와 환불은 모의이다. 실제 market에는 환불 기록이 없다.
- 이벤트의 `occurred_at`은 market settle 시각을 따랐고, 환불 시각은 그로부터 1시간 뒤로 정한 가정값이다.

## Recorder

`recorder.jsonl`에 LLM 도구(Claude Code, Opus 5.5, Orca 작업자)에 시킨 일을 적었다. 1~15번은 처음 제출한 대체 미니앱 버전이고, 16번부터는 실제 거래로 다시 만든 작업이다. 전체 24건 중 채택 15건, 폐기 9건이다(폐기율 0.375). 재작업에서 폐기한 것은 react.jsonl만으로 구매자를 정하는 안, 대체 미니앱을 유지하는 안, market 장부 해시를 ASCII 이스케이프로 재계산한 검증기 1차안이다. 인간 개입은 과제 지시와 "실제 Round 4 상점 거래로 다시 만들라"는 결정(성수님)뿐이다. 코드 작성과 실행은 작업 에이전트가 했다.
