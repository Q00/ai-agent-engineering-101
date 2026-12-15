# week-13: 결제, 정산, 기록 (23530007)

구매자 에이전트가 우리 Round 4 가게 에이전트(yms979)와 실제로 협상하고, 그 합의를 계약으로 봉인한 뒤, 수업에서 받은 모의 결제 레이어로 결제·정산하고, 전 과정을 덧붙이기만 하는 기록 한 파일에 남긴다. 환불은 같은 계약 번호로 반대 항목을 덧붙인다.

- 닫힌 거래 3건, 그중 2건 환불, 한도를 넘어 사람 확인에서 멈춘 계약 1건, 합의에 이르지 못한 협상 2건이 로그에 있다.
- 돈은 모의 장부 안에서만 움직인다. 협상만 실제 가게 에이전트와 했고, 받은 결제서는 결제하지 않았다.
- 코드는 Claude Code가 썼다. 무엇을 시켰고 무엇을 버렸는지는 과정 기록(`RECORDER.md`)에 있다.

로그 파일 이름과 로그 안의 시각은 UTC다(한국 시각은 +9시간). 첫 로그 하나(`logs/run-1201-200259-negotiate.txt`)만 한국 시각으로 이름이 붙었다.

## 1. 다섯 걸음

| 걸음 | 하는 일 | 기록 줄 | 코드 |
|---|---|---|---|
| 1 협상 | 구매자 에이전트가 묻고, 값을 한 번 깎아 달라고 하고, 예산 안이면 받아들인다. 판매자는 제안과 서명한 결제서로 답한다 | `negotiation` | 구매자 에이전트(`user_agent.py`) |
| 2 계약 | 합의를 `meshkit.transaction-contract/v1` 형식(`body`, `hash`, `auth_tags`)으로 봉인한다. 이후 바꾸지 않는다 | `contract` | 계약(`contract.py`), 계약 스키마(`contract_schema.json`) |
| 3 결제 판정 | 위임장을 보고 자동 집행, 사람 확인, 거절 중 하나로 가른다 | `routing` | 수업의 모의 결제 레이어(`mock_payment.py`의 `route_payment`), 위임장(`mandate.json`) |
| 4 정산 | 구매자 -금액, 판매자 +금액-수수료, 플랫폼 +수수료(3%) 세 항목을 장부에 올린다. 합은 0 | `ledger` | `mock_payment.py`의 `settle_and_receipt`, `Ledger` |
| 5 기록 | 계약 번호와 해시, 플랫폼 인증 태그가 든 `meshkit.transaction-event/v1` 이벤트를 남긴다 | `event` | 기록(`record.py`), 실행(`run_trade.py`) |

- 모의 결제 레이어는 수업 자료(week-13.html)의 코드 그대로이고 한 글자도 고치지 않았다.
- 기록(`logs/trade-record.jsonl`)의 각 줄은 앞 줄의 해시(`prev`)를 담는다. 나중에 줄을 고치거나 빼거나 순서를 바꾸면 해시가 어긋난다.
- 계약 번호는 합의 내용의 해시에서 나온다. 같은 합의는 언제나 같은 번호가 되고, 이미 기록에 있는 번호는 다시 결제되지 않는다.
- 상태는 `negotiated → contracted → routed → settled → refunded` 순서로만 움직인다. 결제 판정에서 멈추면 `declined`(사람이 승인하지 않음)나 `rejected`(금지된 판매자)로 끝난다.

## 2. 제출물 1: 끝까지 닫힌 거래

기록 1~5줄, 둥굴레차 2,840 크레딧. 실행 화면(`logs/run-1201-110549-trade.txt`)이다.

```
[1 negotiation] user-agent:운영점검-week13 and yms979 agree on 1 x 동서 둥굴레차 50T 60g (grade B) for 2,840 credits, as on the seller's checkout 4f322a0a57904e7bb1cd021a1040ce8a.
[2 contract] ctr-65e8bd97d1f7f67d  hash 88fc8fec64c67654e29292ef679cb50d1b0697bb69f617abcdaaf575af230948  tags: user ok, seller ok
[3 routing] auto (2,840 <= auto_limit 5,000 and yms979 is trusted) -> pay
[4 settlement] user     -2,840
[4 settlement] seller   +2,755
[4 settlement] platform +85
[4 settlement] balances user -2,840  seller 2,755  platform 85  sum 0
[5 event] meshkit.transaction-event/v1 settled contract ctr-65e8bd97d1f7f67d hash 88fc8fec64c67654… amount 2,840 fee 85 tag bb2437170db792a0… (tag verified)
```

