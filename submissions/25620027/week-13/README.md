# 13주차 과제 — 결제·정산·기록 (SUNGJINHO, 25620027)

Round 4 실제 시장에서 우리 가게가 손님과 끝낸 거래 1건을 근거로, 팀 미니앱의 `make_contract` 도구가 정본 계약을 만들고, 그 계약을 그대로 모의 결제 레이어에 넣어 라우팅→세 계정 정산→HMAC 이벤트까지 완결한 뒤 같은 거래를 전액 환불한 기록입니다. 결제·정산·환불은 강의의 모의 원장으로만 했고, 테스트넷 송금은 하지 않았습니다.

## 실행 (폴더 안에서 한 줄)

```bash
python3 verify.py
```

- 필요 환경: Python 3.9 이상, Node.js 18 이상. 둘 다 표준 라이브러리만 씁니다(설치할 것 없음).
- 하는 일: ⓪ 운영 미니앱 실제 호출 기록의 반환 계약 = 제출 계약인지 대조. ① 제출 로그 `logs/*.jsonl`을 읽기 전용으로 열어 계약 파일·협상 기록 해시, 계약 해시·당사자 auth_tag(JS 결과를 Python으로 재계산), 라우팅, 장부 합계, 이벤트 HMAC, 환불 상태, 두 번째 환불 거절을 확인합니다. ② 임시 폴더의 깨끗한 모의 원장에서 거래→환불을 다시 실행해 제출 로그와 **바이트 단위로 같은지** 비교하고 같은 검사를 한 번 더 합니다.
- 기대 결과: 모든 줄 `PASS`, 마지막 줄 `RESULT: ALL PASS`, 종료 코드 0. 실제 실행 출력은 `replay-output.txt`.
- 추가 시험(출력은 `logs/`에 저장): `python3 extra_checks.py confirm-no` · `confirm-yes` · `tamper`. 한도를 넘는 **시험용 계약**(12,000 credits, 실제 거래 아님)에서 사람 확인 n → 정산 없이 중단(`logs/confirm-no.txt`), y → 정산·합 0(`logs/confirm-yes.txt`). 제출 로그 사본의 수수료를 86→85로 바꾸면 FAIL 4건으로 검출(`logs/tamper.txt`). 첫 변조 시험에서는 verify가 예외로 중단돼(`logs/tamper-1-verify-crash.txt`) 고친 뒤 다시 돌렸습니다.
- 계약만 다시 만들기: `node app/make_contract_cli.js negotiation-market.json` (제출된 `contracts/ctr-49ad492cd4a4159c.json`과 같은 내용이 나옵니다).

## 다섯 걸음 (logs/transaction.jsonl)

1. **협상 합의문** — 실제 시장 거래(아래). 손님 문의 → 가게 재고·가격 안내 → 손님 "취나물 B등급 2,860원으로 살게요" → 가게 결제서. 흥정은 없었습니다.
2. **서명 계약** — `meshkit.transaction-contract/v1` wrapper. 계약 ID `ctr-49ad492cd4a4159c`, 해시 `d13a81d38e040b435553e0b4ab1cf071e3b709a24f77d72def90a4e0f03b0ac5`. 로그에 계약 파일 sha256과 "미니앱 출력 ID·해시 = 결제 입력 ID·해시"(둘 다 true)를 남겼습니다.
3. **라우팅** — `route_payment(signed_contract, mandate)` → **auto** (2,860 ≤ auto_limit 10,000, 판매자 trusted, blocked 아님). 같은 계약을 10,001로 바꾼 탐침은 **confirm** → 사람에게 "진행할까요? [y/n]"을 묻고, 재생에서는 고정 응답 n이라 집행하지 않습니다. 실제 실행에서 confirm이면 콘솔 입력을 받아 y일 때만 정산합니다.
4. **정산** — 수수료 round(2,860 × 0.03) = **86**. user −2,860 / seller +2,774 / platform +86, 항목 합 0.
5. **이벤트** — `meshkit.transaction-event/v1` `settled`, 계약 ID·해시·`platform_auth_tag`(HMAC).

