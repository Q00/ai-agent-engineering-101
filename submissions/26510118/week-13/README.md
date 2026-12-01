# Week 13: 결제, 정산, 기록 (거래 1건과 환불 1건)

강의의 모의 결제 레이어(`mock_payment.py`)로 거래 하나를 협상부터 기록까지 끝까지 닫고, 그 거래를 환불했다.
모든 단계는 `logs/transactions.jsonl`에 덧붙이기만 하며 남기고, `verify.py`가 이 로그만 읽어 다시 확인한다.
실제 체인과 돈은 쓰지 않는다. 장부는 메모리 안에만 있다.

## 실행

```bash
cd submissions/26510118/week-13
python deal.py              # 거래 1건 + 환불 1건, logs/transactions.jsonl에 run 하나를 덧붙임
python verify.py            # 마지막 run을 로그만으로 검사 (python verify.py --run <id>로 run 지정)
```

Python 3.10 이상, 표준 라이브러리만 쓴다. `deal.py`를 다시 돌리면 새 run id로 줄이 더 붙을 뿐 앞의 줄은 바뀌지 않는다.

## 제출한 run: `72967c44`

| 과제가 요구한 것 | 로그(`transactions.jsonl`, run `72967c44`) | 값 |
|---|---|---|
| (1) 협상 합의문 | `1_agreement` | 손님 320,000 제안 → 가게 335,000 → 손님 수락 |
| (2) 계약 wrapper | `2_contract` | `c-3e6aa9dcd12d`, hash `fdc825df…`, 손님·가게 태그 |
| (3) 라우팅 판정 | `3_routing` | `auto` (한도 500,000 이하, 신뢰 판매자). 한도를 넘는 금액은 `confirm`으로 판정됨 |
| (4) 정산 후 장부와 합 | `4_settlement` | user −335,000, seller +324,950, platform +10,050(3%), 합 0 |
| (5) 정산 이벤트 | `5_event` | `meshkit.transaction-event/v1`, contract_id·hash, platform_auth_tag 검증 통과 |
| 환불 | `6_refund` | 반대 항목 3개를 같은 txn id로 추가, 상태 settled → refunded, 합 0 |
| 환불 검산 한 줄 | `6_refund.check` | `seller 0 == before 0: True, user 0 == before 0: True, sum 0` |

콘솔 출력은 `logs/run-1201-1237.txt`, 검사 결과는 `logs/verify-1201-1237.txt`(24/24 통과)에 있다.

## 파일

| 파일 | 내용 |
|---|---|
| `mock_payment.py` | 13주차 강의 LAB의 코드를 그대로 복사(첫 줄에 출처) |
| `mandate.json` | 손님 에이전트의 결제 위임: `auto_limit` 500,000, `trusted` [Kiro Select 가구·가전], `blocked` [] |
| `deal.py` | 합의 → 계약 → 라우팅 → 정산 → 이벤트 → 환불을 한 번에 실행하고 단계마다 로그에 덧붙임 |
| `verify.py` | 로그만 읽어 해시·태그·라우팅·장부를 다시 계산해 검사 24개를 PASS/FAIL로 출력 |
| `logs/` | 실행 기록(고치지 않음) |

## 계약 형식 (`meshkit.transaction-contract/v1`)

`{body, hash, auth_tags}` 세 칸이다.

- `body`: `schema`, `contract_id`(합의문 해시 앞 12자), `parties`{buyer, seller}, `item`{sku, name, grade, list_price},
  `offer`{unit_price, qty, total, currency}, `terms`{warranty_hours}, `agreement_hash`(합의문의 sha256)
- `hash`: `mock_payment.digest(body)`, 즉 정렬된 JSON의 sha256
- `auth_tags`: 손님과 가게가 각자의 데모 키로 만든 body의 HMAC. 키는 `deal.py`와 `verify.py`에 공개해 두었다.
  플랫폼 태그와 같은 HMAC이라 부인 방지 서명은 아니다(강의 설명과 같다).

`mock_payment.py`가 읽는 칸(`body.schema`, `body.contract_id`, `body.parties.seller`, `body.offer.total`)은 그대로 쓰고,
정산·환불 코드는 계약 칸을 고치지 않고 이벤트만 덧붙인다.

## 한계

- 협상은 고정된 대본이다. 11주차 팀 미니앱의 협상 코드가 이 저장소에 없어서, 조교가 돌려도 같은 결과가 나오도록 대본으로 두었다.
- 계약 형식은 7·11주차 원본이 이 저장소에 없어서 `mock_payment.py`가 읽는 칸에 맞춘 최소 형식으로 만들었다.
- 장부는 빈 상태에서 시작한다. 그래서 "거래 전 잔고"는 세 계정 모두 0이다.
- `confirm` 경로는 한도를 넘는 금액으로 판정만 확인했고(`probe_over_limit`), 사람 확인을 거친 실제 결제는 돌리지 않았다.

## LLM에게 시킨 것과 버린 것

Claude Code(Opus 5.5)와 함께 만들었다. 커밋 순서가 과정 기록이다.

- 시킨 것: 강의 페이지에서 과제와 LAB을 찾기, `mock_payment.py`를 페이지에서 그대로 뽑기, `deal.py`·`verify.py` 작성, 실행, 변조 시험.
- 버린 것
  - 거래 전 잔고를 만들려고 장부에 '입금' 항목을 넣는 안. 세 계정 합 0 규칙과 섞여 검산이 흐려져서, 빈 장부에서 시작했다.
  - Round 4 가게의 실제 손님 대화로 협상을 돌리는 안. 조교가 같은 결과를 재현할 수 없어서 대본으로 바꿨다.
  - `verify.py`가 `deal.py`의 함수를 불러 검사하는 안. 로그만으로 독립 확인이 되도록 `mock_payment.py`만 불러 다시 계산하게 했다.
- 변조 시험: 로그 사본에서 user 금액을 1원 바꾸자 검사 5개가 FAIL이 됐다(사본은 제출 폴더 밖에서 만들었고 커밋하지 않았다).
