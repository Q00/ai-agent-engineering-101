# Week 13: 결제, 정산, 기록 (25520013)

협상 → 계약 → 결제 → 정산 → 기록을 한 번에 완결하는 거래 두 건과, 그중 한 건의 환불을 제출한다. 결제는 week-13 실습의 모의 결제 레이어(`mock_payment.py`)를 확장한 인메모리 장부이고, 실제 돈과 testnet 전송은 쓰지 않았다.

## 팀 미니앱에 대한 가정

이 저장소와 [Q00/meshkit](https://github.com/Q00/meshkit)에서 팀 미니앱 코드와 `meshkit.transaction-contract/v1` 스키마를 찾지 못했다. 계약 형식의 근거는 week-13.html의 `mock_payment.py`가 읽는 필드(`body.schema`, `body.contract_id`, `body.parties.seller`, `body.offer.total`)와 `{body, hash, auth_tags}` wrapper뿐이었다. 그래서 이 폴더에 대체 미니앱을 만들었다.

- 유저 에이전트(`user:25520013`)와 판매자 에이전트 두 곳(`seller:mako-mart`, `seller:hanbat-appliance`)이 규칙에 따라 호가를 주고받는다. 양보 폭은 seed 13으로 고정한 난수에서 나온다. LLM API는 부르지 않는다.
- 계약 스키마는 위 필드에 `parties.buyer`, `item`, `terms`, `negotiation.agreement_hash`, `mandate_ref`를 더해 직접 썼다(`schemas/`).
- 플랫폼 계정은 `platform:meshkit-superapp`, 수수료는 실습 코드와 같은 3%이다.

## 실행

```bash
cd submissions/25520013/week-13
uv run python run.py --yes      # logs/e2e.jsonl, logs/refund.jsonl 생성
uv run python verify.py         # 로그만으로 재생·검증, 통과 시 exit 0
uv run python tamper_demo.py    # 변조한 사본 세 개를 verify.py가 거절하는지 확인
```

`--yes`를 빼면 인간 확인 지점에서 콘솔이 `[y/n]`을 묻는다. 시계는 논리 시계(시작 2026-11-30T10:00:00+09:00, 간격도 seed 13 난수)라서 같은 코드는 같은 로그를 만든다. 새 worktree에서 다시 실행했을 때 두 로그의 md5가 같았다.

## 파일

| 파일 | 내용 |
|---|---|
| `run.py` | 한 번의 실행으로 거래 두 건과 환불 한 건을 만든다 |
| `miniapp/negotiation.py` | (1) 협상. 간격이 정가의 3% 이내가 되면 상대 가격을 수락한다 |
| `miniapp/contract.py` | (2) 합의문을 `meshkit.transaction-contract/v1` wrapper로 봉인한다. 구매자·판매자 HMAC 태그 |
| `miniapp/mock_payment.py` | (3)~(5) 라우팅 게이트, append-only 장부, 상태 기계, 정산·환불 이벤트. 계약 필드는 읽기만 한다 |
| `miniapp/record.py` | 해시 사슬 JSONL 기록기 |
| `mandate.json` | 결제 위임: 한도, 허용 대상, 인간 확인 조건 |
| `schemas/` | 계약과 이벤트의 JSON Schema |
| `config/demo_keys.json` | 데모 HMAC 키(공개). 아래 한계 참고 |
| `verify.py` | 제3자 검증기. `miniapp/`을 import하지 않고 모든 규칙을 다시 구현한다 |
| `tamper_demo.py` | 변조 탐지 시연 |
| `logs/e2e.jsonl`, `logs/refund.jsonl` | 제출물 1, 2 |
| `logs/run-output.txt`, `logs/verify-output.txt`, `logs/tamper-output.txt` | 세 명령의 콘솔 출력 |
| `recorder.jsonl` | LLM 도구에 시킨 일과 채택·폐기 기록 |

## mandate

| 항목 | 값 |
|---|---|
| 허용 대상 | `seller:mako-mart`, `seller:hanbat-appliance` |
| 신뢰 판매자 | `seller:mako-mart` |
| 금지 | `seller:bakridamae` |
| 자율 한도 `auto_limit` | 30,000 credits |
| 1회 상한 `per_tx_max` | 150,000 credits |
| 세션 총한도 | 200,000 credits (정산되고 환불되지 않은 금액 + 이번 금액) |
| 유효 기간 | 2026-11-30 10:00 ~ 2026-12-07 23:59 KST, `revoked: false` |

라우팅은 다음 순서로 판정한다. 철회, 기간 밖, 금지 판매자, 허용 대상 밖, 1회 상한 초과, 세션 총한도 초과 중 하나라도 있으면 reject한다. 금액이 자율 한도 이하이고 신뢰 판매자이면 auto이다. 나머지는 confirm으로 보내 사람에게 묻는다.

## 제출물 1: 엔드투엔드 거래 기록 (`logs/e2e.jsonl`)

한 줄이 한 레코드이고, 각 레코드는 `record_hash = sha256(canonical({seq, step, kind, payload, prev_hash}))`이다. 첫 레코드의 `prev_hash`는 0 64개이고, 이후 레코드는 앞 레코드의 해시를 가리킨다. 첫 레코드(`run-meta`)에는 seed와 mandate, 두 스키마, 데모 키 파일의 해시가 들어 있어 검증기가 공개된 설정 파일과 대조한다.

| seq | step | kind | 내용 |
|---|---|---|---|
| 1 | 0 | run-meta | seed 13, 설정 파일 해시, LLM 호출 0회 |
| 2 | T1.1 | negotiation-agreement | 계란 30구, 정가 9,800 → 8,667 합의, 입찰 4회 |
| 3–4 | T1.2 | transaction-contract, state | `ctr-fb2dad22bae6edbb`, 상태 created |
| 5–6 | T1.3 | routing, state | **auto** (30,000 이하, 신뢰 판매자), 상태 pending |
| 7 | T1.4 | ledger | user −8,667, mako-mart +8,407, platform +260, 합 0 |
| 8 | T1.5 | transaction-event | settled, 계약 ID·해시, 플랫폼 인증 태그 |
| 9 | T2.1 | negotiation-agreement | 전기밥솥 6인용, 정가 129,000 → 112,805 합의, 입찰 4회 |
| 10–11 | T2.2 | transaction-contract, state | `ctr-dbbc490ddbee46dc`, 상태 created |
| 12–14 | T2.3 | routing, human-confirm, state | **confirm** (30,000 초과, 신뢰 판매자 아님) → 확인 y → pending |
| 15 | T2.4 | ledger | user −112,805, hanbat-appliance +109,421, platform +3,384, 합 0 |
| 16 | T2.5 | transaction-event | settled, 계약 ID·해시, 플랫폼 인증 태그 |
| 17 | end | summary | 두 계약 모두 settled, 장부 합 0 |

장부 레코드에는 이번에 추가한 항목, 그때까지의 전체 항목, 계약별 세 계정 합계와 그 합, 전체 계정 잔고와 그 합을 함께 적었다. 거래 2 직후 전체 잔고는 user −121,472, mako-mart 8,407, hanbat-appliance 109,421, platform 3,644이고 합은 0이다.

거래 2의 이벤트(seq 16)는 다음과 같다.

```json
{"amount": 112805, "contract_hash": "b06a431f8422c856554538ed1a71e487a2b26e051b9be2196baa804708148528",
 "contract_id": "ctr-dbbc490ddbee46dc", "event": "settled", "fee": 3384, "ledger_entry_ids": [4, 5, 6],
 "occurred_at": "2026-11-30T10:09:25+09:00",
 "platform_auth_tag": "d0c7008ba388054321c96dce970a3f80ee22405b098a06c421789429402a00e6",
 "schema": "meshkit.transaction-event/v1", "state_from": "pending", "state_to": "settled"}
```

## 제출물 2: 환불 (`logs/refund.jsonl`)

거래 2(전기밥솥, 보증 72시간)를 환불했다. 환불 로그의 첫 레코드는 e2e 로그의 마지막 해시를 `prev_hash`로 이어받으므로 두 파일이 하나의 사슬이 된다.

| seq | step | kind | 내용 |
|---|---|---|---|
| 18 | R1 | refund-request | 계약 ID·해시, 정산 이벤트 해시, 사유, 환불 기간 안인지, 원 거래 전 잔고 |
| 19 | R2 | ledger | 항목 6개 → 9개. 원 결제 항목 4~6은 그대로 두고 반대 항목 7~9를 같은 txn ID로 추가 |
| 20 | R3 | transaction-event | refunded, `refund_of` = 정산 이벤트의 해시, 상태 settled → refunded |
| 21 | R4 | balance-check | 한 줄 검산 |
| 22 | R5 | second-refund-attempt | 같은 계약을 다시 환불하려 하면 상태 기계가 거절 |

| id | txn | kind | 계정 | delta |
|---|---|---|---|---|
| 4 | ctr-dbbc490ddbee46dc | payment | user:25520013 | −112,805 |
| 5 | ctr-dbbc490ddbee46dc | payment | seller:hanbat-appliance | +109,421 |
| 6 | ctr-dbbc490ddbee46dc | payment | platform:meshkit-superapp | +3,384 |
| 7 | ctr-dbbc490ddbee46dc | refund | user:25520013 | +112,805 |
| 8 | ctr-dbbc490ddbee46dc | refund | seller:hanbat-appliance | −109,421 |
| 9 | ctr-dbbc490ddbee46dc | refund | platform:meshkit-superapp | −3,384 |

환불 항목의 합은 0이고, 환불 뒤 장부 전체 합도 0이다. 한 줄 검산은 다음과 같다.

```text
CHECK seller 0 == 0 and user -8667 == -8667 (after refund == before original trade) -> OK
```

원 거래 전 유저 잔고가 −8,667인 것은 장부가 거래 1의 결제부터 시작하기 때문이다. 잔고는 저장하지 않고 항목을 합산해 계산하므로, 충전 항목이 없는 유저 계정은 지출만큼 음수가 된다.

## 검증 결과

`verify.py`는 로그, `mandate.json`, `schemas/`, `config/demo_keys.json`만 읽는다. 해시 사슬, 설정 파일 해시, 합의문 해시와 수락 가격, 계약 스키마·해시·HMAC 태그, 합의문과 계약의 일치, mandate로 다시 계산한 라우팅 판정과 누적 지출, 인간 확인 순서, 장부 항목·합·append-only, 이벤트 스키마·태그·참조, 상태 전이, 환불 기간, 반대 항목, 한 줄 검산을 확인한다. 전체 출력은 `logs/verify-output.txt`에 있다.

```text
== hash chain
PASS  17 + 5 records form one unbroken sha256 chain from genesis
...
PASS  T2(3) routing decision re-derived from mandate.json: confirm
PASS  T2(3) spent_so_far re-derived from the log (8667)
PASS  T2(3) confirm route has a human y before pending
...
PASS  append-only: every earlier entry is still there, unchanged
PASS  refund entries are the exact opposite of the payment, same txn id
PASS  one-line check re-derived: seller 0 == 0, user -8667 == -8667
PASS  second refund of the same contract was refused
== 68/68 checks passed
VERIFY OK
```

`tamper_demo.py`는 로그 사본을 임시 폴더에서 세 가지로 변조하고 `verify.py`를 돌린다(`logs/tamper-output.txt`).

| 변조 | verify 결과 | 걸린 검사 |
|---|---|---|
| 거래 2 판매자 항목 +1,000, 해시는 그대로 | exit 1, 64/69 | 해시 사슬, 항목 구성, 합 0, append-only |
| 환불을 원 결제 항목 삭제로 처리하고 해시 사슬을 다시 계산 | exit 1, 63/68 | append-only, 반대 항목, 계약별 합 0, 한 줄 검산 |
| 거래 2 계약 금액 −10,000, 계약 해시와 사슬을 다시 계산 | exit 1, 61/68 | 구매자·판매자 HMAC 태그, 합의문 일치, 장부·이벤트·환불 참조 |

## 한계

- HMAC 키는 실습 코드처럼 데모용으로 공개했다. 그래서 키를 읽은 사람은 태그와 해시를 모두 다시 계산해 로그를 위조할 수 있다. 이 로그가 보장하는 것은 재생 가능성과 공개 키를 쓰지 않은 변조의 탐지이고, 부인 방지가 아니다. 부인 방지에는 당사자별 공개키 전자서명과 신원 연결, 신뢰할 수 있는 타임스탬프가 더 필요하다.
- 제출한 로그의 인간 확인(거래 2)은 사람이 콘솔에서 누른 것이 아니다. 작업 에이전트가 `--yes`로 실행했고, 로그의 `channel`에 그렇게 적혀 있다.
- 협상은 규칙 기반이다. 판매자 하한과 구매자 상한은 합의문에 적지 않으므로, 검증기는 수락 가격이 상대의 마지막 제시 가격과 같은지만 확인한다.
- 팀 미니앱이 없어 대체 미니앱을 썼다. 팀 코드가 생기면 `contract.py` 자리에 팀의 wrapper를 넣고 `run.py`의 거래 목록만 바꾸면 된다.

## Recorder

`recorder.jsonl`에 LLM 도구(Claude Code, Opus 5.5, Orca 작업자)에 시킨 일 15건을 적었다. 채택은 9건, 폐기는 6건이다(폐기율 6/15 = 0.40). 폐기한 것은 다음과 같다.

- Round 4 키트와 testnet을 쓰는 안: live market과 실제 전송이 필요해 버렸다.
- 협상을 LLM 호출로 하는 안: 재현이 안 되고 외부로 내용이 나가므로 버렸다.
- 협상 함수 1·2차안: 수렴 보장이 없었고, 첫 입찰이 설명과 달랐다.
- 장부 기록 1차안: 거래 2에서 당사자 세 계정의 잔고 합이 −8,407로 나와 버렸다.
- `run.py` 패치 두 번: 포매터가 줄을 다시 나눠 실패했다.

인간 개입은 과제 지시(성수님)뿐이다. 코드 작성과 실행은 작업 에이전트가 했다. 첫 커밋(20:17 KST)부터 로그 커밋(20:22 KST)까지 커밋 시각 기준 약 5분이 걸렸다. recorder.jsonl의 시각은 커밋 시각에 맞춰 분 단위로 적었다.