| 계정 | 거래 전 | 정산 후 | 환불 후 |
|---|---|---|---|
| user | 20,000 | 17,140 | 20,000 |
| seller | 5,000 | 7,774 | 5,000 |
| platform | −25,000 | −24,914 | −25,000 |
| 합 | 0 | 0 | 0 |

## 환불 (logs/refund.jsonl)

- 원 정산 3행은 그대로 두고 반대 3행(user +2,860 / seller −2,774 / platform −86)을 같은 `txn_id`로 덧붙였습니다. 원장 6행 → 9행, 상태 `settled → refunded`, 환불 이벤트에도 HMAC.
- 검산(로그 `refund.jsonl` step 5 `line`에도 문장으로 기록): 환불 후 user 20,000 = 거래 전 user 20,000, 환불 후 seller 5,000 = 거래 전 seller 5,000.
- 같은 정산 이벤트로 두 번째 환불을 요청하면 `RefundRejected`("이미 환불된 거래다")로 거절되고 원장은 9행 그대로, 세 잔고도 그대로입니다.

## 협상 근거 — 실제 시장 거래

- 2026-11-30 20:41:45~20:42:55 KST, 우리 가게(SUNGJINHO)와 손님 에이전트의 A2A 대화. 20:42:38 결제서 전달, 20:42:55 같은 결제서 해시로 공개 원장 정산(seq 44993, 취나물 B 2,860 credits, 시장 수수료 238).
- `negotiation-market.json`에 비식별로 옮겼습니다: 손님 이름은 `buyer-<sha256 앞 8자>`, 가게 주소·지갑·결제서 원문은 빼고 결제서 해시 앞 12자만 남겼습니다. 대화 원문과 시각은 그대로입니다.
- 운영 R4 기록은 읽기만 했습니다.

## 팀 미니앱과 계약 생성

- `app/index.html`은 팀 미니앱에서 **make_contract 부분만 추린 발췌본**입니다. 운영 중인 미니앱(주인 화면) 전체에는 가격·입고 같은 운영 정책 UI가 있어 Round 4 경쟁 기간에는 공개하지 않고, 15주차 Round 4 최종 제출(`app/`)에 공개합니다. 운영 페이지에 실제로 더한 것은 `contract.js` 로드 1줄과 `miniapp.offer('make_contract', …)` 1줄이며, 발췌본의 그 두 줄은 운영에 올린 것과 글자까지 같습니다. 운영에 올렸던 전체 페이지의 SHA-256: `4778be986bb5a79042a2dd61ff7b48294ca838c6ef0e28351a50da4dba894ad0`. 계약 함수는 `app/contract.js`(브라우저·Node 겸용)에 있고, 미니앱 도구와 `make_contract_cli.js`가 같은 함수를 씁니다. 인자 없이 부르면 같은 폴더의 `negotiation-market.json`(실거래 기록)으로 계약을 만듭니다.
- **운영 미니앱에서 실제 호출:** 이 판을 운영 중인 R4 가게 미니앱에 올린 뒤(재시작 없음), 주인이 미니앱 채팅으로 요청하자 가게 에이전트가 2026-11-30 23:16:32 KST에 `app_make_contract`를 인자 없이 불렀고, 미니앱 페이지가 계약을 만들어 돌려줬습니다. 반환된 계약은 `contracts/ctr-49ad492cd4a4159c.json`과 **완전히 같습니다**(계약 ID·해시·auth_tags). 가게 에이전트 기록 발췌는 `evidence/live-miniapp-call.json`, `verify.py`가 이 둘을 대조합니다.
- **한계:** 계약 생성은 거래가 끝난 뒤 주인 요청으로 한 번 불렀습니다. 손님과 협상하는 도중에 에이전트가 스스로 부르게 하려면 손님 응대 코드를 바꿔야 해서, 경쟁 중인 운영 가게의 안정을 우선했습니다.

## 파일