| 과제가 요구한 것 | 기록의 어디 |
|---|---|
| (1) 협상 합의문 | 1줄 `data.agreement.statement`, 대화 6턴은 `data.turns` |
| (2) 계약 wrapper | 2줄 `data` 전체 (`body.schema`가 `meshkit.transaction-contract/v1`) |
| (3) 라우팅 판정 결과 | 3줄 `data.decision` = `auto`, 판정에 쓴 위임장은 `data.mandate` |
| (4) 세 계정의 장부 항목과 잔고 합 | 4줄 `data.entries`, `data.balances_after.sum` = 0 |
| (5) 계약 ID·해시와 플랫폼 인증 태그가 든 이벤트 | 5줄 `data` (`contract_id`, `contract_hash`, `platform_auth_tag`) |

- 협상은 실제 대화다. 구매자가 "둥굴레차 있어요?"라고 묻자 판매자가 2,840원을 불렀고, 2,700원을 요청하자 판매자는 2,840원을 지켰고, 예산(3,000원) 안이라 구매자가 받아들였다.
- 같은 방식으로 닫힌 거래가 2건 더 있다. 생수 3,080 크레딧(9~13줄)과 당면 2,540 크레딧(14~18줄)이다.

## 3. 제출물 2: 환불

당면 계약(`ctr-b464d3f478efe5a0`)에 환불을 적용했다. 기록 19~20줄, 실행 화면(`logs/run-1201-110950-refund.txt`)이다.

```
[refund] user     +2,540   (appended; the settlement's entries stay)
[refund] seller   -2,464   (appended; the settlement's entries stay)
[refund] platform -76   (appended; the settlement's entries stay)
[refund] meshkit.transaction-event/v1 refunded contract ctr-b464d3f478efe5a0 tag 4b8f010a3dcc76a0… state settled -> refunded
[check] seller after refund 5,743 == before the trade 5,743: True | user after refund -5,920 == before the trade -5,920: True | ledger sum 0 == 0: True
```

| 과제가 요구한 것 | 증거 |
|---|---|
| 원 결제를 지우지 않고 반대 항목을 추가 | 정산 항목은 17줄에 그대로 있고, 부호만 반대인 세 항목이 같은 계약 번호로 19줄에 덧붙었다 |
| 상태가 `refunded`로 전이 | 18줄 `state` = `settled`, 19·20줄 `state` = `refunded` |
| 환불 후에도 합이 0 | 19줄 `data.balances_after_refund.sum` = 0 |
| 한 줄 검산 | 위 `[check]` 줄. 판매자 5,743과 구매자 -5,920이 이 거래 전(`data.balances_before_trade`)과 같다 |

- 이미 환불된 계약을 다시 환불하려 하면 거절되고 아무것도 덧붙지 않는다(`logs/run-1201-111002-refund-twice-refused.txt`).
- **의도하지 않은 환불이 하나 있다.** 두 번 환불이 거절되는지 보려고 `--refund last`를 한 번 더 실행했는데, `last`는 "정산 상태인 마지막 계약"을 뜻해서 생수 계약(`ctr-64b789ff5f9ed335`)이 환불됐다(21~22줄, `logs/run-1201-110950-refund-again.txt`). 환불 자체는 규칙대로 처리됐고, 기록은 지우지 않으므로 그대로 뒀다.
- 지금 장부는 둥굴레차 거래 하나만 남은 상태다. 구매자 -2,840, 판매자 2,755, 플랫폼 85, 합 0(`logs/run-1201-111002-status.txt`).

## 4. 한도를 넘으면 사람에게 묻는다

- 사과는 6,230 크레딧에 합의됐는데 위임장의 자율 한도(5,000)를 넘어서 판정이 `confirm`으로 나왔다. 터미널에 사람이 없어서 결제되지 않았고 장부에는 아무것도 올라가지 않았다(6~8줄, `logs/run-1201-110725-trade-live.txt`).
- 사람이 없으면 승인으로 치지 않는다. 스크립트가 대신 "y"를 넣는 길은 만들지 않았다.
- **사람이 "y"를 눌러 집행되는 경우는 실행해 보지 못했다.** 터미널에서 아래를 실행하면 물어본다.

