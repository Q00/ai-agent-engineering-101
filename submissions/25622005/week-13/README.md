# Week 13: 결제, 정산, 기록

학번 25622005, GitHub `psyoung82`. soonyshop 미니앱(Round 4)에서 실제로 성사된 거래 한 건을 모의 결제 레이어에 연결해
협상 → 계약 → 결제 → 정산 → 기록을 한 번 완결하고, 같은 거래에 환불을 적용했다.

**최종 로그는 `logs/trade-3.jsonl`이다.** 앞선 두 로그는 고치지 않고 남겼다([RECORDER.md](RECORDER.md)).
`logs/trade.jsonl`은 환불 이벤트의 부호가 틀린 첫 시도이고, `logs/trade-2.jsonl`은 환불 요청 단계 없이 바로 환불한 실행이다.

## 확인하는 법

Python 3.10 이상, 추가 패키지 없음. 이 폴더에서 실행한다.

```bash
# 1. 제출한 로그를 재생해 검사한다 (종료 코드 0 = 통과). --head는 아래 "변조 시험"의 공개 해시다
python verify_log.py --head 49caeb91721295184032d2e9b990eac21c92586d60681e2447b8bf19dc4d17b9

# 2. 처음부터 다시 실행해 본다 (제출 로그는 건드리지 않고 다른 파일에 쓴다)
TRADE_LOG=/tmp/replay.jsonl python run_trade.py
TRADE_LOG=/tmp/replay.jsonl python refund.py request "사유"
TRADE_LOG=/tmp/replay.jsonl python refund.py execute
python verify_log.py /tmp/replay.jsonl

# 3. 로그의 사본을 변조해 검증기가 잡는지 본다 (제출 로그는 읽기만 한다)
python tamper_test.py
```

다시 실행해도 계약 해시는 같다: `ad49d936ab840375e0143d8e37893888496c3fce07bc9234fd064b7589392eea`.
시각이 들어가는 기록 해시와 이벤트의 인증 태그는 실행마다 달라진다.

## 제출물 1: 엔드투엔드 거래 기록

`logs/trade-3.jsonl`의 1~5번 기록이 순서대로 다섯 걸음이다. 한 줄이 기록 하나이고, 각 기록은 앞 기록의 해시(`prev`)를 품는다.

| 기록 | `step` | 내용 |
|---|---|---|
| 1 | `negotiation` | 대화 두 턴(원문 그대로)과 합의문: 강수민-6eb1이 soonyshop에서 새청무 쌀 5kg B등급 1개를 11,925 credits에 산다 |
| 2 | `contract` | `meshkit.transaction-contract/v1` wrapper (`body`, `hash`, `auth_tags`) |
| 3 | `routing` | 판정 `auto`: 11,925 ≤ `auto_limit` 20,000이고 soonyshop이 `trusted`에 있다. 판정에 쓴 mandate도 함께 기록 |
| 4 | `settlement` | 장부 항목 세 개: user −11,925, seller +11,567, platform +358. 잔고 합 0, 상태 `settled` |
| 5 | `event` | 결제 영수증. `meshkit.transaction-event/v1` (`settled`): `contract_id`, `contract_hash`, `platform_auth_tag` |

거래는 2026-11-30 00:52~00:53 KST의 것이다. 대화는 `../round-4/logs/talk.jsonl`에서 옮겼고, 시장 장부 37710번에 실제 정산이
기록되어 있다(`negotiation.json`의 `market_evidence`). 그 실제 정산은 근거일 뿐이고, 이 과제의 정산은 모의 장부에서 수수료
3%로 다시 한 것이다.

## 제출물 2: 환불

같은 로그의 6~8번 기록이다. 영수증 발급과 정산(4~5번) 뒤에 유저가 환불을 요청하고, 환불이 집행되고, 영수증이 다시 발급된다.

| 기록 | `step` | 내용 |
|---|---|---|
| 6 | `refund_request` | 유저(강수민-6eb1)의 환불 요청. 5번 영수증의 번호와 인증 태그를 인용한다. 상태 `settled` → `refund_requested` |
| 7 | `refund` | 반대 항목: user +11,925, seller −11,567, platform −358, 같은 `txn`. 상태 `refund_requested` → `refunded` |
| 8 | `event` | 환불 영수증. `meshkit.transaction-event/v1` (`refunded`): 같은 계약 ID·해시, 5번 영수증의 태그(`refunds_receipt_auth_tag`) |

| 확인할 것 | 로그에서 |
|---|---|
| 원 결제를 지우지 않았다 | 4번 정산과 5번 영수증이 그대로 있고, 7번이 `refunds_record_seq: 4`로 정산을 가리킨다 |
| 반대 항목의 추가 | 7번의 항목 세 개 |
| 상태 전이 | `settled` → `refund_requested` → `refunded` |
| 합 = 0 | `sum_of_entries: 0`, 잔고 0 / 0 / 0 |
| 검산 한 줄 | `check: seller 0 == 0 before the trade, user 0 == 0 before the trade -> OK` |

순서를 어기면 아무것도 추가되지 않는다. 요청 없이 `execute`하면 "settled, not refund_requested"로, 환불 뒤에 다시 요청하거나
집행하면 "refunded, not ..."로 멈춘다(`logs/run-1130-2307-3.txt`에 그 출력이 있다).