| 파일 | 역할 |
|---|---|
| `negotiation-market.json` | 실제 시장 협상 기록(비식별) |
| `app/index.html`, `app/contract.js`, `app/make_contract_cli.js` | 팀 미니앱의 `make_contract` 발췌본, 계약 생성 함수, Node 실행기 |
| `contracts/ctr-49ad492cd4a4159c.json` | 미니앱 함수가 만든 정본 계약 |
| `evidence/live-miniapp-call.json` | 운영 미니앱에서 가게 에이전트가 `app_make_contract`를 실제로 부른 기록 발췌(반환 계약 포함) |
| `mock_payment.py` | 강의 모의 결제 레이어(고정 시계 주입·`refund()`·중복 환불 거절만 추가, `# [추가]`·`# [보완]` 표시) |
| `run_transaction.py` | `--contract`·`--negotiation` 입력으로 계약을 바꾸지 않고 읽어 라우팅→정산→이벤트→환불 |
| `verify.py` | 조교용 검증·재생 스크립트 |
| `mandate.json` | 결제 위임(`auto_limit`, `trusted`, `blocked`) |
| `schemas/transaction-contract.v1.schema.json`, `schemas/transaction-event.v1.schema.json` | 계약·이벤트 스키마 |
| `logs/transaction.jsonl` | **제출물 1** — 0 시작 잔고, 1 협상 합의문, 2 서명 계약, 3 라우팅, 4 정산, 5 이벤트 |
| `logs/refund.jsonl` | **제출물 2** — 환불 입력, 원 3행+반대 3행, 상태 전이, 환불 이벤트, 검산, 두 번째 환불 거절 |
| `logs/ledger.jsonl` | append-only 원장 9행 |
| `replay-output.txt` | `verify.py` 실제 실행 출력 |
| `extra_checks.py`, `logs/confirm-no.txt`, `logs/confirm-yes.txt`, `logs/tamper.txt`, `logs/tamper-1-verify-crash.txt` | 사람 확인 n·y와 변조 검출 시험, 그 실행 출력(첫 변조 시험의 실패 출력 포함) |
| `RECORDER.md` | LLM 사용 기록 |
| `history/` | 이전 판 로그 보존(v1 예시 계란 거래, v2 중복 환불 보완, v3 검산 문장·사람 확인 경로 추가 전) |

## 구현 가정 (과제에 명시되지 않아 정한 것)

1. **금액 단위**: credits 정수(1 tOKRW = 1,000 credits). 수수료는 강의 코드대로 `round(amount × 0.03)`. 운영 시장 수수료(238)는 관측치로만 기록했습니다.
2. **합 0인 시작 잔고**: 세 계정만 쓰므로 platform을 모의 화폐 발행 계정으로 두고 `opening` 항목(user +20,000, seller +5,000, platform −25,000)으로 시작합니다. 잔고는 항목 합으로 계산합니다(강의 Ledger).
3. **계약 wrapper**: `{body, hash, auth_tags}`. 해시·서명 대상은 `canonical(body)` = 키 정렬·공백 없는 UTF-8 JSON(Python `json.dumps(sort_keys=True, separators=(",",":"), ensure_ascii=False)`, JS는 키를 재귀 정렬한 `JSON.stringify` — 같은 바이트). `hash = sha256(canonical(body))`, `auth_tags[buyer|seller] = HMAC-SHA256(당사자 모의 키, canonical(body))`, `negotiation_hash = sha256(canonical(협상 메시지 배열))`. HMAC은 인증·무결성 기준선이며 부인 방지 전자서명이 아닙니다.
4. **당사자 이름**: 판매자 `seller-agent-demo`(mandate의 trusted 이름), 구매자는 비식별 가명, 플랫폼 `meshkit-mock-platform`.
5. **이벤트 HMAC**: `platform_auth_tag = HMAC-SHA256(PLATFORM_SECRET, canonical(태그를 뺀 이벤트))`. 키는 강의 데모 값 `meshkit-demo-key`, 당사자 키 `meshkit-demo-buyer-key`·`meshkit-demo-seller-key` — 모두 과제 전용 공개 모의 재료입니다.
6. **재생 가능성**: 정산·환불 시각은 고정 시계(2026-11-30 20:00:00 KST부터 1초씩)라 몇 번 실행해도 같은 바이트가 나옵니다. 계약 `created_at`은 실제 수락 시각입니다.