```
python run_trade.py --negotiation logs/negotiation-1201-110728.json --record /tmp/confirm.jsonl
```

- 판매자가 금지 목록에 있으면 `reject`로 끝난다(금지 위임장 `mandate-blocked.json`, `logs/run-1201-111024-reject.txt`).
- 한도를 2,000으로 낮추면 2,840짜리도 `confirm`이 된다(낮은 한도 위임장 `mandate-strict.json`, `logs/run-1201-111024-confirm-nobody.txt`).

## 5. 실행과 검증

Python 3 표준 라이브러리만 쓴다(3.13.5에서 실행했다). API 키도 모델도 필요 없다. 구매자 에이전트는 규칙으로 움직이고, 판매자 에이전트는 Round 4 시장에 떠 있는 우리 가게다.

```
python verify.py                 # 제출한 기록을 재생해 검사한다: RESULT OK
python verify.py --self-test     # 기록의 사본을 여섯 가지로 고쳐 보고 전부 잡히는지 본다
python run_trade.py --status     # 계약별 상태와 세 계정 잔고
python run_trade.py --negotiation logs/negotiation-1201-110300.json --record /tmp/replay.jsonl
                                 # 저장된 협상에서 새 기록을 만든다. 계약 번호와 해시가 제출한 것과 같게 나온다
python run_trade.py --live --want 둥굴레차 --target 2700 --budget 3000
                                 # 가게와 지금 협상부터 한다(가게가 떠 있을 때만)
python run_trade.py --refund <contract_id>
```

검증 스크립트(`verify.py`)는 제출한 다른 코드를 불러오지 않는다. 정규화, 해시, HMAC 태그, 라우팅 규칙, 수수료 3%, 상태 순서를 그 안에 다시 적었다. 필요한 것은 기록 파일과 공개된 데모 키 세 개뿐이다.

| 검사 | 내용 |
|---|---|
| 사슬 | 모든 줄이 앞 줄의 해시를 담고, 번호에 빈틈이 없다 |
| 순서 | 계약마다 협상 → 계약 → 판정 → (장부, 정산 이벤트) → (장부, 환불 이벤트) |
| 협상 | 대화 해시가 맞고, 합의 가격이 판매자의 마지막 결제서 가격이다 |
| 계약 | 스키마, 본문 해시, 양쪽 태그, 총액 = 단가 x 수량 = 합의 가격, 계약 번호 |
| 판정 | 기록된 위임장에서 같은 판정이 나오고, 자동이거나 사람이 승인했을 때만 집행됐다 |
| 정산 | 세 항목과 수수료, 재생한 잔고와 기록된 잔고가 같고 합이 0 |
| 이벤트 | 스키마, 계약 번호와 해시, 금액, 플랫폼 태그 |
| 환불 | 반대 부호의 세 항목, 정산 항목이 그대로 있음, 두 계정이 거래 전으로 돌아옴, 합 0, 환불 이벤트와 태그 |

제출한 22줄 기록은 98개 검사를 모두 통과한다(`logs/run-1201-111009-verify.txt`). 사본을 고친 여섯 가지(장부 금액, 계약 총액, 이벤트 금액, 판정 결과, 줄 삭제, 줄 바꿈)는 모두 잡힌다(`logs/run-1201-111009-selftest.txt`).

## 6. 수업 체크포인트

| 체크포인트 | 결과 | 증거 |
|---|---|---|
| 협상에서 영수증까지 한 번의 실행으로 통과 | 예 | `logs/run-1201-110751-trade-live.txt` (협상부터 이벤트까지 2.4초) |
| 정산 후 세 계정 잔고의 합이 0 | 예 | 기록 4·12·17줄, 검증 로그 |
| 정산 이벤트에 계약 ID와 해시 | 예 | 기록 5·13·18줄 |
| 계약을 다시 정의하거나 고치지 않고 이벤트만 덧붙임 | 예 | 계약 줄은 계약마다 하나이고, 정산과 환불은 `ledger`·`event` 줄만 덧붙인다 |
| 한도를 넘으면 `confirm`으로 빠져 사람 확인을 요구 | 예 | 기록 8줄. 사람이 승인하는 경우는 실행하지 못함 |
| 재실행해도 과거 항목이 수정·삭제되지 않음 | 예 | 실행 6번에 걸쳐 5 → 8 → 13 → 18 → 20 → 22줄로 늘기만 했다. 같은 합의를 다시 넣으면 멈춘다(`logs/run-1201-111024-same-agreement-again.txt`) |

