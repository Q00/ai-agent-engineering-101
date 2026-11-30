# Week 13: 결제, 정산, 기록 (26510126)

Round 4에서 우리 가게(`thisjonghoon`)가 실제로 판 두 건을 협상 기록으로 삼았습니다. 이 두 건을 강의의 `mock_payment.py` 위에서 계약 → 라우팅 → 결제 → 정산 → 기록까지 처음부터 끝까지 닫았고, 그중 한 건을 환불했습니다. 돈은 모의 원장 안에서만 움직입니다.

## 다시 돌려 보는 법

```bash
cd submissions/26510126/week-13
python3 verify.py logs/transaction_log.jsonl      # 제출한 기록 검증: 61/61
python3 verify.py logs/checkpoints.jsonl          # 거절·사람 거부 경로: 27/27
W13_ANSWER=y bash run.sh /tmp/w13-replay          # 처음부터 다시 만들고 검증까지
```

`W13_ANSWER`를 빼면 한도를 넘는 거래에서 콘솔이 `y/n`을 묻습니다. Python 3.10 이상, 표준 라이브러리만 씁니다.

| 파일 | 내용 |
|---|---|
| `mock_payment.py` | 강의 노트의 코드를 그대로 옮겼고 고치지 않았습니다 (`Ledger`, `route_payment`, `settle_and_receipt`, `auth_tag`) |
| `mandate.json` | 결제 위임: `auto_limit` 15,000, `trusted` `["thisjonghoon"]`, `blocked` `["thisjonghoon-official"]`, 유효 기간 |
| `contract_schema.json` | `meshkit.transaction-contract/v1` wrapper 스키마 (`body`, `hash`, `auth_tags`) |
| `inputs/round4_sales.json` | 실제 Round 4 판매 두 건의 대화와 시장 정산 줄(`round-4/logs/`에서 옮김) |
| `record.py` | append-only 거래 기록(줄마다 `prev` 해시 사슬)과 거래 상태 기계 |
| `trade.py` | 합의 → 계약 → 라우팅 → (사람 확인) → 결제 → 정산 → 이벤트 |
| `refund.py` | 반대 항목 append, `refunded` 이벤트, 상태 전이, 한 줄 검산 |
| `verify.py` | 제3자 재생. 기록 파일 하나만 읽고 모든 값을 다시 계산해 대조합니다 |
| `logs/transaction_log.jsonl` | **제출물 1과 2의 기록** (27줄) |
| `logs/checkpoints.jsonl` | 거절(`blocked`) 경로와 사람 거부(`n`) 경로 |
| `logs/run-console.txt` | `run.sh` 실행 출력 전체 |
| `logs/tamper-verify.txt` | 원장 값 하나를 바꾼 사본을 `verify.py`가 잡아낸 출력 |

## 제출물 1: 처음부터 끝까지 완결된 거래

`logs/transaction_log.jsonl`에 두 거래가 순서대로 들어 있습니다.

| 줄 | T2 휴지 `ct-o-fdd416b0d56a` | 줄 | T1 돼지고기 `ct-o-b938d0e1af9b` |
|---|---|---|---|
| 1 | mandate (두 거래 공통) | | |
| 2 | (1) 협상 합의문 | 13 | (1) 협상 합의문 |
| 3 | (2) 계약 wrapper | 14 | (2) 계약 wrapper |
| 5 | (3) 라우팅: **confirm** (20,000 > 15,000) | 16 | (3) 라우팅: **auto** |
| 6 | 사람 확인 `y` | | |
| 8, 9 | (4) 장부 항목, 세 계정 잔고 합 0 | 18, 19 | (4) 장부 항목, 세 계정 잔고 합 0 |
| 10 | (5) `transaction-event/v1` settled | 20 | (5) `transaction-event/v1` settled |
| 4, 7, 11 | 상태 created → paid → settled | 15, 17, 21 | 상태 created → paid → settled |

