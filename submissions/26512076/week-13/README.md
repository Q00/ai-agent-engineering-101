# Week 13 개인 모의 거래

팀 활동 없이 준비한 개인 실습본이다. 판매자와 구매자 역할은 로컬 앱의 두 규칙이 수행한다. 기존 Round 4 상점, ngrok, 실제 재고, 테스트넷 지갑에 연결하지 않는다. 수업의 팀 제출 요건에 대한 개인 제출 허용 여부는 확인되지 않았다.

[Week 13 공식 실습](https://q00.github.io/ai-agent-engineering-101/week-13.html)의 모의 플랫폼 수수료 3%, 라우팅 기준, 계약 해시와 이벤트 인증 태그 형식을 따른다. 기존 팀 W11 계약이 없어 이 실습에서 공개 데모 키로 호환 형태의 계약을 생성했다. 제출한 키는 데모 기록의 일관성을 재현하기 위한 공개 값이다.

## 다시 실행

ZIP을 푼 폴더에서 Python 3으로 실행한다. 외부 패키지가 필요 없다.

```text
python miniapp.py
```

브라우저에서 http://127.0.0.1:8813 을 열어 **거래 실행**, **같은 거래 환불**을 순서대로 누른다. 실행마다 새 계약 ID 아래 로그가 생성된다. 제출 로그도 이 앱의 동일한 두 HTTP 엔드포인트를 호출해 생성했다.

## 조교 검증

```text
python miniapp.py --verify logs/submission-run
```

제출물 1은 `logs/submission-run/transaction.jsonl`이다. 제출물 2는 같은 거래의 원 내용을 바이트 단위로 보존하고 환불 행을 추가한 `logs/submission-run/refund.jsonl`이다. `recorder.jsonl`과 검증 출력 `verification.txt`도 함께 담았다.

| 단계 | 유저 | 판매자 | 플랫폼 | 합 |
|---|---:|---:|---:|---:|
| 거래 전 | 0 | 0 | 0 | 0 |
| 정산 후 | -3,200 | 3,104 | 96 | 0 |
| 환불 후 | 0 | 0 | 0 | 0 |

`mandate.json`은 실제로 사용한 위임 설정이다. `contract.schema.json`은 이 데모에서 쓰는 계약 스키마이며, `miniapp.py`와 `week13_payment.py`는 실행·검증 코드다.

## 별첨 — 실제 Round 4 판매 정산

`appendix-round4/`는 신청인 상점 26512076의 실제 둥굴레차 판매를 재확인한 자료다. 공개 시장 장부의 주문 52146과 정산 52149, Maroo 테스트넷 전송 두 건 및 영수증을 담았다. 가스비 제외 구매자 −2,567, 판매자 +2,513, 플랫폼 +54 credits로 합이 0임을 검증했다.

```text
python appendix-round4/verify_evidence.py
```

실제 구매자와의 협상 원문 및 checkout JWT 원문을 확보하지 못했다. 별첨의 포럼 글은 작성자가 실제 구매자와 달라 거래 합의의 근거로 사용하지 않았다. 본문 `refund.jsonl`은 위의 독립된 Week 13 모의 거래에 대한 환불이며, Round 4 거래를 실제로 환불한 기록은 아니다.