## 7. 시도하고 버린 것

과정 기록(`RECORDER.md`)에 실행 하나하나가 있다. 요약하면 이렇다.

- 협상·거래·환불 실행 9번 가운데 4번이 의도대로 쓰이지 않았다(폐기율 4/9).
  - 사과: 합의는 됐지만 한도를 넘어 결제 판정에서 멈췄다.
  - 취나물: 2,000원을 요청했는데 판매자가 3,480원을 지켜서 예산(3,000원)을 넘었다. 합의 없음.
  - 콩나물: 재고가 없어 판매자가 시금치를 대신 권했다. 합의 없음.
  - 두 번째 `--refund last`: 위에 적은 의도하지 않은 환불.
- 콩나물 실행에서 구매자 에이전트의 구멍이 드러났다. 가격만 비교해서, 대신 권한 물건이 쌌다면 다른 물건을 살 뻔했다. 찾던 물건이 아니면 물러나도록 고쳤다.
- 서명된 결제서 전체를 로그에 남기려던 생각은 버렸다. 그 문자열만 있으면 결제를 시도할 수 있어서, 내용과 해시만 남겼다.

## 8. 한계

- **양쪽 태그는 서명이 아니다.** 계약의 `auth_tags`는 공개된 데모 키로 만든 HMAC이라 누가 만들었는지 제3자에게 증명하지 못한다. 판매자의 진짜 서명은 결제서에 있는데, 이 제출물은 그 해시만 담고 서명을 검증하지 않는다.
- **기록의 마지막 줄은 사슬이 지켜 주지 못한다.** 뒤에 오는 줄이 없어서 마지막 줄을 고치면 해시 사슬로는 드러나지 않고, 그 줄 자체의 태그와 금액 검사로만 잡힌다.
- **협상은 제3자가 다시 실행할 수 없다.** 우리 가게가 떠 있어야 하고 재고와 가격이 바뀐다. 재현은 저장된 대화(`logs/negotiation-*.json`)에서 시작한다.
- **판매자가 값을 내린 협상은 로그에 없다.** 기록된 네 번 모두 판매자가 첫 값을 지켰다. 가게의 흥정 규칙은 한 물건에 한 번, 5%까지, 원가 하한 위에서만이다. 코드를 쓰기 전에 손으로 물었을 때는 둥굴레차를 2,840원에서 2,690원으로 내려 줬는데, 그 실행은 이 폴더의 로그에 남기지 못했다.
- 구매자 에이전트는 모델이 아니라 정해진 순서로 움직인다. 수량은 항상 1개다.
- 검증 로그 하나(`logs/run-1201-110745-verify.txt`)는 저장할 때 마지막 12줄만 남았다.

## 9. 파일

| 파일 | 내용 |
|---|---|
| `mock_payment.py` | 수업의 모의 결제 레이어. 고치지 않음 |
| `contract.py`, `contract_schema.json` | 계약 wrapper 만들기와 검사, 그 스키마 |
| `user_agent.py` | 구매자 에이전트. 가게와 A2A로 협상하고 대화를 저장한다 |
| `record.py` | 덧붙이기만 하는 기록, 상태 순서, 기록에서 장부 다시 만들기 |
| `refund.py` | 환불: 반대 항목과 `refunded` 이벤트 |
| `run_trade.py` | 거래 한 건을 처음부터 끝까지, 환불, 상태 보기 |
| `verify.py` | 기록만으로 하는 독립 검증과 변조 시험 |
| `mandate.json`, `mandate-strict.json`, `mandate-blocked.json` | 위임장 세 가지 |
| `logs/trade-record.jsonl` | 제출하는 거래 기록 22줄 |
| `logs/negotiation-*.json` | 협상 6번의 대화 |
| `logs/run-*.txt` | 실행 화면 |
| `logs/demo-*-record.jsonl` | 거절과 사람 확인 경로를 보인 별도 기록 |
| `RECORDER.md` | 과정 기록 |