환불 요청은 과제를 위해 만든 것이다. 실제 고객은 환불을 요청하지 않았고, 사유 문장에도 그렇게 적었다.

## 변조 시험

`tamper_test.py`는 최종 로그의 사본을 18가지로 변조하고 `verify_log.py`가 알아채는지 본다. 결과는
`logs/tamper-1130-2313-2.txt`에 있다.

| 변조의 종류 | 건수 | 로그만으로 | 공개 해시와 함께 | 걸린 검사 |
|---|---|---|---|---|
| A. 값만 고치거나 줄을 지우고 옮김 (금액, 사유, 영수증 태그, 환불 요청 삭제, 순서 바꿈) | 6 | 6 적발 | 6 적발 | 기록 사슬 |
| B. 고친 뒤 기록 해시를 전부 다시 계산 (판매자 몫 +400, 수수료 100 빼돌리기, 영수증 금액, 계약 금액, 대화 문장, mandate 한도, 수수료를 돌려주지 않는 환불, 요청 없는 환불, 환불 두 번) | 9 | 9 적발 | 9 적발 | 정산 항목, 이벤트 금액, 계약 태그, 협상 해시, 라우팅 재계산, 반대 항목, 상태 전이, 환불 횟수 |
| C. 로그 전체를 일관되게 다시 씀 | 3 | **0 적발** | 3 적발 | 공개 해시 |

C의 세 건은 로그만으로는 잡지 못한다.

- C1: 5번 기록 뒤를 잘라 환불이 없었던 것처럼 만든다. 고친 줄이 없으므로 남은 사슬은 그대로 맞다.
- C2: 가격을 1,925로 바꾸고 계약 해시, 모든 인증 태그, 사슬을 다시 계산한다. 인증 태그의 키가 `mock_payment.py`에 공개된
  데모 키라서 누구나 태그를 다시 만들 수 있다.
- C3: 환불 요청을 지우고 환불 기록을 요청 단계가 없던 예전 형식으로 바꾼다.

그래서 마지막 기록의 해시를 로그 밖에 적어 둔다. 최종 로그 `logs/trade-3.jsonl`의 마지막(8번) 기록 해시는

```
49caeb91721295184032d2e9b990eac21c92586d60681e2447b8bf19dc4d17b9
```

이고, `verify_log.py --head <해시>`가 이 값과 대조한다. 이 값은 이 README를 담은 커밋으로 고정된다. 로그와 README를 함께
바꿔 새 커밋을 올리면 이것도 뚫리므로, 실제로 막으려면 당사자별 전자서명과 저장소 밖의 시각 증명이 필요하다. C2에는 근거가 하나
더 있다: 시장 장부 37710번의 금액 11,925는 이 저장소가 바꿀 수 없다.

## 파일

| 파일 | 역할 |
|---|---|
| `mock_payment.py` | 강의 노트의 모의 결제 레이어. 고치지 않았다 |
| `mandate.json` | 결제 위임: `auto_limit` 20,000, `trusted` soonyshop, `blocked` 없음 |
| `mandate_low.json` | `auto_limit` 10,000. 같은 계약이 `confirm`으로 빠지는지 보는 용도 |
| `negotiation.json` | 대화 원문, 합의문, 시장 장부 근거 |
| `contract.py`, `contract_schema.md` | 계약 봉인·검증과 그 스키마 |
| `run_trade.py` | 다섯 걸음을 한 번에 실행하고 로그에 append |
| `refund.py` | 환불 요청(`request`)과 집행(`execute`) |
| `verify_log.py` | 로그만 읽어 재생·검사 |
| `tamper_test.py` | 로그 사본을 변조해 검증기를 시험 |
| `logs/` | 실행 로그와 콘솔 출력 |
| `RECORDER.md` | LLM에게 시킨 것, 버린 것, 사람이 정한 것 |

`logs/`에는 한도 초과 경로도 있다. `mandate_low.json`으로 돌리면 사람 확인을 묻고, `n`이면 라우팅에서 멈추며
(`confirm-no.jsonl`, 기록 3개) `y`이면 정산까지 간다(`confirm-yes.jsonl`). 이 두 번의 답은 사람이 입력한 것이 아니라 파이프로
넣은 것이다. `confirm-hand.jsonl`은 사람이 직접 `y`를 입력한 실행이다(11-30 23:00, 검사 14/14).

## 한계

- 이 거래에는 값을 깎는 흥정이 없다. 고객이 물었고, 가게가 등급별 가격을 제시했고, 고객이 그중 하나를 골랐다. Round 4의 대화
  기록 전체에서 가격을 깎자는 대화는 찾지 못했다.
- 고객은 시장이 돌리는 LLM 페르소나다.
- 인증 태그는 `mock_payment.py`에 적힌 데모 키의 HMAC이다. 변조는 드러내지만 누가 만들었는지를 제3자에게 증명하지는 못한다.
- 장부는 0에서 시작하므로 정산 뒤 user 잔고는 −11,925다. 충전 항목은 두지 않았다.
- 계약의 `negotiation_hash`, `agreed_at`, 당사자별 태그 계산식과 로그의 해시 사슬은 강의 노트에 없는 것으로, 여기서 정했다.
