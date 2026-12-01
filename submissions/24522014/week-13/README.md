# Week 13: 결제, 정산, 기록

협상 → 계약 → 결제 → 정산 → 기록을 한 번에 끝까지 하는 작은 모의 거래와, 그 거래 하나의 환불, 그리고 로그만으로 다시 계산하는 검증기다. 실제 돈은 움직이지 않는다. 개인 과제이며 강의의 "팀 미니앱"은 이 폴더의 거래로 읽었다.

## 실행

Python 3.14 표준 라이브러리만 쓴다(3.14.6, Windows에서만 확인). 이 폴더에서 실행한다.

```bash
python -B -m unittest discover -s tests            # 테스트
python verify.py logs/trade.jsonl --mandate mandate.json --sha256 ed3110587a0384f0f502e919fa1ce9c468029a4b3944151006e6316c15d5718e
python run_trade.py --scenario auto --log my/trade.jsonl      # 한도 안, 자동
python run_trade.py --scenario confirm --log my/trade.jsonl   # 한도 초과, 사람이 y/n
python refund.py --contract-id wk13-... --reason "사유" --log my/trade.jsonl
```

- 제출한 기록 logs/trade.jsonl에는 더 붙이지 않는다. 시험은 위처럼 --log로 다른 파일에 한다(--log를 빼면 제출 기록에 붙는다).
- confirm은 진짜 터미널에서만 된다. 파이프나 NUL 입력이면 아무것도 적지 않고 멈춘다(종료 코드 5). n이면 cancelled(3), 세 번 다 y/n이 아니면 답 없이 멈춘다(5).
- 화면이 깨지면 `python -X utf8 ...`로 실행한다.

## 검증

위 verify 명령이 검사 14개에 PASS를 내고 마지막 줄이 PASS, 종료 코드 0이면 된다. verify.py는 이 파일 하나와 표준 라이브러리만 쓰므로 빈 폴더에 verify.py, trade.jsonl, mandate.json만 복사해 `python -I verify.py trade.jsonl --mandate mandate.json`으로도 된다.

logs/trade.jsonl의 최종 sha256: `ed3110587a0384f0f502e919fa1ce9c468029a4b3944151006e6316c15d5718e`

이 값은 커밋된 파일과 대조해야 뜻이 있다: `git show HEAD:./logs/trade.jsonl | sha256sum`. 이 값과 파일을 함께 바꾸면 알 수 없으므로 PR의 커밋을 기준으로 본다.

## 실제 거래 (logs/trade.jsonl, 16줄)

| 줄 | 계약 ID | 내용 | 라우팅 | 총액 | 수수료 | 결과 |
|---|---|---|---|---|---|---|
| 1~7 | wk13-5088ede82d059240 (a) | 국산 콩 두부 x 3 | auto | 12,300 | 369 | settled |
| 8~14 | wk13-0b62bf1146fa0a17 (b) | 햅쌀 10kg x 1 | confirm, 사용자가 y | 44,000 | 1,320 | settled |
| 15~16 | (b)의 환불 | 반대 항목 +44,000 / -42,680 / -1,320 | - | 44,000 | -1,320 | refunded |

환불 뒤 잔고: user -12300, seller 11931, platform 369, 합 0. (b) 거래 전과 같다.

## 파일

| 파일 | 하는 일 |
|---|---|
| contract.py | 계약 wrapper(body, hash, auth_tags) 만들기와 확인 |
| negotiate.py, scenarios.json | 규칙으로 하는 협상과 시나리오 |
| mock_payment.py, mandate.json | 라우팅, 결제, 정산, 환불, append-only 장부, 이벤트 태그, 위임 설정 |
| state.py | 이벤트를 재생해 상태를 계산하는 상태 기계 |
| trade_log.py | 앞줄 해시가 있는 append-only 기록 파일 |
| run_trade.py, refund.py | 거래 실행, 환불 실행 |
| verify.py | 독립 검증기 |
| logs/ | 실제 기록과 실행 화면 (거래 (b)의 화면은 저장하지 않았다) |
| tests/ | 테스트 |
| PLAN.md | 요구 사항과 확인 방법, 결정 (계약 필드 7절, 이벤트 필드 8·9·11절, 기록 형식 10·11절) |
| RECORDER.md, REPORT.md | 시도 기록, 보고서 |

## 계약 필드 (meshkit.transaction-contract/v1)

| 필드 | 내용 |
|---|---|
| body.schema, body.contract_id, body.created_at | 형식 이름, 거래 ID, 만든 시각 |
| body.negotiation_hash | 합의문의 SHA-256 |
| body.parties.buyer, seller | 구매자, 판매자 |
| body.offer.item, quantity, unit_price, currency, total | 물건, 수량, 단가, KRW, 총액(= 수량 x 단가) |
| hash | body의 SHA-256 (키 정렬, 공백 없는 UTF-8 JSON) |
| auth_tags.buyer, seller | HMAC-SHA256(키, {"contract_hash", "party"}) |

강의가 읽는 필드는 schema, contract_id, offer.total, parties.seller, hash, auth_tags이고 나머지는 우리가 더했다.

## 이벤트 필드 (meshkit.transaction-event/v1)

공통: schema, event, contract_id, contract_hash, amount, platform_auth_tag.

| event | 추가 필드 |
|---|---|
| created | created_at |
| paid | route, paid_at |
| settled | fee, settled_at |
| cancelled | reason, cancelled_at |
| refunded | reason, reversal_hash, refunded_at |

## 알려진 한계

- 키는 강의의 공개 데모 키다(환경 변수 MESHKIT_DEMO_SECRET으로 바꿀 수 있다). 누구나 태그를 만들 수 있어 부인 방지가 되지 않는다.
- 공개 키로 기록을 새로 쓰거나, 환불 이유를 다시 태그하거나, 순서 안에서 시각을 옮기거나, 끝의 거래를 통째로 빼면 --sha256 없이는 알 수 없다.
- 기록만으로는 사람이 y를 눌렀는지 증명하지 못한다.