T1의 협상은 손님 남정욱-3bad과 우리 가게 에이전트가 실제로 나눈 대화입니다(`turns`). 손님이 찌개용 돼지고기 1kg를 묻자 가게가 A등급, 만료 19.8시간, 10,814 credits를 제시했습니다. 손님이 "오늘 바로 살게요"라고 받아들였고, 가게가 서명한 checkout을 보냈습니다. 12초 뒤 시장이 정산했습니다. T2는 `talk.jsonl`이 생기기 전의 판매라서, 대화 대신 에이전트가 남긴 판매 메모를 합의 근거로 넣었습니다.

검증 가능성은 이렇게 확보했습니다.
- 계약은 `hash = sha256(canonical(body))`입니다. `body.agreement_hash`가 합의문의 해시라서 합의문과 계약이 하나로 묶입니다.
- 이벤트는 계약 조건을 복제하지 않고 `contract_id`와 `contract_hash`로 참조만 합니다.
- 기록의 각 줄은 앞 줄의 해시를 `prev`로 물고 있어서, 한 줄이라도 바뀌거나 빠지면 사슬이 끊깁니다.
- `verify.py`는 `trade.py`의 출력을 믿지 않습니다. mandate로 라우팅을 다시 계산하고, 수수료(3%)와 장부 항목, 잔고, HMAC 태그, 상태 전이를 모두 다시 계산해 대조합니다.
- 변조 시험: 사본에서 판매자 장부 항목 하나에 +100을 넣으면, 사슬이 8번 줄에서 끊기고 합 0과 잔고 검사도 실패합니다(`logs/tamper-verify.txt`).

## 제출물 2: 환불

T1 돼지고기를 환불했습니다(23–26번 줄). 사유는 "손님이 받은 고기가 미지근했다고 알림"이라는 **모의 클레임**입니다. 실제 시장에서 이 판매는 환불되지 않았습니다.

- 23번 줄: 원 결제 `{"user": -10814, "seller": 10490, "platform": 324}`의 반대 항목 `{"user": +10814, "seller": -10490, "platform": -324}`를 같은 `txn_id`로 append했습니다. 18번 줄의 원 결제는 그대로 남아 있습니다.
- 24번 줄: `refunded` 이벤트입니다. 같은 `contract_hash`를 참조하고, 원 settled 이벤트의 태그를 `refunds_event_tag`로 가리킵니다.
- 25번 줄: 상태 `settled → refunded`. 허용된 전이만 통과하므로, 환불된 거래를 다시 환불하거나 되살릴 수 없습니다.
- 26번 줄: 환불 후 잔고 합 0, `back_to_before_trade: true`

한 줄 검산(`logs/run-console.txt`):

```
[check] seller 19400 -> 19400, user -20000 -> -20000, platform 600 -> 600, sum 0 -> OK
```

"원 거래 전" 잔고는 T1이 원장에 처음 닿기 직전의 잔고입니다. T2 정산이 이미 들어가 있어서 0이 아닙니다. 환불 후 user, seller, platform이 모두 그 값으로 돌아왔습니다. 환불 뒤 T1을 다시 돌려도 앞의 26줄은 바이트 단위로 그대로였고, 재시도한 사실만 27번 줄에 남았습니다.

## 체크포인트

| 강의 체크포인트 | 결과 |
|---|---|
| 협상 → 계약 → 결제 → 정산 → 영수증을 한 번에 통과 | T1, T2 모두 `trade.py` 한 번 실행으로 settled |
| 정산 후 세 계정 합 0 | 9, 19, 26번 줄 (`verify.py`가 다시 계산) |
| 이벤트에 계약 ID와 해시 | 10, 20, 24번 줄 |
| 계약을 고치지 않고 이벤트만 append | 계약 줄은 거래마다 한 번만 나옵니다(`verify.py`가 확인). `mock_payment.py`는 수정하지 않았습니다 |
| 한도 초과 시 confirm | T2 20,000 → confirm → 사람 `y`. `checkpoints.jsonl`에서는 `n` → cancelled |
| 금지 판매자 거절 | `checkpoints.jsonl`: `thisjonghoon-official` → reject → cancelled |
| append-only | 재실행 전후로 앞 26줄의 SHA-256이 같습니다 |

