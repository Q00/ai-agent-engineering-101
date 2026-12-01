# Week 13: 결제, 정산, 기록 (26510126)

꾸며 낸 거래는 쓰지 않았습니다. 모두 Round 4에서 우리 가게(`thisjonghoon`)가 실제로 한 거래입니다.
- **제출물 1**: 실제로 판 두 건을 강의의 `mock_payment.py` 위에서 협상 → 계약 → 라우팅 → 결제 → 정산 → 기록까지 처음부터 끝까지 닫았습니다.
- **제출물 2**: 11/25에 실제로 한 환불 한 건입니다. 손님은 Maroo 테스트넷으로 돈을 냈지만 시장이 정산을 거절했고, 가게가 확인한 뒤 같은 지갑으로 돌려줬습니다.

## 다시 돌려 보는 법

```bash
cd submissions/26510126/week-13
python3 verify.py logs/run-2/transaction_log.jsonl   # 제출한 기록 검증: 89/89
python3 verify.py logs/run-2/checkpoints.jsonl       # 거절·사람 거부 경로: 27/27
W13_ANSWER=y bash run.sh /tmp/w13-replay             # 처음부터 다시 만들고 검증까지
```

`W13_ANSWER`를 빼면 한도를 넘는 거래에서 콘솔이 `y/n`을 묻습니다. Python 3.10 이상, 표준 라이브러리만 씁니다.

| 파일 | 내용 |
|---|---|
| `mock_payment.py` | 강의 노트의 코드를 그대로 옮겼고 고치지 않았습니다 (`Ledger`, `route_payment`, `settle_and_receipt`, `auth_tag`) |
| `mandate.json` | 결제 위임: `auto_limit` 15,000, `trusted` `["thisjonghoon"]`, `blocked` `["thisjonghoon-official"]`, 유효 기간 |
| `contract_schema.json` | `meshkit.transaction-contract/v1` wrapper 스키마 (`body`, `hash`, `auth_tags`) |
| `inputs/round4_sales.json` | 실제 거래 세 건의 대화, 시장 정산 줄, 체인 송금(`round-4/logs/`와 Maroo RPC에서 옮김) |
| `record.py` | append-only 거래 기록(줄마다 `prev` 해시 사슬)과 거래 상태 기계 |
| `trade.py` | 합의 → 계약 → 라우팅 → (사람 확인) → 결제 → 정산 또는 정산 거절 → 이벤트 |
| `refund.py` | 원 결제의 반대 항목 append, `refunded` 이벤트, 상태 전이, 한 줄 검산 |
| `verify.py` | 제3자 재생. 기록 파일 하나만 읽고 모든 값을 다시 계산해 대조합니다 |
| `logs/run-2/transaction_log.jsonl` | **제출 기록** (37줄) |
| `logs/run-2/checkpoints.jsonl` | 거절(`blocked`) 경로와 사람 거부(`n`) 경로 |
| `logs/run-2/run-console.txt` | `run.sh` 실행 출력 전체 |
| `logs/run-2/tamper-verify.txt` | 원장 값 하나를 바꾼 사본을 `verify.py`가 잡아낸 출력 |
| `logs/transaction_log.jsonl` 등 `logs/` 바로 아래 | 첫 실행. 버린 시도이고, 아래 Recorder에 이유를 적었습니다 |

## 제출물 1: 처음부터 끝까지 완결된 거래

| 줄 | T2 휴지 `ct-o-fdd416b0d56a` | 줄 | T1 돼지고기 `ct-o-b938d0e1af9b` |
|---|---|---|---|
| 1 | mandate (모든 거래 공통) | | |
| 2 | (1) 협상 합의문 | 13 | (1) 협상 합의문 |
| 3 | (2) 계약 wrapper | 14 | (2) 계약 wrapper |
| 5 | (3) 라우팅: **confirm** (20,000 > 15,000) | 16 | (3) 라우팅: **auto** |
| 6 | 사람 확인 `y` | | |
| 8, 9 | (4) 장부 항목, 세 계정 잔고 합 0 | 18, 19 | (4) 장부 항목, 세 계정 잔고 합 0 |
| 10 | (5) `transaction-event/v1` settled | 20 | (5) `transaction-event/v1` settled |
| 4, 7, 11 | 상태 created → paid → settled | 15, 17, 21 | 상태 created → paid → settled |

T1의 협상은 손님 남정욱-3bad과 우리 가게 에이전트가 실제로 나눈 대화입니다(`turns`). 손님이 찌개용 돼지고기 1kg를 묻자 가게가 A등급, 만료 19.8시간, 10,814 credits를 제시했습니다. 손님이 "오늘 바로 살게요"라고 받아들였고, 가게가 서명한 결제서를 보냈습니다. 12초 뒤 시장이 정산했습니다. T2는 `talk.jsonl`이 생기기 전의 판매라서, 대화 대신 에이전트가 남긴 판매 메모를 합의 근거로 넣었습니다.

