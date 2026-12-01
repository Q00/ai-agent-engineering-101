## 제출물

- 수업용 미니앱 채팅 API에서 B등급 상품 `G3314c8d9`에 5,700 크레딧 견적을 내고 수락한 뒤, 정본 계약을 모의 결제에 전달했습니다. 결제 라우팅은 `auto`입니다. 정산은 유저 `-5700`, 판매자 `+5529`, 플랫폼 `+171`로 합계 `0`입니다. [거래 기록 1건](https://github.com/seochanit/ai-agent-engineering-101/blob/week-13/submissions/26510121/week-13/logs/trade-and-refund.jsonl#L1-L5)
- 원 정산 항목을 보존한 채 세 계정의 반대 항목을 추가했습니다. `refunded` 이벤트는 원 계약 ID와 해시를 참조합니다. 환불 후 합계는 `0`이고 거래 전과 환불 후 잔고는 유저 `0 == 0`, 판매자 `0 == 0`입니다. [같은 거래의 환불](https://github.com/seochanit/ai-agent-engineering-101/blob/week-13/submissions/26510121/week-13/logs/trade-and-refund.jsonl#L6-L8)

## 재현 및 검증

```sh
cd submissions/26510121/week-13
python -m pip install -r requirements.txt
python -B verify.py logs/trade-and-refund.jsonl
python -B run_trade.py logs/reproduced.jsonl
python -B verify.py logs/reproduced.jsonl
python -B -m unittest -v test_week13
```

커밋된 로그와 새 실행 로그 모두 독립 재생을 통과했습니다. 자동 결제, 승인과 거절, 금지 판매자, 중복 환불, 해시 재계산 후 변조 검출을 포함한 테스트 4개가 통과했습니다. 실행 코드, mandate, 계약 스키마, Recorder는 모두 `submissions/26510121/week-13/`에 있습니다.

Round 4 가게의 오프라인 상품 사례를 사용했습니다. 수업용 미니앱 채팅 라우트와 모의 원장을 연결했으며, 판매자 로직은 재현용 어댑터입니다.