## 설계 판단과 한계

- **수수료**: 강의 코드의 3%(`FEE_RATE`)를 썼습니다. 실제 Round 4 시장의 수수료는 다릅니다. 예를 들어 T1은 shop 318, buyer 318, market 216이었고, 이 값은 `inputs/`에 참고로만 남겼습니다.
- **계정**: 강의 코드대로 `user`, `seller`, `platform` 세 계정입니다. 두 거래의 손님이 다르지만, 모의 원장에서는 둘 다 `user` 역할입니다.
- **HMAC은 부인 방지가 아닙니다.** 당사자 키(`record.py`의 `PARTY_KEYS`)와 플랫폼 키는 조교가 재계산할 수 있도록 공개한 실습 값입니다. 키를 아는 사람이면 누구나 태그를 만들 수 있으므로, "누가 승인했는가"는 증명하지 못합니다. 그러려면 당사자별 공개키 서명(예: Ed25519)과 신원 연결이 필요합니다.
- **온체인(선택 트랙)**: `refs.chain_tx`는 Maroo 테스트넷의 실제 결제 tx입니다. 시장은 체인에서 이 tx를 확인한 뒤 정산했다고 기록했습니다(`market_settle`). 다만 이번 과제에서 우리가 RPC로 receipt를 직접 조회하지는 않았으므로, 상태는 "시장이 확인함, 독립 검증 안 함"으로 둡니다.

## Recorder

- **반복 시간**: 기록에 남은 거래 한 건의 시작부터 판정까지는 1ms 이하입니다(`attempt.elapsed_s`, 0.0008초). 과제 전체는 Claude Code 한 세션에서 명세 확인부터 제출 준비까지 이어서 했습니다.
- **폐기율**: 전체 실행 4번 중 3번을 버렸습니다(3/4). 버린 세 번은 임시 폴더에서 돌렸고, 그 결과는 제출하지 않았습니다.
  1. `run.sh`의 `mktemp -d`가 샌드박스에서 막혔습니다. 변조 사본을 `$TMPDIR`에 두도록 고쳤습니다.
  2. 출력을 `head`로 자르는 바람에 스크립트가 도중에 끊겼습니다. 코드 문제는 아니었습니다.
  3. 끝까지 통과했지만 임시 폴더에서 돌린 시험 실행이었습니다.
  - 채택: `logs/`에 남긴 네 번째 실행
- **인간 개입**:
  - T2의 사람 확인 `y`는 콘솔 입력이 아니라 `--answer y`로 넣었습니다. 과제를 진행하라는 소유자의 승인(2026-11-30)에 따라 Claude Code가 실행했고, `human_confirm.by`에도 그렇게 적었습니다.
  - 환불 사유는 실제 클레임이 아니라 모의 클레임입니다.
- **LLM에 시킨 것과 버린 것**: Claude Code(Opus 5.5)에게 다음을 시켰습니다.
  - 13주차 노트에서 과제와 `mock_payment.py`를 찾아 옮기기
  - Round 4 로그에서 협상과 정산이 함께 남은 판매를 고르기
  - `trade.py`, `refund.py`, `verify.py`, `record.py` 작성
  - 버린 것:
    - 가짜 손님 대화를 지어내는 방식. 실제 판매 기록을 쓰기로 했습니다.
    - 원장을 0이 아닌 초기 잔고로 시작하는 방식. 강의 코드의 세 계정 밖에 계정이 하나 더 필요해서, 정산을 먼저 한 건 넣는 방식으로 바꿨습니다.
    - 환불 검산을 0과 비교하는 방식. 너무 쉬운 검산이라 T2를 먼저 정산해 두고, 0이 아닌 거래 전 잔고와 비교했습니다.