검증 가능성은 이렇게 확보했습니다.
- 계약은 `hash = sha256(canonical(body))`입니다. `body.agreement_hash`가 합의문의 해시라서 합의문과 계약이 하나로 묶입니다.
- 이벤트는 계약 조건을 복제하지 않고 `contract_id`와 `contract_hash`로 참조만 합니다.
- 기록의 각 줄은 앞 줄의 해시를 `prev`로 물고 있어서, 한 줄이라도 바뀌거나 빠지면 사슬이 끊깁니다.
- `verify.py`는 `trade.py`의 출력을 믿지 않고, 라우팅·수수료(3%)·장부·잔고·HMAC 태그·상태 전이를 모두 다시 계산합니다.
- 변조 시험: 사본에서 장부 항목 하나에 +100을 넣으면, 사슬이 8번 줄에서 끊기고 합 0과 잔고 검사도 실패합니다.

## 제출물 2: 환불 (실제로 있었던 일)

T3 총각김치 `ct-co-a26e56754532`, 23–36번 줄입니다.

**무슨 일이 있었나 (11/25)**

| 시각 (KST) | 일 | 증거 |
|---|---|---|
| 02:19:55 | 가게가 총각김치 B등급, 소비기한 11/30 08:40을 안내 | `turns[0]` |
| 02:20:41 | 결제서 `co-a26e56754532`를 7,484 credits로 발급 | `turns[2]`, `checkout.jwt` |
| 02:21:18 | 손님 지갑 `0x3070…`이 가게에 7,200, 시장에 148을 송금. 두 송금 모두 tx data에 결제서 SHA-256을 실었음 | tx `0xcc77c281…` (블록 24158781), `0x8c9cc225…` (블록 24158784) |
| 그 뒤 | 시장이 정산을 거절. 시장 ledger에는 이 unit의 매입 줄만 있음 | `chain_payment.market_ledger` |
| 02:37 | 에이전트가 "정산을 확인한 뒤, 미정산이면 전액 환불하고 중복 환불은 하지 않는다"고 메모 | `round-4/logs/react.jsonl` |
| 11:25–11:27 | 에이전트가 체인에서 원 결제(성공, 보낸 지갑, 금액)를 확인하고 `refund_verified` 도구를 만들어 보낸 지갑으로 7,200을 1회 송금 | tx `0xaef00900…` (블록 24190700, status 0x1) |

이 거래는 정산되지 않았으므로 상태가 `created → paid → refunded`로 갑니다. `settled`를 거치지 않으며, 상태 기계는 `paid → refunded`를 허용합니다.

**기록에서 보이는 것**
- 28번 줄: 결제 항목 `{"user": -7348, "seller": 7200, "platform": 148}`. 강의 코드의 3% 수수료 대신 체인의 두 송금 금액을 그대로 썼습니다. `verify.py`는 두 송금이 계약의 `checkout_hash`를 실었는지도 대조합니다.
- 30, 31번 줄: `paid` 이벤트(체인 tx와 블록, `confirmed`)와 `settlement_refused` 이벤트
- 33번 줄: 28번 줄의 정확한 반대 항목을 같은 `txn_id`로 append했습니다. 28번 줄은 그대로 남아 있습니다. 반대 항목은 두 갈래입니다.
  - 가게 몫 7,200 (seller → user): 실제 체인 환불 tx `0xaef00900…`가 증거입니다.
  - 시장 수수료 148 (platform → user): **모의 항목**입니다. Round 4 시장은 수수료를 돌려주지 않습니다("시장은 기록만 한다"). 실제로 손님은 148을 돌려받지 못했습니다. 이 갈래까지 적어야 장부가 거래 전으로 돌아오므로 모의로 넣었고, 기록에 `mock`이라고 표시했습니다.
- 34번 줄: `refunded` 이벤트. 같은 `contract_hash`를 참조하고, `paid` 이벤트의 태그를 가리킵니다.
- 35번 줄: 상태 `paid → refunded`
- 36번 줄: 환불 후 잔고 합 0, `back_to_before_trade: true`

한 줄 검산(`logs/run-2/run-console.txt`):

```
[check] seller 29890 -> 29890, user -30814 -> -30814, platform 924 -> 924, sum 0 -> OK
```

"원 거래 전" 잔고는 T3이 원장에 처음 닿기 직전의 잔고입니다. T1과 T2 정산이 이미 들어가 있어서 0이 아닙니다. 환불 뒤 T3을 다시 돌려도 앞의 36줄은 바이트 단위로 그대로였고, 재시도한 사실만 37번 줄에 남았습니다.

## 체크포인트

| 강의 체크포인트 | 결과 |
|---|---|
| 협상 → 계약 → 결제 → 정산 → 영수증을 한 번에 통과 | T1, T2 모두 `trade.py` 한 번 실행으로 settled |
| 정산 후 세 계정 합 0 | 9, 19, 29, 36번 줄 (`verify.py`가 다시 계산) |
| 이벤트에 계약 ID와 해시 | 10, 20, 30, 31, 34번 줄 |
| 계약을 고치지 않고 이벤트만 append | 계약 줄은 거래마다 한 번만 나옵니다. `mock_payment.py`는 수정하지 않았습니다 |
| 한도 초과 시 confirm | T2 20,000 → confirm → 사람 `y`. `checkpoints.jsonl`에서는 `n` → cancelled |
| 금지 판매자 거절 | `checkpoints.jsonl`: `thisjonghoon-official` → reject → cancelled |
| append-only | 재실행 전후로 앞 36줄의 SHA-256이 같습니다 |

## 설계 판단과 한계

- **수수료**: 정산된 거래(T1, T2)는 강의 코드의 3%(`FEE_RATE`)를 썼습니다. 실제 시장 수수료는 다르며(예: T1은 shop 318, buyer 318, market 216), `inputs/`에 참고로만 남겼습니다. T3은 체인 송금 금액을 그대로 썼습니다.
- **계정**: 강의 코드대로 `user`, `seller`, `platform` 세 계정입니다. 손님이 거래마다 다르지만 모의 원장에서는 모두 `user` 역할입니다.
- **결제서 가격과 실제 결제액**: T3 결제서 가격은 7,484인데 손님은 가게에 7,200, 시장에 148을 보냈습니다. 가게 수수료(약 1% + 210)를 뺀 금액이 가게로 직접 가는 Round 4 구조 때문입니다. 계약의 `offer.total`은 합의 가격 7,484를 그대로 두었고, 장부와 환불은 실제로 움직인 돈을 따릅니다.
- **HMAC은 부인 방지가 아닙니다.** 당사자 키(`record.py`의 `PARTY_KEYS`)와 플랫폼 키는 조교가 재계산할 수 있도록 공개한 실습 값입니다. "누가 승인했는가"를 증명하려면 당사자별 공개키 서명과 신원 연결이 필요합니다. 다만 T3의 체인 송금은 손님과 가게 지갑의 서명으로 나간 것이라, 그 부분은 체인에서 따로 확인할 수 있습니다.
- **온체인 확인**: T3의 결제 두 건과 환불 한 건은 2026-11-30에 Maroo 테스트넷 RPC(`eth_getTransactionByHash`, `eth_getTransactionReceipt`)로 직접 조회해 보낸 쪽, 받는 쪽, 금액, data, status를 확인했습니다. T1, T2의 `refs.chain_tx`는 시장이 확인했다고 기록한 값이며, 따로 조회하지는 않았습니다.
- **손님 원문**: 11/25에는 kit가 손님 메시지 원문을 남기지 않았습니다. T3 합의문의 "구매 의사"는 에이전트가 확인했다고 적은 문장입니다.

## Recorder

- **반복 시간**: 기록에 남은 거래 한 건의 시작부터 판정까지는 1ms 이하입니다(`attempt.elapsed_s`).
- **폐기율**: 전체 실행 6번 중 5번을 버렸습니다(5/6).
  1. `mktemp -d`가 샌드박스에서 막혀 실패했습니다.
  2. 출력을 `head`로 자르는 바람에 도중에 끊겼습니다.
  3. 끝까지 통과한 시험 실행입니다(임시 폴더).
  4. `logs/` 바로 아래에 남은 첫 제출 기록입니다. 환불 사례로 지어낸 클레임을 썼습니다. 커밋 `e24abaa`에 남아 있습니다. **버린 이유**: 소유자가 "실제 환불 건이 있으면 그걸 써야 한다"고 했고, 찾아보니 11/25의 실제 환불 세 건이 있었습니다.
  5. 김치 환불로 바꾼 뒤의 시험 실행입니다(임시 폴더).
  - 채택: `logs/run-2/`
- **인간 개입**:
  - T2의 사람 확인 `y`는 콘솔 입력이 아니라 `--answer y`로 넣었습니다. 과제를 진행하라는 소유자의 승인(2026-11-30)에 따라 Claude Code가 실행했고, `human_confirm.by`에 그렇게 적었습니다.
  - 환불 사례를 바꾼 것은 소유자의 지시였습니다.
  - 11/25 실제 환불도 소유자가 앱에서 지시한 뒤에 에이전트가 실행했습니다(`round-4/HANDOFF-r4.md`).
- **LLM에 시킨 것과 버린 것**: Claude Code(Opus 5.5)에게 다음을 시켰습니다.
  - 13주차 노트에서 과제와 `mock_payment.py`를 찾아 옮기기
  - Round 4 로그와 체인에서 거래를 찾아 맞추기(결제서 JWT의 SHA-256 = 결제 tx data)
  - `trade.py`, `refund.py`, `verify.py`, `record.py` 작성
  - 버린 것:
    - 가짜 손님 대화
    - 모의 환불 클레임(첫 제출 기록)
    - 원장을 0이 아닌 초기 잔고로 시작하는 방식
    - 환불 검산을 0과 비교하는 방식
    - 시장 수수료 148을 실제로 환불된 것처럼 적는 방식. 모의 갈래로 따로 표시했습니다.
